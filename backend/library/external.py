"""The external catalogue: search, live details with a short cache, and import as a catalogue work.

What is saved and what is only fetched live is described in EXTERNAL_SOURCES.md.
"""

import hashlib
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from .models import BookDetails, Credit, Genre, MusicDetails, Person, Work
from .providers import ExternalWork, NotFound, ProviderDisabled, ProviderError, get_provider
from .providers.base import NO_FILTERS, PopularFilters
from .serializers import CREATOR_ROLE_BY_TYPE

logger = logging.getLogger(__name__)

UNAVAILABLE = "unavailable"


class Unavailable(Exception):
    """The source is turned off (no key) or did not answer."""


class ImportLimitReached(Exception):
    """The user has added as many new works from the sources as a day allows."""

    def __init__(self, limit: int):
        super().__init__(limit)
        self.limit = limit


IMPORT_WINDOW = timedelta(days=1)


def imports_left(user) -> int | None:
    """New works this user may still import in the last 24 hours; None when there is no limit."""
    limit = settings.EXTERNAL_IMPORT_DAILY_LIMIT
    if not limit:
        return None
    since = timezone.now() - IMPORT_WINDOW
    return max(0, limit - Work.objects.filter(imported_by=user, imported_at__gte=since).count())


def _key(*parts: str) -> str:
    # Cache keys must be short and safe: the query text is hashed.
    digest = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]
    return f"external:{parts[0]}:{digest}"


def _provider(source: str):
    provider = get_provider(source)
    if provider is None or not provider.enabled():
        raise Unavailable()
    return provider


def search(source: str, query: str, media_type: str) -> list[ExternalWork]:
    provider = _provider(source)
    key = _key("search", source, media_type, query.lower())
    cached = cache.get(key)
    if cached == UNAVAILABLE:
        raise Unavailable()
    if cached is not None:
        return [ExternalWork.from_cache(item) for item in cached]
    try:
        results = provider.search(query, media_type)
    except ProviderDisabled as error:
        raise Unavailable() from error
    except ProviderError as error:
        logger.warning("External search failed (%s): %s", source, error)
        cache.set(key, UNAVAILABLE, settings.EXTERNAL_FAILURE_CACHE_SECONDS)
        raise Unavailable() from error
    cache.set(key, [work.to_cache() for work in results], settings.EXTERNAL_SEARCH_CACHE_SECONDS)
    return results


# The header search asks every source at once; a few results of each type are enough there.
ALL_TYPES = ("movie", "series", "game", "book", "music")
PER_TYPE = 3


def search_all(query: str) -> tuple[list[ExternalWork], list[str]]:
    """Searches every source in parallel. Returns (results, sources that were not available).

    A source that is off or down is skipped, the others still answer. The calls do not touch the
    database (only the cache), so they can run in threads.
    """
    from .providers import SOURCE_BY_TYPE

    def one(media_type):
        try:
            return search(SOURCE_BY_TYPE[media_type], query, media_type)[:PER_TYPE], None
        except Unavailable:
            return [], SOURCE_BY_TYPE[media_type]

    with ThreadPoolExecutor(max_workers=len(ALL_TYPES)) as pool:
        answers = list(pool.map(one, ALL_TYPES))
    results = [work for found, _ in answers for work in found]
    unavailable = sorted({source for _, source in answers if source})
    return results, unavailable


# Sources that know what is popular (MusicBrainz does not). Without a chosen type: the first four.
POPULAR_TYPES = ("movie", "series", "game", "book", "comic")
DEFAULT_POPULAR_TYPES = ("movie", "series", "game", "book")
POPULAR_PER_TYPE = 4


def _cached_series(key: str, source: str, ask) -> tuple[str, list[ExternalWork]] | None:
    """A (name, works) answer of `ask()`, cached like searches. Raises Unavailable."""
    cached = cache.get(key)
    if cached == UNAVAILABLE:
        raise Unavailable()
    if cached is not None:
        if not cached:
            return None  # cached "no series"
        return cached["name"], [ExternalWork.from_cache(item) for item in cached["works"]]
    try:
        answer = ask()
    except ProviderDisabled as error:
        raise Unavailable() from error
    except ProviderError as error:
        logger.warning("External series failed (%s): %s", source, error)
        cache.set(key, UNAVAILABLE, settings.EXTERNAL_FAILURE_CACHE_SECONDS)
        raise Unavailable() from error
    stored = {"name": answer[0], "works": [w.to_cache() for w in answer[1]]} if answer else {}
    cache.set(key, stored, settings.EXTERNAL_SEARCH_CACHE_SECONDS)
    return answer


def series(source: str, external_id: str) -> tuple[str, list[ExternalWork]] | None:
    """The series of an imported work at its source (TMDB film collections, IGDB game series)."""
    provider = _provider(source)
    if not provider.valid_id(external_id):
        return None
    return _cached_series(_key("series", source, external_id), source, lambda: provider.series(external_id))


def collection(source: str, query: str) -> tuple[str, list[ExternalWork]] | None:
    """A series at the source found by its name."""
    provider = _provider(source)
    return _cached_series(_key("collection", source, query.lower()), source, lambda: provider.collection(query))


# A universe found by name: the series of TMDB and IGDB, then works of other kinds by the same name.
UNIVERSE_BOOKS = 8
UNIVERSE_SERIES = 4


def universe(query: str) -> dict:
    """What the sources know about a universe of that name ("Wiedźmin", "Gwiezdne wojny").

    `found` is true only when TMDB or IGDB has a series of that name: then the other groups (series and
    books by the same name) are worth showing as one universe. Sources that fail are listed.
    """
    from .providers import SOURCE_BY_TYPE

    def films():
        return "movie", collection("tmdb", query)

    def games():
        return "game", collection("igdb", query)

    def tv():
        return "series", ("", search(SOURCE_BY_TYPE["series"], query, "series")[:UNIVERSE_SERIES])

    def books():
        # A book series of that name, else books whose title has the name.
        return "book", collection("openlibrary", query) or ("", search(SOURCE_BY_TYPE["book"], query, "book")[:UNIVERSE_BOOKS])

    def one(task):
        try:
            return task(), None
        except Unavailable:
            return None, task.__name__

    with ThreadPoolExecutor(max_workers=4) as pool:
        answers = list(pool.map(one, (films, games, tv, books)))
    names = {"films": "tmdb", "games": "igdb", "tv": "tmdb", "books": "openlibrary"}
    groups, unavailable = [], set()
    for answer, failed in answers:
        if failed:
            unavailable.add(names[failed])
            continue
        media_type, found = answer
        if found and found[1]:
            groups.append({"media_type": media_type, "name": found[0], "works": found[1]})
    # "Wiedźmin" finds the game series "The Witcher": its name may be the book series' name too.
    book_group = next((g for g in groups if g["media_type"] == "book"), None)
    if not (book_group and book_group["name"]):
        for name in dict.fromkeys(g["name"] for g in groups if g["name"] and g["media_type"] != "book"):
            try:
                found = collection("openlibrary", name)
            except Unavailable:
                unavailable.add("openlibrary")
                break
            if found:
                groups = [g for g in groups if g["media_type"] != "book"]
                groups.append({"media_type": "book", "name": found[0], "works": found[1]})
                break
    order = {"movie": 0, "series": 1, "game": 2, "book": 3}
    groups.sort(key=lambda g: order.get(g["media_type"], 9))
    has_series = any(g["name"] for g in groups)
    film_series = next((g["name"] for g in groups if g["media_type"] == "movie" and g["name"]), "")
    return {
        "found": has_series,
        # The Polish name of a film series when there is one, else what was searched.
        "name": film_series or query.strip()[:1].upper() + query.strip()[1:],
        "groups": groups if has_series else [],
        "unavailable": sorted(unavailable),
    }


def by_creator(media_type: str, name: str) -> list[ExternalWork]:
    """Other works of a creator at the source of the media type. Raises Unavailable."""
    from .providers import SOURCE_BY_TYPE

    source = SOURCE_BY_TYPE[media_type]
    provider = _provider(source)
    key = _key("creator", source, media_type, name.lower())
    cached = cache.get(key)
    if cached == UNAVAILABLE:
        raise Unavailable()
    if cached is not None:
        return [ExternalWork.from_cache(item) for item in cached]
    try:
        results = provider.by_creator(name, media_type)
    except ProviderDisabled as error:
        raise Unavailable() from error
    except ProviderError as error:
        logger.warning("External by creator failed (%s): %s", source, error)
        cache.set(key, UNAVAILABLE, settings.EXTERNAL_FAILURE_CACHE_SECONDS)
        raise Unavailable() from error
    cache.set(key, [work.to_cache() for work in results], settings.EXTERNAL_SEARCH_CACHE_SECONDS)
    return results


def popular(media_type: str, genre_keys: list[str], filters: PopularFilters = NO_FILTERS) -> list[ExternalWork]:
    """The most popular works of one type at its source (of the genres, when given).

    Raises Unavailable when the source is off or down. An empty list when it has no popularity,
    or cannot filter by any of the genres.
    """
    from .providers import SOURCE_BY_TYPE

    source = SOURCE_BY_TYPE[media_type]
    provider = _provider(source)
    key = _key("popular", source, media_type, ",".join(genre_keys), filters.key())
    cached = cache.get(key)
    if cached == UNAVAILABLE:
        raise Unavailable()
    if cached is not None:
        return [ExternalWork.from_cache(item) for item in cached]
    try:
        results = provider.popular(media_type, genre_keys, filters) or []
    except ProviderDisabled as error:
        raise Unavailable() from error
    except ProviderError as error:
        logger.warning("External popular failed (%s): %s", source, error)
        cache.set(key, UNAVAILABLE, settings.EXTERNAL_FAILURE_CACHE_SECONDS)
        raise Unavailable() from error
    cache.set(key, [work.to_cache() for work in results], settings.EXTERNAL_SEARCH_CACHE_SECONDS)
    return results


def popular_many(
    media_types, genre_keys: list[str], filters: PopularFilters = NO_FILTERS
) -> tuple[list[ExternalWork], list[str]]:
    """Popular works of several types at once, a few of each, in parallel (no database in threads)."""
    from .providers import SOURCE_BY_TYPE

    types = [t for t in media_types if t in POPULAR_TYPES] if media_types else list(DEFAULT_POPULAR_TYPES)
    if not types:
        return [], []  # only music was chosen
    limit = None if len(types) == 1 else POPULAR_PER_TYPE

    def one(media_type):
        try:
            return popular(media_type, genre_keys, filters)[:limit], None
        except Unavailable:
            return [], SOURCE_BY_TYPE[media_type]

    with ThreadPoolExecutor(max_workers=len(types)) as pool:
        answers = list(pool.map(one, types))
    results = [work for found, _ in answers for work in found]
    return results, sorted({source for _, source in answers if source})


def fetch(source: str, external_id: str) -> ExternalWork:
    """Everything the source says about one work, kept only for EXTERNAL_LIVE_CACHE_SECONDS.

    Raises NotFound for an unknown id and Unavailable when the source is off or down.
    """
    provider = _provider(source)
    if not provider.valid_id(external_id):
        raise NotFound()
    key = _key("work", source, external_id)
    cached = cache.get(key)
    if cached == UNAVAILABLE:
        raise Unavailable()
    if cached is not None:
        return ExternalWork.from_cache(cached)
    try:
        work = provider.fetch(external_id)
    except NotFound:
        raise
    except ProviderDisabled as error:
        raise Unavailable() from error
    except ProviderError as error:
        logger.warning("External fetch failed (%s %s): %s", source, external_id, error)
        cache.set(key, UNAVAILABLE, settings.EXTERNAL_FAILURE_CACHE_SECONDS)
        raise Unavailable() from error
    cache.set(key, work.to_cache(), settings.EXTERNAL_LIVE_CACHE_SECONDS)
    return work


def existing_work(source: str, external_id: str) -> Work | None:
    work = Work.objects.filter(external_source=source, external_id=external_id).first()
    if work is None and source == Work.ExternalSource.MUSICBRAINZ:
        # An album from `import_albums` saved before works had a source.
        work = Work.objects.filter(created_by__isnull=True, music__musicbrainz_id=external_id).first()
        if work is not None and not work.external_source:
            Work.objects.filter(pk=work.pk).update(external_source=source, external_id=external_id)
            work.external_source, work.external_id = source, external_id
    return work


def import_work(source: str, external_id: str, media_type: str = "", user=None) -> tuple[Work, bool]:
    """Gets or creates the catalogue work for this source and id. Returns (work, created).

    Only a new work counts against the user's daily limit (EXTERNAL_IMPORT_DAILY_LIMIT): a work
    that is already in the catalogue does not make the database any bigger.
    """
    provider = _provider(source)
    if not provider.valid_id(external_id):
        raise NotFound()
    work = existing_work(source, external_id)
    if work is not None:
        return work, False
    # Checked before asking the source too, so a user over the limit costs no request there.
    if user is not None and imports_left(user) == 0:
        raise ImportLimitReached(settings.EXTERNAL_IMPORT_DAILY_LIMIT)

    data = fetch(source, external_id)
    if media_type not in provider.media_types:
        media_type = data.media_type
    try:
        with transaction.atomic():
            if user is not None:
                # Locking the user's row makes requests sent at the same time count one by one.
                get_user_model().objects.select_for_update().filter(pk=user.pk).first()
                if imports_left(user) == 0:
                    raise ImportLimitReached(settings.EXTERNAL_IMPORT_DAILY_LIMIT)
            return _create(data, media_type, user), True
    except IntegrityError:
        # Somebody imported the same work at the same moment.
        work = existing_work(source, external_id)
        if work is None:
            raise
        return work, False


def _create(data: ExternalWork, media_type: str, user=None) -> Work:
    # Only the small record is saved; the description is fetched live (EXTERNAL_SOURCES.md).
    work = Work.objects.create(
        title=data.title,
        original_title=data.original_title,
        media_type=media_type,
        release_date=data.release_date,
        cover_url=data.cover_url[:300],
        created_by=None,
        external_source=data.source,
        external_id=data.external_id,
        imported_by=user,
        imported_at=timezone.now() if user is not None else None,
    )
    genre_ids = []
    for name in data.genres:
        genre = Genre.objects.filter(name__iexact=name).order_by("id").first() or Genre.objects.create(name=name)
        genre_ids.append(genre.id)
    work.genres.set(genre_ids)

    role = CREATOR_ROLE_BY_TYPE[media_type]
    for name in data.creators:
        Credit.objects.get_or_create(work=work, person=_person(name), role=role)

    if media_type in (Work.MediaType.BOOK, Work.MediaType.COMIC) and data.pages:
        BookDetails.objects.create(work=work, page_count=data.pages)
    if media_type == Work.MediaType.MUSIC:
        MusicDetails.objects.create(
            work=work,
            kind=data.kind or MusicDetails.Kind.ALBUM,
            musicbrainz_id=data.external_id if data.source == Work.ExternalSource.MUSICBRAINZ else None,
        )
    return work


def _person(name: str) -> Person:
    """The same person matching as `import_albums`: the whole name, or first and last name."""
    first, _, last = name.rpartition(" ")
    query = Q(first_name__iexact=name, last_name="")
    if first:
        query |= Q(first_name__iexact=first, last_name__iexact=last)
    return Person.objects.filter(query).order_by("id").first() or Person.objects.create(first_name=name)

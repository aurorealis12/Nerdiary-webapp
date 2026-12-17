"""IGDB: games. Needs a Twitch application (client id and secret); the token is cached."""

import re
from datetime import datetime, timezone

from django.conf import settings
from django.core.cache import cache

from . import genres as genre_names
from . import http
from .base import (
    MAX_CREATORS,
    MAX_GENRES,
    MAX_RESULTS,
    NO_FILTERS,
    ExternalWork,
    NotFound,
    PopularFilters,
    Provider,
    ProviderDisabled,
    ProviderError,
    clean,
    clean_text,
    unique_names,
)

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API = "https://api.igdb.com/v4/games"
GENRES_API = "https://api.igdb.com/v4/genres"
COMPANIES_API = "https://api.igdb.com/v4/companies"
ALTERNATIVE_NAMES_API = "https://api.igdb.com/v4/alternative_names"
# Fewer results than this: the titles in other languages ("Wiedźmin" for "The Witcher") are tried too.
FEW_RESULTS = 5
# "Popular" here: the games with the most ratings.
MIN_RATINGS = 20
COVER = "https://images.igdb.com/igdb/image/upload/t_cover_big/{image_id}.jpg"
IMAGE_ID = re.compile(r"^[a-z0-9]+$")
SLUG = re.compile(r"^[a-z0-9-]+$")
TOKEN_CACHE_KEY = "external:igdb:token"
# IGDB allows 4 requests per second.
MIN_INTERVAL = 0.25

FIELDS = (
    "name,slug,first_release_date,cover.image_id,genres.name,"
    "involved_companies.developer,involved_companies.company.name"
)


def apicalypse_text(value: str) -> str:
    """The search text inside "...": quotes, backslashes and semicolons would end the query."""
    return " ".join(re.sub(r'["\\;]', " ", value).split())


class IGDBProvider(Provider):
    source = "igdb"
    name = "IGDB"
    media_types = ("game",)
    id_pattern = re.compile(r"[1-9][0-9]{0,9}")

    @classmethod
    def enabled(cls) -> bool:
        return bool(settings.IGDB_CLIENT_ID and settings.IGDB_CLIENT_SECRET)

    def _token(self, refresh: bool = False) -> str:
        token = None if refresh else cache.get(TOKEN_CACHE_KEY)
        if token:
            return token
        data = http.request_json(
            TOKEN_URL,
            params={
                "client_id": settings.IGDB_CLIENT_ID,
                "client_secret": settings.IGDB_CLIENT_SECRET,
                "grant_type": "client_credentials",
            },
            data=b"",
        )
        token = data.get("access_token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not token:
            raise ProviderError("Twitch sent no token")
        expires_in = data.get("expires_in") if isinstance(data.get("expires_in"), int) else 3600
        # Tokens last about 60 days; ask for a new one a little before the old one ends.
        cache.set(TOKEN_CACHE_KEY, token, max(60, min(expires_in - 300, 30 * 24 * 3600)))
        return token

    def _query(self, body: str, url: str = API) -> list:
        if not self.enabled():
            raise ProviderDisabled("IGDB_CLIENT_ID or IGDB_CLIENT_SECRET is not set")
        for attempt in range(2):
            headers = {
                "Client-ID": settings.IGDB_CLIENT_ID,
                "Authorization": f"Bearer {self._token(refresh=attempt > 0)}",
                "Content-Type": "text/plain",
            }
            try:
                data = http.request_json(url, headers=headers, data=body.encode(), min_interval=MIN_INTERVAL)
            except ProviderError as error:
                # An expired or revoked token: get a new one once.
                if error.status == 401 and attempt == 0:
                    continue
                raise
            return data if isinstance(data, list) else []
        return []

    def search(self, query: str, media_type: str) -> list[ExternalWork]:
        text = apicalypse_text(query)
        if not text:
            return []
        items = self._query(f'search "{text}"; fields {FIELDS}; limit {MAX_RESULTS};')
        results = [work for work in (self._parse(item) for item in items) if work]
        if len(results) < FEW_RESULTS:
            found = {work.external_id for work in results}
            results += [work for work in self._by_other_name(text) if work.external_id not in found]
        return results[:MAX_RESULTS]

    def _by_other_name(self, text: str) -> list[ExternalWork]:
        """Games whose title in another language (Polish ones included) contains the text."""
        names = self._query(f'fields game; where name ~ *"{text}"*; limit {MAX_RESULTS};', url=ALTERNATIVE_NAMES_API)
        ids = list(dict.fromkeys(n["game"] for n in names if isinstance(n, dict) and isinstance(n.get("game"), int)))
        if not ids:
            return []
        items = self._query(
            f"fields {FIELDS}; where id = ({','.join(map(str, ids))}); sort total_rating_count desc; limit {MAX_RESULTS};"
        )
        return [work for work in (self._parse(item) for item in items) if work]

    def fetch(self, external_id: str) -> ExternalWork:
        # The id was checked against id_pattern (digits only) before it got here.
        items = self._query(f"fields {FIELDS},summary; where id = {int(external_id)}; limit 1;")
        work = self._parse(items[0]) if items else None
        if work is None:
            raise NotFound()
        return work

    def series(self, external_id: str) -> tuple[str, list[ExternalWork]] | None:
        # A work's own series ("collection") is closer than its franchise, which may hold every spin-off.
        return self._group_of(external_id, ("collections", "franchises"), "first_release_date asc")

    def collection(self, query: str) -> tuple[str, list[ExternalWork]] | None:
        """The franchise of the game that matches the name best, its best known games first."""
        text = apicalypse_text(query)
        if not text:
            return None
        wanted = genre_names.normalize(text)
        items = self._query(f'search "{text}"; fields name; limit {MAX_RESULTS};')
        game_id = next(
            (g["id"] for g in items if isinstance(g, dict) and isinstance(g.get("id"), int)
             and wanted in genre_names.normalize(str(g.get("name") or ""))),
            None,
        )
        if game_id is None:
            # A title in another language: "Wiedźmin 3: Dziki Gon" is "The Witcher 3". It must start with
            # the name as a whole word, so "LEGO Gwiezdne Wojny" does not make LEGO the universe.
            names = self._query(
                f'fields game,name; where name ~ "{text}"*; limit {MAX_RESULTS};', url=ALTERNATIVE_NAMES_API
            )
            starts = re.compile(rf"^{re.escape(wanted)}(\W|$)")
            game_id = next(
                (n["game"] for n in names if isinstance(n, dict) and isinstance(n.get("game"), int)
                 and starts.match(genre_names.normalize(str(n.get("name") or "")))),
                None,
            )
        if game_id is None:
            return None
        return self._group_of(str(game_id), ("franchises", "collections"), "total_rating_count desc")

    def _group_of(self, game_id: str, fields: tuple[str, ...], order: str) -> tuple[str, list[ExternalWork]] | None:
        items = self._query(f"fields collections.name,franchises.name; where id = {int(game_id)}; limit 1;")
        game = items[0] if items and isinstance(items[0], dict) else {}
        for field in fields:
            group = next((g for g in game.get(field) or [] if isinstance(g, dict) and isinstance(g.get("id"), int)), None)
            if not group or not isinstance(group.get("name"), str):
                continue
            # Main games only: no DLCs, expansions, editions, ports or mods (they have a parent).
            games = self._query(
                f"fields {FIELDS}; where {field} = ({group['id']}) & parent_game = null & version_parent = null; "
                f"sort {order}; limit 30;"
            )
            works = [work for work in (self._parse(item) for item in games) if work]
            if works:
                return clean(group["name"]), works
        return None

    def by_creator(self, name: str, media_type: str) -> list[ExternalWork]:
        text = apicalypse_text(name)
        if not text:
            return []
        companies = self._query(f'fields developed; where name = "{text}"; limit 1;', url=COMPANIES_API)
        developed = companies[0].get("developed") if companies and isinstance(companies[0], dict) else None
        ids = [int(i) for i in developed or [] if isinstance(i, int)][:500]
        if not ids:
            return []
        items = self._query(
            f"fields {FIELDS}; where id = ({','.join(map(str, ids))}); sort total_rating_count desc; limit {MAX_RESULTS};"
        )
        return [work for work in (self._parse(item) for item in items) if work]

    def _genres(self) -> list[tuple[int, str]]:
        found = cache.get("external:igdb:genres")
        if found is None:
            items = self._query("fields id,name; limit 100;", url=GENRES_API)
            found = [
                (g["id"], clean(g["name"])) for g in items
                if isinstance(g, dict) and isinstance(g.get("id"), int) and isinstance(g.get("name"), str)
            ]
            cache.set("external:igdb:genres", found, settings.EXTERNAL_GENRE_CACHE_SECONDS)
        return found

    def popular(
        self, media_type: str, genres: list[str], filters: PopularFilters = NO_FILTERS
    ) -> list[ExternalWork] | None:
        where = f"total_rating_count > {MIN_RATINGS}"
        if filters.year_from:
            where += f" & first_release_date >= {_year_start(filters.year_from)}"
        if filters.year_to:
            where += f" & first_release_date < {_year_start(filters.year_to + 1)}"
        if genres:
            ids = genre_names.match_ids(self._genres(), genres)
            if not ids:
                return None
            where += f" & genres = ({','.join(str(int(i)) for i in ids)})"  # any of them
        items = self._query(f"fields {FIELDS}; where {where}; sort total_rating_count desc; limit {MAX_RESULTS};")
        return [work for work in (self._parse(item) for item in items) if work]

    def _parse(self, item) -> ExternalWork | None:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int):
            return None
        title = clean(item.get("name"))
        if not title:
            return None
        released = item.get("first_release_date")
        cover = (item.get("cover") or {}).get("image_id") if isinstance(item.get("cover"), dict) else None
        slug = item.get("slug")
        companies = [c for c in item.get("involved_companies") or [] if isinstance(c, dict)]
        developers = [c for c in companies if c.get("developer")] or companies
        return ExternalWork(
            source=self.source,
            external_id=str(item["id"]),
            media_type="game",
            title=title,
            release_date=(
                datetime.fromtimestamp(released, tz=timezone.utc).date()
                if isinstance(released, int) and 0 < released < 32503680000 else None
            ),
            creators=unique_names(
                ((c.get("company") or {}).get("name") for c in developers if isinstance(c.get("company"), dict)),
                MAX_CREATORS,
            ),
            genres=unique_names(
                (g.get("name") for g in item.get("genres") or [] if isinstance(g, dict)), MAX_GENRES
            ),
            cover_url=COVER.format(image_id=cover) if isinstance(cover, str) and IMAGE_ID.match(cover) else "",
            source_url=f"https://www.igdb.com/games/{slug}" if isinstance(slug, str) and SLUG.match(slug) else "",
            description=clean_text(item.get("summary")),
        )


def _year_start(year: int) -> int:
    """1 January of the year as a Unix time, the way IGDB stores dates."""
    return int(datetime(max(1970, min(year, 3000)), 1, 1, tzinfo=timezone.utc).timestamp())

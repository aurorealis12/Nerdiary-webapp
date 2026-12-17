"""Open Library: books and comics. No key; the User-Agent names the app and a contact (3 requests/s)."""

import re
from datetime import date

from . import genres as genre_names
from . import http
from .base import (
    MAX_CREATORS,
    MAX_RESULTS,
    NO_FILTERS,
    ExternalWork,
    NotFound,
    PopularFilters,
    Provider,
    clean,
    clean_text,
    parse_date,
    unique_names,
)

API = "https://openlibrary.org"
# Covers by cover id are not rate limited (ISBN lookups are), and they are meant to be linked.
COVER = "https://covers.openlibrary.org/b/id/{cover_id}-L.jpg"
MIN_INTERVAL = 0.34
SEARCH_FIELDS = "key,title,author_name,first_publish_year,cover_i,number_of_pages_median"
RECENT_YEARS = 10  # popular books without chosen years: published in the last ten years
MAX_PAGES = 100000
WORK_KEY = re.compile(r"^/works/(OL[1-9][0-9]{0,9}W)$")
SERIES_KEY = re.compile(r"^OL[1-9][0-9]{0,9}L$")
MAX_SERIES = 30
# Open Library subjects for our genre keys (providers/genres.py); others are tried as they are.
SUBJECTS = {
    "comedy": "humor",
    "science fiction": "science_fiction",
    "rpg": "role_playing_games",
    "history": "historical_fiction",
    "thriller": "thrillers",
}
SUBJECT = re.compile(r"^[a-z][a-z_]{1,40}$")


def _cover(cover_id) -> str:
    return COVER.format(cover_id=cover_id) if isinstance(cover_id, int) and cover_id > 0 else ""


class OpenLibraryProvider(Provider):
    source = "openlibrary"
    name = "Open Library"
    media_types = ("book", "comic")
    id_pattern = re.compile(r"OL[1-9][0-9]{0,9}W")

    def _get(self, path: str, params: dict | None = None):
        return http.request_json(f"{API}{path}", params=params, min_interval=MIN_INTERVAL)

    def series(self, external_id: str) -> tuple[str, list[ExternalWork]] | None:
        found = self._get("/search.json", {"q": f"key:/works/{external_id}", "fields": "series_key,series_name", "limit": 1})
        docs = found.get("docs") or [] if isinstance(found, dict) else []
        doc = docs[0] if docs and isinstance(docs[0], dict) else {}
        keys, names = doc.get("series_key") or [], doc.get("series_name") or []
        if not keys or not isinstance(keys[0], str) or not SERIES_KEY.match(keys[0]):
            return None
        name = clean(names[0]) if names and isinstance(names[0], str) else ""
        return self._series_books(keys[0], name, "book")

    def collection(self, query: str) -> tuple[str, list[ExternalWork]] | None:
        text = " ".join(re.sub(r'["\\]', " ", query).split())
        if not text:
            return None
        found = self._get("/search.json", {"q": f'series_name:"{text}"', "fields": "series_key,series_name", "limit": 1})
        docs = found.get("docs") or [] if isinstance(found, dict) else []
        doc = docs[0] if docs and isinstance(docs[0], dict) else {}
        keys, names = doc.get("series_key") or [], doc.get("series_name") or []
        if not keys or not isinstance(keys[0], str) or not SERIES_KEY.match(keys[0]):
            return None
        name = clean(names[0]) if names and isinstance(names[0], str) else text
        return self._series_books(keys[0], name, "book")

    def _series_books(self, key: str, name: str, media_type: str) -> tuple[str, list[ExternalWork]] | None:
        data = self._get(
            "/search.json",
            {"q": f"series_key:{key}", "fields": f"{SEARCH_FIELDS},series_position", "limit": MAX_SERIES},
        )
        docs = [d for d in data.get("docs") or [] if isinstance(d, dict)] if isinstance(data, dict) else []

        def position(doc):
            text = (doc.get("series_position") or [""])[0]
            try:
                return float(text)
            except (TypeError, ValueError):
                return None

        # Box sets ("1-7") are not books of the series; books without a number go last, by year.
        docs = [d for d in docs if "-" not in str((d.get("series_position") or [""])[0])]
        docs.sort(key=lambda d: (position(d) is None, position(d) or 0, d.get("first_publish_year") or 9999))
        works = [w for w in (self._parse_search(d, media_type) for d in docs) if w]
        return (name, works) if name and len(works) > 1 else None

    def search(self, query: str, media_type: str) -> list[ExternalWork]:
        data = self._get("/search.json", {"q": query, "fields": SEARCH_FIELDS, "limit": MAX_RESULTS})
        results = []
        for item in (data.get("docs") or [])[:MAX_RESULTS]:
            work = self._parse_search(item, media_type)
            if work:
                results.append(work)
        return results

    def fetch(self, external_id: str) -> ExternalWork:
        data = self._get(f"/works/{external_id}.json")
        if not isinstance(data, dict) or data.get("type", {}).get("key") == "/type/redirect":
            raise NotFound()
        title = clean(data.get("title"))
        if not title:
            raise NotFound()
        description = data.get("description")
        if isinstance(description, dict):
            description = description.get("value")
        covers = [c for c in data.get("covers") or [] if isinstance(c, int) and c > 0]
        work = ExternalWork(
            source=self.source,
            external_id=external_id,
            media_type="book",
            title=title,
            release_date=parse_date(data.get("first_publish_date")),
            cover_url=_cover(covers[0]) if covers else "",
            source_url=f"https://openlibrary.org/works/{external_id}",
            description=clean_text(description),
        )
        # The work record has only author keys; one search request gives the names and the year.
        found = self._get("/search.json", {"q": f"key:/works/{external_id}", "fields": SEARCH_FIELDS, "limit": 1})
        docs = found.get("docs") or [] if isinstance(found, dict) else []
        if docs and isinstance(docs[0], dict):
            work.creators = unique_names(docs[0].get("author_name") or [], MAX_CREATORS)
            # The earliest edition's year; the work's own date is often a later edition.
            work.release_date = parse_date(docs[0].get("first_publish_year")) or work.release_date
            work.cover_url = work.cover_url or _cover(docs[0].get("cover_i"))
            work.pages = _pages(docs[0].get("number_of_pages_median"))
        return work

    def by_creator(self, name: str, media_type: str) -> list[ExternalWork]:
        # Sorted by the number of editions: the best known books first.
        data = self._get(
            "/search.json", {"author": name, "sort": "editions", "fields": SEARCH_FIELDS, "limit": MAX_RESULTS}
        )
        items = data.get("docs") or [] if isinstance(data, dict) else []
        # The author search also finds similar names ("Herbert" for "Frank Herbert").
        wanted = genre_names.normalize(name)
        works = [w for w in (self._parse_search(item, media_type) for item in items[:MAX_RESULTS]) if w]
        return [w for w in works if any(genre_names.normalize(c) == wanted for c in w.creators)]

    def popular(
        self, media_type: str, genres: list[str], filters: PopularFilters = NO_FILTERS
    ) -> list[ExternalWork] | None:
        if media_type == "comic":
            subject = "comics"  # Open Library has too few comics of one genre to ask for them
        elif genres:
            subject = SUBJECTS.get(genres[0], genres[0].replace(" ", "_"))
        else:
            subject = None
        if subject and not SUBJECT.match(subject):
            return None
        year_from, year_to = filters.year_from, filters.year_to
        if not year_from and not year_to:
            # Without years, the most read books of all time are 19th century classics: newer ones first.
            year_from = date.today().year - RECENT_YEARS
        parts = [f"subject_key:{subject}"] if subject else []
        parts.append(f"first_publish_year:[{year_from or '*'} TO {year_to or '*'}]")
        if filters.pages_min or filters.pages_max:
            parts.append(f"number_of_pages_median:[{filters.pages_min or 0} TO {filters.pages_max or MAX_PAGES}]")
        # Sorted by how many people have the book on their reading log: popular among readers today.
        data = self._get(
            "/search.json",
            {"q": " AND ".join(parts), "sort": "readinglog", "fields": SEARCH_FIELDS, "limit": MAX_RESULTS},
        )
        docs = data.get("docs") or [] if isinstance(data, dict) else []
        return [w for w in (self._parse_search(item, media_type) for item in docs[:MAX_RESULTS]) if w]

    def _parse_search(self, item, media_type: str) -> ExternalWork | None:
        if not isinstance(item, dict):
            return None
        match = WORK_KEY.match(item.get("key") or "")
        title = clean(item.get("title"))
        if not match or not title:
            return None
        external_id = match.group(1)
        return ExternalWork(
            source=self.source,
            external_id=external_id,
            media_type=media_type if media_type in self.media_types else "book",
            title=title,
            release_date=parse_date(item.get("first_publish_year")),
            creators=unique_names(item.get("author_name") or [], MAX_CREATORS),
            cover_url=_cover(item.get("cover_i")),
            source_url=f"https://openlibrary.org/works/{external_id}",
            pages=_pages(item.get("number_of_pages_median")),
        )


def _pages(value) -> int | None:
    return value if isinstance(value, int) and 0 < value < MAX_PAGES else None

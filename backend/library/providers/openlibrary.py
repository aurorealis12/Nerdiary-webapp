"""Open Library: books and comics. No key; the User-Agent names the app and a contact (3 requests/s)."""

import re

from . import genres as genre_names
from . import http
from .base import (
    MAX_CREATORS,
    MAX_RESULTS,
    ExternalWork,
    NotFound,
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
SEARCH_FIELDS = "key,title,author_name,first_publish_year,cover_i"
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

    def popular(self, media_type: str, genres: list[str]) -> list[ExternalWork] | None:
        if not genres and media_type != "comic":
            # Books people are reading now.
            data = self._get("/trending/daily.json", {"limit": MAX_RESULTS})
            items = data.get("works") or [] if isinstance(data, dict) else []
            return [w for w in (self._parse_search(item, media_type) for item in items[:MAX_RESULTS]) if w]
        if media_type == "comic":
            subject = "comics"  # Open Library has too few comics of one genre to ask for them
        else:
            subject = SUBJECTS.get(genres[0], genres[0].replace(" ", "_"))
        if not SUBJECT.match(subject):
            return None
        # A subject's works come sorted by the number of editions: the well-known ones first.
        data = self._get(f"/subjects/{subject}.json", {"limit": MAX_RESULTS})
        items = data.get("works") or [] if isinstance(data, dict) else []
        results = []
        for item in items[:MAX_RESULTS]:
            if not isinstance(item, dict):
                continue
            item = {
                **item,
                "author_name": [a.get("name") for a in item.get("authors") or [] if isinstance(a, dict)],
                "cover_i": item.get("cover_id"),
            }
            work = self._parse_search(item, media_type)
            if work:
                results.append(work)
        return results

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
        )

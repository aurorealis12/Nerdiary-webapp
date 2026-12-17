"""TMDB: films and series. This product uses the TMDB API but is not endorsed or certified by TMDB."""

import re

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
    PopularFilters,
    Provider,
    ProviderDisabled,
    clean,
    clean_text,
    parse_date,
    unique_names,
)

API = "https://api.themoviedb.org/3"
LANGUAGE = "pl-PL"
POSTER = "https://image.tmdb.org/t/p/w500{path}"
POSTER_PATH = re.compile(r"^/[A-Za-z0-9_-]+\.(jpg|jpeg|png|webp)$")

# TMDB ids are separate for films and series, so ours says which one: "movie:550", "tv:1399".
KIND_BY_TYPE = {"movie": "movie", "series": "tv"}
TYPE_BY_KIND = {kind: media_type for media_type, kind in KIND_BY_TYPE.items()}
# "Diuna – Kolekcja", "Star Wars Collection": the name without the word "collection".
COLLECTION_SUFFIX = re.compile(r"\s*[-–]?\s*(kolekcja|collection)\s*$", re.IGNORECASE)
# TMDB TV genres: News, Reality, Soap, Talk.
TV_GENRES_LEFT_OUT = (10763, 10764, 10766, 10767)


class TMDBProvider(Provider):
    source = "tmdb"
    name = "TMDB"
    media_types = ("movie", "series")
    id_pattern = re.compile(r"(movie|tv):[1-9][0-9]{0,9}")

    @classmethod
    def enabled(cls) -> bool:
        return bool(settings.TMDB_API_KEY)

    def _get(self, path: str, params: dict):
        key = settings.TMDB_API_KEY
        if not key:
            raise ProviderDisabled("TMDB_API_KEY is not set")
        headers = {}
        params = dict(params)
        # A v4 read access token is long; a v3 key is 32 characters and goes in the query.
        if len(key) > 40:
            headers["Authorization"] = f"Bearer {key}"
        else:
            params["api_key"] = key
        return http.request_json(f"{API}{path}", params=params, headers=headers)

    def search(self, query: str, media_type: str) -> list[ExternalWork]:
        kind = KIND_BY_TYPE[media_type]
        data = self._get(f"/search/{kind}", {"query": query, "language": LANGUAGE, "include_adult": "false"})
        results = []
        for item in (data.get("results") or [])[:MAX_RESULTS]:
            work = self._parse(kind, item)
            if work:
                results.append(work)
        return results

    def fetch(self, external_id: str) -> ExternalWork:
        kind, tmdb_id = external_id.split(":")
        data = self._get(f"/{kind}/{tmdb_id}", {"language": LANGUAGE, "append_to_response": "credits"})
        work = self._parse(kind, data, details=True)
        if work is None:
            raise http.ProviderError("TMDB sent a work without a title")
        if not work.description:
            # Many works have no Polish overview yet: the English one is better than nothing.
            english = self._get(f"/{kind}/{tmdb_id}", {"language": "en-US"})
            work.description = clean_text(english.get("overview"))
        return work

    def series(self, external_id: str) -> tuple[str, list[ExternalWork]] | None:
        kind, tmdb_id = external_id.split(":")
        if kind != "movie":
            return None  # TMDB groups films only
        data = self._get(f"/movie/{tmdb_id}", {"language": LANGUAGE})
        found = data.get("belongs_to_collection") if isinstance(data, dict) else None
        if not isinstance(found, dict) or not isinstance(found.get("id"), int):
            return None
        return self._collection(found["id"])

    def collection(self, query: str) -> tuple[str, list[ExternalWork]] | None:
        data = self._get("/search/collection", {"query": query, "language": LANGUAGE, "include_adult": "false"})
        wanted = genre_names.normalize(query)
        for item in data.get("results") or []:
            if isinstance(item, dict) and isinstance(item.get("id"), int) and wanted in genre_names.normalize(
                str(item.get("name") or "")
            ):
                return self._collection(item["id"])
        return None

    def _collection(self, collection_id: int) -> tuple[str, list[ExternalWork]] | None:
        data = self._get(f"/collection/{int(collection_id)}", {"language": LANGUAGE})
        name = COLLECTION_SUFFIX.sub("", clean(data.get("name")) or "") if isinstance(data, dict) else ""
        parts = [p for p in data.get("parts") or [] if isinstance(p, dict)] if isinstance(data, dict) else []
        parts.sort(key=lambda part: part.get("release_date") or "9999")  # not released yet: last
        works = [w for w in (self._parse("movie", part) for part in parts[:30]) if w]
        return (name, works) if name and works else None

    def by_creator(self, name: str, media_type: str) -> list[ExternalWork]:
        people = self._get("/search/person", {"query": name, "language": LANGUAGE, "include_adult": "false"})
        wanted = genre_names.normalize(name)
        person = next(
            (p for p in people.get("results") or []
             if isinstance(p, dict) and isinstance(p.get("id"), int)
             and genre_names.normalize(str(p.get("name") or "")) == wanted),
            None,
        )
        if person is None:
            return []
        credits = self._get(f"/person/{person['id']}/combined_credits", {"language": LANGUAGE})
        # The roles we store as creators: directors of films, creators of series.
        crew = [
            item for item in credits.get("crew") or []
            if isinstance(item, dict) and item.get("job") in ("Director", "Creator")
            and item.get("media_type") in TYPE_BY_KIND
        ]
        crew.sort(key=lambda item: -(item.get("vote_count") or 0))
        results, seen = [], set()
        for item in crew:
            work = self._parse(item["media_type"], item)
            if work and work.external_id not in seen:
                seen.add(work.external_id)
                results.append(work)
            if len(results) >= MAX_RESULTS:
                break
        return results

    def _genres(self, kind: str) -> list[tuple[int, str]]:
        """TMDB's genre list (Polish and English names), kept for a day."""
        cache_key = f"external:tmdb:genres:{kind}"
        found = cache.get(cache_key)
        if found is None:
            found = []
            for language in (LANGUAGE, "en-US"):
                data = self._get(f"/genre/{kind}/list", {"language": language})
                found += [
                    (g["id"], clean(g["name"])) for g in data.get("genres") or []
                    if isinstance(g, dict) and isinstance(g.get("id"), int) and isinstance(g.get("name"), str)
                ]
            cache.set(cache_key, found, settings.EXTERNAL_GENRE_CACHE_SECONDS)
        return found

    def popular(
        self, media_type: str, genres: list[str], filters: PopularFilters = NO_FILTERS
    ) -> list[ExternalWork] | None:
        kind = KIND_BY_TYPE[media_type]
        # Enough votes, so the list is not daily soaps without a Polish title.
        params = {
            "language": LANGUAGE, "sort_by": "popularity.desc", "include_adult": "false", "vote_count.gte": 100,
        }
        if kind == "tv":
            # Not talk shows, news, reality shows and soaps, which top the daily popularity.
            params["without_genres"] = ",".join(str(g) for g in TV_GENRES_LEFT_OUT)
        if genres:
            ids = genre_names.match_ids(self._genres(kind), genres)
            if not ids:
                return None
            params["with_genres"] = "|".join(str(i) for i in ids)  # any of them
        date_field = "primary_release_date" if kind == "movie" else "first_air_date"
        if filters.year_from:
            params[f"{date_field}.gte"] = f"{filters.year_from:04d}-01-01"
        if filters.year_to:
            params[f"{date_field}.lte"] = f"{filters.year_to:04d}-12-31"
        data = self._get(f"/discover/{kind}", params)
        return [w for w in (self._parse(kind, item) for item in (data.get("results") or [])[:MAX_RESULTS]) if w]

    def _parse(self, kind: str, item: dict, details: bool = False) -> ExternalWork | None:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int):
            return None
        is_movie = kind == "movie"
        title = clean(item.get("title") if is_movie else item.get("name"))
        if not title:
            return None
        original = clean(item.get("original_title") if is_movie else item.get("original_name"))
        poster = item.get("poster_path")
        work = ExternalWork(
            source=self.source,
            external_id=f"{kind}:{item['id']}",
            media_type=TYPE_BY_KIND[kind],
            title=title,
            original_title="" if original == title else original,
            release_date=parse_date(item.get("release_date") if is_movie else item.get("first_air_date")),
            cover_url=POSTER.format(path=poster) if isinstance(poster, str) and POSTER_PATH.match(poster) else "",
            source_url=f"https://www.themoviedb.org/{kind}/{item['id']}",
            description=clean_text(item.get("overview")),
        )
        if details:
            work.genres = unique_names(
                (genre.get("name") for genre in item.get("genres") or [] if isinstance(genre, dict)), MAX_GENRES
            )
            work.creators = unique_names(self._creators(kind, item), MAX_CREATORS)
        return work

    def _creators(self, kind: str, item: dict):
        if kind == "tv":
            for person in item.get("created_by") or []:
                if isinstance(person, dict):
                    yield person.get("name")
        crew = (item.get("credits") or {}).get("crew") or []
        for person in crew:
            if isinstance(person, dict) and person.get("job") == "Director":
                yield person.get("name")

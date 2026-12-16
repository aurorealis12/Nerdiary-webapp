"""MusicBrainz: albums (release groups). No key; 1 request per second with a named User-Agent.

The same parsing as `import_albums`, so an album looks the same whichever way it was added.
Covers are links to the Cover Art Archive, never downloaded.
"""

import re
import time

from library.management.commands.import_albums import (
    cover_link,
    extract_artist_names,
    extract_genre_names,
    map_music_kind,
)

from . import http
from .base import MAX_RESULTS, ExternalWork, Provider, ProviderError, clean, parse_date

API = "https://musicbrainz.org/ws/2/release-group"
MIN_INTERVAL = 1.0
RETRY_AFTER = 1.1
UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
LUCENE_SPECIAL = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')


def lucene_text(value: str) -> str:
    """The search text with Lucene operators escaped, so it is searched as plain words."""
    return LUCENE_SPECIAL.sub(r"\\\1", " ".join(value.split()))


class MusicBrainzProvider(Provider):
    source = "musicbrainz"
    name = "MusicBrainz"
    media_types = ("music",)
    id_pattern = re.compile(UUID)

    def _get(self, path: str, params: dict):
        for attempt in range(2):
            try:
                return http.request_json(f"{API}{path}", params={**params, "fmt": "json"}, min_interval=MIN_INTERVAL)
            except ProviderError as error:
                # 503: MusicBrainz is busy (its whole server, or our 1 request per second); it asks
                # to try again after a second. Only once, so a page never waits long.
                if error.status != 503 or attempt:
                    raise
                time.sleep(RETRY_AFTER)
        return None

    def search(self, query: str, media_type: str) -> list[ExternalWork]:
        data = self._get("", {"query": lucene_text(query), "limit": MAX_RESULTS})
        groups = data.get("release-groups") or [] if isinstance(data, dict) else []
        return [work for work in (self._parse(group) for group in groups[:MAX_RESULTS]) if work]

    def fetch(self, external_id: str) -> ExternalWork:
        data = self._get(f"/{external_id}", {"inc": "artist-credits genres"})
        work = self._parse(data)
        if work is None:
            raise http.NotFound()
        return work

    def _parse(self, group) -> ExternalWork | None:
        if not isinstance(group, dict):
            return None
        group_id = group.get("id")
        title = clean(group.get("title"))
        if not isinstance(group_id, str) or not re.fullmatch(UUID, group_id) or not title:
            return None
        return ExternalWork(
            source=self.source,
            external_id=group_id,
            media_type="music",
            title=title,
            release_date=parse_date(group.get("first-release-date")),
            creators=extract_artist_names(group),
            # Genre associations are MusicBrainz supplementary data (CC BY-NC-SA), see EXTERNAL_SOURCES.md.
            genres=extract_genre_names({"genres": group.get("genres")}),
            cover_url=cover_link(None, group_id),
            source_url=f"https://musicbrainz.org/release-group/{group_id}",
            kind=map_music_kind({"release-group": group}),
        )

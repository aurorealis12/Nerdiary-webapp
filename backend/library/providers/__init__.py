"""External catalogue sources. Each one has the same interface: `search(query, media_type)` and
`fetch(external_id)`. See EXTERNAL_SOURCES.md for what may be stored and the required attributions."""

from .base import ExternalWork, NotFound, Provider, ProviderDisabled, ProviderError
from .igdb import IGDBProvider
from .musicbrainz import MusicBrainzProvider
from .openlibrary import OpenLibraryProvider
from .tmdb import TMDBProvider

PROVIDERS: dict[str, type[Provider]] = {
    provider.source: provider
    for provider in (TMDBProvider, IGDBProvider, OpenLibraryProvider, MusicBrainzProvider)
}

# The source asked for each media type in "Znajdź w internecie".
SOURCE_BY_TYPE = {
    "movie": "tmdb",
    "series": "tmdb",
    "game": "igdb",
    "book": "openlibrary",
    "comic": "openlibrary",
    "music": "musicbrainz",
}


def get_provider(source: str) -> Provider | None:
    provider = PROVIDERS.get(source)
    return provider() if provider else None


__all__ = [
    "PROVIDERS", "SOURCE_BY_TYPE", "get_provider",
    "ExternalWork", "NotFound", "Provider", "ProviderDisabled", "ProviderError",
]

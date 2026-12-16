"""Matching our genre names (Polish from TMDB, English from IGDB and MusicBrainz, or added by hand)
with the genres of each source. Every name is turned into a common English key first."""

import re
import unicodedata

MAX_GENRES = 5

# Polish and other spellings of the same genre -> one key.
ALIASES = {
    "akcja": "action",
    "przygodowy": "adventure",
    "przygoda": "adventure",
    "fantastyka": "fantasy",
    "sci-fi": "science fiction",
    "scifi": "science fiction",
    "fantastyka naukowa": "science fiction",
    "kryminal": "crime",
    "kryminalny": "crime",
    "dramat": "drama",
    "komedia": "comedy",
    "humor": "comedy",
    "romans": "romance",
    "tajemnica": "mystery",
    "historyczny": "history",
    "historia": "history",
    "animacja": "animation",
    "dokumentalny": "documentary",
    "familijny": "family",
    "wojenny": "war",
    "muzyczny": "music",
    "role-playing (rpg)": "rpg",
    "role-playing": "rpg",
    "strategia": "strategy",
    "przygodowa": "adventure",
}


def normalize(name: str) -> str:
    """Lower case, no accents, single spaces."""
    # "ł" has no decomposition, so it would be dropped instead of becoming "l".
    text = name.replace("ł", "l").replace("Ł", "L")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(text.lower().split())


def key(name: str) -> str:
    text = normalize(name)
    return ALIASES.get(text, text)


def keys_of_source_name(name: str) -> set[str]:
    """A source's genre may join two: "Akcja i Przygoda", "Sci-Fi & Fantasy", "Real Time Strategy (RTS)"."""
    result = {key(name)}
    for part in re.split(r"\s+(?:&|i|and)\s+", name):
        result.add(key(part))
    inside = re.search(r"\(([^)]+)\)", name)
    if inside:
        result.add(key(inside.group(1)))
    return result


def wanted_keys(names) -> list[str]:
    """The keys of the genres a user chose (at most MAX_GENRES, each a short text)."""
    result = []
    for name in names or []:
        if isinstance(name, str) and 0 < len(name) <= 50:
            k = key(name)
            if k and k not in result:
                result.append(k)
        if len(result) >= MAX_GENRES:
            break
    return result


def match_ids(source_genres: list[tuple[int, str]], wanted: list[str]) -> list[int]:
    """Ids of the source's genres that match any wanted key."""
    ids = []
    for genre_id, name in source_genres:
        if keys_of_source_name(name) & set(wanted) and genre_id not in ids:
            ids.append(genre_id)
    return ids

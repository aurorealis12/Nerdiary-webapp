import re
from dataclasses import asdict, dataclass, field
from datetime import date

MAX_RESULTS = 10
MAX_CREATORS = 10
MAX_GENRES = 10
MAX_DESCRIPTION = 5000


class ProviderError(Exception):
    """The source did not answer, answered with an error, or sent something we cannot use."""

    def __init__(self, message: str = "", status: int | None = None):
        super().__init__(message)
        self.status = status


class NotFound(ProviderError):
    pass


class ProviderDisabled(ProviderError):
    """The key for this source is not set in .env."""


@dataclass
class ExternalWork:
    """What a source tells us about one work. Only some of it is saved, see EXTERNAL_SOURCES.md."""

    source: str
    external_id: str
    media_type: str
    title: str
    original_title: str = ""
    release_date: date | None = None
    creators: list[str] = field(default_factory=list)
    genres: list[str] = field(default_factory=list)
    cover_url: str = ""
    # A link to the work's page at the source (the "clear path to the source" the terms ask for).
    source_url: str = ""
    # Never saved: shown live on the work page.
    description: str = ""
    # Music only: album, ep, single...
    kind: str = ""
    # Books only: the median page count of the editions (Open Library).
    pages: int | None = None

    def to_cache(self) -> dict:
        data = asdict(self)
        data["release_date"] = self.release_date.isoformat() if self.release_date else None
        return data

    @classmethod
    def from_cache(cls, data: dict) -> "ExternalWork":
        data = dict(data)
        if data.get("release_date"):
            data["release_date"] = date.fromisoformat(data["release_date"])
        return cls(**data)


@dataclass(frozen=True)
class PopularFilters:
    """Narrows the popular works at the source. A source uses what it can and ignores the rest."""

    year_from: int | None = None
    year_to: int | None = None
    pages_min: int | None = None  # books only
    pages_max: int | None = None

    def key(self) -> str:
        return f"{self.year_from}-{self.year_to}-{self.pages_min}-{self.pages_max}"


NO_FILTERS = PopularFilters()


class Provider:
    """One external source. Subclasses set the class attributes and implement both methods."""

    source: str = ""
    name: str = ""
    media_types: tuple[str, ...] = ()
    # The shape of a valid external id. Ids are checked before they are put into any address.
    id_pattern: re.Pattern = re.compile(r"^$")

    @classmethod
    def enabled(cls) -> bool:
        return True

    def valid_id(self, external_id: str) -> bool:
        return bool(isinstance(external_id, str) and self.id_pattern.fullmatch(external_id))

    def search(self, query: str, media_type: str) -> list[ExternalWork]:
        """At most MAX_RESULTS works. `description` may be empty in search results."""
        raise NotImplementedError

    def fetch(self, external_id: str) -> ExternalWork:
        """Everything about one work, including the description. Raises NotFound."""
        raise NotImplementedError

    def series(self, external_id: str) -> tuple[str, list[ExternalWork]] | None:
        """The series the work belongs to at the source: (its name, its works in order), or None."""
        return None

    def collection(self, query: str) -> tuple[str, list[ExternalWork]] | None:
        """A series found by its name, like series(); None when the source has none of that name."""
        return None

    def by_creator(self, name: str, media_type: str) -> list[ExternalWork]:
        """Other works of a creator (author, director, band, studio), the best known first."""
        return []

    def popular(
        self, media_type: str, genres: list[str], filters: PopularFilters = NO_FILTERS
    ) -> list[ExternalWork] | None:
        """The most popular works, of the given genres (keys from genres.py) when there are any.

        None when the source cannot answer: it has no popularity, or none of the genres.
        """
        return None


def clean(value, limit: int = 255) -> str:
    """A single line of text, cut to the column length."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def clean_text(value, limit: int = MAX_DESCRIPTION) -> str:
    """A longer text: keeps paragraphs, drops other whitespace noise."""
    if not isinstance(value, str):
        return ""
    paragraphs = [" ".join(part.split()) for part in value.replace("\r\n", "\n").split("\n\n")]
    return "\n\n".join(part for part in paragraphs if part)[:limit]


def unique_names(names, limit: int) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for name in names:
        name = clean(name, 100)
        if name and name.lower() not in seen:
            seen.add(name.lower())
            result.append(name)
        if len(result) >= limit:
            break
    return result


def parse_date(raw) -> date | None:
    """Turns 'YYYY-MM-DD', 'YYYY-MM' or 'YYYY' into a date, or None."""
    if isinstance(raw, int):
        raw = str(raw)
    if not raw or not isinstance(raw, str):
        return None
    parts = raw.strip()[:10].split("-")
    try:
        if len(parts) == 3:
            return date(int(parts[0]), int(parts[1]), int(parts[2]))
        if len(parts) == 2:
            return date(int(parts[0]), int(parts[1]), 1)
        if len(parts) == 1 and len(parts[0]) == 4:
            return date(int(parts[0]), 1, 1)
    except ValueError:
        return None
    return None

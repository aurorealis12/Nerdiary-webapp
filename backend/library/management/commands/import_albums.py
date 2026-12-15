"""Imports albums from a MusicBrainz "release" JSON dump (one JSON object per line).

The dump is read as a stream, line by line, and can stay compressed (.gz, .bz2, .xz), so a
huge file never has to fit in memory or be unpacked first. Only the core data of MusicBrainz is
used (CC0): titles, artists, dates, labels, tracks and the curated genres. User supplied
annotations and tags are not imported, and the covers are optional. See MUSIC_IMPORT.md.
"""

import bz2
import gzip
import io
import json
import lzma
import re
import time
import uuid
from collections import Counter, OrderedDict
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, reset_queries, transaction
from django.db.models import Q
from django.utils.text import slugify
from PIL import Image, UnidentifiedImageError

from library.models import Credit, Genre, MusicDetails, Person, Track, Work

# Limits that protect the memory, the database and the disk from strange records.
MAX_LINE_CHARS = 5_000_000
MAX_TRACKS = 300
MAX_ARTISTS = 10
MAX_GENRES = 10
MAX_COVER_BYTES = 5 * 1024 * 1024  # the same limit as for covers sent through the API
MAX_COVER_SIDE = 5000  # pixels
PERSON_CACHE_SIZE = 5000
MAX_CONSECUTIVE_FAILURES = 20
PROGRESS_EVERY = 5000
RESET_QUERIES_EVERY = 500

USER_AGENT = "Nerdiary/1.0 (+https://github.com/aurorealis12/Nerdiary-webapp)"
COVER_IMAGE_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}

# Control characters, among them NUL, which PostgreSQL refuses in text. Tab and newline stay.
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(value, limit: int) -> str:
    """A safe, trimmed string that fits the column, or an empty one for anything else."""
    if not isinstance(value, str):
        return ""
    return CONTROL_CHARS.sub("", value).strip()[:limit]


def parse_uuid(value) -> str | None:
    """The identifier in the canonical form, or None. It ends up in a URL, so it must be a UUID."""
    if not isinstance(value, str):
        return None
    try:
        return str(uuid.UUID(value.strip()))
    except ValueError:
        return None


def parse_release_date(raw_date):
    """Turns 'YYYY-MM-DD', 'YYYY-MM' or 'YYYY' into a date, or None."""
    if not raw_date or not isinstance(raw_date, str):
        return None
    parts = raw_date.strip().split("-")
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


def extract_label_name(item: dict) -> str:
    label_info = item.get("label-info")
    if isinstance(label_info, list):
        for info in label_info:
            label = info.get("label") if isinstance(info, dict) else None
            if isinstance(label, dict):
                name = clean(label.get("name"), 255)
                if name:
                    return name
    label = item.get("label")
    if isinstance(label, dict):
        return clean(label.get("name"), 255)
    return clean(label, 255)


def map_music_kind(item: dict) -> str:
    """Maps the type of a release in MusicBrainz to MusicDetails.Kind."""
    group = item.get("release-group") if isinstance(item.get("release-group"), dict) else {}
    primary = clean(group.get("primary-type") or item.get("kind"), 50).lower()
    secondary = {
        clean(value, 50).lower()
        for value in (group.get("secondary-types") if isinstance(group.get("secondary-types"), list) else [])
    }

    for kind in (MusicDetails.Kind.LIVE, MusicDetails.Kind.COMPILATION, MusicDetails.Kind.SOUNDTRACK):
        if kind in secondary or primary == kind:
            return kind
    return {
        "album": MusicDetails.Kind.ALBUM,
        "ep": MusicDetails.Kind.EP,
        "single": MusicDetails.Kind.SINGLE,
    }.get(primary, MusicDetails.Kind.ALBUM)


def extract_artist_names(item: dict) -> list[str]:
    names: list[str] = []
    credits = item.get("artist-credit")
    if not isinstance(credits, list):
        return names
    for entry in credits:
        if not isinstance(entry, dict):
            continue
        artist = entry.get("artist") if isinstance(entry.get("artist"), dict) else {}
        name = clean(artist.get("name") or entry.get("name"), 255)
        if name and name.lower() not in [existing.lower() for existing in names]:
            names.append(name)
            if len(names) >= MAX_ARTISTS:
                break
    return names


def extract_genre_names(item: dict) -> list[str]:
    """Only the `genres` field, which is a curated list. Free tags ("seen live") are ignored."""
    sources = [item.get("genres")]
    group = item.get("release-group")
    if isinstance(group, dict):
        sources.append(group.get("genres"))

    names: list[str] = []
    for entries in sources:
        if not isinstance(entries, list):
            continue
        for entry in entries:
            name = clean(entry.get("name") if isinstance(entry, dict) else entry, 255)
            if name and name.lower() not in [existing.lower() for existing in names]:
                names.append(name.capitalize() if name.islower() else name)
                if len(names) >= MAX_GENRES:
                    return names
    return names


def extract_tracks(item: dict) -> list[tuple[int, str, int | None]]:
    """(number, title, seconds) of every track. Discs continue the numbering (1..N)."""
    tracks: list[tuple[int, str, int | None]] = []
    media = item.get("media")
    if not isinstance(media, list):
        return tracks

    next_number = 1
    for medium in media:
        raw_tracks = medium.get("tracks") if isinstance(medium, dict) else None
        if not isinstance(raw_tracks, list):
            continue
        for track in raw_tracks:
            if not isinstance(track, dict):
                continue
            title = clean(track.get("title"), 255)
            if not title:
                continue
            if len(tracks) >= MAX_TRACKS:
                return tracks

            position = track.get("position")
            number = position if isinstance(position, int) and position >= next_number else next_number
            next_number = number + 1

            length = track.get("length")
            if length is None and isinstance(track.get("recording"), dict):
                length = track["recording"].get("length")
            seconds = None
            if isinstance(length, (int, float)) and not isinstance(length, bool) and length >= 0:
                seconds = int(round(length / 1000))
            tracks.append((number, title, seconds))
    return tracks


def open_text(path: Path):
    opener = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}.get(path.suffix.lower(), open)
    return opener(path, "rt", encoding="utf-8", errors="replace")


def read_lines(handle):
    """Yields (line number, text). A line longer than the limit gives None and is skipped."""
    number = 0
    while True:
        text = handle.readline(MAX_LINE_CHARS + 1)
        if not text:
            return
        number += 1
        if len(text) > MAX_LINE_CHARS and not text.endswith("\n"):
            while True:  # throw the rest of the line away without holding it in memory
                rest = handle.readline(1_000_000)
                if not rest or rest.endswith("\n"):
                    break
            yield number, None
            continue
        yield number, text


class PersonResolver:
    """Finds or creates a person by name. Keeps only a few thousand ids, not every person."""

    def __init__(self, size: int = PERSON_CACHE_SIZE):
        self.size = size
        self.cache: OrderedDict[str, int] = OrderedDict()

    def clear(self):
        self.cache.clear()

    def get(self, name: str, create: bool = True) -> int | None:
        key = name.lower()
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]

        # Imported artists have the whole name in first_name, people added by hand have it split.
        first, _, last = name.rpartition(" ")
        query = Q(first_name__iexact=name, last_name="")
        if first:
            query |= Q(first_name__iexact=first, last_name__iexact=last)
        person_id = Person.objects.filter(query).order_by("id").values_list("id", flat=True).first()
        if person_id is None and create:
            person_id = Person.objects.create(first_name=name, last_name="").id
        if person_id is not None:
            self.cache[key] = person_id
            if len(self.cache) > self.size:
                self.cache.popitem(last=False)
        return person_id


class GenreResolver:
    def __init__(self):
        self.cache: dict[str, int] = {}

    def clear(self):
        self.cache.clear()

    def get(self, name: str) -> int:
        key = name.lower()
        if key not in self.cache:
            genre_id = Genre.objects.filter(name__iexact=name).values_list("id", flat=True).first()
            self.cache[key] = genre_id or Genre.objects.create(name=name).id
        return self.cache[key]


def is_allowed_cover_url(url: str) -> bool:
    """Covers come only from the Cover Art Archive and the Internet Archive, over https."""
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (
        host == "coverartarchive.org" or host == "archive.org" or host.endswith(".archive.org")
    )


class SafeRedirects(HTTPRedirectHandler):
    """The archive redirects to its storage servers. Any other address is refused."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_allowed_cover_url(newurl):
            raise URLError(f"redirect to an address that is not allowed: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_image_bytes(url: str, timeout: float) -> tuple[bytes | None, str, bool]:
    """(data, problem, not_found). The answer is read only up to the size limit."""
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "image/*"})
    try:
        with build_opener(SafeRedirects).open(request, timeout=timeout) as response:
            data = response.read(MAX_COVER_BYTES + 1)
    except HTTPError as error:
        return None, f"HTTP {error.code}", error.code == 404
    except (URLError, TimeoutError, OSError) as error:
        return None, f"network error: {error}", False
    if not data:
        return None, "empty answer", False
    if len(data) > MAX_COVER_BYTES:
        return None, "the image is too large", False
    return data, "", False


def detect_image_extension(data: bytes) -> str | None:
    """'jpg', 'png' or 'webp' for a real, reasonably sized image, otherwise None."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            extension = COVER_IMAGE_FORMATS.get(image.format or "")
            if extension is None or max(image.size) > MAX_COVER_SIDE:
                return None
            image.verify()
            return extension
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None


def attach_cover(work: Work, release_id: str | None, group_id: str | None, timeout: float):
    """Tries the release first and then its group. Returns ('saved' | 'missing' | 'error', problem)."""
    urls = []
    if release_id:
        urls.append(f"https://coverartarchive.org/release/{release_id}/front-500")
    if group_id and group_id != release_id:
        urls.append(f"https://coverartarchive.org/release-group/{group_id}/front-500")

    problem, only_missing = "no identifier", True
    for url in urls:
        data, problem, not_found = fetch_image_bytes(url, timeout)
        only_missing = only_missing and not_found
        if data is None:
            continue
        extension = detect_image_extension(data)
        if extension is None:
            only_missing = False
            problem = "not a usable image"
            continue
        name = f"{slugify(work.title)[:80] or 'album'}-{(release_id or group_id or '')[:8]}.{extension}"
        try:
            work.cover.save(name, ContentFile(data), save=False)
            work.save(update_fields=["cover"])
        except OSError as error:
            return "error", f"could not save the file: {error}"
        return "saved", ""
    return ("missing", problem) if only_missing else ("error", problem)


class Command(BaseCommand):
    help = (
        "Imports albums from a MusicBrainz 'release' JSON dump (JSON lines, may be .gz, .bz2 or .xz). "
        "One album is added per release group; repeating the import adds nothing new."
    )

    def add_arguments(self, parser):
        parser.add_argument("file_path", type=str, help="Path to the JSON lines file with releases")
        parser.add_argument("--limit", type=int, default=0, help="Stop after this many new albums (0 = no limit)")
        parser.add_argument(
            "--kinds",
            default="",
            help="Only these kinds, separated by commas, e.g. album,ep. Possible: "
            + ", ".join(MusicDetails.Kind.values),
        )
        parser.add_argument("--only-with-genres", action="store_true", help="Skip releases without a genre")
        parser.add_argument("--include-unofficial", action="store_true", help="Also import bootlegs and promos")
        parser.add_argument("--skip-tracks", action="store_true", help="Do not import tracks (smaller and faster)")
        parser.add_argument("--dry-run", action="store_true", help="Read the file and count, but write nothing")
        parser.add_argument(
            "--fetch-cover", action="store_true", help="Download covers from the Cover Art Archive (see MUSIC_IMPORT.md)"
        )
        parser.add_argument("--cover-timeout", type=float, default=5.0, help="Seconds for one cover")
        parser.add_argument(
            "--cover-delay", type=float, default=0.5, help="Seconds to wait after each cover, to be polite"
        )

    def handle(self, *args, **options):
        path = Path(options["file_path"])
        if not path.is_file():
            raise CommandError(f"File not found: {path}")

        kinds = {value.strip().lower() for value in options["kinds"].split(",") if value.strip()}
        unknown = kinds - set(MusicDetails.Kind.values)
        if unknown:
            raise CommandError(f"Unknown kinds: {', '.join(sorted(unknown))}")
        self.kinds = kinds or set(MusicDetails.Kind.values)
        self.options = options
        self.limit = max(0, options["limit"])
        self.persons = PersonResolver()
        self.genres = GenreResolver()
        self.stats: Counter = Counter()
        stats = self.stats
        failures = 0

        with open_text(path) as handle:
            for number, text in read_lines(handle):
                if self.limit and stats["created"] >= self.limit:
                    break
                stats["lines"] += 1
                if stats["lines"] % RESET_QUERIES_EVERY == 0:
                    reset_queries()  # with DEBUG=True Django would remember every query
                if stats["lines"] % PROGRESS_EVERY == 0:
                    self.stdout.write(f"  {stats['lines']} lines read, {stats['created']} new albums...")

                item = self.parse_line(number, text)
                if item is None:
                    stats["invalid"] += 1
                    continue

                try:
                    result = self.import_one(item)
                    failures = 0
                except DatabaseError as error:
                    # The record is rolled back. What was cached while saving it may be gone too.
                    self.persons.clear()
                    self.genres.clear()
                    failures += 1
                    result = "failed"
                    self.stderr.write(self.style.WARNING(f"Line {number} was not saved: {error}"))
                    if failures >= MAX_CONSECUTIVE_FAILURES:
                        raise CommandError("Too many failures in a row, stopping.") from error
                stats[result] += 1

                if result == "created" and options["fetch_cover"] and not options["dry_run"]:
                    time.sleep(max(0.0, options["cover_delay"]))

        verb = "Would add" if options["dry_run"] else "Added"
        summary = (
            f"{verb} {stats['created']} albums. Skipped as duplicates: {stats['skipped']}, "
            f"filtered out: {stats['filtered']}, invalid: {stats['invalid']}, failed: {stats['failed']}, "
            f"tracks: {stats['tracks']}"
        )
        if options["fetch_cover"]:
            summary += (
                f", covers saved: {stats['cover_saved']}, none in the archive: {stats['cover_missing']}, "
                f"errors: {stats['cover_error']}"
            )
        self.stdout.write(self.style.SUCCESS(summary))

    def parse_line(self, number: int, text: str | None) -> dict | None:
        if text is None:
            self.stderr.write(self.style.WARNING(f"Line {number} is too long and was skipped"))
            return None
        if not text.strip():
            return None
        try:
            item = json.loads(text)
        except (ValueError, RecursionError):
            self.stderr.write(self.style.WARNING(f"Line {number} is not valid JSON and was skipped"))
            return None
        return item if isinstance(item, dict) else None

    def is_duplicate(self, import_id, title, kind, artist_names) -> bool:
        if import_id and MusicDetails.objects.filter(musicbrainz_id=import_id).exists():
            return True
        # An album without an id (added by hand or earlier): the same title and kind by the same artist.
        if not artist_names:
            return False
        artist_id = self.persons.get(artist_names[0], create=False)
        if artist_id is None:
            return False
        return Work.objects.filter(
            media_type=Work.MediaType.MUSIC,
            created_by__isnull=True,
            title__iexact=title,
            music__kind=kind,
            credits__person_id=artist_id,
        ).exists()

    def import_one(self, item: dict) -> str:
        """Returns 'created', 'skipped' (duplicate), 'filtered' or 'invalid'."""
        title = clean(item.get("title"), 255)
        if not title:
            return "invalid"

        status = item.get("status")
        if not self.options["include_unofficial"] and isinstance(status, str):
            if status.strip().lower() != "official":
                return "filtered"

        group = item.get("release-group") if isinstance(item.get("release-group"), dict) else {}
        release_id = parse_uuid(item.get("id") or item.get("mbid"))
        group_id = parse_uuid(group.get("id"))
        import_id = group_id or release_id

        kind = map_music_kind(item)
        if kind not in self.kinds:
            return "filtered"
        genre_names = extract_genre_names(item)
        if self.options["only_with_genres"] and not genre_names:
            return "filtered"

        artist_names = extract_artist_names(item)
        if self.is_duplicate(import_id, title, kind, artist_names):
            return "skipped"
        if self.options["dry_run"]:
            return "created"

        # The original date of the album is better than the date of one of its releases.
        release_date = parse_release_date(group.get("first-release-date")) or parse_release_date(
            item.get("date") or item.get("release_date") or item.get("first-release-date")
        )
        tracks = [] if self.options["skip_tracks"] else extract_tracks(item)

        with transaction.atomic():
            work = Work.objects.create(
                title=title,
                media_type=Work.MediaType.MUSIC,
                release_date=release_date,
                created_by=None,
            )
            details = MusicDetails.objects.create(
                work=work, kind=kind, label=extract_label_name(item), musicbrainz_id=import_id
            )

            credited: set[int] = set()
            for name in artist_names:
                person_id = self.persons.get(name)
                if person_id not in credited:
                    credited.add(person_id)
                    Credit.objects.create(work=work, person_id=person_id, role=Credit.Role.ARTIST)

            if genre_names:
                work.genres.add(*[self.genres.get(name) for name in genre_names])
            if tracks:
                Track.objects.bulk_create(
                    [
                        Track(music=details, number=number, title=track_title, duration_seconds=seconds)
                        for number, track_title, seconds in tracks
                    ]
                )

        self.stats["tracks"] += len(tracks)
        if self.options["fetch_cover"] and (release_id or group_id):
            outcome, problem = attach_cover(work, release_id, group_id, max(0.5, self.options["cover_timeout"]))
            self.stats[f"cover_{outcome}"] += 1
            if outcome == "error":
                self.stderr.write(self.style.WARNING(f"Cover of '{title}' not saved: {problem}"))
        return "created"

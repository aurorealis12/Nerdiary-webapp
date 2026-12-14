import json
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import IntegrityError, transaction
from django.utils.text import slugify

from library.models import Credit, Genre, MusicDetails, Person, Track, Work


def parse_release_date(raw_date):
    """Konwertuje 'YYYY-MM-DD', 'YYYY-MM' lub 'YYYY' na obiekt date albo None."""
    if not raw_date or not isinstance(raw_date, str):
        return None
    raw_date = raw_date.strip()
    parts = raw_date.split("-")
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
    """Wyciąga nazwę wydawnictwa z 'label-info' lub zapasowych pól."""
    label_info = item.get("label-info") or []
    if isinstance(label_info, list):
        for info in label_info:
            if isinstance(info, dict) and isinstance(info.get("label"), dict):
                name = (info["label"].get("name") or "").strip()
                if name:
                    return name

    if isinstance(item.get("label"), str):
        name = item["label"].strip()
        if name:
            return name
    if isinstance(item.get("label"), dict):
        name = (item["label"].get("name") or "").strip()
        if name:
            return name

    return ""


def map_music_kind(item: dict) -> str:
    """Mapuje typ wydania z MusicBrainz na MusicDetails.Kind."""
    rg = item.get("release-group") if isinstance(item.get("release-group"), dict) else {}
    raw_primary = (rg.get("primary-type") or item.get("kind") or "").strip().lower()
    secondary_types = {
        str(t).strip().lower()
        for t in (rg.get("secondary-types") or [])
        if t is not None
    }

    if "live" in secondary_types or raw_primary == "live":
        return MusicDetails.Kind.LIVE
    if "compilation" in secondary_types or raw_primary == "compilation":
        return MusicDetails.Kind.COMPILATION
    if "soundtrack" in secondary_types or raw_primary == "soundtrack":
        return MusicDetails.Kind.SOUNDTRACK

    mapping = {
        "album": MusicDetails.Kind.ALBUM,
        "ep": MusicDetails.Kind.EP,
        "single": MusicDetails.Kind.SINGLE,
    }
    return mapping.get(raw_primary, MusicDetails.Kind.ALBUM)


def extract_artist_names(item: dict) -> list[str]:
    """Wyciąga nazwy wykonawców z 'artist-credit'."""
    names = []
    seen = set()
    credits = item.get("artist-credit") or []
    if isinstance(credits, list):
        for entry in credits:
            if not isinstance(entry, dict):
                continue
            artist = entry.get("artist") if isinstance(entry.get("artist"), dict) else {}
            name = (artist.get("name") or entry.get("name") or "").strip()
            if name and name not in seen:
                seen.add(name)
                names.append(name[:255])
    return names


def extract_genre_names(item: dict, max_items: int = 10) -> list[str]:
    """Wyciąga nazwy gatunków/tagów z 'genres', 'tags' lub 'release-group'."""
    sources = []
    for key in ("genres", "tags"):
        val = item.get(key)
        if isinstance(val, list):
            sources.append(val)

    rg = item.get("release-group")
    if isinstance(rg, dict):
        for key in ("genres", "tags"):
            val = rg.get(key)
            if isinstance(val, list):
                sources.append(val)

    names: list[str] = []
    seen_lower: set[str] = set()

    for entries in sources:
        for entry in entries:
            if isinstance(entry, dict):
                raw_name = (entry.get("name") or "").strip()
            elif isinstance(entry, str):
                raw_name = entry.strip()
            else:
                raw_name = ""

            if not raw_name:
                continue

            cleaned = raw_name[:255]
            key_lower = cleaned.lower()
            if key_lower not in seen_lower:
                seen_lower.add(key_lower)
                names.append(cleaned.capitalize() if cleaned.islower() else cleaned)
                if len(names) >= max_items:
                    return names

    return names


def extract_tracks(item: dict) -> list[tuple[int, str, int | None]]:
    """
    Zwraca listę krotek (number, title, duration_seconds) dla wszystkich nośników.
    Numeracja ścieżek jest ciągła (1..N), zgodnie z komentarzem w modelu Track.
    """
    tracks_out = []
    media = item.get("media") or []
    if not isinstance(media, list):
        return tracks_out

    next_num = 1
    for medium in media:
        if not isinstance(medium, dict):
            continue
        raw_tracks = medium.get("tracks")
        if not isinstance(raw_tracks, list) or not raw_tracks:
            continue

        for tr in raw_tracks:
            if not isinstance(tr, dict):
                continue
            title = (tr.get("title") or "").strip()[:255]
            if not title:
                continue

            pos = tr.get("position")
            if isinstance(pos, int) and pos > 0 and pos >= next_num:
                num = pos
            else:
                num = next_num
            next_num = num + 1

            length_ms = tr.get("length")
            if length_ms is None and isinstance(tr.get("recording"), dict):
                length_ms = tr["recording"].get("length")

            duration_seconds = None
            if isinstance(length_ms, (int, float)) and length_ms >= 0:
                duration_seconds = int(round(length_ms / 1000))

            tracks_out.append((num, title, duration_seconds))

    return tracks_out


def build_cover_filename(title: str, mbid: str, ext: str) -> str:
    """Tworzy bezpieczną nazwę pliku okładki na podstawie tytułu albumu."""
    base_slug = slugify(title or "")[:80] or "album"
    short_id = (mbid or "")[:8].strip("-")
    if short_id:
        return f"{base_slug}-{short_id}.{ext}"
    return f"{base_slug}.{ext}"


def fetch_image_bytes(url: str, timeout: float = 5.0) -> tuple[bytes | None, str, str, bool]:
    """
    Pobiera bajty obrazka z podanego URL.
    Zwraca (dane, content_type, komunikat, czy_404).
    """
    req = Request(
        url,
        headers={
            "User-Agent": "Nerdiary/1.0 (https://github.com/nerdiary)",
            "Accept": "image/*",
        },
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            content_type = (resp.headers.get("Content-Type") or "").lower()
            if content_type and not content_type.startswith("image/"):
                return None, "", f"nieoczekiwany Content-Type: {content_type}", False
            data = resp.read()
            if not data:
                return None, "", "pusta odpowiedź z Cover Art Archive", False
            return data, content_type, "", False
    except HTTPError as e:
        is_not_found = e.code == 404
        return None, "", f"HTTP {e.code} dla {url}", is_not_found
    except (URLError, TimeoutError, OSError) as e:
        return None, "", f"błąd sieci/timeout dla {url}: {e}", False


def attach_cover_from_caa(
    work: Work,
    mbid: str,
    release_group_mbid: str = "",
    title: str = "",
    timeout: float = 5.0,
) -> tuple[bool, str, bool]:
    """
    Próbuje pobrać okładkę z Cover Art Archive (najpierw release, potem release-group).
    Zwraca (czy_sukces, opis_błędu, czy_tylko_brak_okładki_404).
    """
    candidates = []
    if mbid:
        candidates.append(f"https://coverartarchive.org/release/{mbid}/front-500")
    if release_group_mbid and release_group_mbid != mbid:
        candidates.append(f"https://coverartarchive.org/release-group/{release_group_mbid}/front-500")

    if not candidates:
        return False, "brak MBID", True

    last_reason = ""
    all_404 = True

    for url in candidates:
        data, content_type, reason, is_404 = fetch_image_bytes(url, timeout=timeout)
        if not is_404:
            all_404 = False

        if data:
            ext = "png" if "png" in content_type else "jpg"
            filename = build_cover_filename(title or work.title, mbid or release_group_mbid, ext)
            try:
                work.cover.save(filename, ContentFile(data), save=True)
                return True, "", False
            except OSError as e:
                return False, f"błąd zapisu pliku okładki: {e}", False

        last_reason = reason

    return False, last_reason, all_404


class Command(BaseCommand):
    help = "Importuje wydania muzyczne ('release' JSONL) do Work, MusicDetails, Track, Person, Credit i Genre"

    def add_arguments(self, parser):
        parser.add_argument("file_path", type=str, help="Ścieżka do pliku JSONL z release")
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Maksymalna liczba nowych albumów do dodania (0 = bez limitu)",
        )
        parser.add_argument(
            "--fetch-cover",
            action="store_true",
            default=False,
            help="Pobiera okładkę z Cover Art Archive dla każdego zaimportowanego release",
        )
        parser.add_argument(
            "--cover-timeout",
            type=float,
            default=5.0,
            help="Limit czasu (w sekundach) na pobranie pojedynczej okładki",
        )
        parser.add_argument(
            "--skip-tracks",
            action="store_true",
            default=False,
            help="Nie importuje ścieżek (Track), przyspiesza import dużych dumpów",
        )

    def _iter_records(self, path: Path):
        with path.open("r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as e:
                    self.stderr.write(
                        self.style.WARNING(f"Pominięto błędny JSON w linii {line_num}: {e}")
                    )
                    continue
                if isinstance(item, dict):
                    yield item

    def handle(self, *args, **options):
        path = Path(options["file_path"])
        limit = options["limit"]
        fetch_cover = options["fetch_cover"]
        cover_timeout = max(0.5, float(options["cover_timeout"]))
        skip_tracks = options["skip_tracks"]

        if not path.exists():
            self.stderr.write(self.style.ERROR(f"Nie znaleziono pliku: {path}"))
            return

        existing_keys = set(
            Work.objects.filter(media_type=Work.MediaType.MUSIC).values_list(
                "title", "release_date"
            )
        )
        person_cache: dict[str, Person] = {}
        for p in Person.objects.all():
            full_name = f"{p.first_name} {p.last_name}".strip()
            if full_name:
                person_cache[full_name] = p

        genre_cache: dict[str, Genre] = {g.name.lower(): g for g in Genre.objects.all()}

        created_count = 0
        skipped_count = 0
        tracks_created = 0
        covers_saved = 0
        covers_missing = 0
        covers_errors = 0

        for item in self._iter_records(path):
            if limit and created_count >= limit:
                break

            mbid = (item.get("id") or item.get("mbid") or "").strip()[:36]
            rg = item.get("release-group") if isinstance(item.get("release-group"), dict) else {}
            rg_mbid = (rg.get("id") or "").strip()[:36]

            title = (item.get("title") or "").strip()[:255]
            if not title:
                skipped_count += 1
                continue

            raw_date = (
                item.get("date")
                or item.get("release_date")
                or item.get("first-release-date")
            )
            release_date = parse_release_date(raw_date)

            dedup_key = (title, release_date)
            if dedup_key in existing_keys:
                skipped_count += 1
                continue

            label_name = extract_label_name(item)[:255]
            kind = map_music_kind(item)
            description = (item.get("annotation") or item.get("disambiguation") or "").strip()
            artist_names = extract_artist_names(item)
            genre_names = extract_genre_names(item)
            tracks_data = [] if skip_tracks else extract_tracks(item)

            with transaction.atomic():
                work = Work.objects.create(
                    title=title,
                    original_title=title,
                    media_type=Work.MediaType.MUSIC,
                    release_date=release_date,
                    description=description,
                    tagline="",
                    created_by=None,
                )

                music_details = MusicDetails.objects.create(
                    work=work,
                    kind=kind,
                    label=label_name,
                )

                for artist_name in artist_names:
                    person = person_cache.get(artist_name)
                    if person is None:
                        person = Person.objects.create(first_name=artist_name, last_name="")
                        person_cache[artist_name] = person
                    try:
                        Credit.objects.create(
                            work=work,
                            person=person,
                            role=Credit.Role.ARTIST,
                        )
                    except IntegrityError:
                        pass

                if genre_names:
                    genre_objs = []
                    for g_name in genre_names:
                        g_key = g_name.lower()
                        genre = genre_cache.get(g_key)
                        if genre is None:
                            genre, _ = Genre.objects.get_or_create(name=g_name)
                            genre_cache[g_key] = genre
                            genre_cache[genre.name.lower()] = genre
                        genre_objs.append(genre)
                    work.genres.add(*genre_objs)

                if tracks_data:
                    track_objs = [
                        Track(
                            music=music_details,
                            number=num,
                            title=tr_title,
                            duration_seconds=dur,
                        )
                        for num, tr_title, dur in tracks_data
                    ]
                    Track.objects.bulk_create(track_objs, ignore_conflicts=True)
                    tracks_created += len(track_objs)

            if fetch_cover and (mbid or rg_mbid):
                ok, reason, only_404 = attach_cover_from_caa(
                    work,
                    mbid=mbid,
                    release_group_mbid=rg_mbid,
                    title=title,
                    timeout=cover_timeout,
                )
                if ok:
                    covers_saved += 1
                elif only_404:
                    covers_missing += 1
                else:
                    covers_errors += 1
                    self.stderr.write(self.style.WARNING(f"Błąd pobierania okładki ({reason})"))

            existing_keys.add(dedup_key)
            created_count += 1

        summary = (
            f"Zakończono import release. Dodano: {created_count}, "
            f"pominięto: {skipped_count}, utworów (Track): {tracks_created}"
        )
        if fetch_cover:
            summary += (
                f", okładki pobrane: {covers_saved}, "
                f"brak w CAA (404): {covers_missing}, błędy: {covers_errors}"
            )
        self.stdout.write(self.style.SUCCESS(summary))
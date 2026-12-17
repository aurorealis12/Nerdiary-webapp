# Importing albums from MusicBrainz

`python manage.py import_albums <file>` adds albums to the catalogue from a MusicBrainz
**release** JSON dump (one JSON object per line). The file may stay compressed (`.gz`, `.bz2`, `.xz`).

```powershell
# Check what would happen, nothing is written
.\.venv\Scripts\python.exe manage.py import_albums releases.jsonl.xz --limit 1000 --dry-run
# Import 1000 albums that have a genre, without tracks, with links to their covers
.\.venv\Scripts\python.exe manage.py import_albums releases.jsonl.xz --limit 1000 --only-with-genres --skip-tracks --link-covers
```

| Option | Meaning |
|---|---|
| `--limit N` | stop after N new albums (the dump has millions, the free databases are small) |
| `--kinds album,ep` | only these kinds (`album, ep, single, compilation, soundtrack, live`) |
| `--only-with-genres` | skip releases without a genre |
| `--include-unofficial` | also bootlegs and promos (skipped by default) |
| `--skip-tracks` | no tracks, much smaller database |
| `--dry-run` | count only, write nothing |
| `--link-covers` | save the address of the cover in the Cover Art Archive (nothing is downloaded) |

## What the command does

- **Memory.** The file is read line by line, nothing is preloaded. Only a few thousand person ids are
  cached. A line longer than 5 MB is skipped.
- **No duplicates.** One album per MusicBrainz *release group* (`MusicDetails.musicbrainz_id`, unique).
  A record without an id is matched by title, kind and first artist. Running the import again adds nothing.
- **Safe input.** Identifiers must be UUIDs, control characters (also NUL) are removed, every text is cut
  to its column length, at most 300 tracks, 10 artists and 10 genres per album.
- **Each album is its own transaction.** A broken record is reported and skipped, 20 failures in a row stop the run.
- **Covers are only linked.** With `--link-covers` the album gets `Work.cover_url`, an address like
  `https://coverartarchive.org/release-group/<uuid>/front-500` built from a validated UUID. No image is
  downloaded or stored, so the covers use no disk space and the command makes no network requests.
  The API returns this address in `cover` when the work has no uploaded cover. Many albums have no cover
  in the archive, the frontend then shows the placeholder.

## Data and licences

- MusicBrainz core data (titles, artists, dates, labels, tracks) is CC0. The command imports this
  and the curated `genres`.
- Which genres a release has (genre associations) is MusicBrainz **supplementary data, CC BY-NC-SA 3.0**,
  like tags and annotations. Maria decided to keep the genres: the app stays non-commercial and credits
  MusicBrainz (the "Źródła danych" page). See `EXTERNAL_SOURCES.md`.
- It does **not** import free user `tags` and `annotation`.
- Imported albums get `external_source = musicbrainz` and the release group id, the same as an album
  added with "Znajdź w internecie", so the same album is never added twice.
- Covers belong to their rights holders and stay at the Cover Art Archive, we only link to them.
- The attribution is on the "Źródła danych" page of the frontend.

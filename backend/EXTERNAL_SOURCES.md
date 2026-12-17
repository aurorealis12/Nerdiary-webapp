# External sources: terms, storage, attribution, limits

Nerdiary does not keep a big catalogue of its own. When a user adds a work found in an external
source, we save a small record (a catalogue `Work` with `external_source` + `external_id`).
Long texts (descriptions) and cover links are fetched **live** when a work page is opened and kept
in the Django cache for a short time only.

Terms read on 2026-12-16. Terms change, so read them again before a public release.
This is a summary for the team, not legal advice.

## What we store and what we fetch live

| Data | Stored in the database | Fetched live |
|------|------------------------|--------------|
| title, original title, release date | yes | |
| creators (directors, authors, artists, studios) | yes | |
| genres | yes (see the MusicBrainz note) | |
| source and id (`external_source`, `external_id`) | yes | |
| cover link (`cover_url`) | a link only, never the image file | refreshed live |
| description and other long text | **no** | yes |

The live answers are cached for `EXTERNAL_LIVE_CACHE_SECONDS` seconds (setting, default **300 = 5 minutes**).
Search results use `EXTERNAL_SEARCH_CACHE_SECONDS` (also short). Both can be changed in `backend/.env`.

## Code and settings

- Providers: `library/providers/` (`tmdb.py`, `igdb.py`, `openlibrary.py`, `musicbrainz.py`), one
  interface: `search(query, media_type)` and `fetch(external_id)`. All HTTP goes through
  `providers/http.py`: https only, fixed hosts, `EXTERNAL_HTTP_TIMEOUT` (5 s), at most 2 MB per answer,
  redirects are not followed, ids are checked against a pattern before they go into an address.
  MusicBrainz and Open Library calls are spaced (1/s and 3/s per process), IGDB 4/s.
- Search, import and the live cache: `library/external.py`; endpoints in `LIBRARY_API.md`.
- The database has a size limit, so one user may add at most `EXTERNAL_IMPORT_DAILY_LIMIT` (200) new works
  in 24 hours (0 turns it off). Works already in the catalogue do not count. `Work.imported_by` and
  `imported_at` record who added a work and when; they are never shown in the API.
- A source that fails is not asked again for `EXTERNAL_FAILURE_CACHE_SECONDS` (60 s). Before that, a source
  that times out, cannot be reached or answers 429, 502, 503 or 504 (busy, e.g. MusicBrainz's whole
  server) is asked once more after a second.
- IGDB search: with fewer than 5 results the titles in other languages are searched too
  (`alternative_names`, e.g. the Polish "Wiedźmin 3: Dziki Gon").
- Series and universes (`GET /api/works/{id}/series/`, `GET /api/external/universe/`): TMDB
  `belongs_to_collection`, `/collection/{id}` and `/search/collection`; IGDB `collections` and
  `franchises` of a game, games with no `parent_game` or `version_parent`; Open Library
  `search.json` fields `series_key`, `series_name`, `series_position`. Nothing is stored; the
  answers are cached like searches.
- "Other works of" (`GET /api/works/{id}/by-creator/`): TMDB person search and combined credits
  (Director, Creator), IGDB company `developed`, Open Library `search.json?author=` (same author name only),
  MusicBrainz release groups of the artist. Cached like searches.
- "Popular" (`GET /api/external/popular/`): TMDB discover sorted by popularity (at least 100 votes; series
  without talk shows, news, reality and soaps), IGDB the games with the most ratings, Open Library
  `search.json` sorted by `readinglog` (how many readers have the book on their shelves), of a subject
  (`subject_key`, comics: `comics`), first published in the last ten years unless years are chosen.
  Years go to the sources (TMDB `primary_release_date` / `first_air_date`, IGDB `first_release_date`,
  Open Library `first_publish_year`), the book length to Open Library (`number_of_pages_median`).
  MusicBrainz has no popularity. Genres are matched by name (`providers/genres.py`); the genre lists of
  TMDB and IGDB are cached for `EXTERNAL_GENRE_CACHE_SECONDS` (a day).
- The cache is Django's default (memory of one process). With several server processes in
  deployment, set a shared cache (e.g. the database cache) so the 5 minutes hold for all of them.
- Tests: `library/tests/test_external.py`, every HTTP call is mocked.

## Common rules for all providers

- The app must stay **non-commercial** (no ads, no paid features, no selling data). TMDB and IGDB are
  free only for non-commercial use; MusicBrainz supplementary data is CC BY-NC-SA. Any monetisation
  needs new agreements first.
- **No AI/ML use** of TMDB data (training, chatbots, recommendation models). Our recommendations are
  user-to-user, which is fine.
- Keys stay on the server (`backend/.env`), never in the frontend or in git.
- Every page that shows external data must have a path back to the source (a link to the source page)
  and the "Źródła danych" page lists all attributions.
- If a provider's licence ends, we must delete what came from it (TMDB 1.D, Twitch DSA). Keeping
  `external_source` on every imported work makes that possible.

## TMDB (films, series)

Source: TMDB API Terms of Use (last updated 2023-10-20), developer FAQ, rate limiting page,
"Logos & Attribution" page.

- **Storage:** the terms forbid caching any TMDB information for longer than **6 months** (1.C) and
  forbid "derivatives" of TMDB content (1.C). There is no clause about a small per-work record.
  Our 5 minute cache of descriptions is far inside the limit.
- **Images:** the terms do not mention hotlinking `image.tmdb.org`. They forbid using TMDB as an image
  host for ads or graphics. We only show poster links on work pages.
- **Attribution (section 3):** use an approved TMDB logo (from themoviedb.org/about/logos-attribution,
  unmodified), less prominent than our own logo, and this notice, placed prominently, at least on
  the "Źródła danych" page:
  > This product uses the TMDB API but is not endorsed or certified by TMDB.
  (The terms use a longer version: "...uses TMDB and the TMDB APIs but is not endorsed, certified,
  or otherwise approved by TMDB." We show the longer one.) Link to https://www.themoviedb.org.
- **Rate limits:** no fixed number; about 40 requests per second; respect HTTP 429.
- **Key:** `TMDB_API_KEY` (v3 key or v4 read access token).

## IGDB (games)

Source: IGDB API docs (Getting Started, Rate Limits, Images, FAQ, Partnership, License) and the
Twitch Developer Services Agreement (last modified 2024-12-04).

- **Storage:** the Twitch agreement says not to store copies of program materials except with
  authorisation "through these terms or otherwise", or as a cache of up to **24 hours**. The IGDB FAQ
  answers "Am I allowed to store/cache the data locally?" with **yes, they prefer that you store and
  serve the data**. We read the FAQ as that authorisation. The 5 minute live cache is fine either way.
- **Data integrity:** do not show a modified or incomplete record as if it were IGDB's; keep data updated
  (live fetch does this for descriptions).
- **Images:** `https://images.igdb.com/igdb/image/upload/t_{size}/{image_id}.jpg` (we use `t_cover_big`).
  Removed images stay for 30 days.
- **Attribution:** "a clear path to the source" from displays and fair attribution to IGDB.com
  (visible, in a static place). We link the work to `https://www.igdb.com/games/{slug}` and list IGDB
  on "Źródła danych".
- **Rate limits:** **4 requests per second**, at most 8 open requests; 429 when exceeded.
  Search returns at most 500 items per request (we ask for few).
- **Keys:** `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` (Twitch app, client type "Confidential", 2FA on
  the Twitch account). The server gets an app access token by client credentials
  (`https://id.twitch.tv/oauth2/token`), the token lasts about 60 days and is cached. "Keep them secret."
  The API does not accept browser requests (CORS), so it is server-side only.

## Open Library (books)

Source: Open Library developers API page, search API, covers API, licensing page.

- **Licence:** the Internet Archive asserts no new copyright on the data; there may be existing rights
  on some contributions. No licence name is given and no attribution is required.
  Descriptions have no stated licence, which is one more reason to fetch them live and not store them.
- **Use:** "cache responses whenever possible"; do not use Open Library as a backend for high-traffic
  commercial services; prefer `search.json` over many single-book requests.
- **Covers:** show them by linking `https://covers.openlibrary.org/b/id/{cover_id}-L.jpg` (the
  sanctioned way for public pages). Lookups by cover id and OLID are not rate limited; ISBN/OCLC/LCCN
  lookups are limited to 100 per IP per 5 minutes, so we use cover ids. No crawling or bulk download.
- **Attribution:** a courtesy link back to Open Library is appreciated; we link each book to its
  Open Library page and list Open Library on "Źródła danych".
- **Rate limits:** 1 request per second anonymous, **3 per second** with an identifying
  `User-Agent: AppName (contact email)`. The contact goes in `EXTERNAL_CONTACT` in `.env`.

## MusicBrainz (music) and Cover Art Archive

Source: MusicBrainz Data License, MusicBrainz Database, API Rate Limiting, Cover Art Archive pages.

- **Licence:** core data (titles, artist credits, dates, labels, tracks, MBIDs, the list of genre names)
  is **CC0**. **Supplementary data is CC BY-NC-SA 3.0**: annotations, tags **including genre
  associations**, ratings. So *which genres a release has* is CC BY-NC-SA, not CC0.
  For us this means: non-commercial use only, credit MusicBrainz, and any dataset we share that contains
  those genres must use the same licence. (`MUSIC_IMPORT.md` currently calls the genres core data;
  it should be corrected.)
- **Rate limits:** about **1 request per second** per IP (503 when exceeded); a meaningful
  `User-Agent: Nerdiary/<version> ( contact )` is required.
- **Cover Art Archive:** images are copyrighted by their owners, collected for archival purposes,
  "use the images at your own risk". We only link `https://coverartarchive.org/release-group/{mbid}/front-500`
  (or the release), never download. Credit "Cover Art Archive" on "Źródła danych".
- **Attribution:** credit MusicBrainz (required for the supplementary data) with a link to
  https://musicbrainz.org and link each album to its MusicBrainz page.

## Decisions (Maria, 2026-12-16)

1. All providers: store a **small record** only (title, original title, release date, at most 10
   creators, genres, source and id, cover link), as little as possible because of the hosted
   database size. Everything long is fetched live. Books also keep their page count (one number,
   `BookDetails.page_count`) for the length filter on the browse page.
2. IGDB: the FAQ ("we prefer if you store and serve the data") is taken as the authorisation the
   Twitch agreement asks for.
3. MusicBrainz genres stay (CC BY-NC-SA): the app stays non-commercial and credits MusicBrainz.
4. The `User-Agent` contact for Open Library and MusicBrainz is the repository URL
   (`EXTERNAL_CONTACT`, no e-mail).

# Catalogue and library API

Log in as described in `AUTH_API.md`. Interactive docs: `/api/docs/`. Friends are in `SOCIAL_API.md`.

| Method | URL | Who | Description |
|---|---|---|---|
| GET | `/api/works/` | everyone | Catalogue (the browse page). Filters: `search`, `media_type`, `genre`, `year_from`, `year_to`, `pages_min`, `pages_max`, `creator`, `tag`, `ordering`, `mine=true`; see "Browse and search" |
| GET | `/api/works/{id}/` | everyone | Catalogue works; your own works only for you (404 for others) |
| POST | `/api/works/` | logged in | Add your own work, see "Your own works" |
| PATCH, PUT, DELETE | `/api/works/{id}/` | author | Catalogue works are managed in Django admin |
| GET | `/api/genres/` | everyone | All genres (not paginated) |
| GET | `/api/genres/browse/?type=` | everyone | Genres for the "Przeglądaj" filter: the ones the chosen types' sources know (Polish names, `providers/genres.py`) and those of catalogue works of those types; one entry per genre `{key, name, ids}` with every catalogue id of that name ("Adventure" + "Przygodowy") |
| GET | `/api/franchises/` | everyone | Universes (`id`, `name`). Filter: `search` (name, accents ignored) |
| GET | `/api/franchises/{id}/` | everyone | The whole tree, see "Franchises" |
| GET | `/api/works/{id}/universe/` | everyone | The universes and series of one work, see "Franchises" |
| GET, POST | `/api/library/` | logged in | Your library. Filters: `status`, `ownership`, `media_type`, `tag` (id), `list` (id), `work` (id) |
| GET, PATCH, PUT, DELETE | `/api/library/{id}/` | owner | One of your entries |
| GET | `/api/users/?search=` | logged in | Usernames, photos and your `relation` to each user (see `SOCIAL_API.md`) |
| GET | `/api/users/{username}/` | logged in | Public profile, see below |
| GET | `/api/users/{username}/library/` | logged in | Read-only, without entries on hidden lists. Same filters as your library |
| GET, POST | `/api/lists/` | logged in | Your lists, with `entry_count` (not paginated) |
| GET, PATCH, PUT, DELETE | `/api/lists/{id}/` | owner | One of your lists. Deleting it keeps the entries |
| GET | `/api/users/{username}/lists/` | logged in | The lists that user has not hidden |
| GET, POST | `/api/tags/` | logged in | Your tags (not paginated) |
| GET, PATCH, PUT, DELETE | `/api/tags/{id}/` | owner | One of your tags |
| GET | `/api/recommendations/` | logged in | Your inbox. Filter: `unread=true` |
| POST | `/api/recommendations/` | logged in | Send to a friend: `recipient` (username), `work` (id), `message` (optional, max 500) |
| GET | `/api/recommendations/sent/` | logged in | Recommendations you sent |
| GET | `/api/recommendations/unread-count/` | logged in | `{"count": 2}` |
| POST | `/api/recommendations/{id}/read/` | recipient | Mark as read |
| POST | `/api/recommendations/{id}/add-to-library/` | recipient | Add the work as `planned` (201), or return the existing entry (200) |
| DELETE | `/api/recommendations/{id}/` | recipient | Delete from the inbox |

Lists have 20 items per page: `{"count", "next", "previous", "results"}`. Use `?page=2`.

## Values

- `media_type`: `book`, `movie`, `series`, `music`, `game`, `comic`
- `status`: `planned`, `in_progress`, `completed`, `dropped`
- `ownership`: `owned`, `borrowed`, `wishlist`, `subscription` or `""` (not set). It is separate from `status`
- `rating`: 1-5 or `null`
- `rating`, `review` and `finished_on` can be sent only with the status `completed` or `dropped`
  (400 otherwise). Entries that already had them keep them until they are edited.
- `progress`: 0-100 (percent), default 0
- `completed` and `progress` 100 go together; the server adjusts the other field and returns the result
  (also on create). What changed in the request decides:
  - status changed to `completed` → `progress` becomes 100;
  - `progress` changed to 100 → status becomes `completed` (friends' feed shows it as finished);
  - `progress` lowered below 100 on a `completed` entry (status not changed) → status becomes `in_progress`;
  - status changed from `completed` to another one while `progress` stays 100 → `progress` becomes 0.
    A different progress sent with the new status is kept.
  Clients should show the returned `status` and `progress`, not what they sent.
- `cover`: image URL or `null`. Show a placeholder for `null`.

## Profile

`GET /api/users/{username}/` returns what the profile page shows. The email is never included.

```json
{
  "id": 3, "username": "bob", "avatar": "http://localhost:8000/media/avatars/....png",
  "date_joined": "2026-12-01T10:00:00Z",
  "library_size": 12, "completed_count": 5,
  "counts_by_type": {"book": 4, "movie": 3, "series": 0, "music": 2, "game": 3, "comic": 0},
  "recent_activity": ["4 newest library entries, same shape as /api/library/"],
  "recent_reviews": ["3 newest entries that have a review"]
}
```

`avatar` is `null` when there is no photo. Entries are ordered by the date they were added.

## Music

A music work is one release (album, EP, single, ...), not a single song. Rating, status and
library entries belong to the whole release. A work detail has a read-only `music` field,
`null` for other types:

```json
"music": {
  "kind": "album", "label": "Columbia", "track_count": 3, "duration_seconds": 1135,
  "tracks": [{"number": 1, "title": "So What", "duration_seconds": 545}]
}
```

`kind` is `album`, `ep`, `single`, `compilation`, `soundtrack` or `live`. Track length can be
`null`, and `duration_seconds` is the total of the tracks that have one. The artist is in
`credits` with role `artist`. For now the music details and tracks are added in the admin
(`/admin/` > Music details), not through the API.

## Adding things

A work needs `title` and `media_type`. To upload a cover (max 5 MB), send `FormData` and
do not set the `Content-Type` header yourself. Like an avatar, the cover gets a random file name with
the extension of its real format; the old file is deleted when the cover is replaced or the work deleted. Repeat the `genres` key for several genres.

A library entry needs `work` (id). Its work cannot be changed later. Another user's own
work cannot be added, and a work can be in your library only once.

Deleting your own work also deletes your library entry for it.

## Lists

Lists are the sections of the library ("Ulubione", "2023 era"). They are separate from the
automatic ones (the four `status` values and the `ownership` values), which need no list.

An entry has `lists` (ids, only your own can be assigned) and read-only `list_names`. Send
`lists` in `POST` or `PATCH /api/library/{id}/` to move the entry between lists. List names are
unique per user ignoring case, at most 50 characters, and a user can have 50 lists.

A list has `is_public` (default `true`). Set it to `false` to hide the list: other users do not see
it in `/api/users/{username}/lists/` and cannot filter your library by it. The entries on a hidden
list are hidden from other users too, even when they are also on a public list: they are left out
of `/api/users/{username}/library/`, of your profile (statistics, recent activity and reviews),
of the reviews of the work, of the friends' feed and of `/api/works/{id}/friends/`. You still see
all of them. Tags are private: other users get empty `tags` and `tag_names`, and the `tag` filter
gives them no results.

## Your own works

`POST /api/works/` (JSON or `multipart/form-data`, the second one when there is a `cover`) takes `title`
and `media_type` (required), `release_date`, `description`, `tagline`, `genres` (ids), `cover` and
`creators`: up to 5 names such as `["Frank Herbert"]`. They become credits with a role chosen from the
type: author (book, comic), director (movie, series), artist (music) or developer (game), so they are
shown under the title and found by `?search=`. A name that already exists in the catalogue is reused.
`creators` is write only; read the result from `credits`.

The author can `PATCH` the work. Sending `creators` replaces them, leaving it out keeps them (and
changing `media_type` changes their role). A user can add 200 works. Own works are not in the shared
catalogue: list them with `?mine=true`.

Own works are private. Other people get 404 for them and never see them or their entries: not in
the owner's library, profile (counts, activity, reviews), lists, feed, "friends who have it",
suggestions or universes.

## Franchises

A franchise (universe, for example "Wiedźmin") contains collections (series: the book cycle, the games,
the TV show) and a collection contains works in order. They are managed in the Django admin (Collection
has the works as an inline, with `position` such as `1`, `2`, `10`) and read only here. Only catalogue
works are shown, never the works that users added themselves.

To try it locally without real data run `python manage.py seed_demo` (DEBUG only, safe to repeat): it adds
a few works, genres and the "Wiedźmin" franchise.

`GET /api/franchises/{id}/` returns `{id, name, collections: [{id, name, kind, entries: [{position, work}]}]}`
where `work` is the short form of a work. Entries are in natural order (`2` before `10`, text last).

`GET /api/works/{id}/universe/` returns `{franchises: [...], collections: [...]}` for the work page:
`franchises` have the whole tree (also the series that do not contain this work), `collections` are the
series of this work that are not a part of any franchise. Both are empty for a work without a series.

## Reviews

A review is the `review` text of a library entry, so it is written with `PATCH /api/library/{id}/`
(or when adding the work). Everyone who is logged in can read it.

- `GET /api/works/suggested/?type=&limit=` (logged in; `limit` 1-30, default 12): suggestions for you,
  computed on each request in `library/recommendations.py`. Items:
  `{work, score, reason, because: {id, title} | null, people}`, where `reason` is
  `similar` (like `because`, a work you liked), `people` (liked by `people` users with a similar taste),
  `popular` (most read by others) or `new` (the newest catalogue works, only to fill up the list).
  - Taste: a rating of 5 is +1, 3 is 0, 1 is -1; without a rating finished is +0.5, in progress +0.3,
    planned +0.2, dropped -0.5.
  - Works: weighted features (creator and series 3, actor and genre 1, media type 0.5); distance =
    Euclidean distance of the normalised vectors; similarity = inverse distance `1/(1+d)` scaled to 0-1.
    Sharing only the media type is no likeness.
  - People: distance = root mean square of the taste differences on at least 2 works both have;
    similarity = inverse distance scaled to 0-1, times `n/(n+2)` for `n` works in common.
  - Score = 0.6 * content + 0.4 * people. Works close to ones you rated low (negative content score)
    are never suggested. Other people's entries on hidden lists and private works are never used.
  - `?work={id}` (a catalogue work or your own): suggestions for that work's page. Score = 0.6 *
    similarity to the work + 0.4 * the taste of people who liked it for the candidate (their tastes summed,
    divided by their number + 1; another media type counts half). Reasons `similar` (because = the work)
    or `also_liked` (`people` = how many of its fans liked it). Your low ratings still leave works out;
    no popular or new works are added.
- `GET /api/works/{id}/series/` (logged in, `external_live` throttle): the series of an imported work at
  its source, in order: `{name, source, results, unavailable}`. TMDB film collections ("Diuna – Kolekcja"
  without the word "Kolekcja"), IGDB game series (main games only, no DLCs, editions or ports),
  Open Library book series (`series_key`, by the number in the series, without box sets).
  `name` is null for own works, other sources and series of one work. The work page shows it when the
  work is in no series set up here.
- `GET /api/external/universe/?q=` (logged in, 3+ letters, `external_search` throttle): a universe of
  that name in the sources: `{found, name, groups: [{media_type, name, results}], unavailable}`.
  `found` only when TMDB has a film series or IGDB a game franchise of that name (IGDB: a game whose
  title contains the name, or whose title in another language starts with it, e.g. "Wiedźmin 3");
  the groups then add series (TMDB) and books: an Open Library book series of that name, or of the
  film or game series' name ("Wiedźmin" -> "The Witcher"), else books whose title has the name. The header search
  suggests it, unless a universe of the same name is set up here.
- `GET /api/works/{id}/by-creator/` (everyone; external part logged in): other works of the work's
  first main creator (author, director, artist, developer): `{creator, works, external, unavailable}`.
  `works` are catalogue works (and your own) newest first, at most 12; `external` comes from the source of
  the media type (TMDB director's films and creator's series by votes, IGDB studio's games by ratings,
  Open Library author's books by editions, MusicBrainz artist's albums newest first, without live albums
  and compilations), without this work and the works already in `works` (same source id or title).
- `GET /api/works/{id}/reviews/?ordering=popular|new` (paginated, logged in): entries of that work
  with a non-empty review. Fields: `id` (the entry), `user` (`id`, `username`, `avatar`), `rating`,
  `review`, `added_at`, `like_count`, `liked` (did you like it), `is_mine`. `popular` (default)
  sorts by likes, `new` by the date the work was added to the library.
- `POST /api/reviews/{id}/like/` likes, `DELETE` takes the like back. Both return
  `{"like_count": 3, "liked": true}` and can be repeated. You cannot like your own review (403).

## Browse and search

`GET /api/works/` (paginated, 20 a page) takes any of these filters together:

- `search`: several words. Every word must match the title, the original title or the first or
  last name of someone credited on the work, in any order (`Phil Lord`, `hail lord`). From 3
  characters typos are tolerated too: the whole text may also be close to a part of the title or
  the original title (pg_trgm word similarity, at least 0.4), so `hobbti` finds "Hobbit".
  Shorter text is matched literally.
  Accents are ignored on both sides, also in short text: `mot` finds "Mötley Crüe", `lodz`
  finds "Łódź" and `dùne` finds "Dune".
- `media_type`: one type or several, comma separated (`book,game`).
- `genre`: a genre id; repeat it for several genres (`genre=1&genre=4`, a work with any of them).
- `year_from`, `year_to`: the year of `release_date`, both ends included.
- `pages_min`, `pages_max`: the book's page count (`BookDetails.page_count`), both ends included; works
  without a known page count are left out. Books imported from Open Library get the median page count
  of their editions.
- `creator`: a name of someone credited on the work (author, director, artist...). All its
  words must match the same person. Accents are ignored.
- `tag`: the id of one of your own tags; only the works you tagged in your library. Guests and
  other people's tags get no results.
- `ordering`: `title` (A-Z), `new` (latest release first, works without a date last),
  `added` (the latest added to the catalogue first) or `popular` (the most library entries). Without it the best match is first when there is a
  `search` (3+ characters), otherwise the order is by title.

Wrong values (an unknown type or ordering, a year that is not a number) return 400.
Migration `0009` installs the `pg_trgm` extension (trusted, so the database owner can do it on
PostgreSQL 13+ and on Neon) and trigram indexes on the titles. Migration `0012` installs `unaccent`
(trusted as well). The search compares `unaccent()` of the stored text, which the trigram indexes on
the plain titles do not cover; that is fine at our catalogue size.

## External catalogue

Works can be found in external sources and added to the shared catalogue. What is stored, the
attributions and the rate limits are in `EXTERNAL_SOURCES.md`.

- `GET /api/external/search/?q=&type=` (login, 30/min): `q` at least 3 characters, `type` one of the
  media types (movie and series: TMDB, game: IGDB, book and comic: Open Library, music: MusicBrainz).
  Returns `{source, results: [{source, external_id, media_type, title, original_title, release_date,
  creators, cover, source_url, work_id}]}`; `work_id` is set when the work is already in the catalogue.
  503 with a Polish `detail` when the source is turned off (no key) or does not answer.
  `type=all` (the header search and "Przeglądaj") asks every source in parallel, at most 3 results per
  media type, and adds `unavailable`: the sources that are off or did not answer (no 503 then).
- `GET /api/external/popular/?type=&type=&genre=&year_from=&year_to=&pages_min=&pages_max=` (login, 30/min):
  the most popular works at the sources,
  shown on "Przeglądaj" before anything is typed. `type` may repeat (movie, series, game, book, comic; none:
  the first four, 4 results each); `genre` are our genre names (any of them, at most 5), matched with each
  source's genres (Polish and English names). Music: no results (MusicBrainz has no popularity).
  Years narrow every source at the source; pages narrow books only. Books without chosen years are
  those first published in the last ten years (all-time favourites are 19th century classics).
  Returns `{results, unavailable}` with results shaped like the search; book results have `pages`.
- `POST /api/external/import/` with `{source, external_id, media_type?}` (login, 20/min): gets or creates
  the catalogue work (201 created, 200 already there) and returns it like `GET /api/works/{id}/`.
  `media_type` only chooses between the types of the source (Open Library: `book` or `comic`).
  404 for an id the source does not know (or that has a wrong shape), 503 as above.
  A user may add at most `EXTERNAL_IMPORT_DAILY_LIMIT` (200) **new** works in 24 hours; works already in
  the catalogue do not count. Over the limit: 429 with `{"detail": "...", "code": "import_limit"}`.
- `GET /api/works/{id}/external/` (public, 60/min): `{source, external_id, available, description,
  cover, source_url}` fetched live and cached for `EXTERNAL_LIVE_CACHE_SECONDS` (5 minutes). When the
  source is off or down, `available` is false and `cover` is the stored link. 404 for works without
  a source. Works have read-only `external_source` and `external_id`.

## Tags and recommendations

Library entries have `tags` (ids, only your own can be assigned) and read-only `tag_names`.
Tags are private: only you see them. In other users' libraries `tags` and `tag_names` are empty.

Only catalogue works can be recommended, only to friends (see `SOCIAL_API.md`) and not to yourself. The same recommendation cannot
be sent again while it is unread. It stays in the inbox until the recipient deletes it, or
until the sender, recipient or work is deleted.

## Not covered yet

Editing the credits of catalogue works (own works set theirs with `creators`), average ratings.
Replaced or deleted cover files stay on disk.

## Tests

```powershell
python manage.py test accounts library
```

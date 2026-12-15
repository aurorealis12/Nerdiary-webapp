# Social API: friends and the feed

Log in as described in `AUTH_API.md`. Every endpoint here needs a logged-in user (guests get 403).
Users are named by `username`. Emails are never returned.

| Method | URL | Description |
|---|---|---|
| GET | `/api/friends/` | Your friends, by username: `{"user": {id, username, avatar}, "since"}`. Filter: `search` (part of a username) |
| GET | `/api/friends/requests/` | Requests waiting for your answer: `{"user", "created_at"}`, newest first. `?direction=outgoing` lists the ones you sent |
| GET | `/api/friends/requests/count/` | `{"count": 2}`, for the badge in the header |
| GET | `/api/users/{username}/friendship/` | `{"relation": ...}`, your relation to that user |
| POST | `/api/users/{username}/friendship/` | Send a friend request (201, `request_sent`). If that user already invited you, their request is accepted (200, `friends`) |
| POST | `/api/users/{username}/friendship/accept/` | Accept their request (200, `friends`) |
| POST | `/api/users/{username}/friendship/decline/` | Decline their request (200, `none`) |
| POST | `/api/users/{username}/friendship/cancel/` | Cancel the request you sent (200, `none`) |
| DELETE | `/api/users/{username}/friendship/` | Remove a friend (200, `none`) |
| GET | `/api/feed/` | What your friends did lately, see "Feed" |
| GET | `/api/works/{id}/friends/` | Your friends who have this work: `{"id", "user", "status", "rating", "has_review", "activity_at"}`, by username |

Lists have 20 items per page: `{"count", "next", "previous", "results"}`.

## Relation

`relation` is one of `none`, `friends`, `request_sent` (you invited them), `request_received`
(they invited you) and `self` (your own profile or card). It is also returned by:

- `GET /api/users/?search=`: every user card has `relation` (one query for the whole page),
- `GET /api/users/{username}/`: the profile has `relation` and `friend_count`.

## Rules

- One row per pair, whatever the direction: the database refuses a second request between the same
  two people, and a request to yourself (constraints `unique_friendship_pair`, `no_self_friendship`).
- Declining, cancelling and removing a friend delete the row, so a new request can be sent later.
  There is no blocking yet.
- Limits: 500 friends per person (checked for both people when sending and accepting) and
  50 waiting requests sent by one person. Going over returns 400 with a Polish `detail`.
- Requests to unknown or deactivated users return 404. Deactivated users disappear from friend lists
  and request lists, but their rows are kept.
- Wrong state (a request already sent, already friends, a request to yourself) returns 400; accepting,
  declining or cancelling a request that does not exist, or removing someone who is not a friend, returns 404.

## Feed

`GET /api/feed/` lists your friends' library entries, newest activity first:
`{"id", "user", "activity", "activity_at", "status", "rating", "review", "work_detail"}`.
`activity` is `added`, `finished`, `rated` or `reviewed`.

Library entries keep the last notable activity (`activity`, `activity_at`, migration `0011`).
The API sets it when an entry is added, its status becomes `completed`, its rating changes to a
value, or its review text changes to a non-empty one. Other edits (progress, tags, dates) keep it,
so they do not push the entry up the feed. Entries that existed before the migration got their
`added_at` and the most notable thing about them at that time.

What friends see, in the feed and in `/api/works/{id}/friends/`:

- only catalogue works, never users' own works,
- nothing that the owner put on a hidden list (even if it is also on a public one),
- nothing from deactivated users, and never your own entries.

The feed costs 4 queries per page however many friends you have (tests check it).

## Recommendations

`POST /api/recommendations/` (see `LIBRARY_API.md`) accepts only friends as `recipient`; anyone else
returns 400. Recommendations received before the friendship ended stay in the inbox and keep working
(read, add to library, delete).

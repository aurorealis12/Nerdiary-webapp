# Nerdiary

A personal library for everything you read, watch, play and listen to: books, films, TV series, games,
music and comics, in one place, with friends on the side.

Nerdiary is a team project made by computer science students for a university course.
The app's interface is in Polish.

## What it does

- **Your library.** Add works with a status (planned, in progress, finished, dropped), progress, a 1–5 rating,
  a review, ownership and private tags. The library page groups and filters your works by type and status.
- **Lists.** Make your own lists, public or hidden from other users.
- **Catalogue from the internet.** Search TMDB (films and series), IGDB (games), Open Library (books) and
  MusicBrainz (music) and add a work with one click. Only works somebody added are saved, and descriptions and
  covers are fetched live from the source.
- **Your own works.** Add anything that is missing from the catalogue. Your own works are visible only to you.
- **Browse.** Filter the catalogue by type, genre, year and length. Search ignores Polish accents, and it finds
  works even when the spelling is a bit off.
- **Series and universes.** Works are grouped into series and franchises, and each work page shows the creators'
  other works.
- **Social.** Add friends, send them recommendations (they land in an inbox), follow your friends' activity
  in a feed and see which of your friends have a work. You can also read other users' reviews and like them.
- **Account.** Register and log in, reset or change your password, change your username, add an avatar.

## Tech stack

| Part     | Tools |
|----------|-------|
| Backend  | Python, Django 6, Django REST Framework, PostgreSQL (`pg_trgm`, `unaccent`), drf-spectacular |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, shadcn/ui (Base UI), Vitest |

```
backend/    Django project "core", apps "accounts" (users, auth) and "library" (works, library, social, sources)
frontend/   React app; API calls in src/api/, screens in src/components/, routes in src/router.ts
images/     the mouse mascot drawings
```

## Running it locally (Windows, PowerShell)

You need Python 3.12 or newer, Node.js 22 or newer and PostgreSQL.

### 1. Database

Create a PostgreSQL user and the `nerdiary_dev` database as described in
[backend/DATABASE_SETUP.md](backend/DATABASE_SETUP.md).

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Open `backend/.env` and set at least `SECRET_KEY` and the `DB_*` values. The other settings are optional and
explained in the file:

- `TMDB_API_KEY`, `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` turn on the internet search for films, series and games.
  If a key is empty, that source is off and the rest of the app works as usual.
- `EMAIL_HOST` and the settings below it send password reset emails. Without them the email is printed in the
  terminal.
- `ALLOWED_HOSTS`, `EXTRA_ORIGINS` and `FRONTEND_URL` are for a short demo through a tunnel such as ngrok.

Then create the tables and start the server:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

`seed_demo` is optional. It adds a few works, genres and a franchise to try the app with, and it works only with
`DEBUG=True`.

### 3. Frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards `/api` requests to the backend on port 8000.

### Music albums (optional)

Albums can be imported in bulk from a MusicBrainz data dump, see
[backend/MUSIC_IMPORT.md](backend/MUSIC_IMPORT.md). Use `--limit` to keep the database small.

## Tests and checks

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py makemigrations --check
cd ..\frontend
npm test
npm run lint
npm run build
```

## API documentation

When the backend is running, the generated API schema can be browsed at http://localhost:8000/api/docs/.
Written guides:

- [Authentication and accounts](backend/AUTH_API.md)
- [Library, works, lists and reviews](backend/LIBRARY_API.md)
- [Friends, recommendations and the feed](backend/SOCIAL_API.md)
- [External sources](backend/EXTERNAL_SOURCES.md): terms, what is stored and the limits

## Contributing

- Branch from `dev` with a name like `feature/...`, then open a pull request into `dev`. Pull requests into `dev`
  are squash merged.
- `dev` goes into `main` with a normal merge commit (**Create a merge commit**), not a squash.
  A squash makes the next `dev` → `main` pull request show conflicts.
- Never commit `backend/.env` or API keys.

## Data sources and attributions

Data comes from [TMDB](https://www.themoviedb.org/), [IGDB](https://www.igdb.com/),
[Open Library](https://openlibrary.org/), [MusicBrainz](https://musicbrainz.org/) and the
[Cover Art Archive](https://coverartarchive.org/). This product uses the TMDB API but is not endorsed or certified
by TMDB. The app lists the required attributions on its "Źródła danych" page. Nerdiary is a non-commercial
project.

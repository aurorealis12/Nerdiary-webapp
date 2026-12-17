# Nerdiary

> Working title. A personal, online library for everything you watch, read, play and listen to.

Nerdiary is a web app that helps you keep track of movies, books, games and music: what you have finished, what you are in the middle of, and what you want to get to next. You can also share your picks with friends and get recommendations back.

This is a team project developed by computer science students as part of a university course.

## Running it locally (Windows, PowerShell)

Backend (Django, PostgreSQL). Create the database first: [backend/DATABASE_SETUP.md](backend/DATABASE_SETUP.md).

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env      # then fill in SECRET_KEY and the DB_* values
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo      # optional: demo data
.\.venv\Scripts\python.exe manage.py runserver
```

Frontend (React, Vite), in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

The app runs at http://localhost:5173; Vite passes `/api` to the backend on port 8000.
A temporary tunnel (ngrok) is set up in `backend/.env`, see `backend/.env.example`.

## Checks

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py test
cd ..\frontend
npm test           # Vitest: the API client and the router (npm run test:watch while coding)
npm run lint
npm run build
```

## Documentation

- [Authentication API](backend/AUTH_API.md), [library API](backend/LIBRARY_API.md),
  [social API](backend/SOCIAL_API.md); the generated schema is at `/api/docs/` when the backend runs
- [External catalogue](backend/EXTERNAL_SOURCES.md) (TMDB, IGDB, Open Library, MusicBrainz)
- [Importing albums from MusicBrainz](backend/MUSIC_IMPORT.md)


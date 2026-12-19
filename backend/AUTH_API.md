# Authentication API

Session cookies with CSRF protection. No token is stored in `localStorage`.

| Method | URL | Body | Success |
|---|---|---|---|
| GET | `/api/auth/csrf/` | | 200 `{"csrfToken": "..."}` |
| POST | `/api/auth/register/` | `username`, `email`, `password`, `country` (optional) | 201 user, logged in |
| POST | `/api/auth/login/` | `username`, `password` | 200 user |
| POST | `/api/auth/logout/` | | 204 |
| GET | `/api/auth/me/` | | 200 user |
| PATCH | `/api/auth/me/` | `avatar` (file), `country`, `remove_avatar` (true/false), all optional | 200 user |
| POST | `/api/auth/password/change/` | `current_password`, `new_password` | 200 `{"detail": "..."}` |
| POST | `/api/auth/username/change/` | `username`, `current_password` | 200 user |
| POST | `/api/auth/password-reset/` | `email` | 200 `{"detail": "..."}`, always the same answer |
| POST | `/api/auth/password-reset/confirm/` | `uid`, `token`, `password` | 200 `{"detail": "..."}` |

A user is `{"id", "username", "email", "country", "avatar", "date_joined"}`.

`PATCH /api/auth/me/` changes the logged-in user's own profile. Send `FormData` when there is a
photo, and do not set the `Content-Type` header yourself. The photo must be JPEG, PNG or WebP,
up to 2 MB. It gets a random file name with the extension of its real format (a JPEG sent as
`.png` is saved as `.jpg`), and the old file is deleted when it is replaced or removed. The username and email cannot be changed here. Photos are public (other users see them
on the profile), so `avatar` is also in `GET /api/users/`.

## Changing the password and the username

Both need a logged-in user and the current password (`current_password`), so a session left
open on someone else's computer is not enough to take over the account.

- `POST /api/auth/password/change/` checks `new_password` with Django's password validators and
  refuses the current password again. This session stays logged in (`update_session_auth_hash`);
  the user's other sessions end.
- `POST /api/auth/username/change/` checks the name like registration (letters, digits and
  `@.+-_`, up to 150 characters, unique without regard to letter case). Changing only the case
  of one's own name is allowed. The answer is the updated user. All relations use the user's id,
  so friends, recommendations and the library stay; only links with the old name
  (`/api/users/{old name}/`) stop working, and the old name becomes free for others.
  There is no waiting period between changes, only the throttle.

Errors: 400 invalid data or credentials, 403 not logged in or bad CSRF token,
429 too many attempts (login: 10 per minute, register: 20 per hour,
password reset: 5 per hour, password change and username change: 10 per hour each).

All error messages are in Polish. Field errors are lists
(`{"password": ["..."]}`); a wrong login or link comes as `detail` or `non_field_errors`.

## Password reset

1. `POST /api/auth/password-reset/` with the email. If an active account has it, the user gets
   an email with the link `FRONTEND_URL/reset-hasla?uid=...&token=...` (valid for 1 hour, once).
   The answer is the same for unknown addresses, so nobody can check who has an account.
2. The frontend page at that address sends `uid`, `token` and the new `password` to
   `POST /api/auth/password-reset/confirm/`. A bad or used link gives 400 (`non_field_errors`),
   a weak password gives 400 (`password`) and the link stays valid.
3. After a reset the user's other sessions end and the user logs in with the new password.

In development the email is printed in the terminal that runs `runserver`
(the console mailer). For real emails set `EMAIL_HOST` and the other `EMAIL_*`
variables and `FRONTEND_URL` in `.env` (see `.env.example`).

New API views require a logged-in user by default. Public views must set
`permission_classes = [AllowAny]`.

## Frontend usage

- Use the same host name for both servers: `http://localhost:5173` with
  `http://localhost:8000`. Mixing `localhost` and `127.0.0.1` breaks cookies.
- Send every request with `credentials: "include"`.
- Before a POST, PUT, PATCH or DELETE, get a token and send it in the `X-CSRFToken` header.
  Get a new one after login, registration and logout.

```ts
const API = "http://localhost:8000/api";

async function apiPost(path: string, body?: unknown) {
  const csrf = await fetch(`${API}/auth/csrf/`, { credentials: "include" });
  const { csrfToken } = await csrf.json();
  return fetch(`${API}${path}`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
    body: body ? JSON.stringify(body) : undefined,
  });
}
```

On app start, call `/auth/me/` with `credentials: "include"` to check if the user is logged in.

## Not covered yet

Account deletion, email change and email verification.
The throttle uses Django's local memory cache, so it is only basic protection.
Production also needs HTTPS and secure cookie settings.

## Tests

The database user needs permission to create the test database
(`ALTER ROLE user1 CREATEDB;`, run as `postgres`). Then, from `backend/`:

```powershell
python manage.py test accounts
```

"""The only way the providers talk to the outside world.

Rules from CLAUDE.md: https only, a fixed list of hosts, a timeout, a limit on the response size,
and no redirects (so a response can never send us to an address we did not choose).
Tests mock `request_json`; they never open a connection.
"""

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

from .base import NotFound, ProviderError

ALLOWED_HOSTS = frozenset({
    "api.themoviedb.org",
    "id.twitch.tv",
    "api.igdb.com",
    "openlibrary.org",
    "musicbrainz.org",
})


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # urllib then raises HTTPError with the 3xx code


_opener = urllib.request.build_opener(_NoRedirects)

# Some sources allow only a few requests per second from one address (MusicBrainz 1/s, Open Library 3/s).
_gate_lock = threading.Lock()
_last_request: dict[str, float] = {}


def _wait_for_turn(host: str, min_interval: float) -> None:
    if min_interval <= 0:
        return
    with _gate_lock:
        now = time.monotonic()
        wait = _last_request.get(host, 0.0) + min_interval - now
        if wait > 0:
            time.sleep(wait)
        _last_request[host] = time.monotonic()


# A busy or briefly unreachable source is asked once more after a short pause; never more, so a
# page waits a few seconds at most. 429: too many requests, 502-504: the server is busy or restarting.
RETRY_STATUSES = frozenset({429, 502, 503, 504})
RETRY_PAUSE = 1.0


def user_agent() -> str:
    return f"Nerdiary/1.0 ( {settings.EXTERNAL_CONTACT} )"


def request_json(
    url: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    data: bytes | None = None,
    min_interval: float = 0,
):
    """Sends a GET (or a POST when `data` is given) and returns the decoded JSON."""
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.port not in (None, 443):
        raise ProviderError(f"Address not allowed: {parsed.scheme}://{parsed.hostname}")
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"

    request = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET")
    request.add_header("Accept", "application/json")
    request.add_header("User-Agent", user_agent())
    for name, value in (headers or {}).items():
        request.add_header(name, value)

    limit = settings.EXTERNAL_MAX_RESPONSE_BYTES
    for attempt in range(2):
        _wait_for_turn(parsed.hostname, min_interval)
        try:
            with _opener.open(request, timeout=settings.EXTERNAL_HTTP_TIMEOUT) as response:
                body = response.read(limit + 1)
            break
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise NotFound() from error
            failure = ProviderError(f"HTTP {error.code} from {parsed.hostname}", status=error.code)
            if error.code not in RETRY_STATUSES or attempt:
                raise failure from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt:
                raise ProviderError(f"No answer from {parsed.hostname}") from error
        time.sleep(RETRY_PAUSE)

    if len(body) > limit:
        raise ProviderError(f"Response from {parsed.hostname} is too large")
    try:
        return json.loads(body)
    except ValueError as error:
        raise ProviderError(f"Invalid JSON from {parsed.hostname}") from error

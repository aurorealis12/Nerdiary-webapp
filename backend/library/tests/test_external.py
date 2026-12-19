"""Tests of the external catalogue. No test opens a network connection: `request_json` is mocked,
and the HTTP helper itself is tested with a mocked opener."""

import io
import urllib.error
from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from .. import external
from ..models import BookDetails, Credit, Genre, MusicDetails, Person, Work
from ..providers import NotFound, ProviderError, http
from ..providers.igdb import TOKEN_CACHE_KEY, IGDBProvider, apicalypse_text
from ..providers.musicbrainz import MusicBrainzProvider, lucene_text
from ..providers.openlibrary import OpenLibraryProvider
from ..providers import genres
from ..providers.tmdb import TMDBProvider

User = get_user_model()

TMDB_KEY = "a" * 32
MBID = "b1392450-e666-3926-a536-22c65f834433"


class FakeHttp:
    """Answers `request_json` calls by the first route whose text is in the URL."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, url, **kwargs):
        self.calls.append((url, kwargs))
        for part, answer in self.routes:
            if part in url:
                if isinstance(answer, Exception):
                    raise answer
                return answer(url, kwargs) if callable(answer) else answer
        raise AssertionError(f"Unexpected request: {url}")

    def urls(self):
        return [url for url, _ in self.calls]


def fake_http(test, routes):
    fake = FakeHttp(routes)
    patcher = mock.patch.object(http, "request_json", fake)
    patcher.start()
    test.addCleanup(patcher.stop)
    return fake


TMDB_MOVIE = {
    "id": 438631,
    "title": "Diuna",
    "original_title": "Dune",
    "release_date": "2021-09-15",
    "overview": "Paul Atryda...",
    "poster_path": "/poster1.jpg",
    "genres": [{"id": 878, "name": "Sci-Fi"}, {"id": 12, "name": "Przygodowy"}],
    "credits": {"crew": [
        {"name": "Denis Villeneuve", "job": "Director"},
        {"name": "Hans Zimmer", "job": "Original Music Composer"},
    ]},
}
TMDB_SEARCH = {"results": [
    {"id": 438631, "title": "Diuna", "original_title": "Dune", "release_date": "2021-09-15",
     "poster_path": "/poster1.jpg", "overview": "..."},
    {"id": 2, "title": "", "release_date": ""},  # no title: skipped
    {"id": 3, "title": "Bad poster", "poster_path": "https://evil.example/x.jpg"},
]}


@mock.patch("library.providers.http.time.sleep")
class HttpHelperTests(SimpleTestCase):
    def response(self, body: bytes):
        return mock.MagicMock(__enter__=lambda s: io.BytesIO(body), __exit__=lambda *a: False)

    def test_only_https_and_known_hosts(self, sleep):
        with mock.patch.object(http._opener, "open") as opener:
            for url in (
                "http://api.themoviedb.org/3/movie/1",
                "https://evil.example/3/movie/1",
                "https://api.themoviedb.org:8443/3/movie/1",
                "file:///etc/passwd",
            ):
                with self.assertRaises(ProviderError):
                    http.request_json(url)
            opener.assert_not_called()

    def test_sends_user_agent_and_decodes_json(self, sleep):
        with mock.patch.object(http._opener, "open", return_value=self.response(b'{"ok": 1}')) as opener:
            self.assertEqual(http.request_json("https://openlibrary.org/search.json", params={"q": "a b"}), {"ok": 1})
        request = opener.call_args.args[0]
        self.assertEqual(request.full_url, "https://openlibrary.org/search.json?q=a+b")
        self.assertIn("github.com", request.get_header("User-agent"))
        self.assertEqual(opener.call_args.kwargs["timeout"], 5)

    @override_settings(EXTERNAL_MAX_RESPONSE_BYTES=10)
    def test_too_large_response(self, sleep):
        with mock.patch.object(http._opener, "open", return_value=self.response(b'{"a": "' + b"x" * 20 + b'"}')):
            with self.assertRaises(ProviderError):
                http.request_json("https://openlibrary.org/x.json")

    def test_busy_or_silent_source_is_asked_once_more(self, sleep):
        busy = urllib.error.HTTPError("u", 503, "Busy", {}, None)
        with mock.patch.object(http._opener, "open", side_effect=[busy, self.response(b"[1]")]) as opener:
            self.assertEqual(http.request_json("https://musicbrainz.org/ws/2/x"), [1])
        self.assertEqual(opener.call_count, 2)
        with mock.patch.object(http._opener, "open", side_effect=[TimeoutError(), self.response(b"[2]")]):
            self.assertEqual(http.request_json("https://api.themoviedb.org/3/x"), [2])
        with mock.patch.object(http._opener, "open", side_effect=[busy, busy]) as opener:
            with self.assertRaises(ProviderError) as caught:
                http.request_json("https://musicbrainz.org/ws/2/x")
        self.assertEqual((caught.exception.status, opener.call_count), (503, 2))
        bad_key = urllib.error.HTTPError("u", 401, "Unauthorized", {}, None)
        with mock.patch.object(http._opener, "open", side_effect=bad_key) as opener:
            with self.assertRaises(ProviderError):
                http.request_json("https://api.themoviedb.org/3/x")
        self.assertEqual(opener.call_count, 1)  # not a passing problem

    def test_errors(self, sleep):
        not_found = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        with mock.patch.object(http._opener, "open", side_effect=not_found):
            with self.assertRaises(NotFound):
                http.request_json("https://openlibrary.org/x.json")
        server_error = urllib.error.HTTPError("u", 500, "Error", {}, None)
        with mock.patch.object(http._opener, "open", side_effect=server_error):
            with self.assertRaises(ProviderError) as caught:
                http.request_json("https://openlibrary.org/x.json")
        self.assertEqual(caught.exception.status, 500)
        with mock.patch.object(http._opener, "open", side_effect=TimeoutError()):
            with self.assertRaises(ProviderError):
                http.request_json("https://openlibrary.org/x.json")
        with mock.patch.object(http._opener, "open", return_value=self.response(b"<html>")):
            with self.assertRaises(ProviderError):
                http.request_json("https://openlibrary.org/x.json")

    def test_redirects_are_not_followed(self, sleep):
        handler = http._NoRedirects()
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, "https://evil.example/"))


class ExternalTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # cached answers and throttle counters
        self.alice = User.objects.create_user("alice", "alice@example.com", "x")
        self.client.force_authenticate(self.alice)

    def search(self, q, media_type):
        return self.client.get(reverse("external-search"), {"q": q, "type": media_type})

    def import_work(self, source, external_id, **extra):
        return self.client.post(
            reverse("external-import"), {"source": source, "external_id": external_id, **extra}, format="json"
        )


@override_settings(TMDB_API_KEY=TMDB_KEY)
class TMDBTests(ExternalTestCase):
    def test_search(self):
        fake = fake_http(self, [("/search/movie", TMDB_SEARCH)])
        response = self.search("  Diuna ", "movie")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["source"], "tmdb")
        results = response.data["results"]
        self.assertEqual([r["title"] for r in results], ["Diuna", "Bad poster"])
        self.assertEqual(results[0]["external_id"], "movie:438631")
        self.assertEqual(results[0]["cover"], "https://image.tmdb.org/t/p/w500/poster1.jpg")
        self.assertEqual(results[0]["source_url"], "https://www.themoviedb.org/movie/438631")
        self.assertIsNone(results[0]["work_id"])
        self.assertEqual(results[1]["cover"], "")  # a poster path that is not a plain file name
        params = fake.calls[0][1]["params"]
        self.assertEqual(params["api_key"], TMDB_KEY)
        self.assertEqual(params["query"], "Diuna")
        self.assertEqual(params["language"], "pl-PL")

    @override_settings(TMDB_API_KEY="t" * 200)
    def test_read_access_token_goes_in_header(self):
        fake = fake_http(self, [("/search/tv", {"results": []})])
        self.search("Breaking", "series")
        self.assertEqual(fake.calls[0][1]["headers"], {"Authorization": "Bearer " + "t" * 200})
        self.assertNotIn("api_key", fake.calls[0][1]["params"])

    def test_search_shows_works_already_imported(self):
        work = Work.objects.create(title="Diuna", media_type="movie", external_source="tmdb", external_id="movie:438631")
        fake_http(self, [("/search/movie", TMDB_SEARCH)])
        self.assertEqual(self.search("Diuna", "movie").data["results"][0]["work_id"], work.id)

    def test_search_is_cached(self):
        fake = fake_http(self, [("/search/movie", TMDB_SEARCH)])
        self.search("Diuna", "movie")
        self.search("diuna", "movie")
        self.assertEqual(len(fake.calls), 1)

    def test_search_validation(self):
        fake = fake_http(self, [])
        self.assertEqual(self.search("Du", "movie").status_code, 400)
        self.assertEqual(self.search("Diuna", "").status_code, 400)
        self.assertEqual(self.search("Diuna", "podcast").status_code, 400)
        self.assertEqual(fake.calls, [])

    def test_search_needs_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.search("Diuna", "movie").status_code, 403)

    def test_source_down_gives_503_and_is_not_asked_again_at_once(self):
        fake = fake_http(self, [("/search/movie", ProviderError("HTTP 500", status=500))])
        response = self.search("Diuna", "movie")
        self.assertEqual(response.status_code, 503)
        self.assertIn("TMDB", response.data["detail"])
        self.search("Diuna", "movie")
        self.assertEqual(len(fake.calls), 1)

    @override_settings(TMDB_API_KEY="")
    def test_missing_key_turns_tmdb_off(self):
        fake = fake_http(self, [])
        self.assertEqual(self.search("Diuna", "movie").status_code, 503)
        self.assertEqual(self.import_work("tmdb", "movie:1").status_code, 503)
        self.assertEqual(fake.calls, [])

    def test_search_is_throttled(self):
        fake_http(self, [("/search/movie", {"results": []})])
        codes = [self.search(f"Diuna {i}", "movie").status_code for i in range(31)]
        self.assertEqual(codes[:30], [200] * 30)
        self.assertEqual(codes[30], 429)

    def test_import_creates_a_small_catalogue_work(self):
        fake = fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        Genre.objects.create(name="sci-fi")
        response = self.import_work("tmdb", "movie:438631")
        self.assertEqual(response.status_code, 201)
        work = Work.objects.get(pk=response.data["id"])
        self.assertIsNone(work.created_by)
        self.assertEqual((work.external_source, work.external_id), ("tmdb", "movie:438631"))
        self.assertEqual((work.title, work.original_title, work.media_type), ("Diuna", "Dune", "movie"))
        self.assertEqual(work.release_date, date(2021, 9, 15))
        self.assertEqual(work.cover_url, "https://image.tmdb.org/t/p/w500/poster1.jpg")
        self.assertEqual(work.description, "")  # fetched live, never stored
        self.assertEqual(sorted(g.name for g in work.genres.all()), ["Przygodowy", "sci-fi"])  # existing genre reused
        credit = Credit.objects.get(work=work)
        self.assertEqual((str(credit.person), credit.role), ("Denis Villeneuve", "director"))
        self.assertEqual(response.data["external_source"], "tmdb")
        self.assertEqual(response.data["cover"], work.cover_url)
        self.assertIn("append_to_response", fake.calls[0][1]["params"])

    def test_import_twice_returns_the_same_work(self):
        fake = fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        first = self.import_work("tmdb", "movie:438631")
        second = self.import_work("tmdb", "movie:438631")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Work.objects.filter(external_source="tmdb").count(), 1)
        self.assertEqual(len(fake.calls), 1)

    def test_import_rejects_bad_input_without_asking_the_source(self):
        fake = fake_http(self, [])
        for external_id in ("438631", "movie:abc", "movie:1/../../x", "tv:1?x=1", ""):
            self.assertEqual(self.import_work("tmdb", external_id).status_code, 404, external_id)
        self.assertEqual(self.import_work("imdb", "tt1").status_code, 400)
        self.assertEqual(self.import_work("tmdb", ["movie:1"]).status_code, 400)
        self.assertEqual(fake.calls, [])

    def test_import_of_unknown_work(self):
        fake_http(self, [("/movie/9", NotFound())])
        self.assertEqual(self.import_work("tmdb", "movie:9").status_code, 404)
        self.assertFalse(Work.objects.exists())

    def test_import_needs_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.import_work("tmdb", "movie:1").status_code, 403)

    def imported(self, user, hours_ago, n=1):
        for i in range(n):
            Work.objects.create(
                title=f"Imported {hours_ago} {i}", media_type="movie", external_source="tmdb",
                external_id=f"movie:{900000 + hours_ago * 100 + i}", imported_by=user,
                imported_at=timezone.now() - timedelta(hours=hours_ago),
            )

    def test_import_records_who_added_the_work_but_does_not_show_it(self):
        fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        response = self.import_work("tmdb", "movie:438631")
        work = Work.objects.get(pk=response.data["id"])
        self.assertEqual(work.imported_by, self.alice)
        self.assertIsNotNone(work.imported_at)
        self.assertNotIn("imported_by", response.data)
        self.assertNotIn("alice", response.content.decode())

    @override_settings(EXTERNAL_IMPORT_DAILY_LIMIT=2)
    def test_daily_import_limit_counts_new_works_of_the_last_24_hours(self):
        fake = fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        self.imported(self.alice, hours_ago=1, n=2)
        response = self.import_work("tmdb", "movie:438631")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.data["code"], "import_limit")
        self.assertIn("2 nowych dzieł", response.data["detail"])
        self.assertEqual(fake.calls, [])  # the source is not asked
        self.assertFalse(Work.objects.filter(external_id="movie:438631").exists())

        # Works already in the catalogue do not count and can still be added.
        existing = Work.objects.filter(imported_by=self.alice).first()
        again = self.import_work("tmdb", existing.external_id)
        self.assertEqual((again.status_code, again.data["id"]), (200, existing.id))

        # Another user has a limit of their own.
        bob = User.objects.create_user("bob", "bob@example.com", "x")
        self.client.force_authenticate(bob)
        self.assertEqual(self.import_work("tmdb", "movie:438631").status_code, 201)

    @override_settings(EXTERNAL_IMPORT_DAILY_LIMIT=2)
    def test_imports_older_than_a_day_do_not_count(self):
        fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        self.imported(self.alice, hours_ago=25, n=2)
        self.imported(self.alice, hours_ago=2)
        self.assertEqual(self.import_work("tmdb", "movie:438631").status_code, 201)

    @override_settings(EXTERNAL_IMPORT_DAILY_LIMIT=0)
    def test_limit_zero_turns_it_off(self):
        fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        self.imported(self.alice, hours_ago=1, n=3)
        self.assertEqual(self.import_work("tmdb", "movie:438631").status_code, 201)

    @override_settings(EXTERNAL_IMPORT_DAILY_LIMIT=1)
    def test_limit_is_checked_again_when_saving(self):
        # Another request saved a work while this one was asking the source.
        fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        real_fetch = external.fetch

        def fetch_while_another_import_lands(*args):
            self.imported(self.alice, hours_ago=0)
            return real_fetch(*args)

        with mock.patch.object(external, "fetch", fetch_while_another_import_lands):
            response = self.import_work("tmdb", "movie:438631")
        self.assertEqual(response.status_code, 429)
        self.assertFalse(Work.objects.filter(external_id="movie:438631").exists())

    def test_series_creators_and_english_overview_fallback(self):
        series = {
            "id": 1396, "name": "Breaking Bad", "original_name": "Breaking Bad", "first_air_date": "2008-01-20",
            "overview": "", "created_by": [{"name": "Vince Gilligan"}], "genres": [{"name": "Dramat"}],
        }
        fake = fake_http(self, [
            ("/tv/1396", lambda url, kw: series if kw["params"]["language"] == "pl-PL" else {"overview": "Walter White..."}),
        ])
        work = TMDBProvider().fetch("tv:1396")
        self.assertEqual(work.media_type, "series")
        self.assertEqual(work.original_title, "")  # the same as the title
        self.assertEqual(work.creators, ["Vince Gilligan"])
        self.assertEqual(work.description, "Walter White...")  # no Polish overview: the English one
        self.assertEqual([kw["params"]["language"] for _, kw in fake.calls], ["pl-PL", "en-US"])


@override_settings(TMDB_API_KEY=TMDB_KEY)
class LiveDetailsTests(ExternalTestCase):
    def setUp(self):
        super().setUp()
        self.work = Work.objects.create(
            title="Diuna", media_type="movie", external_source="tmdb", external_id="movie:438631",
            cover_url="https://image.tmdb.org/t/p/w500/old.jpg",
        )
        self.url = reverse("work-external", args=[self.work.id])

    def test_description_and_cover_are_fetched_live(self):
        fake = fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        self.client.force_authenticate(None)  # work pages are public
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {
            "source": "tmdb",
            "external_id": "movie:438631",
            "available": True,
            "description": "Paul Atryda...",
            "cover": "https://image.tmdb.org/t/p/w500/poster1.jpg",
            "source_url": "https://www.themoviedb.org/movie/438631",
        })
        self.client.get(self.url)
        self.assertEqual(len(fake.calls), 1)  # the second view comes from the cache
        self.work.refresh_from_db()
        self.assertEqual(self.work.description, "")

    @override_settings(EXTERNAL_LIVE_CACHE_SECONDS=0)
    def test_cache_time_is_a_setting(self):
        fake = fake_http(self, [("/movie/438631", TMDB_MOVIE)])
        self.client.get(self.url)
        self.client.get(self.url)
        self.assertEqual(len(fake.calls), 2)

    def test_source_down_shows_the_stored_basics(self):
        fake_http(self, [("/movie/438631", ProviderError("timeout"))])
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["available"])
        self.assertEqual(response.data["description"], "")
        self.assertEqual(response.data["cover"], "https://image.tmdb.org/t/p/w500/old.jpg")

    @override_settings(TMDB_API_KEY="")
    def test_missing_key(self):
        fake = fake_http(self, [])
        self.assertFalse(self.client.get(self.url).data["available"])
        self.assertEqual(fake.calls, [])

    def test_work_without_a_source(self):
        own = Work.objects.create(title="Mine", media_type="book")
        self.assertEqual(self.client.get(reverse("work-external", args=[own.id])).status_code, 404)

    def test_work_detail_has_the_source(self):
        response = self.client.get(reverse("work-detail", args=[self.work.id]))
        self.assertEqual(response.data["external_source"], "tmdb")
        self.assertEqual(response.data["external_id"], "movie:438631")


IGDB_GAME = {
    "id": 1942, "name": "The Witcher 3: Wild Hunt", "slug": "the-witcher-3-wild-hunt",
    "first_release_date": 1431993600, "cover": {"id": 1, "image_id": "co1wyy"},
    "genres": [{"id": 12, "name": "Role-playing (RPG)"}],
    "involved_companies": [
        {"developer": True, "company": {"name": "CD Projekt RED"}},
        {"developer": False, "company": {"name": "Bandai Namco"}},
    ],
    "summary": "Geralt...",
}


@override_settings(IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class IGDBTests(ExternalTestCase):
    def routes(self, games):
        return [
            ("id.twitch.tv", {"access_token": "token1", "expires_in": 5000000, "token_type": "bearer"}),
            ("api.igdb.com", games),
        ]

    def test_search_and_token_cache(self):
        fake = fake_http(self, self.routes([IGDB_GAME]))
        response = self.search('Witcher"; fields *; where id = 1', "game")
        self.assertEqual(response.status_code, 200)
        result = response.data["results"][0]
        self.assertEqual(result["external_id"], "1942")
        self.assertEqual(result["release_date"], "2015-05-19")
        self.assertEqual(result["creators"], ["CD Projekt RED"])  # developers only
        self.assertEqual(result["cover"], "https://images.igdb.com/igdb/image/upload/t_cover_big/co1wyy.jpg")
        self.assertEqual(result["source_url"], "https://www.igdb.com/games/the-witcher-3-wild-hunt")
        # One result only: the titles in other languages are asked too (third call).
        token_call, query_call, other_names = fake.calls
        self.assertTrue(other_names[0].endswith("/alternative_names"))
        self.assertEqual(token_call[1]["params"]["grant_type"], "client_credentials")
        self.assertEqual(query_call[1]["headers"]["Authorization"], "Bearer token1")
        self.assertEqual(query_call[1]["headers"]["Client-ID"], "client")
        body = query_call[1]["data"].decode()
        self.assertTrue(body.startswith('search "Witcher fields * where id = 1"; fields'))
        self.assertEqual(query_call[1]["min_interval"], 0.25)
        self.search("Cyberpunk", "game")
        self.assertEqual(fake.urls().count("https://id.twitch.tv/oauth2/token"), 1)  # token reused

    def test_expired_token_is_renewed_once(self):
        answers = iter([ProviderError("HTTP 401", status=401), [IGDB_GAME]])

        def games(url, kwargs):
            answer = next(answers)
            if isinstance(answer, Exception):
                raise answer
            return answer

        cache.set(TOKEN_CACHE_KEY, "old")
        fake = fake_http(self, [("id.twitch.tv", {"access_token": "new", "expires_in": 100}), ("api.igdb.com", games)])
        work = IGDBProvider().fetch("1942")
        self.assertEqual(work.description, "Geralt...")
        self.assertEqual(fake.calls[-1][1]["headers"]["Authorization"], "Bearer new")
        self.assertIn("where id = 1942;", fake.calls[-1][1]["data"].decode())

    def test_import(self):
        fake_http(self, self.routes([IGDB_GAME]))
        response = self.import_work("igdb", "1942")
        self.assertEqual(response.status_code, 201)
        work = Work.objects.get(pk=response.data["id"])
        self.assertEqual((work.media_type, work.external_id), ("game", "1942"))
        self.assertEqual(Credit.objects.get(work=work).role, "developer")
        self.assertEqual(work.description, "")

    def test_unknown_game(self):
        fake_http(self, self.routes([]))
        with self.assertRaises(NotFound):
            IGDBProvider().fetch("5")

    @override_settings(IGDB_CLIENT_SECRET="")
    def test_missing_secret_turns_igdb_off(self):
        fake = fake_http(self, [])
        self.assertEqual(self.search("Witcher", "game").status_code, 503)
        self.assertEqual(fake.calls, [])

    def test_query_text_cannot_break_out(self):
        self.assertEqual(apicalypse_text('a"b\\c;d'), "a b c d")


class OpenLibraryTests(ExternalTestCase):
    SEARCH = {"docs": [
        {"key": "/works/OL2852373W", "title": "Lalka", "author_name": ["Bolesław Prus"],
         "first_publish_year": 1890, "cover_i": 912117, "number_of_pages_median": 680},
        {"key": "/books/OL1M", "title": "An edition, not a work"},
        {"key": "/works/OL5W", "title": "No cover"},
    ]}
    WORK = {
        "key": "/works/OL2852373W", "title": "Lalka", "first_publish_date": "1949",
        "description": {"type": "/type/text", "value": "Powieść  o\n\nWokulskim"}, "covers": [912117],
        "type": {"key": "/type/work"},
    }

    def test_search(self):
        fake = fake_http(self, [("search.json", self.SEARCH)])
        results = self.search("Lalka", "comic").data["results"]
        self.assertEqual([r["external_id"] for r in results], ["OL2852373W", "OL5W"])
        self.assertEqual(results[0]["media_type"], "comic")
        self.assertEqual(results[0]["cover"], "https://covers.openlibrary.org/b/id/912117-L.jpg")
        self.assertEqual(results[0]["creators"], ["Bolesław Prus"])
        self.assertEqual(results[1]["cover"], "")
        self.assertEqual(fake.calls[0][1]["min_interval"], 0.34)

    def test_fetch_and_import_as_comic(self):
        fake_http(self, [("/works/OL2852373W.json", self.WORK), ("search.json", self.SEARCH)])
        work = OpenLibraryProvider().fetch("OL2852373W")
        self.assertEqual(work.description, "Powieść o\n\nWokulskim")
        self.assertEqual(work.release_date, date(1890, 1, 1))  # the first edition, not the work record's date
        self.assertEqual(work.pages, 680)
        response = self.import_work("openlibrary", "OL2852373W", media_type="comic")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["media_type"], "comic")
        # The page count is kept: the browse page filters books by length.
        self.assertEqual(BookDetails.objects.get(work_id=response.data["id"]).page_count, 680)
        self.assertEqual(Credit.objects.get(work_id=response.data["id"]).role, "author")

    def test_media_type_of_another_source_is_ignored(self):
        fake_http(self, [("/works/OL2852373W.json", self.WORK), ("search.json", self.SEARCH)])
        self.assertEqual(self.import_work("openlibrary", "OL2852373W", media_type="game").data["media_type"], "book")

    def test_redirected_work_is_not_found(self):
        fake_http(self, [("/works/OL9W.json", {"type": {"key": "/type/redirect"}, "location": "/works/OL1W"})])
        with self.assertRaises(NotFound):
            OpenLibraryProvider().fetch("OL9W")


class MusicBrainzTests(ExternalTestCase):
    GROUP = {
        "id": MBID, "title": "OK Computer", "first-release-date": "1997-05-21", "primary-type": "Album",
        "secondary-types": [], "artist-credit": [{"name": "Radiohead", "artist": {"name": "Radiohead"}}],
        "genres": [{"name": "alternative rock", "count": 10}],
    }

    def test_search_escapes_lucene(self):
        fake = fake_http(self, [("release-group", {"release-groups": [self.GROUP, {"id": "not-a-uuid", "title": "x"}]})])
        results = self.search("OK: Computer (1997)", "music").data["results"]
        self.assertEqual([r["external_id"] for r in results], [MBID])
        self.assertEqual(results[0]["cover"], f"https://coverartarchive.org/release-group/{MBID}/front-500")
        params = fake.calls[0][1]["params"]
        self.assertEqual(params["query"], r"OK\: Computer \(1997\)")
        self.assertEqual(params["fmt"], "json")
        self.assertEqual(fake.calls[0][1]["min_interval"], 1.0)

    def test_lucene_text(self):
        self.assertEqual(lucene_text('AC/DC "live"'), r'AC\/DC \"live\"')

    def test_import_creates_music_details(self):
        fake = fake_http(self, [(f"/release-group/{MBID}", self.GROUP)])
        response = self.import_work("musicbrainz", MBID)
        self.assertEqual(response.status_code, 201)
        work = Work.objects.get(pk=response.data["id"])
        self.assertEqual(str(work.music.musicbrainz_id), MBID)
        self.assertEqual(work.music.kind, "album")
        self.assertEqual([g.name for g in work.genres.all()], ["Alternative rock"])
        self.assertEqual(fake.calls[0][1]["params"]["inc"], "artist-credits genres")

    def test_album_from_import_albums_is_reused(self):
        album = Work.objects.create(title="OK Computer", media_type="music")
        MusicDetails.objects.create(work=album, musicbrainz_id=MBID)
        fake = fake_http(self, [])
        response = self.import_work("musicbrainz", MBID)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], album.id)
        album.refresh_from_db()
        self.assertEqual((album.external_source, album.external_id), ("musicbrainz", MBID))
        self.assertEqual(fake.calls, [])

    def test_fetch_of_bad_answer(self):
        fake_http(self, [("release-group", {"id": MBID})])  # no title
        with self.assertRaises(NotFound):
            MusicBrainzProvider().fetch(MBID)


@override_settings(TMDB_API_KEY=TMDB_KEY, IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class SearchAllTests(ExternalTestCase):
    """The header search: every source at once, a few results of each."""

    def routes(self, igdb_answer):
        movies = {"results": [
            {"id": n, "title": f"Diuna {n}", "release_date": "2021-01-01"} for n in range(1, 6)
        ]}
        return [
            ("/search/movie", movies),
            ("/search/tv", {"results": [{"id": 7, "name": "Diuna: Proroctwo"}]}),
            ("id.twitch.tv", {"access_token": "t", "expires_in": 5000000}),
            ("api.igdb.com", igdb_answer),
            ("openlibrary.org", OpenLibraryTests.SEARCH),
            ("musicbrainz.org", {"release-groups": [MusicBrainzTests.GROUP]}),
        ]

    def test_all_sources_a_few_each(self):
        fake = fake_http(self, self.routes([IGDB_GAME]))
        response = self.search("Diuna", "all")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["source"], "all")
        self.assertEqual(response.data["unavailable"], [])
        by_type = {}
        for result in response.data["results"]:
            by_type.setdefault(result["media_type"], []).append(result["external_id"])
        self.assertEqual(by_type["movie"], ["movie:1", "movie:2", "movie:3"])  # 3 of 5
        self.assertEqual(by_type["series"], ["tv:7"])
        self.assertEqual(by_type["game"], ["1942"])
        self.assertEqual(by_type["book"], ["OL2852373W", "OL5W"])
        self.assertEqual(by_type["music"], [MBID])
        # The search, then the other-language titles (fewer than 5 results).
        self.assertEqual(len([url for url in fake.urls() if "api.igdb.com" in url]), 2)

    def test_a_source_that_is_down_is_skipped(self):
        fake_http(self, self.routes(ProviderError("HTTP 500", status=500)))
        response = self.search("Diuna", "all")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["unavailable"], ["igdb"])
        self.assertNotIn("game", {r["media_type"] for r in response.data["results"]})

    @override_settings(TMDB_API_KEY="", IGDB_CLIENT_ID="")
    def test_sources_without_keys_are_listed(self):
        routes = [r for r in self.routes([]) if "openlibrary" in r[0] or "musicbrainz" in r[0]]
        fake_http(self, routes)
        response = self.search("Diuna", "all")
        self.assertEqual(response.data["unavailable"], ["igdb", "tmdb"])
        self.assertEqual({r["media_type"] for r in response.data["results"]}, {"book", "music"})

    def test_existing_works_are_matched_by_source_and_id(self):
        work = Work.objects.create(title="OK Computer", media_type="music", external_source="musicbrainz", external_id=MBID)
        Work.objects.create(title="Other", media_type="book", external_source="tmdb", external_id="OL5W")  # another source
        fake_http(self, self.routes([]))
        results = {r["external_id"]: r["work_id"] for r in self.search("Diuna", "all").data["results"]}
        self.assertEqual(results[MBID], work.id)
        self.assertIsNone(results["OL5W"])


class GenreMatchingTests(SimpleTestCase):
    def test_keys(self):
        from ..providers import genres

        self.assertEqual(genres.key("Przygodowy"), "adventure")
        self.assertEqual(genres.key("Kryminał"), "crime")
        self.assertEqual(genres.key("Science  Fiction"), "science fiction")
        self.assertEqual(genres.key("Sci-Fi"), "science fiction")
        self.assertEqual(genres.keys_of_source_name("Sci-Fi & Fantasy"), {"sci-fi & fantasy", "science fiction", "fantasy"})
        self.assertIn("adventure", genres.keys_of_source_name("Akcja i Przygoda"))
        self.assertIn("rpg", genres.keys_of_source_name("Role-playing (RPG)"))

    def test_wanted_keys_are_limited(self):
        from ..providers import genres

        self.assertEqual(genres.wanted_keys(["Fantasy", "fantasy", "x" * 60, 5, "", "Akcja"]), ["fantasy", "action"])
        self.assertEqual(len(genres.wanted_keys([f"g{i}" for i in range(20)])), 5)

    def test_match_ids(self):
        from ..providers import genres

        source = [(1, "Akcja"), (2, "Sci-Fi & Fantasy"), (3, "Dramat")]
        self.assertEqual(genres.match_ids(source, ["fantasy", "action"]), [1, 2])
        self.assertEqual(genres.match_ids(source, ["western"]), [])


TMDB_GENRES = {"genres": [{"id": 14, "name": "Fantasy"}, {"id": 878, "name": "Sci-Fi"}, {"id": 12, "name": "Przygodowy"}]}


@override_settings(TMDB_API_KEY=TMDB_KEY, IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class PopularTests(ExternalTestCase):
    def popular(self, types=(), genres=(), **filters):
        return self.client.get(reverse("external-popular"), {"type": list(types), "genre": list(genres), **filters})

    @staticmethod
    def books(url, kwargs):
        if "subject_key:" in kwargs["params"]["q"]:
            return {"docs": [{"key": "/works/OL7W", "title": "Hobbit", "author_name": ["J.R.R. Tolkien"],
                              "cover_i": 14, "first_publish_year": 1937, "number_of_pages_median": 310}]}
        return OpenLibraryTests.SEARCH

    def routes(self):
        return [
            ("/genre/", TMDB_GENRES),
            ("/discover/movie", TMDB_SEARCH),
            ("/discover/tv", {"results": [{"id": 7, "name": "Gra o tron"}]}),
            ("id.twitch.tv", {"access_token": "t", "expires_in": 5000000}),
            ("/v4/genres", [{"id": 12, "name": "Role-playing (RPG)"}, {"id": 31, "name": "Adventure"}]),
            ("api.igdb.com/v4/games", [IGDB_GAME]),
            ("openlibrary.org/search.json", self.books),
        ]

    def test_without_anything_four_types_a_few_each(self):
        fake_http(self, self.routes())
        response = self.popular()
        self.assertEqual(response.status_code, 200)
        types = [r["media_type"] for r in response.data["results"]]
        self.assertEqual(sorted(set(types)), ["book", "game", "movie", "series"])
        self.assertLessEqual(types.count("movie"), 4)
        self.assertEqual(response.data["unavailable"], [])

    def test_one_type_with_a_genre(self):
        fake = fake_http(self, self.routes())
        response = self.popular(["movie"], ["Fantasy", "Przygodowy"])
        self.assertEqual([r["external_id"] for r in response.data["results"]], ["movie:438631", "movie:3"])
        discover = next(kw for url, kw in fake.calls if "/discover/movie" in url)
        self.assertEqual(discover["params"]["with_genres"], "14|12")
        self.assertEqual(discover["params"]["sort_by"], "popularity.desc")
        self.assertEqual(discover["params"]["vote_count.gte"], 100)
        self.popular(["movie"], ["Fantasy"])
        self.assertEqual(len([u for u in fake.urls() if "/genre/" in u]), 2)  # pl and en, then from the cache

    def test_series_leave_out_talk_shows(self):
        fake = fake_http(self, self.routes())
        self.popular(["series"])
        discover = next(kw for url, kw in fake.calls if "/discover/tv" in url)
        self.assertEqual(discover["params"]["without_genres"], "10763,10764,10766,10767")

    def test_a_genre_the_source_does_not_know_gives_nothing(self):
        fake = fake_http(self, self.routes())
        self.assertEqual(self.popular(["movie"], ["Jazz"]).data["results"], [])
        self.assertFalse(any("/discover/" in u for u in fake.urls()))

    def test_games_by_genre(self):
        fake = fake_http(self, self.routes())
        results = self.popular(["game"], ["RPG"]).data["results"]
        self.assertEqual([r["external_id"] for r in results], ["1942"])
        body = next(kw["data"].decode() for url, kw in fake.calls if url.endswith("/v4/games"))
        self.assertIn("where total_rating_count > 20 & genres = (12);", body)
        self.assertIn("sort total_rating_count desc;", body)

    def test_books_recent_ones_most_read(self):
        fake = fake_http(self, self.routes())
        first = self.popular(["book"]).data["results"][0]
        self.assertEqual((first["external_id"], first["pages"]), ("OL2852373W", 680))
        params = fake.calls[-1][1]["params"]
        self.assertEqual(params["sort"], "readinglog")
        # Without chosen years: the last ten years, not the classics of all time.
        self.assertEqual(params["q"], f"first_publish_year:[{date.today().year - 10} TO *]")
        result = self.popular(["book"], ["Sci-Fi"]).data["results"][0]
        self.assertEqual((result["title"], result["creators"], result["release_date"]), ("Hobbit", ["J.R.R. Tolkien"], "1937-01-01"))
        self.assertEqual(result["cover"], "https://covers.openlibrary.org/b/id/14-L.jpg")
        self.assertTrue(fake.calls[-1][1]["params"]["q"].startswith("subject_key:science_fiction AND "))

    def test_years_and_pages_at_the_sources(self):
        fake = fake_http(self, self.routes())
        self.popular(["book"], year_from=1900, year_to=1950, pages_max=200)
        self.assertEqual(
            fake.calls[-1][1]["params"]["q"],
            "first_publish_year:[1900 TO 1950] AND number_of_pages_median:[0 TO 200]",
        )
        self.popular(["book"], year_to=1950, pages_min=400)
        self.assertEqual(
            fake.calls[-1][1]["params"]["q"], "first_publish_year:[* TO 1950] AND number_of_pages_median:[400 TO 100000]"
        )
        self.popular(["movie", "series", "game"], year_from=1990, year_to=1999)
        movie = next(kw for url, kw in fake.calls if "/discover/movie" in url)["params"]
        self.assertEqual((movie["primary_release_date.gte"], movie["primary_release_date.lte"]), ("1990-01-01", "1999-12-31"))
        tv = next(kw for url, kw in fake.calls if "/discover/tv" in url)["params"]
        self.assertEqual(tv["first_air_date.gte"], "1990-01-01")
        body = next(kw["data"].decode() for url, kw in fake.calls if url.endswith("/v4/games"))
        self.assertIn("first_release_date >= 631152000 & first_release_date < 946684800", body)
        self.assertEqual(self.popular(["book"], year_from="19x").status_code, 400)

    def test_comics_and_music(self):
        fake = fake_http(self, self.routes())
        self.assertEqual(self.popular(["comic"]).data["results"][0]["media_type"], "comic")
        self.assertTrue(fake.calls[-1][1]["params"]["q"].startswith("subject_key:comics AND "))
        self.assertEqual(self.popular(["music"]).data["results"], [])  # MusicBrainz has no popularity

    def test_source_down_is_listed(self):
        routes = [r for r in self.routes() if "discover" not in r[0]] + [("/discover/", ProviderError("HTTP 500", status=500))]
        fake_http(self, routes)
        response = self.popular()
        self.assertEqual(response.data["unavailable"], ["tmdb"])
        self.assertNotIn("movie", {r["media_type"] for r in response.data["results"]})

    def test_needs_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.popular().status_code, 403)



class GenreBrowseTests(APITestCase):
    def setUp(self):
        self.adventure = Genre.objects.create(name="Adventure")
        self.przygodowy = Genre.objects.create(name="Przygodowy")
        self.jazz = Genre.objects.create(name="Jazz")
        self.own = Genre.objects.create(name="Tylko moje")
        film = Work.objects.create(title="Film", media_type=Work.MediaType.MOVIE)
        film.genres.add(self.adventure)
        album = Work.objects.create(title="Album", media_type=Work.MediaType.MUSIC)
        album.genres.add(self.jazz)
        owner = User.objects.create_user(username="ola", password="x")
        mine = Work.objects.create(title="Moje", media_type=Work.MediaType.MOVIE, created_by=owner)
        mine.genres.add(self.own)

    def genres(self, *types):
        response = self.client.get(reverse("genre-browse"), {"type": list(types)})
        self.assertEqual(response.status_code, 200)
        return {entry["name"]: sorted(entry["ids"]) for entry in response.data}

    def test_one_genre_with_both_names(self):
        movie = self.genres("movie")
        self.assertEqual(movie["Przygodowy"], sorted([self.adventure.id, self.przygodowy.id]))
        self.assertNotIn("Adventure", movie)
        self.assertIn("Kryminał", movie)  # offered for films, not in the catalogue yet
        self.assertEqual(movie["Kryminał"], [])

    def test_genres_depend_on_the_type(self):
        music = self.genres("music")
        self.assertEqual(music["Jazz"], [self.jazz.id])
        self.assertNotIn("Przygodowy", music)
        self.assertNotIn("Jazz", self.genres("game"))
        self.assertNotIn("Tylko moje", self.genres("movie"))  # private works do not count
        self.assertIn("RPG", self.genres("game"))

    def test_without_a_type_every_genre_once(self):
        names = list(self.genres())
        self.assertEqual(len(names), len({genres.key(n) for n in names}))


@override_settings(TMDB_API_KEY=TMDB_KEY, IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class ByCreatorProviderTests(ExternalTestCase):
    TWITCH = ("id.twitch.tv", {"access_token": "t", "expires_in": 5000000})

    def test_tmdb_directors_films_by_votes(self):
        fake = fake_http(self, [
            ("/search/person", {"results": [{"id": 9, "name": "Denis Villeneuve"}, {"id": 10, "name": "Other"}]}),
            ("/person/9/combined_credits", {"crew": [
                {"id": 1, "media_type": "movie", "title": "Sicario", "job": "Director", "vote_count": 10},
                {"id": 2, "media_type": "movie", "title": "Diuna", "job": "Director", "vote_count": 99},
                {"id": 3, "media_type": "movie", "title": "Produced only", "job": "Producer", "vote_count": 500},
                {"id": 4, "media_type": "tv", "name": "A series", "job": "Creator", "vote_count": 5},
            ]}),
        ])
        results = TMDBProvider().by_creator("Denis Villeneuve", "movie")
        self.assertEqual([r.external_id for r in results], ["movie:2", "movie:1", "tv:4"])
        self.assertIn("/person/9/combined_credits", fake.urls()[1])

    def test_tmdb_unknown_person(self):
        fake_http(self, [("/search/person", {"results": [{"id": 9, "name": "Somebody Else"}]})])
        self.assertEqual(TMDBProvider().by_creator("Denis Villeneuve", "movie"), [])

    def test_igdb_studio_games_by_ratings(self):
        fake = fake_http(self, [
            self.TWITCH,
            ("/v4/companies", [{"id": 401, "developed": [1942, 7]}]),
            ("/v4/games", [IGDB_GAME]),
        ])
        results = IGDBProvider().by_creator('CD "Projekt"; RED', "game")
        self.assertEqual([r.external_id for r in results], ["1942"])
        company = next(kw["data"].decode() for url, kw in fake.calls if url.endswith("/companies"))
        self.assertIn('where name = "CD Projekt RED";', company)
        games = next(kw["data"].decode() for url, kw in fake.calls if url.endswith("/games"))
        self.assertIn("where id = (1942,7); sort total_rating_count desc;", games)

    def test_igdb_polish_titles(self):
        fake = fake_http(self, [
            self.TWITCH,
            ("/v4/alternative_names", [{"id": 5, "game": 1942}, {"id": 6, "game": 1942}]),
            ("/v4/games", lambda url, kw: [] if kw["data"].startswith(b"search") else [IGDB_GAME]),
        ])
        results = IGDBProvider().search("Wiedźmin", "game")
        self.assertEqual([r.title for r in results], ["The Witcher 3: Wild Hunt"])
        names = next(kw["data"].decode() for url, kw in fake.calls if url.endswith("/alternative_names"))
        self.assertIn('where name ~ *"Wiedźmin"*;', names)

    def test_open_library_author_with_the_same_name_only(self):
        fake = fake_http(self, [("/search.json", {"docs": [
            {"key": "/works/OL1W", "title": "Krew elfów", "author_name": ["Andrzej Sapkowski"]},
            {"key": "/works/OL2W", "title": "Someone else", "author_name": ["Andrzej Sapkowsky Jr"]},
        ]})])
        results = OpenLibraryProvider().by_creator("Andrzej Sapkowski", "book")
        self.assertEqual([r.external_id for r in results], ["OL1W"])
        params = fake.calls[0][1]["params"]
        self.assertEqual((params["author"], params["sort"]), ("Andrzej Sapkowski", "editions"))

    def test_musicbrainz_studio_albums_newest_first(self):
        def group(gid, title, date, artist="Darkthrone", secondary=()):
            return {"id": gid, "title": title, "first-release-date": date, "primary-type": "Album",
                    "secondary-types": list(secondary), "artist-credit": [{"name": artist}]}
        ids = [f"b1392450-e666-3926-a536-22c65f83443{n}" for n in range(5)]
        fake = fake_http(self, [("release-group", {"release-groups": [
            group(ids[0], "Old", "1992-03-02"),
            group(ids[1], "New", "2010-01-01"),
            group(ids[2], "Best of", "2000-01-01", secondary=["Compilation"]),
            group(ids[3], "Other band", "2005-01-01", artist="Darkthrone Tribute"),
        ]})])
        results = MusicBrainzProvider().by_creator("Darkthrone", "music")
        self.assertEqual([r.title for r in results], ["New", "Old"])
        self.assertIn('artist:"Darkthrone" AND primarytype:album', fake.calls[0][1]["params"]["query"])


@override_settings(TMDB_API_KEY=TMDB_KEY)
class WorkByCreatorTests(ExternalTestCase):
    def setUp(self):
        super().setUp()
        self.villeneuve = Person.objects.create(first_name="Denis", last_name="Villeneuve")
        self.dune = Work.objects.create(
            title="Diuna", media_type="movie", external_source="tmdb", external_id="movie:438631"
        )
        self.sicario = Work.objects.create(title="Sicario", media_type="movie")
        self.mine = Work.objects.create(title="Mój film", media_type="movie", created_by=self.alice)
        bob = User.objects.create_user("bob", "bob@example.com", "x")
        self.bobs = Work.objects.create(title="Film Boba", media_type="movie", created_by=bob)
        for work in (self.dune, self.sicario, self.mine, self.bobs):
            Credit.objects.create(work=work, person=self.villeneuve, role="director")
        Credit.objects.create(work=self.sicario, person=Person.objects.create(first_name="Emily"), role="actor")
        fake_http(self, [
            ("/search/person", {"results": [{"id": 9, "name": "Denis Villeneuve"}]}),
            ("/combined_credits", {"crew": [
                {"id": 438631, "media_type": "movie", "title": "Diuna", "job": "Director", "vote_count": 99},
                {"id": 1, "media_type": "movie", "title": "SICARIO", "job": "Director", "vote_count": 50},
                {"id": 2, "media_type": "movie", "title": "Labirynt", "job": "Director", "vote_count": 40},
            ]}),
        ])

    def by_creator(self, work):
        return self.client.get(reverse("work-by-creator", args=[work.id]))

    def test_catalogue_and_source_without_repeats(self):
        data = self.by_creator(self.dune).data
        self.assertEqual(data["creator"], "Denis Villeneuve")
        self.assertEqual({w["title"] for w in data["works"]}, {"Sicario", "Mój film"})  # not Bob's private work
        # Not this work, and not Sicario again (same title, added by hand).
        self.assertEqual([r["title"] for r in data["external"]], ["Labirynt"])
        self.assertFalse(data["unavailable"])

    def test_guests_get_the_catalogue_only(self):
        self.client.force_authenticate(None)
        data = self.by_creator(self.dune).data
        self.assertEqual([w["title"] for w in data["works"]], ["Sicario"])
        self.assertEqual(data["external"], [])

    def test_work_without_a_creator(self):
        lonely = Work.objects.create(title="Bez twórcy", media_type="movie")
        self.assertEqual(self.by_creator(lonely).data, {"creator": None, "works": [], "external": [], "unavailable": False})

    @override_settings(TMDB_API_KEY="")
    def test_source_off(self):
        data = self.by_creator(self.dune).data
        self.assertTrue(data["unavailable"])
        self.assertEqual(len(data["works"]), 2)


TMDB_COLLECTION = {"id": 726871, "name": "Diuna – Kolekcja", "parts": [
    {"id": 3, "title": "Diuna: Część trzecia", "release_date": ""},
    {"id": 438631, "title": "Diuna", "release_date": "2021-09-15"},
    {"id": 693134, "title": "Diuna: Część druga", "release_date": "2024-02-27"},
]}


def igdb_router(searched=(), other_names=(), groups=None, games=(IGDB_GAME,)):
    """IGDB answers by the endpoint and the query text."""
    def games_answer(url, kwargs):
        body = kwargs["data"].decode()
        if body.startswith("search"):
            return list(searched)
        if "collections.name" in body:
            return [groups] if groups else []
        return list(games)
    return [
        ("id.twitch.tv", {"access_token": "t", "expires_in": 5000000}),
        ("/v4/alternative_names", list(other_names)),
        ("/v4/games", games_answer),
    ]


@override_settings(TMDB_API_KEY=TMDB_KEY, IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class SeriesProviderTests(ExternalTestCase):
    def test_tmdb_film_collection_in_order(self):
        fake = fake_http(self, [("/movie/438631", {"belongs_to_collection": {"id": 726871}}),
                                ("/collection/726871", TMDB_COLLECTION)])
        name, works = TMDBProvider().series("movie:438631")
        self.assertEqual(name, "Diuna")  # without "– Kolekcja"
        self.assertEqual([w.external_id for w in works], ["movie:438631", "movie:693134", "movie:3"])  # unreleased last
        self.assertEqual(len(fake.calls), 2)

    def test_tmdb_no_collection_and_no_series_for_tv(self):
        fake_http(self, [("/movie/1", {"belongs_to_collection": None})])
        self.assertIsNone(TMDBProvider().series("movie:1"))
        self.assertIsNone(TMDBProvider().series("tv:1396"))

    def test_tmdb_collection_by_name_must_match(self):
        fake_http(self, [("/search/collection", {"results": [{"id": 1, "name": "Coś innego"}, {"id": 726871, "name": "Diuna – Kolekcja"}]}),
                         ("/collection/726871", TMDB_COLLECTION)])
        self.assertEqual(TMDBProvider().collection("diuna")[0], "Diuna")
        fake_http(self, [("/search/collection", {"results": [{"id": 1, "name": "Coś innego"}]})])
        self.assertIsNone(TMDBProvider().collection("diuna"))

    def test_igdb_series_main_games_in_order(self):
        fake = fake_http(self, igdb_router(groups={"id": 1942, "collections": [{"id": 62, "name": "The Witcher"}]}))
        name, works = IGDBProvider().series("1942")
        self.assertEqual((name, [w.external_id for w in works]), ("The Witcher", ["1942"]))
        body = [kw["data"].decode() for url, kw in fake.calls if url.endswith("/games")][-1]
        self.assertIn("where collections = (62) & parent_game = null & version_parent = null; sort first_release_date asc;", body)

    def test_igdb_collection_by_title(self):
        fake = fake_http(self, igdb_router(
            searched=[{"id": 7, "name": "Other game"}, {"id": 1942, "name": "The Witcher 3"}],
            groups={"id": 1942, "franchises": [{"id": 452, "name": "The Witcher"}]},
        ))
        name, _ = IGDBProvider().collection("witcher")
        self.assertEqual(name, "The Witcher")
        bodies = [kw["data"].decode() for url, kw in fake.calls if url.endswith("/games")]
        self.assertIn("where id = 1942;", bodies[1])  # the game whose title matches, not the first one
        self.assertIn("where franchises = (452)", bodies[2])
        self.assertIn("sort total_rating_count desc;", bodies[2])

    def test_igdb_collection_by_polish_title_starting_with_the_name(self):
        fake_http(self, igdb_router(
            other_names=[{"game": 5, "name": "LEGO Wiedźmin"}, {"game": 1942, "name": "Wiedźmin 3: Dziki Gon"}],
            groups={"id": 1942, "franchises": [{"id": 452, "name": "The Witcher"}]},
        ))
        self.assertEqual(IGDBProvider().collection("Wiedźmin")[0], "The Witcher")

    def test_igdb_no_match(self):
        fake_http(self, igdb_router(searched=[{"id": 7, "name": "Other"}], other_names=[{"game": 5, "name": "Lalkarz"}]))
        self.assertIsNone(IGDBProvider().collection("lalka"))


@override_settings(TMDB_API_KEY=TMDB_KEY, IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class UniverseTests(ExternalTestCase):
    def routes(self, collections=True):
        return [
            ("/search/collection", {"results": [{"id": 726871, "name": "Diuna – Kolekcja"}] if collections else []}),
            ("/collection/726871", TMDB_COLLECTION),
            ("/search/tv", {"results": [{"id": 5, "name": "Diuna: Proroctwo", "first_air_date": "2024-11-17"}]}),
            ("openlibrary.org/search.json", {"docs": [{"key": "/works/OL9W", "title": "Diuna", "author_name": ["Frank Herbert"]}]}),
            *igdb_router(),
        ]

    def universe(self, q):
        return self.client.get(reverse("external-universe"), {"q": q})

    def test_found_by_a_film_series(self):
        work = Work.objects.create(title="Diuna", media_type="movie", external_source="tmdb", external_id="movie:438631")
        fake_http(self, self.routes())
        data = self.universe("diuna").data
        self.assertTrue(data["found"])
        self.assertEqual(data["name"], "Diuna")
        groups = {g["media_type"]: g for g in data["groups"]}
        self.assertEqual(sorted(groups), ["book", "movie", "series"])  # no game series of that name
        self.assertEqual(groups["movie"]["name"], "Diuna")
        self.assertEqual(groups["movie"]["results"][0]["work_id"], work.id)
        self.assertEqual(groups["book"]["results"][0]["title"], "Diuna")

    def test_not_a_universe_without_a_series(self):
        fake_http(self, self.routes(collections=False))
        data = self.universe("diuna").data
        self.assertEqual((data["found"], data["groups"]), (False, []))

    def test_needs_login_and_three_letters(self):
        self.assertEqual(self.universe("di").status_code, 400)
        self.client.force_authenticate(None)
        self.assertEqual(self.universe("diuna").status_code, 403)

    def test_work_series(self):
        dune = Work.objects.create(title="Diuna", media_type="movie", external_source="tmdb", external_id="movie:438631")
        own = Work.objects.create(title="Moje", media_type="movie")
        fake_http(self, [("/movie/438631", {"belongs_to_collection": {"id": 726871}}), ("/collection/726871", TMDB_COLLECTION)])
        data = self.client.get(reverse("work-series", args=[dune.id])).data
        self.assertEqual((data["name"], data["source"]), ("Diuna", "tmdb"))
        self.assertEqual([r["work_id"] for r in data["results"]], [dune.id, None, None])
        self.assertEqual(self.client.get(reverse("work-series", args=[own.id])).data["name"], None)

    @override_settings(TMDB_API_KEY="")
    def test_work_series_source_off(self):
        dune = Work.objects.create(title="Diuna", media_type="movie", external_source="tmdb", external_id="movie:438631")
        self.assertTrue(self.client.get(reverse("work-series", args=[dune.id])).data["unavailable"])


class OpenLibrarySeriesTests(ExternalTestCase):
    BOOKS = {"docs": [
        {"key": "/works/OL3W", "title": "Czas pogardy", "series_position": ["2"], "first_publish_year": 1995},
        {"key": "/works/OL9W", "title": "Saga 1-5", "series_position": ["1-5"]},
        {"key": "/works/OL1W", "title": "Ostatnie życzenie", "series_position": ["0.5"], "first_publish_year": 1993},
        {"key": "/works/OL7W", "title": "Sezon burz", "series_position": [""], "first_publish_year": 2013},
        {"key": "/works/OL2W", "title": "Krew elfów", "series_position": ["1"], "first_publish_year": 1994},
    ]}

    def answer(self, url, kwargs):
        q = kwargs["params"]["q"]
        if q.startswith("key:"):
            return {"docs": [{"series_key": ["OL329475L"], "series_name": ["The Witcher"]}]}
        if q.startswith("series_name:"):
            return {"docs": [{"series_key": ["OL329475L"], "series_name": ["The Witcher"]}]}
        self.assertEqual(q, "series_key:OL329475L")
        return self.BOOKS

    def test_series_of_a_book_in_order_without_box_sets(self):
        fake_http(self, [("/search.json", self.answer)])
        name, works = OpenLibraryProvider().series("OL2W")
        self.assertEqual(name, "The Witcher")
        self.assertEqual([w.title for w in works], ["Ostatnie życzenie", "Krew elfów", "Czas pogardy", "Sezon burz"])

    def test_no_series(self):
        fake_http(self, [("/search.json", {"docs": [{}]})])
        self.assertIsNone(OpenLibraryProvider().series("OL2W"))
        fake_http(self, [("/search.json", {"docs": [{"series_key": ["bad key"]}]})])
        self.assertIsNone(OpenLibraryProvider().series("OL2W"))

    def test_series_by_name(self):
        fake = fake_http(self, [("/search.json", self.answer)])
        self.assertEqual(OpenLibraryProvider().collection('The "Witcher"')[0], "The Witcher")
        self.assertEqual(fake.calls[0][1]["params"]["q"], 'series_name:"The Witcher"')


@override_settings(TMDB_API_KEY=TMDB_KEY, IGDB_CLIENT_ID="client", IGDB_CLIENT_SECRET="secret")
class UniverseBooksTests(ExternalTestCase):
    def test_books_found_by_the_game_series_name(self):
        def books(url, kwargs):
            q = kwargs["params"]["q"]
            if q == 'series_name:"Wiedźmin"':
                return {"docs": []}
            if q == 'series_name:"The Witcher"':
                return {"docs": [{"series_key": ["OL329475L"], "series_name": ["The Witcher"]}]}
            if q.startswith("series_key:"):
                return OpenLibrarySeriesTests.BOOKS
            return {"docs": [{"key": "/works/OL8W", "title": "Wiedźmin – album"}]}

        fake_http(self, [
            ("/search/collection", {"results": []}),
            ("/search/tv", {"results": []}),
            ("openlibrary.org/search.json", books),
            *igdb_router(
                other_names=[{"game": 1942, "name": "Wiedźmin 3: Dziki Gon"}],
                groups={"id": 1942, "franchises": [{"id": 452, "name": "The Witcher"}]},
            ),
        ])
        data = self.client.get(reverse("external-universe"), {"q": "Wiedźmin"}).data
        groups = {g["media_type"]: g for g in data["groups"]}
        self.assertEqual([g["media_type"] for g in data["groups"]], ["game", "book"])
        self.assertEqual(groups["book"]["name"], "The Witcher")
        self.assertEqual(groups["book"]["results"][0]["title"], "Ostatnie życzenie")

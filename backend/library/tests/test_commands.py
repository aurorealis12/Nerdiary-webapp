import gzip
import io
import json
import shutil
import tempfile
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from rest_framework.test import APITestCase

from ..models import Collection, Credit, Franchise, MusicDetails, Person, Track, Work


class SeedDemoTests(APITestCase):
    @override_settings(DEBUG=True)
    def test_adds_a_franchise_and_can_run_twice(self):
        for _ in range(2):
            call_command("seed_demo", stdout=io.StringIO())
        self.assertEqual(Franchise.objects.filter(name="Wiedźmin").count(), 1)
        witcher = Collection.objects.get(name="Saga o Wiedźminie")
        self.assertEqual(witcher.entries.count(), 3)
        self.assertEqual(Work.objects.filter(title="Kind of Blue").count(), 1)

    @override_settings(DEBUG=False)
    def test_refuses_to_run_in_production(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo", stdout=io.StringIO())


class ImportAlbumsTests(APITestCase):
    """The import_albums command, run on small JSON lines files."""

    def setUp(self):
        self.directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.directory, ignore_errors=True)

    def write(self, records, name="releases.jsonl", opener=open):
        path = f"{self.directory}/{name}"
        with opener(path, "wt", encoding="utf-8") as handle:
            for record in records:
                handle.write((record if isinstance(record, str) else json.dumps(record)) + "\n")
        return path

    def run_import(self, path, **options):
        out, err = io.StringIO(), io.StringIO()
        call_command("import_albums", path, stdout=out, stderr=err, **options)
        return out.getvalue(), err.getvalue()

    @staticmethod
    def release(title="Kind of Blue", artist="Miles Davis", **extra):
        record = {
            "id": "11111111-1111-4111-8111-111111111111",
            "title": title,
            "status": "Official",
            "date": "1959-08-17",
            "artist-credit": [{"artist": {"name": artist}}],
            "release-group": {
                "id": "22222222-2222-4222-8222-222222222222",
                "primary-type": "Album",
                "first-release-date": "1959-08-17",
            },
            "genres": [{"name": "jazz"}],
            "tags": [{"name": "seen live"}],
            "annotation": "Text written by users",
            "media": [
                {"tracks": [{"title": "So What", "length": 545000}, {"title": "Blue in Green", "length": 337000}]},
                {"tracks": [{"title": "Flamenco Sketches", "length": 566000}]},
            ],
        }
        record.update(extra)
        return record

    def test_imports_an_album_with_artist_genre_and_tracks(self):
        self.run_import(self.write([self.release()]))

        work = Work.objects.get(title="Kind of Blue")
        self.assertIsNone(work.created_by)
        self.assertEqual(work.media_type, Work.MediaType.MUSIC)
        self.assertEqual(str(work.release_date), "1959-08-17")
        self.assertEqual(work.description, "")
        self.assertEqual([genre.name for genre in work.genres.all()], ["Jazz"])
        self.assertEqual(work.credits.get().person.first_name, "Miles Davis")
        self.assertEqual(
            list(work.music.tracks.order_by("number").values_list("number", "title", "duration_seconds")),
            [(1, "So What", 545), (2, "Blue in Green", 337), (3, "Flamenco Sketches", 566)],
        )

    def test_repeating_the_import_does_not_duplicate(self):
        path = self.write([self.release(), self.release(id="33333333-3333-4333-8333-333333333333")])
        self.run_import(path)
        self.run_import(path)
        self.assertEqual(Work.objects.count(), 1)
        self.assertEqual(Track.objects.count(), 3)

    def test_same_title_by_different_artists_are_both_imported(self):
        records = [
            self.release("Greatest Hits", "Queen", **{"release-group": {"id": "44444444-4444-4444-8444-444444444444"}}),
            self.release("Greatest Hits", "ABBA", **{"release-group": {"id": "55555555-5555-4555-8555-555555555555"}}),
        ]
        self.run_import(self.write(records))
        self.assertEqual(Work.objects.filter(title="Greatest Hits").count(), 2)

    def test_album_without_an_id_matches_an_existing_one_by_title_and_artist(self):
        self.run_import(self.write([self.release(id="x", **{"release-group": {}})]))
        self.run_import(self.write([self.release(id="y", **{"release-group": {}})], name="again.jsonl"))
        self.assertEqual(Work.objects.count(), 1)

    def test_bad_lines_are_skipped(self):
        path = self.write(["{not json", "[1, 2]", "", {"title": ""}, self.release()])
        out, err = self.run_import(path)
        self.assertEqual(Work.objects.count(), 1)
        self.assertIn("not valid JSON", err)

    def test_unofficial_releases_are_filtered_unless_requested(self):
        path = self.write([self.release(status="Bootleg")])
        self.run_import(path)
        self.assertEqual(Work.objects.count(), 0)
        self.run_import(path, include_unofficial=True)
        self.assertEqual(Work.objects.count(), 1)

    def test_dry_run_writes_nothing(self):
        out, _ = self.run_import(self.write([self.release()]), dry_run=True)
        self.assertEqual(Work.objects.count(), 0)
        self.assertEqual(Person.objects.count(), 0)
        self.assertIn("Would add 1", out)

    def test_limit_kinds_and_skip_tracks(self):
        records = [
            self.release("A", "X", **{"release-group": {"id": "66666666-6666-4666-8666-666666666666", "primary-type": "EP"}}),
            self.release("B", "Y", **{"release-group": {"id": "77777777-7777-4777-8777-777777777777"}}),
            self.release("C", "Z", **{"release-group": {"id": "88888888-8888-4888-8888-888888888888"}}),
        ]
        path = self.write(records)
        self.run_import(path, kinds="ep", skip_tracks=True)
        self.assertEqual(list(Work.objects.values_list("title", flat=True)), ["A"])
        self.assertEqual(Track.objects.count(), 0)
        self.run_import(path, limit=1)
        self.assertEqual(Work.objects.count(), 2)

    def test_unknown_kind_and_missing_file_are_errors(self):
        with self.assertRaises(CommandError):
            call_command("import_albums", f"{self.directory}/nope.jsonl", stdout=io.StringIO())
        with self.assertRaises(CommandError):
            self.run_import(self.write([self.release()]), kinds="polka")

    def test_compressed_files_are_read(self):
        self.run_import(self.write([self.release()], name="releases.jsonl.gz", opener=gzip.open))
        self.assertEqual(Work.objects.count(), 1)

    def test_control_characters_are_removed_and_lengths_cut(self):
        self.run_import(self.write([self.release(title="Bad\x00 title" + "x" * 400)]))
        title = Work.objects.get().title
        self.assertNotIn("\x00", title)
        self.assertEqual(len(title), 255)

    def test_invalid_ids_are_not_stored_and_give_no_cover_link(self):
        record = self.release(id="../../etc/passwd", **{"release-group": {"id": "not-a-uuid"}})
        self.run_import(self.write([record]), link_covers=True)
        self.assertIsNone(MusicDetails.objects.get().musicbrainz_id)
        self.assertEqual(Work.objects.get().cover_url, "")

    def test_many_artists_and_duplicate_names_give_one_credit_each(self):
        credits = [{"artist": {"name": "Same"}}, {"artist": {"name": "same"}}, {"artist": {"name": "Other"}}]
        self.run_import(self.write([self.release(**{"artist-credit": credits})]))
        self.assertEqual(Credit.objects.count(), 2)

    def test_existing_person_is_reused_in_both_name_forms(self):
        split = Person.objects.create(first_name="Miles", last_name="Davis")
        self.run_import(self.write([self.release()]))
        self.assertEqual(Person.objects.count(), 1)
        self.assertEqual(Credit.objects.get().person_id, split.id)

    def test_cover_is_only_linked_when_asked_and_never_downloaded(self):
        path = self.write([self.release()])
        self.run_import(path)
        self.assertEqual(Work.objects.get().cover_url, "")
        Work.objects.all().delete()

        with mock.patch("urllib.request.urlopen") as urlopen:
            out, _ = self.run_import(path, link_covers=True)
        urlopen.assert_not_called()
        work = Work.objects.get()
        self.assertFalse(work.cover)
        self.assertEqual(
            work.cover_url,
            "https://coverartarchive.org/release-group/22222222-2222-4222-8222-222222222222/front-500",
        )
        self.assertIn("cover links: 1", out)

    def test_release_id_is_used_when_there_is_no_release_group(self):
        self.run_import(self.write([self.release(**{"release-group": {}})]), link_covers=True)
        self.assertEqual(
            Work.objects.get().cover_url,
            "https://coverartarchive.org/release/11111111-1111-4111-8111-111111111111/front-500",
        )

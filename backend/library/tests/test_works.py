import io
import shutil
import tempfile
from unittest import mock

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APITestCase

from ..models import Credit, Genre, MusicDetails, Person, Track, Work
from .base import BaseTests


class WorkApiTests(BaseTests):
    def detail(self, work):
        return reverse("work-detail", args=[work.id])

    def test_catalogue_excludes_user_works(self):
        for user in (None, self.alice, self.bob):
            self.client.force_authenticate(user)
            self.assertEqual(self.titles(self.client.get(reverse("work-list"))), ["Dune"])

    def test_music_work_returns_kind_and_tracks(self):
        album = Work.objects.create(title="Kind of Blue", media_type="music")
        music = MusicDetails.objects.create(work=album, kind="album", label="Columbia")
        Track.objects.create(music=music, number=2, title="Freddie Freeloader", duration_seconds=590)
        Track.objects.create(music=music, number=1, title="So What", duration_seconds=545)
        Track.objects.create(music=music, number=3, title="Blue in Green")  # no length yet
        data = self.client.get(self.detail(album)).data["music"]
        self.assertEqual(data["kind"], "album")
        self.assertEqual(data["label"], "Columbia")
        self.assertEqual(data["track_count"], 3)
        self.assertEqual(data["duration_seconds"], 1135)
        self.assertEqual([t["title"] for t in data["tracks"]], ["So What", "Freddie Freeloader", "Blue in Green"])

    def test_music_without_tracks_and_other_works_have_no_details(self):
        empty = Work.objects.create(title="Single", media_type="music")
        MusicDetails.objects.create(work=empty, kind="single")
        data = self.client.get(self.detail(empty)).data["music"]
        self.assertEqual((data["track_count"], data["duration_seconds"], data["tracks"]), (0, None, []))
        self.assertIsNone(self.client.get(self.detail(self.catalogue)).data["music"])

    def test_track_numbers_are_unique_per_album(self):
        from django.db import IntegrityError, transaction

        music = MusicDetails.objects.create(work=Work.objects.create(title="A", media_type="music"))
        Track.objects.create(music=music, number=1, title="One")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Track.objects.create(music=music, number=1, title="Duplicate")

    def test_guest_cannot_open_user_work(self):
        self.assertEqual(self.client.get(self.detail(self.bobs_work)).status_code, 404)

    def test_other_users_work_is_private(self):
        self.login()
        self.assertEqual(self.client.get(self.detail(self.bobs_work)).status_code, 404)
        self.client.force_authenticate(self.bob)
        response = self.client.get(self.detail(self.bobs_work))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["created_by"], "bob")

    def test_guest_cannot_create_work(self):
        response = self.client.post(reverse("work-list"), {"title": "X", "media_type": "book"})
        self.assertEqual(response.status_code, 403)

    def test_created_work_belongs_to_logged_in_user(self):
        self.login()
        data = {"title": "Mine", "media_type": "movie", "created_by": None}
        response = self.client.post(reverse("work-list"), data, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Work.objects.get(title="Mine").created_by, self.alice)
        mine = self.client.get(reverse("work-list"), {"mine": "true"})
        self.assertEqual(self.titles(mine), ["Mine"])

    def test_cannot_change_catalogue_or_other_users_work(self):
        self.login()
        # The catalogue is read only; another user's own work is not even found.
        for work, status in ((self.catalogue, 403), (self.bobs_work, 404)):
            patched = self.client.patch(self.detail(work), {"title": "Hacked"}, format="json")
            self.assertEqual(patched.status_code, status)
            self.assertEqual(self.client.delete(self.detail(work)).status_code, status)
        self.assertEqual(Work.objects.filter(title="Hacked").count(), 0)
        self.assertEqual(Work.objects.count(), 2)

    def test_author_can_edit_own_work(self):
        self.login(self.bob)
        response = self.client.patch(self.detail(self.bobs_work), {"description": "New"}, format="json")
        self.assertEqual(response.status_code, 200)

    def test_search_and_filters(self):
        genre = Genre.objects.create(name="Fantasy")
        hobbit = Work.objects.create(title="Hobbit", media_type="movie")
        hobbit.genres.add(genre)
        for params in ({"search": "hob"}, {"media_type": "movie"}, {"genre": genre.id}):
            response = self.client.get(reverse("work-list"), params)
            self.assertEqual(self.titles(response), ["Hobbit"], params)
        invalid = self.client.get(reverse("work-list"), {"genre": "abc"})
        self.assertEqual(invalid.status_code, 400)


class OwnWorkCreatorsTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.login()
        self.url = reverse("work-list")

    def add(self, **extra):
        data = {"title": "My book", "media_type": "book", **extra}
        return self.client.post(self.url, data, format="json")

    def test_creators_become_credits_with_a_role_for_the_type(self):
        response = self.add(creators=["Ann Lee", "Cher"])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["credits"],
            [{"name": "Ann Lee", "role": "author"}, {"name": "Cher", "role": "author"}],
        )
        self.assertNotIn("creators", response.data)
        self.assertEqual(response.data["created_by"], "alice")

    def test_role_depends_on_the_media_type(self):
        roles = {"movie": "director", "music": "artist", "game": "developer", "comic": "author"}
        for media_type, role in roles.items():
            response = self.add(media_type=media_type, creators=["Ann Lee"])
            self.assertEqual(response.data["credits"][0]["role"], role, media_type)

    def test_existing_person_is_reused_ignoring_case(self):
        existing = Person.objects.create(first_name="Frank", last_name="Herbert")
        self.add(creators=["frank herbert"])
        self.assertEqual(Person.objects.filter(last_name__iexact="herbert").count(), 1)
        self.assertEqual(Credit.objects.filter(person=existing).count(), 1)

    def test_names_are_cleaned_and_duplicates_dropped(self):
        response = self.add(creators=["  Ann   Lee ", "ann lee", "   "])
        self.assertEqual([credit["name"] for credit in response.data["credits"]], ["Ann Lee"])

    def test_too_many_creators(self):
        response = self.add(creators=[f"Person {number}" for number in range(6)])
        self.assertEqual(response.status_code, 400)

    def test_creators_are_searchable_and_shown_in_the_library(self):
        work_id = self.add(creators=["Ann Lee"]).data["id"]
        found = self.client.get(self.url, {"mine": "true", "search": "lee"})
        self.assertEqual(self.titles(found), ["My book"])
        entry = self.client.post(reverse("library-entry-list"), {"work": work_id}, format="json")
        self.assertEqual(entry.data["work_detail"]["creators"], ["Ann Lee"])

    def test_patch_replaces_creators_and_keeps_them_without_the_field(self):
        work_id = self.add(creators=["Ann Lee"]).data["id"]
        url = reverse("work-detail", args=[work_id])
        self.client.patch(url, {"title": "Renamed"}, format="json")
        self.assertEqual(self.client.get(url).data["credits"][0]["name"], "Ann Lee")
        response = self.client.patch(url, {"creators": ["Bo Yang"]}, format="json")
        self.assertEqual(response.data["credits"], [{"name": "Bo Yang", "role": "author"}])

    def test_changing_the_type_changes_the_role(self):
        work_id = self.add(creators=["Ann Lee"]).data["id"]
        response = self.client.patch(
            reverse("work-detail", args=[work_id]), {"media_type": "movie"}, format="json"
        )
        self.assertEqual(response.data["credits"][0]["role"], "director")

    def test_only_the_author_can_change_creators(self):
        work_id = self.add(creators=["Ann Lee"]).data["id"]
        self.login(self.bob)
        response = self.client.patch(
            reverse("work-detail", args=[work_id]), {"creators": ["Bo Yang"]}, format="json"
        )
        self.assertIn(response.status_code, (403, 404))
        self.login()
        self.assertEqual(
            self.client.get(reverse("work-detail", args=[work_id])).data["credits"][0]["name"], "Ann Lee"
        )

    def test_limit_of_own_works(self):
        from .. import serializers

        original = serializers.MAX_OWN_WORKS
        serializers.MAX_OWN_WORKS = 2
        try:
            self.assertEqual(self.add(title="One").status_code, 201)
            self.assertEqual(self.add(title="Two").status_code, 201)
            self.assertEqual(self.add(title="Three").status_code, 400)
        finally:
            serializers.MAX_OWN_WORKS = original

    def test_own_work_limit_is_checked_again_when_saving(self):
        # Another request saved a work after this one passed validation.
        from .. import serializers

        Work.objects.create(title="Saved meanwhile", media_type="book", created_by=self.alice)
        with mock.patch.object(serializers, "MAX_OWN_WORKS", 1), \
                mock.patch.object(serializers.WorkSerializer, "validate", lambda self, attrs: attrs):
            response = self.add(title="One too many")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["non_field_errors"], ["Możesz dodać maksymalnie 1 własnych dzieł."])
        self.assertEqual(Work.objects.filter(created_by=self.alice).count(), 1)


class CoverUploadTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media)
        override.enable()
        self.addCleanup(override.disable)
        self.login()

    def upload(self, file):
        data = {"title": "With cover", "media_type": "book", "cover": file}
        return self.client.post(reverse("work-list"), data, format="multipart")

    def test_image_is_accepted(self):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, "PNG")
        response = self.upload(SimpleUploadedFile("cover.png", buffer.getvalue(), "image/png"))
        self.assertEqual(response.status_code, 201)
        self.assertIn("/media/covers/", response.data["cover"])

    def test_fake_image_is_rejected(self):
        response = self.upload(SimpleUploadedFile("cover.png", b"not an image", "image/png"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("cover", response.data)

    def image(self, name, image_format):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, image_format)
        return SimpleUploadedFile(name, buffer.getvalue(), "image/png")

    def cover_of(self, work_id):
        return Work.objects.get(pk=work_id).cover.name

    def test_random_name_and_extension_from_the_format(self):
        response = self.upload(self.image("Jan Kowalski skan.png", "JPEG"))
        self.assertEqual(response.status_code, 201)
        name = self.cover_of(response.data["id"])
        self.assertRegex(name, r"^covers/[0-9a-f]{32}\.jpg$")
        self.assertNotIn("Kowalski", response.data["cover"])
        gif = self.upload(self.image("anim.png", "GIF"))
        self.assertTrue(self.cover_of(gif.data["id"]).endswith(".gif"))

    def test_replaced_cover_file_is_deleted(self):
        work_id = self.upload(self.image("a.png", "PNG")).data["id"]
        first = self.cover_of(work_id)
        url = reverse("work-detail", args=[work_id])
        response = self.client.patch(url, {"cover": self.image("b.png", "PNG")}, format="multipart")
        self.assertEqual(response.status_code, 200)
        second = self.cover_of(work_id)
        self.assertNotEqual(first, second)
        self.assertFalse(default_storage.exists(first))
        self.assertTrue(default_storage.exists(second))

    def test_deleting_the_work_deletes_its_cover(self):
        work_id = self.upload(self.image("a.png", "PNG")).data["id"]
        name = self.cover_of(work_id)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(reverse("work-detail", args=[work_id])).status_code, 204)
        self.assertFalse(default_storage.exists(name))

    def test_deleting_an_account_deletes_its_covers_and_avatar(self):
        work_id = self.upload(self.image("a.png", "PNG")).data["id"]
        cover = self.cover_of(work_id)
        self.alice.avatar.save("me.png", self.image("me.png", "PNG"))
        avatar = self.alice.avatar.name
        self.assertTrue(default_storage.exists(avatar))
        with self.captureOnCommitCallbacks(execute=True):
            self.alice.delete()  # as in the admin; her own works go with her
        self.assertFalse(Work.objects.filter(pk=work_id).exists())
        self.assertFalse(default_storage.exists(cover))
        self.assertFalse(default_storage.exists(avatar))

    def test_a_rolled_back_delete_keeps_the_file(self):
        work_id = self.upload(self.image("a.png", "PNG")).data["id"]
        name = self.cover_of(work_id)
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            Work.objects.get(pk=work_id).delete()
        callbacks.clear()  # the transaction never commits
        self.assertTrue(default_storage.exists(name))

    def test_migration_gives_old_covers_random_names(self):
        from importlib import import_module

        from django.apps import apps

        migration = import_module("library.migrations.0016_rename_old_covers")
        old = default_storage.save("covers/Jan Kowalski skan.png", self.image("x.png", "JPEG"))
        work = Work.objects.create(title="Old", media_type="book", created_by=self.alice, cover=old)
        missing = Work.objects.create(title="Gone", media_type="book", created_by=self.alice, cover="covers/gone.png")
        new_style = self.upload(self.image("b.png", "PNG")).data["id"]
        kept = self.cover_of(new_style)
        with self.captureOnCommitCallbacks(execute=True):
            migration.rename_old_covers(apps, None)
        work.refresh_from_db()
        self.assertRegex(work.cover.name, r"^covers/[0-9a-f]{32}\.jpg$")  # the real format: JPEG
        self.assertTrue(default_storage.exists(work.cover.name))
        self.assertFalse(default_storage.exists(old))
        missing.refresh_from_db()
        self.assertEqual(missing.cover.name, "covers/gone.png")
        self.assertEqual(self.cover_of(new_style), kept)


class CoverLinkApiTests(APITestCase):
    def test_the_api_returns_the_link_when_there_is_no_uploaded_cover(self):
        work = Work.objects.create(title="Linked", media_type="music", cover_url="https://coverartarchive.org/x/front-500")
        detail = self.client.get(reverse("work-detail", args=[work.id])).json()
        self.assertEqual(detail["cover"], "https://coverartarchive.org/x/front-500")
        listed = self.client.get(reverse("work-list")).json()
        results = listed["results"] if isinstance(listed, dict) else listed
        self.assertEqual(results[0]["cover"], "https://coverartarchive.org/x/front-500")

    def test_an_uploaded_cover_wins_over_the_link(self):
        work = Work.objects.create(title="Both", media_type="music", cover="covers/own.png", cover_url="https://coverartarchive.org/x")
        detail = self.client.get(reverse("work-detail", args=[work.id])).json()
        self.assertTrue(detail["cover"].endswith("covers/own.png"))

    def test_a_work_without_any_cover_has_null(self):
        work = Work.objects.create(title="None", media_type="music")
        self.assertIsNone(self.client.get(reverse("work-detail", args=[work.id])).json()["cover"])

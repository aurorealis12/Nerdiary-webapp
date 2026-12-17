import gzip
import io
import json
import shutil
import tempfile
from datetime import date
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from . import social
from .models import (
    Collection,
    CollectionEntry,
    Credit,
    Franchise,
    Friendship,
    Genre,
    LibraryEntry,
    MusicDetails,
    Person,
    Recommendation,
    ReviewLike,
    Tag,
    Track,
    UserList,
    Work,
)
from .serializers import TagSerializer, UserListSerializer

User = get_user_model()


class BaseTests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user("alice", "alice@example.com", "x")
        self.bob = User.objects.create_user("bob", "bob@example.com", "x")
        self.catalogue = Work.objects.create(title="Dune", media_type="book")
        self.bobs_work = Work.objects.create(title="Bob notes", media_type="book", created_by=self.bob)

    def login(self, user=None):
        self.client.force_authenticate(user or self.alice)

    def titles(self, response):
        return [item["title"] for item in response.data["results"]]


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
        from . import serializers

        original = serializers.MAX_OWN_WORKS
        serializers.MAX_OWN_WORKS = 2
        try:
            self.assertEqual(self.add(title="One").status_code, 201)
            self.assertEqual(self.add(title="Two").status_code, 201)
            self.assertEqual(self.add(title="Three").status_code, 400)
        finally:
            serializers.MAX_OWN_WORKS = original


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


class LibraryApiTests(BaseTests):
    def add(self, work=None, **data):
        payload = {"work": (work or self.catalogue).id, **data}
        return self.client.post(reverse("library-entry-list"), payload, format="json")

    def test_guest_has_no_access(self):
        self.assertEqual(self.client.get(reverse("library-entry-list")).status_code, 403)
        self.assertEqual(self.add().status_code, 403)

    def test_add_entry_with_defaults(self):
        self.login()
        response = self.add(user=self.bob.id)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "planned")
        self.assertEqual(response.data["progress"], 0)
        self.assertEqual(LibraryEntry.objects.get().user, self.alice)

    def test_duplicate_is_rejected(self):
        self.login()
        self.add()
        response = self.add()
        self.assertEqual(response.status_code, 400)
        self.assertIn("work", response.data)

    def test_cannot_add_other_users_work(self):
        self.login()
        self.assertEqual(self.add(self.bobs_work).status_code, 400)
        self.assertFalse(LibraryEntry.objects.exists())

    def test_author_can_add_own_work_as_dropped(self):
        self.login(self.bob)
        self.assertEqual(self.add(self.bobs_work, status="dropped").status_code, 201)

    def test_rating_and_progress_limits(self):
        self.login()
        for data in ({"rating": 0}, {"rating": 6}, {"progress": -1}, {"progress": 101}):
            self.assertEqual(self.add(**data).status_code, 400, data)
        self.assertEqual(self.add(rating=5, progress=100, status="completed").status_code, 201)

    def entry_state(self, response):
        self.assertIn(response.status_code, (200, 201), response.data)
        return response.data["status"], response.data["progress"]

    def test_finished_and_full_progress_go_together_when_adding(self):
        self.login()
        self.assertEqual(self.entry_state(self.add(status="completed", progress=30)), ("completed", 100))
        LibraryEntry.objects.all().delete()
        self.assertEqual(self.entry_state(self.add(status="in_progress", progress=100)), ("completed", 100))
        LibraryEntry.objects.all().delete()
        self.assertEqual(self.entry_state(self.add(progress=100)), ("completed", 100))
        self.assertEqual(LibraryEntry.objects.get().activity, "finished")

    def test_finished_and_full_progress_go_together_when_editing(self):
        self.login()
        url = reverse("library-entry-detail", args=[self.add(status="in_progress", progress=40).data["id"]])
        patch = lambda data: self.entry_state(self.client.patch(url, data, format="json"))  # noqa: E731

        self.assertEqual(patch({"status": "completed"}), ("completed", 100))
        self.assertEqual(LibraryEntry.objects.get().activity, "finished")
        # Lowering the progress of a finished work makes it current again.
        self.assertEqual(patch({"progress": 80}), ("in_progress", 80))
        self.assertEqual(patch({"progress": 100}), ("completed", 100))
        # Leaving "finished" without a new progress starts from the beginning...
        self.assertEqual(patch({"status": "in_progress"}), ("in_progress", 0))
        patch({"status": "completed"})
        # ...also when a form sends the old 100% back with the new status...
        self.assertEqual(patch({"status": "planned", "progress": 100}), ("planned", 0))
        patch({"status": "completed"})
        # ...but a new progress sent with it is kept.
        self.assertEqual(patch({"status": "dropped", "progress": 60}), ("dropped", 60))
        # Other edits leave both alone.
        self.assertEqual(patch({"ownership": "owned"}), ("dropped", 60))
        patch({"status": "completed"})
        self.assertEqual(patch({"status": "completed", "rating": 5}), ("completed", 100))

    def test_lowering_progress_of_a_finished_work_rejects_a_new_rating(self):
        self.login()
        url = reverse("library-entry-detail", args=[self.add(status="completed").data["id"]])
        response = self.client.patch(url, {"progress": 50, "rating": 4}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("rating", response.data)

    def test_rating_review_and_end_date_only_when_finished_or_dropped(self):
        self.login()
        for status in ("planned", "in_progress"):
            for data in ({"rating": 4}, {"review": "Dobre."}, {"finished_on": "2026-01-02"}):
                response = self.add(status=status, **data)
                self.assertEqual(response.status_code, 400, (status, data))
                self.assertIn(next(iter(data)), response.data)
        self.assertEqual(self.add(status="in_progress", rating=None, review="").status_code, 201)
        entry = LibraryEntry.objects.get()
        url = reverse("library-entry-detail", args=[entry.id])
        self.assertEqual(self.client.patch(url, {"rating": 3}, format="json").status_code, 400)
        response = self.client.patch(url, {"status": "dropped", "rating": 2, "review": "Nie dla mnie."}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.patch(url, {"status": "completed", "finished_on": "2026-01-02"}, format="json").status_code, 200)

    def test_dates_are_checked_on_update(self):
        self.login()
        entry_id = self.add(started_on="2026-05-10").data["id"]
        url = reverse("library-entry-detail", args=[entry_id])
        response = self.client.patch(url, {"finished_on": "2026-05-01"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_work_cannot_be_swapped(self):
        self.login()
        entry_id = self.add().data["id"]
        url = reverse("library-entry-detail", args=[entry_id])
        response = self.client.patch(url, {"work": self.bobs_work.id}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_other_users_entry_cannot_be_changed(self):
        entry = LibraryEntry.objects.create(user=self.bob, work=self.catalogue)
        self.login()
        url = reverse("library-entry-detail", args=[entry.id])
        self.assertEqual(self.client.patch(url, {"rating": 1}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(self.client.get(reverse("library-entry-list")).data["count"], 0)

    def test_other_users_library_is_read_only_and_hides_email(self):
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue, review="Great")
        url = reverse("user-library", args=["bob"])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.login()
        response = self.client.get(url)
        self.assertEqual(response.data["results"][0]["review"], "Great")
        self.assertNotIn("bob@example.com", response.content.decode())
        self.assertEqual(self.client.post(url, {}).status_code, 405)

    def test_own_works_are_left_out_of_other_users_library_and_profile(self):
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue, review="Public")
        LibraryEntry.objects.create(user=self.bob, work=self.bobs_work, review="Private")
        self.login()
        library = self.client.get(reverse("user-library", args=["bob"])).data
        self.assertEqual([item["work"] for item in library["results"]], [self.catalogue.id])
        profile = self.client.get(reverse("user-profile", args=["bob"])).data
        self.assertEqual(profile["library_size"], 1)
        self.assertEqual([item["review"] for item in profile["recent_reviews"]], ["Public"])
        # The owner still sees both.
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(reverse("user-library", args=["bob"])).data["count"], 2)

    def test_user_search_hides_email(self):
        self.login()
        response = self.client.get(reverse("user-list"), {"search": "bo"})
        self.assertEqual(
            response.data["results"],
            [{"id": self.bob.id, "username": "bob", "avatar": None, "relation": "none"}],
        )


class TagApiTests(BaseTests):
    def create_tag(self, name):
        return self.client.post(reverse("tag-list"), {"name": name}, format="json")

    def add_entry(self, tags):
        data = {"work": self.catalogue.id, "tags": tags}
        return self.client.post(reverse("library-entry-list"), data, format="json")

    def test_guest_has_no_access(self):
        self.assertEqual(self.client.get(reverse("tag-list")).status_code, 403)
        self.assertEqual(self.create_tag("x").status_code, 403)

    def test_user_sees_only_own_tags(self):
        Tag.objects.create(owner=self.bob, name="Bob tag")
        self.login()
        self.assertEqual(self.create_tag("Favourite").status_code, 201)
        names = [tag["name"] for tag in self.client.get(reverse("tag-list")).data]
        self.assertEqual(names, ["Favourite"])

    def test_names_are_unique_per_user_ignoring_case(self):
        Tag.objects.create(owner=self.bob, name="Cozy")
        self.login()
        self.assertEqual(self.create_tag("Cozy").status_code, 201)
        self.assertEqual(self.create_tag("cozy").status_code, 400)

    def test_same_name_created_at_once_is_a_400(self):
        # Another request saved the name after this one passed validation.
        Tag.objects.create(owner=self.alice, name="Cozy")
        self.login()
        with mock.patch.object(TagSerializer, "validate_name", lambda self, value: value):
            response = self.create_tag("Cozy")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["name"], ["Masz już tag o tej nazwie."])

    def test_cannot_change_other_users_tag(self):
        tag = Tag.objects.create(owner=self.bob, name="Bob tag")
        self.login()
        url = reverse("tag-detail", args=[tag.id])
        self.assertEqual(self.client.patch(url, {"name": "x"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)

    def test_own_tag_can_be_attached_and_filtered(self):
        tag = Tag.objects.create(owner=self.alice, name="Cozy")
        self.login()
        response = self.add_entry([tag.id])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["tag_names"], ["Cozy"])
        other = Tag.objects.create(owner=self.alice, name="Unused")
        url = reverse("library-entry-list")
        self.assertEqual(self.client.get(url, {"tag": tag.id}).data["count"], 1)
        self.assertEqual(self.client.get(url, {"tag": other.id}).data["count"], 0)
        self.assertEqual(self.client.get(url, {"tag": "abc"}).status_code, 400)

    def test_other_users_tag_cannot_be_attached(self):
        tag = Tag.objects.create(owner=self.bob, name="Bob tag")
        self.login()
        self.assertEqual(self.add_entry([tag.id]).status_code, 400)
        self.assertFalse(LibraryEntry.objects.exists())
        entry_id = self.add_entry([]).data["id"]
        url = reverse("library-entry-detail", args=[entry_id])
        patched = self.client.patch(url, {"tags": [tag.id]}, format="json")
        self.assertEqual(patched.status_code, 400)


def make_friends(first, second):
    return Friendship.objects.create(
        requester=first, addressee=second, status=Friendship.Status.ACCEPTED, accepted_at=timezone.now()
    )


class RecommendationApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.friendship = make_friends(self.alice, self.bob)

    def send(self, recipient="bob", work=None, **data):
        payload = {"recipient": recipient, "work": (work or self.catalogue).id, **data}
        return self.client.post(reverse("recommendation-list"), payload, format="json")

    def received(self):
        """A recommendation from alice to bob, with bob logged in."""
        recommendation = Recommendation.objects.create(
            sender=self.alice, recipient=self.bob, work=self.catalogue
        )
        self.login(self.bob)
        return recommendation

    def url(self, name, recommendation):
        return reverse(f"recommendation-{name}", args=[recommendation.id])

    def test_guest_has_no_access(self):
        self.assertEqual(self.client.get(reverse("recommendation-list")).status_code, 403)
        self.assertEqual(self.send().status_code, 403)

    def test_send_uses_logged_in_user_as_sender(self):
        self.login()
        response = self.send(message="Read it", sender="bob")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Recommendation.objects.get().sender, self.alice)

    def test_invalid_recommendations_are_rejected(self):
        own = Work.objects.create(title="Mine", media_type="book", created_by=self.alice)
        self.login()
        for response in (self.send("alice"), self.send(work=own), self.send("nobody")):
            self.assertEqual(response.status_code, 400)
        self.assertFalse(Recommendation.objects.exists())

    def test_only_friends_can_get_recommendations(self):
        User.objects.create_user("carol", "carol@example.com", "x")
        self.login()
        response = self.send("carol")
        self.assertEqual(response.status_code, 400)
        self.assertIn("recipient", response.data)
        self.assertFalse(Recommendation.objects.exists())

    def test_old_recommendations_stay_after_unfriending(self):
        recommendation = self.received()
        self.friendship.delete()
        inbox = self.client.get(reverse("recommendation-list"))
        self.assertEqual([item["id"] for item in inbox.data["results"]], [recommendation.id])
        self.assertEqual(self.client.post(self.url("add-to-library", recommendation)).status_code, 201)
        self.login(self.alice)
        self.assertEqual(self.send().status_code, 400)

    def test_unread_duplicate_is_rejected(self):
        self.login()
        self.assertEqual(self.send().status_code, 201)
        self.assertEqual(self.send().status_code, 400)
        self.assertEqual(Recommendation.objects.count(), 1)

    def test_inbox_and_sent_list(self):
        self.received()
        inbox = self.client.get(reverse("recommendation-list"))
        self.assertEqual(inbox.data["count"], 1)
        self.login(self.alice)
        self.assertEqual(self.client.get(reverse("recommendation-list")).data["count"], 0)
        sent = self.client.get(reverse("recommendation-sent"))
        self.assertEqual(sent.data["results"][0]["recipient"], "bob")
        self.assertNotIn("read_at", sent.data["results"][0])

    def test_mark_as_read(self):
        recommendation = self.received()
        count_url = reverse("recommendation-unread-count")
        self.assertEqual(self.client.get(count_url).data["count"], 1)
        first = self.client.post(self.url("read", recommendation))
        second = self.client.post(self.url("read", recommendation))
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.data["read_at"], second.data["read_at"])
        self.assertEqual(self.client.get(count_url).data["count"], 0)
        unread = self.client.get(reverse("recommendation-list"), {"unread": "true"})
        self.assertEqual(unread.data["count"], 0)

    def test_add_to_library_does_not_duplicate(self):
        recommendation = self.received()
        url = self.url("add-to-library", recommendation)
        self.assertEqual(self.client.post(url).status_code, 201)
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(LibraryEntry.objects.filter(user=self.bob).count(), 1)
        recommendation.refresh_from_db()
        self.assertIsNotNone(recommendation.read_at)

    def test_add_to_library_keeps_existing_entry(self):
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue, status="completed")
        recommendation = self.received()
        response = self.client.post(self.url("add-to-library", recommendation))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "completed")

    def test_only_recipient_can_act_on_recommendation(self):
        recommendation = self.received()
        self.login(self.alice)
        self.assertEqual(self.client.post(self.url("read", recommendation)).status_code, 404)
        self.assertEqual(
            self.client.post(self.url("add-to-library", recommendation)).status_code, 404
        )
        self.assertEqual(self.client.delete(self.url("detail", recommendation)).status_code, 404)
        self.login(self.bob)
        self.assertEqual(self.client.delete(self.url("detail", recommendation)).status_code, 204)


class FriendshipApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.carol = User.objects.create_user("carol", "carol@example.com", "x")

    def url(self, username="bob", action=None):
        if action:
            return reverse(f"friendship-{action}", args=[username])
        return reverse("friendship", args=[username])

    def invite(self, username="bob"):
        return self.client.post(self.url(username))

    def relation(self, username="bob"):
        return self.client.get(self.url(username)).data["relation"]

    def usernames(self, response):
        return [item["user"]["username"] for item in response.data["results"]]

    def test_guest_has_no_access(self):
        urls = [
            reverse("friend-list"), reverse("friend-request-list"), reverse("friend-request-count"),
            self.url(), self.url(action="accept"),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403, url)
            self.assertEqual(self.client.post(url).status_code, 403, url)
        self.assertFalse(Friendship.objects.exists())

    def test_request_accept_and_remove(self):
        self.login()
        self.assertEqual(self.relation(), "none")
        response = self.invite()
        self.assertEqual((response.status_code, response.data), (201, {"relation": "request_sent"}))
        self.assertEqual(self.relation(), "request_sent")

        self.login(self.bob)
        self.assertEqual(self.relation("alice"), "request_received")
        self.assertEqual(self.client.get(reverse("friend-request-count")).data, {"count": 1})
        incoming = self.client.get(reverse("friend-request-list"))
        self.assertEqual(self.usernames(incoming), ["alice"])
        response = self.client.post(self.url("alice", "accept"))
        self.assertEqual(response.data, {"relation": "friends"})
        self.assertEqual(self.client.get(reverse("friend-request-count")).data, {"count": 0})
        friends = self.client.get(reverse("friend-list"))
        self.assertEqual(self.usernames(friends), ["alice"])
        self.assertIsNotNone(friends.data["results"][0]["since"])

        self.login()
        self.assertEqual(self.usernames(self.client.get(reverse("friend-list"))), ["bob"])
        self.assertEqual(self.client.delete(self.url()).data, {"relation": "none"})
        self.assertFalse(Friendship.objects.exists())
        self.assertEqual(self.client.delete(self.url()).status_code, 404)

    def test_decline_and_cancel_delete_the_request(self):
        Friendship.objects.create(requester=self.alice, addressee=self.bob)
        self.login(self.bob)
        # Only the addressee answers, only the requester cancels.
        self.assertEqual(self.client.post(self.url("alice", "cancel")).status_code, 404)
        self.assertEqual(self.client.post(self.url("alice", "decline")).data, {"relation": "none"})
        self.assertFalse(Friendship.objects.exists())

        Friendship.objects.create(requester=self.alice, addressee=self.bob)
        self.login()
        self.assertEqual(self.client.post(self.url("bob", "accept")).status_code, 404)
        self.assertEqual(self.client.post(self.url("bob", "decline")).status_code, 404)
        self.assertEqual(self.client.post(self.url("bob", "cancel")).data, {"relation": "none"})
        self.assertFalse(Friendship.objects.exists())
        # Removing a friend does not touch a request.
        Friendship.objects.create(requester=self.alice, addressee=self.bob)
        self.assertEqual(self.client.delete(self.url()).status_code, 404)
        self.assertEqual(Friendship.objects.count(), 1)

    def test_no_request_to_yourself_or_to_unknown_users(self):
        self.login()
        self.assertEqual(self.invite("alice").status_code, 400)
        self.assertEqual(self.invite("nobody").status_code, 404)
        User.objects.filter(username="bob").update(is_active=False)
        self.assertEqual(self.invite().status_code, 404)
        self.assertFalse(Friendship.objects.exists())
        self.assertEqual(self.relation("alice"), "self")

    def test_database_refuses_self_friendship_and_reversed_pairs(self):
        from django.db import IntegrityError, transaction

        Friendship.objects.create(requester=self.alice, addressee=self.bob)
        for requester, addressee in ((self.bob, self.alice), (self.alice, self.bob), (self.carol, self.carol)):
            with self.assertRaises(IntegrityError), transaction.atomic():
                Friendship.objects.create(requester=requester, addressee=addressee)

    def test_no_duplicates_in_either_direction(self):
        self.login()
        self.assertEqual(self.invite().status_code, 201)
        self.assertEqual(self.invite().status_code, 400)
        self.login(self.bob)
        # The other person already invited you: sending a request accepts theirs.
        self.assertEqual(self.invite("alice").data, {"relation": "friends"})
        self.assertEqual(self.invite("alice").status_code, 400)
        self.assertEqual(Friendship.objects.get().status, Friendship.Status.ACCEPTED)

    def test_pending_request_limit(self):
        others = [User(username=f"user{n}", email=f"user{n}@example.com") for n in range(3)]
        User.objects.bulk_create(others)
        self.login()
        with mock.patch.object(social, "MAX_PENDING_REQUESTS", 2):
            self.assertEqual(self.invite("user0").status_code, 201)
            self.assertEqual(self.invite("user1").status_code, 201)
            self.assertEqual(self.invite("user2").status_code, 400)
            # Cancelling one makes room again.
            self.client.post(self.url("user0", "cancel"))
            self.assertEqual(self.invite("user2").status_code, 201)

    def test_friend_limit_on_send_and_accept(self):
        make_friends(self.alice, self.carol)
        Friendship.objects.create(requester=self.bob, addressee=self.alice)
        with mock.patch.object(social, "MAX_FRIENDS", 1):
            self.login()
            self.assertEqual(self.client.post(self.url("bob", "accept")).status_code, 400)
            self.login(self.bob)
            self.assertEqual(self.invite("carol").status_code, 400)  # carol is full
        self.assertEqual(Friendship.objects.filter(status="pending").count(), 1)

    def test_request_lists_by_direction(self):
        Friendship.objects.create(requester=self.alice, addressee=self.bob)
        Friendship.objects.create(requester=self.carol, addressee=self.alice)
        make_friends(self.alice, User.objects.create_user("dave", "dave@example.com", "x"))
        self.login()
        url = reverse("friend-request-list")
        self.assertEqual(self.usernames(self.client.get(url)), ["carol"])
        self.assertEqual(self.usernames(self.client.get(url, {"direction": "outgoing"})), ["bob"])
        self.assertEqual(self.client.get(url, {"direction": "sideways"}).status_code, 400)
        self.assertEqual(self.usernames(self.client.get(reverse("friend-list"))), ["dave"])

    def test_friend_list_search_and_inactive_friends(self):
        make_friends(self.alice, self.bob)
        make_friends(self.carol, self.alice)
        self.login()
        self.assertEqual(self.usernames(self.client.get(reverse("friend-list"))), ["bob", "carol"])
        self.assertEqual(self.usernames(self.client.get(reverse("friend-list"), {"search": "CAR"})), ["carol"])
        User.objects.filter(username="bob").update(is_active=False)
        self.assertEqual(self.usernames(self.client.get(reverse("friend-list"))), ["carol"])

    def test_relation_in_users_list_and_profile(self):
        make_friends(self.alice, self.bob)
        Friendship.objects.create(requester=self.carol, addressee=self.alice)
        dave = User.objects.create_user("dave", "dave@example.com", "x")
        Friendship.objects.create(requester=self.alice, addressee=dave)
        User.objects.create_user("erin", "erin@example.com", "x")
        self.login()
        with self.assertNumQueries(3):  # count, page, relations of the whole page
            response = self.client.get(reverse("user-list"))
        relations = {item["username"]: item["relation"] for item in response.data["results"]}
        self.assertEqual(relations, {
            "alice": "self", "bob": "friends", "carol": "request_received",
            "dave": "request_sent", "erin": "none",
        })
        profile = self.client.get(reverse("user-profile", args=["bob"])).data
        self.assertEqual((profile["relation"], profile["friend_count"]), ("friends", 1))
        self.assertEqual(self.client.get(reverse("user-profile", args=["alice"])).data["relation"], "self")

    def test_no_emails_anywhere(self):
        make_friends(self.alice, self.bob)
        Friendship.objects.create(requester=self.carol, addressee=self.alice)
        self.login()
        responses = [
            self.client.get(reverse("friend-list")),
            self.client.get(reverse("friend-request-list")),
            self.client.get(reverse("user-list")),
            self.client.get(reverse("user-profile", args=["bob"])),
        ]
        for response in responses:
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("@example.com", json.dumps(response.data, default=str))


class FeedTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.carol = User.objects.create_user("carol", "carol@example.com", "x")
        make_friends(self.alice, self.bob)
        self.dune = self.catalogue

    def feed(self):
        response = self.client.get(reverse("feed"))
        self.assertEqual(response.status_code, 200)
        return [(item["user"]["username"], item["work_detail"]["title"], item["activity"])
                for item in response.data["results"]]

    def add(self, user, title, **entry):
        work = Work.objects.create(title=title, media_type="book")
        return LibraryEntry.objects.create(user=user, work=work, **entry)

    def test_guest_has_no_access(self):
        self.assertEqual(self.client.get(reverse("feed")).status_code, 403)

    def test_only_friends_and_only_what_they_share(self):
        self.add(self.bob, "Shared")
        self.add(self.alice, "Mine")  # your own activity is not in your feed
        self.add(self.carol, "Stranger")  # not a friend
        LibraryEntry.objects.create(user=self.bob, work=self.bobs_work)  # bob's own work
        hidden = UserList.objects.create(owner=self.bob, name="Secret", is_public=False)
        public = UserList.objects.create(owner=self.bob, name="Open")
        self.add(self.bob, "On a hidden list").lists.add(hidden, public)
        self.add(self.bob, "On a public list").lists.add(public)
        Friendship.objects.create(requester=self.carol, addressee=self.alice)  # pending is not enough
        self.login()
        self.assertEqual(
            [title for _, title, _ in self.feed()], ["On a public list", "Shared"]
        )
        self.assertNotIn("@example.com", json.dumps(self.client.get(reverse("feed")).data, default=str))
        User.objects.filter(username="bob").update(is_active=False)
        self.assertEqual(self.feed(), [])

    def test_api_changes_set_the_activity(self):
        self.login(self.bob)
        created = self.client.post(reverse("library-entry-list"), {"work": self.dune.id, "status": "dropped", "rating": 4}, format="json")
        entry = LibraryEntry.objects.get(id=created.data["id"])
        self.assertEqual(entry.activity, "rated")
        first_time = entry.activity_at

        url = reverse("library-entry-detail", args=[entry.id])
        self.client.patch(url, {"progress": 50, "rating": 4}, format="json")  # nothing worth telling
        entry.refresh_from_db()
        self.assertEqual((entry.activity, entry.activity_at), ("rated", first_time))

        self.client.patch(url, {"status": "completed"}, format="json")
        entry.refresh_from_db()
        self.assertEqual(entry.activity, "finished")
        self.assertGreater(entry.activity_at, first_time)

        self.client.patch(url, {"review": "Świetna"}, format="json")
        entry.refresh_from_db()
        self.assertEqual(entry.activity, "reviewed")

        plain = self.client.post(reverse("library-entry-list"), {"work": self.add(self.carol, "X").work_id}, format="json")
        self.assertEqual(LibraryEntry.objects.get(id=plain.data["id"]).activity, "added")

        self.login()
        self.assertEqual(self.feed(), [("bob", "X", "added"), ("bob", "Dune", "reviewed")])

    def test_query_count_does_not_grow_with_friends(self):
        def count_queries():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.client.get(reverse("feed")).status_code, 200)
            return len(queries)

        entry = self.add(self.bob, "One")
        person = Person.objects.create(first_name="Frank", last_name="Herbert")
        Credit.objects.create(work=entry.work, person=person, role="author")
        self.login()
        small = count_queries()
        for number in range(5):
            friend = User.objects.create_user(f"friend{number}", f"friend{number}@example.com", "x")
            make_friends(friend, self.alice)
            other = self.add(friend, f"Work {number}")
            Credit.objects.create(work=other.work, person=person, role="author")
        self.assertEqual(count_queries(), small)
        self.assertEqual(small, 4)  # count, page, credits, people


class WorkFriendsTests(BaseTests):
    def setUp(self):
        super().setUp()
        make_friends(self.alice, self.bob)

    def url(self, work=None):
        return reverse("work-friends", args=[(work or self.catalogue).id])

    def test_friends_with_the_work(self):
        carol = User.objects.create_user("carol", "carol@example.com", "x")
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue, status="completed", rating=5, review="Tak")
        LibraryEntry.objects.create(user=carol, work=self.catalogue)  # not a friend
        LibraryEntry.objects.create(user=self.alice, work=self.catalogue)  # yourself
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.login()
        data = self.client.get(self.url()).data
        self.assertEqual(data["count"], 1)
        item = data["results"][0]
        self.assertEqual(
            (item["user"]["username"], item["status"], item["rating"], item["has_review"]),
            ("bob", "completed", 5, True),
        )
        self.assertNotIn("email", item["user"])

    def test_hidden_lists_and_own_works_stay_private(self):
        hidden = UserList.objects.create(owner=self.bob, name="Secret", is_public=False)
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue).lists.add(hidden)
        LibraryEntry.objects.create(user=self.bob, work=self.bobs_work)
        self.login()
        self.assertEqual(self.client.get(self.url()).data["count"], 0)
        # Another user's own work is not even found.
        self.assertEqual(self.client.get(self.url(self.bobs_work)).status_code, 404)

    def test_query_count_does_not_grow_with_friends(self):
        def count_queries():
            with CaptureQueriesContext(connection) as queries:
                self.client.get(self.url())
            return len(queries)

        LibraryEntry.objects.create(user=self.bob, work=self.catalogue)
        self.login()
        small = count_queries()
        for number in range(5):
            friend = User.objects.create_user(f"friend{number}", f"friend{number}@example.com", "x")
            make_friends(self.alice, friend)
            LibraryEntry.objects.create(user=friend, work=self.catalogue)
        self.assertEqual(count_queries(), small)


class UserProfileApiTests(BaseTests):
    def url(self, username="bob"):
        return reverse("user-profile", args=[username])

    def add(self, title, media_type="book", **entry):
        work = Work.objects.create(title=title, media_type=media_type)
        return LibraryEntry.objects.create(user=self.bob, work=work, **entry)

    def test_guest_and_unknown_or_inactive_users(self):
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.login()
        self.assertEqual(self.client.get(self.url("nobody")).status_code, 404)
        User.objects.filter(username="bob").update(is_active=False)
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_profile_hides_the_email_and_counts_the_library(self):
        self.add("Film", "movie", status="completed", review="Świetny")
        self.add("Game", "game", status="planned")
        self.add("Book", "book", status="completed")
        self.login()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200)
        data = response.data
        self.assertNotIn("email", data)
        self.assertEqual(data["username"], "bob")
        self.assertIsNone(data["avatar"])
        self.assertIn("date_joined", data)
        self.assertEqual(data["library_size"], 3)
        self.assertEqual(data["completed_count"], 2)
        self.assertEqual(
            data["counts_by_type"],
            {"book": 1, "movie": 1, "series": 0, "music": 0, "game": 1, "comic": 0},
        )

    def test_recent_activity_and_reviews(self):
        for number in range(1, 6):
            self.add(f"Work {number}", review="Opinia" if number % 2 else "")
        self.login()
        data = self.client.get(self.url()).data
        titles = [entry["work_detail"]["title"] for entry in data["recent_activity"]]
        self.assertEqual(titles, ["Work 5", "Work 4", "Work 3", "Work 2"])
        reviewed = [entry["work_detail"]["title"] for entry in data["recent_reviews"]]
        self.assertEqual(reviewed, ["Work 5", "Work 3", "Work 1"])

    def test_empty_library(self):
        self.login()
        data = self.client.get(self.url("alice")).data
        self.assertEqual((data["library_size"], data["recent_activity"], data["recent_reviews"]), (0, [], []))
        self.assertEqual(sum(data["counts_by_type"].values()), 0)


class UserListApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.login()
        self.url = reverse("userlist-list")

    def detail(self, user_list):
        return reverse("userlist-detail", args=[user_list.id])

    def create_list(self, name, owner=None):
        return UserList.objects.create(owner=owner or self.alice, name=name)

    def entry(self, **data):
        return self.client.post(reverse("library-entry-list"), {"work": self.catalogue.id, **data}, format="json")

    def test_guest_has_no_access(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url, {"name": "X"}, format="json").status_code, 403)

    def test_same_name_created_at_once_is_a_400(self):
        # Another request saved the name after this one passed validation.
        self.create_list("Summer")
        with mock.patch.object(UserListSerializer, "validate_name", lambda self, value: value):
            response = self.client.post(self.url, {"name": "Summer"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["name"], ["Masz już listę o tej nazwie."])

    def test_create_rename_and_delete(self):
        response = self.client.post(self.url, {"name": "  Ulubione  "}, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual((response.data["name"], response.data["entry_count"]), ("Ulubione", 0))
        user_list = UserList.objects.get()
        self.assertEqual(user_list.owner, self.alice)
        renamed = self.client.patch(self.detail(user_list), {"name": "2023 era"}, format="json")
        self.assertEqual(renamed.data["name"], "2023 era")
        self.assertEqual(self.client.delete(self.detail(user_list)).status_code, 204)
        self.assertEqual(UserList.objects.count(), 0)

    def test_names_are_unique_per_user_ignoring_case(self):
        self.create_list("Ulubione")
        self.assertEqual(self.client.post(self.url, {"name": "ulubione"}, format="json").status_code, 400)
        self.create_list("Ulubione", owner=self.bob)  # another user may use the same name
        self.assertEqual(UserList.objects.filter(name="Ulubione").count(), 2)
        other = self.create_list("Inne")
        same = self.client.patch(self.detail(other), {"name": "INNE"}, format="json")
        self.assertEqual(same.status_code, 200)  # keeping its own name is fine

    def test_number_of_lists_is_limited(self):
        for number in range(50):
            self.create_list(f"Lista {number}")
        self.assertEqual(self.client.post(self.url, {"name": "Za dużo"}, format="json").status_code, 400)

    def test_only_own_lists_are_visible_and_editable(self):
        mine = self.create_list("Moja")
        theirs = self.create_list("Cudza", owner=self.bob)
        names = [item["name"] for item in self.client.get(self.url).data]
        self.assertEqual(names, ["Moja"])
        self.assertEqual(self.client.patch(self.detail(theirs), {"name": "X"}, format="json").status_code, 404)
        self.assertEqual(self.client.delete(self.detail(theirs)).status_code, 404)
        self.assertTrue(UserList.objects.filter(pk=mine.pk).exists())

    def test_entry_can_be_put_on_lists(self):
        first, second = self.create_list("A"), self.create_list("B")
        response = self.entry(lists=[first.id, second.id])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(sorted(response.data["list_names"]), ["A", "B"])
        counts = {item["name"]: item["entry_count"] for item in self.client.get(self.url).data}
        self.assertEqual(counts, {"A": 1, "B": 1})
        entry_id = response.data["id"]
        patched = self.client.patch(reverse("library-entry-detail", args=[entry_id]), {"lists": [second.id]}, format="json")
        self.assertEqual(patched.data["list_names"], ["B"])

    def test_cannot_use_someone_elses_list(self):
        theirs = self.create_list("Cudza", owner=self.bob)
        response = self.entry(lists=[theirs.id])
        self.assertEqual(response.status_code, 400)
        self.assertIn("lists", response.data)

    def test_deleting_a_list_keeps_the_entries(self):
        user_list = self.create_list("A")
        self.entry(lists=[user_list.id])
        self.client.delete(self.detail(user_list))
        self.assertEqual(LibraryEntry.objects.filter(user=self.alice).count(), 1)

    def test_library_filter_by_list(self):
        user_list = self.create_list("A")
        other_work = Work.objects.create(title="Other", media_type="movie")
        self.entry(lists=[user_list.id])
        self.client.post(reverse("library-entry-list"), {"work": other_work.id}, format="json")
        listed = self.client.get(reverse("library-entry-list"), {"list": user_list.id})
        self.assertEqual([e["work_detail"]["title"] for e in listed.data["results"]], ["Dune"])
        self.assertEqual(self.client.get(reverse("library-entry-list"), {"list": "abc"}).status_code, 400)


class OwnershipApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.login()
        self.url = reverse("library-entry-list")

    def test_ownership_is_optional_and_can_be_set(self):
        created = self.client.post(self.url, {"work": self.catalogue.id}, format="json")
        self.assertEqual(created.data["ownership"], "")
        detail = reverse("library-entry-detail", args=[created.data["id"]])
        for value in ("owned", "borrowed", "wishlist", "subscription", ""):
            response = self.client.patch(detail, {"ownership": value}, format="json")
            self.assertEqual((response.status_code, response.data["ownership"]), (200, value))

    def test_invalid_ownership_is_rejected(self):
        response = self.client.post(self.url, {"work": self.catalogue.id, "ownership": "stolen"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("ownership", response.data)

    def test_filter_by_ownership_and_status_together(self):
        wish = Work.objects.create(title="Wish", media_type="game")
        done = Work.objects.create(title="Done", media_type="game")
        self.client.post(self.url, {"work": wish.id, "ownership": "wishlist"}, format="json")
        self.client.post(self.url, {"work": done.id, "ownership": "wishlist", "status": "completed"}, format="json")
        self.client.post(self.url, {"work": self.catalogue.id, "ownership": "owned"}, format="json")
        titles = lambda params: sorted(e["work_detail"]["title"] for e in self.client.get(self.url, params).data["results"])
        self.assertEqual(titles({"ownership": "wishlist"}), ["Done", "Wish"])
        self.assertEqual(titles({"ownership": "wishlist", "status": "completed"}), ["Done"])
        self.assertEqual(titles({"ownership": "owned"}), ["Dune"])


class WorkSearchTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.url = reverse("work-list")
        self.film = Work.objects.create(title="Project Hail Mary", media_type="movie")
        directors = [Person.objects.create(first_name="Phil", last_name="Lord"),
                     Person.objects.create(first_name="Christopher", last_name="Miller")]
        for person in directors:
            Credit.objects.create(work=self.film, person=person, role="director")
        # The same person with a second role must not duplicate the result.
        Credit.objects.create(work=self.film, person=directors[0], role="author")

    def found(self, search):
        return sorted(item["title"] for item in self.client.get(self.url, {"search": search}).data["results"])

    def test_finds_works_by_creator_name(self):
        self.assertEqual(self.found("Lord"), ["Project Hail Mary"])
        self.assertEqual(self.found("christopher"), ["Project Hail Mary"])

    def test_words_can_match_the_name_in_any_order(self):
        self.assertEqual(self.found("Phil Lord"), ["Project Hail Mary"])
        self.assertEqual(self.found("Lord Phil"), ["Project Hail Mary"])
        self.assertEqual(self.found("hail lord"), ["Project Hail Mary"])  # title word + creator word

    def test_every_word_must_match(self):
        self.assertEqual(self.found("Phil Herbert"), [])

    def test_title_search_still_works(self):
        self.assertEqual(self.found("dune"), ["Dune"])

    def test_accents_are_ignored_on_both_sides(self):
        album = Work.objects.create(title="Shout at the Devil", media_type="music")
        band = Person.objects.create(last_name="Mötley Crüe")
        Credit.objects.create(work=album, person=band, role="artist")
        Work.objects.create(title="Ziemia obiecana. Łódź", media_type="movie")
        Work.objects.create(title="Motorhead", media_type="music")
        # Short text is matched literally, so this is not the typo tolerance at work.
        self.assertEqual(self.found("Mot"), ["Motorhead", "Shout at the Devil"])
        self.assertEqual(self.found("crue"), ["Shout at the Devil"])
        self.assertEqual(self.found("lodz"), ["Ziemia obiecana. Łódź"])
        self.assertEqual(self.found("ŁÓDŹ"), ["Ziemia obiecana. Łódź"])
        self.assertEqual(self.found("dùne"), ["Dune"])  # an accent typed by the user
        creator = self.client.get(self.url, {"creator": "motley"}).data["results"]
        self.assertEqual([item["title"] for item in creator], ["Shout at the Devil"])

    def test_franchise_search_ignores_accents(self):
        Franchise.objects.create(name="Wiedźmin")
        found = self.client.get(reverse("franchise-list"), {"search": "wiedzmin"}).data["results"]
        self.assertEqual([item["name"] for item in found], ["Wiedźmin"])


class BrowseTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.url = reverse("work-list")
        self.fantasy = Genre.objects.create(name="Fantasy")
        self.scifi = Genre.objects.create(name="Sci-fi")
        self.catalogue.release_date = date(1965, 8, 1)
        self.catalogue.save()
        self.catalogue.genres.add(self.scifi)
        self.hobbit = Work.objects.create(title="Hobbit", media_type="book", release_date=date(1937, 9, 21))
        self.hobbit.genres.add(self.fantasy)
        self.witcher = Work.objects.create(
            title="Wiedźmin 3: Dziki Gon", original_title="The Witcher 3: Wild Hunt",
            media_type="game", release_date=date(2015, 5, 19),
        )
        self.witcher.genres.add(self.fantasy)
        self.album = Work.objects.create(title="Kind of Blue", media_type="music")
        tolkien = Person.objects.create(first_name="John Ronald Reuel", last_name="Tolkien")
        Credit.objects.create(work=self.hobbit, person=tolkien, role="author")
        # Two roles of the same person must not repeat the work.
        Credit.objects.create(work=self.hobbit, person=tolkien, role="artist")
        herbert = Person.objects.create(first_name="Frank", last_name="Herbert")
        Credit.objects.create(work=self.catalogue, person=herbert, role="author")

    def get(self, **params):
        return self.client.get(self.url, params)

    def found(self, **params):
        response = self.get(**params)
        self.assertEqual(response.status_code, 200, response.data)
        return self.titles(response)

    def test_several_media_types(self):
        self.assertEqual(self.found(media_type="game,music"), ["Kind of Blue", "Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.get(media_type="book,film").status_code, 400)

    def test_any_of_several_genres(self):
        response = self.client.get(f"{self.url}?genre={self.fantasy.id}&genre={self.scifi.id}")
        self.assertEqual(self.titles(response), ["Dune", "Hobbit", "Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.found(genre=self.scifi.id), ["Dune"])

    def test_release_years(self):
        self.assertEqual(self.found(year_from=1960), ["Dune", "Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.found(year_to=1965), ["Dune", "Hobbit"])
        self.assertEqual(self.found(year_from=1960, year_to=1970), ["Dune"])
        self.assertEqual(self.get(year_from="dawno").status_code, 400)

    def test_creator(self):
        self.assertEqual(self.found(creator="tolkien"), ["Hobbit"])
        self.assertEqual(self.found(creator="Frank Herbert"), ["Dune"])
        # Both words must belong to the same person.
        self.assertEqual(self.found(creator="Frank Tolkien"), [])

    def test_filters_combine(self):
        self.assertEqual(self.found(genre=self.fantasy.id, media_type="book"), ["Hobbit"])
        self.assertEqual(self.found(genre=self.fantasy.id, year_from=2000, media_type="book"), [])

    def test_own_tag(self):
        self.login()
        tag = Tag.objects.create(owner=self.alice, name="do kupienia")
        entry = LibraryEntry.objects.create(user=self.alice, work=self.hobbit)
        entry.tags.add(tag)
        self.assertEqual(self.found(tag=tag.id), ["Hobbit"])
        # Someone else's tag finds nothing, and guests cannot filter by tags.
        self.login(self.bob)
        self.assertEqual(self.found(tag=tag.id), [])
        self.client.force_authenticate(None)
        self.assertEqual(self.found(tag=tag.id), [])
        self.assertEqual(self.get(tag="x").status_code, 400)

    def test_orderings(self):
        self.assertEqual(self.found(), ["Dune", "Hobbit", "Kind of Blue", "Wiedźmin 3: Dziki Gon"])
        # Newest release first, works without a date last.
        self.assertEqual(
            self.found(ordering="new"), ["Wiedźmin 3: Dziki Gon", "Dune", "Hobbit", "Kind of Blue"]
        )
        # The latest added work first.
        added = Work.objects.filter(title__in=self.found()).order_by("-id").values_list("title", flat=True)
        self.assertEqual(self.found(ordering="added"), list(added))
        for user in (self.alice, self.bob):
            LibraryEntry.objects.create(user=user, work=self.album)
        LibraryEntry.objects.create(user=self.alice, work=self.hobbit)
        self.assertEqual(self.found(ordering="popular")[:2], ["Kind of Blue", "Hobbit"])
        self.assertEqual(self.get(ordering="random").status_code, 400)

    def test_popular_is_not_inflated_by_filter_joins(self):
        LibraryEntry.objects.create(user=self.alice, work=self.catalogue)
        LibraryEntry.objects.create(user=self.bob, work=self.catalogue)
        LibraryEntry.objects.create(user=self.alice, work=self.hobbit)
        # Hobbit has two credits of Tolkien; the join must not double its count.
        response = self.found(ordering="popular", search="e")
        self.assertEqual(response[0], "Dune")

    def test_search_tolerates_typos_from_three_letters(self):
        self.assertEqual(self.found(search="Hobbti"), ["Hobbit"])
        self.assertEqual(self.found(search="wiedzmin"), ["Wiedźmin 3: Dziki Gon"])
        self.assertEqual(self.found(search="witcer"), ["Wiedźmin 3: Dziki Gon"])  # original title
        self.assertEqual(self.found(search="xyzzy"), [])

    def test_short_search_is_literal(self):
        self.assertEqual(self.found(search="hb"), [])
        self.assertEqual(self.found(search="ob"), ["Hobbit"])

    def test_best_match_first_when_searching(self):
        Work.objects.create(title="Hobbit: An Unexpected Journey", media_type="movie")
        Work.objects.create(title="A Hobbit Cookbook", media_type="book")
        self.assertEqual(self.found(search="hobbit")[0], "Hobbit")
        # An explicit ordering wins over the match.
        self.assertEqual(self.found(search="hobbit", ordering="title")[0], "A Hobbit Cookbook")

    def test_browse_does_not_show_user_works(self):
        Work.objects.create(title="Hobbit fanfic", media_type="book", created_by=self.alice)
        self.login()
        self.assertNotIn("Hobbit fanfic", self.found(search="hobbit"))


class ListVisibilityTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.public = UserList.objects.create(owner=self.bob, name="Ulubione")
        self.hidden = UserList.objects.create(owner=self.bob, name="Wstydliwe", is_public=False)
        # On a hidden list (and a public one): only bob may see it.
        self.secret = LibraryEntry.objects.create(user=self.bob, work=self.catalogue, review="Tajne")
        self.secret.lists.add(self.public, self.hidden)
        self.shown = LibraryEntry.objects.create(
            user=self.bob, work=Work.objects.create(title="Shown", media_type="movie"), review="Jawne"
        )
        self.shown.lists.add(self.public)
        self.library = reverse("user-library", args=["bob"])

    def entries(self, user, **params):
        self.client.force_authenticate(user)
        return self.client.get(self.library, params).data["results"]

    def ids(self, user, **params):
        return sorted(entry["id"] for entry in self.entries(user, **params))

    def test_lists_are_public_by_default_and_can_be_hidden(self):
        self.login(self.alice)
        url = reverse("userlist-list")
        created = self.client.post(url, {"name": "Nowa"}, format="json")
        self.assertTrue(created.data["is_public"])
        detail = reverse("userlist-detail", args=[created.data["id"]])
        self.assertFalse(self.client.patch(detail, {"is_public": False}, format="json").data["is_public"])

    def test_others_do_not_see_entries_on_hidden_lists(self):
        self.assertEqual(self.ids(self.bob), sorted([self.secret.id, self.shown.id]))
        owner_view = next(entry for entry in self.entries(self.bob) if entry["id"] == self.secret.id)
        self.assertEqual(sorted(owner_view["list_names"]), ["Ulubione", "Wstydliwe"])
        other_view = self.entries(self.alice)
        self.assertEqual([entry["id"] for entry in other_view], [self.shown.id])
        self.assertEqual(other_view[0]["list_names"], ["Ulubione"])

    def test_hidden_list_cannot_be_used_as_a_filter_by_others(self):
        self.assertEqual(self.ids(self.alice, list=self.public.id), [self.shown.id])
        self.assertEqual(self.entries(self.alice, list=self.hidden.id), [])
        self.assertEqual(self.ids(self.bob, list=self.hidden.id), [self.secret.id])

    def test_public_lists_endpoint(self):
        url = reverse("user-public-lists", args=["bob"])
        self.login(self.alice)
        names = [item["name"] for item in self.client.get(url).data]
        self.assertEqual(names, ["Ulubione"])
        self.assertEqual(self.client.get(reverse("user-public-lists", args=["nobody"])).status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_profile_leaves_out_hidden_entries_for_others(self):
        url = reverse("user-profile", args=["bob"])
        self.login(self.alice)
        data = self.client.get(url).data
        self.assertEqual((data["library_size"], data["counts_by_type"]["book"]), (1, 0))
        self.assertEqual([entry["id"] for entry in data["recent_activity"]], [self.shown.id])
        self.assertEqual([entry["id"] for entry in data["recent_reviews"]], [self.shown.id])
        self.login(self.bob)
        self.assertEqual(self.client.get(url).data["library_size"], 2)

    def test_reviews_on_hidden_lists_are_only_for_their_author(self):
        url = reverse("work-reviews", args=[self.catalogue.id])
        self.login(self.alice)
        self.assertEqual(self.client.get(url).data["count"], 0)
        self.assertEqual(self.client.post(reverse("review-like", args=[self.secret.id])).status_code, 404)
        self.login(self.bob)
        self.assertEqual([item["id"] for item in self.client.get(url).data["results"]], [self.secret.id])


class EntryWorkSummaryTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.login()
        self.url = reverse("library-entry-list")
        self.film = Work.objects.create(title="Hail Mary", media_type="movie", release_date="2026-03-20")
        for first, last, role in (
            ("Phil", "Lord", "director"), ("Christopher", "Miller", "director"),
            ("Ryan", "Gosling", "actor"), ("Drew", "Goddard", "author"), ("Extra", "Person", "director"),
        ):
            person = Person.objects.create(first_name=first, last_name=last)
            Credit.objects.create(work=self.film, person=person, role=role)
        self.client.post(self.url, {"work": self.film.id}, format="json")
        self.client.post(self.url, {"work": self.catalogue.id}, format="json")

    def summary(self, title):
        results = self.client.get(self.url).data["results"]
        return next(e["work_detail"] for e in results if e["work_detail"]["title"] == title)

    def test_entry_work_has_release_date_and_creators(self):
        summary = self.summary("Hail Mary")
        self.assertEqual(summary["release_date"], "2026-03-20")
        # Only authors, directors, artists and developers (no actors), at most three.
        self.assertEqual(len(summary["creators"]), 3)
        self.assertNotIn("Ryan Gosling", summary["creators"])
        self.assertEqual(self.summary("Dune")["creators"], [])

    def count_queries(self):
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(self.url).status_code, 200)
        return len(queries)

    def test_number_of_queries_does_not_grow_with_the_number_of_entries(self):
        before = self.count_queries()
        for number in range(4):
            work = Work.objects.create(title=f"Extra {number}", media_type="book")
            person = Person.objects.create(first_name="Ann", last_name=str(number))
            Credit.objects.create(work=work, person=person, role="author")
            self.client.post(self.url, {"work": work.id}, format="json")
        self.assertEqual(self.count_queries(), before)

    def test_filter_by_work(self):
        listed = self.client.get(self.url, {"work": self.film.id}).data["results"]
        self.assertEqual([e["work_detail"]["title"] for e in listed], ["Hail Mary"])
        self.assertEqual(self.client.get(self.url, {"work": "abc"}).status_code, 400)



class ReviewApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.carol = User.objects.create_user("carol", "carol@example.com", "x")
        self.url = reverse("work-reviews", args=[self.catalogue.id])
        self.alices = LibraryEntry.objects.create(
            user=self.alice, work=self.catalogue, rating=4, review="Great."
        )
        self.bobs = LibraryEntry.objects.create(user=self.bob, work=self.catalogue, rating=5, review="Best.")
        LibraryEntry.objects.create(user=self.carol, work=self.catalogue, rating=3)  # no review
        self.login()

    def usernames(self, response):
        return [item["user"]["username"] for item in response.data["results"]]

    def test_only_entries_with_a_review_are_listed(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertCountEqual(self.usernames(response), ["alice", "bob"])
        self.assertEqual({"id", "user", "rating", "review", "added_at", "like_count", "liked", "is_mine"},
                         set(response.data["results"][0]))

    def test_reviews_of_other_works_are_not_mixed_in(self):
        other = Work.objects.create(title="Other", media_type="book")
        LibraryEntry.objects.create(user=self.carol, work=other, review="Different")
        self.assertNotIn("carol", self.usernames(self.client.get(self.url)))

    def test_guests_cannot_read_reviews(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.url).status_code, (401, 403))

    def test_is_mine_marks_own_review(self):
        mine = [item["is_mine"] for item in self.client.get(self.url).data["results"] if item["user"]["username"] == "alice"]
        self.assertEqual(mine, [True])

    def test_email_is_not_returned(self):
        self.assertNotIn("alice@example.com", str(self.client.get(self.url).data))

    def test_inactive_users_are_hidden(self):
        self.bob.is_active = False
        self.bob.save()
        self.assertEqual(self.usernames(self.client.get(self.url)), ["alice"])

    def test_popular_order_uses_likes_and_new_order_uses_age(self):
        ReviewLike.objects.create(entry=self.alices, user=self.carol)
        ReviewLike.objects.create(entry=self.alices, user=self.bob)
        ReviewLike.objects.create(entry=self.bobs, user=self.carol)
        popular = self.client.get(self.url, {"ordering": "popular"})
        self.assertEqual(self.usernames(popular), ["alice", "bob"])
        self.assertEqual([item["like_count"] for item in popular.data["results"]], [2, 1])
        self.assertEqual(self.usernames(self.client.get(self.url, {"ordering": "new"})), ["bob", "alice"])

    def test_liked_tells_whether_i_liked_it(self):
        ReviewLike.objects.create(entry=self.bobs, user=self.alice)
        liked = {item["user"]["username"]: item["liked"] for item in self.client.get(self.url).data["results"]}
        self.assertEqual(liked, {"alice": False, "bob": True})

    def test_like_and_unlike_are_repeatable(self):
        like = reverse("review-like", args=[self.bobs.id])
        for _ in range(2):
            response = self.client.post(like)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, {"like_count": 1, "liked": True})
        for _ in range(2):
            response = self.client.delete(like)
            self.assertEqual(response.data, {"like_count": 0, "liked": False})

    def test_cannot_like_own_review(self):
        response = self.client.post(reverse("review-like", args=[self.alices.id]))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ReviewLike.objects.count(), 0)

    def test_cannot_like_an_entry_without_a_review(self):
        entry = LibraryEntry.objects.get(user=self.carol, work=self.catalogue)
        self.assertEqual(self.client.post(reverse("review-like", args=[entry.id])).status_code, 404)

    def test_guests_cannot_like(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.post(reverse("review-like", args=[self.bobs.id])).status_code, (401, 403))

    def test_number_of_queries_does_not_grow_with_the_number_of_reviews(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.client.get(self.url).status_code, 200)
            return len(queries)

        before = count()
        for number in range(4):
            user = User.objects.create_user(f"reader{number}", f"r{number}@example.com", "x")
            entry = LibraryEntry.objects.create(user=user, work=self.catalogue, review="Text")
            ReviewLike.objects.create(entry=entry, user=self.carol)
        self.assertEqual(count(), before)


class FranchiseApiTests(BaseTests):
    def setUp(self):
        super().setUp()
        self.witcher = Franchise.objects.create(name="Wiedźmin")
        self.books = Collection.objects.create(name="Saga o Wiedźminie", kind="books")
        self.games = Collection.objects.create(name="Gry", kind="games")
        self.books.franchises.add(self.witcher)
        self.games.franchises.add(self.witcher)
        self.volumes = {}
        for position in ("1", "2", "10", "Prequel"):
            work = Work.objects.create(title=f"Book {position}", media_type="book")
            CollectionEntry.objects.create(collection=self.books, work=work, position=position)
            self.volumes[position] = work
        self.game = Work.objects.create(title="Wild Hunt", media_type="game")
        CollectionEntry.objects.create(collection=self.games, work=self.game, position="3")

    def universe(self, work):
        return self.client.get(reverse("work-universe", args=[work.id]))

    def test_universe_has_the_whole_franchise_with_works_in_natural_order(self):
        response = self.universe(self.volumes["2"])
        self.assertEqual(response.status_code, 200)
        franchise = response.data["franchises"][0]
        self.assertEqual(franchise["name"], "Wiedźmin")
        collections = {item["name"]: item for item in franchise["collections"]}
        self.assertEqual(set(collections), {"Saga o Wiedźminie", "Gry"})
        titles = [entry["work"]["title"] for entry in collections["Saga o Wiedźminie"]["entries"]]
        self.assertEqual(titles, ["Book 1", "Book 2", "Book 10", "Book Prequel"])
        self.assertEqual(collections["Gry"]["entries"][0]["work"]["title"], "Wild Hunt")
        self.assertEqual(response.data["collections"], [])

    def test_the_same_tree_is_shown_from_another_work_of_the_franchise(self):
        names = [item["name"] for item in self.universe(self.game).data["franchises"]]
        self.assertEqual(names, ["Wiedźmin"])

    def test_series_without_a_franchise_is_listed_separately(self):
        dune = Collection.objects.create(name="Dune", kind="books")
        CollectionEntry.objects.create(collection=dune, work=self.catalogue, position="1")
        data = self.universe(self.catalogue).data
        self.assertEqual(data["franchises"], [])
        self.assertEqual([item["name"] for item in data["collections"]], ["Dune"])

    def test_work_in_no_series_has_an_empty_universe(self):
        self.assertEqual(self.universe(self.catalogue).data, {"franchises": [], "collections": []})

    def test_guests_can_read_the_universe(self):
        self.assertEqual(self.universe(self.game).status_code, 200)

    def test_users_own_works_are_not_in_the_tree(self):
        CollectionEntry.objects.create(collection=self.books, work=self.bobs_work, position="4")
        self.login(self.bob)
        entries = self.universe(self.game).data["franchises"][0]["collections"][0]["entries"]
        self.assertNotIn("Bob notes", [entry["work"]["title"] for entry in entries])
        self.assertEqual(self.universe(self.bobs_work).data, {"franchises": [], "collections": []})

    def test_franchise_list_searches_by_name(self):
        Franchise.objects.create(name="Star Wars")
        found = self.client.get(reverse("franchise-list"), {"search": "wied"})
        self.assertEqual([item["name"] for item in found.data["results"]], ["Wiedźmin"])
        self.assertEqual(set(found.data["results"][0]), {"id", "name"})

    def test_franchise_detail_has_the_tree(self):
        response = self.client.get(reverse("franchise-detail", args=[self.witcher.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["collections"]), 2)

    def test_franchises_cannot_be_changed_through_the_api(self):
        self.login()
        response = self.client.delete(reverse("franchise-detail", args=[self.witcher.id]))
        self.assertEqual(response.status_code, 405)

    def test_number_of_queries_does_not_grow_with_the_number_of_works(self):
        def count():
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.universe(self.game).status_code, 200)
            return len(queries)

        def add_work(number):
            work = Work.objects.create(title=f"Extra {number}", media_type="book")
            person = Person.objects.create(first_name="Ann", last_name=str(number))
            Credit.objects.create(work=work, person=person, role="author")
            CollectionEntry.objects.create(collection=self.books, work=work, position=str(20 + number))

        # With one creator there already, so that the query for the people is counted too.
        add_work(0)
        before = count()
        for number in range(1, 6):
            add_work(number)
        self.assertEqual(count(), before)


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

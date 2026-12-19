from unittest import mock

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from ..models import Credit, LibraryEntry, Person, Tag, UserList, Work
from ..serializers import TagSerializer, UserListSerializer
from .base import BaseTests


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

    def test_tags_are_private_in_other_users_library(self):
        tag = Tag.objects.create(owner=self.bob, name="Guilty pleasure")
        entry = LibraryEntry.objects.create(user=self.bob, work=self.catalogue)
        entry.tags.add(tag)
        url = reverse("user-library", args=["bob"])
        self.login()
        response = self.client.get(url)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["tags"], [])
        self.assertEqual(response.data["results"][0]["tag_names"], [])
        self.assertNotIn("Guilty pleasure", response.content.decode())
        profile = self.client.get(reverse("user-profile", args=["bob"]))
        self.assertNotIn("Guilty pleasure", profile.content.decode())
        # Filtering by the tag's id tells nothing about bob's tagging.
        self.assertEqual(self.client.get(url, {"tag": tag.id}).data["count"], 0)
        # Bob still sees his own tags.
        self.login(self.bob)
        own = self.client.get(url)
        self.assertEqual(own.data["results"][0]["tag_names"], ["Guilty pleasure"])
        self.assertEqual(self.client.get(url, {"tag": tag.id}).data["count"], 1)

    def test_other_users_tag_cannot_be_attached(self):
        tag = Tag.objects.create(owner=self.bob, name="Bob tag")
        self.login()
        self.assertEqual(self.add_entry([tag.id]).status_code, 400)
        self.assertFalse(LibraryEntry.objects.exists())
        entry_id = self.add_entry([]).data["id"]
        url = reverse("library-entry-detail", args=[entry_id])
        patched = self.client.patch(url, {"tags": [tag.id]}, format="json")
        self.assertEqual(patched.status_code, 400)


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

    def test_list_limit_is_checked_again_when_saving(self):
        # Another request saved a list after this one passed validation.
        from .. import serializers

        self.create_list("Zapisana w międzyczasie")
        with mock.patch.object(serializers, "MAX_LISTS_PER_USER", 1), \
                mock.patch.object(serializers, "over_list_limit", lambda user: False):
            response = self.client.post(self.url, {"name": "Jedna za dużo"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["name"], ["Możesz mieć najwyżej 1 list."])
        self.assertEqual(UserList.objects.filter(owner=self.alice).count(), 1)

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

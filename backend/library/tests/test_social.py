import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .. import social
from ..models import Credit, Friendship, LibraryEntry, Person, UserList, Work
from .base import BaseTests, make_friends

User = get_user_model()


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

    def test_sending_and_accepting_lock_both_users(self):
        # Locked before the counts are checked, so requests sent at the same time cannot go past
        # the friend and pending request limits (limits.py).
        self.login()
        with mock.patch("library.views.social.lock_users") as lock:
            self.assertEqual(self.invite().status_code, 201)
        lock.assert_called_once_with(self.alice, self.bob)
        self.login(self.bob)
        with mock.patch("library.views.social.lock_users") as lock:
            self.assertEqual(self.client.post(self.url("alice", "accept")).status_code, 200)
        lock.assert_called_once_with(self.bob, self.alice)

    def test_declining_needs_no_lock(self):
        Friendship.objects.create(requester=self.bob, addressee=self.alice)
        self.login()
        with mock.patch("library.views.social.lock_users") as lock:
            self.assertEqual(self.client.post(self.url("bob", "decline")).status_code, 200)
        lock.assert_not_called()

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

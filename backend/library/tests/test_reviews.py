from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from ..models import LibraryEntry, ReviewLike, Work
from .base import BaseTests

User = get_user_model()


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

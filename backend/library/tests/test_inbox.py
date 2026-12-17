from django.contrib.auth import get_user_model
from django.urls import reverse

from ..models import LibraryEntry, Recommendation, Work
from .base import BaseTests, make_friends

User = get_user_model()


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

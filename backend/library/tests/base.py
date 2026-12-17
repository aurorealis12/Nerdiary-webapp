"""Shared fixtures and helpers for the library tests."""

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from ..models import Friendship, Work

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


def make_friends(first, second):
    return Friendship.objects.create(
        requester=first, addressee=second, status=Friendship.Status.ACCEPTED, accepted_at=timezone.now()
    )

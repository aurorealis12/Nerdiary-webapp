"""The signed-in user's library entries, lists and tags."""

from django.db import transaction
from django.db.models import Count
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.permissions import IsAuthenticated

from ..limits import lock_users
from ..models import LibraryEntry, Tag, UserList
from ..serializers import (
    LibraryEntrySerializer,
    TagSerializer,
    UserListSerializer,
    list_limit_message,
    over_list_limit,
)
from .common import ENTRY_FILTERS, DefaultPagination, filter_entries


@extend_schema_view(list=extend_schema(parameters=ENTRY_FILTERS))
class LibraryEntryViewSet(viewsets.ModelViewSet):
    """The logged-in user's own library."""

    serializer_class = LibraryEntrySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LibraryEntry.objects.none()
        # Other users' entries are not found here, so they cannot be edited.
        queryset = LibraryEntry.objects.filter(user=self.request.user)
        return filter_entries(queryset, self.request.query_params)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class UserListViewSet(viewsets.ModelViewSet):
    """The logged-in user's own lists (sections of the library)."""

    serializer_class = UserListSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return UserList.objects.none()
        return (
            UserList.objects.filter(owner=self.request.user)
            .annotate(entry_count=Count("entries"))
            .order_by("name", "id")
        )

    def perform_create(self, serializer):
        user = self.request.user
        with transaction.atomic():
            # The limit was checked in the serializer; again here, under a lock (limits.py).
            lock_users(user)
            if over_list_limit(user):
                raise serializers.ValidationError({"name": [list_limit_message()]})
            serializer.save(owner=user)


class TagViewSet(viewsets.ModelViewSet):
    """The logged-in user's own tags."""

    serializer_class = TagSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Tag.objects.none()
        return Tag.objects.filter(owner=self.request.user).order_by("name", "id")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

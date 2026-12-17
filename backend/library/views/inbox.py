"""Recommendations sent between friends."""

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ..models import LibraryEntry, Recommendation
from ..serializers import (
    LibraryEntrySerializer,
    RecommendationSerializer,
    SentRecommendationSerializer,
)
from .common import DefaultPagination


@extend_schema_view(list=extend_schema(parameters=[OpenApiParameter("unread", bool)]))
class RecommendationViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """The list is the inbox. Only the recipient can read or delete a recommendation."""

    serializer_class = RecommendationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Recommendation.objects.none()
        queryset = (
            Recommendation.objects.filter(recipient=self.request.user)
            .select_related("sender", "recipient", "work")
            .prefetch_related("work__credits__person")
            .order_by("-created_at", "-id")
        )
        if self.action == "list" and self.request.query_params.get("unread") == "true":
            queryset = queryset.filter(read_at__isnull=True)
        return queryset

    def perform_create(self, serializer):
        serializer.save(sender=self.request.user)

    def _mark_as_read(self, recommendation):
        if recommendation.read_at is None:
            recommendation.read_at = timezone.now()
            recommendation.save(update_fields=["read_at"])

    @extend_schema(responses=SentRecommendationSerializer(many=True))
    @action(detail=False, serializer_class=SentRecommendationSerializer)
    def sent(self, request):
        queryset = (
            Recommendation.objects.filter(sender=request.user)
            .select_related("recipient", "work")
            .prefetch_related("work__credits__person")
            .order_by("-created_at", "-id")
        )
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @extend_schema(responses=inline_serializer("UnreadCount", {"count": serializers.IntegerField()}))
    @action(detail=False, url_path="unread-count", url_name="unread-count", pagination_class=None)
    def unread_count(self, request):
        return Response({"count": self.get_queryset().filter(read_at__isnull=True).count()})

    @extend_schema(request=None, responses=RecommendationSerializer)
    @action(detail=True, methods=["post"], url_path="read", url_name="read")
    def mark_read(self, request, pk=None):
        recommendation = self.get_object()
        self._mark_as_read(recommendation)
        return Response(self.get_serializer(recommendation).data)

    @extend_schema(request=None, responses={200: LibraryEntrySerializer, 201: LibraryEntrySerializer})
    @action(detail=True, methods=["post"], url_path="add-to-library", url_name="add-to-library")
    def add_to_library(self, request, pk=None):
        recommendation = self.get_object()
        work = recommendation.work
        if work.created_by_id not in (None, request.user.id):
            raise ValidationError({"work": "Nie można dodać tego dzieła do biblioteki."})
        # An existing entry is returned unchanged, so no duplicate is created.
        entry, created = LibraryEntry.objects.get_or_create(user=request.user, work=work)
        self._mark_as_read(recommendation)
        data = LibraryEntrySerializer(entry, context=self.get_serializer_context()).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

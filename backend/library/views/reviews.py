"""Likes on reviews."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import ReviewLike, visible_to
from .common import reviewed_entries


class ReviewLikeView(APIView):
    """POST likes a review, DELETE takes the like back. Both are safe to repeat."""

    permission_classes = [IsAuthenticated]

    def get_entry(self, request, pk):
        entry = get_object_or_404(visible_to(reviewed_entries(), request.user), pk=pk)
        if entry.user_id == request.user.id:
            raise PermissionDenied("Nie możesz polubić własnej recenzji.")
        return entry

    def answer(self, entry, liked):
        return Response({"like_count": entry.likes.count(), "liked": liked})

    @extend_schema(
        request=None,
        responses=inline_serializer(
            "ReviewLikeState", {"like_count": serializers.IntegerField(), "liked": serializers.BooleanField()}
        ),
    )
    def post(self, request, pk):
        entry = self.get_entry(request, pk)
        ReviewLike.objects.get_or_create(entry=entry, user=request.user)
        return self.answer(entry, True)

    @extend_schema(request=None, responses=inline_serializer(
        "ReviewLikeStateAfterDelete", {"like_count": serializers.IntegerField(), "liked": serializers.BooleanField()}
    ))
    def delete(self, request, pk):
        entry = self.get_entry(request, pk)
        ReviewLike.objects.filter(entry=entry, user=request.user).delete()
        return self.answer(entry, False)

"""Users, their public profiles, friendships and the friends feed."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Case, Count, F, Q, When
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import social
from ..limits import lock_users
from ..models import Friendship, LibraryEntry, UserList, visible_to
from ..serializers import (
    FeedItemSerializer,
    FriendRequestSerializer,
    FriendSerializer,
    LibraryEntrySerializer,
    ProfileSerializer,
    UserListSerializer,
    UserWithRelationSerializer,
)
from .common import ENTRY_FILTERS, DefaultPagination, filter_entries, shared_entries


@extend_schema(parameters=[OpenApiParameter("search", str)])
class UserListView(generics.ListAPIView):
    """User cards with your relation to each of them (`self` for your own card)."""

    serializer_class = UserWithRelationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        queryset = get_user_model().objects.filter(is_active=True).order_by("username")
        if search := self.request.query_params.get("search"):
            queryset = queryset.filter(username__icontains=search)
        return queryset

    def list(self, request, *args, **kwargs):
        page = self.paginate_queryset(self.get_queryset())
        context = self.get_serializer_context()
        # One query for the relations of the whole page.
        context["relations"] = social.relations_for(request.user, [user.id for user in page])
        serializer = self.get_serializer_class()(page, many=True, context=context)
        return self.get_paginated_response(serializer.data)


class UserProfileView(generics.RetrieveAPIView):
    """Public profile of any user: photo, join date, library statistics and recent entries."""

    serializer_class = ProfileSerializer
    permission_classes = [IsAuthenticated]
    lookup_field = "username"

    def get_queryset(self):
        return get_user_model().objects.filter(is_active=True)


@extend_schema(parameters=ENTRY_FILTERS)
class UserLibraryView(generics.ListAPIView):
    """Read-only view of any user's library."""

    serializer_class = LibraryEntrySerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LibraryEntry.objects.none()
        owner = get_object_or_404(
            get_user_model(), username=self.kwargs["username"], is_active=True
        )
        # Entries on a hidden list are not shown to other people, and neither such a list
        # nor the owner's tags can be used as a filter.
        queryset = visible_to(LibraryEntry.objects.filter(user=owner), self.request.user)
        return filter_entries(
            queryset, self.request.query_params, for_others=owner.id != self.request.user.id
        )


class UserPublicListsView(generics.ListAPIView):
    """The lists a user has not hidden. Your own full set is /api/lists/."""

    serializer_class = UserListSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return UserList.objects.none()
        owner = get_object_or_404(
            get_user_model(), username=self.kwargs["username"], is_active=True
        )
        return (
            UserList.objects.filter(owner=owner, is_public=True)
            .annotate(entry_count=Count("entries"))
            .order_by("name", "id")
        )


def active_user(username):
    return get_object_or_404(get_user_model(), username=username, is_active=True)


def with_active_sides(queryset):
    """Deactivated accounts disappear from friend lists, but their rows are kept."""
    return queryset.filter(requester__is_active=True, addressee__is_active=True).select_related(
        "requester", "addressee"
    )


@extend_schema(parameters=[OpenApiParameter("search", str, description="Part of a friend's username.")])
class FriendListView(generics.ListAPIView):
    """Your friends, by username."""

    serializer_class = FriendSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Friendship.objects.none()
        user = self.request.user
        queryset = with_active_sides(social.accepted(user)).annotate(
            friend_name=Case(
                When(requester=user, then=F("addressee__username")), default=F("requester__username")
            )
        )
        if search := self.request.query_params.get("search", "").strip():
            queryset = queryset.filter(friend_name__icontains=search)
        return queryset.order_by("friend_name", "id")


FRIEND_REQUEST_DIRECTIONS = ("incoming", "outgoing")


@extend_schema(parameters=[OpenApiParameter("direction", str, enum=FRIEND_REQUEST_DIRECTIONS)])
class FriendRequestListView(generics.ListAPIView):
    """Waiting friend requests: sent to you (`incoming`, the default) or by you (`outgoing`)."""

    serializer_class = FriendRequestSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Friendship.objects.none()
        direction = self.request.query_params.get("direction", "incoming")
        if direction not in FRIEND_REQUEST_DIRECTIONS:
            raise ValidationError({"direction": "Dozwolone wartości: incoming, outgoing."})
        side = "addressee" if direction == "incoming" else "requester"
        queryset = Friendship.objects.filter(status=Friendship.Status.PENDING, **{side: self.request.user})
        return with_active_sides(queryset).order_by("-created_at", "-id")


class FriendRequestCountView(APIView):
    """The number for the badge in the header: requests waiting for your answer."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=inline_serializer("FriendRequestCount", {"count": serializers.IntegerField()}))
    def get(self, request):
        queryset = Friendship.objects.filter(addressee=request.user, status=Friendship.Status.PENDING)
        return Response({"count": queryset.filter(requester__is_active=True).count()})


RELATION_RESPONSE = inline_serializer(
    "FriendshipRelation", {"relation": serializers.ChoiceField(choices=social.RELATIONS)}
)


def relation_response(relation, status_code=status.HTTP_200_OK):
    return Response({"relation": relation}, status=status_code)


class FriendshipView(APIView):
    """Your relation to one user. POST sends a friend request, DELETE removes a friend.

    Sending a request to someone who already invited you accepts their request.
    """

    permission_classes = [IsAuthenticated]

    def other_user(self, request, username):
        other = active_user(username)
        if other.id == request.user.id:
            raise ValidationError({"detail": "Nie możesz zaprosić do znajomych samego siebie."})
        return other

    @extend_schema(responses=RELATION_RESPONSE)
    def get(self, request, username):
        other = active_user(username)
        if other.id == request.user.id:
            return relation_response(social.SELF)
        return relation_response(social.relation_of(request.user, social.between(request.user, other)))

    @extend_schema(request=None, responses={200: RELATION_RESPONSE, 201: RELATION_RESPONSE})
    def post(self, request, username):
        me, other = request.user, self.other_user(request, username)
        with transaction.atomic():
            # Both friend counts and my pending requests are checked below.
            lock_users(me, other)
            existing = social.between(me, other)
            if existing is not None:
                relation = social.relation_of(me, existing)
                if relation == social.REQUEST_RECEIVED:
                    accept_request(existing)
                    return relation_response(social.FRIENDS)
                if relation == social.FRIENDS:
                    raise ValidationError({"detail": "Jesteście już znajomymi."})
                raise ValidationError({"detail": "Zaproszenie zostało już wysłane."})
            check_friend_limit(me, other)
            pending = Friendship.objects.filter(requester=me, status=Friendship.Status.PENDING)
            if pending.count() >= social.MAX_PENDING_REQUESTS:
                raise ValidationError({"detail": (
                    f"Masz już {social.MAX_PENDING_REQUESTS} oczekujących zaproszeń. "
                    "Poczekaj na odpowiedź albo anuluj część z nich."
                )})
            try:
                with transaction.atomic():
                    Friendship.objects.create(requester=me, addressee=other)
            except IntegrityError:
                # The other person sent a request at the same moment.
                raise ValidationError({"detail": "Zaproszenie już istnieje. Odśwież stronę."})
        return relation_response(social.REQUEST_SENT, status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=RELATION_RESPONSE)
    def delete(self, request, username):
        other = self.other_user(request, username)
        deleted, _ = social.accepted(request.user).filter(
            Q(requester=other) | Q(addressee=other)
        ).delete()
        if not deleted:
            raise NotFound("Ten użytkownik nie jest Twoim znajomym.")
        return relation_response(social.NONE)


def check_friend_limit(*users):
    for user in users:
        if social.friend_count(user) >= social.MAX_FRIENDS:
            raise ValidationError({"detail": (
                f"Ty lub ten użytkownik macie już {social.MAX_FRIENDS} znajomych."
            )})


def accept_request(friendship):
    """Needs a transaction in which both users are already locked (lock_users)."""
    check_friend_limit(friendship.requester, friendship.addressee)
    friendship.status = Friendship.Status.ACCEPTED
    friendship.accepted_at = timezone.now()
    friendship.save(update_fields=["status", "accepted_at"])


class FriendRequestActionView(APIView):
    """`accept` and `decline` a request someone sent you, `cancel` one you sent.

    Declining and cancelling delete the request, so it can be sent again later.
    """

    permission_classes = [IsAuthenticated]
    friend_action = None  # set in urls.py

    @extend_schema(request=None, responses=RELATION_RESPONSE)
    def post(self, request, username):
        other = active_user(username)
        incoming = self.friend_action in ("accept", "decline")
        sides = {"requester": other, "addressee": request.user} if incoming else {
            "requester": request.user, "addressee": other,
        }
        with transaction.atomic():
            if self.friend_action == "accept":
                # Before the request's row, in the same order as sending a request does.
                lock_users(request.user, other)
            friendship = (
                Friendship.objects.select_for_update()
                .filter(status=Friendship.Status.PENDING, **sides)
                .select_related("requester", "addressee")
                .first()
            )
            if friendship is None:
                raise NotFound(
                    "Nie masz zaproszenia od tego użytkownika." if incoming
                    else "Nie wysłano zaproszenia do tego użytkownika."
                )
            if self.friend_action == "accept":
                accept_request(friendship)
                return relation_response(social.FRIENDS)
            friendship.delete()
        return relation_response(social.NONE)


class FeedView(generics.ListAPIView):
    """What your friends did lately: added, finished, rated or reviewed a work. Newest first."""

    serializer_class = FeedItemSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return LibraryEntry.objects.none()
        return (
            shared_entries()
            .filter(user__in=social.friend_ids(self.request.user))
            .select_related("user", "work")
            .prefetch_related("work__credits__person")
            .order_by("-activity_at", "-id")
        )

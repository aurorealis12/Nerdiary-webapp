"""Views of the library API, split by area. library/urls.py imports them from here."""

from .franchises import FranchiseViewSet
from .inbox import RecommendationViewSet
from .library import LibraryEntryViewSet, TagViewSet, UserListViewSet
from .reviews import ReviewLikeView
from .social import (
    FeedView,
    FriendListView,
    FriendRequestActionView,
    FriendRequestCountView,
    FriendRequestListView,
    FriendshipView,
    UserLibraryView,
    UserListView,
    UserProfileView,
    UserPublicListsView,
)
from .works import GenreBrowseView, GenreListView, WorkViewSet

__all__ = [
    "FeedView",
    "FranchiseViewSet",
    "FriendListView",
    "FriendRequestActionView",
    "FriendRequestCountView",
    "FriendRequestListView",
    "FriendshipView",
    "GenreBrowseView",
    "GenreListView",
    "LibraryEntryViewSet",
    "RecommendationViewSet",
    "ReviewLikeView",
    "TagViewSet",
    "UserLibraryView",
    "UserListView",
    "UserListViewSet",
    "UserProfileView",
    "UserPublicListsView",
    "WorkViewSet",
]

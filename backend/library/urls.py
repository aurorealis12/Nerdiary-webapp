from django.urls import path
from rest_framework.routers import SimpleRouter

from . import external_views, views

router = SimpleRouter()
router.register("works", views.WorkViewSet, basename="work")
router.register("franchises", views.FranchiseViewSet, basename="franchise")
router.register("library", views.LibraryEntryViewSet, basename="library-entry")
router.register("tags", views.TagViewSet, basename="tag")
router.register("lists", views.UserListViewSet, basename="userlist")
router.register("recommendations", views.RecommendationViewSet, basename="recommendation")

urlpatterns = [
    path("genres/", views.GenreListView.as_view(), name="genre-list"),
    path("genres/browse/", views.GenreBrowseView.as_view(), name="genre-browse"),
    path("external/search/", external_views.ExternalSearchView.as_view(), name="external-search"),
    path("external/universe/", external_views.ExternalUniverseView.as_view(), name="external-universe"),
    path("external/popular/", external_views.ExternalPopularView.as_view(), name="external-popular"),
    path("external/import/", external_views.ExternalImportView.as_view(), name="external-import"),
    path("reviews/<int:pk>/like/", views.ReviewLikeView.as_view(), name="review-like"),
    path("feed/", views.FeedView.as_view(), name="feed"),
    path("friends/", views.FriendListView.as_view(), name="friend-list"),
    path("friends/requests/", views.FriendRequestListView.as_view(), name="friend-request-list"),
    path("friends/requests/count/", views.FriendRequestCountView.as_view(), name="friend-request-count"),
    path("users/", views.UserListView.as_view(), name="user-list"),
    path("users/<str:username>/", views.UserProfileView.as_view(), name="user-profile"),
    path("users/<str:username>/lists/", views.UserPublicListsView.as_view(), name="user-public-lists"),
    path("users/<str:username>/library/", views.UserLibraryView.as_view(), name="user-library"),
    path("users/<str:username>/friendship/", views.FriendshipView.as_view(), name="friendship"),
    *[
        path(
            f"users/<str:username>/friendship/{action}/",
            views.FriendRequestActionView.as_view(friend_action=action),
            name=f"friendship-{action}",
        )
        for action in ("accept", "decline", "cancel")
    ],
    *router.urls,
]

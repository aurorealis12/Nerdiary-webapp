from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("works", views.WorkViewSet, basename="work")
router.register("franchises", views.FranchiseViewSet, basename="franchise")
router.register("library", views.LibraryEntryViewSet, basename="library-entry")
router.register("tags", views.TagViewSet, basename="tag")
router.register("lists", views.UserListViewSet, basename="userlist")
router.register("recommendations", views.RecommendationViewSet, basename="recommendation")

urlpatterns = [
    path("genres/", views.GenreListView.as_view(), name="genre-list"),
    path("reviews/<int:pk>/like/", views.ReviewLikeView.as_view(), name="review-like"),
    path("users/", views.UserListView.as_view(), name="user-list"),
    path("users/<str:username>/", views.UserProfileView.as_view(), name="user-profile"),
    path("users/<str:username>/lists/", views.UserPublicListsView.as_view(), name="user-public-lists"),
    path("users/<str:username>/library/", views.UserLibraryView.as_view(), name="user-library"),
    *router.urls,
]

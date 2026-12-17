from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
import unicodedata

from django.contrib.postgres.lookups import Unaccent
from django.contrib.postgres.search import TrigramSimilarity, TrigramWordSimilarity
from django.db import IntegrityError, transaction
from django.db.models import Case, Count, Exists, F, OuterRef, Prefetch, Q, Subquery, When
from django.db.models.functions import Coalesce, Greatest
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework.views import APIView

from . import social
from .providers import genres as genre_names
from . import external
from . import recommendations
from .external_views import (
    ExternalDetailsSerializer,
    ExternalLiveThrottle,
    ExternalResultSerializer,
    live_details,
    result_data,
)
from .models import (
    Credit,
    Collection,
    CollectionEntry,
    Franchise,
    Friendship,
    Genre,
    LibraryEntry,
    Person,
    Recommendation,
    ReviewLike,
    Tag,
    UserList,
    Work,
    visible_to,
)
from .permissions import IsAuthorOrReadOnly
from .serializers import (
    CollectionSerializer,
    FranchiseSerializer,
    FeedItemSerializer,
    FranchiseSummarySerializer,
    FriendEntrySerializer,
    FriendRequestSerializer,
    FriendSerializer,
    GenreSerializer,
    LibraryEntrySerializer,
    ProfileSerializer,
    PublicUserSerializer,
    RecommendationSerializer,
    ReviewSerializer,
    SentRecommendationSerializer,
    TagSerializer,
    UserListSerializer,
    UserWithRelationSerializer,
    WorkSerializer,
    WorkSummarySerializer,
)


class DefaultPagination(PageNumberPagination):
    page_size = 20


def collections_with_works():
    """Collections with their works. Only catalogue works: users' own works stay private."""
    entries = CollectionEntry.objects.filter(work__created_by__isnull=True).select_related("work")
    entries = entries.prefetch_related("work__credits__person")
    return Collection.objects.prefetch_related(Prefetch("entries", queryset=entries)).order_by("name", "id")


def franchises_with_works():
    return Franchise.objects.prefetch_related(
        Prefetch("collections", queryset=collections_with_works())
    ).order_by("name", "id")


def reviewed_entries():
    """Library entries whose owner wrote a review. They are what other people can read."""
    return LibraryEntry.objects.filter(user__is_active=True).exclude(review="")


def shared_entries():
    """Entries that friends may see in the feed and on work pages.

    Only catalogue works (never users' own works), only active users, and nothing that
    the owner put on a hidden list.
    """
    entries = LibraryEntry.objects.filter(user__is_active=True, work__created_by__isnull=True)
    # Nobody's own entries are shown here, so no viewer may see hidden ones.
    return visible_to(entries, AnonymousUser())


def filter_entries(queryset, params, public_lists_only=False):
    if entry_status := params.get("status"):
        queryset = queryset.filter(status=entry_status)
    if tag := params.get("tag"):
        if not tag.isdecimal():
            raise ValidationError({"tag": "Oczekiwano identyfikatora tagu."})
        queryset = queryset.filter(tags__id=tag)
    if list_id := params.get("list"):
        if not list_id.isdecimal():
            raise ValidationError({"list": "Oczekiwano identyfikatora listy."})
        if public_lists_only:
            # One filter() call, so the same list must be public and have this id.
            queryset = queryset.filter(lists__id=list_id, lists__is_public=True)
        else:
            queryset = queryset.filter(lists__id=list_id)
    if ownership := params.get("ownership"):
        queryset = queryset.filter(ownership=ownership)
    if work_id := params.get("work"):
        if not work_id.isdecimal():
            raise ValidationError({"work": "Oczekiwano identyfikatora dzieła."})
        queryset = queryset.filter(work_id=work_id)
    if media_type := params.get("media_type"):
        queryset = queryset.filter(work__media_type=media_type)
    return (
        queryset.select_related("work")
        .prefetch_related("tags", "lists", "work__credits__person")
        .order_by("-added_at", "-id")
    )


ENTRY_FILTERS = [
    OpenApiParameter("status", str),
    OpenApiParameter("media_type", str),
    OpenApiParameter("tag", int),
    OpenApiParameter("list", int),
    OpenApiParameter("work", int),
    OpenApiParameter("ownership", str),
]


# Typo tolerant search starts at this length; shorter text is only matched literally.
FUZZY_SEARCH_MIN_LENGTH = 3
# pg_trgm word similarity (0-1) between the search text and a title that still counts as a match.
# 0.4 lets one swapped or missing letter through ("hobbti" -> "Hobbit") but not unrelated words.
FUZZY_SEARCH_THRESHOLD = 0.4
WORK_ORDERINGS = ("title", "new", "added", "popular")


# Letters that unicodedata does not split into a base letter and an accent.
EXTRA_PLAIN_LETTERS = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ß": "ss"})


def plain(text):
    """The text without accents ("Mötley Wiedźmin" -> "Motley Wiedzmin").

    Search compares it with `unaccent()` of the database values, so "mot" finds "Mötley Crüe"
    and "lodz" finds "Łódź". The database strips the accents of the stored text, and this
    strips them from what the user typed.
    """
    decomposed = unicodedata.normalize("NFKD", text.translate(EXTRA_PLAIN_LETTERS))
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def parse_year(params, name):
    value = params.get(name, "").strip()
    if not value:
        return None
    if not value.isdecimal() or len(value) > 4:
        raise ValidationError({name: "Podaj rok, na przykład 1999."})
    return int(value)


def parse_pages(params, name):
    value = params.get(name, "").strip()
    if not value:
        return None
    if not value.isdecimal() or len(value) > 5:
        raise ValidationError({name: "Podaj liczbę stron, na przykład 300."})
    return int(value)


def filter_works(queryset, params, user):
    """Applies the catalogue filters of the browse page and the header search.

    Returns the queryset and whether it has the `match` and `closeness` annotations
    (how well `search` matches a part of the title, and the whole title).
    """
    search = plain(" ".join(params.get("search", "").split()))
    ranked = False
    if search:
        # Every word must match the title or the name of someone credited on the work...
        literal = Q()
        for term in search.split()[:5]:
            literal &= (
                Q(title__unaccent__icontains=term)
                | Q(original_title__unaccent__icontains=term)
                | Q(credits__person__first_name__unaccent__icontains=term)
                | Q(credits__person__last_name__unaccent__icontains=term)
            )
        if len(search) >= FUZZY_SEARCH_MIN_LENGTH:
            # ...or the whole text must be close to a word sequence of the title (typos).
            queryset = queryset.annotate(
                match=Greatest(
                    TrigramWordSimilarity(search, Unaccent("title")),
                    TrigramWordSimilarity(search, Unaccent("original_title")),
                ),
                # Breaks ties: "Hobbit" before "A Hobbit Cookbook" when searching "hobbit".
                closeness=Greatest(
                    TrigramSimilarity(Unaccent("title"), search),
                    TrigramSimilarity(Unaccent("original_title"), search),
                ),
            )
            queryset = queryset.filter(literal | Q(match__gte=FUZZY_SEARCH_THRESHOLD))
            ranked = True
        else:
            queryset = queryset.filter(literal)

    if media_types := params.get("media_type"):
        media_types = [value for value in media_types.split(",") if value]
        if any(value not in Work.MediaType.values for value in media_types):
            raise ValidationError({"media_type": "Nieznany typ dzieła."})
        queryset = queryset.filter(media_type__in=media_types)

    if genres := params.getlist("genre"):
        if not all(genre.isdecimal() for genre in genres):
            raise ValidationError({"genre": "Oczekiwano identyfikatora gatunku."})
        # Like in a shop: any of the chosen genres.
        queryset = queryset.filter(genres__id__in=genres)

    year_from, year_to = parse_year(params, "year_from"), parse_year(params, "year_to")
    if year_from is not None:
        queryset = queryset.filter(release_date__year__gte=year_from)
    if year_to is not None:
        queryset = queryset.filter(release_date__year__lte=year_to)

    # Book length: only books whose page count is known (imported from Open Library or entered).
    pages_min, pages_max = parse_pages(params, "pages_min"), parse_pages(params, "pages_max")
    if pages_min is not None:
        queryset = queryset.filter(book__page_count__gte=pages_min)
    if pages_max is not None:
        queryset = queryset.filter(book__page_count__lte=pages_max)

    if creator := plain(" ".join(params.get("creator", "").split())):
        # All words must match the same person, so "Phil Herbert" finds nobody.
        people = Person.objects.all()
        for term in creator.split()[:5]:
            people = people.filter(
                Q(first_name__unaccent__icontains=term) | Q(last_name__unaccent__icontains=term)
            )
        queryset = queryset.filter(credits__person__in=people)

    if tag := params.get("tag"):
        if not tag.isdecimal():
            raise ValidationError({"tag": "Oczekiwano identyfikatora tagu."})
        # Tags are private, so only the works the user tagged in their own library.
        if not user.is_authenticated:
            return queryset.none(), ranked
        queryset = queryset.filter(library_entries__user=user, library_entries__tags__id=tag)

    return queryset, ranked


def order_works(queryset, ordering, ranked):
    if ordering and ordering not in WORK_ORDERINGS:
        raise ValidationError({"ordering": "Dozwolone sortowanie: title, new, added, popular."})
    if ordering == "new":
        return queryset.order_by(F("release_date").desc(nulls_last=True), "title", "id")
    if ordering == "added":
        # Works have no creation date; ids grow with each new work.
        return queryset.order_by("-id")
    if ordering == "popular":
        # A subquery, so the joins of the filters do not multiply the count.
        in_libraries = (
            LibraryEntry.objects.filter(work=OuterRef("pk"))
            .order_by()
            .values("work")
            .annotate(total=Count("id"))
            .values("total")
        )
        return queryset.annotate(popularity=Coalesce(Subquery(in_libraries), 0)).order_by(
            "-popularity", "title", "id"
        )
    if ranked and not ordering:
        return queryset.order_by("-match", "-closeness", "title", "id")
    return queryset.order_by("title", "id")


# The roles shown as a work's creators; "other works of" follows the first of them.
MAIN_CREATOR_ROLES = ("author", "director", "artist", "developer")
BY_CREATOR_LIMIT = 12


DEFAULT_SUGGESTIONS = 12
MAX_SUGGESTIONS = 30


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter("search", str, description="Title or creators; typos are tolerated from 3 characters."),
            OpenApiParameter("media_type", str, description="One type or several, comma separated."),
            OpenApiParameter("genre", int, many=True, description="Repeat for several genres (any of them)."),
            OpenApiParameter("year_from", int),
            OpenApiParameter("year_to", int),
            OpenApiParameter("pages_min", int, description="Books with at least this many pages (when known)."),
            OpenApiParameter("pages_max", int, description="Books with at most this many pages (when known)."),
            OpenApiParameter("creator", str, description="Name of an author, director, artist..."),
            OpenApiParameter("tag", int, description="Your own tag: works you tagged in your library."),
            OpenApiParameter("ordering", str, enum=WORK_ORDERINGS),
            OpenApiParameter("mine", bool, description="Only works added by you."),
        ]
    )
)
class WorkViewSet(viewsets.ModelViewSet):
    serializer_class = WorkSerializer
    permission_classes = [IsAuthenticatedOrReadOnly, IsAuthorOrReadOnly]
    pagination_class = DefaultPagination

    def get_queryset(self):
        user = self.request.user
        queryset = (
            Work.objects.select_related("created_by", "music")
            .prefetch_related("genres", "credits__person", "music__tracks")
            .order_by("title", "id")
        )
        # Own works are private: everybody sees the catalogue, only the author their own works.
        if user.is_authenticated:
            queryset = queryset.filter(Q(created_by__isnull=True) | Q(created_by=user))
        else:
            queryset = queryset.filter(created_by__isnull=True)
        if self.action != "list":
            return queryset

        params = self.request.query_params
        # The list is the shared catalogue, unless the user asks for their own works.
        if params.get("mine") == "true":
            queryset = queryset.filter(created_by_id=user.id) if user.is_authenticated else queryset.none()
        else:
            queryset = queryset.filter(created_by__isnull=True)
        queryset, ranked = filter_works(queryset, params, user)
        # Joins through credits, genres and libraries could repeat a work.
        return order_works(queryset.distinct(), params.get("ordering"), ranked)

    def perform_create(self, serializer):
        # Taken from the session, so API users cannot add works to the catalogue.
        serializer.save(created_by=self.request.user)

    @extend_schema(
        responses=inline_serializer(
            "WorkUniverse",
            {
                "franchises": FranchiseSerializer(many=True),
                "collections": CollectionSerializer(many=True),
            },
        )
    )
    @action(detail=True, url_path="universe", url_name="universe", permission_classes=[AllowAny])
    def universe(self, request, pk=None):
        """The universes and series that the work belongs to, with all of their works."""
        work = self.get_object()
        if work.created_by_id is not None:
            return Response({"franchises": [], "collections": []})
        context = self.get_serializer_context()
        franchises = franchises_with_works().filter(collections__works=work).distinct()
        # Series that are not a part of any franchise.
        alone = collections_with_works().filter(works=work, franchises__isnull=True).distinct()
        return Response({
            "franchises": FranchiseSerializer(franchises, many=True, context=context).data,
            "collections": CollectionSerializer(alone, many=True, context=context).data,
        })

    @extend_schema(responses=ExternalDetailsSerializer)
    @action(
        detail=True, url_path="external", url_name="external", permission_classes=[AllowAny],
        throttle_classes=[ExternalLiveThrottle],
    )
    def external(self, request, pk=None):
        """The description and cover of an imported work, fetched live from its source (short cache)."""
        work = self.get_object()
        if not work.external_source:
            raise NotFound("To dzieło nie pochodzi z zewnętrznego źródła.")
        stored_cover = request.build_absolute_uri(work.cover.url) if work.cover else work.cover_url
        return Response(live_details(work, stored_cover))

    @extend_schema(
        parameters=[
            OpenApiParameter("type", str, description="Only works of this media type."),
            OpenApiParameter("work", int, description="Suggestions for this work's page: works like it."),
            OpenApiParameter("limit", int, description=f"How many (1-{MAX_SUGGESTIONS}, default {DEFAULT_SUGGESTIONS})."),
        ],
        responses=inline_serializer(
            "WorkSuggestion",
            {
                "work": WorkSummarySerializer(),
                "score": serializers.FloatField(),
                "reason": serializers.ChoiceField(choices=["similar", "people", "also_liked", "popular", "new"]),
                "because": inline_serializer(
                    "SuggestionBecause", {"id": serializers.IntegerField(), "title": serializers.CharField()},
                    allow_null=True,
                ),
                "people": serializers.IntegerField(),
            },
            many=True,
        ),
    )
    @action(detail=False, url_path="suggested", url_name="suggested", permission_classes=[IsAuthenticated])
    def suggested(self, request):
        """Suggestions for you: works like the ones you liked and works liked by people with a similar taste.

        Works close to ones you rated low are left out. See library/recommendations.py for the measures.
        """
        media_type = request.query_params.get("type") or None
        if media_type and media_type not in Work.MediaType.values:
            raise ValidationError({"type": "Nieznany typ dzieła."})
        try:
            limit = int(request.query_params.get("limit", DEFAULT_SUGGESTIONS))
        except ValueError:
            limit = DEFAULT_SUGGESTIONS
        limit = max(1, min(limit, MAX_SUGGESTIONS))

        work_param = request.query_params.get("work", "")
        if work_param:
            if not work_param.isdecimal():
                raise ValidationError({"work": "Oczekiwano identyfikatora dzieła."})
            # Catalogue works and your own: other people's private works are not shown to you.
            seed = get_object_or_404(
                Work.objects.filter(Q(created_by__isnull=True) | Q(created_by=request.user)), pk=int(work_param)
            )
            suggestions = recommendations.like_work(request.user, seed, limit=limit)
        else:
            seed = None
            suggestions = recommendations.suggest(request.user, limit=limit, media_type=media_type)
        ids = [s.work_id for s in suggestions] + [s.because for s in suggestions if s.because]
        works = {
            work.id: work
            for work in Work.objects.filter(id__in=ids).prefetch_related(
                Prefetch("credits", queryset=Credit.objects.select_related("person").order_by("id"))
            )
        }
        data = []
        for s in suggestions:
            if s.new:
                reason = "new"
            elif s.popular:
                reason = "popular"
            elif s.because and s.content >= s.people:
                reason = "similar"
            else:
                reason = ("also_liked" if seed else "people") if s.people_count else "similar"
            because = works.get(s.because) if reason == "similar" else None
            data.append({
                "work": WorkSummarySerializer(works[s.work_id], context={"request": request}).data,
                "score": round(s.score, 3),
                "reason": reason,
                "because": {"id": because.id, "title": because.title} if because else None,
                "people": s.people_count,
            })
        return Response(data)

    @extend_schema(
        responses=inline_serializer(
            "WorkByCreator",
            {
                "creator": serializers.CharField(allow_null=True),
                "works": WorkSerializer(many=True),
                "external": ExternalResultSerializer(many=True),
                "unavailable": serializers.BooleanField(),
            },
        )
    )
    @action(
        detail=True, url_path="by-creator", url_name="by-creator", permission_classes=[AllowAny],
        throttle_classes=[ExternalLiveThrottle],
    )
    def by_creator(self, request, pk=None):
        """Other works of the work's main creator (author, director, band, studio).

        `works` from our catalogue (and your own works), `external` from the source of the media type
        (logged-in users only), without the works already in `works`.
        """
        work = self.get_object()
        credit = (
            work.credits.filter(role__in=MAIN_CREATOR_ROLES).select_related("person").order_by("id").first()
        )
        if credit is None:
            return Response({"creator": None, "works": [], "external": [], "unavailable": False})

        visible = Q(created_by__isnull=True)
        if request.user.is_authenticated:
            visible |= Q(created_by=request.user)
        works = list(
            self.get_queryset()
            .filter(visible, credits__person=credit.person, credits__role__in=MAIN_CREATOR_ROLES)
            .exclude(id=work.id)
            .distinct()
            .order_by(F("release_date").desc(nulls_last=True), "title")[:BY_CREATOR_LIMIT]
        )

        found, unavailable = [], False
        if request.user.is_authenticated:
            try:
                found = external.by_creator(work.media_type, str(credit.person))
            except external.Unavailable:
                unavailable = True
        # Not this work or one already listed, also when it was added by hand (same title, no source id).
        shown = {(w.external_source, w.external_id) for w in works} | {(work.external_source, work.external_id)}
        titles = {genre_names.normalize(w.title) for w in [work, *works]}
        found = [
            r for r in found
            if (r.source, r.external_id) not in shown and genre_names.normalize(r.title) not in titles
        ]
        return Response({
            "creator": str(credit.person),
            "works": WorkSerializer(works, many=True, context=self.get_serializer_context()).data,
            "external": result_data(found),
            "unavailable": unavailable,
        })

    @extend_schema(
        responses=inline_serializer(
            "WorkSeries",
            {
                "name": serializers.CharField(allow_null=True),
                "source": serializers.CharField(allow_null=True),
                "results": ExternalResultSerializer(many=True),
                "unavailable": serializers.BooleanField(),
            },
        )
    )
    @action(
        detail=True, url_path="series", url_name="series", permission_classes=[IsAuthenticated],
        throttle_classes=[ExternalLiveThrottle],
    )
    def series(self, request, pk=None):
        """The series of an imported work at its source (TMDB film collections, IGDB game series), in order.

        For works with no series in our catalogue: nobody has to put it together by hand.
        """
        work = self.get_object()
        empty = {"name": None, "source": None, "results": [], "unavailable": False}
        if not work.external_source:
            return Response(empty)
        try:
            found = external.series(work.external_source, work.external_id)
        except external.Unavailable:
            return Response({**empty, "unavailable": True})
        if not found or len(found[1]) < 2:
            return Response(empty)  # a "series" of this work alone says nothing
        name, works = found
        return Response({"name": name, "source": work.external_source, "results": result_data(works), "unavailable": False})

    @extend_schema(responses=FriendEntrySerializer(many=True))
    @action(detail=True, url_path="friends", url_name="friends", permission_classes=[IsAuthenticated])
    def friends(self, request, pk=None):
        """Your friends who have this work in their library, by username."""
        work = self.get_object()
        queryset = (
            shared_entries()
            .filter(work=work, user__in=social.friend_ids(request.user))
            .select_related("user")
            .order_by("user__username", "id")
        )
        page = self.paginate_queryset(queryset)
        serializer = FriendEntrySerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)

    @extend_schema(
        parameters=[OpenApiParameter("ordering", str, description="`popular` (default) or `new`")],
        responses=ReviewSerializer(many=True),
    )
    @action(detail=True, url_path="reviews", url_name="reviews", permission_classes=[IsAuthenticated])
    def reviews(self, request, pk=None):
        work = self.get_object()
        likes = ReviewLike.objects.filter(entry=OuterRef("pk"), user=request.user)
        queryset = (
            visible_to(reviewed_entries(), request.user)
            .filter(work=work)
            .select_related("user")
            .annotate(like_count=Count("likes"), liked=Exists(likes))
        )
        if request.query_params.get("ordering") == "new":
            queryset = queryset.order_by("-added_at", "-id")
        else:
            queryset = queryset.order_by("-like_count", "-added_at", "-id")
        page = self.paginate_queryset(queryset)
        serializer = ReviewSerializer(page, many=True, context=self.get_serializer_context())
        return self.get_paginated_response(serializer.data)


class GenreListView(generics.ListAPIView):
    queryset = Genre.objects.order_by("name")
    serializer_class = GenreSerializer
    permission_classes = [AllowAny]


class BrowseGenreSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    ids = serializers.ListField(child=serializers.IntegerField())


class GenreBrowseView(APIView):
    """The genres for the "Przeglądaj" filter, for the chosen media types.

    The genres each type's source knows (in Polish) and the genres of our catalogue works of those
    types. Names of one genre ("Adventure", "Przygodowy") are one entry, with every catalogue id.
    """

    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[OpenApiParameter("type", str, many=True, description="Media types; none: all")],
        responses=BrowseGenreSerializer(many=True),
    )
    def get(self, request):
        known = set(Work.MediaType.values)
        types = [t for t in request.query_params.getlist("type") if t in known] or list(known)
        entries = {}  # key -> {"name", "ids"}

        def add(name, genre_id=None, offered=False):
            key = genre_names.key(name)
            entry = entries.setdefault(key, {"key": key, "name": name, "ids": [], "offered": offered})
            if offered and not entry["offered"]:
                entry.update(name=name, offered=True)  # our Polish name wins
            if genre_id is not None and genre_id not in entry["ids"]:
                entry["ids"].append(genre_id)

        for media_type in types:
            for name in genre_names.BROWSE_GENRES.get(media_type, []):
                add(name, offered=True)
        used = Genre.objects.filter(works__media_type__in=types, works__created_by__isnull=True).distinct()
        for genre in used.order_by("name"):
            add(genre.name, genre.id)
        # Genres used elsewhere still filter the catalogue when their name matches an offered one.
        offered_keys = {key for key, entry in entries.items() if entry["offered"]}
        for genre in Genre.objects.exclude(id__in=used.values("id")):
            if genre_names.key(genre.name) in offered_keys:
                add(genre.name, genre.id)

        result = sorted(entries.values(), key=lambda entry: genre_names.normalize(entry["name"]))
        return Response(BrowseGenreSerializer(result, many=True).data)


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
        # Entries on a hidden list are not shown to other people, and such a list
        # cannot be used as a filter either.
        queryset = visible_to(LibraryEntry.objects.filter(user=owner), self.request.user)
        return filter_entries(
            queryset, self.request.query_params, public_lists_only=owner.id != self.request.user.id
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
        serializer.save(owner=self.request.user)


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


@extend_schema_view(list=extend_schema(parameters=[OpenApiParameter("search", str)]))
class FranchiseViewSet(viewsets.ReadOnlyModelViewSet):
    """Universes such as "Wiedźmin". The list is for the search, the detail has the whole tree."""

    permission_classes = [AllowAny]
    pagination_class = DefaultPagination

    def get_queryset(self):
        if self.action == "retrieve":
            return franchises_with_works()
        queryset = Franchise.objects.order_by("name", "id")
        for term in plain(self.request.query_params.get("search", "")).split()[:5]:
            queryset = queryset.filter(name__unaccent__icontains=term)
        return queryset

    def get_serializer_class(self):
        return FranchiseSerializer if self.action == "retrieve" else FranchiseSummarySerializer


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

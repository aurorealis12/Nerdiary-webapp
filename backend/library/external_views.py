"""Endpoints of the external catalogue ("Znajdź w internecie"). See EXTERNAL_SOURCES.md."""

from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from . import external
from .models import Work
from .providers import PROVIDERS, SOURCE_BY_TYPE, ExternalWork, NotFound
from .providers import genres as genre_names
from .providers.base import PopularFilters
from .serializers import WorkSerializer

MIN_QUERY = 3
MAX_QUERY = 100



class ExternalLiveThrottle(UserRateThrottle):
    """Per user, or per address for guests: each uncached view asks the source."""

    scope = "external_live"


UNAVAILABLE_MESSAGE = "Źródło {name} jest teraz niedostępne. Spróbuj później albo dodaj dzieło ręcznie."
IMPORT_LIMIT_MESSAGE = (
    "W ciągu doby można dodać z internetu {limit} nowych dzieł. Spróbuj później albo dodaj dzieło ręcznie."
)


class ExternalResultSerializer(serializers.Serializer):
    source = serializers.CharField()
    external_id = serializers.CharField()
    media_type = serializers.CharField()
    title = serializers.CharField()
    original_title = serializers.CharField()
    release_date = serializers.DateField(allow_null=True)
    creators = serializers.ListField(child=serializers.CharField())
    cover = serializers.CharField(source="cover_url")
    source_url = serializers.CharField()
    # Books from Open Library: the median page count of the editions, when known.
    pages = serializers.IntegerField(allow_null=True)
    # The catalogue work, when somebody has already added this one.
    work_id = serializers.IntegerField(allow_null=True)


def result_data(results: list[ExternalWork]) -> list[dict]:
    existing = {
        (source, external_id): work_id
        for source, external_id, work_id in Work.objects.filter(
            external_source__in={r.source for r in results},
            external_id__in=[r.external_id for r in results],
        ).values_list("external_source", "external_id", "id")
    } if results else {}
    for result in results:
        result.work_id = existing.get((result.source, result.external_id))
    return ExternalResultSerializer(results, many=True).data


class ExternalSearchView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "external_search"

    @extend_schema(
        parameters=[
            OpenApiParameter("q", str, required=True, description=f"At least {MIN_QUERY} letters"),
            OpenApiParameter(
                "type", str, required=True,
                description="book, movie, series, music, game, comic, or `all` (every source, a few results each)",
            ),
        ],
        responses=inline_serializer(
            "ExternalSearch",
            {
                "source": serializers.CharField(),
                "results": ExternalResultSerializer(many=True),
                "unavailable": serializers.ListField(child=serializers.CharField(), required=False),
            },
        ),
    )
    def get(self, request):
        query = " ".join(request.query_params.get("q", "").split())
        media_type = request.query_params.get("type", "")
        if media_type not in SOURCE_BY_TYPE and media_type != "all":
            return Response({"type": ["Wybierz rodzaj dzieła."]}, status=status.HTTP_400_BAD_REQUEST)
        if len(query) < MIN_QUERY:
            return Response(
                {"q": [f"Wpisz co najmniej {MIN_QUERY} znaki."]}, status=status.HTTP_400_BAD_REQUEST
            )
        query = query[:MAX_QUERY]
        if media_type == "all":
            results, unavailable = external.search_all(query)
            return Response({"source": "all", "results": result_data(results), "unavailable": unavailable})
        source = SOURCE_BY_TYPE[media_type]
        try:
            results = external.search(source, query, media_type)
        except external.Unavailable:
            return Response(
                {"detail": UNAVAILABLE_MESSAGE.format(name=PROVIDERS[source].name)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"source": source, "results": result_data(results)})


class ExternalUniverseView(APIView):
    """A universe found by name in the sources: the header search suggests it, its page shows it."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "external_search"

    @extend_schema(
        parameters=[OpenApiParameter("q", str, required=True, description=f"At least {MIN_QUERY} letters")],
        responses=inline_serializer(
            "ExternalUniverse",
            {
                "found": serializers.BooleanField(),
                "name": serializers.CharField(),
                "groups": inline_serializer(
                    "ExternalUniverseGroup",
                    {
                        "media_type": serializers.CharField(),
                        "name": serializers.CharField(),
                        "results": ExternalResultSerializer(many=True),
                    },
                    many=True,
                ),
                "unavailable": serializers.ListField(child=serializers.CharField()),
            },
        ),
    )
    def get(self, request):
        query = " ".join(request.query_params.get("q", "").split())
        if len(query) < MIN_QUERY:
            return Response({"q": [f"Wpisz co najmniej {MIN_QUERY} znaki."]}, status=status.HTTP_400_BAD_REQUEST)
        answer = external.universe(query[:MAX_QUERY])
        groups = [
            {"media_type": g["media_type"], "name": g["name"], "results": result_data(g["works"])}
            for g in answer["groups"]
        ]
        return Response({**answer, "groups": groups})


def _number(params, name: str, digits: int) -> int | None:
    value = params.get(name, "").strip()
    if not value:
        return None
    if not value.isdecimal() or len(value) > digits:
        raise ValidationError({name: "Podaj liczbę."})
    return int(value) or None


class ExternalPopularView(APIView):
    """The most popular works at the sources, for "Przeglądaj" before anything is typed."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "external_search"

    @extend_schema(
        parameters=[
            OpenApiParameter("type", str, many=True, description="movie, series, game, book; empty: all four"),
            OpenApiParameter("genre", str, many=True, description="Genre names (ours); any of them"),
            OpenApiParameter("year_from", int, description="Released in or after (books: default ten years ago)"),
            OpenApiParameter("year_to", int),
            OpenApiParameter("pages_min", int, description="Books only"),
            OpenApiParameter("pages_max", int, description="Books only"),
        ],
        responses=inline_serializer(
            "ExternalPopular",
            {
                "results": ExternalResultSerializer(many=True),
                "unavailable": serializers.ListField(child=serializers.CharField()),
            },
        ),
    )
    def get(self, request):
        media_types = [t for t in request.query_params.getlist("type") if t in SOURCE_BY_TYPE][:6]
        genre_keys = genre_names.wanted_keys(request.query_params.getlist("genre"))
        params = request.query_params
        filters = PopularFilters(
            year_from=_number(params, "year_from", 4),
            year_to=_number(params, "year_to", 4),
            pages_min=_number(params, "pages_min", 5),
            pages_max=_number(params, "pages_max", 5),
        )
        results, unavailable = external.popular_many(media_types, genre_keys, filters)
        return Response({"results": result_data(results), "unavailable": unavailable})


class ExternalImportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "external_import"

    @extend_schema(
        request=inline_serializer(
            "ExternalImport",
            {
                "source": serializers.ChoiceField(choices=Work.ExternalSource.choices),
                "external_id": serializers.CharField(),
                "media_type": serializers.CharField(required=False),
            },
        ),
        responses={200: WorkSerializer, 201: WorkSerializer},
    )
    def post(self, request):
        source = request.data.get("source")
        external_id = request.data.get("external_id")
        media_type = request.data.get("media_type") or ""
        if source not in PROVIDERS:
            return Response({"source": ["Nieznane źródło."]}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(external_id, str) or not isinstance(media_type, str):
            return Response({"external_id": ["Nieprawidłowy identyfikator."]}, status=status.HTTP_400_BAD_REQUEST)
        try:
            work, created = external.import_work(source, external_id.strip(), media_type, user=request.user)
        except external.ImportLimitReached as error:
            return Response(
                {
                    "detail": IMPORT_LIMIT_MESSAGE.format(limit=error.limit),
                    "code": "import_limit",
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        except NotFound:
            return Response({"detail": "Nie znaleziono tego dzieła w źródle."}, status=status.HTTP_404_NOT_FOUND)
        except external.Unavailable:
            return Response(
                {"detail": UNAVAILABLE_MESSAGE.format(name=PROVIDERS[source].name)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        work = (
            Work.objects.select_related("created_by", "music")
            .prefetch_related("genres", "credits__person", "music__tracks")
            .get(pk=work.pk)
        )
        data = WorkSerializer(work, context={"request": request}).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ExternalDetailsSerializer(serializers.Serializer):
    source = serializers.CharField()
    external_id = serializers.CharField()
    # False when the source is off or did not answer: the page then shows the stored basics.
    available = serializers.BooleanField()
    description = serializers.CharField(allow_blank=True)
    cover = serializers.CharField(allow_blank=True)
    source_url = serializers.CharField(allow_blank=True)


def live_details(work: Work, stored_cover: str) -> dict:
    data = {
        "source": work.external_source,
        "external_id": work.external_id,
        "available": False,
        "description": "",
        "cover": stored_cover,
        "source_url": "",
    }
    try:
        live = external.fetch(work.external_source, work.external_id)
    except (NotFound, external.Unavailable):
        return data
    data.update(
        available=True,
        description=live.description,
        cover=stored_cover if work.cover else (live.cover_url or stored_cover),
        source_url=live.source_url,
    )
    return data

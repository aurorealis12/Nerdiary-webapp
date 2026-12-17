"""Franchises and their collections."""

from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import AllowAny

from ..models import Franchise
from ..serializers import FranchiseSerializer, FranchiseSummarySerializer
from .common import DefaultPagination, franchises_with_works, plain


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

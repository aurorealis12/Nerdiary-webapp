"""Pagination and querysets shared by several areas of the library API."""

import unicodedata

from django.contrib.auth.models import AnonymousUser
from django.db.models import Prefetch
from drf_spectacular.utils import OpenApiParameter
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination

from ..models import Collection, CollectionEntry, Franchise, LibraryEntry, visible_to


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


def filter_entries(queryset, params, for_others=False):
    """`for_others`: the entries are someone else's, so their tags are private and only
    their public lists can be used as a filter."""
    if entry_status := params.get("status"):
        queryset = queryset.filter(status=entry_status)
    if tag := params.get("tag"):
        if not tag.isdecimal():
            raise ValidationError({"tag": "Oczekiwano identyfikatora tagu."})
        # Another user's tags give no results, so their tagging cannot be probed by id.
        queryset = queryset.none() if for_others else queryset.filter(tags__id=tag)
    if list_id := params.get("list"):
        if not list_id.isdecimal():
            raise ValidationError({"list": "Oczekiwano identyfikatora listy."})
        if for_others:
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

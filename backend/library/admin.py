from django.contrib import admin

from . import models

class TrackInline(admin.TabularInline):
    model = models.Track
    extra = 1


@admin.register(models.MusicDetails)
class MusicDetailsAdmin(admin.ModelAdmin):
    inlines = [TrackInline]


class CollectionEntryInline(admin.TabularInline):
    model = models.CollectionEntry
    extra = 1
    raw_id_fields = ["work"]


@admin.register(models.Collection)
class CollectionAdmin(admin.ModelAdmin):
    """A series (books of one cycle, the games, the TV show) with its works in order."""

    list_display = ["name", "kind"]
    search_fields = ["name"]
    filter_horizontal = ["franchises"]
    inlines = [CollectionEntryInline]


@admin.register(models.Franchise)
class FranchiseAdmin(admin.ModelAdmin):
    search_fields = ["name"]


admin.site.register([
    models.BookDetails,
    models.CollectionEntry,
    models.Credit,
    models.Episode,
    models.GameDetails,
    models.Genre,
    models.LibraryEntry,
    models.MovieDetails,
    models.Person,
    models.Platform,
    models.Recommendation,
    models.Season,
    models.SeriesDetails,
    models.Tag,
    models.UserList,
    models.Work,
])


@admin.register(models.Friendship)
class FriendshipAdmin(admin.ModelAdmin):
    list_display = ["requester", "addressee", "status", "created_at", "accepted_at"]
    list_filter = ["status"]
    search_fields = ["requester__username", "addressee__username"]
    raw_id_fields = ["requester", "addressee"]

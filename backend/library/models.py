from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Greatest, Least, Upper
from django.utils import timezone

from core.uploads import random_name


class Genre(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name


class Platform(models.Model):
    name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.name


class Person(models.Model):
    first_name = models.CharField(max_length=255, blank=True)
    last_name = models.CharField(max_length=255, blank=True)
    country = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.first_name} {self.last_name}".strip()


def cover_upload_path(instance, filename):
    # A random name: the uploaded file name is neither kept nor shown to anyone (core/uploads.py).
    return random_name("covers", filename)


class Work(models.Model):
    class MediaType(models.TextChoices):
        BOOK = "book", "Book"
        MOVIE = "movie", "Movie"
        SERIES = "series", "TV series"
        MUSIC = "music", "Music"
        GAME = "game", "Game"
        COMIC = "comic", "Comic"

    title = models.CharField(max_length=255)
    original_title = models.CharField(max_length=255, blank=True)
    media_type = models.CharField(max_length=10, choices=MediaType)
    release_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)
    tagline = models.CharField(max_length=255, blank=True)
    # Optional: the frontend must show a placeholder when there is no cover.
    cover = models.ImageField(upload_to=cover_upload_path, blank=True)
    # A link to a cover kept elsewhere (the Cover Art Archive), set by `import_albums`.
    # Used when there is no uploaded cover; nothing is copied to our disk.
    cover_url = models.URLField(max_length=300, blank=True, editable=False)
    # Empty for catalogue works, set for works added by a user.
    # User works are private: only the author sees them and can add them to a library.
    # CASCADE: SET_NULL would turn them into catalogue works when the author is deleted.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.CASCADE, related_name="created_works",
    )
    genres = models.ManyToManyField(Genre, blank=True, related_name="works")
    people = models.ManyToManyField(Person, through="Credit", related_name="works")

    class ExternalSource(models.TextChoices):
        TMDB = "tmdb", "TMDB"
        IGDB = "igdb", "IGDB"
        OPENLIBRARY = "openlibrary", "Open Library"
        MUSICBRAINZ = "musicbrainz", "MusicBrainz"

    # Where a catalogue work was imported from (empty for works added by hand). The description and
    # the cover link are fetched live from the source, see EXTERNAL_SOURCES.md.
    external_source = models.CharField(max_length=12, choices=ExternalSource, blank=True, editable=False)
    external_id = models.CharField(max_length=64, blank=True, editable=False)
    # Who added an imported work to the catalogue, and when: the daily import limit counts these.
    # Never shown in the API. SET_NULL: the work stays in the catalogue when the user is deleted.
    imported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
        on_delete=models.SET_NULL, related_name="imported_works",
    )
    imported_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        # Trigram indexes (pg_trgm) for `title__icontains`, which Django turns into UPPER(title) LIKE ...
        indexes = [
            GinIndex(OpClass(Upper("title"), name="gin_trgm_ops"), name="work_title_trgm"),
            GinIndex(OpClass(Upper("original_title"), name="gin_trgm_ops"), name="work_original_title_trgm"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["external_source", "external_id"],
                condition=~Q(external_source=""),
                name="unique_external_work",
            ),
            models.CheckConstraint(
                condition=Q(external_source="", external_id="") | (~Q(external_source="") & ~Q(external_id="")),
                name="external_source_with_id",
            ),
        ]

    def __str__(self):
        return self.title


class Credit(models.Model):
    class Role(models.TextChoices):
        AUTHOR = "author", "Author"
        DIRECTOR = "director", "Director"
        ACTOR = "actor", "Actor"
        ARTIST = "artist", "Artist"
        COMPOSER = "composer", "Composer"
        DEVELOPER = "developer", "Developer"
        OTHER = "other", "Other"

    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="credits")
    person = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="credits")
    role = models.CharField(max_length=10, choices=Role)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["work", "person", "role"], name="unique_credit"),
        ]


class MovieDetails(models.Model):
    work = models.OneToOneField(Work, on_delete=models.CASCADE, primary_key=True, related_name="movie")
    duration_minutes = models.PositiveIntegerField(null=True, blank=True)


class BookDetails(models.Model):
    work = models.OneToOneField(Work, on_delete=models.CASCADE, primary_key=True, related_name="book")
    page_count = models.PositiveIntegerField(null=True, blank=True)
    isbn = models.CharField(max_length=255, blank=True)
    volume_number = models.PositiveIntegerField(null=True, blank=True)


class GameDetails(models.Model):
    work = models.OneToOneField(Work, on_delete=models.CASCADE, primary_key=True, related_name="game")
    platforms = models.ManyToManyField(Platform, blank=True, related_name="games")


class MusicDetails(models.Model):
    """An album, EP or single. The artists are Credit rows with the artist role."""

    class Kind(models.TextChoices):
        ALBUM = "album", "Album"
        EP = "ep", "EP"
        SINGLE = "single", "Single"
        COMPILATION = "compilation", "Compilation"
        SOUNDTRACK = "soundtrack", "Soundtrack"
        LIVE = "live", "Live album"

    work = models.OneToOneField(Work, on_delete=models.CASCADE, primary_key=True, related_name="music")
    kind = models.CharField(max_length=12, choices=Kind, default=Kind.ALBUM)
    label = models.CharField(max_length=255, blank=True)
    # MusicBrainz id of the release group, set by `import_albums`. It stops the same album from being added twice.
    musicbrainz_id = models.UUIDField(null=True, blank=True, unique=True, editable=False)

    class Meta:
        verbose_name_plural = "music details"

    def __str__(self):
        return f"{self.work} ({self.get_kind_display()})"


class Track(models.Model):
    music = models.ForeignKey(MusicDetails, on_delete=models.CASCADE, related_name="tracks")
    # A double album continues the numbering (1-20), so one number per track is enough.
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=255)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["music", "number"], name="unique_track_number"),
        ]

    def __str__(self):
        return f"{self.number}. {self.title}"


class SeriesDetails(models.Model):
    work = models.OneToOneField(Work, on_delete=models.CASCADE, primary_key=True, related_name="series")
    season_count = models.PositiveIntegerField(null=True, blank=True)


class Season(models.Model):
    series = models.ForeignKey(SeriesDetails, on_delete=models.CASCADE, related_name="seasons")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["series", "number"], name="unique_season_number"),
        ]


class Episode(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name="episodes")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["season", "number"], name="unique_episode_number"),
        ]


class Franchise(models.Model):
    name = models.CharField(max_length=255)

    def __str__(self):
        return self.name


class Collection(models.Model):
    """The `seria` table. Named to avoid confusion with TV series."""

    name = models.CharField(max_length=255)
    kind = models.CharField(max_length=255, blank=True)
    franchises = models.ManyToManyField(Franchise, blank=True, related_name="collections")
    works = models.ManyToManyField(Work, through="CollectionEntry", related_name="collections")

    def __str__(self):
        return self.name


class CollectionEntry(models.Model):
    collection = models.ForeignKey(Collection, on_delete=models.CASCADE, related_name="entries")
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="collection_entries")
    position = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["collection", "work"], name="unique_collection_work"),
        ]


class Tag(models.Model):
    """A user's own tag. Predefined catalogue tags are stored as genres."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tags")
    name = models.CharField(max_length=50)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_tag_per_owner"),
        ]

    def __str__(self):
        return self.name


class UserList(models.Model):
    """A section of a user's library, such as "Favourites" or "2023". An entry can be in several."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lists")
    name = models.CharField(max_length=50)
    # Hidden lists are visible only to their owner, and so are their entries' list names.
    is_public = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_list_per_owner"),
        ]

    def __str__(self):
        return self.name


class LibraryEntry(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Planned"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        DROPPED = "dropped", "Dropped"

    class Ownership(models.TextChoices):
        OWNED = "owned", "Owned"
        BORROWED = "borrowed", "Borrowed"
        WISHLIST = "wishlist", "Wishlist"
        SUBSCRIPTION = "subscription", "Subscription"

    class Activity(models.TextChoices):
        """The last thing worth telling friends about, shown in their feed."""

        ADDED = "added", "Added"
        FINISHED = "finished", "Finished"
        RATED = "rated", "Rated"
        REVIEWED = "reviewed", "Reviewed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="library_entries")
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="library_entries")
    status = models.CharField(max_length=15, choices=Status, default=Status.PLANNED)
    # Separate from the progress status. Empty when the user did not say.
    ownership = models.CharField(max_length=12, choices=Ownership, blank=True)
    rating = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    # Percentage, 0 means not started.
    progress = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(100)])
    review = models.TextField(blank=True)
    # The API must only allow tags owned by the entry's user.
    tags = models.ManyToManyField(Tag, blank=True, related_name="library_entries")
    # Same rule: only lists owned by the entry's user.
    lists = models.ManyToManyField(UserList, blank=True, related_name="entries")
    added_at = models.DateTimeField(auto_now_add=True)
    # Set by the API when the entry is added, finished, rated or reviewed; other edits keep them.
    activity = models.CharField(max_length=10, choices=Activity, default=Activity.ADDED, editable=False)
    activity_at = models.DateTimeField(default=timezone.now, editable=False)
    started_on = models.DateField(null=True, blank=True)
    finished_on = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "work"], name="unique_user_work"),
            models.CheckConstraint(
                condition=Q(rating__isnull=True) | Q(rating__gte=1, rating__lte=5),
                name="rating_between_1_and_5",
            ),
            models.CheckConstraint(condition=Q(progress__lte=100), name="progress_max_100"),
        ]
        indexes = [models.Index(fields=["user", "-activity_at"], name="entry_user_activity")]

    @classmethod
    def sync_status_and_progress(cls, status, progress, old_status=None, old_progress=0):
        """Keeps "finished" and 100% progress together; returns the (status, progress) to save.

        Whatever changed in this edit decides: finishing sets 100%, reaching 100% finishes,
        lowering the progress of a finished work makes it current again, and leaving
        "finished" without a new progress starts it from 0%. Old values None mean a new entry.
        """
        status_changed = status != old_status
        progress_changed = progress != old_progress
        if status_changed and status == cls.Status.COMPLETED:
            return status, 100
        if progress_changed and progress == 100:
            return cls.Status.COMPLETED, progress
        if progress_changed and status == old_status == cls.Status.COMPLETED:
            return cls.Status.IN_PROGRESS, progress
        if status_changed and old_status == cls.Status.COMPLETED and progress == 100:
            return status, 0
        return status, progress

    def note_activity(self, before=None):
        """Updates `activity` after a change. `before` is (status, rating, review) as they were, None for a new entry."""
        old_status, old_rating, old_review = before or (None, None, "")
        if self.review and self.review != old_review:
            activity = self.Activity.REVIEWED
        elif self.rating and self.rating != old_rating:
            activity = self.Activity.RATED
        elif self.status == self.Status.COMPLETED and old_status != self.Status.COMPLETED:
            activity = self.Activity.FINISHED
        elif before is None:
            activity = self.Activity.ADDED
        else:
            return False
        self.activity = activity
        self.activity_at = timezone.now()
        return True

    def clean(self):
        # Runs in forms and the admin, not on save(). The API must enforce it too.
        super().clean()
        if self.user_id is None or self.work_id is None:
            return
        if self.work.created_by_id not in (None, self.user_id):
            raise ValidationError("Nie możesz dodać do swojej biblioteki cudzego własnego dzieła.")


def visible_to(entries, viewer):
    """Library entries as `viewer` may see them: other people never see what is on a hidden list,
    nor the owner's own works (works they added by hand are private).

    An entry on a hidden list is hidden even when it is also on a public one.
    """
    on_hidden_list = UserList.objects.filter(entries=models.OuterRef("pk"), is_public=False)
    return entries.filter(
        Q(user_id=viewer.id) | (Q(work__created_by__isnull=True) & ~models.Exists(on_hidden_list))
    )


class Recommendation(models.Model):
    """Stays in the recipient's inbox until explicitly deleted."""

    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_recommendations")
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_recommendations"
    )
    work = models.ForeignKey(Work, on_delete=models.CASCADE, related_name="recommendations")
    message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=~Q(sender=models.F("recipient")), name="no_self_recommendation"),
        ]

    def clean(self):
        # Runs in forms and the admin, not on save(). The API must enforce it too.
        super().clean()
        if self.work_id and self.work.created_by_id is not None:
            raise ValidationError({"work": "Polecać można tylko dzieła z katalogu."})


class ReviewLike(models.Model):
    """A "like" under the review that is written in a library entry."""

    entry = models.ForeignKey(LibraryEntry, on_delete=models.CASCADE, related_name="likes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["entry", "user"], name="unique_like_per_review"),
        ]


class Friendship(models.Model):
    """A friend request, and once accepted, a friendship. One row per pair, whatever the direction.

    Declining or cancelling a request, and removing a friend, delete the row.
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"

    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_friend_requests"
    )
    addressee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_friend_requests"
    )
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=~Q(requester=models.F("addressee")), name="no_self_friendship"),
            # (alice, bob) and (bob, alice) are the same pair, so the second one is refused by the database.
            models.UniqueConstraint(
                Least("requester", "addressee"), Greatest("requester", "addressee"),
                name="unique_friendship_pair",
            ),
        ]

    def __str__(self):
        return f"{self.requester} -> {self.addressee} ({self.status})"

import re

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Count
from rest_framework import serializers

from core.uploads import name_by_format

from . import social
from .models import (
    Collection,
    Credit,
    Franchise,
    Friendship,
    Genre,
    LibraryEntry,
    MusicDetails,
    Person,
    Recommendation,
    Tag,
    Track,
    UserList,
    Work,
    visible_to,
)

MAX_COVER_SIZE = 5 * 1024 * 1024
MAX_OWN_WORKS = 200
MAX_CREATORS = 5


def check_own_work_limit(user):
    # Checked again under a lock when saving (WorkViewSet.perform_create, limits.py).
    if Work.objects.filter(created_by=user).count() >= MAX_OWN_WORKS:
        raise serializers.ValidationError(
            {"non_field_errors": [f"Możesz dodać maksymalnie {MAX_OWN_WORKS} własnych dzieł."]}
        )

# The role given to the creators named by the person who adds a work.
CREATOR_ROLE_BY_TYPE = {
    Work.MediaType.BOOK: Credit.Role.AUTHOR,
    Work.MediaType.COMIC: Credit.Role.AUTHOR,
    Work.MediaType.MOVIE: Credit.Role.DIRECTOR,
    Work.MediaType.SERIES: Credit.Role.DIRECTOR,
    Work.MediaType.MUSIC: Credit.Role.ARTIST,
    Work.MediaType.GAME: Credit.Role.DEVELOPER,
}


class GenreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Genre
        fields = ["id", "name"]


class PublicUserSerializer(serializers.ModelSerializer):
    """What other users may see. Never add the email here."""

    class Meta:
        model = get_user_model()
        fields = ["id", "username", "avatar"]


class UserWithRelationSerializer(PublicUserSerializer):
    """A user card with the logged-in user's relation to them.

    The view puts `{user id: relation}` in the context as `relations`, made with one query.
    """

    relation = serializers.SerializerMethodField()

    class Meta(PublicUserSerializer.Meta):
        fields = [*PublicUserSerializer.Meta.fields, "relation"]

    def get_relation(self, user) -> str:
        return self.context.get("relations", {}).get(user.id, social.NONE)


class OtherSideMixin:
    """For a friendship seen by the logged-in user: the person on the other side."""

    def get_user(self, friendship) -> dict:
        me = self.context["request"].user
        other = friendship.addressee if friendship.requester_id == me.id else friendship.requester
        return PublicUserSerializer(other, context=self.context).data


class FriendSerializer(OtherSideMixin, serializers.ModelSerializer):
    user = serializers.SerializerMethodField()
    since = serializers.DateTimeField(source="accepted_at", read_only=True)

    class Meta:
        model = Friendship
        fields = ["user", "since"]


class FriendRequestSerializer(OtherSideMixin, serializers.ModelSerializer):
    user = serializers.SerializerMethodField()

    class Meta:
        model = Friendship
        fields = ["user", "created_at"]


class CreditSerializer(serializers.ModelSerializer):
    name = serializers.StringRelatedField(source="person")

    class Meta:
        model = Credit
        fields = ["name", "role"]


class TrackSerializer(serializers.ModelSerializer):
    class Meta:
        model = Track
        fields = ["number", "title", "duration_seconds"]


class MusicDetailsSerializer(serializers.ModelSerializer):
    tracks = TrackSerializer(many=True, read_only=True)
    track_count = serializers.SerializerMethodField()
    duration_seconds = serializers.SerializerMethodField()

    class Meta:
        model = MusicDetails
        fields = ["kind", "label", "track_count", "duration_seconds", "tracks"]

    def get_track_count(self, obj):
        return len(obj.tracks.all())  # uses the prefetched tracks

    def get_duration_seconds(self, obj):
        # Total of the tracks that have a length; null when none has.
        lengths = [track.duration_seconds for track in obj.tracks.all() if track.duration_seconds]
        return sum(lengths) if lengths else None


class CoverLinkMixin:
    """`cover` is the uploaded file, or else the link saved by the import (Cover Art Archive)."""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if not data.get("cover") and instance.cover_url:
            data["cover"] = instance.cover_url
        return data


class WorkSerializer(CoverLinkMixin, serializers.ModelSerializer):
    created_by = serializers.SlugRelatedField(slug_field="username", read_only=True)
    genres = serializers.PrimaryKeyRelatedField(many=True, required=False, queryset=Genre.objects.all())
    genre_names = serializers.StringRelatedField(source="genres", many=True, read_only=True)
    credits = CreditSerializer(many=True, read_only=True)
    # Only for music; null for other works. Added in the admin for now.
    music = MusicDetailsSerializer(read_only=True)
    # Names of the authors, directors, artists or developers, for the works users add.
    # They are turned into `credits`, so this field is never returned.
    creators = serializers.ListField(
        child=serializers.CharField(max_length=100, allow_blank=True),
        write_only=True, required=False, max_length=MAX_CREATORS,
    )

    class Meta:
        model = Work
        fields = [
            "id", "title", "original_title", "media_type", "release_date", "description",
            "tagline", "cover", "genres", "genre_names", "credits", "music", "creators", "created_by",
            "external_source", "external_id",
        ]

    def validate_cover(self, value):
        if value and value.size > MAX_COVER_SIZE:
            raise serializers.ValidationError("Okładka nie może być większa niż 5 MB.")
        if value:
            name_by_format(value)  # the extension comes from the format, not from the file's name
        return value

    def validate_creators(self, value):
        names = []
        for name in value:
            name = " ".join(name.split())
            if name and name.lower() not in [existing.lower() for existing in names]:
                names.append(name)
        return names

    def validate(self, attrs):
        request = self.context.get("request")
        if self.instance is None and request and request.user.is_authenticated:
            check_own_work_limit(request.user)
        return attrs

    def _set_creators(self, work, names):
        # Only works added by users can be changed through the API, and their credits are
        # exactly these names, so the old ones are replaced.
        work.credits.all().delete()
        role = CREATOR_ROLE_BY_TYPE[work.media_type]
        for name in names:
            *first, last = name.split()
            first_name = " ".join(first)
            person = Person.objects.filter(
                first_name__iexact=first_name, last_name__iexact=last
            ).order_by("id").first() or Person.objects.create(first_name=first_name, last_name=last)
            Credit.objects.get_or_create(work=work, person=person, role=role)

    def create(self, validated_data):
        creators = validated_data.pop("creators", [])
        with transaction.atomic():
            work = super().create(validated_data)
            self._set_creators(work, creators)
        return work

    def update(self, instance, validated_data):
        creators = validated_data.pop("creators", None)
        old_cover = instance.cover.name if instance.cover else ""
        with transaction.atomic():
            work = super().update(instance, validated_data)
            if creators is not None:
                self._set_creators(work, creators)
            elif "media_type" in validated_data:
                # A book that became a movie: its creator is now a director.
                work.credits.update(role=CREATOR_ROLE_BY_TYPE[work.media_type])
        if old_cover and old_cover != (work.cover.name if work.cover else ""):
            # The replaced or removed file would otherwise stay on disk, still served at its address.
            work.cover.storage.delete(old_cover)
        return work


CREATOR_ROLES = (Credit.Role.AUTHOR, Credit.Role.DIRECTOR, Credit.Role.ARTIST, Credit.Role.DEVELOPER)


class WorkSummarySerializer(CoverLinkMixin, serializers.ModelSerializer):
    creators = serializers.SerializerMethodField()

    class Meta:
        model = Work
        fields = ["id", "title", "media_type", "cover", "release_date", "creators"]

    def get_creators(self, work) -> list[str]:
        # The names shown under a title: authors, directors, artists and developers.
        # Querysets that embed this serializer prefetch credits__person.
        names = []
        for credit in work.credits.all():
            name = str(credit.person)
            if credit.role in CREATOR_ROLES and name not in names:
                names.append(name)
        return names[:3]


def position_key(position):
    """Natural order of "2", "10", "3.5", "Prequel": numbers first, then the text."""
    match = re.match(r"\d+(\.\d+)?", position.strip())
    return (0, float(match.group()), position) if match else (1, 0.0, position.lower())


class CollectionSerializer(serializers.ModelSerializer):
    """A series with its works in order. The view prefetches `entries` with the works."""

    entries = serializers.SerializerMethodField()

    class Meta:
        model = Collection
        fields = ["id", "name", "kind", "entries"]

    def get_entries(self, collection):
        entries = sorted(collection.entries.all(), key=lambda entry: position_key(entry.position))
        return [
            {"position": entry.position, "work": WorkSummarySerializer(entry.work, context=self.context).data}
            for entry in entries
        ]


class FranchiseSerializer(serializers.ModelSerializer):
    """A universe: all of its series, each with its works (for example books, games and a show)."""

    collections = CollectionSerializer(many=True, read_only=True)

    class Meta:
        model = Franchise
        fields = ["id", "name", "collections"]


class FranchiseSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Franchise
        fields = ["id", "name"]


class UniqueNameMixin:
    """Two requests with the same new name can both pass validate_name(); the database
    constraint then stops the second one, which gets the same 400 instead of a 500."""

    duplicate_name_message = ""

    def _save_unique(self, save):
        try:
            with transaction.atomic():
                return save()
        except IntegrityError:
            raise serializers.ValidationError({"name": [self.duplicate_name_message]})

    def create(self, validated_data):
        return self._save_unique(lambda: super(UniqueNameMixin, self).create(validated_data))

    def update(self, instance, validated_data):
        return self._save_unique(lambda: super(UniqueNameMixin, self).update(instance, validated_data))


class TagSerializer(UniqueNameMixin, serializers.ModelSerializer):
    duplicate_name_message = "Masz już tag o tej nazwie."

    class Meta:
        model = Tag
        fields = ["id", "name"]
        # The owner is not a request field, so uniqueness is checked in validate_name().
        validators = []

    def validate_name(self, value):
        tags = Tag.objects.filter(owner=self.context["request"].user, name__iexact=value)
        if self.instance:
            tags = tags.exclude(pk=self.instance.pk)
        if tags.exists():
            raise serializers.ValidationError(self.duplicate_name_message)
        return value


class OwnTagField(serializers.PrimaryKeyRelatedField):
    """Accepts only tags owned by the logged-in user."""

    def get_queryset(self):
        request = self.context.get("request")
        return Tag.objects.filter(owner_id=request.user.id if request else None)


MAX_LISTS_PER_USER = 50


def over_list_limit(user):
    # Checked again under a lock when saving (UserListViewSet.perform_create, limits.py).
    return UserList.objects.filter(owner=user).count() >= MAX_LISTS_PER_USER


def list_limit_message():
    return f"Możesz mieć najwyżej {MAX_LISTS_PER_USER} list."


class UserListSerializer(UniqueNameMixin, serializers.ModelSerializer):
    duplicate_name_message = "Masz już listę o tej nazwie."
    entry_count = serializers.SerializerMethodField()

    class Meta:
        model = UserList
        fields = ["id", "name", "is_public", "entry_count"]
        # The owner is not a request field, so uniqueness is checked in validate_name().
        validators = []

    def get_entry_count(self, obj) -> int:
        count = getattr(obj, "entry_count", None)  # annotated in the list view
        return count if count is not None else obj.entries.count()

    def validate_name(self, value):
        user = self.context["request"].user
        lists = UserList.objects.filter(owner=user, name__iexact=value)
        if self.instance:
            lists = lists.exclude(pk=self.instance.pk)
        if lists.exists():
            raise serializers.ValidationError(self.duplicate_name_message)
        if not self.instance and over_list_limit(user):
            raise serializers.ValidationError(list_limit_message())
        return value


class OwnListField(serializers.PrimaryKeyRelatedField):
    """Accepts only lists owned by the logged-in user."""

    def get_queryset(self):
        request = self.context.get("request")
        return UserList.objects.filter(owner_id=request.user.id if request else None)


class LibraryEntrySerializer(serializers.ModelSerializer):
    work_detail = WorkSummarySerializer(source="work", read_only=True)
    tags = OwnTagField(many=True, required=False)
    tag_names = serializers.StringRelatedField(source="tags", many=True, read_only=True)
    lists = OwnListField(many=True, required=False)
    list_names = serializers.StringRelatedField(source="lists", many=True, read_only=True)

    class Meta:
        model = LibraryEntry
        fields = [
            "id", "work", "work_detail", "status", "ownership", "rating", "progress", "review",
            "added_at", "started_on", "finished_on", "tags", "tag_names", "lists", "list_names",
        ]
        # The user is not a request field, so uniqueness is checked in validate_work().
        validators = []

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is None or request.user.id != instance.user_id:
            # Other people see only the public lists and never the tags, which are private.
            # Without a request we assume the safe case.
            visible = [item for item in instance.lists.all() if item.is_public]
            data["lists"] = [item.id for item in visible]
            data["list_names"] = [item.name for item in visible]
            data["tags"] = []
            data["tag_names"] = []
        return data

    def validate_work(self, work):
        if self.instance:
            if work != self.instance.work:
                raise serializers.ValidationError("Nie można zmienić dzieła we wpisie.")
            return work
        user = self.context["request"].user
        if work.created_by_id not in (None, user.id):
            raise serializers.ValidationError("Nie możesz dodać do swojej biblioteki cudzego własnego dzieła.")
        if LibraryEntry.objects.filter(user=user, work=work).exists():
            raise serializers.ValidationError("To dzieło jest już w Twojej bibliotece.")
        return work

    # A rating, a review and the end date belong to a finished or abandoned work only.
    FINAL_STATUSES = (LibraryEntry.Status.COMPLETED, LibraryEntry.Status.DROPPED)
    ONLY_WHEN_FINAL = {
        "rating": "Ocenę można dodać tylko do dzieła ukończonego albo porzuconego.",
        "review": "Recenzję można dodać tylko do dzieła ukończonego albo porzuconego.",
        "finished_on": "Datę ukończenia można dodać tylko do dzieła ukończonego albo porzuconego.",
    }

    def validate(self, attrs):
        # "Finished" and 100% progress go together (see LibraryEntry.sync_status_and_progress).
        old_status = getattr(self.instance, "status", None)
        old_progress = getattr(self.instance, "progress", 0)
        status, progress = LibraryEntry.sync_status_and_progress(
            attrs.get("status", old_status or LibraryEntry.Status.PLANNED),
            attrs.get("progress", old_progress),
            old_status,
            old_progress,
        )
        if status != (old_status or LibraryEntry.Status.PLANNED) or "status" in attrs:
            attrs["status"] = status
        if progress != old_progress or "progress" in attrs:
            attrs["progress"] = progress
        if status not in self.FINAL_STATUSES:
            # Only what is sent now: older entries keep what they had until they are edited.
            errors = {field: message for field, message in self.ONLY_WHEN_FINAL.items() if attrs.get(field)}
            if errors:
                raise serializers.ValidationError(errors)
        started = attrs.get("started_on", getattr(self.instance, "started_on", None))
        finished = attrs.get("finished_on", getattr(self.instance, "finished_on", None))
        if started and finished and finished < started:
            raise serializers.ValidationError(
                {"finished_on": "Data zakończenia nie może być wcześniejsza niż data rozpoczęcia."}
            )
        return attrs

    def create(self, validated_data):
        draft = LibraryEntry(
            status=validated_data.get("status", LibraryEntry.Status.PLANNED),
            rating=validated_data.get("rating"),
            review=validated_data.get("review", ""),
        )
        draft.note_activity()
        validated_data["activity"] = draft.activity
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError:
            # Another request added the same work after validation.
            raise serializers.ValidationError({"work": "To dzieło jest już w Twojej bibliotece."})

    def update(self, instance, validated_data):
        before = (instance.status, instance.rating, instance.review)
        for field in ("status", "rating", "review"):
            if field in validated_data:
                setattr(instance, field, validated_data[field])
        # Friends see finishing, rating and reviewing in their feed; other edits stay quiet.
        instance.note_activity(before)
        return super().update(instance, validated_data)


class ReviewSerializer(serializers.ModelSerializer):
    """A review as other people see it: the text of a library entry with its rating."""

    user = PublicUserSerializer(read_only=True)
    # Annotated by the view.
    like_count = serializers.IntegerField(read_only=True)
    liked = serializers.BooleanField(read_only=True)
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = LibraryEntry
        fields = ["id", "user", "rating", "review", "added_at", "like_count", "liked", "is_mine"]

    def get_is_mine(self, entry) -> bool:
        request = self.context.get("request")
        return request is not None and request.user.id == entry.user_id


class FeedItemSerializer(serializers.ModelSerializer):
    """A friend's library entry in the feed: who, what happened, when, and which work."""

    user = PublicUserSerializer(read_only=True)
    work_detail = WorkSummarySerializer(source="work", read_only=True)

    class Meta:
        model = LibraryEntry
        fields = ["id", "user", "activity", "activity_at", "status", "rating", "review", "work_detail"]


class FriendEntrySerializer(serializers.ModelSerializer):
    """A friend who has the work in their library."""

    user = PublicUserSerializer(read_only=True)
    has_review = serializers.SerializerMethodField()

    class Meta:
        model = LibraryEntry
        fields = ["id", "user", "status", "rating", "has_review", "activity_at"]

    def get_has_review(self, entry) -> bool:
        return bool(entry.review)


class RecommendationSerializer(serializers.ModelSerializer):
    sender = serializers.SlugRelatedField(slug_field="username", read_only=True)
    recipient = serializers.SlugRelatedField(
        slug_field="username", queryset=get_user_model().objects.filter(is_active=True)
    )
    work_detail = WorkSummarySerializer(source="work", read_only=True)
    message = serializers.CharField(required=False, allow_blank=True, max_length=500)

    class Meta:
        model = Recommendation
        fields = [
            "id", "sender", "recipient", "work", "work_detail", "message",
            "created_at", "read_at",
        ]
        read_only_fields = ["created_at", "read_at"]

    def validate_recipient(self, recipient):
        user = self.context["request"].user
        if recipient == user:
            raise serializers.ValidationError("Nie możesz polecić dzieła samemu sobie.")
        # Recommendations sent before this rule, or before a friendship ended, stay in the inbox.
        if not social.are_friends(user, recipient):
            raise serializers.ValidationError("Polecać dzieła można tylko znajomym.")
        return recipient

    def validate_work(self, work):
        if work.created_by_id is not None:
            raise serializers.ValidationError("Polecać można tylko dzieła z katalogu.")
        return work

    def validate(self, attrs):
        # Stops accidental repeats while the first one is still unread.
        if Recommendation.objects.filter(
            sender=self.context["request"].user,
            recipient=attrs["recipient"],
            work=attrs["work"],
            read_at__isnull=True,
        ).exists():
            raise serializers.ValidationError(
                {"detail": "Ten użytkownik ma już nieprzeczytane polecenie tego dzieła."}
            )
        return attrs


class SentRecommendationSerializer(RecommendationSerializer):
    """The sender does not see whether the recipient has read it."""

    class Meta(RecommendationSerializer.Meta):
        fields = ["id", "recipient", "work", "work_detail", "message", "created_at"]
        read_only_fields = ["created_at"]


class ProfileSerializer(serializers.ModelSerializer):
    """A user's public profile. Never add the email here."""

    library_size = serializers.SerializerMethodField()
    completed_count = serializers.SerializerMethodField()
    counts_by_type = serializers.SerializerMethodField()
    recent_activity = serializers.SerializerMethodField()
    recent_reviews = serializers.SerializerMethodField()
    relation = serializers.SerializerMethodField()
    friend_count = serializers.SerializerMethodField()

    class Meta:
        model = get_user_model()
        fields = [
            "id", "username", "avatar", "date_joined", "library_size", "completed_count",
            "counts_by_type", "recent_activity", "recent_reviews", "relation", "friend_count",
        ]

    def get_relation(self, user) -> str:
        """`none`, `friends`, `request_sent`, `request_received`, or `self` on your own profile."""
        me = self.context["request"].user
        if me.id == user.id:
            return social.SELF
        return social.relation_of(me, social.between(me, user))

    def get_friend_count(self, user) -> int:
        return social.accepted(user).filter(requester__is_active=True, addressee__is_active=True).count()

    def _entries(self, user):
        # Other people's statistics and activity leave out what is on hidden lists.
        return visible_to(LibraryEntry.objects.filter(user=user), self.context["request"].user)

    def _recent(self, queryset, limit):
        entries = (
            queryset.select_related("work")
            .prefetch_related("tags", "lists", "work__credits__person")
            .order_by("-added_at", "-id")
        )
        return LibraryEntrySerializer(entries[:limit], many=True, context=self.context).data

    def get_library_size(self, user) -> int:
        return self._entries(user).count()

    def get_completed_count(self, user) -> int:
        return self._entries(user).filter(status=LibraryEntry.Status.COMPLETED).count()

    def get_counts_by_type(self, user) -> dict:
        rows = self._entries(user).order_by().values_list("work__media_type").annotate(n=Count("id"))
        counts = dict(rows)
        # Every type is present, so the frontend does not have to guess.
        return {media_type: counts.get(media_type, 0) for media_type in Work.MediaType.values}

    def get_recent_activity(self, user):
        return self._recent(self._entries(user), 4)

    def get_recent_reviews(self, user):
        return self._recent(self._entries(user).exclude(review=""), 3)


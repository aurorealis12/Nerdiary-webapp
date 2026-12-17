"""Suggestions for one user, from their own library and from people with a similar taste.

Every library entry becomes a taste weight between -1 and 1 (see `taste`): a rating of 5 is +1,
3 is 0 and 1 is -1; without a rating, a finished work counts as liked a little and a dropped one as
disliked a little. Two kinds of similarity are then measured as the inverse of a distance:

* works: each work is a vector of weighted features (creators, series, genres, media type).
  The distance is the Euclidean distance between the normalised vectors (0 = the same features,
  sqrt(2) = nothing in common);
* people: two users' taste weights on the works both have. The distance is the root mean square of
  the differences (0 = the same opinions, 2 = opposite ones), and people need at least
  `MIN_COMMON_WORKS` works in common.

`inverse_distance` turns a distance into a similarity, 1 for distance 0 and 0 for the largest
distance. A candidate work is scored by what the user thought of similar works (content) and by
what similar people thought of it (people). Works close to ones the user rated low get a negative
score and are never suggested. Nothing is stored: the numbers are computed on each request.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from django.db.models import Avg, Count, Q

from .models import CollectionEntry, Credit, LibraryEntry, Work, visible_to

CREATOR_ROLES = {"author", "director", "artist", "composer", "developer"}
FEATURE_WEIGHTS = {"creator": 3.0, "series": 3.0, "actor": 1.0, "genre": 1.0, "type": 0.5}

MIN_COMMON_WORKS = 2  # fewer works in common say nothing about a shared taste
MAX_NEIGHBOURS = 30
MAX_CANDIDATES = 400
CONTENT_SHARE = 0.6  # the rest comes from people with a similar taste
MIN_SCORE = 0.05
OTHER_TYPE_SHARE = 0.5  # work page: fans' favourites of another media type count half

WORK_DISTANCE_MAX = math.sqrt(2)
PEOPLE_DISTANCE_MAX = 2.0


def taste(status: str, rating: int | None) -> float:
    """How much a user liked a work, from -1 (not at all) to 1."""
    if rating:
        return (rating - 3) / 2
    return {"completed": 0.5, "in_progress": 0.3, "planned": 0.2, "dropped": -0.5}.get(status, 0.0)


def inverse_distance(distance: float, largest: float) -> float:
    """1 / (1 + d), scaled so that distance 0 gives 1 and the largest distance gives 0."""
    floor = 1 / (1 + largest)
    return max(0.0, (1 / (1 + distance) - floor) / (1 - floor))


def work_distance(a: dict[str, float], b: dict[str, float]) -> float:
    """Euclidean distance between two normalised feature vectors."""
    norm_a = math.sqrt(sum(w * w for w in a.values())) or 1.0
    norm_b = math.sqrt(sum(w * w for w in b.values())) or 1.0
    keys = a.keys() | b.keys()
    return math.sqrt(sum((a.get(k, 0.0) / norm_a - b.get(k, 0.0) / norm_b) ** 2 for k in keys))


def work_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    # Sharing only the media type is not a likeness worth suggesting anything for.
    if not any(k in b for k in a if not k.startswith("type:")):
        return 0.0
    return inverse_distance(work_distance(a, b), WORK_DISTANCE_MAX)


def people_similarity(mine: dict[int, float], theirs: dict[int, float]) -> tuple[float, int]:
    common = mine.keys() & theirs.keys()
    if len(common) < MIN_COMMON_WORKS:
        return 0.0, len(common)
    distance = math.sqrt(sum((mine[w] - theirs[w]) ** 2 for w in common) / len(common))
    # A few works in common are weaker evidence than many.
    return inverse_distance(distance, PEOPLE_DISTANCE_MAX) * len(common) / (len(common) + 2), len(common)


def features(work_ids) -> dict[int, dict[str, float]]:
    """Weighted features of the works: three queries whatever their number."""
    work_ids = list(work_ids)
    result: dict[int, dict[str, float]] = {wid: {} for wid in work_ids}
    for wid, media_type in Work.objects.filter(id__in=work_ids).values_list("id", "media_type"):
        result[wid][f"type:{media_type}"] = FEATURE_WEIGHTS["type"]
    for wid, genre_id in Work.genres.through.objects.filter(work_id__in=work_ids).values_list("work_id", "genre_id"):
        result[wid][f"genre:{genre_id}"] = FEATURE_WEIGHTS["genre"]
    for wid, person_id, role in Credit.objects.filter(work_id__in=work_ids).values_list("work_id", "person_id", "role"):
        kind = "creator" if role in CREATOR_ROLES else "actor" if role == "actor" else None
        if kind:
            key = f"person:{person_id}"
            result[wid][key] = max(result[wid].get(key, 0.0), FEATURE_WEIGHTS[kind])
    for wid, collection_id in CollectionEntry.objects.filter(work_id__in=work_ids).values_list("work_id", "collection_id"):
        result[wid][f"series:{collection_id}"] = FEATURE_WEIGHTS["series"]
    return result


def taste_for(candidate: dict[str, float], my_features: dict[int, dict[str, float]], weighted: dict[int, float]):
    """The average taste for the user's works like this one, times how close the closest one is.

    Returns (score from -1 to 1, the liked work it is most like, whether any of the works is alike).
    """
    sims = [(work_similarity(candidate, my_features[j]), j) for j in my_features]
    sims = [(sim, j) for sim, j in sims if sim > 0]
    if not sims:
        return 0.0, None, False
    total = sum(sim for sim, _ in sims)
    content = sum(sim * weighted[j] for sim, j in sims) / total * max(sim for sim, _ in sims)
    liked = [(sim * weighted[j], j) for sim, j in sims if weighted[j] > 0]
    return content, (max(liked)[1] if liked else None), True


@dataclass
class Suggestion:
    work_id: int
    score: float
    content: float = 0.0
    people: float = 0.0
    because: int | None = None  # the liked work this one is most like
    people_count: int = 0
    popular: bool = False
    new: bool = False  # only filling up: the newest catalogue works


def suggest(user, limit: int = 12, media_type: str | None = None) -> list[Suggestion]:
    mine_rows = list(LibraryEntry.objects.filter(user=user).values_list("work_id", "status", "rating"))
    in_library = {wid for wid, _, _ in mine_rows}
    my_taste = {wid: taste(status, rating) for wid, status, rating in mine_rows}
    weighted = {wid: t for wid, t in my_taste.items() if t != 0}

    my_features = features(weighted)
    catalogue = Work.objects.filter(created_by__isnull=True).exclude(id__in=in_library)
    if media_type:
        catalogue = catalogue.filter(media_type=media_type)

    # Works that share a creator, a series or a genre with the user's works.
    candidates: set[int] = set()
    keys = {k for f in my_features.values() for k in f}
    people_ids = [int(k.split(":")[1]) for k in keys if k.startswith("person:")]
    series_ids = [int(k.split(":")[1]) for k in keys if k.startswith("series:")]
    genre_ids = [int(k.split(":")[1]) for k in keys if k.startswith("genre:")]
    if people_ids or series_ids or genre_ids:
        candidates |= set(
            catalogue.filter(
                Q(credits__person_id__in=people_ids)
                | Q(collection_entries__collection_id__in=series_ids)
                | Q(genres__id__in=genre_ids)
            )
            .annotate(readers=Count("library_entries", distinct=True))
            .order_by("-readers", "-id")
            .values_list("id", flat=True)
            .distinct()[:MAX_CANDIDATES]
        )

    # People with a similar taste: only what they let others see, and only catalogue works.
    others = visible_to(
        LibraryEntry.objects.exclude(user=user).filter(work__created_by__isnull=True), user
    )
    theirs: dict[int, dict[int, float]] = defaultdict(dict)
    for uid, wid, status, rating in others.filter(work_id__in=weighted).values_list(
        "user_id", "work_id", "status", "rating"
    ):
        theirs[uid][wid] = taste(status, rating)
    neighbours = sorted(
        ((people_similarity(weighted, works)[0], uid) for uid, works in theirs.items()), reverse=True
    )
    neighbours = [(sim, uid) for sim, uid in neighbours if sim > 0][:MAX_NEIGHBOURS]
    neighbour_sim = {uid: sim for sim, uid in neighbours}

    votes: dict[int, list[tuple[float, float]]] = defaultdict(list)  # work -> (similarity, their taste)
    if neighbour_sim:
        their_rows = others.filter(user_id__in=neighbour_sim).exclude(work_id__in=in_library)
        if media_type:
            their_rows = their_rows.filter(work__media_type=media_type)
        for uid, wid, status, rating in their_rows.values_list("user_id", "work_id", "status", "rating"):
            votes[wid].append((neighbour_sim[uid], taste(status, rating)))
        candidates |= set(votes)

    candidate_features = features(candidates)
    suggestions: list[Suggestion] = []
    for wid in candidates:
        s = Suggestion(work_id=wid, score=0.0)
        s.content, s.because, sims = taste_for(candidate_features[wid], my_features, weighted)
        # People: the average taste of similar people, more trusted with more of them.
        if votes.get(wid):
            total = sum(sim for sim, _ in votes[wid])
            s.people = sum(sim * t for sim, t in votes[wid]) / total * total / (total + 1)
            s.people_count = sum(1 for _, t in votes[wid] if t > 0)
        if sims and votes.get(wid):
            s.score = CONTENT_SHARE * s.content + (1 - CONTENT_SHARE) * s.people
        else:
            s.score = s.content if sims else s.people
        # Close to a work the user rated low: never suggested, whatever other people think.
        if s.content < 0:
            continue
        if s.score >= MIN_SCORE:
            suggestions.append(s)

    suggestions.sort(key=lambda s: (-s.score, -s.work_id))
    suggestions = suggestions[:limit]

    # Too few: the works most read by others (only what they let others see) and liked on average,
    # then the newest ones. A work like one the user disliked is never among the candidates left.
    if len(suggestions) < limit:
        taken = {s.work_id for s in suggestions} | candidates
        rows = others.exclude(work_id__in=in_library | taken)
        if media_type:
            rows = rows.filter(work__media_type=media_type)
        popular = list(
            rows.values("work_id")
            .annotate(readers=Count("id"), average=Avg("rating"))
            .filter(Q(average__isnull=True) | Q(average__gte=3))
            .order_by("-readers", "-work_id")
            .values_list("work_id", flat=True)[: limit - len(suggestions)]
        )
        suggestions += [Suggestion(work_id=wid, score=0.0, popular=True) for wid in popular]
        if len(suggestions) < limit:
            newest = catalogue.exclude(id__in=taken | set(popular)).order_by("-id")
            suggestions += [
                Suggestion(work_id=wid, score=0.0, new=True)
                for wid in newest.values_list("id", flat=True)[: limit - len(suggestions)]
            ]
    return suggestions


def like_work(user, work: Work, limit: int = 12) -> list[Suggestion]:
    """Works to suggest on a work's page: the closest ones (inverse distance of their features) and
    the ones liked by people who liked this work. Works like ones the user rated low are left out."""
    mine_rows = list(LibraryEntry.objects.filter(user=user).values_list("work_id", "status", "rating"))
    in_library = {wid for wid, _, _ in mine_rows}
    weighted = {wid: t for wid, t in ((wid, taste(st, r)) for wid, st, r in mine_rows) if t != 0}
    my_features = features(weighted)
    seed = features([work.id])[work.id]

    catalogue = Work.objects.filter(created_by__isnull=True).exclude(id__in=in_library | {work.id})
    people_ids = [int(k.split(":")[1]) for k in seed if k.startswith("person:")]
    series_ids = [int(k.split(":")[1]) for k in seed if k.startswith("series:")]
    genre_ids = [int(k.split(":")[1]) for k in seed if k.startswith("genre:")]
    candidates: set[int] = set()
    if people_ids or series_ids or genre_ids:
        candidates |= set(
            catalogue.filter(
                Q(credits__person_id__in=people_ids)
                | Q(collection_entries__collection_id__in=series_ids)
                | Q(genres__id__in=genre_ids)
            )
            .annotate(readers=Count("library_entries", distinct=True))
            .order_by("-readers", "-id")
            .values_list("id", flat=True)
            .distinct()[:MAX_CANDIDATES]
        )

    # People who liked this work: what else they liked (only what they let others see).
    others = visible_to(
        LibraryEntry.objects.exclude(user=user).filter(work__created_by__isnull=True), user
    )
    likers = {
        uid for uid, st, r in others.filter(work=work).values_list("user_id", "status", "rating") if taste(st, r) > 0
    }
    votes: dict[int, list[float]] = defaultdict(list)
    if likers:
        rows = others.filter(user_id__in=likers).exclude(work_id__in=in_library | {work.id})
        for wid, st, r in rows.values_list("work_id", "status", "rating"):
            votes[wid].append(taste(st, r))
        candidates |= set(votes)

    candidate_features = features(candidates)
    suggestions = []
    for wid in candidates:
        s = Suggestion(work_id=wid, score=0.0)
        likeness = work_similarity(candidate_features[wid], seed)
        if votes.get(wid):
            s.people = sum(votes[wid]) / (len(likers) + 1)
            s.people_count = sum(1 for t in votes[wid] if t > 0)
            # Fans' other favourites of another kind (a game for a film) are a weaker hint.
            if not any(k in seed for k in candidate_features[wid] if k.startswith("type:")):
                s.people *= OTHER_TYPE_SHARE
        if likeness and votes.get(wid):
            s.score = CONTENT_SHARE * likeness + (1 - CONTENT_SHARE) * s.people
        else:
            s.score = likeness or s.people
        s.content = likeness
        s.because = work.id if likeness else None
        # The user's own taste: a work like one they rated low is never suggested.
        mine, _, _ = taste_for(candidate_features[wid], my_features, weighted)
        if mine < 0 or s.score < MIN_SCORE:
            continue
        suggestions.append(s)
    suggestions.sort(key=lambda s: (-s.score, -s.work_id))
    return suggestions[:limit]

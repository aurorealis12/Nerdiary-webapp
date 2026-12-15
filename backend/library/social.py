"""Friendships: who is a friend of whom, and the relation shown on profiles and user cards."""

from django.db.models import Case, F, Q, When

from .models import Friendship

MAX_FRIENDS = 500
# Requests you sent that are still waiting. Stops one account from inviting everybody.
MAX_PENDING_REQUESTS = 50

NONE = "none"
FRIENDS = "friends"
REQUEST_SENT = "request_sent"
REQUEST_RECEIVED = "request_received"
SELF = "self"
RELATIONS = (NONE, FRIENDS, REQUEST_SENT, REQUEST_RECEIVED, SELF)


def involving(user):
    """Friendships and requests where the user is on either side."""
    return Friendship.objects.filter(Q(requester=user) | Q(addressee=user))


def between(user, other):
    """The one row of the pair, or None."""
    return Friendship.objects.filter(
        Q(requester=user, addressee=other) | Q(requester=other, addressee=user)
    ).first()


def accepted(user):
    return involving(user).filter(status=Friendship.Status.ACCEPTED)


def friend_count(user):
    return accepted(user).count()


def friend_ids(user):
    """A subquery-friendly queryset of the ids of the user's friends (inactive ones included)."""
    return accepted(user).annotate(
        friend_id=Case(When(requester=user, then=F("addressee")), default=F("requester"))
    ).values("friend_id")


def are_friends(user, other):
    return accepted(user).filter(Q(requester=other) | Q(addressee=other)).exists()


def relation_of(user, friendship):
    """The relation of `user` to the other side of `friendship` (which may be None)."""
    if friendship is None:
        return NONE
    if friendship.status == Friendship.Status.ACCEPTED:
        return FRIENDS
    return REQUEST_SENT if friendship.requester_id == user.id else REQUEST_RECEIVED


def relations_for(user, other_ids):
    """{user id: relation} for many users in one query. Missing ids mean `none`."""
    other_ids = list(other_ids)
    rows = Friendship.objects.filter(
        Q(requester=user, addressee_id__in=other_ids) | Q(addressee=user, requester_id__in=other_ids)
    )
    relations = {}
    for friendship in rows:
        other = friendship.addressee_id if friendship.requester_id == user.id else friendship.requester_id
        relations[other] = relation_of(user, friendship)
    if user.id in other_ids:
        relations[user.id] = SELF
    return relations

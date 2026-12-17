"""Limits on how much one user may have, safe against requests sent at the same time.

A limit is a count checked before saving. Two requests sent at once could both see the old count and
both save, going past the limit. So every check that guards a limit runs in a transaction that first
locks the rows of the users it counts for: the second request waits until the first has saved, and
then sees the new count.
"""

from django.contrib.auth import get_user_model


def lock_users(*users):
    """Locks these users' rows until the transaction ends. Needs a transaction.

    Always in the order of their ids, so two requests that lock the same users never wait for
    each other in a circle (a deadlock).
    """
    ids = sorted({user.pk for user in users})
    # list() runs the query: SELECT ... FOR UPDATE takes the locks.
    list(
        get_user_model().objects.select_for_update().filter(pk__in=ids).order_by("pk").values_list("pk", flat=True)
    )

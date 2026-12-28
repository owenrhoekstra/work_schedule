"""Shared helpers for reorderable lists (display_order spaced by 10).

Creates and moves of the same list must serialise: both take a row lock on
the list's parent (Company for teams, Team for roles) before reading.
"""

from django.db import transaction

ORDER_STEP = 10


def lock_scope(scope) -> None:
    """Row-lock the parent of a reorderable list. Call inside transaction.atomic().

    NO KEY UPDATE conflicts with itself but not with the FOR KEY SHARE locks
    that FK inserts take, so unrelated inserts under the same parent aren't blocked.
    """
    type(scope).objects.select_for_update(no_key=True).get(pk=scope.pk)


def next_display_order(queryset) -> int:
    """display_order for a new item appended to the end of `queryset`.

    Call after lock_scope(), inside the same transaction.
    """
    last = queryset.order_by("-display_order").first()
    return (last.display_order + ORDER_STEP) if last else ORDER_STEP


def move_to_position(scope, queryset, item, position: int) -> None:
    """Move `item` to a 0-based `position` and renumber the whole list.

    Locks `scope`, then reads the list fresh, so a concurrent create can't
    slip in between the read and the write. Renumbers 10, 20, 30... and
    closes gaps.
    """
    with transaction.atomic():
        lock_scope(scope)
        items = list(queryset.order_by("display_order", "name"))
        rest = [i for i in items if i.pk != item.pk]
        target = max(0, min(position, len(rest)))
        rest.insert(target, item)
        for index, obj in enumerate(rest):
            obj.display_order = (index + 1) * ORDER_STEP
        type(item).objects.bulk_update(rest, ["display_order"])

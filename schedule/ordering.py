"""Shared helpers for reorderable lists (display_order spaced by 10)."""

from django.db import transaction

ORDER_STEP = 10


def next_display_order(queryset) -> int:
    """display_order for a new item appended to the end of `queryset`."""
    last = queryset.order_by("-display_order").first()
    return (last.display_order + ORDER_STEP) if last else ORDER_STEP


def move_to_position(items: list, item, position: int) -> None:
    """Move `item` to a 0-based `position` and renumber the whole list.

    `items` must be freshly fetched, sorted by (display_order, name), and
    include `item`. Gaps are closed: everything is renumbered 10, 20, 30...
    """
    rest = [i for i in items if i.pk != item.pk]
    target = max(0, min(position, len(rest)))
    rest.insert(target, item)
    for index, obj in enumerate(rest):
        obj.display_order = (index + 1) * ORDER_STEP
    with transaction.atomic():
        type(item).objects.bulk_update(rest, ["display_order"])

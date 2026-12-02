"""How many sets of an item are free between two dates.

A set is taken by bookings that are reserved (deposit paid) or out (picked
up), from the pickup date until the return date plus the preparation days
(washing, ironing). A set that is out past its return date stays taken until
it comes back. Bookings still waiting for a deposit hold nothing: whoever
pays the deposit first gets the set.
"""

from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone

from .models import BookingLine, Settings

HOLDING = ("reserved", "out")


def taken(item_id, start, end, *, exclude=None, prepare_days=None):
    if prepare_days is None:
        prepare_days = Settings.load().prepare_days
    gap = timedelta(days=prepare_days)
    today = timezone.localdate()
    lines = BookingLine.objects.filter(
        item_id=item_id,
        booking__status__in=HOLDING,
        booking__pickup_date__lte=end + gap,
    ).exclude(booking_id=exclude)
    total = 0
    for line in lines.select_related("booking"):
        booking = line.booking
        until = booking.return_date
        if booking.status == "out" and until < today:
            until = today  # still with the customer
        if until + gap >= start:
            total += line.quantity
    return total


def conflicts(booking, prepare_days=None):
    """[(item, wanted, free)] for every item the booking cannot get."""
    wanted = {}
    items = {}
    for line in booking.lines.select_related("item"):
        wanted[line.item_id] = wanted.get(line.item_id, 0) + line.quantity
        items[line.item_id] = line.item
    problems = []
    for item_id, quantity in wanted.items():
        free = items[item_id].quantity - taken(
            item_id,
            booking.pickup_date,
            booking.return_date,
            exclude=booking.pk,
            prepare_days=prepare_days,
        )
        if quantity > free:
            problems.append((items[item_id], quantity, max(free, 0)))
    return problems


def describe(problems):
    return "; ".join(
        f"{item} chỉ còn {free}/{wanted} bộ trống trong những ngày này"
        for item, wanted, free in problems
    )


def total_quantity(booking):
    return booking.lines.aggregate(total=Sum("quantity"))["total"] or 0

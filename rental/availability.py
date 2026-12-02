"""Clothes stock of the rental module: where every set is, day by day.

A set is "busy" on a day when it is promised to a customer (deposit paid),
with a customer, or being washed after coming back:

- reserved (đã cọc):   pickup date .. return date + washing days
- out (đang thuê):     pickup date .. max(return date, today) + washing days
                       (a late set stays busy until it comes back)
- returned / closed:   actual return day .. + washing days (sets returned OK)

Bookings waiting for a deposit hold nothing: whoever pays first gets the set.
Sets of one design are interchangeable, so a new booking fits when, on every
day it needs (including its own washing days), busy sets + wanted <= usable
sets (owned − broken). The busiest day decides, not the sum of all bookings.
"""

from collections import defaultdict
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import BookingLine, Item, Settings

HOLDING = ("reserved", "out")
HORIZON_DAYS = 90  # how far ahead shortages are looked for


def washing_days(prepare_days=None):
    return Settings.load().prepare_days if prepare_days is None else prepare_days


def busy_ranges(item_ids=None, *, exclude=None, prepare_days=None, today=None):
    """{item_id: [(first_day, last_day, sets, booking)]} from today on."""
    gap = timedelta(days=washing_days(prepare_days))
    today = today or timezone.localdate()
    lines = (
        BookingLine.objects.filter(
            Q(booking__status__in=HOLDING)
            | Q(
                booking__status__in=("returned", "closed"),
                booking__returned_at__date__gte=today - gap,
            )
        )
        .exclude(booking_id=exclude)
        .select_related("booking__customer")
    )
    if item_ids is not None:
        lines = lines.filter(item_id__in=list(item_ids))
    ranges = defaultdict(list)
    for line in lines:
        booking = line.booking
        if booking.status == "reserved":
            first, last, sets = (
                booking.pickup_date,
                booking.return_date + gap,
                line.quantity,
            )
        elif booking.status == "out":
            first = (
                timezone.localdate(booking.picked_up_at)
                if booking.picked_up_at
                else booking.pickup_date
            )
            last = max(booking.return_date, today) + gap
            sets = line.quantity
        else:
            back = timezone.localdate(booking.returned_at)
            first, last = back, back + gap
            sets = line.quantity if line.returned_ok is None else line.returned_ok
        if last >= today and sets:
            ranges[line.item_id].append((max(first, today), last, sets, booking))
    return ranges


def usage_by_day(ranges, start, end):
    """{day: busy sets} for start..end."""
    days = defaultdict(int)
    for first, last, sets, _booking in ranges:
        day = max(first, start)
        while day <= min(last, end):
            days[day] += sets
            day += timedelta(days=1)
    return days


def free_sets(item, start, end, *, exclude=None, prepare_days=None, ranges=None):
    """Sets of this item free on every day from start to end + washing days."""
    gap = washing_days(prepare_days)
    last = end + timedelta(days=gap)
    if ranges is None:
        ranges = busy_ranges([item.pk], exclude=exclude, prepare_days=gap).get(
            item.pk, []
        )
    busiest = max(usage_by_day(ranges, start, last).values(), default=0)
    return max(item.usable - busiest, 0)


def conflicts(booking, prepare_days=None):
    """[(item, wanted, free)] for every item this booking cannot get."""
    wanted = defaultdict(int)
    items = {}
    for line in booking.lines.select_related("item"):
        wanted[line.item_id] += line.quantity
        items[line.item_id] = line.item
    problems = []
    for item_id, quantity in wanted.items():
        free = free_sets(
            items[item_id],
            booking.pickup_date,
            booking.return_date,
            exclude=booking.pk,
            prepare_days=prepare_days,
        )
        if quantity > free:
            problems.append((items[item_id], quantity, free))
    return problems


def describe(problems):
    return "; ".join(
        f"{item.code} · {item.name}: cần {wanted} bộ nhưng chỉ còn {free} bộ trống "
        "trong những ngày này (đã tính ngày giặt)"
        for item, wanted, free in problems
    )


def free_map(start, end, *, exclude=None):
    """{item_id: (free, usable)} for every active item, for the booking form."""
    gap = washing_days()
    items = list(Item.objects.filter(active=True))
    ranges = busy_ranges([i.pk for i in items], exclude=exclude, prepare_days=gap)
    return {
        item.pk: (
            free_sets(
                item, start, end, prepare_days=gap, ranges=ranges.get(item.pk, [])
            ),
            item.usable,
        )
        for item in items
    }


def stock(items=None, today=None):
    """Where every set is today, per item, plus shortages ahead.

    total = owned sets; broken = being repaired; out = with customers;
    washing = back, not ready yet; ready = in the shop and usable now;
    promised = held for upcoming bookings (deposit paid, still in the shop).
    """
    today = today or timezone.localdate()
    gap = washing_days()
    items = list(
        items if items is not None else Item.objects.order_by("-active", "code")
    )
    ranges = busy_ranges([i.pk for i in items], prepare_days=gap, today=today)
    rows = []
    for item in items:
        out = washing = promised = 0
        shortage = None
        for first, last, sets, booking in ranges.get(item.pk, []):
            if booking.status == "out":
                out += sets
            elif booking.status == "reserved":
                promised += sets
            else:
                washing += sets
        days = usage_by_day(
            ranges.get(item.pk, []), today, today + timedelta(days=HORIZON_DAYS)
        )
        for day in sorted(days):
            if days[day] > item.usable:
                shortage = (day, days[day] - item.usable)
                break
        rows.append(
            {
                "item": item,
                "total": item.quantity,
                "broken": item.damaged,
                "out": out,
                "washing": washing,
                "ready": max(item.quantity - item.damaged - out - washing, 0),
                "promised": promised,
                "free_today": max(item.usable - days.get(today, 0), 0),
                "shortage": shortage,
            }
        )
    return rows

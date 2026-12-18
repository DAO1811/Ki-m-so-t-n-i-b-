"""Figures for the rental dashboard, cash book and reports.

Three different questions, never mixed:
- Doanh thu (revenue): rent of bookings handed over in the period, extra fees
  charged in the period, deposits kept when a booking was cancelled.
- Thu/chi (cash book): money that actually came in or went out, by method.
- Tiền giữ hộ khách (now): deposits of bookings not picked up yet and security
  deposits not handed back yet. This is the customers' money, not revenue.
"""

from collections import defaultdict
from datetime import datetime, time, timedelta

from django.db.models import Prefetch
from django.utils import timezone

from . import money
from .models import SIZE_ORDER, Booking, Charge, Payment

OPEN = ("pending", "reserved", "out", "returned")


def bounds(start, end):
    zone = timezone.get_current_timezone()
    return (
        datetime.combine(start, time.min, zone),
        datetime.combine(end + timedelta(1), time.min, zone),
    )


def with_money(queryset):
    return queryset.select_related("customer").prefetch_related(
        Prefetch("payments", queryset=Payment.objects.all()),
        Prefetch("charges", queryset=Charge.objects.all()),
    )


def positions(bookings):
    return [
        (b, money.position(b, list(b.payments.all()), list(b.charges.all())))
        for b in bookings
    ]


def holdings():
    """Customers' money the shop holds right now, and what customers owe."""
    open_bookings = positions(with_money(Booking.objects.filter(status__in=OPEN)))
    return {
        "deposits": sum(
            p.rent_paid for b, p in open_bookings if b.status in ("pending", "reserved")
        ),
        "security": sum(p.security_held for b, p in open_bookings),
        "receivable": sum(
            p.rent_due + p.charges_due
            for b, p in open_bookings
            if b.status in ("out", "returned")
        ),
        "bookings": open_bookings,
    }


def cash_rows(start, end, method="", kind=""):
    low, high = bounds(start, end)
    rows = Payment.objects.filter(created_at__gte=low, created_at__lt=high)
    if method in dict(Payment.METHODS):
        rows = rows.filter(method=method)
    if kind in dict(Payment.KINDS):
        rows = rows.filter(kind=kind)
    return rows.select_related("booking__customer", "created_by", "voided_by").order_by(
        "created_at", "id"
    )


def cash_summary(rows):
    by_method = defaultdict(lambda: {"in": 0, "out": 0})
    by_kind = defaultdict(int)
    for row in rows:
        effect = money.cash_effect(row)
        if row.voided_at is None:
            by_kind[row.kind] += row.amount
        if effect > 0:
            by_method[row.method]["in"] += effect
        elif effect < 0:
            by_method[row.method]["out"] -= effect
    total_in = sum(v["in"] for v in by_method.values())
    total_out = sum(v["out"] for v in by_method.values())
    labels = dict(Payment.METHODS)
    kinds = dict(Payment.KINDS)
    return {
        "in": total_in,
        "out": total_out,
        "net": total_in - total_out,
        "methods": [
            {
                "label": labels[m],
                "in": v["in"],
                "out": v["out"],
                "net": v["in"] - v["out"],
            }
            for m, v in sorted(by_method.items())
            if m != "offset"
        ],
        "kinds": [
            {"label": kinds[k], "amount": by_kind[k]} for k in kinds if by_kind.get(k)
        ],
    }


def period(start, end):
    low, high = bounds(start, end)
    handed = with_money(
        Booking.objects.filter(picked_up_at__gte=low, picked_up_at__lt=high)
    )
    cancelled = positions(
        with_money(
            Booking.objects.filter(
                status="cancelled", cancelled_at__gte=low, cancelled_at__lt=high
            )
        )
    )
    charges = Charge.objects.filter(created_at__gte=low, created_at__lt=high).exclude(
        booking__status="cancelled"
    )
    rent = sum(b.rental_total for b in handed)
    fees = sum(c.amount for c in charges)
    kept = sum(max(p.rent_paid, 0) for b, p in cancelled)
    # Per design (all its sizes together), with the sets of each size.
    items = defaultdict(
        lambda: {"sets": 0, "amount": 0, "bookings": set(), "sizes": defaultdict(int)}
    )
    for booking in handed.prefetch_related("lines__item__design"):
        for line in booking.lines.all():
            item = line.item
            row = items[str(item.design) if item.design else str(item)]
            row["sets"] += line.quantity
            row["amount"] += line.rental_amount
            row["bookings"].add(booking.pk)
            if item.size:
                row["sizes"][item.size] += line.quantity
    daily = defaultdict(lambda: {"in": 0, "out": 0})
    for row in cash_rows(start, end):
        effect = money.cash_effect(row)
        day = timezone.localdate(row.created_at)
        if effect > 0:
            daily[day]["in"] += effect
        elif effect < 0:
            daily[day]["out"] -= effect
    created = Booking.objects.filter(created_at__gte=low, created_at__lt=high)
    return {
        "revenue": {
            "rent": rent,
            "fees": fees,
            "kept": kept,
            "total": rent + fees + kept,
        },
        "counts": {
            "created": created.count(),
            "handed": len(handed),
            "returned": Booking.objects.filter(
                returned_at__gte=low, returned_at__lt=high
            ).count(),
            "cancelled": len(cancelled),
        },
        "items": sorted(
            (
                {
                    **values,
                    "name": name,
                    "bookings": len(values["bookings"]),
                    "sizes": " · ".join(
                        f"{size} {sets}"
                        for size, sets in sorted(
                            values["sizes"].items(), key=lambda s: SIZE_ORDER[s[0]]
                        )
                    ),
                }
                for name, values in items.items()
            ),
            key=lambda r: (-r["amount"], r["name"]),
        )[:15],
        "daily": [
            {"day": day, **values, "net": values["in"] - values["out"]}
            for day, values in sorted(daily.items())
        ],
        "cash": cash_summary(cash_rows(start, end)),
    }

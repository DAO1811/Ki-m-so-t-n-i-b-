"""Booking workflow. Every change of money or status goes through here.

pending (chờ cọc) → reserved (đã cọc, giữ đồ) → out (khách đang thuê)
→ returned (đã trả đồ, còn tiền chưa tất toán) → closed (hoàn tất)
pending/reserved → cancelled (đã hủy, hoàn một phần/toàn bộ/không hoàn cọc)
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from . import availability, money
from .models import (
    Booking,
    BookingLine,
    Charge,
    Customer,
    Item,
    Payment,
    Settings,
    StockMove,
)

EDITABLE = ("pending", "reserved")
MAX_AMOUNT = 1_000_000_000


def round_up_thousand(amount):
    return -(-int(amount) // 1000) * 1000


def default_deposit(rental_total):
    percent = Settings.load().deposit_percent
    return min(round_up_thousand(rental_total * percent / 100), rental_total)


def normalize_phone(raw):
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if digits.startswith("84") and len(digits) >= 11:
        digits = "0" + digits[2:]
    return digits


def find_or_create_customer(
    user, *, name, phone, id_number="", address="", overwrite=True
):
    """Find the customer by phone, or create one.

    overwrite=False (a new booking): only blank details are filled in; details
    that differ are kept and listed in ``customer.kept_details`` so the clerk
    can check them, because another person may share the phone number.
    """
    phone = normalize_phone(phone)
    if len(phone) < 8:
        raise ValidationError("Số điện thoại khách chưa đúng.")
    customer = Customer.objects.filter(phone=phone).first()
    if customer is None:
        customer = Customer.objects.create(
            name=name.strip(),
            phone=phone,
            id_number=id_number.strip(),
            address=address.strip(),
            created_by=user,
        )
        customer.kept_details = []
        return customer
    changed = False
    customer.kept_details = []
    for field, value in (
        ("name", name),
        ("id_number", id_number),
        ("address", address),
    ):
        value = (value or "").strip()
        current = getattr(customer, field)
        if not value or current == value:
            continue
        if current and not overwrite:
            customer.kept_details.append(field)
            continue
        setattr(customer, field, value)
        changed = True
    if changed:
        customer.save()
    return customer


def locked(pk, revision=None):
    booking = Booking.objects.select_for_update().get(pk=pk)
    if revision is not None and int(revision) != booking.revision:
        raise ValidationError(
            "Đơn vừa được cập nhật ở nơi khác (hoặc bấm 2 lần). Mở lại đơn để xem số mới nhất."
        )
    return booking


def bump(booking, **fields):
    for name, value in fields.items():
        setattr(booking, name, value)
    booking.revision += 1
    booking.save()


def pay(booking, user, kind, amount, method, reference="", note=""):
    amount = int(amount or 0)
    if amount <= 0:
        return None
    if amount > MAX_AMOUNT:
        raise ValidationError("Số tiền quá lớn.")
    if method not in dict(Payment.METHODS):
        raise ValidationError("Hình thức thanh toán không hợp lệ.")
    return Payment.objects.create(
        booking=booking,
        kind=kind,
        amount=amount,
        method=method,
        reference=(reference or "")[:60],
        note=(note or "")[:200],
        created_by=user,
    )


def lock_items(booking):
    """Lock the booking's items (in pk order, so two clerks cannot deadlock):
    two bookings competing for the last set cannot both pass the check."""
    item_ids = booking.lines.values_list("item_id", flat=True)
    list(Item.objects.select_for_update().filter(pk__in=item_ids).order_by("pk"))


def ensure_free(booking):
    lock_items(booking)
    problems = availability.conflicts(booking)
    if problems:
        raise ValidationError(availability.describe(problems))


@transaction.atomic
def save_booking(
    user,
    *,
    customer,
    pickup_date,
    return_date,
    lines,
    deposit_required=None,
    note="",
    booking=None,
    revision=None,
):
    """Create a booking or change one that has not been picked up yet.

    lines: [{"item", "quantity", "unit_price", "unit_security", "note"}]
    """
    if return_date < pickup_date:
        raise ValidationError("Ngày trả đồ phải sau hoặc bằng ngày lấy đồ.")
    if booking is None and pickup_date < timezone.localdate():
        raise ValidationError("Ngày lấy đồ không được trước hôm nay.")
    if not lines:
        raise ValidationError("Chọn ít nhất một bộ đồ cho thuê.")
    for line in lines:
        if not line["item"].active:
            raise ValidationError(f"{line['item']} đã ngừng cho thuê.")
        if line["quantity"] < 1:
            raise ValidationError("Số bộ phải từ 1 trở lên.")
    if booking is None:
        booking = Booking(created_by=user)
    else:
        booking = locked(booking.pk, revision)
        if booking.status not in EDITABLE:
            raise ValidationError("Đơn đã giao đồ hoặc đã đóng, không sửa được.")
    rental_total = sum(line["quantity"] * line["unit_price"] for line in lines)
    security_total = sum(line["quantity"] * line["unit_security"] for line in lines)
    if max(rental_total, security_total) > MAX_AMOUNT:
        raise ValidationError("Tổng tiền quá lớn.")
    # Left empty, the deposit follows the % in Settings (and is recomputed
    # whenever the lines change); typed in, it is kept as agreed.
    deposit = (
        default_deposit(rental_total) if deposit_required is None else deposit_required
    )
    booking.deposit_auto = deposit_required is None
    if deposit > rental_total:
        raise ValidationError("Tiền cọc giữ đồ không được lớn hơn tổng tiền thuê.")
    booking.customer = customer
    booking.pickup_date = pickup_date
    booking.return_date = return_date
    booking.rental_total = rental_total
    booking.security_total = security_total
    booking.deposit_required = deposit
    booking.note = (note or "")[:300]
    if booking.pk:
        bump(booking)
        booking.lines.all().delete()
    else:
        booking.save()
    BookingLine.objects.bulk_create(
        BookingLine(
            booking=booking,
            item=line["item"],
            quantity=line["quantity"],
            unit_price=line["unit_price"],
            unit_security=line["unit_security"],
            note=(line.get("note") or "")[:200],
        )
        for line in lines
    )
    position = money.position(booking)
    if position.rent_paid > booking.rental_total:
        raise ValidationError(
            "Khách đã trả nhiều hơn tổng tiền thuê mới; hoàn bớt tiền trước khi giảm giá."
        )
    # The deposit may have changed with the lines: hold the set only while the
    # money paid still covers it (same rule as record_deposit/void_payment).
    covered = booking.pk and position.rent_paid >= booking.deposit_required
    if booking.status == "reserved" and not covered:
        booking.status = "pending"
        booking.save(update_fields=["status"])
    elif booking.status == "reserved":
        ensure_free(booking)  # the set is held: the new dates must be free too
    elif booking.status == "pending" and covered and position.rent_paid > 0:
        lock_items(booking)
        if not availability.conflicts(booking):
            booking.status = "reserved"
            booking.reserved_at = timezone.now()
            booking.save(update_fields=["status", "reserved_at"])
    return booking


@transaction.atomic
def record_deposit(pk, user, *, amount, method, reference="", revision=None):
    """Deposit to hold the items (cash, transfer or the online QR)."""
    booking = locked(pk, revision)
    if booking.status not in EDITABLE:
        raise ValidationError("Chỉ ghi tiền cọc cho đơn chưa giao đồ.")
    position = money.position(booking)
    if amount <= 0:
        raise ValidationError("Số tiền cọc phải lớn hơn 0.")
    if position.rent_paid + amount > booking.rental_total:
        raise ValidationError(
            f"Vượt tổng tiền thuê: khách chỉ còn phải trả {money.vnd(position.rent_due)}."
        )
    becomes_reserved = (
        booking.status == "pending"
        and position.rent_paid + amount >= booking.deposit_required
    )
    if becomes_reserved:
        ensure_free(booking)
    pay(booking, user, "deposit", amount, method, reference)
    fields = {"customer_reported_paid_at": None}
    if becomes_reserved:
        fields.update(status="reserved", reserved_at=timezone.now())
    bump(booking, **fields)
    return booking


def late_days(booking, today=None):
    today = today or timezone.localdate()
    return max((today - booking.return_date).days, 0)


def suggested_late_fee(booking, today=None):
    """Days late × % of the rent per day (Settings), rounded up to 1.000 đ."""
    days = late_days(booking, today)
    percent = Settings.load().late_fee_percent
    if not days or not percent:
        return 0
    return round_up_thousand(booking.rental_total * percent * days / 100)


@transaction.atomic
def pickup(pk, user, *, rent_method, security_method, reference="", revision=None):
    """Hand the items over. The amounts are not typed: the rest of the rent
    and the whole security deposit are collected, exactly."""
    booking = locked(pk, revision)
    if booking.status not in EDITABLE:
        raise ValidationError("Đơn này không ở bước giao đồ.")
    today = timezone.localdate()
    if today < booking.pickup_date:
        booking.pickup_date = today  # early pickup: the earlier days must be free
    ensure_free(booking)
    position = money.position(booking)
    pay(booking, user, "rent", position.rent_due, rent_method, reference)
    pay(booking, user, "security", position.security_due, security_method, reference)
    bump(booking, status="out", picked_up_at=timezone.now())
    return booking


def _move(item, user, kind, quantity, *, booking=None, note=""):
    """Change the stock of an item (row locked) and write its stock card."""
    item = Item.objects.select_for_update().get(pk=item.pk)
    if kind == "add":
        item.quantity += quantity
    elif kind == "damage":
        if quantity > item.quantity - item.damaged:
            raise ValidationError(f"{item.code}: không đủ bộ lành để báo hỏng.")
        item.damaged += quantity
    elif kind == "repaired":
        if quantity > item.damaged:
            raise ValidationError(f"{item.code}: chỉ có {item.damaged} bộ đang hỏng.")
        item.damaged -= quantity
    elif kind == "lost":
        if quantity > item.quantity - item.damaged:
            raise ValidationError(f"{item.code}: số bộ mất lớn hơn số bộ đang có.")
        item.quantity -= quantity
    elif kind == "scrap":
        if quantity > item.damaged:
            raise ValidationError(f"{item.code}: chỉ thanh lý được bộ đang hỏng.")
        item.quantity -= quantity
        item.damaged -= quantity
    else:
        raise ValidationError("Loại điều chỉnh kho không hợp lệ.")
    item.save(update_fields=["quantity", "damaged"])
    return StockMove.objects.create(
        item=item,
        kind=kind,
        quantity=quantity,
        booking=booking,
        note=(note or "")[:200],
        created_by=user,
        total_after=item.quantity,
        damaged_after=item.damaged,
    )


@transaction.atomic
def adjust_stock(item_pk, user, *, kind, quantity, note=""):
    """Manager: sets bought, broken, repaired, lost in the shop, scrapped."""
    if quantity < 1:
        raise ValidationError("Số bộ phải từ 1 trở lên.")
    if kind in ("damage", "lost", "scrap") and not (note or "").strip():
        raise ValidationError("Ghi lý do (ví dụ: rách tay áo, mất khi giặt).")
    return _move(Item.objects.get(pk=item_pk), user, kind, quantity, note=note)


def _collect_and_refund(booking, user, *, method, owe, reference):
    """Fees come out of the security deposit first; the customer pays what is
    still missing (unless the shop lets them owe it); the rest of the
    security deposit goes back. Returns the new money position."""
    position = money.position(booking)
    if position.charges_due and position.security_held:
        pay(
            booking,
            user,
            "deduct",
            min(position.charges_due, position.security_held),
            "offset",
            note="Trừ phụ thu vào tiền thế chân",
        )
        position = money.position(booking)
    if not owe:
        pay(booking, user, "rent", position.rent_due, method, reference)
        pay(booking, user, "charge_paid", position.charges_due, method, reference)
        position = money.position(booking)
    if position.rent_due == 0 and position.charges_due == 0:
        pay(booking, user, "security_refund", position.security_held, method, reference)
    return money.position(booking)


@transaction.atomic
def return_items(
    pk,
    user,
    *,
    outcomes,
    charges,
    method="cash",
    owe=False,
    reference="",
    revision=None,
):
    """The customer brings the sets back.

    outcomes: {line_id: (ok, damaged, lost)} — must add up to the sets rented.
    charges: [(reason, amount, note)]; zero amounts are ignored.
    Broken sets go to repair, lost sets leave the stock (stock card lines).
    """
    booking = locked(pk, revision)
    if booking.status != "out":
        raise ValidationError("Đơn này không ở bước nhận lại đồ.")
    lines = list(booking.lines.select_related("item"))
    for line in lines:
        ok, damaged, lost = outcomes.get(line.pk, (line.quantity, 0, 0))
        if min(ok, damaged, lost) < 0 or ok + damaged + lost != line.quantity:
            raise ValidationError(
                f"{line.item.code}: số bộ trả tốt + hỏng + mất phải bằng {line.quantity}."
            )
        line.returned_ok, line.returned_damaged, line.lost = ok, damaged, lost
        line.save(update_fields=["returned_ok", "returned_damaged", "lost"])
        if damaged:
            _move(
                line.item,
                user,
                "damage",
                damaged,
                booking=booking,
                note="Khách trả hỏng",
            )
        if lost:
            _move(line.item, user, "lost", lost, booking=booking, note="Khách làm mất")
    for reason, amount, note in charges:
        if amount > 0:
            if reason not in dict(Charge.REASONS) or amount > MAX_AMOUNT:
                raise ValidationError("Phụ thu không hợp lệ.")
            Charge.objects.create(
                booking=booking,
                reason=reason,
                amount=amount,
                note=(note or "")[:200],
                created_by=user,
            )
    position = _collect_and_refund(
        booking, user, method=method, owe=owe, reference=reference
    )
    now = timezone.now()
    fields = {"returned_at": now, "status": "returned"}
    if position.settled:
        fields.update(status="closed", closed_at=now)
    bump(booking, **fields)
    return booking


@transaction.atomic
def settle(pk, user, *, method="cash", reference="", revision=None):
    """A returned booking where the customer still owed money: collect it,
    hand back what is left of the security deposit, close."""
    booking = locked(pk, revision)
    if booking.status != "returned":
        raise ValidationError("Đơn này không ở bước tất toán.")
    position = _collect_and_refund(
        booking, user, method=method, owe=False, reference=reference
    )
    if position.settled:
        bump(booking, status="closed", closed_at=timezone.now())
    else:
        bump(booking)
    return booking


@transaction.atomic
def cancel(pk, user, *, refund_amount, method, reason, revision=None):
    """Cancel before pickup; the shop decides how much of the deposit to refund."""
    booking = locked(pk, revision)
    if booking.status not in EDITABLE:
        raise ValidationError("Chỉ hủy được đơn chưa giao đồ.")
    if not (reason or "").strip():
        raise ValidationError("Ghi lý do hủy đơn.")
    position = money.position(booking)
    if refund_amount > position.rent_paid:
        raise ValidationError(
            f"Khách mới trả {money.vnd(position.rent_paid)}, không hoàn nhiều hơn số đó."
        )
    pay(booking, user, "refund", refund_amount, method, note="Hoàn tiền khi hủy đơn")
    bump(
        booking,
        status="cancelled",
        cancelled_at=timezone.now(),
        cancel_reason=reason.strip()[:300],
    )
    return booking


@transaction.atomic
def void_payment(payment_pk, user, *, reason):
    """Cancel a cash book line typed by mistake; it stays visible, crossed out."""
    payment = Payment.objects.select_for_update().get(pk=payment_pk)
    booking = locked(payment.booking_id)
    if payment.voided_at:
        raise ValidationError("Dòng này đã được hủy trước đó.")
    if not (reason or "").strip():
        raise ValidationError("Ghi lý do hủy dòng tiền.")
    payment.voided_at = timezone.now()
    payment.voided_by = user
    payment.void_reason = reason.strip()[:200]
    payment.save(update_fields=["voided_at", "voided_by", "void_reason"])
    position = money.position(booking)
    if min(position.rent_paid, position.security_held, position.charges_paid) < 0:
        raise ValidationError(
            "Hủy dòng này làm số tiền bị âm. Hãy hủy dòng hoàn tiền/cấn trừ liên quan trước."
        )
    fields = {}
    if booking.status == "reserved" and position.rent_paid < booking.deposit_required:
        fields["status"] = "pending"
    elif booking.status == "closed" and not position.settled:
        fields["status"] = "returned"
    bump(booking, **fields)
    return payment


@transaction.atomic
def customer_reported_paid(token):
    """The customer pressed "Tôi đã chuyển khoản" on the public page."""
    booking = Booking.objects.select_for_update().get(public_token=token)
    if booking.status not in EDITABLE:
        return booking
    now = timezone.now()
    last = booking.customer_reported_paid_at
    if last is None or (now - last).total_seconds() > 60:
        booking.customer_reported_paid_at = now
        booking.save(update_fields=["customer_reported_paid_at"])
    return booking

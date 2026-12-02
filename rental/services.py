"""Booking workflow. Every change of money or status goes through here.

pending (chờ cọc) → reserved (đã cọc, giữ đồ) → out (khách đang thuê)
→ returned (đã trả đồ, còn tiền chưa tất toán) → closed (hoàn tất)
pending/reserved → cancelled (đã hủy, hoàn một phần/toàn bộ/không hoàn cọc)
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from . import availability, money
from .models import Booking, BookingLine, Charge, Customer, Payment, Settings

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


def find_or_create_customer(user, *, name, phone, id_number="", address=""):
    phone = normalize_phone(phone)
    if len(phone) < 8:
        raise ValidationError("Số điện thoại khách chưa đúng.")
    customer = Customer.objects.filter(phone=phone).first()
    if customer is None:
        return Customer.objects.create(
            name=name.strip(),
            phone=phone,
            id_number=id_number.strip(),
            address=address.strip(),
            created_by=user,
        )
    changed = False
    for field, value in (
        ("name", name),
        ("id_number", id_number),
        ("address", address),
    ):
        value = (value or "").strip()
        if value and getattr(customer, field) != value:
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


def ensure_free(booking):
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
    deposit = (
        default_deposit(rental_total) if deposit_required is None else deposit_required
    )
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
    if booking.status == "reserved":
        ensure_free(booking)  # the set is held: the new dates must be free too
    if money.position(booking).rent_paid > booking.rental_total:
        raise ValidationError(
            "Khách đã trả nhiều hơn tổng tiền thuê mới; hoàn bớt tiền trước khi giảm giá."
        )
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


@transaction.atomic
def pickup(
    pk,
    user,
    *,
    rent_amount,
    rent_method,
    security_amount,
    security_method,
    reference="",
    revision=None,
):
    """Hand the items over: the rest of the rent and the whole security deposit."""
    booking = locked(pk, revision)
    if booking.status not in EDITABLE:
        raise ValidationError("Đơn này không ở bước giao đồ.")
    position = money.position(booking)
    if rent_amount != position.rent_due:
        raise ValidationError(
            f"Khi lấy đồ khách trả đủ tiền thuê còn lại: {money.vnd(position.rent_due)}."
        )
    if security_amount != position.security_due:
        raise ValidationError(
            f"Tiền thế chân phải đặt: {money.vnd(position.security_due)} "
            f"({money.vnd(booking.security_total)} cho cả đơn)."
        )
    today = timezone.localdate()
    if today < booking.pickup_date:
        booking.pickup_date = today  # early pickup: the earlier days must be free
    if booking.status == "pending" or booking.pickup_date == today:
        ensure_free(booking)
    pay(booking, user, "rent", rent_amount, rent_method, reference)
    pay(booking, user, "security", security_amount, security_method, reference)
    bump(booking, status="out", picked_up_at=timezone.now())
    return booking


def _settle_money(
    booking,
    user,
    *,
    use_security,
    collect_amount,
    collect_method,
    refund_amount,
    refund_method,
    reference,
):
    position = money.position(booking)
    if use_security and position.charges_due and position.security_held:
        pay(
            booking,
            user,
            "deduct",
            min(position.charges_due, position.security_held),
            "offset",
            note="Trừ phụ thu vào tiền thế chân",
        )
        position = money.position(booking)
    owed = position.rent_due + position.charges_due
    if collect_amount > owed:
        raise ValidationError(f"Khách chỉ còn thiếu {money.vnd(owed)}.")
    # Money collected now settles any unpaid rent first, then the extra fees.
    rent_part = min(collect_amount, position.rent_due)
    pay(booking, user, "rent", rent_part, collect_method, reference)
    pay(
        booking,
        user,
        "charge_paid",
        collect_amount - rent_part,
        collect_method,
        reference,
    )
    if refund_amount > position.security_held:
        raise ValidationError(
            f"Chỉ còn giữ {money.vnd(position.security_held)} tiền thế chân để hoàn."
        )
    pay(booking, user, "security_refund", refund_amount, refund_method, reference)
    return money.position(booking)


@transaction.atomic
def return_items(
    pk,
    user,
    *,
    charges,
    use_security=True,
    collect_amount=0,
    collect_method="cash",
    refund_amount=0,
    refund_method="cash",
    reference="",
    revision=None,
):
    """Items come back. charges: [(reason, amount, note)] with amount > 0."""
    booking = locked(pk, revision)
    if booking.status != "out":
        raise ValidationError("Đơn này không ở bước nhận lại đồ.")
    for reason, amount, note in charges:
        if amount > 0:
            if reason not in dict(Charge.REASONS) or amount > MAX_AMOUNT:
                raise ValidationError("Phụ thu không hợp lệ.")
            Charge.objects.create(
                booking=booking,
                reason=reason,
                amount=amount,
                note=note[:200],
                created_by=user,
            )
    position = _settle_money(
        booking,
        user,
        use_security=use_security,
        collect_amount=collect_amount,
        collect_method=collect_method,
        refund_amount=refund_amount,
        refund_method=refund_method,
        reference=reference,
    )
    now = timezone.now()
    fields = {"returned_at": now, "status": "returned"}
    if position.settled:
        fields.update(status="closed", closed_at=now)
    bump(booking, **fields)
    return booking


@transaction.atomic
def settle(
    pk,
    user,
    *,
    use_security=True,
    collect_amount=0,
    collect_method="cash",
    refund_amount=0,
    refund_method="cash",
    reference="",
    revision=None,
):
    """Finish a returned booking: collect what is owed, hand back the deposit."""
    booking = locked(pk, revision)
    if booking.status != "returned":
        raise ValidationError("Đơn này không ở bước tất toán.")
    position = _settle_money(
        booking,
        user,
        use_security=use_security,
        collect_amount=collect_amount,
        collect_method=collect_method,
        refund_amount=refund_amount,
        refund_method=refund_method,
        reference=reference,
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

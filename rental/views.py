"""Screens of the rental module (Cho thuê đồ)."""

import json
import re
from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from core.exporting import export_csv

from . import availability, money, reports, services, vietqr
from .access import can_manage, manage_required, use_required
from .banks import bank_name
from .forms import (
    BookingForm,
    CancelForm,
    CustomerForm,
    DepositForm,
    LineFormSet,
    PickupForm,
    ReturnForm,
    SettingsForm,
    SettleForm,
    VoidForm,
    item_choices,
)
from .models import Booking, Customer, Design, Item, Payment, Settings


def errors_of(exc):
    return " ".join(exc.messages) if hasattr(exc, "messages") else str(exc)


def date_range(request, default_days=None):
    today = timezone.localdate()
    first = (
        today.replace(day=1)
        if default_days is None
        else today - timedelta(default_days)
    )
    try:
        start = date.fromisoformat(request.GET.get("from") or str(first))
        end = date.fromisoformat(request.GET.get("to") or str(today))
        if start > end or (end - start).days > 366:
            raise ValueError
    except ValueError:
        start, end = first, today
        messages.error(request, "Khoảng ngày không hợp lệ (tối đa 366 ngày).")
    return start, end


def qr_for(booking, settings_row, amount):
    if not settings_row.online_ready or amount <= 0:
        return ""
    try:
        return vietqr.svg(
            vietqr.payload(
                settings_row.bank_bin,
                settings_row.bank_account,
                amount,
                booking.transfer_note,
            )
        )
    except ValueError:
        return ""


# ----- Dashboard -------------------------------------------------------------


@use_required
@require_GET
def dashboard(request):
    today = timezone.localdate()
    held = reports.holdings()
    open_rows = held["bookings"]
    agenda = {
        "reported": [
            (b, p)
            for b, p in open_rows
            if b.status == "pending" and b.customer_reported_paid_at
        ],
        "pickups": sorted(
            (
                (b, p)
                for b, p in open_rows
                if b.status in ("pending", "reserved")
                and b.pickup_date <= today + timedelta(1)
            ),
            key=lambda r: r[0].pickup_date,
        ),
        "returns": [
            (b, p) for b, p in open_rows if b.status == "out" and b.return_date == today
        ],
        "overdue": sorted(
            (
                (b, p)
                for b, p in open_rows
                if b.status == "out" and b.return_date < today
            ),
            key=lambda r: r[0].return_date,
        ),
        "settle": [(b, p) for b, p in open_rows if b.status == "returned"],
    }
    counts = {
        key: sum(1 for b, _ in open_rows if b.status == key)
        for key in ("pending", "reserved", "out", "returned")
    }
    month = None
    if can_manage(request.user):
        month = reports.period(today.replace(day=1), today)
    stock_rows = [r for r in availability.stock() if r["item"].active]
    stock = {
        key: sum(r[key] for r in stock_rows)
        for key in ("total", "ready", "out", "washing", "broken", "promised")
    }
    return render(
        request,
        "rental/dashboard.html",
        {
            "held": held,
            "agenda": agenda,
            "counts": counts,
            "month": month,
            "stock": stock,
            "shortages": [r for r in stock_rows if r["shortage"]],
            "today": today,
            "settings_row": Settings.load(),
        },
    )


# ----- Bookings --------------------------------------------------------------


@use_required
@require_GET
def bookings(request):
    rows = Booking.objects.select_related("customer").order_by("-id")
    status = request.GET.get("status", "")
    if status in dict(Booking.STATUSES):
        rows = rows.filter(status=status)
    if (customer := request.GET.get("customer", "")).isdigit() and len(customer) <= 18:
        rows = rows.filter(customer_id=int(customer))
    if q := request.GET.get("q", "").strip()[:60]:
        number = q.upper().removeprefix("TH-").removeprefix("TH")
        search = Q(customer__name__icontains=q) | Q(customer__phone__icontains=q)
        if number.isdigit() and len(number) <= 12:
            search |= Q(pk=int(number))
        rows = rows.filter(search)
    if request.GET.get("from") or request.GET.get("to"):
        start, end = date_range(request)
        rows = rows.filter(pickup_date__range=[start, end])
    if request.GET.get("export"):
        data = reports.positions(reports.with_money(rows[:20000]))
        return export_csv(
            "don-thue-do",
            [
                "Mã đơn",
                "Khách",
                "Điện thoại",
                "Ngày lấy",
                "Ngày trả",
                "Trạng thái",
                "Tiền thuê",
                "Đã trả tiền thuê",
                "Còn thiếu tiền thuê",
                "Thế chân",
                "Thế chân đang giữ",
                "Phụ thu",
                "Phụ thu còn thiếu",
            ],
            (
                (
                    b.code,
                    b.customer.name,
                    b.customer.phone,
                    b.pickup_date.isoformat(),
                    b.return_date.isoformat(),
                    b.get_status_display(),
                    b.rental_total,
                    p.rent_paid,
                    p.rent_due,
                    b.security_total,
                    p.security_held,
                    p.charges_total,
                    p.charges_due,
                )
                for b, p in data
            ),
        )
    page = Paginator(rows, 30).get_page(request.GET.get("page"))
    return render(
        request,
        "rental/bookings.html",
        {"page_obj": page, "statuses": Booking.STATUSES, "today": timezone.localdate()},
    )


def item_defaults(keep=()):
    """Default prices and the design's photo of every size, for the form."""
    covers = {
        design.pk: design.cover for design in Design.objects.prefetch_related("photos")
    }
    data = {}
    for item in Item.objects.filter(Q(active=True) | Q(pk__in=list(keep))):
        cover = covers.get(item.design_id)
        data[str(item.pk)] = {
            "price": item.rental_price,
            "security": item.security_deposit,
            "quantity": item.quantity,
            "photo": reverse("rental_photo", args=[cover.pk, "thumb"]) if cover else "",
        }
    return json.dumps(data)


def booking_form_page(request, booking=None):
    settings_row = Settings.load()
    keep = set(booking.lines.values_list("item_id", flat=True)) if booking else set()
    choices = item_choices(keep)
    line_kwargs = {"item_choices": choices, "keep": keep}
    if request.method == "POST":
        form = BookingForm(request.POST)
        lines = LineFormSet(request.POST, prefix="lines", form_kwargs=line_kwargs)
        if form.is_valid() and lines.is_valid():
            data = form.cleaned_data
            chosen = [line for f in lines.forms if (line := f.line())]
            try:
                customer = services.find_or_create_customer(
                    request.user,
                    name=data["customer_name"],
                    phone=data["customer_phone"],
                    id_number=data.get("customer_id_number", ""),
                    address=data.get("customer_address", ""),
                    # A new booking never rewrites an existing customer; editing
                    # a booking may still correct its customer's details.
                    overwrite=booking is not None,
                )
                saved = services.save_booking(
                    request.user,
                    customer=customer,
                    pickup_date=data["pickup_date"],
                    return_date=data["return_date"],
                    lines=chosen,
                    deposit_required=data.get("deposit_required"),
                    note=data.get("note", ""),
                    booking=booking,
                    revision=data.get("revision") if booking else None,
                )
            except ValidationError as exc:
                form.add_error(None, errors_of(exc))
            else:
                problems = availability.conflicts(saved)
                if problems and saved.status == "pending":
                    messages.warning(
                        request,
                        "Lưu ý: "
                        + availability.describe(problems)
                        + ". Đơn chỉ giữ được đồ khi nhận đủ cọc.",
                    )
                if customer.kept_details:
                    messages.warning(
                        request,
                        f"Số {customer.phone} đã có khách {customer.name}"
                        f"{' · CCCD ' + customer.id_number if customer.id_number else ''}."
                        " Đơn được gắn với khách này và thông tin cũ được giữ nguyên;"
                        " nếu cần đổi, vào Khách hàng để sửa.",
                    )
                messages.success(
                    request,
                    f"Đã lưu đơn {saved.code}. Tiền cọc giữ đồ: {money.vnd(saved.deposit_required)}.",
                )
                return redirect("rental_booking_detail", pk=saved.pk)
    else:
        if booking:
            initial = {
                "customer_name": booking.customer.name,
                "customer_phone": booking.customer.phone,
                "customer_id_number": booking.customer.id_number,
                "customer_address": booking.customer.address,
                "pickup_date": booking.pickup_date,
                "return_date": booking.return_date,
                "deposit_required": ""
                if booking.deposit_auto
                else f"{booking.deposit_required}",
                "note": booking.note,
                "revision": booking.revision,
            }
            line_initial = [
                {
                    "item": line.item,
                    "quantity": line.quantity,
                    "unit_price": f"{line.unit_price}",
                    "unit_security": f"{line.unit_security}",
                    "note": line.note,
                }
                for line in booking.lines.all()
            ]
        else:
            today = timezone.localdate()
            initial = {"pickup_date": today, "return_date": today + timedelta(2)}
            line_initial = []
        form = BookingForm(initial=initial)
        lines = LineFormSet(
            prefix="lines", initial=line_initial + [{}] * 3, form_kwargs=line_kwargs
        )
    return render(
        request,
        "rental/booking_form.html",
        {
            "form": form,
            "lines": lines,
            "booking": booking,
            "item_defaults": item_defaults(keep),
            "deposit_percent": settings_row.deposit_percent,
            "free_url": reverse("rental_free"),
            "washing_days": settings_row.prepare_days,
            "has_items": Item.objects.filter(active=True).exists(),
        },
    )


@use_required
def booking_new(request):
    return booking_form_page(request)


@use_required
def booking_edit(request, pk):
    booking = get_object_or_404(Booking.objects.select_related("customer"), pk=pk)
    if booking.status not in services.EDITABLE:
        messages.error(request, "Đơn đã giao đồ hoặc đã đóng, không sửa được.")
        return redirect("rental_booking_detail", pk=pk)
    return booking_form_page(request, booking)


@use_required
@require_GET
def booking_detail(request, pk):
    booking = get_object_or_404(
        Booking.objects.select_related("customer", "created_by"), pk=pk
    )
    payments = list(booking.payments.select_related("created_by", "voided_by"))
    charges = list(booking.charges.select_related("created_by"))
    position = money.position(booking, payments, charges)
    settings_row = Settings.load()
    today = timezone.localdate()
    late_days = (
        max((today - booking.return_date).days, 0) if booking.status == "out" else 0
    )
    revision = {"revision": booking.revision}
    lines = list(
        booking.lines.select_related("item__design").prefetch_related(
            "item__design__photos"
        )
    )
    steps = [
        ("pending", "Tạo đơn · chờ cọc"),
        ("reserved", "Đã cọc · giữ đồ"),
        ("out", "Khách đang thuê"),
        ("returned", "Đã trả đồ"),
        ("closed", "Hoàn tất"),
    ]
    order = [key for key, _ in steps]
    current = order.index(booking.status) if booking.status in order else -1
    late_fee = services.suggested_late_fee(booking) if booking.status == "out" else 0
    lost_fee = sum(line.unit_security for line in lines)  # per set lost, shown in JS
    problems = (
        availability.conflicts(booking) if booking.status in services.EDITABLE else []
    )
    return render(
        request,
        "rental/booking_detail.html",
        {
            "booking": booking,
            "lines": lines,
            "payments": payments,
            "charges": charges,
            "p": position,
            "late_days": late_days,
            "late_fee": late_fee,
            "late_percent": settings_row.late_fee_percent,
            "lost_fee": lost_fee,
            "steps": [
                {"label": label, "done": i < current, "now": i == current}
                for i, (_key, label) in enumerate(steps)
            ],
            "problems": availability.describe(problems) if problems else "",
            "can_manage": can_manage(request.user),
            "settings_row": settings_row,
            "public_url": request.build_absolute_uri(
                reverse("rental_public_pay", args=[booking.public_token])
            ),
            "qr": qr_for(booking, settings_row, position.deposit_due)
            if booking.status == "pending"
            else "",
            "deposit_form": DepositForm(
                initial={
                    **revision,
                    "amount": position.deposit_due or position.rent_due,
                    "method": "transfer",
                }
            ),
            "pickup_form": PickupForm(initial=revision),
            "return_form": ReturnForm(
                initial={**revision, "late_amount": late_fee or ""}
            ),
            "settle_form": SettleForm(initial=revision),
            "cancel_form": CancelForm(initial={**revision, "refund_amount": 0}),
        },
    )


def action(form_class, run):
    """POST helper: validate, run the service, report the result in plain words."""

    def view(request, pk):
        form = form_class(request.POST)
        if not form.is_valid():
            for errors in form.errors.values():
                for error in errors:
                    messages.error(request, error)
            return redirect("rental_booking_detail", pk=pk)
        try:
            text = run(request, pk, form.cleaned_data)
        except Booking.DoesNotExist:
            raise Http404 from None
        except ValidationError as exc:
            messages.error(request, errors_of(exc))
        else:
            messages.success(request, text)
        return redirect("rental_booking_detail", pk=pk)

    return view


def _deposit(request, pk, data):
    booking = services.record_deposit(
        pk,
        request.user,
        amount=data["amount"],
        method=data["method"],
        reference=data.get("reference", ""),
        revision=data["revision"],
    )
    state = (
        "Đã giữ đồ cho khách."
        if booking.status == "reserved"
        else "Chưa đủ cọc giữ đồ."
    )
    return f"Đã ghi nhận {money.vnd(data['amount'])} tiền cọc. {state}"


def _pickup(request, pk, data):
    booking = services.pickup(
        pk,
        request.user,
        rent_method=data["rent_method"],
        security_method=data["security_method"],
        reference=data.get("reference", ""),
        revision=data["revision"],
    )
    paid = [p for p in booking.payments.all() if p.kind in ("rent", "security")]
    total = sum(p.amount for p in paid if p.created_by_id == request.user.pk)
    return f"Đã giao đồ. Đã thu {money.vnd(total)} (tiền thuê còn lại + tiền thế chân)."


def outcomes_from(request, booking_pk):
    """{line_id: (ok, damaged, lost)} typed on the return form."""

    def number(name):
        raw = request.POST.get(name, "0").strip() or "0"
        if not raw.isdigit() or len(raw) > 4:
            raise ValidationError("Số bộ trả phải là số từ 0 trở lên.")
        return int(raw)

    return {
        line.pk: (
            number(f"ok_{line.pk}"),
            number(f"damaged_{line.pk}"),
            number(f"lost_{line.pk}"),
        )
        for line in Booking.objects.get(pk=booking_pk).lines.all()
    }


def _return(request, pk, data):
    booking = services.return_items(
        pk,
        request.user,
        outcomes=outcomes_from(request, pk),
        charges=ReturnForm.charges_from(data),
        method=data["method"],
        owe=data.get("owe", False),
        reference=data.get("reference", ""),
        revision=data["revision"],
    )
    position = money.position(booking)
    refunded = sum(
        p.amount
        for p in booking.payments.all()
        if p.kind == "security_refund" and p.voided_at is None
    )
    if booking.status == "closed":
        return f"Đã nhận lại đồ và tất toán. Hoàn cho khách {money.vnd(refunded)}."
    return (
        f"Đã nhận lại đồ. Khách còn nợ {money.vnd(position.rent_due + position.charges_due)}; "
        "thu xong bấm Tất toán."
    )


def _settle(request, pk, data):
    booking = services.settle(
        pk,
        request.user,
        method=data["method"],
        reference=data.get("reference", ""),
        revision=data["revision"],
    )
    return (
        "Đã tất toán đơn."
        if booking.status == "closed"
        else "Đã ghi nhận; đơn vẫn còn tiền chưa tất toán."
    )


def _cancel(request, pk, data):
    refund = data.get("refund_amount") or 0
    services.cancel(
        pk,
        request.user,
        refund_amount=refund,
        method=data["method"],
        reason=data["reason"],
        revision=data["revision"],
    )
    return f"Đã hủy đơn. Hoàn cho khách {money.vnd(refund)}."


booking_deposit = use_required(require_POST(action(DepositForm, _deposit)))
booking_pickup = use_required(require_POST(action(PickupForm, _pickup)))
booking_return = use_required(require_POST(action(ReturnForm, _return)))
booking_settle = use_required(require_POST(action(SettleForm, _settle)))
booking_cancel = manage_required(require_POST(action(CancelForm, _cancel)))


@manage_required
@require_POST
def payment_void(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    form = VoidForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Ghi lý do hủy dòng tiền.")
    else:
        try:
            services.void_payment(pk, request.user, reason=form.cleaned_data["reason"])
            messages.success(
                request, "Đã hủy dòng tiền ghi nhầm; dòng vẫn hiện (gạch ngang)."
            )
        except ValidationError as exc:
            messages.error(request, errors_of(exc))
    return redirect("rental_booking_detail", pk=payment.booking_id)


@use_required
@require_GET
def booking_print(request, pk):
    booking = get_object_or_404(Booking.objects.select_related("customer"), pk=pk)
    return render(
        request,
        "rental/print.html",
        {
            "booking": booking,
            "lines": booking.lines.select_related("item"),
            "p": money.position(booking),
            "charges": booking.charges.all(),
            "settings_row": Settings.load(),
            "printed_at": timezone.localtime(),
        },
    )


# ----- Customers and items ---------------------------------------------------


@use_required
@require_GET
def customers(request):
    rows = Customer.objects.annotate(count=Count("bookings")).order_by("name")
    if q := request.GET.get("q", "").strip()[:60]:
        rows = rows.filter(Q(name__icontains=q) | Q(phone__icontains=q))
    return render(
        request,
        "rental/customers.html",
        {"page_obj": Paginator(rows, 40).get_page(request.GET.get("page"))},
    )


@use_required
def customer_edit(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == "POST" and form.is_valid():
        form.instance.phone = services.normalize_phone(form.cleaned_data["phone"])
        form.save()
        messages.success(request, "Đã lưu thông tin khách.")
        return redirect("rental_customers")
    return render(
        request,
        "rental/simple_form.html",
        {
            "form": form,
            "title": "Sửa thông tin khách",
            "back": reverse("rental_customers"),
        },
    )


# ----- Money: cash book, reports, settings -----------------------------------


@manage_required
@require_GET
def cashbook(request):
    start, end = date_range(request)
    method = request.GET.get("method", "")
    kind = request.GET.get("kind", "")
    rows = reports.cash_rows(start, end, method, kind)
    if request.GET.get("export"):
        methods = dict(Payment.METHODS)
        kinds = dict(Payment.KINDS)
        return export_csv(
            f"so-quy-cho-thue-{start:%Y%m%d}-{end:%Y%m%d}",
            [
                "Thời điểm",
                "Mã đơn",
                "Khách",
                "Loại",
                "Hình thức",
                "Tiền vào",
                "Tiền ra",
                "Mã giao dịch",
                "Người ghi",
                "Đã hủy dòng",
                "Lý do hủy",
            ],
            (
                (
                    timezone.localtime(r.created_at).strftime("%d/%m/%Y %H:%M"),
                    r.booking.code,
                    r.booking.customer.name,
                    kinds[r.kind],
                    methods[r.method],
                    max(money.cash_effect(r), 0),
                    max(-money.cash_effect(r), 0),
                    r.reference,
                    r.created_by.get_username(),
                    "Có" if r.voided_at else "",
                    r.void_reason,
                )
                for r in rows
            ),
        )
    rows = list(rows)
    for row in rows:
        row.effect = money.cash_effect(row)
    return render(
        request,
        "rental/cashbook.html",
        {
            "rows": rows,
            "summary": reports.cash_summary(rows),
            "start": start,
            "end": end,
            "methods": Payment.METHODS,
            "kinds": Payment.KINDS,
        },
    )


@manage_required
@require_GET
def report(request):
    start, end = date_range(request)
    data = reports.period(start, end)
    if request.GET.get("export"):
        return export_csv(
            f"bao-cao-cho-thue-{start:%Y%m%d}-{end:%Y%m%d}",
            ["Ngày", "Tiền vào", "Tiền ra", "Chênh lệch"],
            (
                (d["day"].isoformat(), d["in"], d["out"], d["net"])
                for d in data["daily"]
            ),
        )
    return render(
        request,
        "rental/reports.html",
        {"data": data, "held": reports.holdings(), "start": start, "end": end},
    )


@manage_required
def settings_page(request):
    settings_row = Settings.load()
    form = SettingsForm(request.POST or None, instance=settings_row)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Đã lưu cài đặt cho thuê.")
        return redirect("rental_settings")
    preview = ""
    if settings_row.online_ready:
        try:
            preview = vietqr.svg(
                vietqr.payload(
                    settings_row.bank_bin,
                    settings_row.bank_account,
                    1000,
                    "KIEM TRA QR",
                )
            )
        except ValueError:
            preview = ""
    return render(
        request,
        "rental/settings.html",
        {
            "form": form,
            "preview": preview,
            "bank": bank_name(settings_row.bank_bin),
            "settings_row": settings_row,
        },
    )


# ----- Public page for the customer (no login) -------------------------------


def public_booking(token):
    if not token or len(token) > 40:
        raise Http404
    return get_object_or_404(
        Booking.objects.select_related("customer"), public_token=token
    )


def masked(customer):
    """Given name and the last 3 digits only: the link may be forwarded."""
    words = re.sub(r"\(.*?\)", " ", customer.name).split()
    first = words[-1] if words else ""
    return f"{first} · ***{customer.phone[-3:]}" if customer.phone else first


@require_GET
def public_pay(request, token):
    booking = public_booking(token)
    settings_row = Settings.load()
    position = money.position(booking)
    response = render(
        request,
        "rental/public_pay.html",
        {
            "booking": booking,
            "who": masked(booking.customer),
            "lines": booking.lines.select_related("item__design").prefetch_related(
                "item__design__photos"
            ),
            "p": position,
            "settings_row": settings_row,
            "bank": bank_name(settings_row.bank_bin),
            "qr": qr_for(booking, settings_row, position.deposit_due)
            if booking.status == "pending"
            else "",
        },
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


@require_POST
def public_paid(request, token):
    booking = public_booking(token)
    services.customer_reported_paid(booking.public_token)
    return redirect(
        reverse("rental_public_pay", args=[booking.public_token]) + "?bao=1"
    )

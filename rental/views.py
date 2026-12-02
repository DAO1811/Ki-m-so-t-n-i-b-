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
    ItemForm,
    LineFormSet,
    PickupForm,
    ReturnForm,
    SettingsForm,
    SettleForm,
    VoidForm,
)
from .models import Booking, Customer, Item, Payment, Settings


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
    return render(
        request,
        "rental/dashboard.html",
        {
            "held": held,
            "agenda": agenda,
            "counts": counts,
            "month": month,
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


def item_defaults():
    return json.dumps(
        {
            str(item.pk): {
                "price": item.rental_price,
                "security": item.security_deposit,
                "quantity": item.quantity,
            }
            for item in Item.objects.filter(active=True)
        }
    )


def booking_form_page(request, booking=None):
    settings_row = Settings.load()
    if request.method == "POST":
        form = BookingForm(request.POST)
        lines = LineFormSet(request.POST, prefix="lines")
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
                "deposit_required": f"{booking.deposit_required}",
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
        lines = LineFormSet(prefix="lines", initial=line_initial + [{}] * 3)
    return render(
        request,
        "rental/booking_form.html",
        {
            "form": form,
            "lines": lines,
            "booking": booking,
            "item_defaults": item_defaults(),
            "deposit_percent": settings_row.deposit_percent,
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
    refundable_after_fees = max(position.security_held - position.charges_due, 0)
    revision = {"revision": booking.revision}
    return render(
        request,
        "rental/booking_detail.html",
        {
            "booking": booking,
            "lines": booking.lines.select_related("item"),
            "payments": payments,
            "charges": charges,
            "p": position,
            "late_days": late_days,
            "can_manage": can_manage(request.user),
            "settings_row": settings_row,
            "public_url": request.build_absolute_uri(
                reverse("rental_public_pay", args=[booking.public_token])
            ),
            "qr": qr_for(booking, settings_row, position.deposit_due)
            if booking.status in services.EDITABLE
            else "",
            "deposit_form": DepositForm(
                initial={
                    **revision,
                    "amount": position.deposit_due or position.rent_due,
                    "method": "transfer",
                }
            ),
            "pickup_form": PickupForm(
                initial={
                    **revision,
                    "rent_amount": position.rent_due,
                    "security_amount": position.security_due,
                }
            ),
            "return_form": ReturnForm(
                initial={
                    **revision,
                    "use_security": True,
                    "refund_amount": refundable_after_fees,
                }
            ),
            "settle_form": SettleForm(
                initial={
                    **revision,
                    "use_security": True,
                    "collect_amount": max(
                        position.rent_due
                        + position.charges_due
                        - position.security_held,
                        0,
                    ),
                    "refund_amount": refundable_after_fees,
                }
            ),
            "cancel_form": CancelForm(initial={**revision, "refund_amount": 0}),
            "void_form": VoidForm(),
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
    services.pickup(
        pk,
        request.user,
        rent_amount=data.get("rent_amount") or 0,
        rent_method=data["rent_method"],
        security_amount=data.get("security_amount") or 0,
        security_method=data["security_method"],
        reference=data.get("reference", ""),
        revision=data["revision"],
    )
    return "Đã giao đồ: thu đủ tiền thuê và tiền thế chân."


def _return(request, pk, data):
    booking = services.return_items(
        pk,
        request.user,
        charges=ReturnForm.charges_from(data),
        use_security=data.get("use_security", False),
        collect_amount=data.get("collect_amount") or 0,
        collect_method=data["collect_method"],
        refund_amount=data.get("refund_amount") or 0,
        refund_method=data["refund_method"],
        reference=data.get("reference", ""),
        revision=data["revision"],
    )
    if booking.status == "closed":
        return "Đã nhận lại đồ và tất toán xong."
    return "Đã nhận lại đồ. Đơn còn tiền chưa tất toán (xem phần tiền)."


def _settle(request, pk, data):
    booking = services.settle(
        pk,
        request.user,
        use_security=data.get("use_security", False),
        collect_amount=data.get("collect_amount") or 0,
        collect_method=data["collect_method"],
        refund_amount=data.get("refund_amount") or 0,
        refund_method=data["refund_method"],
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


@use_required
@require_GET
def items(request):
    rows = Item.objects.order_by("-active", "code")
    if q := request.GET.get("q", "").strip()[:60]:
        rows = rows.filter(
            Q(code__icontains=q) | Q(name__icontains=q) | Q(category__icontains=q)
        )
    return render(
        request,
        "rental/items.html",
        {
            "page_obj": Paginator(rows, 40).get_page(request.GET.get("page")),
            "can_manage": can_manage(request.user),
        },
    )


@manage_required
def item_form(request, pk=None):
    item = get_object_or_404(Item, pk=pk) if pk else None
    form = ItemForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(
            request, "Đã lưu đồ cho thuê. Giá và thế chân vẫn sửa được trong từng đơn."
        )
        return redirect("rental_items")
    return render(
        request,
        "rental/simple_form.html",
        {
            "form": form,
            "title": "Sửa đồ cho thuê" if item else "Thêm đồ cho thuê",
            "back": reverse("rental_items"),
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
            "lines": booking.lines.select_related("item"),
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

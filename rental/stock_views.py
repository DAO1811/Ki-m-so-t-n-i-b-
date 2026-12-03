"""Kho đồ: how many sets of each design, and where they are right now."""

from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import availability, services
from .access import can_manage, manage_required, use_required
from .forms import ItemForm, StockForm
from .models import Item, StockMove


def asked_range(request):
    """(start, end) typed on the page, or None; at most 92 days."""
    try:
        start = date.fromisoformat(request.GET.get("from", ""))
        end = date.fromisoformat(request.GET.get("to", "") or request.GET["from"])
    except (KeyError, ValueError):
        return None
    if end < start or (end - start).days > 92:
        return None
    return start, end


@use_required
@require_GET
def inventory(request):
    items = Item.objects.order_by("-active", "code")
    if q := request.GET.get("q", "").strip()[:60]:
        items = items.filter(
            Q(code__icontains=q) | Q(name__icontains=q) | Q(category__icontains=q)
        )
    rows = availability.stock(items)
    span = asked_range(request)
    if span:
        free = availability.free_map(*span)
        for row in rows:
            row["free_span"] = free.get(row["item"].pk, (0, 0))[0]
    totals = {
        key: sum(row[key] for row in rows if row["item"].active)
        for key in ("total", "ready", "out", "washing", "broken", "promised")
    }
    return render(
        request,
        "rental/inventory.html",
        {
            "rows": rows,
            "totals": totals,
            "span": span,
            "shortages": [r for r in rows if r["shortage"]],
            "can_manage": can_manage(request.user),
            "washing_days": availability.washing_days(),
        },
    )


@use_required
@require_GET
def item_detail(request, pk):
    item = get_object_or_404(Item, pk=pk)
    (row,) = availability.stock([item])
    upcoming = sorted(
        availability.busy_ranges([item.pk]).get(item.pk, []), key=lambda r: r[0]
    )
    return render(
        request,
        "rental/item_detail.html",
        {
            "item": item,
            "row": row,
            "upcoming": upcoming,
            "moves": StockMove.objects.filter(item=item).select_related(
                "created_by", "booking"
            )[:100],
            "form": StockForm(),
            "can_manage": can_manage(request.user),
        },
    )


@manage_required
@require_POST
def stock_adjust(request, pk):
    form = StockForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Chọn việc và số bộ hợp lệ.")
        return redirect("rental_item_detail", pk=pk)
    data = form.cleaned_data
    try:
        move = services.adjust_stock(
            pk,
            request.user,
            kind=data["kind"],
            quantity=data["quantity"],
            note=data.get("note", ""),
        )
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(
            request,
            f"Đã ghi thẻ kho: {move.get_kind_display()} {move.quantity} bộ. "
            f"Còn {move.total_after} bộ, {move.damaged_after} bộ đang hỏng.",
        )
        (row,) = availability.stock([move.item])
        if row["shortage"]:
            day, missing = row["shortage"]
            messages.warning(
                request,
                f"Thiếu {missing} bộ cho các đơn đã cọc ngày {day:%d/%m/%Y}: "
                "đổi đồ khác hoặc báo khách.",
            )
    return redirect("rental_item_detail", pk=pk)


@manage_required
def item_form(request, pk=None):
    item = get_object_or_404(Item, pk=pk) if pk else None
    form = ItemForm(request.POST or None, instance=item)
    if request.method == "POST" and form.is_valid():
        if item is None:
            sets = form.cleaned_data["quantity"]
            saved = form.save(commit=False)
            saved.quantity = 0
            saved.save()
            if sets:
                services.adjust_stock(
                    saved.pk, request.user, kind="add", quantity=sets, note="Bộ ban đầu"
                )
        else:
            saved = form.save()
        messages.success(request, "Đã lưu đồ cho thuê.")
        return redirect("rental_item_detail", pk=saved.pk)
    return render(
        request,
        "rental/simple_form.html",
        {
            "form": form,
            "title": "Sửa thông tin đồ" if item else "Thêm đồ cho thuê",
            "back": reverse("rental_items"),
            "hint": "Số bộ thay đổi qua thẻ kho của từng đồ (nhập thêm, hỏng, sửa xong, mất)."
            if item
            else "Giá thuê và tiền thế chân là giá gợi ý; mỗi đơn sửa được theo thỏa thuận.",
        },
    )


@use_required
@require_GET
def free_api(request):
    """Free sets per item for the booking form: ?from=&to=&exclude="""
    span = asked_range(request)
    if not span:
        return JsonResponse({"items": {}})
    exclude = request.GET.get("exclude", "")
    exclude = int(exclude) if exclude.isdigit() and len(exclude) <= 18 else None
    today = timezone.localdate()
    if span[0] < today - timedelta(days=1):
        return JsonResponse({"items": {}})
    data = availability.free_map(*span, exclude=exclude)
    return JsonResponse(
        {"items": {str(pk): {"free": f, "usable": u} for pk, (f, u) in data.items()}}
    )

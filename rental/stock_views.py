"""Kho đồ: how many sets of each design and size, and where they are now."""

from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import availability, designs, services
from .access import can_manage, manage_required, use_required
from .forms import StockForm
from .models import Design, Item, StockMove

STOCK_KEYS = ("total", "ready", "out", "washing", "broken", "promised")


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


def grouped(rows):
    """Rows of availability.stock() grouped by design: one block per design
    (its photo, name, prices, totals), its sizes S..XXXL underneath."""
    groups = {}
    for row in rows:
        item = row["item"]
        key = ("design", item.design_id) if item.design_id else ("item", item.pk)
        groups.setdefault(key, {"design": item.design, "rows": []})["rows"].append(row)
    result = []
    for group in groups.values():
        group["rows"].sort(key=lambda r: (r["item"].size_rank, r["item"].code))
        group["sum"] = {
            key: sum(r[key] for r in group["rows"])
            for key in STOCK_KEYS + ("free_span",)
            if key in group["rows"][0]
        }
        first = group["rows"][0]["item"]
        group["active"] = group["design"].active if group["design"] else first.active
        group["sort"] = (not group["active"], (group["design"] or first).code)
        result.append(group)
    return sorted(result, key=lambda g: g["sort"])


@use_required
@require_GET
def inventory(request):
    found = Design.objects.all()
    items = Item.objects.select_related("design")
    if q := request.GET.get("q", "").strip()[:60]:
        found = found.filter(
            Q(code__icontains=q)
            | Q(name__icontains=q)
            | Q(category__icontains=q)
            | Q(color__icontains=q)
        )
        items = items.filter(
            Q(design__in=found)
            | Q(design__isnull=True, code__icontains=q)
            | Q(design__isnull=True, name__icontains=q)
        )
    found = list(found.prefetch_related("photos").order_by("-active", "code"))
    rows = availability.stock(items)
    span = asked_range(request)
    if span:
        free = availability.free_map(*span)
        for row in rows:
            row["free_span"] = free.get(row["item"].pk, (0, 0))[0]
    covers = {design.pk: design.cover for design in found}
    groups = grouped(rows)
    for group in groups:
        group["cover"] = covers.get(group["design"].pk) if group["design"] else None
    with_sizes = {g["design"].pk for g in groups if g["design"]}
    totals = {
        key: sum(row[key] for row in rows if row["item"].active) for key in STOCK_KEYS
    }
    return render(
        request,
        "rental/inventory.html",
        {
            "groups": groups,
            "empty_designs": [d for d in found if d.pk not in with_sizes],
            "totals": totals,
            "designs": len(with_sizes),
            "span": span,
            "shortages": [r for r in rows if r["shortage"]],
            "can_manage": can_manage(request.user),
            "washing_days": availability.washing_days(),
        },
    )


@use_required
@require_GET
def item_detail(request, pk):
    item = get_object_or_404(Item.objects.select_related("design"), pk=pk)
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
            "cover": item.design.cover if item.design else None,
            "siblings": designs.sizes_of(item.design) if item.design else [],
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
def item_new(request):
    """Old link "Thêm đồ": a new item is now a design with its sizes."""
    return redirect("rental_design_new")


@manage_required
def item_edit(request, pk):
    """Old link "Sửa thông tin đồ": name and prices belong to the design."""
    item = get_object_or_404(Item, pk=pk)
    if item.design_id:
        return redirect("rental_design_edit", pk=item.design_id)
    messages.error(request, "Đồ này chưa thuộc mẫu nào.")
    return redirect("rental_item_detail", pk=pk)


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

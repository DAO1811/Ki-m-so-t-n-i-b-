"""Mẫu đồ: photos (kept in the connected Google Drive) and sizes S..XXXL."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from . import availability, designs, photos
from .access import can_manage, manage_required, use_required
from .forms import DesignForm, PhotoForm, SizeForm
from .models import Booking, Design, DesignPhoto, Item

STOCK_KEYS = ("total", "ready", "out", "washing", "broken", "promised")


def errors_of(exc):
    return " ".join(exc.messages) if hasattr(exc, "messages") else str(exc)


def upload_photos(request, design, files):
    """Each photo on its own: a bad file never loses the good ones."""
    saved = 0
    for upload in files:
        try:
            photos.add(design, request.user, upload)
        except ValidationError as exc:
            messages.error(request, f"Ảnh “{upload.name[:60]}”: {errors_of(exc)}")
        else:
            saved += 1
    if saved:
        messages.success(request, f"Đã lưu {saved} ảnh vào {photos.where()}.")
    return saved


@use_required
@require_GET
def design_detail(request, pk):
    design = get_object_or_404(Design.objects.prefetch_related("photos"), pk=pk)
    sizes = designs.sizes_of(design)
    rows = availability.stock(sizes)
    manage = can_manage(request.user)
    return render(
        request,
        "rental/design_detail.html",
        {
            "design": design,
            "gallery": list(design.photos.all()),
            "rows": rows,
            "totals": {key: sum(row[key] for row in rows) for key in STOCK_KEYS},
            "shortages": [row for row in rows if row["shortage"]],
            "can_manage": manage,
            "photo_form": PhotoForm() if manage else None,
            "size_form": SizeForm(design=design) if manage else None,
            "max_photos": photos.MAX_PHOTOS,
            "stored_in": photos.where(),
            "can_store": photos.can_store(),
            "washing_days": availability.washing_days(),
        },
    )


@manage_required
def design_form(request, pk=None):
    design = get_object_or_404(Design, pk=pk) if pk else None
    form = DesignForm(request.POST or None, request.FILES or None, instance=design)
    if request.method == "POST" and form.is_valid():
        try:
            saved = designs.save_design(
                request.user,
                fields=form.design_fields(),
                sizes=form.sizes(),
                design=design,
            )
        except ValidationError as exc:
            form.add_error(None, errors_of(exc))
        else:
            messages.success(
                request,
                f"Đã lưu mẫu {saved.code} · {saved.name}."
                + (
                    ""
                    if design is None
                    else " Giá và tên mới áp dụng cho đơn tạo sau; đơn cũ giữ giá đã thỏa thuận."
                ),
            )
            upload_photos(request, saved, form.cleaned_data.get("photos") or [])
            return redirect("rental_design_detail", pk=saved.pk)
    existing = []
    if design:
        existing = [
            (row["item"], row["total"])
            for row in availability.stock(designs.sizes_of(design))
        ]
    return render(
        request,
        "rental/design_form.html",
        {
            "form": form,
            "design": design,
            "existing": existing,
            "max_photos": photos.MAX_PHOTOS,
            "stored_in": photos.where(),
            "can_store": photos.can_store(),
        },
    )


@manage_required
@require_POST
def design_photos(request, pk):
    design = get_object_or_404(Design, pk=pk)
    form = PhotoForm(request.POST, request.FILES)
    if form.is_valid():
        upload_photos(request, design, form.cleaned_data["photos"])
    else:
        messages.error(
            request,
            " ".join(e for errors in form.errors.values() for e in errors)
            or "Chọn ảnh để tải lên.",
        )
    return redirect(reverse("rental_design_detail", args=[pk]) + "#anh")


@manage_required
@require_POST
def photo_delete(request, pk, photo_pk):
    try:
        photos.remove(pk, photo_pk)
    except (ValidationError, Design.DoesNotExist) as exc:
        messages.error(request, errors_of(exc))
    else:
        messages.success(
            request, "Đã gỡ ảnh khỏi mẫu. Tệp gốc vẫn giữ trong Drive để đối chiếu."
        )
    return redirect(reverse("rental_design_detail", args=[pk]) + "#anh")


@manage_required
@require_POST
def photo_cover(request, pk, photo_pk):
    try:
        photos.make_cover(pk, photo_pk)
    except (ValidationError, Design.DoesNotExist) as exc:
        messages.error(request, errors_of(exc))
    else:
        messages.success(request, "Đã đổi ảnh đại diện của mẫu.")
    return redirect(reverse("rental_design_detail", args=[pk]) + "#anh")


@manage_required
@require_POST
def size_add(request, pk):
    design = get_object_or_404(Design, pk=pk)
    form = SizeForm(request.POST, design=design)
    if not form.is_valid():
        messages.error(request, "Chọn size chưa có và số bộ từ 1 trở lên.")
        return redirect("rental_design_detail", pk=pk)
    try:
        item = designs.add_size(
            pk,
            request.user,
            size=form.cleaned_data["size"],
            sets=form.cleaned_data["sets"],
        )
    except ValidationError as exc:
        messages.error(request, errors_of(exc))
    else:
        messages.success(
            request, f"Đã thêm size {item.size}: {item.quantity} bộ (ghi thẻ kho)."
        )
    return redirect("rental_design_detail", pk=pk)


def image_response(photo, name, cache_control):
    try:
        data = photos.variant(photo, name)
    except ValidationError as exc:  # Drive not reachable / file changed
        return HttpResponse(
            errors_of(exc), status=503, content_type="text/plain; charset=utf-8"
        )
    response = HttpResponse(data, content_type="image/jpeg")
    response["Cache-Control"] = cache_control
    response["X-Content-Type-Options"] = "nosniff"
    return response


def photo_of(**lookup):
    return get_object_or_404(
        DesignPhoto.objects.select_related("file").defer("file__data"), **lookup
    )


@use_required
@require_GET
def photo_file(request, pk, name):
    if name not in ("thumb", "medium", "full"):
        raise Http404
    # A photo never changes for a given link (a new photo is a new link).
    return image_response(photo_of(pk=pk), name, "private, max-age=604800, immutable")


@require_GET
def public_photo(request, token, pk):
    """Photos on the customer's deposit page: only the designs of that booking."""
    if not token or len(token) > 40:
        raise Http404
    booking = get_object_or_404(Booking, public_token=token)
    designs_of_booking = Item.objects.filter(
        pk__in=booking.lines.values("item_id")
    ).values("design_id")
    response = image_response(
        photo_of(pk=pk, design_id__in=designs_of_booking),
        "medium" if request.GET.get("lon") else "thumb",
        "private, max-age=3600",
    )
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response

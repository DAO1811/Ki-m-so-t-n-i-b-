"""Mẫu đồ: one design (name, prices, photos) rented in sizes S..XXXL.

Each size is an Item: the unit that is counted on the stock card, reserved
and rented. The design's name, prices and status are copied to its sizes, so
new bookings start from them; bookings already made keep their own prices.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import SIZE_ORDER, SIZES, Design, Item
from .services import _move

COPIED = ("name", "category", "color", "rental_price", "security_deposit", "active")
MAX_SETS = 500


def item_code(design_code, size):
    return f"{design_code}-{size}" if size else design_code


def sizes_of(design):
    """The design's sizes in S..XXXL order."""
    return sorted(design.sizes.all(), key=lambda item: (item.size_rank, item.code))


def _check(sizes):
    clean = {}
    for size, sets in (sizes or {}).items():
        if size not in SIZE_ORDER:
            raise ValidationError("Size chỉ chọn từ S đến XXXL.")
        sets = int(sets or 0)
        if sets < 0 or sets > MAX_SETS:
            raise ValidationError(f"Số bộ mỗi size từ 0 đến {MAX_SETS}.")
        if sets:
            clean[size] = sets
    return clean


def _new_size(design, user, size, sets):
    code = item_code(design.code, size)
    if Item.objects.filter(code=code).exists():
        raise ValidationError(f"Mã {code} đã dùng cho đồ khác; đổi mã mẫu.")
    item = Item.objects.create(
        design=design,
        code=code,
        size=size,
        quantity=0,
        damaged=0,
        **{field: getattr(design, field) for field in COPIED},
    )
    _move(item, user, "add", sets, note="Bộ ban đầu")
    return item


def _rename(design):
    """The design code changed: its sizes follow (AD-DO-M → AO-DO-M)."""
    items = list(design.sizes.all())
    for item in items:
        code = item_code(design.code, item.size)
        if Item.objects.filter(code=code).exclude(design=design).exists():
            raise ValidationError(f"Mã {code} đã dùng cho đồ khác; chọn mã mẫu khác.")
    for item in items:  # two steps: never two rows with the same code
        Item.objects.filter(pk=item.pk).update(code=f"~{item.pk}")
    for item in items:
        Item.objects.filter(pk=item.pk).update(code=item_code(design.code, item.size))


@transaction.atomic
def save_design(user, *, fields, sizes=None, design=None):
    """Create or change a design.

    fields: code, name, category, color, rental_price, security_deposit,
    active, note. sizes: {"S": sets, ...} for sizes to add (0 = not stocked);
    a new design needs at least one size.
    """
    sizes = _check(sizes)
    if design is None:
        if not sizes:
            raise ValidationError("Nhập số bộ cho ít nhất một size (S đến XXXL).")
        design = Design.objects.create(**fields)
    else:
        design = Design.objects.select_for_update().get(pk=design.pk)
        old_code = design.code
        for name, value in fields.items():
            setattr(design, name, value)
        design.save()
        if design.code != old_code:
            _rename(design)
        taken = set(design.sizes.values_list("size", flat=True)) & set(sizes)
        if taken:
            raise ValidationError(
                f"Size {', '.join(sorted(taken, key=SIZE_ORDER.get))} đã có; "
                "thêm bộ cho size đó qua thẻ kho."
            )
        design.sizes.update(**{field: getattr(design, field) for field in COPIED})
    for size in sorted(sizes, key=SIZE_ORDER.get):
        _new_size(design, user, size, sizes[size])
    return design


@transaction.atomic
def add_size(design_pk, user, *, size, sets):
    """A size the design did not have yet, with its first sets."""
    design = Design.objects.select_for_update().get(pk=design_pk)
    if size not in SIZE_ORDER:
        raise ValidationError("Size chỉ chọn từ S đến XXXL.")
    if not 1 <= int(sets or 0) <= MAX_SETS:
        raise ValidationError(f"Số bộ từ 1 đến {MAX_SETS}.")
    if design.sizes.filter(size=size).exists():
        raise ValidationError(
            f"Mẫu đã có size {size}; thêm bộ qua thẻ kho của size đó."
        )
    return _new_size(design, user, size, int(sets))


def missing_sizes(design):
    taken = set(design.sizes.values_list("size", flat=True)) if design.pk else set()
    return [(code, label) for code, label in SIZES if code not in taken]

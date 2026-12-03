"""Photos of rental designs, kept in the company's connected Google Drive.

Owner request 03/12/2026: "phần ảnh này lưu lên folder drive đã kết nối".
This is the only place the rental module touches the software's private
file service (inventory.media / inventory.drive): checking and resizing the
upload (JPG/PNG/WebP, max 8 MB, longest side 1600 px, location data
removed), storing it under "Cho thuê đồ/<mã mẫu · tên mẫu>" in the
connected Drive folder, and reading it back. Moving the module to its own
software means replacing this file only.

Small copies for the screens are cached on the server's disk (never in the
database): the first view reads the photo from Drive, later views are fast.
"""

import tempfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.cache.backends.filebased import FileBasedCache
from django.core.exceptions import ValidationError
from django.db import transaction
from PIL import Image

from .models import Design, DesignPhoto

MAX_PHOTOS = 8
VARIANTS = {"thumb": 360, "medium": 900}
cache = FileBasedCache(
    str(Path(tempfile.gettempdir()) / "dhd-rental-photos"),
    {"TIMEOUT": 14 * 24 * 3600, "OPTIONS": {"MAX_ENTRIES": 2000}},
)


def where():
    """Plain words for the place photos are saved (shown after an upload)."""
    if settings.PRIVATE_MEDIA_PROVIDER == "drive":
        return "Google Drive đã kết nối (thư mục “Cho thuê đồ”)"
    return "database của bản chạy thử trên máy (không nối Drive)"


def can_store():
    """False on the online test copy: it has no Drive and keeps no files
    (same rule as inventory.media.store_file), so its pages say so upfront."""
    return settings.PRIVATE_MEDIA_PROVIDER == "drive" or settings.DEBUG


def add(design, user, upload):
    """Check, store on Drive and attach one photo. The same photo twice is
    kept once. Raises ValidationError with a plain message."""
    from inventory.media import validate_upload

    validated = validate_upload(upload, photo=True)  # before any lock
    return _attach(design.pk, user, validated)


@transaction.atomic
def _attach(design_pk, user, validated):
    from inventory.media import store_file

    design = Design.objects.select_for_update().get(pk=design_pk)
    digest = sha256(validated[0]).hexdigest()
    existing = design.photos.filter(file__sha256=digest).first()
    if existing:
        return existing
    if design.photos.count() >= MAX_PHOTOS:
        raise ValidationError(f"Mỗi mẫu tối đa {MAX_PHOTOS} ảnh; gỡ bớt ảnh cũ trước.")
    file = store_file(
        validated,
        {
            "kind": "rental",
            "key": str(design.pk),
            "name": f"{design.code} · {design.name}"[:100],
        },
        f"cho-thue-{design.code}-{digest[:12]}.jpg",
    )
    last = design.photos.order_by("-position").values_list("position", flat=True)
    photo, _created = DesignPhoto.objects.get_or_create(
        design=design,
        file=file,
        defaults={"created_by": user, "position": (last.first() or 0) + 1},
    )
    return photo


@transaction.atomic
def remove(design_pk, photo_pk):
    """Take a photo off the design. The file itself stays in Drive."""
    Design.objects.select_for_update().get(pk=design_pk)
    deleted, _ = DesignPhoto.objects.filter(pk=photo_pk, design_id=design_pk).delete()
    if not deleted:
        raise ValidationError("Ảnh này không còn trong mẫu.")


@transaction.atomic
def make_cover(design_pk, photo_pk):
    """Put a photo first: it is the one shown in lists and on bookings."""
    design = Design.objects.select_for_update().get(pk=design_pk)
    photos = list(design.photos.all())
    chosen = [p for p in photos if p.pk == photo_pk]
    if not chosen:
        raise ValidationError("Ảnh này không còn trong mẫu.")
    for position, photo in enumerate(chosen + [p for p in photos if p.pk != photo_pk]):
        if photo.position != position:
            DesignPhoto.objects.filter(pk=photo.pk).update(position=position)


def original(photo):
    file = photo.file
    if file.provider == "drive":
        from inventory.drive import download

        return download(file)
    return bytes(file.data or b"")


def variant(photo, name):
    """JPEG bytes of the photo: "thumb", "medium" (cached) or "full"."""
    if name == "full":
        return original(photo)
    side = VARIANTS[name]
    key = f"{photo.file_id}:{name}"
    data = cache.get(key)
    if data is None:
        with Image.open(BytesIO(original(photo))) as image:
            image.thumbnail((side, side))
            output = BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=82, optimize=True)
            data = output.getvalue()
        cache.set(key, data)
    return data

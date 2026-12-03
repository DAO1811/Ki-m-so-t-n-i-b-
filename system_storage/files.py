"""Checked private uploads shared by every module (warehouse, chat, deviations).

Files go to the owner-authorised Google Drive in production. Only a
development database stores bytes, within PRIVATE_MEDIA_LIMIT_BYTES.
"""

import warnings
from hashlib import sha256
from io import BytesIO
from pathlib import PurePath

from defusedxml import ElementTree
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from PIL import Image, ImageOps
from pypdf import PdfReader

from inventory.models import MediaQuota, StoredFile

MAX_UPLOAD = 8 * 1024 * 1024


def validate_upload(upload, *, photo=False):
    if upload.size > MAX_UPLOAD:
        raise ValidationError("Tệp tối đa 8 MB. Hãy giảm kích thước hoặc chia hồ sơ.")
    content = upload.read(MAX_UPLOAD + 1)
    upload.seek(0)
    if not content or len(content) > MAX_UPLOAD:
        raise ValidationError("Tệp trống hoặc quá lớn.")
    extension = PurePath(upload.name).suffix.lower()
    if extension in [".jpg", ".jpeg", ".png", ".webp"]:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(content)) as image:
                    if (
                        image.format not in ["JPEG", "PNG", "WEBP"]
                        or image.width * image.height > 20_000_000
                    ):
                        raise ValueError
                    image.verify()
                with Image.open(BytesIO(content)) as image:
                    if photo:
                        image = ImageOps.exif_transpose(image)
                        image.thumbnail((1600, 1600))
                        output = BytesIO()
                        image.convert("RGB").save(
                            output, format="JPEG", quality=82, optimize=True
                        )
                        content = output.getvalue()
                        if len(content) > 2 * 1024 * 1024:
                            raise ValueError
                        content_type = "image/jpeg"
                    else:
                        content_type = Image.MIME[image.format]
        except Exception as exc:
            raise ValidationError(
                "Ảnh không hợp lệ hoặc quá lớn. Dùng JPG, PNG hoặc WebP, tối đa 20 triệu điểm ảnh."
            ) from exc
    elif not photo and extension == ".pdf":
        try:
            if not content.startswith(b"%PDF-"):
                raise ValueError
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted or not 0 < len(reader.pages) <= 200:
                raise ValueError
        except Exception as exc:
            raise ValidationError(
                "PDF không đọc được, có mật khẩu hoặc quá 200 trang."
            ) from exc
        content_type = "application/pdf"
    elif not photo and extension == ".xml":
        try:
            ElementTree.fromstring(content)
        except Exception as exc:
            raise ValidationError(
                "XML không hợp lệ hoặc chứa thực thể ngoài không được phép."
            ) from exc
        content_type = "application/xml"
    else:
        raise ValidationError(
            "Dùng ảnh JPG/PNG/WebP"
            + (
                "."
                if photo
                else ", PDF hoặc XML. Không nhận tệp thực thi, SVG hoặc HTML."
            )
        )
    return content, content_type


@transaction.atomic
def store_file(validated, context, filename):
    content, content_type = validated
    MediaQuota.objects.get_or_create(pk=1)
    MediaQuota.objects.select_for_update().get(pk=1)
    digest = sha256(content).hexdigest()
    context_key = context["kind"] + ":" + context["key"]
    existing = (
        StoredFile.objects.only("id")
        .filter(sha256=digest, context_key=context_key)
        .first()
    )
    if existing:
        return existing
    if settings.PRIVATE_MEDIA_PROVIDER == "drive":
        from .drive import upload

        drive_id = upload(content, content_type, digest, context, filename)
        return StoredFile.objects.create(
            sha256=digest,
            context_key=context_key,
            provider="drive",
            drive_id=drive_id,
            content_type=content_type,
            size=len(content),
        )
    if not settings.DEBUG or settings.PRIVATE_MEDIA_PROVIDER != "database":
        raise ValidationError(
            "Bản online phải dùng Google Drive đã kết nối; không lưu tệp vào database hoặc ổ đĩa tạm."
        )
    used = (
        StoredFile.objects.filter(provider="database").aggregate(n=Sum("size"))["n"]
        or 0
    )
    if used + len(content) > settings.PRIVATE_MEDIA_LIMIT_BYTES:
        raise ValidationError(
            "Đã chạm hạn mức tệp của phần mềm. Không lưu được tệp mới; quản trị viên cần kiểm tra dung lượng trước khi tăng hạn mức."
        )
    return StoredFile.objects.create(
        sha256=digest,
        context_key=context_key,
        provider="database",
        content_type=content_type,
        size=len(content),
        data=content,
    )

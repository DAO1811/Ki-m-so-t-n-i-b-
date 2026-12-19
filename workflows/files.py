"""Files of the module through the software's private storage (Google Drive).

PDF and images are checked by the shared validator; Word/Excel forms (.docx,
.xlsx) are checked here: real Office Open XML packages without macros.
"""

import zipfile
from hashlib import sha256
from io import BytesIO
from pathlib import PurePath

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from core import files as storage
from core.files import store_file, validate_upload

from . import access
from .models import Attachment, Document, Edition

OFFICE = {
    ".docx": (
        "word/document.xml",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".xlsx": (
        "xl/workbook.xml",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
}
IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED = {
    Attachment.SIGNED: {".pdf"},
    Attachment.FLOWCHART: IMAGES | {".pdf"},
    Attachment.FORM: IMAGES | {".pdf", ".docx", ".xlsx"},
    Attachment.OTHER: IMAGES | {".pdf", ".docx", ".xlsx"},
}
HINT = {
    Attachment.SIGNED: "Bản đã ký nhận PDF, tối đa 8 MB.",
    Attachment.FLOWCHART: "Lưu đồ nhận ảnh JPG/PNG/WebP hoặc PDF, tối đa 8 MB.",
    Attachment.FORM: "Biểu mẫu nhận Word (.docx), Excel (.xlsx), PDF hoặc ảnh, tối đa 8 MB.",
    Attachment.OTHER: "Nhận Word (.docx), Excel (.xlsx), PDF hoặc ảnh, tối đa 8 MB.",
}
MAX_FILES_PER_EDITION = 40
# Word/Excel limit, the same 8 MB the shared validator applies to PDF/images.
MAX_UPLOAD = 8 * 1024 * 1024


def validate_office(upload, extension):
    if upload.size > MAX_UPLOAD:
        raise ValidationError("Tệp tối đa 8 MB.")
    content = upload.read(MAX_UPLOAD + 1)
    upload.seek(0)
    if not content or len(content) > MAX_UPLOAD:
        raise ValidationError("Tệp trống hoặc quá lớn.")
    main_part, content_type = OFFICE[extension]
    try:
        with zipfile.ZipFile(BytesIO(content)) as package:
            infos = package.infolist()
            names = {info.filename for info in infos}
            if (
                len(infos) > 3000
                or sum(info.file_size for info in infos) > 80 * 1024 * 1024
                or "[Content_Types].xml" not in names
                or main_part not in names
            ):
                raise ValueError
            types = package.read("[Content_Types].xml")
            if b"macroEnabled" in types or any(
                name.lower().endswith("vbaproject.bin") for name in names
            ):
                raise ValueError
    except Exception as exc:
        raise ValidationError(
            "Tệp Word/Excel không hợp lệ hoặc có macro. Lưu lại thành .docx/.xlsx thường rồi tải lên."
        ) from exc
    return content, content_type


def validate(upload, kind):
    extension = PurePath(upload.name or "").suffix.lower()
    if kind not in ALLOWED or extension not in ALLOWED[kind]:
        raise ValidationError(HINT.get(kind, "Loại tệp không được nhận."))
    if extension in OFFICE:
        return validate_office(upload, extension)
    return validate_upload(upload)


def safe_name(name, fallback="tai-lieu"):
    cleaned = "".join(
        c
        for c in str(name or "").replace("\\", "/").split("/")[-1]
        if ord(c) >= 32 and ord(c) != 127
    )
    return cleaned[:150] or fallback


def can_attach(user, edition, kind):
    """Files follow the edition: free while drafting, locked while reviewers
    and the approver look at it; the signed scan once approved."""
    document = edition.document
    if kind == Attachment.SIGNED:
        return access.is_manager(user) and edition.status in (
            Edition.APPROVED,
            Edition.ISSUED,
        )
    if edition.status == Edition.DRAFT:
        return access.can_edit(user, document)
    return edition.status == Edition.APPROVED and access.is_manager(user)


@transaction.atomic
def attach(document_pk, user, *, edition_pk, kind, validated, filename, form_no=None):
    document = Document.objects.select_for_update().get(pk=document_pk)
    edition = Edition.objects.select_for_update().get(pk=edition_pk, document=document)
    if kind not in dict(Attachment.KINDS):
        raise ValidationError("Chọn loại tệp.")
    if not can_attach(user, edition, kind):
        raise PermissionDenied("Không thêm được tệp vào bản này.")
    if form_no not in (None, ""):
        numbers = {int(r["no"]) for r in (edition.content or {}).get("forms", [])}
        if not str(form_no).isdigit() or int(form_no) not in numbers:
            raise ValidationError("Chọn biểu mẫu có trong mục Biểu mẫu sử dụng.")
        form_no = int(form_no)
    else:
        form_no = None
    if kind == Attachment.FORM and form_no is None:
        raise ValidationError("Chọn biểu mẫu (BMxx) cho tệp này.")
    live = edition.attachments.filter(removed_at__isnull=True)
    duplicate = live.filter(file__sha256=sha256(validated[0]).hexdigest(), kind=kind)
    if duplicate.exists():
        return duplicate.first()
    if live.count() >= MAX_FILES_PER_EDITION:
        raise ValidationError(f"Mỗi lần ban hành tối đa {MAX_FILES_PER_EDITION} tệp.")
    filename = safe_name(filename)
    stored = store_file(
        validated,
        {
            "kind": "process",
            "key": str(document.pk),
            "name": f"{document.code or 'Chưa cấp mã'} · {document.title[:60]}",
            "department": document.department.code,
            "year": str(timezone.localdate().year),
        },
        filename,
    )
    return Attachment.objects.create(
        edition=edition,
        kind=kind,
        form_no=form_no,
        file=stored,
        filename=filename,
        uploaded_by=user,
    )


@transaction.atomic
def remove(attachment_pk, user):
    attachment = (
        Attachment.objects.select_for_update()
        .select_related("edition__document")
        .get(pk=attachment_pk)
    )
    if attachment.removed_at:
        return attachment
    if not can_attach(user, attachment.edition, attachment.kind):
        raise PermissionDenied("Không gỡ được tệp này.")
    attachment.removed_at, attachment.removed_by = timezone.now(), user
    attachment.save(update_fields=["removed_at", "removed_by"])
    return attachment


def can_download(user, attachment):
    if not access.can_see_edition(user, attachment.edition):
        return False
    return attachment.removed_at is None or access.is_manager(user)


def content(file_id):
    file = storage.StoredFile.objects.get(pk=file_id)
    if file.provider == "drive":
        return file, storage.download(file)
    data = bytes(file.data or b"")
    if len(data) != file.size or sha256(data).hexdigest() != file.sha256:
        raise ValidationError("Tệp không còn khớp bản gốc.")
    return file, data

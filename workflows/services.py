"""Business rules of the Quy trình module (codes, editions, issuance)."""

import copy
import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from . import access
from .content import FIRST_EDITION_NOTE, blocking, checks, default_content
from .models import CODE_PREFIX, DOC_TYPES, Department, Document, Edition, Member

DEPARTMENT_CODE = re.compile(r"^[A-Z][A-Z0-9]{1,11}$")
REVIEW_YEARS = 2  # HD-RISKC-001: soát xét 2 năm kể từ ngày hiệu lực


def make_code(doc_type, department_code, number):
    return f"{CODE_PREFIX[doc_type]}-{department_code}-{number:03d}"


def review_due(edition):
    if not edition or not edition.effective_date:
        return None
    day = edition.effective_date
    try:
        return day.replace(year=day.year + REVIEW_YEARS)
    except ValueError:  # 29/02
        return day.replace(year=day.year + REVIEW_YEARS, day=28)


def display_state(document, today=None):
    """(key, label) shown to people; issue dates decide "sắp hiệu lực"."""
    today = today or timezone.localdate()
    if document.state != Document.ACTIVE:
        return document.state, document.get_state_display()
    current = document.current_edition
    if current and current.effective_date and current.effective_date > today:
        return "upcoming", "Sắp hiệu lực"
    return "active", "Đang hiệu lực"


def _clean_title(title):
    title = " ".join(str(title or "").split())
    if not title:
        raise ValidationError("Nhập tên tài liệu.")
    if len(title) > 200:
        raise ValidationError("Tên tài liệu tối đa 200 ký tự.")
    return title


def _doc_type(value):
    if value not in dict(DOC_TYPES):
        raise ValidationError("Chọn loại tài liệu: Quy trình, Quy định hoặc Hướng dẫn.")
    return value


def _active_department(pk):
    department = Department.objects.filter(pk=pk, is_active=True).first()
    if department is None:
        raise ValidationError("Chọn phòng ban đang sử dụng.")
    return department


def _locked(document_pk):
    return Document.objects.select_for_update().get(pk=document_pk)


def _open_edition(document):
    edition = (
        document.editions.select_for_update().filter(status__in=Edition.OPEN).first()
    )
    if edition is None:
        raise ValidationError("Tài liệu không có bản dự thảo đang mở.")
    return edition


# ---------------------------------------------------------------- creation


@transaction.atomic
def create_document(user, *, doc_type, department_id, title):
    access.require_use(user)
    doc_type = _doc_type(doc_type)
    department = _active_department(department_id)
    if not (access.can_author(user) and access.in_department(user, department.pk)):
        raise PermissionDenied("Bạn chỉ soạn được tài liệu của phòng ban mình.")
    title = _clean_title(title)
    document = Document.objects.create(
        doc_type=doc_type,
        department=department,
        title=title,
        state=Document.DRAFT,
        created_by=user,
    )
    Edition.objects.create(
        document=document,
        number=1,
        title=title,
        content=default_content(doc_type, department),
        change_summary=FIRST_EDITION_NOTE,
        created_by=user,
        updated_by=user,
    )
    return document


@transaction.atomic
def save_draft(document_pk, user, *, title, content, change_pages, change_summary):
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    if edition.status != Edition.DRAFT:
        raise ValidationError(
            "Bản đang chờ trình ký đã khóa nội dung. Trả về dự thảo trước khi sửa."
        )
    edition.title = _clean_title(title)
    edition.content = content
    edition.change_pages = str(change_pages or "").strip()[:200]
    edition.change_summary = str(change_summary or "").strip()[:2000]
    edition.updated_by = user
    edition.save()
    if document.state in (Document.DRAFT, Document.REVIEW):
        document.title = edition.title
        document.save(update_fields=["title", "updated_at"])
    return edition


# ---------------------------------------------------------------- workflow


@transaction.atomic
def submit(document_pk, user):
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    if edition.status != Edition.DRAFT:
        raise ValidationError("Bản này đã gửi trình ký.")
    errors = blocking(checks(edition))
    if errors:
        raise ValidationError(["Chưa gửi được, cần bổ sung:"] + errors)
    edition.status = Edition.REVIEW
    edition.submitted_by, edition.submitted_at = user, timezone.now()
    edition.return_note = ""
    edition.save()
    if document.state == Document.DRAFT:
        document.state = Document.REVIEW
        document.save(update_fields=["state", "updated_at"])
    return edition


@transaction.atomic
def reopen(document_pk, user, note=""):
    """Back to draft: the department's author withdraws, or a manager returns."""
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    if edition.status != Edition.REVIEW:
        raise ValidationError("Bản này đang là dự thảo.")
    edition.status = Edition.DRAFT
    edition.return_note = str(note or "").strip()[:1000]
    edition.updated_by = user
    edition.save()
    if document.state == Document.REVIEW:
        document.state = Document.DRAFT
        document.save(update_fields=["state", "updated_at"])
    return edition


@transaction.atomic
def cancel(document_pk, user, reason):
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    reason = str(reason or "").strip()
    if not reason:
        raise ValidationError("Ghi lý do hủy bản dự thảo.")
    first_without_issue = document.current_edition_id is None
    if first_without_issue and document.code and not access.is_manager(user):
        raise PermissionDenied(
            "Tài liệu đã được cấp mã; chỉ người quản lý tài liệu được hủy."
        )
    edition.status = Edition.CANCELLED
    edition.cancel_reason = reason[:1000]
    edition.updated_by = user
    edition.save()
    if first_without_issue:
        # The code (if any) stays with the cancelled document: never reused.
        document.state = Document.CANCELLED
        document.save(update_fields=["state", "updated_at"])
    return edition


def suggested_number(department, doc_type):
    used = (
        Document.objects.filter(department=department, doc_type=doc_type).aggregate(
            n=Max("number")
        )["n"]
        or 0
    )
    return max(used, department.reserved(doc_type)) + 1


@transaction.atomic
def assign_code(document_pk, user, number=None):
    access.require_manager(user)
    document = _locked(document_pk)
    if document.code:
        raise ValidationError(f"Tài liệu đã có mã {document.code}.")
    if document.state == Document.CANCELLED:
        raise ValidationError("Tài liệu đã hủy, không cấp mã.")
    department = Department.objects.select_for_update().get(pk=document.department_id)
    suggested = suggested_number(department, document.doc_type)
    if number in (None, ""):
        number = suggested
    else:
        number = _number(number)
        if number > suggested:
            raise ValidationError(
                f"Số thứ tự phải liên tục: số tiếp theo là {suggested:03d}."
            )
    if Document.objects.filter(
        department=department, doc_type=document.doc_type, number=number
    ).exists():
        raise ValidationError(f"Số {number:03d} đã được dùng, không cấp trùng.")
    document.number = number
    document.code = make_code(document.doc_type, department.code, number)
    try:
        with transaction.atomic():
            document.save(update_fields=["number", "code", "updated_at"])
    except IntegrityError as exc:
        raise ValidationError("Mã vừa được cấp cho tài liệu khác. Thử lại.") from exc
    return document


def _number(value):
    if not str(value).strip().isdigit() or not 0 < int(value) < 10000:
        raise ValidationError("Số thứ tự là số nguyên từ 1 đến 9999.")
    return int(value)


def _dates(issue_date, effective_date):
    if not issue_date or not effective_date:
        raise ValidationError("Nhập Ngày ban hành và Ngày hiệu lực.")
    if effective_date < issue_date:
        raise ValidationError("Ngày hiệu lực không được trước Ngày ban hành.")
    today = timezone.localdate()
    if issue_date.year < 2000 or effective_date > today.replace(
        year=today.year + 2, day=min(today.day, 28)
    ):
        raise ValidationError("Ngày không hợp lệ.")


@transaction.atomic
def issue(document_pk, user, *, issue_date, effective_date):
    access.require_manager(user)
    document = _locked(document_pk)
    edition = _open_edition(document)
    if edition.status != Edition.REVIEW:
        raise ValidationError("Chỉ ban hành bản đã gửi trình ký và đã có chữ ký.")
    if not document.code:
        raise ValidationError("Cấp mã tài liệu trước khi ban hành.")
    _dates(issue_date, effective_date)
    errors = blocking(checks(edition))
    if errors:
        raise ValidationError(["Chưa ban hành được:"] + errors)
    edition.status = Edition.ISSUED
    edition.issue_date, edition.effective_date = issue_date, effective_date
    edition.issued_by, edition.issued_at = user, timezone.now()
    edition.save()
    numbers = [int(row["no"]) for row in edition.content.get("forms", [])]
    document.forms_issued_max = max([document.forms_issued_max, *numbers])
    document.current_edition = edition
    document.state = Document.ACTIVE
    document.title = edition.title
    document.save()
    return edition


@transaction.atomic
def revise(document_pk, user):
    """Start the next "lần ban hành": same code, content copied for editing."""
    document = _locked(document_pk)
    access.require_edit(user, document)
    if document.state != Document.ACTIVE or not document.current_edition_id:
        raise ValidationError("Chỉ sửa đổi tài liệu đang ban hành.")
    if document.editions.filter(status__in=Edition.OPEN).exists():
        raise ValidationError("Tài liệu đã có bản sửa đổi đang soạn.")
    current = document.current_edition
    last = document.editions.filter(status=Edition.ISSUED).aggregate(n=Max("number"))[
        "n"
    ]
    content = (
        copy.deepcopy(current.content)
        if current.composed and current.content
        else default_content(document.doc_type, document.department)
    )
    return Edition.objects.create(
        document=document,
        number=(last or current.number) + 1,
        title=document.title,
        content=content,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def retire(document_pk, user, *, retired_on, reason):
    access.require_manager(user)
    document = _locked(document_pk)
    if document.state != Document.ACTIVE:
        raise ValidationError("Chỉ thu hồi tài liệu đang ban hành.")
    if document.editions.filter(status__in=Edition.OPEN).exists():
        raise ValidationError("Hủy bản sửa đổi đang soạn trước khi thu hồi.")
    reason = str(reason or "").strip()
    if not reason or not retired_on:
        raise ValidationError("Nhập ngày hết hiệu lực và lý do thu hồi.")
    document.state = Document.RETIRED
    document.retired_on, document.retire_reason = retired_on, reason[:1000]
    document.retired_by = user
    document.save()
    return document


@transaction.atomic
def register_existing(
    user,
    *,
    doc_type,
    department_id,
    number,
    title,
    edition_number,
    issue_date,
    effective_date,
):
    """Enter a document already signed on paper (its file is the original)."""
    access.require_manager(user)
    doc_type = _doc_type(doc_type)
    department = Department.objects.select_for_update().get(
        pk=_active_department(department_id).pk
    )
    number = _number(number)
    edition_number = _number(edition_number)
    if edition_number > 99:
        raise ValidationError("Lần ban hành từ 01 đến 99.")
    _dates(issue_date, effective_date)
    if Document.objects.filter(
        department=department, doc_type=doc_type, number=number
    ).exists():
        raise ValidationError(f"Số {number:03d} đã có trong phần mềm.")
    title = _clean_title(title)
    document = Document.objects.create(
        doc_type=doc_type,
        department=department,
        number=number,
        code=make_code(doc_type, department.code, number),
        title=title,
        state=Document.ACTIVE,
        created_by=user,
    )
    edition = Edition.objects.create(
        document=document,
        number=edition_number,
        status=Edition.ISSUED,
        title=title,
        content={},
        composed=False,
        issue_date=issue_date,
        effective_date=effective_date,
        change_summary="Đăng ký tài liệu đã ban hành trước khi dùng phần mềm.",
        created_by=user,
        updated_by=user,
        issued_by=user,
        issued_at=timezone.now(),
    )
    document.current_edition = edition
    document.save(update_fields=["current_edition", "updated_at"])
    return document


# ------------------------------------------------------- departments, members


def save_department(user, department, *, code, name, is_active, reserved):
    access.require_manager(user)
    code = str(code or "").strip().upper()
    name = " ".join(str(name or "").split())
    if not DEPARTMENT_CODE.match(code):
        raise ValidationError(
            "Mã phòng ban 2–12 ký tự, chữ in hoa không dấu và số, bắt đầu bằng chữ (ví dụ RISKC)."
        )
    if not name or len(name) > 120:
        raise ValidationError("Nhập tên phòng ban (tối đa 120 ký tự).")
    if (
        department.pk
        and department.code != code
        and department.documents.filter(code__isnull=False).exists()
    ):
        raise ValidationError(
            "Phòng ban đã có tài liệu được cấp mã; không đổi mã phòng ban để tránh lệch mã đã ký."
        )
    if Department.objects.filter(code=code).exclude(pk=department.pk).exists():
        raise ValidationError(f"Mã {code} đã có.")
    department.code, department.name, department.is_active = code, name, is_active
    for doc_type, value in reserved.items():
        value = _number(value) if str(value).strip() not in ("", "0") else 0
        setattr(department, "reserved_" + doc_type.lower(), value)
    department.save()
    return department


@transaction.atomic
def save_member(user, target_user, *, role, department_ids, existing=None):
    access.require_manager(user)
    from core.permissions import is_admin

    if role not in dict(Member.ROLES):
        raise ValidationError("Chọn vai trò.")
    if not target_user.is_active:
        raise ValidationError("Tài khoản đang bị khóa.")
    if is_admin(target_user):
        raise ValidationError("Admin đã có toàn quyền phân hệ, không cần thêm.")
    touches_manager = role == Member.MANAGER or (
        existing is not None and existing.role == Member.MANAGER
    )
    if touches_manager and not is_admin(user):
        raise PermissionDenied("Chỉ Admin được giao hoặc thay đổi vai trò Quản lý tài liệu.")
    if existing is None and Member.objects.filter(user=target_user).exists():
        raise ValidationError("Người này đã có trong phân hệ.")
    departments = list(Department.objects.filter(pk__in=department_ids))
    if role == Member.AUTHOR and not departments:
        raise ValidationError("Người soạn thảo phải thuộc ít nhất một phòng ban.")
    row = existing or Member(user=target_user)
    row.role, row.updated_by = role, user
    row.save()
    row.departments.set(departments)
    access.forget(target_user)
    return row


@transaction.atomic
def remove_member(user, row):
    access.require_manager(user)
    from core.permissions import is_admin

    if row.role == Member.MANAGER and not is_admin(user):
        raise PermissionDenied("Chỉ Admin được gỡ người quản lý tài liệu.")
    row.delete()
    access.forget(row.user)

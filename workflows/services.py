"""Business rules of the Quy trình module (codes, editions, review, issuance).

An edition goes: Dự thảo -> Kiểm soát (each chosen reviewer accepts) ->
Phê duyệt (the chosen approver) -> code given -> print and sign -> Ban hành.
A reviewer or the approver can send it back with a note, and the author can
take it back, at any time before approval (owner, 19/12/2026).
"""

import copy
import re

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from . import access, changes
from .content import FIRST_EDITION_NOTE, blocking, checks, default_content
from .models import (
    CODE_PREFIX,
    DOC_TYPES,
    Department,
    Document,
    Edition,
    EditionEvent,
    Member,
    Signer,
)

DEPARTMENT_CODE = re.compile(r"^[A-Z][A-Z0-9]{1,11}$")
REVIEW_YEARS = 2  # HD-RISKC-001: soát xét 2 năm kể từ ngày hiệu lực
# Department keeping the originals of every document (biểu mẫu BM01 shows
# INTERNAL CONTROL as "Lưu bản gốc"); used as the default when it exists.
DOCUMENT_CONTROL = "RISKC"
OPEN_LABELS = {
    Edition.DRAFT: "Dự thảo",
    Edition.REVIEW: "Đang kiểm soát",
    Edition.APPROVAL: "Chờ phê duyệt",
    Edition.APPROVED: "Đã phê duyệt – chờ ban hành",
}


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


def editions_today(document, today=None):
    """(in force, upcoming): the issued editions people follow today.

    The newest issued edition becomes the document's current edition at once,
    but an edition issued with a later "Ngày hiệu lực" only applies from that
    day: until then the edition before it stays in force (HD-RISKC-001).
    Documents not in force (drafts, retired, cancelled) give (None, None).
    """
    current = document.current_edition
    if document.state != Document.ACTIVE or current is None:
        return None, None
    today = today or timezone.localdate()
    if not current.effective_date or current.effective_date <= today:
        return current, None
    previous = (
        document.editions.filter(status=Edition.ISSUED, effective_date__lte=today)
        .exclude(pk=current.pk)
        .order_by("-effective_date", "-number", "-pk")
        .first()
    )
    return previous, current


def display_state(document, today=None, open_status=None):
    """(key, label) shown to people; issue dates decide "sắp hiệu lực".

    open_status: status of the edition being prepared, which tells where a
    document that is not issued yet stands (Kiểm soát, Phê duyệt…).
    """
    today = today or timezone.localdate()
    if document.state in (Document.DRAFT, Document.REVIEW) and open_status in OPEN_LABELS:
        return open_status, OPEN_LABELS[open_status]
    if document.state != Document.ACTIVE:
        return document.state, document.get_state_display()
    in_force, _upcoming = editions_today(document, today)
    if in_force is None:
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


def _note(value, limit=2000):
    return str(value or "").replace("\r\n", "\n").strip()[:limit]


def _event(edition, action, user, *, role="", comment="", snapshot=None):
    EditionEvent.objects.create(
        edition=edition,
        action=action,
        role=role,
        round=edition.round,
        actor=user,
        comment=_note(comment),
        snapshot=snapshot,
    )


def person(user, typed_title=""):
    """Name and job title printed for an account (title set by Admin in
    Nhân viên & phân quyền; typed only when the account has none)."""
    name = (user.get_full_name() or "").strip() or user.get_username()
    job = getattr(getattr(user, "function_access", None), "job_title", "") or ""
    title = " ".join(job.split()) or " ".join(str(typed_title or "").split())
    return name[:120], title[:120]


def master_department(department):
    keeper = Department.objects.filter(code=DOCUMENT_CONTROL, is_active=True).first()
    return (keeper or department).name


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
    edition = Edition.objects.create(
        document=document,
        number=1,
        title=title,
        content=default_content(doc_type, department, master_department(department)),
        change_summary=FIRST_EDITION_NOTE,
        created_by=user,
        updated_by=user,
    )
    name, job = person(user)
    Signer.objects.create(
        edition=edition, role=Signer.AUTHOR, user=user, name=name, title=job
    )
    return document


def signer_rows(document, chosen):
    """Check the people chosen on the signature table.

    chosen: [(role, user, typed_title[, name written by hand before
    v135-thu2])] in order; a row without an account keeps that name until an
    account replaces it (the self-check blocks sending it for review).
    Raises ValidationError for an account that cannot hold the role;
    segregation (one person, one role) is reported by the self-check, so a
    draft can still be saved meanwhile.
    """
    rows, counts, problems = [], {}, []
    for entry in chosen:
        role, account, typed = entry[:3]
        legacy = " ".join(str(entry[3] if len(entry) > 3 else "").split())[:120]
        if role not in Signer.MAX or (account is None and not legacy):
            continue
        counts[role] = counts.get(role, 0) + 1
        if counts[role] > Signer.MAX[role]:
            problems.append(
                f"{dict(Signer.ROLES)[role]}: tối đa {Signer.MAX[role]} người (theo biểu mẫu)."
            )
            continue
        if account is None:
            rows.append(
                Signer(
                    role=role,
                    user=None,
                    name=legacy,
                    title=" ".join(str(typed or "").split())[:120],
                    position=counts[role] - 1,
                )
            )
            continue
        if not access.eligible(role, account, document):
            name, _ = person(account)
            problems.append(
                f"{name} không thể nhận vai trò {dict(Signer.ROLES)[role]} cho tài liệu này."
            )
            continue
        name, job = person(account, typed)
        rows.append(
            Signer(role=role, user=account, name=name, title=job, position=counts[role] - 1)
        )
    if problems:
        raise ValidationError(list(dict.fromkeys(problems)))
    return rows


STALE_PAGE = (
    "Bản dự thảo vừa được người khác lưu. Nội dung bạn nhập vẫn còn dưới đây; "
    "hãy sao chép phần cần giữ, rồi mở lại trang để xem bản mới nhất."
)


@transaction.atomic
def save_draft(
    document_pk,
    user,
    *,
    title,
    content,
    change_pages,
    change_summary,
    signers=None,
    revision=None,
):
    """Store the draft. revision: the edition's updated_at when the editor
    was opened; a save from an older page is refused (checked under the row
    lock, so two people saving at the same moment cannot both pass)."""
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    if edition.status != Edition.DRAFT:
        raise ValidationError(
            "Bản này đang trình duyệt nên đã khóa nội dung. Rút về để sửa trước."
        )
    if revision is not None and revision != edition.updated_at.isoformat():
        raise ValidationError(STALE_PAGE)
    rows = signer_rows(document, signers) if signers is not None else None
    edition.title = _clean_title(title)
    edition.content = content
    edition.change_pages = str(change_pages or "").strip()[:200]
    edition.change_summary = str(change_summary or "").strip()[:2000]
    edition.updated_by = user
    edition.save()
    if rows is not None:
        edition.signers.all().delete()
        for row in rows:
            row.edition = edition
            row.save()
    if document.state in (Document.DRAFT, Document.REVIEW):
        document.title = edition.title
        document.save(update_fields=["title", "updated_at"])
    return edition


# ---------------------------------------------------------------- workflow


@transaction.atomic
def submit(document_pk, user):
    """Send the draft to its reviewers (or straight to the approver when a
    QĐ / HD has no reviewer). Every earlier decision is reset."""
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    if edition.status != Edition.DRAFT:
        raise ValidationError("Bản này đã gửi trình duyệt.")
    signers = list(
        edition.signers.select_for_update(of=("self",)).select_related(
            "user", "user__function_access"
        )
    )
    errors = blocking(checks(edition, signers))
    if errors:
        raise ValidationError(["Chưa gửi được, cần bổ sung:"] + errors)
    now = timezone.now()
    edition.round += 1
    for signer in signers:
        signer.name, signer.title = person(signer.user, signer.title)
        author = signer.role == Signer.AUTHOR
        signer.decision = Signer.ACCEPTED if author else Signer.PENDING
        signer.decided_at = now if author else None
        signer.comment = ""
        signer.save()
    reviewed = any(s.role == Signer.REVIEWER for s in signers)
    edition.status = Edition.REVIEW if reviewed else Edition.APPROVAL
    edition.submitted_by, edition.submitted_at = user, now
    edition.return_note = ""
    edition.updated_by = user
    edition.save()
    if document.state == Document.DRAFT:
        document.state = Document.REVIEW
        document.save(update_fields=["state", "updated_at"])
    _event(edition, EditionEvent.SUBMITTED, user, snapshot=changes.snapshot(edition, signers))
    return edition


def _to_draft(document, edition, user, note):
    edition.status = Edition.DRAFT
    edition.return_note = _note(note, 1000)
    edition.approved_by, edition.approved_at = None, None
    edition.updated_by = user
    edition.save()
    if document.state == Document.REVIEW:
        document.state = Document.DRAFT
        document.save(update_fields=["state", "updated_at"])


def _signer(edition, user, role):
    signer = edition.signers.select_for_update().filter(role=role, user=user).first()
    if signer is None:
        raise PermissionDenied(
            "Bạn không được giao "
            + ("kiểm soát" if role == Signer.REVIEWER else "phê duyệt")
            + " tài liệu này."
        )
    return signer


def _decide(signer, accept, comment):
    signer.decision = Signer.ACCEPTED if accept else Signer.RETURNED
    signer.decided_at = timezone.now()
    signer.comment = comment
    signer.save(update_fields=["decision", "decided_at", "comment"])


@transaction.atomic
def review(document_pk, user, *, accept, comment=""):
    """A reviewer ("Kiểm soát") accepts, or sends the draft back to edit."""
    document = _locked(document_pk)
    edition = _open_edition(document)
    signer = _signer(edition, user, Signer.REVIEWER)
    if edition.status != Edition.REVIEW:
        raise ValidationError("Bản này không còn ở bước Kiểm soát.")
    if signer.decision != Signer.PENDING:
        raise ValidationError("Bạn đã cho ý kiến ở lần trình này.")
    comment = _note(comment)
    if not accept and not comment:
        raise ValidationError("Ghi rõ nội dung cần sửa.")
    _decide(signer, accept, comment)
    _event(
        edition,
        EditionEvent.ACCEPTED if accept else EditionEvent.RETURNED,
        user,
        role=Signer.REVIEWER,
        comment=comment,
    )
    if not accept:
        _to_draft(document, edition, user, f"Kiểm soát – {signer.name}: {comment}")
    elif not edition.signers.filter(role=Signer.REVIEWER).exclude(
        decision=Signer.ACCEPTED
    ).exists():
        edition.status = Edition.APPROVAL
        edition.save(update_fields=["status", "updated_at"])
    return edition


@transaction.atomic
def approve(document_pk, user, *, accept, comment=""):
    """The approver ("Phê duyệt") approves -- the code is given now -- or
    sends the draft back to edit."""
    document = _locked(document_pk)
    edition = _open_edition(document)
    signer = _signer(edition, user, Signer.APPROVER)
    if edition.status == Edition.REVIEW:
        raise ValidationError("Bản này chưa qua bước Kiểm soát.")
    if edition.status != Edition.APPROVAL:
        raise ValidationError("Bản này không còn chờ phê duyệt.")
    comment = _note(comment)
    if not accept:
        if not comment:
            raise ValidationError("Ghi rõ nội dung cần sửa.")
        _decide(signer, False, comment)
        _event(edition, EditionEvent.RETURNED, user, role=Signer.APPROVER, comment=comment)
        _to_draft(document, edition, user, f"Phê duyệt – {signer.name}: {comment}")
        return edition
    if not access.can_approve(user):
        raise PermissionDenied("Tài khoản của bạn không còn quyền phê duyệt tài liệu.")
    if edition.signers.filter(role=Signer.REVIEWER).exclude(
        decision=Signer.ACCEPTED
    ).exists():
        raise ValidationError("Còn người Kiểm soát chưa đồng ý.")
    if not document.code:
        _give_code(document)
    _decide(signer, True, comment)
    edition.status = Edition.APPROVED
    edition.approved_by, edition.approved_at = user, timezone.now()
    edition.save(update_fields=["status", "approved_by", "approved_at", "updated_at"])
    _event(edition, EditionEvent.APPROVED, user, role=Signer.APPROVER, comment=comment)
    return edition


@transaction.atomic
def withdraw(document_pk, user, note=""):
    """The department's author takes the edition back to edit (before approval)."""
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    if edition.status not in Edition.IN_FLOW:
        raise ValidationError("Chỉ rút về được bản đang Kiểm soát hoặc chờ Phê duyệt.")
    note = _note(note, 1000)
    _event(edition, EditionEvent.WITHDRAWN, user, comment=note)
    _to_draft(document, edition, user, "Rút về để sửa" + (f": {note}" if note else "."))
    return edition


@transaction.atomic
def reopen(document_pk, user, note):
    """Document control sends an approved edition back before issuing it
    (an error found when printing). The code stays with the document."""
    access.require_manager(user)
    document = _locked(document_pk)
    edition = _open_edition(document)
    if edition.status != Edition.APPROVED:
        raise ValidationError("Chỉ trả về bản đã phê duyệt và chưa ban hành.")
    note = _note(note, 1000)
    if not note:
        raise ValidationError("Ghi lý do trả về.")
    _event(edition, EditionEvent.REOPENED, user, comment=note)
    _to_draft(document, edition, user, f"Trả về sau phê duyệt: {note}")
    return edition


@transaction.atomic
def cancel(document_pk, user, reason):
    document = _locked(document_pk)
    access.require_edit(user, document)
    edition = _open_edition(document)
    reason = _note(reason, 1000)
    if not reason:
        raise ValidationError("Ghi lý do hủy bản dự thảo.")
    manager = access.is_manager(user)
    if edition.status == Edition.APPROVED and not manager:
        raise PermissionDenied("Bản đã phê duyệt; chỉ người quản lý tài liệu được hủy.")
    first_without_issue = document.current_edition_id is None
    if first_without_issue and document.code and not manager:
        raise PermissionDenied(
            "Tài liệu đã được cấp mã; chỉ người quản lý tài liệu được hủy."
        )
    edition.status = Edition.CANCELLED
    edition.cancel_reason = reason
    edition.updated_by = user
    edition.save()
    _event(edition, EditionEvent.CANCELLED, user, comment=reason)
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


def _give_code(document):
    """Next number of the department and type; never given twice or reused."""
    department = Department.objects.select_for_update().get(pk=document.department_id)
    number = suggested_number(department, document.doc_type)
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
    if issue_date > today:
        raise ValidationError(
            "Ngày ban hành không được sau hôm nay: chỉ ban hành khi bản đã ký xong. "
            "Ngày bắt đầu áp dụng ghi ở Ngày hiệu lực."
        )
    if issue_date.year < 2000 or effective_date > today.replace(
        year=today.year + 2, day=min(today.day, 28)
    ):
        raise ValidationError("Ngày không hợp lệ.")


@transaction.atomic
def issue(document_pk, user, *, issue_date, effective_date):
    access.require_manager(user)
    document = _locked(document_pk)
    edition = _open_edition(document)
    if edition.status != Edition.APPROVED:
        raise ValidationError(
            "Chỉ ban hành bản đã qua Kiểm soát và đã được Phê duyệt."
        )
    if not document.code:
        raise ValidationError("Tài liệu chưa có mã. Mã được cấp khi phê duyệt.")
    _dates(issue_date, effective_date)
    current = document.current_edition
    if current and current.issue_date and issue_date < current.issue_date:
        raise ValidationError(
            "Ngày ban hành của lần ban hành mới không được trước ngày ban hành "
            f"của lần {current.label} ({current.issue_date:%d/%m/%Y})."
        )
    if current and current.effective_date and effective_date < current.effective_date:
        raise ValidationError(
            "Ngày hiệu lực của lần ban hành mới không được trước ngày hiệu lực "
            f"của lần {current.label} ({current.effective_date:%d/%m/%Y})."
        )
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
    _event(edition, EditionEvent.ISSUED, user)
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
    edition = Edition.objects.create(
        document=document,
        number=(last or current.number) + 1,
        title=document.title,
        content=content,
        created_by=user,
        updated_by=user,
    )
    # Same people as last time by default; they can be changed in the editor.
    for signer in current.signers.all():
        Signer.objects.create(
            edition=edition,
            role=signer.role,
            position=signer.position,
            user=signer.user,
            name=signer.name,
            title=signer.title,
        )
    if not edition.signers.filter(role=Signer.AUTHOR).exists():
        name, job = person(user)
        Signer.objects.create(
            edition=edition, role=Signer.AUTHOR, user=user, name=name, title=job
        )
    return edition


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
    if retired_on > timezone.localdate():
        raise ValidationError(
            "Thu hồi có hiệu lực ngay khi bấm: Ngày hết hiệu lực không được sau hôm nay. "
            "Nếu tài liệu hết hiệu lực vào một ngày sau, hãy thu hồi vào đúng ngày đó."
        )
    # Compared with the edition people follow today: an edition issued with a
    # later "Ngày hiệu lực" never takes effect once the document is retired.
    in_force, upcoming = editions_today(document)
    if in_force and in_force.effective_date and retired_on < in_force.effective_date:
        raise ValidationError(
            "Ngày hết hiệu lực không được trước ngày hiệu lực "
            f"({in_force.effective_date:%d/%m/%Y})."
        )
    if in_force is None and upcoming and upcoming.issue_date and retired_on < upcoming.issue_date:
        raise ValidationError(
            f"Ngày hết hiệu lực không được trước ngày ban hành ({upcoming.issue_date:%d/%m/%Y})."
        )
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


def pending_decisions(account):
    """Editions waiting for this person's Kiểm soát / Phê duyệt."""
    return Signer.objects.filter(
        user=account,
        decision=Signer.PENDING,
        edition__status__in=Edition.IN_FLOW,
        role__in=(Signer.REVIEWER, Signer.APPROVER),
    )


@transaction.atomic
def save_member(
    user, target_user, *, role, department_ids, existing=None, can_approve=None
):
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
    if can_approve is not None and bool(can_approve) != row.can_approve:
        if not is_admin(user):
            raise PermissionDenied("Chỉ Admin được giao hoặc bỏ quyền Phê duyệt tài liệu.")
        if not can_approve and pending_decisions(target_user).filter(
            role=Signer.APPROVER
        ).exists():
            raise ValidationError(
                "Người này đang có tài liệu chờ phê duyệt. Người soạn rút về và chọn "
                "người phê duyệt khác trước khi bỏ quyền."
            )
        row.can_approve = bool(can_approve)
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
    waiting = pending_decisions(row.user).count()
    if waiting:
        raise ValidationError(
            f"Người này đang được giao Kiểm soát / Phê duyệt {waiting} tài liệu. "
            "Người soạn rút về và chọn người khác trước khi gỡ."
        )
    row.delete()
    access.forget(row.user)

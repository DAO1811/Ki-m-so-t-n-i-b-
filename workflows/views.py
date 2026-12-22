"""Quy trình: SOP / QĐ / HD theo phòng ban: soạn theo mẫu, trình Kiểm soát
và Phê duyệt, in bản đã duyệt để ký, ban hành."""

import unicodedata
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from core.permissions import is_admin

from . import access, changes, files, services
from .content import (
    ALL_DEPARTMENTS,
    COMPANY,
    DISTRIBUTION,
    FORM_TOKEN,
    NA,
    STEP_LABELS,
    STORAGE_CHOICES,
    checks,
    codes,
    dept_list,
    dept_parts,
    form_code,
    items,
    parse,
)
from .forms import (
    DepartmentForm,
    IssueForm,
    MemberForm,
    NewDocumentForm,
    RegisterForm,
    RetireForm,
)
from .markup import render as markup
from .models import (
    DOC_TYPES,
    Attachment,
    Department,
    Document,
    Edition,
    EditionEvent,
    Member,
    Signer,
)

TABS = [
    ("active", "Đang hiệu lực"),
    ("drafts", "Đang soạn & trình duyệt"),
    ("retired", "Hết hiệu lực"),
    ("cancelled", "Đã hủy"),
    ("all", "Tất cả"),
]
TAB_STATES = {
    "active": [Document.ACTIVE],
    "drafts": [Document.DRAFT, Document.REVIEW],
    "retired": [Document.RETIRED],
    "cancelled": [Document.CANCELLED],
}
TIME_HINTS = [
    "Ngay khi phát sinh",
    "Trong ngày",
    "Trong 1 ngày làm việc",
    "Trong 2 ngày làm việc",
    "Trong 3 ngày làm việc",
    "Hằng tuần",
    "Hằng tháng",
    NA,
]
TOOL_HINTS = ["Phần mềm DHD KSNB", "Email", "Điện thoại", "Bản giấy", NA]


def _error_text(exc):
    text = " ".join(getattr(exc, "messages", None) or [str(exc)]).strip()
    return text or "Bạn không có quyền thực hiện thao tác này."


def _fold(text):
    """Lower case without Vietnamese marks: "quy trinh" finds "Quy trình"."""
    text = unicodedata.normalize("NFD", str(text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def _assigned(user):
    """Editions being prepared on which the user reviews or approves."""
    return Signer.objects.filter(
        edition__document=OuterRef("pk"),
        edition__status__in=Edition.OPEN,
        user=user,
        role__in=(Signer.REVIEWER, Signer.APPROVER),
    )


def _visible(user):
    qs = Document.objects.select_related("department", "current_edition")
    if access.is_manager(user):
        return qs
    return qs.filter(
        Q(state__in=[Document.ACTIVE, Document.RETIRED])
        | Q(department_id__in=access.department_ids(user) or [])
        | Q(Exists(_assigned(user)))
    )


def _document(request, pk):
    document = get_object_or_404(
        Document.objects.select_related("department", "current_edition"), pk=pk
    )
    access.require_see(request.user, document)
    return document


def _back(document, anchor=""):
    return redirect(reverse("process_detail", args=[document.pk]) + anchor)


def _tasks(user):
    """What waits for this person, shown on top of the list."""
    mine = Signer.objects.filter(user=user)
    groups = [
        (
            "review",
            "Chờ bạn kiểm soát",
            Edition.objects.filter(
                status=Edition.REVIEW,
                pk__in=mine.filter(role=Signer.REVIEWER, decision=Signer.PENDING).values(
                    "edition_id"
                ),
            ),
        ),
        (
            "approve",
            "Chờ bạn phê duyệt",
            Edition.objects.filter(
                status=Edition.APPROVAL,
                pk__in=mine.filter(role=Signer.APPROVER, decision=Signer.PENDING).values(
                    "edition_id"
                ),
            ),
        ),
        (
            "returned",
            "Cần sửa và gửi lại (bạn soạn thảo)",
            Edition.objects.filter(
                status=Edition.DRAFT,
                round__gt=0,
                pk__in=mine.filter(role=Signer.AUTHOR).values("edition_id"),
            ),
        ),
        (
            "draft",
            "Bản dự thảo bạn đang soạn (chưa gửi)",
            # Drafts you write, and drafts you started (including those from
            # v135-thu whose signers were typed by hand, not yet chosen).
            Edition.objects.filter(status=Edition.DRAFT, round=0).filter(
                Q(created_by=user)
                | Q(pk__in=mine.filter(role=Signer.AUTHOR).values("edition_id"))
            ),
        ),
    ]
    if access.is_manager(user):
        groups.append(
            (
                "issue",
                "Đã phê duyệt – chờ in ký và ban hành",
                Edition.objects.filter(status=Edition.APPROVED),
            )
        )
        groups.append(
            (
                "unsigned",
                "Đã ban hành – chưa tải bản đã ký",
                Edition.objects.filter(
                    status=Edition.ISSUED,
                    pk__in=Document.objects.filter(state=Document.ACTIVE).values(
                        "current_edition_id"
                    ),
                ).exclude(
                    Exists(
                        Attachment.objects.filter(
                            edition_id=OuterRef("pk"),
                            kind=Attachment.SIGNED,
                            removed_at__isnull=True,
                        )
                    )
                ),
            )
        )
    out = []
    for key, label, qs in groups:
        rows = list(
            qs.select_related("document", "document__department").order_by("-updated_at")[:30]
        )
        if key in ("returned", "draft"):  # these open the editor: still allowed?
            rows = [e for e in rows if access.can_edit(user, e.document)]
        if rows:
            out.append({"key": key, "label": label, "rows": rows})
    return out


def _shown_editions(documents, today):
    """{document pk: (edition shown, edition issued for a later date)}.

    The edition shown is the one people follow today; one issued with a later
    "Ngày hiệu lực" is reported next to it until that day."""
    out = {}
    for document in documents:
        current = document.current_edition
        if current is None:
            continue
        if document.state == Document.ACTIVE:
            in_force, upcoming = services.editions_today(document, today)
            out[document.pk] = (in_force or upcoming, upcoming if in_force else None)
        else:
            out[document.pk] = (current, None)
    return out


def _view_targets(documents, user, shown):
    """Where the "Xem" button of each listed document leads."""
    ids = [d.pk for d in documents]
    open_rows = {
        document_id: (status, number)
        for document_id, status, number in Edition.objects.filter(
            document_id__in=ids, status__in=Edition.OPEN
        ).values_list("document_id", "status", "number")
    }
    editions = [edition for edition, _later in shown.values() if edition]
    signed = {}
    for attachment in Attachment.objects.filter(
        edition_id__in=[e.pk for e in editions],
        kind=Attachment.SIGNED,
        removed_at__isnull=True,
    ).order_by("-pk"):
        signed.setdefault(attachment.edition_id, attachment.pk)
    targets = {}
    for document in documents:
        edition = shown.get(document.pk, (None, None))[0]
        url = None
        if edition and document.state in (Document.ACTIVE, Document.RETIRED):
            if edition.composed:
                url = reverse("process_print", args=[document.pk, edition.number])
            elif edition.pk in signed:
                url = reverse("process_file", args=[signed[edition.pk]])
        elif document.pk in open_rows and access.can_see_unissued(user, document):
            url = reverse("process_print", args=[document.pk, open_rows[document.pk][1]])
        targets[document.pk] = url
    return open_rows, targets


@login_required
@require_safe
def overview(request):
    user = request.user
    access.require_use(user)
    tab = request.GET.get("tab", "active")
    if tab not in dict(TABS):
        tab = "active"
    visible = _visible(user)
    qs = visible
    if tab in TAB_STATES:
        qs = qs.filter(state__in=TAB_STATES[tab])
    doc_type = request.GET.get("type", "")
    if doc_type in dict(DOC_TYPES):
        qs = qs.filter(doc_type=doc_type)
    department = request.GET.get("department", "")
    if department.isdigit():
        qs = qs.filter(department_id=department)
    query = " ".join(request.GET.get("q", "").split())[:100]
    if query:
        # Code or title, with or without Vietnamese marks ("quy trinh nhap kho").
        words = _fold(query).split()
        ids = [
            pk
            for pk, code, title in qs.values_list("pk", "code", "title")
            if all(word in _fold(f"{code or ''} {title}") for word in words)
        ]
        qs = qs.filter(pk__in=ids)
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    today = timezone.localdate()
    documents = list(page)
    shown = _shown_editions(documents, today)
    open_rows, targets = _view_targets(documents, user, shown)
    rows = []
    for document in documents:
        open_status = open_rows.get(document.pk, (None, None))[0]
        state, label = services.display_state(document, today, open_status)
        edition, later = shown.get(document.pk, (None, None))
        due = services.review_due(document.current_edition)
        revising = (
            services.OPEN_LABELS.get(open_status)
            if document.state == Document.ACTIVE
            and open_status
            and access.can_see_unissued(user, document)
            else None
        )
        rows.append(
            {
                "doc": document,
                "state": state,
                "state_label": label,
                "due": due,
                "overdue": bool(due and due < today),
                "due_soon": bool(due and today <= due <= today + timedelta(days=60)),
                "revising": revising,
                "view": targets.get(document.pk),
                "edition": edition,
                "later": later,
            }
        )
    counts = {
        row["state"]: row["n"]
        for row in visible.values("state").annotate(n=Count("pk")).order_by()
    }
    tab_counts = {
        key: sum(counts.get(state, 0) for state in states)
        for key, states in TAB_STATES.items()
    }
    tab_counts["all"] = sum(counts.values())
    summary = []
    if tab == "active":
        cells = {}
        for row in visible.values("department_id", "doc_type", "state").annotate(
            n=Count("pk")
        ).order_by():
            cells[(row["department_id"], row["doc_type"], row["state"])] = row["n"]
        for dept in Department.objects.filter(is_active=True):
            summary.append(
                {
                    "department": dept,
                    "cells": [
                        (code, cells.get((dept.pk, code, Document.ACTIVE), 0))
                        for code, _ in DOC_TYPES
                    ],
                    "drafting": sum(
                        cells.get((dept.pk, code, state), 0)
                        for code, _ in DOC_TYPES
                        for state in (Document.DRAFT, Document.REVIEW)
                    ),
                }
            )
    return render(
        request,
        "workflows/list.html",
        {
            "tabs": [(key, label, tab_counts.get(key, 0)) for key, label in TABS],
            "tab": tab,
            "rows": rows,
            "page_obj": page,
            "doc_types": DOC_TYPES,
            "departments": Department.objects.all(),
            "summary": summary,
            "tasks": _tasks(user),
            "can_author": access.can_author(user),
            "is_manager": access.is_manager(user),
            "filters": {"type": doc_type, "department": department, "q": query},
        },
    )


@login_required
def new(request):
    user = request.user
    if not access.can_author(user):
        raise PermissionDenied
    departments = Department.objects.filter(is_active=True)
    ids = access.department_ids(user)
    if ids is not None:
        departments = departments.filter(pk__in=ids)
    form = NewDocumentForm(
        request.POST or None,
        departments=departments,
        initial={"doc_type": request.GET.get("type", "SOP")},
    )
    if request.method == "POST" and form.is_valid():
        try:
            document = services.create_document(
                user,
                doc_type=form.cleaned_data["doc_type"],
                department_id=form.cleaned_data["department"].pk,
                title=form.cleaned_data["title"],
            )
        except ValidationError as exc:
            form.add_error(None, _error_text(exc))
        else:
            messages.success(
                request,
                "Đã tạo bản dự thảo. Điền nội dung theo mẫu rồi bấm Lưu.",
            )
            return redirect("process_edit", document.pk)
    return render(
        request,
        "workflows/new.html",
        {"form": form, "no_departments": not departments.exists()},
    )


@login_required
def register(request):
    user = request.user
    access.require_manager(user)
    form = RegisterForm(
        request.POST or None,
        request.FILES or None,
        departments=Department.objects.filter(is_active=True),
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        validated = None
        try:
            if data.get("signed"):
                validated = files.validate(data["signed"], Attachment.SIGNED)
            document = services.register_existing(
                user,
                doc_type=data["doc_type"],
                department_id=data["department"].pk,
                number=data["number"],
                title=data["title"],
                edition_number=data["edition_number"],
                issue_date=data["issue_date"],
                effective_date=data["effective_date"],
            )
        except ValidationError as exc:
            form.add_error(None, _error_text(exc))
        else:
            if validated:
                try:
                    files.attach(
                        document.pk,
                        user,
                        edition_pk=document.current_edition_id,
                        kind=Attachment.SIGNED,
                        validated=validated,
                        filename=data["signed"].name,
                    )
                except (ValidationError, PermissionDenied) as exc:
                    messages.warning(
                        request,
                        "Đã đăng ký tài liệu nhưng chưa lưu được bản ký: "
                        + _error_text(exc),
                    )
            messages.success(request, f"Đã đăng ký {document.code}.")
            return _back(document)
    return render(request, "workflows/register.html", {"form": form})


def _edition_rows(document, user):
    editions = list(document.editions.order_by("-number", "-pk"))
    see_unissued = access.can_see_unissued(user, document)
    visible = [e for e in editions if e.status == Edition.ISSUED or see_unissued]
    attachments = {}
    qs = Attachment.objects.filter(edition__in=visible).select_related(
        "uploaded_by", "file"
    ).defer("file__data")
    if not access.is_manager(user):
        qs = qs.filter(removed_at__isnull=True)
    for attachment in qs:
        attachments.setdefault(attachment.edition_id, []).append(attachment)
    for edition in visible:
        edition.files = attachments.get(edition.pk, [])
        for attachment in edition.files:
            attachment.can_remove = not attachment.removed_at and files.can_attach(
                user, edition, attachment.kind
            )
        edition.signed_files = [
            a for a in edition.files if a.kind == Attachment.SIGNED and not a.removed_at
        ]
    return visible


FLOW = [
    ("Soạn dự thảo", "Người soạn thảo của phòng ban"),
    ("Kiểm soát", "Mọi người kiểm soát đồng ý"),
    ("Phê duyệt", "Giám đốc duyệt – cấp mã"),
    ("In & ký", "In bản đã duyệt, lấy chữ ký"),
    ("Ban hành", "Nhập ngày, tải bản đã ký"),
]
FLOW_STEP = {
    Edition.DRAFT: 0,
    Edition.REVIEW: 1,
    Edition.APPROVAL: 2,
    Edition.APPROVED: 3,
    Edition.ISSUED: 5,
}


def _flow(edition, has_reviewers):
    if edition is None or not edition.composed or edition.status not in FLOW_STEP:
        return []
    now = FLOW_STEP[edition.status]
    steps = []
    for index, (label, hint) in enumerate(FLOW):
        if index == 1 and not has_reviewers and now > 0:
            hint = "Không có người kiểm soát"
        mark = "done" if index < now else ("now" if index == now else "")
        steps.append((label, hint, mark))
    return steps


def _edition_badge(document, edition, in_force, upcoming):
    """(css key, label) of an edition in the "Các lần ban hành" table."""
    if edition.status != Edition.ISSUED:
        return edition.status, edition.get_status_display()
    if in_force is not None and edition.pk == in_force.pk:
        return "active", "Đang hiệu lực"
    if upcoming is not None and edition.pk == upcoming.pk:
        return "upcoming", f"Hiệu lực từ {edition.effective_date:%d/%m/%Y}"
    if document.state == Document.RETIRED and edition.pk == document.current_edition_id:
        return "retired", "Hết hiệu lực"
    return "superseded", "Đã thay thế"


def _view_url(document, edition):
    if edition is None:
        return None
    if edition.composed:
        return reverse("process_print", args=[document.pk, edition.number])
    signed = getattr(edition, "signed_files", None)
    return reverse("process_file", args=[signed[0].pk]) if signed else None


@login_required
@require_safe
def detail(request, pk):
    user = request.user
    document = _document(request, pk)
    editions = _edition_rows(document, user)
    open_edition = next((e for e in editions if e.is_open), None)
    by_pk = {e.pk: e for e in editions}  # the listed rows carry their files
    newest = document.current_edition
    if newest is not None:
        newest = by_pk.get(newest.pk, newest)
    in_force, upcoming = services.editions_today(document)
    in_force = by_pk.get(in_force.pk, in_force) if in_force else None
    upcoming = by_pk.get(upcoming.pk, upcoming) if upcoming else None
    # The edition people follow today; the newest one when it is not in force
    # yet (first edition) or when the document is no longer in force.
    current = in_force or upcoming or newest
    for edition in editions:
        edition.badge = _edition_badge(document, edition, in_force, upcoming)
    state, state_label = services.display_state(
        document, open_status=open_edition.status if open_edition else None
    )
    can_edit = access.can_edit(user, document)
    is_manager = access.is_manager(user)
    signers = list(open_edition.signers.select_related("user")) if open_edition else []
    found = []
    if open_edition and open_edition.status == Edition.DRAFT:
        found = checks(open_edition, signers)
    mine = {s.role: s for s in signers if s.user_id == user.pk}
    status = open_edition.status if open_edition else None
    my_review = mine.get(Signer.REVIEWER)
    my_approval = mine.get(Signer.APPROVER)
    upload_kinds = []
    if open_edition:
        upload_kinds = [
            (k, label)
            for k, label in Attachment.KINDS
            if files.can_attach(user, open_edition, k)
        ]
    signed_target = newest if is_manager and newest and not open_edition else None
    see_unissued = access.can_see_unissued(user, document)
    events = (
        list(
            EditionEvent.objects.filter(edition__document=document)
            .select_related("actor", "edition")
            .defer("snapshot")
            .order_by("-created_at", "-pk")[:60]
        )
        if see_unissued
        else []
    )
    change_sets = (
        _change_sets(document, open_edition, newest, signers)
        if open_edition and see_unissued
        else []
    )
    today = timezone.localdate()
    return render(
        request,
        "workflows/detail.html",
        {
            "document": document,
            "state": state,
            "state_label": state_label,
            "editions": editions,
            "open_edition": open_edition,
            "current": current,
            "upcoming": upcoming if in_force else None,
            "upcoming_url": _view_url(document, upcoming) if in_force and upcoming else None,
            "current_url": _view_url(document, current)
            if document.state in (Document.ACTIVE, Document.RETIRED)
            else None,
            "open_url": _view_url(document, open_edition)
            if open_edition and see_unissued
            else None,
            "open_label": services.OPEN_LABELS.get(status, ""),
            "see_unissued": see_unissued,
            "review_due": services.review_due(newest),
            "checks": found,
            "has_errors": any(level == "error" for level, _ in found),
            "signers": signers,
            "has_reviewers": any(s.role == Signer.REVIEWER for s in signers),
            "can_edit": can_edit,
            "is_manager": is_manager,
            "can_review": status == Edition.REVIEW
            and my_review is not None
            and my_review.decision == Signer.PENDING,
            "can_approve": status == Edition.APPROVAL
            and my_approval is not None
            and my_approval.decision == Signer.PENDING,
            "can_withdraw": can_edit and status in Edition.IN_FLOW,
            # The same rule as services.cancel: an approved edition, or the
            # first edition of a document that already has its code, only by
            # document control.
            "can_cancel": can_edit
            and open_edition is not None
            and (
                is_manager
                or (
                    status != Edition.APPROVED
                    and not (document.code and document.current_edition_id is None)
                )
            ),
            "upload_kinds": upload_kinds,
            "signed_target": signed_target,
            "forms_of_open": [
                (row["no"], form_code(document, row["no"]), row.get("name", ""))
                for row in ((open_edition.content or {}).get("forms", []) if open_edition else [])
            ],
            "issue_form": _issue_form(newest, today),
            "retire_form": _retire_form(in_force, upcoming, today),
            "flow": _flow(open_edition, any(s.role == Signer.REVIEWER for s in signers)),
            "events": events,
            "change_sets": change_sets,
            "can_revise": can_edit
            and document.state == Document.ACTIVE
            and open_edition is None,
            "files_to_drive": settings.PRIVATE_MEDIA_PROVIDER == "drive",
            "file_count": sum(len(e.files) for e in editions),
        },
    )


def _change_sets(document, edition, issued, signers):
    """What changed in the open edition: since the previous time it was
    sent (what the reviewers saw), and since the edition issued before."""
    if not edition.composed:
        return []
    now = changes.snapshot(edition, signers)
    sent = list(
        edition.events.filter(action=EditionEvent.SUBMITTED, snapshot__isnull=False)
        .order_by("created_at", "pk")
        .values_list("snapshot", "created_at")
    )
    # A draft is compared with the last version sent (the one that was sent
    # back); once sent again, with the version sent the time before.
    if edition.status == Edition.DRAFT:
        base = sent[-1] if sent else None
    else:
        base = sent[-2] if len(sent) >= 2 else None
    out = []
    if base is not None:
        found = changes.compare(base[0], now, document.doc_type)
        out.append(
            {
                "key": "sent",
                "title": "So với lần gửi trước",
                "note": f"gửi lúc {timezone.localtime(base[1]):%H:%M %d/%m/%Y}",
                "sections": found,
                "count": changes.count(found),
            }
        )
    if issued is not None and issued.composed and issued.pk != edition.pk:
        found = changes.compare(
            changes.snapshot(issued), now, document.doc_type, change_control=False
        )
        out.append(
            {
                "key": "issued",
                "title": f"So với lần ban hành {issued.label}",
                "note": f"ban hành {issued.issue_date:%d/%m/%Y}" if issued.issue_date else "",
                "sections": found,
                "count": changes.count(found),
            }
        )
    return out


def _issue_form(current, today):
    """The issue form, with the browser limits of services.issue: no issue
    date after today, nor before the dates of the edition issued before."""
    form = IssueForm(initial={"issue_date": today, "effective_date": today})
    form.fields["issue_date"].widget.attrs["max"] = today.isoformat()
    if current is not None and current.issue_date:
        form.fields["issue_date"].widget.attrs["min"] = current.issue_date.isoformat()
    if current is not None and current.effective_date:
        form.fields["effective_date"].widget.attrs["min"] = current.effective_date.isoformat()
    return form


def _retire_form(in_force, upcoming, today):
    """The retire form, with the browser limits of services.retire."""
    form = RetireForm(initial={"retired_on": today})
    attrs = form.fields["retired_on"].widget.attrs
    attrs["max"] = today.isoformat()
    if in_force is not None and in_force.effective_date:
        attrs["min"] = in_force.effective_date.isoformat()
    elif in_force is None and upcoming is not None and upcoming.issue_date:
        attrs["min"] = upcoming.issue_date.isoformat()
    return form


def _form_rows(content, key, minimum):
    rows = list(content.get(key) or [])
    return rows + [{}] * max(0, minimum - len(rows))


def _people():
    """Accounts that can be put on a signature table (members and Admins)."""
    people = list(
        get_user_model()
        .objects.filter(is_active=True)
        .filter(Q(is_superuser=True) | Q(process_member__isnull=False))
        .select_related("function_access", "process_member")
        .prefetch_related("process_member__departments")
        .order_by("first_name", "last_name", "username")
    )
    for account in people:  # fills access.member()'s cache: no query per person
        account._workflows_member = getattr(account, "process_member", None)
    return people


def _person_options(people, role, document):
    options = []
    for account in people:
        if not access.eligible(role, account, document):
            continue
        name, title = services.person(account)
        options.append(
            {"id": account.pk, "label": name + (f" – {title}" if title else ""), "title": title}
        )
    return options


def _signer_rows(signers, role, minimum, options):
    """Rows of the signature table in the editor. "missing": the account
    chosen earlier can no longer hold the role (it is shown so the author
    sees it, and saving asks to choose someone else)."""
    allowed = {option["id"] for option in options}
    rows = [
        {
            "user_id": s.user_id,
            "name": s.name,
            "title": s.title,
            "legacy": s.name if s.user_id is None else "",
            "missing": bool(s.user_id) and s.user_id not in allowed,
        }
        for s in signers
        if s.role == role
    ]
    blank = {"user_id": None, "name": "", "title": "", "legacy": "", "missing": False}
    return rows + [blank] * max(0, minimum - len(rows))


def _posted_signers(post, people):
    """[(role, account, typed title, name written before v135-thu2)].

    A row with no account keeps the name written by hand before accounts
    were chosen (shown in the editor until an account replaces it)."""
    by_id = {account.pk: account for account in people}
    chosen, errors = [], []
    for role in (Signer.AUTHOR, Signer.REVIEWER, Signer.APPROVER):
        ids = post.getlist(role + "__user")
        titles = post.getlist(role + "__title")
        legacy = post.getlist(role + "__legacy")
        for index, raw in enumerate(ids):
            title = titles[index] if index < len(titles) else ""
            raw = str(raw).strip()
            if not raw:
                name = " ".join(str(legacy[index] if index < len(legacy) else "").split())
                if name:
                    chosen.append((role, None, title, name[:120]))
                continue
            account = by_id.get(int(raw)) if raw.isdigit() else None
            if account is None:
                errors.append(
                    "Có người được chọn không còn trong phân hệ Quy trình hoặc tài khoản đã khóa. "
                    "Chọn người khác."
                )
                continue
            chosen.append((role, account, title, ""))
    return chosen, list(dict.fromkeys(errors))


def _department_choices(document, content):
    """Active departments, plus names kept in this content (renamed since)."""
    active = list(Department.objects.filter(is_active=True))
    names = [d.name for d in active]
    known = set(names)
    kept = []
    for value in list((content.get("distribution") or {}).values()) + [
        content.get("audience"),
        content.get("applies_to"),
    ]:
        kept.extend(dept_list(value, known)["names"])
    kept.append(content.get("master_unit") or "")
    kept.extend(row.get("unit") or "" for row in content.get("forms") or [])
    extra = [n for n in dict.fromkeys(kept) if n and n not in known]
    return active, extra, names


def _editor_sources(document, departments, extra):
    """Lists the editor's pickers choose from (sent to the page as JSON)."""
    from core.permissions import FunctionAccess

    titles = sorted(
        set(
            FunctionAccess.objects.filter(user__is_active=True)
            .exclude(job_title="")
            .values_list("job_title", flat=True)
        ),
        key=str.lower,
    )
    roles = [
        {"label": "Phòng ban", "items": [d.name for d in departments] + extra},
        {"label": "Chức vụ", "items": titles},
    ]
    documents = [
        {"value": code, "label": f"{code} – {title}"}
        for code, title in Document.objects.filter(
            state=Document.ACTIVE, code__isnull=False
        )
        .exclude(pk=document.pk)
        .order_by("code")
        .values_list("code", "title")
    ]
    return {"roles": roles, "documents": documents}


@login_required
def edit(request, pk):
    user = request.user
    document = _document(request, pk)
    access.require_edit(user, document)
    edition = document.editions.filter(status__in=Edition.OPEN).first()
    if edition is None:
        messages.info(request, "Tài liệu không có bản dự thảo đang mở.")
        return _back(document)
    if edition.status != Edition.DRAFT:
        messages.warning(
            request,
            "Bản này đang trình duyệt nên đã khóa nội dung. Bấm “Rút về để sửa” nếu cần sửa.",
        )
        return _back(document)
    stored = edition.content or {}
    content = stored
    errors = []
    restored = False
    revision = edition.updated_at.isoformat()
    title = edition.title
    change_pages, change_summary = edition.change_pages, edition.change_summary
    people = _people()
    signers = list(edition.signers.all())
    departments, extra, names = _department_choices(document, stored)
    documents = [
        code
        for code in Document.objects.filter(
            state=Document.ACTIVE, code__isnull=False
        ).values_list("code", flat=True)
    ]
    if request.method == "POST":
        title = request.POST.get("title", "")
        change_pages = request.POST.get("change_pages", "")
        change_summary = request.POST.get("change_summary", "")
        content, errors = parse(
            request.POST,
            document.doc_type,
            document.forms_issued_max,
            departments=names,
            documents=documents,
            keep=stored,
        )
        chosen, signer_errors = _posted_signers(request.POST, people)
        errors.extend(signer_errors)
        try:  # report every problem at once, not one after another
            services.signer_rows(document, chosen)
        except ValidationError as exc:
            errors.extend(exc.messages)
        after = request.POST.get("after")
        # The page keeps the version it was opened on: after a refused save
        # (someone saved meanwhile) saving again stays refused until the page
        # is opened again, so nobody overwrites a newer draft by retrying.
        revision = request.POST.get("revision", "")
        # "restore": the copy kept in this tab after a save that did not go
        # through is shown again, not saved, so the person checks it first.
        restored = after == "restore"
        if revision != edition.updated_at.isoformat():
            errors.append(services.STALE_PAGE)
        if not errors and not restored:
            try:
                services.save_draft(
                    document.pk,
                    user,
                    title=title,
                    content=content,
                    change_pages=change_pages,
                    change_summary=change_summary,
                    signers=chosen,
                    revision=revision,
                )
            except ValidationError as exc:
                errors.extend(getattr(exc, "messages", None) or [str(exc)])
            else:
                if after == "print":
                    return redirect("process_print", document.pk, edition.number)
                if after == "submit":
                    try:
                        sent = services.submit(document.pk, user)
                    except ValidationError as exc:
                        messages.success(request, "Đã lưu bản dự thảo.")
                        messages.error(request, _error_text(exc))
                        return _back(document, "#checks")
                    messages.success(request, _submitted_message(sent))
                    return _back(document)
                messages.success(request, "Đã lưu bản dự thảo.")
                if after == "close":
                    return _back(document)
                return redirect("process_edit", document.pk)
        # Show what was chosen, not what is stored, when saving failed.
        signers = [
            Signer(
                role=role,
                user=account,
                name=services.person(account)[0] if account else legacy,
                title=typed,
            )
            for role, account, typed, legacy in chosen
        ]
    previous = document.editions.filter(status=Edition.ISSUED).order_by("number")
    is_sop = document.doc_type == "SOP"
    known = set(names) | set(extra)
    distribution = content.get("distribution") or {}
    options = {
        role: _person_options(people, role, document)
        for role in (Signer.AUTHOR, Signer.REVIEWER, Signer.APPROVER)
    }
    return render(
        request,
        "workflows/edit.html",
        {
            "document": document,
            "edition": edition,
            "title": title,
            "change_pages": change_pages,
            "change_summary": change_summary,
            "content": content,
            "errors": errors,
            "restored": restored,
            "posted": request.method == "POST",
            "people": options,
            "authors": _signer_rows(signers, Signer.AUTHOR, 1, options[Signer.AUTHOR]),
            "reviewers": _signer_rows(signers, Signer.REVIEWER, 1, options[Signer.REVIEWER]),
            "approvers": _signer_rows(signers, Signer.APPROVER, 1, options[Signer.APPROVER])[:1],
            "departments": departments,
            "extra_departments": extra,
            "department_names": names + extra,
            "dist_columns": [
                {"key": key, "label": label, "value": dept_list(distribution.get(key), known)}
                for key, label in DISTRIBUTION.items()
            ],
            "audience": dept_list(content.get("audience"), known),
            "applies_to": dept_list(content.get("applies_to"), known),
            "related_text": "\n".join(codes(content.get("related_docs"))),
            "abbreviations": _form_rows(content, "abbreviations", 2),
            "glossary": _form_rows(content, "glossary", 1),
            "steps": [
                {
                    **step,
                    **{key: "\n".join(items(step.get(key))) for key in ("owner", "forms", "receiver")},
                }
                for step in _form_rows(content, "steps", 1)
            ],
            "forms": [
                {**row, "code": form_code(document, row["no"]) if row.get("no") else ""}
                for row in (content.get("forms") or [])
            ],
            "storage_choices": STORAGE_CHOICES,
            "sections": _form_rows(content, "sections", 1),
            "step_labels": STEP_LABELS,
            "previous": previous,
            "is_sop": is_sop,
            "revision": revision,
            "draft_key": f"pt-draft-{edition.pk}",
            "sources": _editor_sources(document, departments, extra),
            "issued_max": document.forms_issued_max,
            "time_hints": TIME_HINTS,
            "tool_hints": TOOL_HINTS,
            "all_label": ALL_DEPARTMENTS,
        },
    )


def _action(request, pk, run, success):
    document = _document(request, pk)
    try:
        result = run(document)
    except (ValidationError, PermissionDenied) as exc:
        # e.g. the approver's right was removed while the page was open: say
        # so on the document page rather than on a bare "403" page.
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, success(result) if callable(success) else success)
    return _back(document)


def _submitted_message(edition):
    if edition.status == Edition.REVIEW:
        return (
            "Đã gửi trình duyệt. Người Kiểm soát thấy tài liệu ở mục “Chờ bạn kiểm soát” "
            "trên trang Quy trình."
        )
    return (
        "Đã gửi trình duyệt. Người Phê duyệt thấy tài liệu ở mục “Chờ bạn phê duyệt” "
        "trên trang Quy trình."
    )


@login_required
@require_POST
def submit(request, pk):
    return _action(
        request, pk, lambda d: services.submit(d.pk, request.user), _submitted_message
    )


@login_required
@require_POST
def review(request, pk):
    accept = request.POST.get("decision") == "accept"

    def message(edition):
        if not accept:
            return "Đã trả về người soạn thảo để sửa."
        if edition.status == Edition.APPROVAL:
            return "Đã đồng ý. Mọi người Kiểm soát đã đồng ý; tài liệu chuyển sang Phê duyệt."
        return "Đã đồng ý. Đang chờ những người Kiểm soát khác."

    return _action(
        request,
        pk,
        lambda d: services.review(
            d.pk, request.user, accept=accept, comment=request.POST.get("comment", "")
        ),
        message,
    )


@login_required
@require_POST
def approve(request, pk):
    accept = request.POST.get("decision") == "accept"

    def message(edition):
        if not accept:
            return "Đã trả về người soạn thảo để sửa."
        # The code goes into the message, hence into the activity log too.
        return (
            f"Đã phê duyệt. Mã tài liệu: {edition.document.code}. "
            "Người quản lý tài liệu in bản đã duyệt để ký rồi ban hành."
        )

    return _action(
        request,
        pk,
        lambda d: services.approve(
            d.pk, request.user, accept=accept, comment=request.POST.get("comment", "")
        ),
        message,
    )


@login_required
@require_POST
def withdraw(request, pk):
    return _action(
        request,
        pk,
        lambda d: services.withdraw(d.pk, request.user, request.POST.get("note", "")),
        "Đã rút về dự thảo. Sửa xong bấm “Gửi trình duyệt” để trình lại từ đầu.",
    )


@login_required
@require_POST
def reopen(request, pk):
    return _action(
        request,
        pk,
        lambda d: services.reopen(d.pk, request.user, request.POST.get("note", "")),
        "Đã trả về dự thảo. Mã tài liệu vẫn giữ; bản sửa phải trình duyệt lại.",
    )


@login_required
@require_POST
def cancel(request, pk):
    return _action(
        request,
        pk,
        lambda d: services.cancel(d.pk, request.user, request.POST.get("reason", "")),
        "Đã hủy bản dự thảo.",
    )


@login_required
@require_POST
def revise(request, pk):
    document = _document(request, pk)
    try:
        services.revise(document.pk, request.user)
    except (ValidationError, PermissionDenied) as exc:
        messages.error(request, _error_text(exc))
        return _back(document)
    messages.success(
        request,
        "Đã mở lần ban hành mới (giữ nguyên mã). Ghi Trang sửa đổi và Nội dung sửa đổi chính.",
    )
    return redirect("process_edit", document.pk)


@login_required
@require_POST
def issue(request, pk):
    document = _document(request, pk)
    access.require_manager(request.user)
    form = IssueForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Nhập đúng Ngày ban hành và Ngày hiệu lực.")
        return _back(document, "#issue")
    data = form.cleaned_data
    try:
        validated = (
            files.validate(data["signed"], Attachment.SIGNED) if data.get("signed") else None
        )
        edition = services.issue(
            document.pk,
            request.user,
            issue_date=data["issue_date"],
            effective_date=data["effective_date"],
        )
    except ValidationError as exc:
        messages.error(request, _error_text(exc))
        return _back(document, "#issue")
    messages.success(request, f"Đã ban hành {document.code} lần {edition.label}.")
    if validated:
        try:
            files.attach(
                document.pk,
                request.user,
                edition_pk=edition.pk,
                kind=Attachment.SIGNED,
                validated=validated,
                filename=data["signed"].name,
            )
        except (ValidationError, PermissionDenied) as exc:
            messages.warning(
                request, "Chưa lưu được bản đã ký: " + _error_text(exc)
            )
    return _back(document)


@login_required
@require_POST
def retire(request, pk):
    document = _document(request, pk)
    access.require_manager(request.user)
    form = RetireForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Nhập ngày hết hiệu lực và lý do thu hồi.")
        return _back(document)
    try:
        services.retire(
            document.pk,
            request.user,
            retired_on=form.cleaned_data["retired_on"],
            reason=form.cleaned_data["reason"],
        )
    except ValidationError as exc:
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, "Đã thu hồi tài liệu (hết hiệu lực).")
    return _back(document)


@login_required
@require_POST
def file_add(request, pk):
    document = _document(request, pk)
    upload = request.FILES.get("file")
    kind = request.POST.get("kind", "")
    edition_pk = request.POST.get("edition", "")
    if not upload or not str(edition_pk).isdigit():
        messages.error(request, "Chọn tệp cần tải lên.")
        return _back(document, "#files")
    try:
        validated = files.validate(upload, kind)
        files.attach(
            document.pk,
            request.user,
            edition_pk=int(edition_pk),
            kind=kind,
            validated=validated,
            filename=upload.name,
            form_no=request.POST.get("form_no") or None,
        )
    except Edition.DoesNotExist as exc:
        raise Http404 from exc
    except ValidationError as exc:
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, "Đã lưu tệp.")
    return _back(document, "#files")


@login_required
@require_POST
def file_remove(request, pk):
    attachment = get_object_or_404(
        Attachment.objects.select_related("edition__document"), pk=pk
    )
    document = attachment.edition.document
    access.require_see(request.user, document)
    files.remove(attachment.pk, request.user)
    messages.success(request, "Đã gỡ tệp khỏi tài liệu (tệp gốc vẫn được lưu giữ).")
    return _back(document, "#files")


@login_required
@require_safe
def file_view(request, pk):
    attachment = get_object_or_404(
        Attachment.objects.select_related("edition__document"), pk=pk
    )
    if not files.can_download(request.user, attachment):
        raise PermissionDenied
    try:
        stored, data = files.content(attachment.file_id)
    except ValidationError as exc:
        return HttpResponse(
            _error_text(exc), status=503, content_type="text/plain; charset=utf-8"
        )
    response = FileResponse(
        BytesIO(data),
        content_type=stored.content_type,
        filename=attachment.filename,
        as_attachment=not stored.content_type.startswith("image/"),
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


# ------------------------------------------------------------------ print


def _pad(rows, size):
    return rows + [None] * max(0, size - len(rows))


def _step_forms(values, forms):
    """Cells of "Biểu mẫu sử dụng": the form's name and its short number
    (the full code is in section 7; the 26.5 mm column cannot hold it)."""
    by_no = {int(row["no"]): row for row in forms}
    out = []
    for value in items(values):
        numbers = [int(n) for n in FORM_TOKEN.findall(value)]
        if numbers and value.upper().startswith("BM") and numbers[0] in by_no:
            row = by_no[numbers[0]]
            out.append({"name": row.get("name") or value, "code": f"BM{int(row['no']):02d}"})
        else:
            out.append({"name": value, "code": ""})
    return out


def _dash_lines(text):
    """"Nội dung sửa đổi chính" as BM01 prints it: one "- " line per change."""
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    return [line if line.startswith("-") else f"- {line}" for line in lines]


def _watermark(document, edition, today=None):
    if edition.status == Edition.DRAFT:
        return "BẢN DỰ THẢO"
    if edition.status in Edition.IN_FLOW:
        return "BẢN TRÌNH DUYỆT"
    if edition.status == Edition.CANCELLED:
        return "ĐÃ HỦY"
    if edition.status != Edition.ISSUED:
        return ""
    if document.state == Document.RETIRED:
        return "HẾT HIỆU LỰC"
    # Replaced only from the day a later edition takes effect: until then
    # this edition is still the one in force.
    superseded = document.editions.filter(
        status=Edition.ISSUED,
        number__gt=edition.number,
        effective_date__lte=today or timezone.localdate(),
    ).exists()
    return "HẾT HIỆU LỰC" if superseded else ""


@login_required
@require_safe
def print_view(request, pk, number):
    user = request.user
    document = _document(request, pk)
    candidates = document.editions.filter(number=number).order_by("-pk")
    edition = candidates.exclude(status=Edition.CANCELLED).first() or candidates.first()
    if edition is None or not access.can_see_edition(user, edition):
        raise Http404
    if not edition.composed:
        messages.info(
            request,
            "Tài liệu này được đăng ký từ bản giấy; bản gốc là tệp đã ký đính kèm.",
        )
        return _back(document, "#files")
    content = edition.content or {}
    history = list(
        document.editions.filter(status=Edition.ISSUED, number__lt=edition.number).order_by(
            "number"
        )
    )
    signers = list(edition.signers.all())
    by_role = {role: [s for s in signers if s.role == role] for role, _ in Signer.ROLES}
    forms = content.get("forms", [])
    flowcharts = Attachment.objects.filter(
        edition=edition,
        kind=Attachment.FLOWCHART,
        removed_at__isnull=True,
        file__content_type__startswith="image/",
    )
    is_sop = document.doc_type == "SOP"
    distribution = {}
    for key, label in DISTRIBUTION.items():
        parts, note = dept_parts((content.get("distribution") or {}).get(key))
        distribution[key] = {"parts": parts, "note": note}
    audience_parts, audience_note = dept_parts(content.get("audience"))
    applies_parts, applies_note = dept_parts(content.get("applies_to"))
    if not applies_parts or ALL_DEPARTMENTS in applies_parts:
        applies = f"Áp dụng cho tất cả phòng ban tại {COMPANY}"
    else:
        applies = "Áp dụng cho " + ", ".join(applies_parts) + f" tại {COMPANY}"
    watermark = _watermark(document, edition)
    status_note = {
        Edition.DRAFT: "Bản dự thảo – chưa dùng để ký",
        Edition.REVIEW: "Đang kiểm soát – chưa dùng để ký",
        Edition.APPROVAL: "Chờ phê duyệt – chưa dùng để ký",
        Edition.APPROVED: "Đã phê duyệt – bản in để ký",
    }.get(edition.status, "")
    if edition.status == Edition.ISSUED:
        in_force, upcoming = services.editions_today(document)
        status_note = f"Lần {edition.label}: " + _edition_badge(
            document, edition, in_force, upcoming
        )[1]
    context = {
        "document": document,
        "edition": edition,
        "content": content,
        "history": history,
        "authors": _pad(by_role[Signer.AUTHOR], 2) if is_sop else by_role[Signer.AUTHOR],
        "reviewers": _pad(by_role[Signer.REVIEWER], 8) if is_sop else by_role[Signer.REVIEWER],
        "approvers": _pad(by_role[Signer.APPROVER], 1),
        "forms": [{**row, "code": form_code(document, row["no"])} for row in forms],
        "watermark": watermark,
        "status_note": status_note,
        "flowcharts": flowcharts,
        "text": {
            key: markup(content.get(key, ""))
            for key in (
                "purpose",
                "scope",
                "general_rules",
                "notes",
                "remarks",
                "flowchart_note",
            )
        },
        "distribution": distribution,
        "audience_parts": audience_parts,
        "audience_note": markup(audience_note),
        "applies": applies,
        "master_unit": content.get("master_unit") or "",
        "related_docs": ", ".join(codes(content.get("related_docs"))) or NA,
        "process_name": content.get("process_name") or edition.title,
        "steps": [
            {
                **step,
                "owner_items": items(step.get("owner")),
                "receiver_items": items(step.get("receiver")),
                "form_items": _step_forms(step.get("forms"), forms),
                "description_html": markup(step.get("description", "")),
            }
            for step in content.get("steps", [])
        ],
        "sections": [
            {"heading": s.get("heading", ""), "body": markup(s.get("body", ""))}
            for s in content.get("sections", [])
        ],
        "revisions": [
            {
                "label": e.label,
                "issue_date": e.issue_date,
                "effective_date": e.effective_date,
                "pages": e.change_pages,
                "lines": _dash_lines(e.change_summary),
            }
            for e in history + [edition]
        ],
        "no_code": not document.code,
    }
    template = "workflows/print_sop.html" if is_sop else "workflows/print_text.html"
    return render(request, template, context)


# ------------------------------------------------------------- guide, admin


@login_required
@require_safe
def guide(request):
    access.require_use(request.user)
    return render(request, "workflows/guide.html", {})


@login_required
def departments(request):
    user = request.user
    access.require_manager(user)
    form = DepartmentForm(request.POST or None, instance=Department())
    if request.method == "POST" and form.is_valid():
        try:
            services.save_department(
                user,
                Department(),
                code=form.cleaned_data["code"],
                name=form.cleaned_data["name"],
                is_active=form.cleaned_data["is_active"],
                reserved={
                    "SOP": form.cleaned_data["reserved_sop"],
                    "QD": form.cleaned_data["reserved_qd"],
                    "HD": form.cleaned_data["reserved_hd"],
                },
            )
        except ValidationError as exc:
            form.add_error(None, _error_text(exc))
        else:
            messages.success(request, "Đã thêm phòng ban.")
            return redirect("process_departments")
    rows = Department.objects.annotate(
        active=Count("documents", filter=Q(documents__state=Document.ACTIVE)),
        drafting=Count(
            "documents",
            filter=Q(documents__state__in=[Document.DRAFT, Document.REVIEW]),
        ),
        people=Count("members", distinct=True),
    )
    return render(
        request,
        "workflows/departments.html",
        {"form": form, "rows": rows},
    )


@login_required
def department_edit(request, pk):
    user = request.user
    access.require_manager(user)
    department = get_object_or_404(Department, pk=pk)
    original_code = department.code
    form = DepartmentForm(request.POST or None, instance=department)
    if request.method == "POST" and form.is_valid():
        department.code = original_code
        try:
            services.save_department(
                user,
                Department.objects.get(pk=pk),
                code=form.cleaned_data["code"],
                name=form.cleaned_data["name"],
                is_active=form.cleaned_data["is_active"],
                reserved={
                    "SOP": form.cleaned_data["reserved_sop"],
                    "QD": form.cleaned_data["reserved_qd"],
                    "HD": form.cleaned_data["reserved_hd"],
                },
            )
        except ValidationError as exc:
            form.add_error(None, _error_text(exc))
        else:
            messages.success(request, "Đã lưu phòng ban.")
            return redirect("process_departments")
    return render(
        request,
        "workflows/department_form.html",
        {"form": form, "department": department},
    )


def _role_choices(user):
    if is_admin(user):
        return Member.ROLES
    return [r for r in Member.ROLES if r[0] != Member.MANAGER]


@login_required
def members(request):
    user = request.user
    access.require_manager(user)
    taken = Member.objects.values_list("user_id", flat=True)
    candidates = (
        get_user_model()
        .objects.filter(is_active=True, is_superuser=False)
        .exclude(pk__in=taken)
        .order_by("first_name", "last_name", "username")
    )
    form = MemberForm(
        request.POST or None,
        users=candidates,
        roles=_role_choices(user),
        can_appoint=is_admin(user),
    )
    if request.method == "POST" and form.is_valid():
        try:
            services.save_member(
                user,
                form.cleaned_data["user"],
                role=form.cleaned_data["role"],
                department_ids=[d.pk for d in form.cleaned_data["departments"]],
                can_approve=form.cleaned_data.get("can_approve")
                if is_admin(user)
                else None,
            )
        except (ValidationError, PermissionDenied) as exc:
            form.add_error(None, _error_text(exc))
        else:
            messages.success(request, "Đã thêm thành viên vào phân hệ Quy trình.")
            return redirect("process_members")
    rows = (
        Member.objects.select_related("user")
        .prefetch_related("departments")
        .order_by("role", "user__first_name", "user__username")
    )
    return render(
        request,
        "workflows/members.html",
        {"form": form, "rows": rows, "can_appoint": is_admin(user)},
    )


@login_required
def member_edit(request, pk):
    user = request.user
    access.require_manager(user)
    row = get_object_or_404(Member.objects.select_related("user"), pk=pk)
    if row.role == Member.MANAGER and not is_admin(user):
        raise PermissionDenied("Chỉ Admin được thay đổi người quản lý tài liệu.")
    users = get_user_model().objects.filter(pk=row.user_id)
    form = MemberForm(
        request.POST or None,
        users=users,
        roles=_role_choices(user),
        can_appoint=is_admin(user),
        initial={
            "user": row.user,
            "role": row.role,
            "departments": list(row.departments.all()),
            "can_approve": row.can_approve,
        },
    )
    if request.method == "POST" and request.POST.get("remove") == "1":
        try:
            services.remove_member(user, row)
        except (PermissionDenied, ValidationError) as exc:
            messages.error(request, _error_text(exc))
        else:
            messages.success(request, "Đã gỡ thành viên khỏi phân hệ Quy trình.")
        return redirect("process_members")
    if request.method == "POST" and form.is_valid():
        try:
            services.save_member(
                user,
                row.user,
                role=form.cleaned_data["role"],
                department_ids=[d.pk for d in form.cleaned_data["departments"]],
                existing=row,
                can_approve=form.cleaned_data.get("can_approve")
                if is_admin(user)
                else None,
            )
        except (ValidationError, PermissionDenied) as exc:
            form.add_error(None, _error_text(exc))
        else:
            messages.success(request, "Đã lưu thành viên.")
            return redirect("process_members")
    return render(
        request,
        "workflows/member_form.html",
        {
            "form": form,
            "row": row,
            "can_appoint": is_admin(user),
            "waiting": services.pending_decisions(row.user).count(),
        },
    )

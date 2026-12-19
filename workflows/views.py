"""Quy trình: SOP / QĐ / HD theo phòng ban, soạn theo mẫu và in trình ký."""

from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from inventory.access import is_admin

from . import access, files, services
from .content import (
    DISTRIBUTION,
    STEP_LABELS,
    checks,
    form_code,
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
from .models import DOC_TYPES, Attachment, Department, Document, Edition, Member

TABS = [
    ("active", "Đang hiệu lực"),
    ("drafts", "Dự thảo & chờ ký"),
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


def _error_text(exc):
    return " ".join(getattr(exc, "messages", None) or [str(exc)])


def _visible(user):
    qs = Document.objects.select_related("department", "current_edition")
    if access.is_manager(user):
        return qs
    return qs.filter(
        Q(state__in=[Document.ACTIVE, Document.RETIRED])
        | Q(department_id__in=access.department_ids(user) or [])
    )


def _document(request, pk):
    document = get_object_or_404(
        Document.objects.select_related("department", "current_edition"), pk=pk
    )
    access.require_see(request.user, document)
    return document


def _back(document, anchor=""):
    return redirect(reverse("process_detail", args=[document.pk]) + anchor)


@login_required
@require_safe
def overview(request):
    user = request.user
    access.require_use(user)
    tab = request.GET.get("tab", "active")
    if tab not in dict(TABS):
        tab = "active"
    qs = _visible(user)
    if tab in TAB_STATES:
        qs = qs.filter(state__in=TAB_STATES[tab])
    doc_type = request.GET.get("type", "")
    if doc_type in dict(DOC_TYPES):
        qs = qs.filter(doc_type=doc_type)
    department = request.GET.get("department", "")
    if department.isdigit():
        qs = qs.filter(department_id=department)
    query = request.GET.get("q", "").strip()[:100]
    if query:
        qs = qs.filter(Q(code__icontains=query) | Q(title__icontains=query))
    page = Paginator(qs, 50).get_page(request.GET.get("page"))
    today = timezone.localdate()
    open_status = dict(
        Edition.objects.filter(
            document__in=[d.pk for d in page], status__in=Edition.OPEN
        ).values_list("document_id", "status")
    )
    rows = []
    for document in page:
        state, label = services.display_state(document, today)
        due = services.review_due(document.current_edition)
        revising = open_status.get(document.pk) if document.state == Document.ACTIVE else None
        rows.append(
            {
                "doc": document,
                "state": state,
                "state_label": label,
                "due": due,
                "overdue": bool(due and due < today),
                "due_soon": bool(due and today <= due <= today + timedelta(days=60)),
                "revising": revising
                and access.can_see_unissued(user, document),
            }
        )
    summary = []
    if tab == "active":
        counts = {}
        for row in (
            _visible(user)
            .values("department_id", "doc_type", "state")
            .annotate(n=Count("pk"))
        ):
            key = (row["department_id"], row["doc_type"], row["state"])
            counts[key] = row["n"]
        for dept in Department.objects.filter(is_active=True):
            cells = [
                (code, counts.get((dept.pk, code, Document.ACTIVE), 0))
                for code, _ in DOC_TYPES
            ]
            drafting = sum(
                counts.get((dept.pk, code, state), 0)
                for code, _ in DOC_TYPES
                for state in (Document.DRAFT, Document.REVIEW)
            )
            summary.append({"department": dept, "cells": cells, "drafting": drafting})
    return render(
        request,
        "workflows/list.html",
        {
            "tabs": TABS,
            "tab": tab,
            "rows": rows,
            "page_obj": page,
            "doc_types": DOC_TYPES,
            "departments": Department.objects.all(),
            "summary": summary,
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


def _flow(document, edition):
    if edition is None or not edition.composed:
        return []
    review = edition.status == Edition.REVIEW
    coded = bool(document.code)
    return [
        ("Soạn dự thảo", "Điền nội dung theo mẫu", "done" if review else "now"),
        ("Gửi trình ký", "Khóa nội dung để rà soát", "done" if review else ""),
        (
            "Cấp mã",
            "Người quản lý tài liệu",
            "done" if coded else ("now" if review else ""),
        ),
        (
            "In & lấy chữ ký",
            "Soạn thảo – Soát xét – Phê duyệt",
            "now" if review and coded else "",
        ),
        ("Ban hành", "Nhập ngày, tải bản đã ký", ""),
    ]


@login_required
@require_safe
def detail(request, pk):
    user = request.user
    document = _document(request, pk)
    editions = _edition_rows(document, user)
    open_edition = next((e for e in editions if e.is_open), None)
    current = document.current_edition
    if current is not None:  # the listed row carries its files
        current = next((e for e in editions if e.pk == current.pk), current)
    state, state_label = services.display_state(document)
    can_edit = access.can_edit(user, document)
    is_manager = access.is_manager(user)
    found = checks(open_edition) if open_edition else []
    upload_kinds = []
    if open_edition:
        upload_kinds = [
            (k, label)
            for k, label in Attachment.KINDS
            if files.can_attach(user, open_edition, k)
        ]
    signed_target = None
    if is_manager and current and not open_edition:
        signed_target = current
    suggested = (
        services.suggested_number(document.department, document.doc_type)
        if is_manager and not document.code and document.state != Document.CANCELLED
        else None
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
            "review_due": services.review_due(current),
            "checks": found,
            "has_errors": any(level == "error" for level, _ in found),
            "can_edit": can_edit,
            "is_manager": is_manager,
            "upload_kinds": upload_kinds,
            "signed_target": signed_target,
            "forms_of_open": [
                (row["no"], form_code(document, row["no"]), row.get("name", ""))
                for row in ((open_edition.content or {}).get("forms", []) if open_edition else [])
            ],
            "suggested": suggested,
            "issue_form": IssueForm(
                initial={"issue_date": today, "effective_date": today}
            ),
            "retire_form": RetireForm(initial={"retired_on": today}),
            "flow": _flow(document, open_edition),
            "can_revise": can_edit
            and document.state == Document.ACTIVE
            and open_edition is None,
            "files_to_drive": settings.PRIVATE_MEDIA_PROVIDER == "drive",
            "file_count": sum(len(e.files) for e in editions),
        },
    )


def _form_rows(content, key, minimum):
    rows = list(content.get(key) or [])
    return rows + [{}] * max(0, minimum - len(rows))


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
            "Bản này đang chờ trình ký nên đã khóa nội dung. Trả về dự thảo nếu cần sửa.",
        )
        return _back(document)
    content = edition.content or {}
    errors = []
    title = edition.title
    change_pages, change_summary = edition.change_pages, edition.change_summary
    if request.method == "POST":
        title = request.POST.get("title", "")
        change_pages = request.POST.get("change_pages", "")
        change_summary = request.POST.get("change_summary", "")
        content, errors = parse(request.POST, document.doc_type, document.forms_issued_max)
        if request.POST.get("revision") != edition.updated_at.isoformat():
            errors.append(
                "Bản dự thảo vừa được người khác lưu. Nội dung bạn nhập vẫn còn dưới đây; "
                "hãy sao chép phần cần giữ, rồi mở lại trang để xem bản mới nhất."
            )
        if not errors:
            try:
                services.save_draft(
                    document.pk,
                    user,
                    title=title,
                    content=content,
                    change_pages=change_pages,
                    change_summary=change_summary,
                )
            except ValidationError as exc:
                errors.append(_error_text(exc))
            else:
                after = request.POST.get("after")
                if after == "print":
                    return redirect("process_print", document.pk, edition.number)
                if after == "close":
                    messages.success(request, "Đã lưu bản dự thảo.")
                    return _back(document)
                messages.success(request, "Đã lưu bản dự thảo.")
                return redirect("process_edit", document.pk)
    previous = document.editions.filter(status=Edition.ISSUED).order_by("number")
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
            "reviewers": _form_rows(content, "reviewers", 1),
            "abbreviations": _form_rows(content, "abbreviations", 2),
            "glossary": _form_rows(content, "glossary", 1),
            "steps": _form_rows(content, "steps", 1),
            "forms": [
                {**row, "code": form_code(document, row["no"]) if row.get("no") else ""}
                for row in (content.get("forms") or [])
            ],
            "sections": _form_rows(content, "sections", 1),
            "distribution": [
                (key, label, (content.get("distribution") or {}).get(key, ""))
                for key, label in DISTRIBUTION.items()
            ],
            "step_labels": STEP_LABELS,
            "previous": previous,
            "is_sop": document.doc_type == "SOP",
            "revision": edition.updated_at.isoformat(),
        },
    )


def _action(request, pk, run, success):
    document = _document(request, pk)
    try:
        run(document)
    except ValidationError as exc:
        messages.error(request, _error_text(exc))
    else:
        messages.success(request, success)
    return _back(document)


@login_required
@require_POST
def submit(request, pk):
    return _action(
        request,
        pk,
        lambda d: services.submit(d.pk, request.user),
        "Đã gửi trình ký. Người quản lý tài liệu cấp mã, in bản trình ký và lấy chữ ký.",
    )


@login_required
@require_POST
def reopen(request, pk):
    return _action(
        request,
        pk,
        lambda d: services.reopen(d.pk, request.user, request.POST.get("note", "")),
        "Đã trả về dự thảo để sửa.",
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
    except ValidationError as exc:
        messages.error(request, _error_text(exc))
        return _back(document)
    messages.success(
        request,
        "Đã mở lần ban hành mới (giữ nguyên mã). Ghi Trang sửa đổi và Nội dung sửa đổi chính.",
    )
    return redirect("process_edit", document.pk)


@login_required
@require_POST
def assign_code(request, pk):
    document = _document(request, pk)
    try:
        document = services.assign_code(
            document.pk, request.user, request.POST.get("number", "").strip() or None
        )
    except ValidationError as exc:
        messages.error(request, _error_text(exc))
    else:  # the code goes into the message, hence into the activity log too
        messages.success(request, f"Đã cấp mã {document.code}.")
    return _back(document)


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
    messages.success(request, f"Đã ban hành lần {edition.label}.")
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


def _person(person):
    person = person or {}
    return {"name": person.get("name", ""), "title": person.get("title", "")}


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
    reviewers = [_person(r) for r in content.get("reviewers", [])]
    watermark = ""
    if edition.status == Edition.DRAFT:
        watermark = "BẢN DỰ THẢO"
    elif edition.status == Edition.CANCELLED:
        watermark = "ĐÃ HỦY"
    elif document.state == Document.RETIRED or (
        edition.status == Edition.ISSUED and document.current_edition_id != edition.pk
    ):
        watermark = "HẾT HIỆU LỰC"
    flowcharts = Attachment.objects.filter(
        edition=edition,
        kind=Attachment.FLOWCHART,
        removed_at__isnull=True,
        file__content_type__startswith="image/",
    )
    is_sop = document.doc_type == "SOP"
    context = {
        "document": document,
        "edition": edition,
        "content": content,
        "history": history,
        "author": _person(content.get("author")),
        "approver": _person(content.get("approver")),
        "reviewers": reviewers,
        "reviewer_rows": (reviewers + [_person({})] * 8)[: max(8, len(reviewers))]
        if is_sop
        else reviewers,
        "forms": [
            {**row, "code": form_code(document, row["no"])}
            for row in content.get("forms", [])
        ],
        "watermark": watermark,
        "flowcharts": flowcharts,
        "printed_at": timezone.localtime(),
        "text": {
            key: markup(content.get(key, ""))
            for key in (
                "purpose",
                "scope",
                "audience",
                "general_rules",
                "notes",
                "remarks",
                "flowchart_note",
            )
        },
        "distribution": content.get("distribution", {}),
        "steps": [
            {**step, "description_html": markup(step.get("description", ""))}
            for step in content.get("steps", [])
        ],
        "sections": [
            {"heading": s.get("heading", ""), "body": markup(s.get("body", ""))}
            for s in content.get("sections", [])
        ],
        "change_summary": markup(edition.change_summary),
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
        request.POST or None, users=candidates, roles=_role_choices(user)
    )
    if request.method == "POST" and form.is_valid():
        try:
            services.save_member(
                user,
                form.cleaned_data["user"],
                role=form.cleaned_data["role"],
                department_ids=[d.pk for d in form.cleaned_data["departments"]],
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
        initial={
            "user": row.user,
            "role": row.role,
            "departments": list(row.departments.all()),
        },
    )
    if request.method == "POST" and request.POST.get("remove") == "1":
        try:
            services.remove_member(user, row)
        except PermissionDenied as exc:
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
            )
        except (ValidationError, PermissionDenied) as exc:
            form.add_error(None, _error_text(exc))
        else:
            messages.success(request, "Đã lưu thành viên.")
            return redirect("process_members")
    return render(
        request, "workflows/member_form.html", {"form": form, "row": row}
    )

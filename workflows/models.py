"""Quy trình, quy định, hướng dẫn (SOP / QĐ / HD) theo phòng ban.

Own tables only (workflows_*). Codes follow QĐ-RISKC-001 "Quy định đặt mã tài
liệu": [Loại]-[Mã phòng ban]-[STT]; forms are [Mã gốc]-BM[XX]. A code, once
given, is never reused: documents that carry a code are never deleted.

Flow of an edition (owner decision 19/12/2026): Dự thảo -> Kiểm soát (every
assigned reviewer accepts) -> Phê duyệt (the assigned approver) -> the code is
given -> print, sign -> Ban hành. A reviewer or the approver can send it back,
and the author can take it back to edit, at any time before approval.

Access uses the module's own roles (workflows_member), so the models create no
Django permissions (default_permissions = ()): names such as add_document
would otherwise duplicate the warehouse permissions.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

DOC_TYPES = [
    ("SOP", "Quy trình"),
    ("QD", "Quy định"),
    ("HD", "Hướng dẫn"),
]
# Prefix printed in the code (Vietnamese "Đ" in QĐ, as in QĐ-RISKC-001).
CODE_PREFIX = {"SOP": "SOP", "QD": "QĐ", "HD": "HD"}


class Department(models.Model):
    code = models.CharField("Mã phòng ban", max_length=12, unique=True)
    name = models.CharField("Tên phòng ban", max_length=120)
    is_active = models.BooleanField("Đang sử dụng", default=True)
    # Numbers already used on paper before the software (the next code
    # continues after them, so legacy codes are never given twice).
    reserved_sop = models.PositiveIntegerField("SOP đã dùng đến số", default=0)
    reserved_qd = models.PositiveIntegerField("QĐ đã dùng đến số", default=0)
    reserved_hd = models.PositiveIntegerField("HD đã dùng đến số", default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()
        ordering = ["code"]
        verbose_name = "Phòng ban"
        verbose_name_plural = "Phòng ban"

    def __str__(self):
        return f"{self.code} – {self.name}"

    def reserved(self, doc_type):
        return getattr(self, "reserved_" + doc_type.lower())


class Member(models.Model):
    VIEWER = "viewer"
    AUTHOR = "author"
    MANAGER = "manager"
    ROLES = [
        (VIEWER, "Xem tài liệu"),
        (AUTHOR, "Soạn thảo"),
        (MANAGER, "Quản lý tài liệu"),
    ]
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="process_member",
    )
    role = models.CharField("Vai trò", max_length=10, choices=ROLES, default=VIEWER)
    # Director / approver: may be chosen as "Phê duyệt" (only an Admin sets it).
    can_approve = models.BooleanField("Được phê duyệt tài liệu", default=False)
    departments = models.ManyToManyField(
        Department, blank=True, related_name="members", verbose_name="Thuộc phòng ban"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        default_permissions = ()
        verbose_name = "Thành viên Quy trình"
        verbose_name_plural = "Thành viên Quy trình"

    def __str__(self):
        return f"{self.user} ({self.get_role_display()})"


class Document(models.Model):
    DRAFT = "draft"
    REVIEW = "review"
    ACTIVE = "active"
    RETIRED = "retired"
    CANCELLED = "cancelled"
    STATES = [
        (DRAFT, "Dự thảo"),
        (REVIEW, "Đang trình duyệt"),
        (ACTIVE, "Đã ban hành"),
        (RETIRED, "Hết hiệu lực"),
        (CANCELLED, "Đã hủy"),
    ]
    doc_type = models.CharField("Loại tài liệu", max_length=3, choices=DOC_TYPES)
    department = models.ForeignKey(
        Department,
        on_delete=models.PROTECT,
        related_name="documents",
        verbose_name="Phòng ban",
    )
    number = models.PositiveIntegerField("Số thứ tự", null=True, blank=True)
    code = models.CharField("Mã tài liệu", max_length=40, null=True, blank=True)
    title = models.CharField("Tên tài liệu", max_length=200)
    state = models.CharField(max_length=10, choices=STATES, default=DRAFT)
    current_edition = models.ForeignKey(
        "Edition",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    forms_issued_max = models.PositiveSmallIntegerField(default=0)
    retired_on = models.DateField("Ngày hết hiệu lực", null=True, blank=True)
    retire_reason = models.TextField("Lý do", blank=True)
    retired_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        default_permissions = ()
        ordering = ["department__code", "doc_type", "number", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["code"],
                condition=Q(code__isnull=False),
                name="workflows_document_code_unique",
            ),
            models.UniqueConstraint(
                fields=["department", "doc_type", "number"],
                condition=Q(number__isnull=False),
                name="workflows_document_number_unique",
            ),
        ]
        indexes = [models.Index(fields=["state", "doc_type"])]
        verbose_name = "Tài liệu"
        verbose_name_plural = "Tài liệu"

    def __str__(self):
        return f"{self.code or 'Chưa cấp mã'} · {self.title}"

    @property
    def type_label(self):
        return dict(DOC_TYPES)[self.doc_type]

    @property
    def prefix(self):
        return CODE_PREFIX[self.doc_type]


class Edition(models.Model):
    """One "lần ban hành" of a document, with its content and signatures."""

    DRAFT = "draft"
    REVIEW = "review"
    APPROVAL = "approval"
    APPROVED = "approved"
    ISSUED = "issued"
    CANCELLED = "cancelled"
    STATUSES = [
        (DRAFT, "Dự thảo"),
        (REVIEW, "Đang kiểm soát"),
        (APPROVAL, "Chờ phê duyệt"),
        (APPROVED, "Đã phê duyệt"),
        (ISSUED, "Đã ban hành"),
        (CANCELLED, "Đã hủy"),
    ]
    # Not issued and not cancelled: at most one per document.
    OPEN = (DRAFT, REVIEW, APPROVAL, APPROVED)
    # Waiting for a reviewer or the approver; content is locked.
    IN_FLOW = (REVIEW, APPROVAL)
    document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name="editions"
    )
    number = models.PositiveSmallIntegerField("Lần ban hành")
    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT)
    title = models.CharField("Tên tài liệu", max_length=200)
    # Structured content following the company templates (see content.py).
    content = models.JSONField(default=dict, blank=True)
    # False: an existing paper document registered as-is; its original is the
    # attached signed file, the software has no text of it.
    composed = models.BooleanField(default=True)
    issue_date = models.DateField("Ngày ban hành", null=True, blank=True)
    effective_date = models.DateField("Ngày hiệu lực", null=True, blank=True)
    change_pages = models.CharField("Trang sửa đổi", max_length=200, blank=True)
    change_summary = models.TextField("Nội dung sửa đổi chính", blank=True)
    return_note = models.TextField(blank=True)
    cancel_reason = models.TextField(blank=True)
    # "Lần trình": +1 at each submission; decisions of earlier rounds are reset.
    round = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    updated_at = models.DateTimeField(auto_now=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        default_permissions = ()
        ordering = ["document", "number", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "number"],
                condition=~Q(status="cancelled"),
                name="workflows_edition_number_unique",
            ),
            models.UniqueConstraint(
                fields=["document"],
                condition=Q(status__in=["draft", "review", "approval", "approved"]),
                name="workflows_edition_one_open",
            ),
        ]
        verbose_name = "Lần ban hành"
        verbose_name_plural = "Lần ban hành"

    def __str__(self):
        return f"{self.document} – lần {self.number:02d}"

    @property
    def is_open(self):
        return self.status in self.OPEN

    @property
    def in_flow(self):
        return self.status in self.IN_FLOW

    @property
    def label(self):
        return f"{self.number:02d}"


class Attachment(models.Model):
    SIGNED = "signed"
    FORM = "form"
    FLOWCHART = "flowchart"
    OTHER = "other"
    KINDS = [
        (SIGNED, "Bản đã ký (PDF)"),
        (FORM, "Biểu mẫu"),
        (FLOWCHART, "Lưu đồ quy trình"),
        (OTHER, "Tài liệu kèm theo"),
    ]
    edition = models.ForeignKey(
        Edition, on_delete=models.PROTECT, related_name="attachments"
    )
    kind = models.CharField(max_length=10, choices=KINDS)
    form_no = models.PositiveSmallIntegerField(null=True, blank=True)
    file = models.ForeignKey(
        "inventory.StoredFile", on_delete=models.PROTECT, related_name="+"
    )
    filename = models.CharField(max_length=150)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        default_permissions = ()
        ordering = ["kind", "form_no", "pk"]
        verbose_name = "Tệp đính kèm"
        verbose_name_plural = "Tệp đính kèm"

    def __str__(self):
        return self.filename


class Signer(models.Model):
    """A person on the edition's signature table (Soạn thảo / Kiểm soát /
    Phê duyệt), chosen from the software's accounts.

    name and title are a copy taken from the account (title: the job title set
    by Admin) so a printed or issued edition keeps what was approved. user is
    empty only for names typed before v135-thu2 (kept for history).
    """

    AUTHOR = "author"
    REVIEWER = "reviewer"
    APPROVER = "approver"
    ROLES = [
        (AUTHOR, "Soạn thảo"),
        (REVIEWER, "Kiểm soát"),
        (APPROVER, "Phê duyệt"),
    ]
    RANK = {AUTHOR: 1, REVIEWER: 2, APPROVER: 3}
    MAX = {AUTHOR: 2, REVIEWER: 8, APPROVER: 1}  # rows of biểu mẫu BM01
    PENDING = "pending"
    ACCEPTED = "accepted"
    RETURNED = "returned"
    DECISIONS = [
        (PENDING, "Chờ ý kiến"),
        (ACCEPTED, "Đồng ý"),
        (RETURNED, "Yêu cầu sửa"),
    ]
    edition = models.ForeignKey(
        Edition, on_delete=models.CASCADE, related_name="signers"
    )
    role = models.CharField(max_length=10, choices=ROLES)
    rank = models.PositiveSmallIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=0)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    name = models.CharField("Họ tên", max_length=120)
    title = models.CharField("Chức vụ", max_length=120, blank=True)
    decision = models.CharField(max_length=10, choices=DECISIONS, default=PENDING)
    decided_at = models.DateTimeField(null=True, blank=True)
    comment = models.TextField(blank=True)

    class Meta:
        default_permissions = ()
        ordering = ["edition", "rank", "position", "pk"]
        indexes = [models.Index(fields=["user", "role", "decision"])]
        verbose_name = "Người ký"
        verbose_name_plural = "Người ký"

    def __str__(self):
        return f"{self.get_role_display()}: {self.name}"

    def save(self, *args, **kwargs):
        self.rank = self.RANK.get(self.role, 9)
        super().save(*args, **kwargs)


class EditionEvent(models.Model):
    """What happened to an edition on its way to issue (shown as a timeline)."""

    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    RETURNED = "returned"
    WITHDRAWN = "withdrawn"
    APPROVED = "approved"
    REOPENED = "reopened"
    ISSUED = "issued"
    CANCELLED = "cancelled"
    ACTIONS = [
        (SUBMITTED, "Gửi trình duyệt"),
        (ACCEPTED, "Đồng ý"),
        (RETURNED, "Yêu cầu sửa"),
        (WITHDRAWN, "Rút về để sửa"),
        (APPROVED, "Phê duyệt"),
        (REOPENED, "Trả về dự thảo"),
        (ISSUED, "Ban hành"),
        (CANCELLED, "Hủy"),
    ]
    edition = models.ForeignKey(
        Edition, on_delete=models.CASCADE, related_name="events"
    )
    action = models.CharField(max_length=12, choices=ACTIONS)
    role = models.CharField(max_length=10, blank=True)
    round = models.PositiveSmallIntegerField(default=0)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    comment = models.TextField(blank=True)
    # "Gửi trình duyệt": what was sent (title, signers, content), so the people
    # who check it see what changed since the previous time (changes.py).
    snapshot = models.JSONField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        default_permissions = ()
        ordering = ["created_at", "pk"]
        verbose_name = "Lịch sử trình duyệt"
        verbose_name_plural = "Lịch sử trình duyệt"

    def __str__(self):
        return f"{self.get_action_display()} · {self.created_at:%d/%m/%Y %H:%M}"

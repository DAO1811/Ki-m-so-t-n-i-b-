"""What users did in the software (owner request 02/12/2026).

One row per sign-in, sign-out, failed sign-in, data-changing action and file
download/export. Rows are written once and never changed: the model refuses
updates/deletes and, on PostgreSQL, a trigger blocks UPDATE/DELETE as well.
No passwords, request bodies, file contents or chat messages are stored.
"""

from django.conf import settings
from django.db import models

RESULTS = [
    ("ok", "Thành công"),
    ("invalid", "Chưa lưu (dữ liệu chưa hợp lệ)"),
    ("failed", "Không thành công"),
    ("denied", "Bị chặn (không có quyền)"),
    ("error", "Lỗi hệ thống"),
]
CATEGORIES = [
    ("auth", "Đăng nhập & bảo mật"),
    ("inventory", "Phiếu kho"),
    ("catalog", "Hàng hóa & kho"),
    ("stocktake", "Kiểm kê"),
    ("deviation", "Xử lý sai lệch"),
    ("account", "Tài khoản & phân quyền"),
    ("rental", "Cho thuê đồ"),
    ("process", "Quy trình & tài liệu"),
    ("data", "Tải / xuất dữ liệu"),
    ("system", "Quản trị & khác"),
]


class AppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionError("Nhật ký hoạt động chỉ được ghi thêm.")

    def delete(self):
        raise PermissionError("Nhật ký hoạt động chỉ được ghi thêm.")


class Activity(models.Model):
    created_at = models.DateTimeField("Thời gian", auto_now_add=True, db_index=True)
    # No database constraint and DO_NOTHING: deleting an account never has to
    # touch (update) its history; the username below is kept as written.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        related_name="+",
        verbose_name="Tài khoản",
    )
    username = models.CharField("Tên đăng nhập", max_length=150, blank=True)
    full_name = models.CharField("Họ tên", max_length=150, blank=True)
    category = models.CharField(
        "Nhóm", max_length=16, choices=CATEGORIES, default="system"
    )
    action = models.CharField("Mã thao tác", max_length=100)
    label = models.CharField("Thao tác", max_length=160)
    target = models.CharField("Đối tượng", max_length=200, blank=True)
    object_type = models.CharField(max_length=16, blank=True)
    object_id = models.CharField(max_length=40, blank=True)
    result = models.CharField("Kết quả", max_length=10, choices=RESULTS, default="ok")
    note = models.CharField("Ghi chú", max_length=300, blank=True)
    method = models.CharField(max_length=8, blank=True)
    path = models.CharField("Đường dẫn", max_length=300, blank=True)
    status = models.PositiveSmallIntegerField(null=True, blank=True)
    ip = models.CharField("Địa chỉ IP", max_length=45, blank=True)
    device = models.CharField("Thiết bị", max_length=80, blank=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        verbose_name = "Nhật ký hoạt động"
        verbose_name_plural = "Nhật ký hoạt động"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="activity_user_time"),
            models.Index(
                fields=["category", "-created_at"], name="activity_category_time"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Nhật ký hoạt động chỉ được ghi thêm.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Nhật ký hoạt động chỉ được ghi thêm.")

    def __str__(self):
        return f"{self.created_at:%d/%m/%Y %H:%M} · {self.username} · {self.label}"

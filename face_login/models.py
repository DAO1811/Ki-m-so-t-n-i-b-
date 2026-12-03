"""Face sign-in data (owner request 30/11/2026). Only face signatures (128
numbers per sample, encrypted) are stored: never photos or video."""

import uuid

from django.conf import settings
from django.db import models


class FaceProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="face_profile",
        verbose_name="Tài khoản",
    )
    templates = models.BinaryField("Mẫu khuôn mặt (mã hóa)", editable=False)
    template_count = models.PositiveSmallIntegerField("Số mẫu", default=0)
    model = models.CharField("Bộ nhận diện", max_length=40, default="sface-2021dec")
    consent_at = models.DateTimeField("Đồng ý lưu đặc trưng khuôn mặt lúc")
    enrolled_at = models.DateTimeField("Đăng ký lúc", auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    failures = models.PositiveSmallIntegerField("Lần quét sai liên tiếp", default=0)
    window_started_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField("Khóa đến", null=True, blank=True)
    admin_unlock_required = models.BooleanField("Chờ Admin mở khóa", default=False)
    exempt_until = models.DateTimeField(
        "Tạm cho đăng nhập bằng mật khẩu đến", null=True, blank=True
    )

    class Meta:
        verbose_name = "Khuôn mặt đã đăng ký"
        verbose_name_plural = "Khuôn mặt đã đăng ký"

    def __str__(self):
        return f"Khuôn mặt của {self.user}"


class FaceDevice(models.Model):
    """A browser that proved it holds its own private key (never leaves it)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="face_devices",
        verbose_name="Tài khoản",
    )
    device_id = models.UUIDField("Mã thiết bị")
    public_key = models.JSONField("Khóa công khai")
    label = models.CharField("Thiết bị", max_length=120, blank=True)
    created_at = models.DateTimeField("Đăng ký lúc", auto_now_add=True)
    last_used_at = models.DateTimeField("Dùng gần nhất", null=True, blank=True)
    revoked_at = models.DateTimeField("Đã thu hồi lúc", null=True, blank=True)

    class Meta:
        verbose_name = "Thiết bị quét khuôn mặt"
        verbose_name_plural = "Thiết bị quét khuôn mặt"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "device_id"], name="face_device_unique_per_user"
            )
        ]

    def __str__(self):
        return f"{self.label or 'Thiết bị'} · {self.user}"


class FaceChallenge(models.Model):
    ENROLL, VERIFY, LOGIN = "enroll", "verify", "login"
    PURPOSES = [(ENROLL, "Đăng ký"), (VERIFY, "Xác minh"), (LOGIN, "Đăng nhập")]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purpose = models.CharField(max_length=10, choices=PURPOSES)
    session_hash = models.CharField(max_length=64)
    username = models.CharField(max_length=150, blank=True)
    turns = models.JSONField(default=list)
    flashes = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["expires_at"])]


class FaceAttempt(models.Model):
    """Audit trail of every server decision (no images)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Tài khoản",
    )
    username = models.CharField("Tên đăng nhập đã nhập", max_length=150, blank=True)
    purpose = models.CharField("Mục đích", max_length=10)
    success = models.BooleanField("Thành công")
    reason = models.CharField("Lý do", max_length=120, blank=True)
    score = models.FloatField("Độ giống", null=True, blank=True)
    other_score = models.FloatField("Giống người khác nhất", null=True, blank=True)
    liveness = models.JSONField("Kiểm tra người thật", default=dict, blank=True)
    device = models.ForeignKey(
        FaceDevice,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="Thiết bị",
    )
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField("Lúc", auto_now_add=True)

    class Meta:
        verbose_name = "Lần quét khuôn mặt"
        verbose_name_plural = "Nhật ký quét khuôn mặt"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "created_at"])]


class FaceExemption(models.Model):
    """Admin lets one account sign in with the password only, for a while
    (no camera on that computer, broken camera, not registered yet)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="face_exemption",
        verbose_name="Tài khoản",
    )
    until = models.DateTimeField("Cho đăng nhập bằng mật khẩu đến")
    reason = models.CharField("Lý do", max_length=200, blank=True)
    created_at = models.DateTimeField("Tạo lúc", auto_now_add=True)

    class Meta:
        verbose_name = "Miễn quét khuôn mặt tạm thời"
        verbose_name_plural = "Miễn quét khuôn mặt tạm thời"

    def __str__(self):
        return f"{self.user} đến {self.until:%d/%m/%Y %H:%M}"

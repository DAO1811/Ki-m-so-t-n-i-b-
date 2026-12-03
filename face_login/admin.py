from datetime import timedelta

from django.contrib import admin, messages
from django.utils import timezone

from .models import FaceAttempt, FaceDevice, FaceExemption, FaceProfile


@admin.register(FaceProfile)
class FaceProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "template_count",
        "enrolled_at",
        "failures",
        "admin_unlock_required",
        "locked_until",
        "exempt_until",
    )
    search_fields = ("user__username", "user__first_name")
    readonly_fields = (
        "user",
        "template_count",
        "model",
        "consent_at",
        "enrolled_at",
        "failures",
        "locked_until",
        "admin_unlock_required",
        "exempt_until",
    )
    exclude = ("templates", "window_started_at")
    actions = ("unlock_selected", "allow_password_24h", "reset_selected")

    def has_add_permission(self, request):
        return False

    @admin.action(description="Mở khóa quét khuôn mặt")
    def unlock_selected(self, request, queryset):
        count = queryset.update(
            failures=0,
            window_started_at=None,
            locked_until=None,
            admin_unlock_required=False,
        )
        self.message_user(request, f"Đã mở khóa {count} tài khoản.", messages.SUCCESS)

    @admin.action(
        description="Tạm cho đăng nhập bằng mật khẩu 24 giờ (máy hỏng camera)"
    )
    def allow_password_24h(self, request, queryset):
        count = queryset.update(exempt_until=timezone.now() + timedelta(hours=24))
        self.message_user(
            request,
            f"Đã tạm miễn quét mặt 24 giờ cho {count} tài khoản.",
            messages.WARNING,
        )

    @admin.action(description="Đặt lại khuôn mặt (đăng ký lại khi đăng nhập)")
    def reset_selected(self, request, queryset):
        users = [profile.user_id for profile in queryset]
        FaceDevice.objects.filter(user_id__in=users).delete()
        count, _ = queryset.delete()
        self.message_user(
            request,
            f"Đã đặt lại khuôn mặt của {len(users)} tài khoản.",
            messages.SUCCESS,
        )


@admin.register(FaceDevice)
class FaceDeviceAdmin(admin.ModelAdmin):
    list_display = ("user", "label", "created_at", "last_used_at", "revoked_at")
    search_fields = ("user__username",)
    readonly_fields = (
        "user",
        "device_id",
        "public_key",
        "label",
        "created_at",
        "last_used_at",
        "revoked_at",
    )
    actions = ("revoke_selected",)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Thu hồi thiết bị (phải nhập mật khẩu + quét mặt lại)")
    def revoke_selected(self, request, queryset):
        count = queryset.filter(revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
        self.message_user(request, f"Đã thu hồi {count} thiết bị.", messages.SUCCESS)


@admin.register(FaceAttempt)
class FaceAttemptAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "user",
        "username",
        "purpose",
        "success",
        "reason",
        "score",
        "other_score",
        "ip",
    )
    list_filter = ("success", "purpose")
    search_fields = ("username", "user__username", "reason")
    readonly_fields = [field.name for field in FaceAttempt._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(FaceExemption)
class FaceExemptionAdmin(admin.ModelAdmin):
    """For accounts on a computer without a camera, or not registered yet."""

    list_display = ("user", "until", "reason", "created_at")
    search_fields = ("user__username", "user__first_name", "reason")
    fields = ("user", "until", "reason")

    def get_changeform_initial_data(self, request):
        return {"until": timezone.now() + timedelta(hours=24)}

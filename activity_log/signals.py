"""Sign-in, sign-out and failed sign-in (password, face scan or passkey)."""

from django.contrib.auth import get_user_model
from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

from . import recorder


def _method(request):
    path = getattr(request, "path", "") or ""
    if path.startswith("/face/"):
        return "Đăng nhập bằng khuôn mặt"
    if path.startswith("/passkeys/"):
        return "Đăng nhập bằng Face ID (passkey)"
    if path.startswith("/admin/"):
        return "Đăng nhập trang quản trị"
    return "Đăng nhập bằng mật khẩu"


@receiver(user_logged_in, dispatch_uid="activity_log.login")
def logged_in(sender, request, user, **kwargs):
    recorder.record(
        request, user=user, action="login", label=_method(request), category="auth"
    )


@receiver(user_logged_out, dispatch_uid="activity_log.logout")
def logged_out(sender, request, user, **kwargs):
    if user is not None:
        recorder.record(
            request, user=user, action="logout", label="Đăng xuất", category="auth"
        )


@receiver(user_login_failed, dispatch_uid="activity_log.login_failed")
def login_failed(sender, credentials, request=None, **kwargs):
    # Keep the typed name only when it is a real account: a password typed
    # into the user name box by mistake must never be stored.
    typed = str((credentials or {}).get("username", "") or "")[:150]
    model = get_user_model()
    user = (
        model.objects.filter(**{model.USERNAME_FIELD + "__iexact": typed}).first()
        if typed
        else None
    )
    recorder.record(
        request,
        user=user,
        action="login_failed",
        label="Đăng nhập sai",
        category="auth",
        result="failed",
        note="" if user else "Tên đăng nhập không có trong phần mềm",
    )

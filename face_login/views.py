import json
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from . import services
from .models import FaceChallenge

CONSENT = (
    "Tôi đồng ý cho phần mềm lưu đặc trưng khuôn mặt của tôi (dãy số đã mã hóa, "
    "không lưu ảnh hay video) chỉ để đăng nhập. Dữ liệu được xóa khi quản trị viên "
    "đặt lại hoặc khi tài khoản bị xóa."
)


def _next(value):
    from passkeys.services import safe_next

    target = safe_next(value or "/")
    return "/" if target.startswith(("/face", "/unlock", "/login")) else target


def api(*, authenticated):
    def decorate(fn):
        @wraps(fn)
        @require_POST
        @never_cache
        def inner(request):
            if not services.enabled():
                return JsonResponse(
                    {"error": "Chưa bật đăng nhập bằng khuôn mặt."}, status=404
                )
            if authenticated and not request.user.is_authenticated:
                return JsonResponse(
                    {"error": "Phiên đăng nhập đã hết. Hãy đăng nhập lại."}, status=401
                )
            if not authenticated and request.user.is_authenticated:
                return JsonResponse(
                    {"error": "Bạn đã đăng nhập.", "redirect": "/"}, status=409
                )
            try:
                if (
                    request.content_type != "application/json"
                    or len(request.body) > 80000
                ):
                    raise services.FaceError("Yêu cầu không hợp lệ.")
                data = json.loads(request.body)
                if not isinstance(data, dict):
                    raise services.FaceError("Yêu cầu không hợp lệ.")
                return JsonResponse(fn(request, data))
            except services.FaceError as exc:
                response = JsonResponse({"error": str(exc)}, status=exc.status)
                if exc.status == 429:
                    response["Retry-After"] = "60"
                return response
            except DatabaseError:
                return JsonResponse(
                    {"error": "Máy chủ đang bận. Vui lòng thử lại."}, status=503
                )
            except (ValueError, TypeError, UnicodeError):
                return JsonResponse({"error": "Yêu cầu không hợp lệ."}, status=400)

        return inner

    return decorate


@login_required
@require_GET
@never_cache
def scan(request):
    """Register the face (first time) or prove it (after the password, on a
    new device, or when the session was locked)."""
    target = _next(request.GET.get("next"))
    if not services.required(request.user):
        return redirect(target)
    from passkeys.services import app_lock_applies, identity, lock

    profile = services.profile_of(request.user)
    if (
        profile is not None
        and services.session_ok(request)
        and request.session.get("app_locked") is not True
    ):
        return redirect(target)
    if app_lock_applies(request) and services.session_ok(request):
        lock(request)  # back/forward cannot skip the scan
    name, initial = identity(request.user)
    return render(
        request,
        "face_login/scan.html",
        {
            "mode": "verify" if profile else "enroll",
            "next": target,
            "face_name": name,
            "face_initial": initial,
            "consent_text": CONSENT,
            "locked": services.is_locked(profile),
            "lock_message": services.lock_message(profile) if profile else "",
        },
    )


@api(authenticated=True)
def challenge(request, data):
    purpose = data.get("purpose")
    if purpose not in (FaceChallenge.ENROLL, FaceChallenge.VERIFY):
        raise services.FaceError("Yêu cầu không hợp lệ.")
    return services.new_challenge(request, purpose)


@api(authenticated=False)
def login_challenge(request, data):
    return services.new_challenge(
        request, FaceChallenge.LOGIN, str(data.get("username", ""))[:150]
    )


@api(authenticated=True)
def enroll(request, data):
    services.enroll(request, data)
    return {"redirect": _next(data.get("next"))}


@api(authenticated=True)
def verify(request, data):
    services.verify(request, data)
    return {"redirect": _next(data.get("next"))}


@api(authenticated=False)
def login(request, data):
    services.login_with_face(request, data)
    from passkeys.services import identity

    name, _initial = identity(request.user)
    return {
        "redirect": _next(data.get("next")),
        "name": name,
        "username": request.user.get_username(),
    }

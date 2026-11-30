from urllib.parse import quote

from django.http import JsonResponse
from django.shortcuts import redirect

from . import services


class FaceGateMiddleware:
    """With face sign-in on, a signed-in session can do nothing until the face
    was registered or proven in this session (after the password too)."""

    OPEN_PATHS = ("/static/", "/healthz/", "/login/", "/logout/", "/face/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            services.enabled()
            and request.user.is_authenticated
            and not request.path.startswith(self.OPEN_PATHS)
            and not services.session_ok(request)
            and services.required(request.user)
        ):
            wants_json = (
                "application/json" in request.headers.get("Accept", "")
                or request.headers.get("X-Requested-With") == "XMLHttpRequest"
                or "/api/" in request.path
                or request.method not in ("GET", "HEAD")
            )
            if wants_json:
                return JsonResponse(
                    {
                        "error": "Cần quét khuôn mặt để tiếp tục.",
                        "locked": True,
                        "unlock": "/face/",
                    },
                    status=423,
                )
            return redirect(
                "/face/?next=" + quote(request.get_full_path(), safe="/?=&")
            )
        return self.get_response(request)

"""Refusals that page scripts can read (v132).

A permission refusal used to be the HTML "Chưa có quyền truy cập" page for
every request. Page scripts (chat, assistant, stocktake...) could not read it
and could not tell it from the refusal of an out-of-date page (security token),
so they guessed the reason. Script requests now get the reason as JSON; pages
the browser opens keep the HTML page. Out-of-date pages keep Django's HTML 403,
which is how the scripts recognise them (static/face/scan.js since v131).
"""

from django.http import JsonResponse
from django.views.defaults import permission_denied as permission_page

FORBIDDEN = "Bạn chưa được admin cấp quyền cho mục hoặc thao tác này."


def from_script(request):
    """Whether a page script sent the request, not the browser opening a page."""
    return (
        "application/json" in request.headers.get("Accept", "")
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        or "X-CSRFToken" in request.headers
        or "/api/" in request.path
    )


def permission_denied(request, exception=None):
    if from_script(request):
        message = str(exception or "").strip() or FORBIDDEN
        return JsonResponse({"error": message, "code": "forbidden"}, status=403)
    return permission_page(request, exception)

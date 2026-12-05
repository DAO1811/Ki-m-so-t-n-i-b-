from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path

from login_guard.views import GuardedLoginView

from .health import health

urlpatterns = [
    path("", include("passkeys.urls")),
    path("", include("face_login.urls")),
    path("healthz/", health, name="health"),
    path("", include("device_sessions.urls")),
    path("admin/", admin.site.urls),
    path("login/", GuardedLoginView.as_view(), name="login"),
    path("logout/", auth.LogoutView.as_view(), name="logout"),
    path("", include("core.urls")),
    path("processes/", include("workflows.urls")),
    path("human-resources/", include("people.urls")),
    path("deviations/", include("deviations.urls")),
    path("chat/", include("chat.urls")),
    path("assistant/", include("ai_assistant.urls")),
    path("", include("activity_log.urls")),
    path("", include("rental.urls")),
    path("", include("inventory.urls")),
]
# Script requests get the reason of a refusal as JSON (config/errors.py).
handler403 = "config.errors.permission_denied"
admin.site.site_header = "Kho Việt · Quản trị hệ thống"
admin.site.site_title = "Kho Việt"
admin.site.index_title = "Danh mục, nhân viên và phân quyền"

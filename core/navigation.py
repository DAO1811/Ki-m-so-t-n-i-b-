"""Side menu of the administration module (Quản trị hệ thống)."""

from django.urls import reverse

from passkeys.services import available as passkeys_available


def administration_menu(request, route, access):
    def link(name, label, icon, names=()):
        return {
            "label": label,
            "icon": icon,
            "url": reverse(name),
            "active": route in (names or (name,)),
        }

    items = [
        link("password_change", "Đổi mật khẩu", "lock"),
        link("device_sessions", "Thiết bị đang đăng nhập", "shield"),
    ]
    if passkeys_available():
        items.append(link("passkeys_manage", "Đăng nhập bằng Face ID", "shield"))
    if access.get("team_view"):
        items.append(
            link(
                "team",
                "Tài khoản & phân quyền" if access["admin"] else "Nhân viên",
                "users",
                ("team", "employee_new", "employee_edit"),
            )
        )
    if access.get("admin"):
        items += [
            link("drive_settings", "Lưu trữ Google Drive", "file"),
            link("storage_settings", "Dung lượng & báo cáo", "grid"),
            link("activity_log", "Nhật ký hoạt động", "history"),
        ]
    return [{"label": "QUẢN TRỊ HỆ THỐNG", "items": items}]

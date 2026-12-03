from foundation.modules import Module, register

from .navigation import administration_menu


def administration_guard(request, name, kwargs, codes):
    if name == "password_change":
        return True
    if name == "team":
        return "team_view" in codes
    return False  # creating or editing accounts is Admin-only


register(
    Module(
        key="administration",
        label="Quản trị hệ thống",
        icon="settings",
        order=90,
        menu=administration_menu,
        view_prefixes=("core.",),
        guard=administration_guard,
        labels={
            "password_change": "Đổi mật khẩu",
            "device_sessions": "Thiết bị đang đăng nhập",
            "activity_log": "Nhật ký hoạt động",
            "team": "Nhân viên & phân quyền",
            "employee_new": "Thêm nhân viên",
            "employee_edit": "Sửa nhân viên",
        },
    )
)

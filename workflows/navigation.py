"""Menu of the Quy trình module (shown only to its members and Admins)."""

from django.urls import reverse

from . import access

LABELS = {
    "processes": "Quy trình & tài liệu",
    "process_new": "Soạn tài liệu mới",
    "process_register": "Đăng ký tài liệu đã có",
    "process_detail": "Chi tiết tài liệu",
    "process_edit": "Soạn nội dung tài liệu",
    "process_guide": "Hướng dẫn soạn tài liệu",
    "process_departments": "Phòng ban",
    "process_department_edit": "Sửa phòng ban",
    "process_members": "Thành viên phân hệ Quy trình",
    "process_member_edit": "Thành viên phân hệ Quy trình",
}
GROUPS = {
    "processes": {"processes", "process_detail", "process_edit"},
    "process_departments": {"process_departments", "process_department_edit"},
    "process_members": {"process_members", "process_member_edit"},
}


def modules(user, route):
    if not access.can_use(user):
        return []

    def link(name, label, icon):
        return {
            "label": label,
            "icon": icon,
            "url": reverse(name),
            "active": route in GROUPS.get(name, {name}),
        }

    items = [link("processes", "Tài liệu theo phòng ban", "file")]
    if access.can_author(user):
        items.append(link("process_new", "Soạn tài liệu mới", "plus"))
    items.append(link("process_guide", "Hướng dẫn soạn", "shield"))
    sections = [{"label": "QUY TRÌNH & TÀI LIỆU", "items": items}]
    if access.is_manager(user):
        sections.append(
            {
                "label": "QUẢN LÝ TÀI LIỆU",
                "items": [
                    link("process_register", "Đăng ký tài liệu đã có", "upload"),
                    link("process_departments", "Phòng ban", "grid"),
                    link("process_members", "Thành viên", "users"),
                ],
            }
        )
    return [("processes", "Quy trình", "file", sections)]

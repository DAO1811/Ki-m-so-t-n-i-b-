"""Menu of the rental module (shown only to people allowed to use it)."""

from django.urls import reverse

from .access import can_manage, can_use

LABELS = {
    "rental_dashboard": "Tổng quan cho thuê",
    "rental_bookings": "Đơn thuê",
    "rental_booking_new": "Tạo đơn thuê",
    "rental_booking_detail": "Chi tiết đơn thuê",
    "rental_booking_edit": "Sửa đơn thuê",
    "rental_customers": "Khách thuê",
    "rental_items": "Kho đồ cho thuê",
    "rental_item_detail": "Thẻ kho đồ",
    "rental_item_new": "Thêm đồ cho thuê",
    "rental_item_edit": "Sửa thông tin đồ",
    "rental_design_new": "Thêm mẫu đồ",
    "rental_design_detail": "Mẫu đồ",
    "rental_design_edit": "Sửa mẫu đồ",
    "rental_cashbook": "Sổ quỹ cho thuê",
    "rental_reports": "Báo cáo cho thuê",
    "rental_settings": "Cài đặt cho thuê",
}
GROUPS = {
    "rental_bookings": {
        "rental_bookings",
        "rental_booking_new",
        "rental_booking_detail",
        "rental_booking_edit",
    },
    "rental_items": {
        "rental_items",
        "rental_item_detail",
        "rental_item_new",
        "rental_item_edit",
        "rental_design_new",
        "rental_design_detail",
        "rental_design_edit",
    },
}


def modules(user, route):
    if not can_use(user):
        return []

    def link(name, label, icon):
        names = GROUPS.get(name, {name})
        return {
            "label": label,
            "icon": icon,
            "url": reverse(name),
            "active": route in names,
        }

    sections = [
        {
            "label": "CHO THUÊ ĐỒ",
            "items": [
                link("rental_dashboard", "Hôm nay", "chart"),
                link("rental_bookings", "Đơn thuê", "file"),
                link("rental_items", "Kho đồ", "box"),
                link("rental_customers", "Khách thuê", "users"),
            ],
        }
    ]
    if can_manage(user):
        sections.append(
            {
                "label": "TIỀN & BÁO CÁO",
                "items": [
                    link("rental_cashbook", "Sổ quỹ", "money"),
                    link("rental_reports", "Báo cáo", "grid"),
                    link("rental_settings", "Cài đặt", "settings"),
                ],
            }
        )
    return [("rental", "Cho thuê đồ", "money", sections)]

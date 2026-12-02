"""Plain-language names of rental actions for the activity log (optional)."""


def describe(pk):
    from .models import Booking

    booking = Booking.objects.select_related("customer").filter(pk=pk).first()
    return f"{booking.code} · {booking.customer.name}" if booking else ""


def describe_item(pk):
    from .models import Item

    item = Item.objects.filter(pk=pk).first()
    return f"{item.code} · {item.name}" if item else ""


ACTIVITY = {
    "prefix": "rental_",
    "category": "rental",
    "labels": {
        "rental_booking_new": "Tạo đơn thuê đồ",
        "rental_booking_edit": "Sửa đơn thuê đồ",
        "rental_deposit": "Ghi nhận tiền cọc giữ đồ",
        "rental_pickup": "Giao đồ cho khách (thu tiền thuê + thế chân)",
        "rental_return": "Nhận lại đồ",
        "rental_settle": "Tất toán đơn thuê",
        "rental_cancel": "Hủy đơn thuê",
        "rental_void_payment": "Hủy dòng tiền ghi nhầm",
        "rental_item_new": "Thêm đồ cho thuê",
        "rental_item_edit": "Sửa thông tin đồ cho thuê",
        "rental_stock_adjust": "Điều chỉnh kho đồ (thẻ kho)",
        "rental_settings": "Sửa cài đặt cho thuê",
    },
    "downloads": {
        "rental_cashbook": "Xuất sổ quỹ cho thuê",
        "rental_reports": "Xuất báo cáo cho thuê",
        "rental_bookings": "Xuất danh sách đơn thuê",
    },
    "targets": {
        name: ("rental", "pk")
        for name in (
            "rental_booking_detail",
            "rental_booking_edit",
            "rental_deposit",
            "rental_pickup",
            "rental_return",
            "rental_settle",
            "rental_cancel",
        )
    }
    | {
        name: ("rental_item", "pk")
        for name in ("rental_item_detail", "rental_item_edit", "rental_stock_adjust")
    },
    "links": {"rental": "rental_booking_detail", "rental_item": "rental_item_detail"},
    "describers": {"rental": describe, "rental_item": describe_item},
}

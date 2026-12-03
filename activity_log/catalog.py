"""What each screen action means in the activity log, in plain Vietnamese.

Only data-changing requests (POST, PUT, PATCH, DELETE) and downloads (a
response sent as an attachment) are recorded. Page views are not recorded, to
keep the log small enough for the 1 GB database quota.
"""

# Not user actions worth a row, or recorded elsewhere:
# - sign-in ceremonies: the sign-in itself is recorded by the login signal;
# - app-lock keep-alive and unlock: technical, several times an hour;
# - chat messages, reactions and calls: private conversations;
# - AI questions: kept in the AI tool audit;
# - switching the warehouse in the top bar and product lookups: no data change.
SKIP_NAMES = {
    "login",
    "logout",
    "health",
    "passkeys_login_options",
    "passkeys_login_verify",
    "passkeys_register_options",
    "app_unlock",
    "app_unlock_options",
    "app_unlock_verify",
    "app_unlock_password",
    "app_unlock_ping",
    "app_unlock_lock",
    "chat_send",
    "chat_read",
    "chat_typing",
    "chat_react",
    "chat_files",
    "chat_file",
    "chat_call_start",
    "chat_call_action",
    "chat_call_signal",
    "chat_call_events",
    "assistant_context",
    "assistant_cloud_status",
    "assistant_cloud_start",
    "assistant_cloud_result",
    "assistant_cloud_cancel",
    "warehouse_scope",
    "stocktake_lookup",
    "availability",
    "drive_picker_token",
    "admin:login",
    "admin:logout",
    "admin:jsi18n",
}
FACE_API = "/face/api/"  # sign-in/unlock scans: kept in the face scan log
FACE_ENROLL = "/face/api/enroll/"

LABELS = {
    FACE_ENROLL: "Đăng ký khuôn mặt",
    "document_new": "Lập phiếu",
    "operation_new": "Lập phiếu",
    "document_edit": "Sửa phiếu / gửi duyệt lại",
    "document_post": "Duyệt phiếu",
    "document_close": "Xử lý phiếu",
    "receipt_attachment_add": "Bổ sung hồ sơ phiếu",
    "receipt_attachment_void": "Đánh dấu hồ sơ không sử dụng",
    "receipt_import": "Lập phiếu nhập từ Excel",
    "issue_import": "Lập phiếu xuất từ Excel",
    "loan_return": "Lập phiếu trả hàng mượn",
    "loan_return_edit": "Sửa phiếu trả hàng mượn",
    "product_new": "Thêm hàng hóa",
    "product_edit": "Sửa hàng hóa",
    "product_photo_add": "Thêm ảnh hàng hóa",
    "product_import": "Nhập danh mục hàng hóa từ Excel",
    "product_labels": "In tem QR",
    "warehouse_new": "Thêm kho",
    "warehouse_edit": "Sửa kho / phân công",
    "custom_fields": "Sửa thông tin tự thêm",
    "stocktakes": "Tạo đợt kiểm kê",
    "stocktake_begin": "Bắt đầu kiểm kê",
    "stocktake_count": "Nhập số đếm kiểm kê",
    "stocktake_submit": "Nộp kết quả kiểm kê",
    "stocktake_cancel": "Hủy đợt kiểm kê",
    "stocktake_paper": "In phiếu đếm kiểm kê",
    "employee_new": "Thêm tài khoản nhân viên",
    "employee_edit": "Sửa tài khoản / phân quyền",
    "employee_logout_everywhere": "Đăng xuất nhân viên khỏi mọi thiết bị",
    "password_change": "Đổi mật khẩu",
    "device_session_logout": "Đăng xuất một thiết bị",
    "device_sessions_logout_others": "Đăng xuất các thiết bị khác",
    "passkeys_register_verify": "Bật đăng nhập Face ID (passkey)",
    "passkeys_remove": "Gỡ Face ID (passkey)",
    "deviation_new": "Ghi nhận sai lệch",
    "deviation_edit": "Sửa hồ sơ sai lệch",
    "deviation_analysis": "Phân tích nguyên nhân sai lệch",
    "deviation_assign": "Phân công xử lý sai lệch",
    "deviation_transition": "Chuyển bước hồ sơ sai lệch",
    "deviation_action_new": "Thêm biện pháp xử lý",
    "deviation_action_edit": "Sửa biện pháp xử lý",
    "deviation_action_work": "Cập nhật tiến độ xử lý",
    "deviation_extension": "Xin gia hạn xử lý",
    "deviation_extension_decide": "Xét đề nghị gia hạn",
    "deviation_evaluate": "Đánh giá kết quả xử lý",
    "deviation_upload": "Tải lên tệp bằng chứng",
    "deviation_void_file": "Hủy tệp bằng chứng",
    "deviation_approval_decide": "Duyệt hồ sơ sai lệch",
    "deviation_approval_recall": "Thu hồi trình duyệt sai lệch",
    "deviation_settings": "Sửa cấu hình xử lý sai lệch",
    "deviation_category": "Thêm nhóm sai lệch",
    "deviation_category_edit": "Sửa nhóm sai lệch",
    "chat_create": "Tạo cuộc trò chuyện / nhóm",
    "chat_manage": "Quản lý nhóm trò chuyện",
    "storage_measure": "Kiểm tra dung lượng",
    "storage_drive_usage": "Kiểm tra dung lượng Google Drive",
    "storage_export": "Xuất báo cáo tháng lên Google Sheets",
    "drive_connect": "Kết nối Google Drive",
    "drive_folder": "Chọn thư mục Google Drive",
    "drive_check": "Kiểm tra kết nối Google Drive",
}
DOWNLOAD_LABELS = {
    "storage_download": "Tải báo cáo dung lượng",
    "documents": "Xuất danh sách phiếu",
    "stock": "Xuất tồn kho",
    "ledger": "Xuất thẻ kho",
    "reports": "Xuất báo cáo",
    "receipt_template": "Tải mẫu Excel phiếu nhập",
    "receipt_import": "Tải tệp Excel phiếu nhập",
    "issue_template": "Tải mẫu Excel phiếu xuất",
    "product_import_template": "Tải mẫu Excel danh mục",
    "private_file": "Tải tệp đính kèm",
    "deviation_file": "Tải tệp bằng chứng sai lệch",
    "activity_log": "Xuất nhật ký hoạt động",
}
KIND_LABELS = {
    "IN": "Lập phiếu nhập kho",
    "OUT": "Lập phiếu xuất kho",
    "TRANSFER": "Lập phiếu chuyển kho",
    "LOAN": "Lập phiếu cho mượn",
    "RETURN": "Lập phiếu trả hàng",
    "COUNT": "Lập phiếu kiểm kê",
    "ADJUST": "Lập phiếu điều chỉnh tồn",
}
CLOSE_LABELS = {"REJECT": "Yêu cầu sửa phiếu", "CANCEL": "Hủy phiếu chưa ghi sổ"}
# Short choice fields worth keeping (never free text): decision buttons.
CHOICE_FIELDS = ("approve", "decision", "command", "outcome")
CHOICE_WORDS = {"yes": "đồng ý", "no": "không đồng ý"}
ADMIN_WORDS = {
    "add": "thêm",
    "change": "sửa",
    "delete": "xóa",
    "changelist": "thao tác hàng loạt",
    "history": "xem lịch sử",
}

# url name -> (object type, URL keyword) for the record the action is about.
TARGETS = {
    "document_edit": ("document", "pk"),
    "document_post": ("document", "pk"),
    "document_close": ("document", "pk"),
    "document_detail": ("document", "pk"),
    "receipt_attachment_add": ("document", "pk"),
    "receipt_attachment_void": ("attachment", "pk"),
    "product_edit": ("product", "pk"),
    "product_photo_add": ("product", "pk"),
    "product_detail": ("product", "pk"),
    "warehouse_edit": ("warehouse", "pk"),
    "stocktake_detail": ("stocktake", "pk"),
    "stocktake_begin": ("stocktake", "pk"),
    "stocktake_count": ("stocktake", "pk"),
    "stocktake_submit": ("stocktake", "pk"),
    "stocktake_cancel": ("stocktake", "pk"),
    "stocktake_paper": ("stocktake", "pk"),
    "stocktake_report": ("stocktake", "pk"),
    "employee_edit": ("user", "pk"),
    "employee_logout_everywhere": ("user", "pk"),
    "deviation_detail": ("deviation", "pk"),
}
TARGETS.update(
    {
        name: ("deviation", "pk")
        for name in LABELS
        if name.startswith("deviation_")
        and name not in {"deviation_new", "deviation_settings"}
        and not name.startswith("deviation_category")
    }
)
# Where a record opens in the software.
LINKS = {
    "document": "document_detail",
    "product": "product_detail",
    "warehouse": "warehouse_edit",
    "stocktake": "stocktake_detail",
    "user": "employee_edit",
    "deviation": "deviation_detail",
}


# Other modules may describe their own actions without this module importing
# them (a module that is later moved to its own software just drops out).
CATEGORY_PREFIXES = {}
DESCRIBERS = {}


def register(
    *, prefix, category, labels=(), downloads=(), targets=(), links=(), describers=()
):
    """Called from another app's ready(); all arguments are plain mappings."""
    CATEGORY_PREFIXES[prefix] = category
    LABELS.update(labels)
    DOWNLOAD_LABELS.update(downloads)
    TARGETS.update(targets)
    LINKS.update(links)
    DESCRIBERS.update(describers)


def category(name):
    for prefix, group in CATEGORY_PREFIXES.items():
        if name.startswith(prefix):
            return group
    if name in {"login", "logout", "login_failed", FACE_ENROLL} or name.startswith(
        ("password_", "passkeys_", "device_session")
    ):
        return "auth"
    if name.startswith(("employee_",)):
        return "account"
    if name.startswith(("stocktake",)):
        return "stocktake"
    if name.startswith("deviation_"):
        return "deviation"
    if name.startswith(("product_", "warehouse_")) or name == "custom_fields":
        return "catalog"
    if name.startswith(("document_", "operation_", "receipt_", "issue_", "loan_")):
        return "inventory"
    return "system"

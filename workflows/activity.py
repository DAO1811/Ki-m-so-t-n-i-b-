"""Plain-language names of Quy trình actions for the activity log."""


def describe(pk):
    from .models import Document

    document = Document.objects.filter(pk=pk).first()
    if not document:
        return ""
    return f"{document.code or 'Chưa cấp mã'} · {document.title}"


def describe_file(pk):
    from .models import Attachment

    attachment = (
        Attachment.objects.select_related("edition__document").filter(pk=pk).first()
    )
    if not attachment:
        return ""
    document = attachment.edition.document
    return f"{document.code or 'Chưa cấp mã'} · {attachment.filename}"


DOCUMENT_ROUTES = (
    "process_detail",
    "process_edit",
    "process_submit",
    "process_review",
    "process_approve",
    "process_withdraw",
    "process_reopen",
    "process_cancel",
    "process_revise",
    "process_issue",
    "process_retire",
    "process_file_add",
    "process_print",
)
ACTIVITY = {
    "prefix": "process_",
    "category": "process",
    "labels": {
        "process_new": "Tạo bản dự thảo quy trình / quy định / hướng dẫn",
        "process_register": "Đăng ký tài liệu đã ban hành trên giấy",
        "process_edit": "Lưu nội dung bản dự thảo tài liệu",
        "process_submit": "Gửi trình duyệt tài liệu (Kiểm soát → Phê duyệt)",
        "process_review": "Kiểm soát tài liệu (đồng ý / yêu cầu sửa)",
        "process_approve": "Phê duyệt tài liệu (phê duyệt, cấp mã / trả về)",
        "process_withdraw": "Rút tài liệu về để sửa",
        "process_reopen": "Trả bản đã phê duyệt về dự thảo",
        "process_cancel": "Hủy bản dự thảo tài liệu",
        "process_revise": "Mở lần ban hành mới (sửa đổi tài liệu)",
        "process_issue": "Ban hành tài liệu",
        "process_retire": "Thu hồi tài liệu (hết hiệu lực)",
        "process_file_add": "Tải tệp lên tài liệu (Google Drive)",
        "process_file_remove": "Gỡ tệp khỏi tài liệu",
        "process_departments": "Thêm phòng ban (Quy trình)",
        "process_department_edit": "Sửa phòng ban (Quy trình)",
        "process_members": "Thêm thành viên phân hệ Quy trình",
        "process_member_edit": "Sửa / gỡ thành viên phân hệ Quy trình",
    },
    "downloads": {"process_file": "Tải tệp tài liệu quy trình"},
    "targets": {name: ("process", "pk") for name in DOCUMENT_ROUTES}
    | {name: ("process_file", "pk") for name in ("process_file", "process_file_remove")},
    "links": {"process": "process_detail"},
    "describers": {"process": describe, "process_file": describe_file},
}

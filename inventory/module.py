from foundation.modules import Module, register

from .guards import warehouse_guard
from .navigation import warehouse_menu

register(
    Module(
        key="warehouse",
        label="Quản lý kho",
        icon="warehouse",
        order=10,
        default=True,
        menu=warehouse_menu,
        view_prefixes=("inventory.",),
        guard=warehouse_guard,
        labels={
            "dashboard": "Tổng quan",
            "documents": "Quản lý phiếu",
            "document_new": "Lập phiếu",
            "operation_new": "Lập phiếu",
            "document_edit": "Sửa phiếu",
            "document_detail": "Chi tiết phiếu",
            "stock": "Tồn kho",
            "ledger": "Thẻ kho",
            "loans": "Mượn & trả",
            "loan_return": "Trả hàng theo lệnh mượn",
            "loan_return_edit": "Sửa phiếu trả hàng",
            "products": "Danh mục hàng hóa",
            "product_new": "Thêm hàng hóa",
            "product_import": "Thêm hàng hóa từ Excel",
            "product_edit": "Sửa hàng hóa",
            "product_detail": "Hồ sơ hàng hóa",
            "product_labels": "In tem QR",
            "stocktakes": "Kiểm kê theo kho",
            "stocktake_detail": "Biên bản kiểm kê",
            "stocktake_paper": "Nhập kết quả kiểm kê giấy",
            "stocktake_report": "Biên bản kiểm kê",
            "drive_settings": "Google Drive",
            "storage_settings": "Dung lượng & báo cáo",
            "approvals": "Duyệt phiếu",
            "warehouse_list": "Kho hàng",
            "warehouse_edit": "Sửa kho",
            "warehouse_new": "Thêm kho",
            "reports": "Báo cáo",
            "receipt_import": "Nhập kho từ Excel",
            "issue_import": "Xuất kho từ Excel",
            "custom_fields": "Trường bổ sung",
        },
    )
)

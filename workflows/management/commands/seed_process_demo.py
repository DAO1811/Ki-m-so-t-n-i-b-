"""Sample data of the Quy trình module, for the test copy only.

Runs on staging (APP_ENVIRONMENT=staging), or on a developer machine with
DEBUG=1 and --local. Never on the company database. Loads once: skipped when
the module already has departments. All people's names are test names.
"""

from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from config.environment import STAGING

from ... import services
from ...content import default_content
from ...models import Department, Edition, Member

DEPARTMENTS = [
    ("RISKC", "Kiểm soát nội bộ"),
    ("KHO", "Kho vận"),
    ("KT", "Kế toán"),
]
SIGNERS = {
    "author": {"name": "Nguyễn Văn Thử", "title": "Chuyên viên KSNB (thử)"},
    "approver": {"name": "Trần Thị Mẫu", "title": "Giám đốc (thử)"},
}
QD_SECTIONS = [
    {
        "heading": "Quy ước đặt mã",
        "body": "| Loại tài liệu | Cấu trúc mã | Ví dụ |\n|---|---|---|\n"
        "| Quy trình | SOP-[PB]-[STT] | SOP-RISKC-001 |\n"
        "| Biểu mẫu của quy trình | [Mã SOP]-BM[XX] | SOP-RISKC-001-BM01 |\n"
        "| Quy định | QĐ-[PB]-[STT] | QĐ-RISKC-001 |\n"
        "| Biểu mẫu của quy định | [Mã QĐ]-BM[XX] | QĐ-RISKC-001-BM01 |\n"
        "| Hướng dẫn | HD-[PB]-[STT] | HD-RISKC-001 |\n"
        "| Biểu mẫu của hướng dẫn | [Mã HD]-BM[XX] | HD-RISKC-001-BM01 |\n"
        "**Trong đó:** *PB = mã phòng ban (ví dụ RISKC); STT = số thứ tự 001, 002, 003…; BM[XX] = BM01, BM02…*",
    },
    {
        "heading": "Nguyên tắc đánh số",
        "body": "1. Mỗi phòng ban đánh số riêng cho từng loại SOP, QĐ và HD; STT tăng liên tục, không cấp trùng hoặc tái sử dụng mã.\n"
        "2. Biểu mẫu lấy nguyên mã tài liệu gốc và thêm BM01, BM02…; chỉ phát hành kèm SOP, QĐ hoặc HD, không cấp mã độc lập.\n"
        "3. Khi sửa nội dung tài liệu, giữ nguyên mã và tăng số phiên bản; quy trình khi ban hành có biểu mẫu sử dụng đính kèm.",
    },
]
SOP_STEPS = [
    {
        "name": "Lập đề nghị nhập kho",
        "owner": "Nhân viên mua hàng",
        "time": "Khi hàng về",
        "description": "- Lập phiếu đề nghị nhập kho theo đơn mua hàng.\n- Gửi kèm hóa đơn, phiếu giao hàng của nhà cung cấp.",
        "forms": "BM01",
        "tools": "Phần mềm DHD KSNB",
        "receiver": "Thủ kho",
    },
    {
        "name": "Kiểm tra hàng thực tế",
        "owner": "Thủ kho, QC",
        "time": "Trong 4 giờ làm việc",
        "description": "- Đối chiếu số lượng, quy cách với phiếu đề nghị.\n- Nếu đạt: chuyển bước 3. Nếu không đạt: lập biên bản, chuyển bước 5.",
        "forms": "BM02",
        "tools": "Máy quét QR",
        "receiver": "Kế toán kho",
    },
    {
        "name": "Nhập kho trên phần mềm",
        "owner": "Thủ kho",
        "time": "Trong ngày",
        "description": "Lập phiếu nhập kho, gửi duyệt theo phân quyền.",
        "forms": "N/A",
        "tools": "Phần mềm DHD KSNB",
        "receiver": "Trưởng kho",
    },
    {
        "name": "Duyệt phiếu nhập",
        "owner": "Trưởng kho",
        "time": "Trong 1 ngày làm việc",
        "description": "Kiểm tra phiếu và chứng từ kèm theo; duyệt hoặc trả lại có ghi lý do.",
        "forms": "N/A",
        "tools": "Phần mềm DHD KSNB",
        "receiver": "Kế toán",
    },
    {
        "name": "Xử lý hàng không đạt",
        "owner": "Nhân viên mua hàng",
        "time": "Trong 2 ngày làm việc",
        "description": "Làm việc với nhà cung cấp để đổi / trả hàng; cập nhật kết quả vào biên bản.",
        "forms": "BM02",
        "tools": "Email",
        "receiver": "Kiểm soát nội bộ",
    },
]


class Command(BaseCommand):
    help = "Nạp dữ liệu mẫu phân hệ Quy trình cho bản thử (không chạy trên bản chính)."

    def add_arguments(self, parser):
        parser.add_argument("--auto", action="store_true")
        parser.add_argument(
            "--local", action="store_true", help="Máy thử với DEBUG=1."
        )

    def handle(self, *args, auto=False, local=False, **options):
        allowed = settings.APP_ENVIRONMENT == STAGING or (local and settings.DEBUG)
        if not allowed:
            message = "Chỉ nạp dữ liệu mẫu Quy trình trên bản thử. Không ghi gì."
            if auto:
                self.stdout.write(message)
                return
            raise CommandError(message)
        if Department.objects.exists():
            self.stdout.write("Bỏ qua dữ liệu mẫu Quy trình: đã có phòng ban.")
            return
        admin = get_user_model().objects.filter(is_superuser=True, is_active=True).first()
        if admin is None:
            self.stdout.write("Bỏ qua dữ liệu mẫu Quy trình: chưa có tài khoản Admin.")
            return
        try:
            with transaction.atomic():
                self.seed(admin)
        except Exception as exc:  # never block the test copy from starting
            self.stdout.write(f"Không nạp được dữ liệu mẫu Quy trình: {exc.__class__.__name__}")
            if not auto:
                raise
            return
        self.stdout.write(self.style.SUCCESS("Đã nạp dữ liệu mẫu phân hệ Quy trình."))

    def seed(self, admin):
        departments = {
            code: Department.objects.create(code=code, name=name)
            for code, name in DEPARTMENTS
        }
        users = {u.username: u for u in get_user_model().objects.filter(username__startswith="thu_")}
        if "thu_nguoilap" in users:
            row = Member.objects.create(user=users["thu_nguoilap"], role=Member.AUTHOR)
            row.departments.set([departments["KHO"]])
        if "thu_nguoiduyet" in users:
            row = Member.objects.create(user=users["thu_nguoiduyet"], role=Member.VIEWER)
            row.departments.set([departments["KT"]])

        # QĐ-RISKC-001 composed in the software and issued.
        qd = services.create_document(
            admin, doc_type="QD", department_id=departments["RISKC"].pk,
            title="Quy định đặt mã tài liệu",
        )
        edition = qd.editions.get()
        content = default_content("QD", departments["RISKC"])
        content.update(SIGNERS)
        content["sections"] = QD_SECTIONS
        Edition.objects.filter(pk=edition.pk).update(content=content)
        services.submit(qd.pk, admin)
        services.assign_code(qd.pk, admin)
        services.issue(
            qd.pk, admin, issue_date=date(2026, 11, 2), effective_date=date(2026, 11, 4)
        )

        # HD-RISKC-001 signed on paper, registered as is.
        services.register_existing(
            admin, doc_type="HD", department_id=departments["RISKC"].pk, number=1,
            title="Hướng dẫn xây dựng và sử dụng biểu mẫu viết quy trình",
            edition_number=1, issue_date=date(2026, 11, 2),
            effective_date=date(2026, 11, 4),
        )

        # SOP-KHO-001 waiting for signatures (code given).
        sop = services.create_document(
            admin, doc_type="SOP", department_id=departments["KHO"].pk,
            title="Quy trình nhập kho hàng hóa",
        )
        content = default_content("SOP", departments["KHO"])
        content.update(SIGNERS)
        content["reviewers"] = [
            {"name": "Lê Văn Kiểm", "title": "Trưởng kho (thử)"},
            {"name": "Phạm Thị Soát", "title": "Kế toán trưởng (thử)"},
        ]
        content.update(
            {
                "distribution": {
                    "master": "Kiểm soát nội bộ",
                    "online": "Kho vận, Kế toán, Mua hàng",
                    "photo": "Kho vận",
                    "training": "Thủ kho, nhân viên mua hàng, kế toán kho",
                },
                "purpose": "Thống nhất cách nhận hàng và nhập kho để số liệu tồn kho đúng, có chứng từ đối chiếu.",
                "scope": "Áp dụng cho mọi lô hàng mua về nhập các kho của công ty.",
                "audience": "- Phòng Kho vận\n- Phòng Mua hàng\n- Phòng Kế toán",
                "abbreviations": [
                    {"abbr": "QC", "full": "Quality Control", "meaning": "Kiểm tra chất lượng"},
                    {"abbr": "NCC", "full": "N/A", "meaning": "Nhà cung cấp"},
                ],
                "glossary": [{"term": "Packing list", "meaning": "Phiếu đóng gói kèm lô hàng"}],
                "general_rules": "- Hàng chưa kiểm tra không được đưa vào khu vực lưu kho.\n- Mọi chênh lệch phải lập biên bản trong ngày.",
                "process_name": "Quy trình nhập kho hàng hóa",
                "steps": SOP_STEPS,
                "notes": "- Hàng giá trị cao cần 2 người cùng kiểm.",
                "forms": [
                    {"no": 1, "name": "Phiếu đề nghị nhập kho", "storage": "File mềm", "unit": "Kho vận"},
                    {"no": 2, "name": "Biên bản kiểm tra hàng nhập", "storage": "Bản giấy", "unit": "Kho vận"},
                ],
                "remarks": "N/A",
                "flowchart_note": "N/A",
            }
        )
        Edition.objects.filter(document=sop).update(content=content)
        services.submit(sop.pk, admin)
        services.assign_code(sop.pk, admin)

        # A draft of the accounting department (no code yet).
        services.create_document(
            admin, doc_type="SOP", department_id=departments["KT"].pk,
            title="Quy trình tạm ứng và hoàn ứng",
        )

"""Sample data of the Quy trình module, for the test copy only.

Runs on staging (APP_ENVIRONMENT=staging), or on a developer machine with
DEBUG=1 and --local. Never on the company database. All people's names are
test names.

First start: loads departments, members and sample documents taken through
the real flow (Soạn thảo -> Kiểm soát -> Phê duyệt -> ban hành).
Every start: adds what later versions need when it is missing (the test
director account "thu_giamdoc" allowed to approve, one procedure waiting for
"Kiểm soát", and one sent back once and sent again, which shows "Thay đổi"),
so the owner can try each step; nothing else is changed.
"""

import os
from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from config.environment import STAGING
from core.permissions import FunctionAccess

from ... import services
from ...content import default_content
from ...models import Department, Document, Edition, Member, Signer

DEPARTMENTS = [
    ("RISKC", "Kiểm soát nội bộ"),
    ("KHO", "Kho vận"),
    ("KT", "Kế toán"),
]
DIRECTOR = ("thu_giamdoc", "Giám đốc (thử)")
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


def _depts(*names, everyone=False):
    return {"names": [] if everyone else list(names), "all": everyone, "note": ""}


def receipt_content(departments):
    """SOP "Quy trình nhập kho hàng hóa" (filled as BM01 asks)."""
    content = default_content("SOP", departments["KHO"], departments["RISKC"].name)
    kho, kt = departments["KHO"].name, departments["KT"].name
    content.update(
        {
            "distribution": {
                "master": _depts(departments["RISKC"].name),
                "online": _depts(kho, kt),
                "photo": _depts(kho),
                "training": _depts(kho, kt),
            },
            "purpose": "Thống nhất cách nhận hàng và nhập kho để số liệu tồn kho đúng, có chứng từ đối chiếu.",
            "scope": "Áp dụng cho mọi lô hàng mua về nhập các kho của công ty.",
            "audience": _depts(kho, kt),
            "abbreviations": [
                {"abbr": "QC", "full": "Quality Control", "meaning": "Kiểm tra chất lượng"},
                {"abbr": "NCC", "full": "N/A", "meaning": "Nhà cung cấp"},
            ],
            "glossary": [{"term": "Packing list", "meaning": "Phiếu đóng gói kèm lô hàng"}],
            "general_rules": "- Hàng chưa kiểm tra không được đưa vào khu vực lưu kho.\n"
            "- Mọi chênh lệch phải lập biên bản trong ngày.",
            "process_name": "Quy trình nhập kho hàng hóa",
            "steps": [
                {
                    "name": "Lập đề nghị nhập kho",
                    "owner": ["Nhân viên mua hàng"],
                    "time": "Khi hàng về",
                    "description": "- Lập phiếu đề nghị nhập kho theo đơn mua hàng.\n"
                    "- Gửi kèm hóa đơn, phiếu giao hàng của nhà cung cấp.",
                    "forms": ["BM01"],
                    "tools": "Phần mềm DHD KSNB",
                    "receiver": [kho],
                },
                {
                    "name": "Kiểm tra hàng thực tế",
                    "owner": [kho],
                    "time": "Trong 4 giờ làm việc",
                    "description": "- Đối chiếu số lượng, quy cách với phiếu đề nghị.\n"
                    "- Nếu đạt: chuyển bước 3. Nếu không đạt: lập biên bản, chuyển bước 5.",
                    "forms": ["BM02"],
                    "tools": "Máy quét QR",
                    "receiver": [kt],
                },
                {
                    "name": "Nhập kho trên phần mềm",
                    "owner": [kho],
                    "time": "Trong ngày",
                    "description": "- Lập phiếu nhập kho, gửi duyệt theo phân quyền.",
                    "forms": ["N/A"],
                    "tools": "Phần mềm DHD KSNB",
                    "receiver": ["Người duyệt (thử)"],
                },
                {
                    "name": "Duyệt phiếu nhập",
                    "owner": ["Người duyệt (thử)"],
                    "time": "Trong 1 ngày làm việc",
                    "description": "- Kiểm tra phiếu và chứng từ kèm theo.\n"
                    "- Duyệt, hoặc trả lại có ghi lý do.",
                    "forms": ["N/A"],
                    "tools": "Phần mềm DHD KSNB",
                    "receiver": [kt],
                },
                {
                    "name": "Xử lý hàng không đạt",
                    "owner": ["Nhân viên mua hàng"],
                    "time": "Trong 2 ngày làm việc",
                    "description": "- Làm việc với nhà cung cấp để đổi / trả hàng.\n"
                    "- Cập nhật kết quả vào biên bản.",
                    "forms": ["BM02"],
                    "tools": "Email",
                    "receiver": [departments["RISKC"].name],
                },
            ],
            "notes": "- Hàng giá trị cao cần 2 người cùng kiểm.",
            "forms": [
                {"no": 1, "name": "Phiếu đề nghị nhập kho", "storage": "Online", "unit": kho},
                {"no": 2, "name": "Biên bản kiểm tra hàng nhập", "storage": "File cứng", "unit": kho},
            ],
            "remarks": "- Dữ liệu mẫu của bản thử.",
            "flowchart_note": "",
        }
    )
    return content


def issue_content(departments):
    """SOP "Quy trình xuất kho hàng hóa" (sent for review on the test copy)."""
    content = default_content("SOP", departments["KHO"], departments["RISKC"].name)
    kho, kt = departments["KHO"].name, departments["KT"].name
    content.update(
        {
            "distribution": {
                "master": _depts(departments["RISKC"].name),
                "online": _depts(everyone=True),
                "photo": _depts(kho),
                "training": _depts(kho),
            },
            "purpose": "Xuất kho đúng chứng từ, đúng người nhận; tồn kho trên phần mềm khớp thực tế.",
            "scope": "Áp dụng cho mọi yêu cầu xuất hàng khỏi các kho của công ty.",
            "audience": _depts(kho, kt),
            "general_rules": "- Không xuất hàng khi phiếu xuất chưa được duyệt.",
            "process_name": "Quy trình xuất kho hàng hóa",
            "steps": [
                {
                    "name": "Lập phiếu đề nghị xuất kho",
                    "owner": ["Người đề xuất"],
                    "time": "Ngay khi phát sinh",
                    "description": "- Ghi rõ hàng hóa, số lượng, mục đích sử dụng.",
                    "forms": ["BM01"],
                    "tools": "Phần mềm DHD KSNB",
                    "receiver": ["Người duyệt (thử)"],
                },
                {
                    "name": "Duyệt đề nghị xuất kho",
                    "owner": ["Người duyệt (thử)"],
                    "time": "Trong 1 ngày làm việc",
                    "description": "- Duyệt, hoặc trả lại có ghi lý do.",
                    "forms": ["N/A"],
                    "tools": "Phần mềm DHD KSNB",
                    "receiver": [kho],
                },
                {
                    "name": "Xuất hàng và ký nhận",
                    "owner": [kho],
                    "time": "Trong ngày",
                    "description": "- Giao hàng theo phiếu đã duyệt; người nhận ký vào phiếu.",
                    "forms": ["BM01"],
                    "tools": "Bản giấy",
                    "receiver": [kt],
                },
            ],
            "notes": "N/A",
            "forms": [
                {"no": 1, "name": "Phiếu đề nghị xuất kho", "storage": "File cứng và Online", "unit": kho},
            ],
            "remarks": "",
            "flowchart_note": "",
        }
    )
    return content


def stocktake_content(departments, *, corrected=False):
    """SOP "Quy trình kiểm kê kho định kỳ": as first sent, then corrected
    after "Yêu cầu sửa" (the test copy shows what changed)."""
    content = default_content("SOP", departments["KHO"], departments["RISKC"].name)
    kho, kt, riskc = departments["KHO"].name, departments["KT"].name, departments["RISKC"].name
    steps = [
        {
            "name": "Lập kế hoạch kiểm kê",
            "owner": [kho],
            "time": "Trước ngày kiểm kê 3 ngày",
            "description": "- Lập danh sách kho, khu vực và người tham gia kiểm kê.",
            "forms": ["N/A"],
            "tools": "Phần mềm DHD KSNB",
            "receiver": [kt, riskc],
        },
        {
            "name": "Đếm hàng thực tế",
            "owner": [kho, kt],
            "time": "Cuối mỗi tháng",
            "description": "- Đếm theo từng vị trí, ghi số lượng vào biên bản kiểm kê.",
            "forms": ["BM01"],
            "tools": "Máy quét QR",
            "receiver": [kt],
        },
        {
            "name": "Đối chiếu và chốt số liệu",
            "owner": [kt],
            "time": "Trong 2 ngày làm việc",
            "description": "- So số đếm với tồn kho trên phần mềm, ký xác nhận biên bản.",
            "forms": ["BM01"],
            "tools": "Phần mềm DHD KSNB",
            "receiver": [riskc],
        },
    ]
    purpose = "Kiểm tra định kỳ để tồn kho trên phần mềm khớp với thực tế."
    if corrected:
        purpose = "Kiểm tra định kỳ để tồn kho trên phần mềm khớp với thực tế, phát hiện sớm hao hụt."
        steps[1] = {
            **steps[1],
            "time": "Ngày làm việc cuối cùng của tháng",
            "description": "- Đếm theo từng vị trí, ghi số lượng vào biên bản kiểm kê.\n"
            "- Có người của Kiểm soát nội bộ chứng kiến.",
        }
        steps.append(
            {
                "name": "Xử lý chênh lệch",
                "owner": [kho],
                "time": "Trong 3 ngày làm việc",
                "description": "- Tìm nguyên nhân chênh lệch, đề xuất xử lý theo phân quyền.",
                "forms": ["BM01"],
                "tools": "Phần mềm DHD KSNB",
                "receiver": [riskc],
            }
        )
    content.update(
        {
            "distribution": {
                "master": _depts(riskc),
                "online": _depts(everyone=True),
                "photo": _depts(kho),
                "training": _depts(kho, kt),
            },
            "purpose": purpose,
            "scope": "Áp dụng cho mọi kho hàng của công ty.",
            "audience": _depts(kho, kt),
            "general_rules": "- Trong thời gian kiểm kê không nhập, xuất hàng ở khu vực đang đếm.",
            "process_name": "Quy trình kiểm kê kho định kỳ",
            "steps": steps,
            "notes": "N/A",
            "forms": [
                {"no": 1, "name": "Biên bản kiểm kê kho", "storage": "File cứng và Online", "unit": kho},
            ],
            "remarks": "- Dữ liệu mẫu của bản thử.",
            "flowchart_note": "",
        }
    )
    return content


def _signers(edition, author, reviewers, approver):
    edition.signers.all().delete()
    rows = [(Signer.AUTHOR, author)] + [(Signer.REVIEWER, r) for r in reviewers] + [
        (Signer.APPROVER, approver)
    ]
    counts = {}
    for role, account in rows:
        name, title = services.person(account)
        Signer.objects.create(
            edition=edition,
            role=role,
            position=counts.get(role, 0),
            user=account,
            name=name,
            title=title,
        )
        counts[role] = counts.get(role, 0) + 1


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
        admin = get_user_model().objects.filter(is_superuser=True, is_active=True).first()
        if admin is None:
            self.stdout.write("Bỏ qua dữ liệu mẫu Quy trình: chưa có tài khoản Admin.")
            return
        try:
            with transaction.atomic():
                fresh = not Department.objects.exists()
                if fresh:
                    self.seed(admin)
                added = self.top_up(admin)
        except Exception as exc:  # never block the test copy from starting
            self.stdout.write(f"Không nạp được dữ liệu mẫu Quy trình: {exc.__class__.__name__}")
            if not auto:
                raise
            return
        if fresh:
            self.stdout.write(self.style.SUCCESS("Đã nạp dữ liệu mẫu phân hệ Quy trình."))
        elif added:
            self.stdout.write(
                self.style.SUCCESS("Đã bổ sung dữ liệu mẫu Quy trình: " + ", ".join(added) + ".")
            )
        else:
            self.stdout.write("Dữ liệu mẫu Quy trình đã đủ, không thay đổi.")

    # ------------------------------------------------------------ helpers
    @staticmethod
    def departments():
        return {d.code: d for d in Department.objects.filter(code__in=[c for c, _ in DEPARTMENTS])}

    @staticmethod
    def users():
        return {u.username: u for u in get_user_model().objects.filter(username__startswith="thu_")}

    def director(self, admin, added):
        """Test director allowed to approve ("Phê duyệt")."""
        username, full_name = DIRECTOR
        User = get_user_model()
        user = User.objects.filter(username=username).first()
        if user is None:
            password = os.environ.get("STAGING_SEED_PASSWORD", "")
            user = User(username=username, first_name=full_name)
            if password:
                user.set_password(password)
            else:
                user.set_unusable_password()
            user.save()
            FunctionAccess.objects.create(
                user=user, job_title=full_name, permissions=[], updated_by=admin
            )
            added.append(f"tài khoản {username}")
        return user

    # --------------------------------------------------------- first start
    def seed(self, admin):
        departments = {
            code: Department.objects.create(code=code, name=name)
            for code, name in DEPARTMENTS
        }
        users = self.users()
        if "thu_nguoilap" in users:
            row = Member.objects.create(user=users["thu_nguoilap"], role=Member.AUTHOR)
            row.departments.set([departments["KHO"]])
        if "thu_nguoiduyet" in users:
            row = Member.objects.create(user=users["thu_nguoiduyet"], role=Member.VIEWER)
            row.departments.set([departments["KT"]])
        director = self.director(admin, [])
        row = Member.objects.create(user=director, role=Member.VIEWER, can_approve=True)
        row.departments.set([departments["RISKC"]])

        # QĐ-RISKC-001: composed in the software, approved, issued.
        qd = services.create_document(
            admin, doc_type="QD", department_id=departments["RISKC"].pk,
            title="Quy định đặt mã tài liệu",
        )
        edition = qd.editions.get()
        content = default_content("QD", departments["RISKC"], departments["RISKC"].name)
        content["sections"] = QD_SECTIONS
        Edition.objects.filter(pk=edition.pk).update(content=content)
        _signers(edition, admin, [], director)
        services.submit(qd.pk, admin)
        services.approve(qd.pk, director, accept=True)
        services.issue(
            qd.pk, admin, issue_date=date(2026, 11, 2), effective_date=date(2026, 11, 4)
        )

        # HD-RISKC-001: signed on paper, registered as is.
        services.register_existing(
            admin, doc_type="HD", department_id=departments["RISKC"].pk, number=1,
            title="Hướng dẫn xây dựng và sử dụng biểu mẫu viết quy trình",
            edition_number=1, issue_date=date(2026, 11, 2),
            effective_date=date(2026, 11, 4),
        )

        # SOP-KHO-001: the whole flow, issued.
        author = users.get("thu_nguoilap", admin)
        reviewer = users.get("thu_nguoiduyet")
        sop = services.create_document(
            author, doc_type="SOP", department_id=departments["KHO"].pk,
            title="Quy trình nhập kho hàng hóa",
        )
        edition = sop.editions.get()
        Edition.objects.filter(pk=edition.pk).update(content=receipt_content(departments))
        reviewers = [r for r in (reviewer, admin) if r is not None and r != author]
        _signers(edition, author, reviewers, director)
        if reviewers:  # without the test accounts it stays a draft
            services.submit(sop.pk, author)
            for person in reviewers:
                services.review(sop.pk, person, accept=True)
            services.approve(sop.pk, director, accept=True)
            services.issue(
                sop.pk, admin, issue_date=date(2026, 12, 1), effective_date=date(2026, 12, 2)
            )

        # A draft of the accounting department (no code yet).
        services.create_document(
            admin, doc_type="SOP", department_id=departments["KT"].pk,
            title="Quy trình tạm ứng và hoàn ứng",
        )

    # ---------------------------------------------------------- every start
    def top_up(self, admin):
        added = []
        departments = self.departments()
        if "RISKC" not in departments:
            return added
        director = self.director(admin, added)
        row, created = Member.objects.get_or_create(
            user=director, defaults={"role": Member.VIEWER, "can_approve": True}
        )
        if created:
            row.departments.set([departments["RISKC"]])
            added.append("thành viên Phê duyệt")
        elif not row.can_approve:
            row.can_approve = True
            row.save(update_fields=["can_approve", "updated_at"])
            added.append("quyền Phê duyệt")

        users = self.users()
        author, reviewer = users.get("thu_nguoilap"), users.get("thu_nguoiduyet")
        title = "Quy trình xuất kho hàng hóa"
        if (
            "KHO" in departments
            and "KT" in departments
            and author is not None
            and reviewer is not None
            and Member.objects.filter(user=reviewer).exists()
            and Member.objects.filter(user=author, departments=departments["KHO"]).exists()
            and not Document.objects.filter(title=title).exists()
        ):
            document = services.create_document(
                author, doc_type="SOP", department_id=departments["KHO"].pk, title=title
            )
            edition = document.editions.get()
            Edition.objects.filter(pk=edition.pk).update(content=issue_content(departments))
            _signers(edition, author, [reviewer], director)
            services.submit(document.pk, author)
            added.append(f"“{title}” chờ Kiểm soát")

        # Sent back once by "Kiểm soát", corrected and sent again: the
        # reviewer sees what changed ("Thay đổi").
        title = "Quy trình kiểm kê kho định kỳ"
        if (
            "KHO" in departments
            and "KT" in departments
            and author is not None
            and reviewer is not None
            and Member.objects.filter(user=reviewer).exists()
            and Member.objects.filter(user=author, departments=departments["KHO"]).exists()
            and not Document.objects.filter(title=title).exists()
        ):
            document = services.create_document(
                author, doc_type="SOP", department_id=departments["KHO"].pk, title=title
            )
            edition = document.editions.get()
            Edition.objects.filter(pk=edition.pk).update(content=stocktake_content(departments))
            _signers(edition, author, [reviewer], director)
            services.submit(document.pk, author)
            services.review(
                document.pk,
                reviewer,
                accept=False,
                comment="Bước 2: ghi rõ ngày kiểm kê và người chứng kiến. "
                "Bổ sung bước xử lý chênh lệch.",
            )
            Edition.objects.filter(pk=edition.pk).update(
                content=stocktake_content(departments, corrected=True)
            )
            services.submit(document.pk, author)
            added.append(f"“{title}” đã sửa theo ý kiến Kiểm soát, gửi lại")
        return added

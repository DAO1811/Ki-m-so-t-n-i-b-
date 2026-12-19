"""Codes (QĐ-RISKC-001), editions and content rules (HD-RISKC-001)."""

from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import QueryDict
from django.test import TestCase
from django.utils import timezone

from workflows import access, services
from workflows.content import checks, number_forms, parse
from workflows.markup import render
from workflows.models import Document, Edition, Member

from .support import (
    EFFECTIVE,
    ISSUE,
    admin,
    complete,
    department,
    issued,
    member,
    user,
)


class CodeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.kho = department("KHO", "Kho vận")

    def draft(self, doc_type="SOP", dept=None, title="Tài liệu"):
        return services.create_document(
            self.admin, doc_type=doc_type, department_id=(dept or self.riskc).pk, title=title
        )

    def test_codes_follow_type_department_and_continuous_number(self):
        first = services.assign_code(self.draft().pk, self.admin)
        second = services.assign_code(self.draft().pk, self.admin)
        rule = services.assign_code(self.draft("QD").pk, self.admin)
        guide = services.assign_code(self.draft("HD").pk, self.admin)
        other = services.assign_code(self.draft(dept=self.kho).pk, self.admin)
        self.assertEqual(
            [first.code, second.code, rule.code, guide.code, other.code],
            ["SOP-RISKC-001", "SOP-RISKC-002", "QĐ-RISKC-001", "HD-RISKC-001", "SOP-KHO-001"],
        )

    def test_numbers_used_on_paper_are_skipped(self):
        self.riskc.reserved_sop = 5
        self.riskc.save()
        self.assertEqual(services.assign_code(self.draft().pk, self.admin).code, "SOP-RISKC-006")

    def test_cancelled_document_keeps_its_code_and_number_is_never_reused(self):
        document = self.draft()
        services.assign_code(document.pk, self.admin)
        services.cancel(document.pk, self.admin, "Không dùng nữa")
        document.refresh_from_db()
        self.assertEqual((document.state, document.code), ("cancelled", "SOP-RISKC-001"))
        self.assertEqual(services.assign_code(self.draft().pk, self.admin).code, "SOP-RISKC-002")
        with self.assertRaises(ValidationError):
            services.assign_code(document.pk, self.admin)

    def test_manual_number_only_for_unused_numbers_without_gaps(self):
        services.register_existing(
            self.admin, doc_type="SOP", department_id=self.riskc.pk, number=3,
            title="Quy trình cũ", edition_number=2, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        self.assertEqual(services.assign_code(self.draft().pk, self.admin, 1).code, "SOP-RISKC-001")
        with self.assertRaisesMessage(ValidationError, "đã được dùng"):
            services.assign_code(self.draft().pk, self.admin, 3)
        with self.assertRaisesMessage(ValidationError, "liên tục"):
            services.assign_code(self.draft().pk, self.admin, 9)
        self.assertEqual(services.assign_code(self.draft().pk, self.admin).code, "SOP-RISKC-004")

    def test_registering_a_paper_document_twice_is_refused(self):
        values = dict(
            doc_type="QD", department_id=self.riskc.pk, number=1, title="Quy định đặt mã",
            edition_number=1, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        document = services.register_existing(self.admin, **values)
        self.assertEqual((document.code, document.state), ("QĐ-RISKC-001", "active"))
        self.assertFalse(document.current_edition.composed)
        with self.assertRaises(ValidationError):
            services.register_existing(self.admin, **values)

    def test_department_code_is_frozen_once_documents_have_codes(self):
        services.assign_code(self.draft().pk, self.admin)
        with self.assertRaisesMessage(ValidationError, "không đổi mã phòng ban"):
            services.save_department(
                self.admin, self.riskc, code="KSNB", name="KSNB", is_active=True, reserved={}
            )
        services.save_department(
            self.admin, self.kho, code="KV", name="Kho vận", is_active=True, reserved={}
        )
        self.assertEqual(self.kho.code, "KV")
        with self.assertRaises(ValidationError):
            services.save_department(
                self.admin, self.kho, code="kv-1", name="x", is_active=True, reserved={}
            )


class EditionFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.kho = department("KHO", "Kho vận")
        cls.author = user("qt-author")
        member(cls.author, Member.AUTHOR, cls.riskc)

    def test_submit_needs_required_sections_then_locks_content(self):
        document = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình A"
        )
        with self.assertRaisesMessage(ValidationError, "Mục đích"):
            services.submit(document.pk, self.author)
        complete(document)
        services.submit(document.pk, self.author)
        document.refresh_from_db()
        self.assertEqual(document.state, "review")
        with self.assertRaisesMessage(ValidationError, "khóa nội dung"):
            services.save_draft(
                document.pk, self.author, title="B", content={}, change_pages="", change_summary=""
            )
        services.reopen(document.pk, self.author, "Sửa bước 2")
        edition = document.editions.get()
        self.assertEqual((edition.status, edition.return_note), ("draft", "Sửa bước 2"))

    def test_only_managers_give_codes_and_issue(self):
        document = services.create_document(
            self.author, doc_type="QD", department_id=self.riskc.pk, title="Quy định A"
        )
        complete(document)
        services.submit(document.pk, self.author)
        with self.assertRaises(PermissionDenied):
            services.assign_code(document.pk, self.author)
        with self.assertRaises(PermissionDenied):
            services.issue(document.pk, self.author, issue_date=ISSUE, effective_date=EFFECTIVE)
        with self.assertRaisesMessage(ValidationError, "Cấp mã"):
            services.issue(document.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        services.assign_code(document.pk, self.admin)
        with self.assertRaisesMessage(ValidationError, "không được trước"):
            services.issue(document.pk, self.admin, issue_date=EFFECTIVE, effective_date=ISSUE)
        edition = services.issue(document.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        document.refresh_from_db()
        self.assertEqual((document.state, document.current_edition_id), ("active", edition.pk))
        self.assertEqual(services.display_state(document, EFFECTIVE)[0], "active")
        self.assertEqual(services.display_state(document, ISSUE)[0], "upcoming")
        self.assertEqual(services.review_due(edition), date(2028, 11, 4))

    def test_authors_work_only_for_their_departments(self):
        with self.assertRaises(PermissionDenied):
            services.create_document(
                self.author, doc_type="SOP", department_id=self.kho.pk, title="Kho"
            )
        other = services.create_document(
            self.admin, doc_type="SOP", department_id=self.kho.pk, title="Kho"
        )
        with self.assertRaises(PermissionDenied):
            services.submit(other.pk, self.author)
        self.assertFalse(access.can_see(self.author, other))

    def test_revision_keeps_code_copies_content_and_supersedes_on_issue(self):
        document = issued(self.admin, self.riskc)
        first = document.current_edition
        with self.assertRaisesMessage(ValidationError, "Chỉ sửa đổi"):
            services.revise(services.create_document(
                self.admin, doc_type="SOP", department_id=self.riskc.pk, title="Nháp"
            ).pk, self.admin)
        second = services.revise(document.pk, self.author)
        self.assertEqual((second.number, second.status), (2, "draft"))
        with self.assertRaisesMessage(ValidationError, "đã có bản sửa đổi"):
            services.revise(document.pk, self.author)
        second.content["purpose"] = "Mục đích mới"
        second.save()
        first.refresh_from_db()
        self.assertEqual(first.content["purpose"], "Mục đích thử")
        with self.assertRaisesMessage(ValidationError, "Nội dung sửa đổi chính"):
            services.submit(document.pk, self.author)
        second.change_summary = "Sửa mục đích"
        second.save()
        services.submit(document.pk, self.author)
        services.issue(document.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        document.refresh_from_db()
        self.assertEqual((document.code, document.current_edition_id), ("SOP-RISKC-001", second.pk))
        self.assertEqual(
            list(document.editions.values_list("number", "status")),
            [(1, "issued"), (2, "issued")],
        )

    def test_cancelled_revision_leaves_the_issued_edition_in_force(self):
        document = issued(self.admin, self.riskc)
        services.revise(document.pk, self.admin)
        services.cancel(document.pk, self.admin, "Không sửa nữa")
        document.refresh_from_db()
        self.assertEqual(document.state, "active")
        again = services.revise(document.pk, self.admin)
        self.assertEqual(again.number, 2)  # a cancelled draft does not use up "lần 02"
        with self.assertRaisesMessage(ValidationError, "Hủy bản sửa đổi"):
            services.retire(document.pk, self.admin, retired_on=EFFECTIVE, reason="x")
        services.cancel(document.pk, self.admin, "Không sửa")
        services.retire(document.pk, self.admin, retired_on=EFFECTIVE, reason="Thay bằng quy trình khác")
        document.refresh_from_db()
        self.assertEqual(document.state, "retired")
        with self.assertRaises(ValidationError):
            services.revise(document.pk, self.admin)

    def test_author_cannot_cancel_a_document_that_already_has_a_code(self):
        document = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình B"
        )
        services.assign_code(document.pk, self.admin)
        with self.assertRaises(PermissionDenied):
            services.cancel(document.pk, self.author, "Hủy")
        with self.assertRaisesMessage(ValidationError, "lý do"):
            services.cancel(document.pk, self.admin, " ")

    def test_issue_dates_must_be_sensible(self):
        document = services.create_document(
            self.admin, doc_type="HD", department_id=self.riskc.pk, title="Hướng dẫn"
        )
        complete(document)
        services.submit(document.pk, self.admin)
        services.assign_code(document.pk, self.admin)
        far = timezone.localdate() + timedelta(days=3 * 366)
        with self.assertRaises(ValidationError):
            services.issue(document.pk, self.admin, issue_date=far, effective_date=far)
        with self.assertRaises(ValidationError):
            services.issue(document.pk, self.admin, issue_date=None, effective_date=far)
        self.assertEqual(Edition.objects.get(document=document).status, "review")


class MemberTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.manager = user("qt-manager")
        member(cls.manager, Member.MANAGER)
        cls.staff = user("qt-staff")

    def test_only_admin_appoints_managers(self):
        with self.assertRaises(PermissionDenied):
            services.save_member(self.manager, self.staff, role=Member.MANAGER, department_ids=[])
        row = services.save_member(
            self.manager, self.staff, role=Member.AUTHOR, department_ids=[self.riskc.pk]
        )
        self.assertTrue(access.can_author(self.staff))
        with self.assertRaises(PermissionDenied):
            services.remove_member(self.manager, Member.objects.get(user=self.manager))
        services.save_member(
            self.admin, self.staff, role=Member.MANAGER, department_ids=[], existing=row
        )
        self.assertTrue(access.is_manager(self.staff))

    def test_author_needs_a_department_and_admin_needs_no_row(self):
        with self.assertRaisesMessage(ValidationError, "ít nhất một phòng ban"):
            services.save_member(self.admin, self.staff, role=Member.AUTHOR, department_ids=[])
        with self.assertRaisesMessage(ValidationError, "Admin"):
            services.save_member(self.admin, admin("qt-admin-2"), role=Member.VIEWER, department_ids=[])
        self.assertFalse(access.can_use(self.staff))
        self.assertTrue(access.can_use(self.admin))


class ContentTests(TestCase):
    def test_markup_escapes_everything_typed(self):
        html = render(
            "<script>alert(1)</script>\n- **đậm** và *nghiêng*\n"
            "| A | B |\n|---|---|\n| 1 | <b>2</b> |\n***lệch**"
        )
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("<li><strong>đậm</strong> và <em>nghiêng</em></li>", html)
        self.assertIn("<thead><tr><th>A</th><th>B</th></tr></thead>", html)
        self.assertIn("<td>&lt;b&gt;2&lt;/b&gt;</td>", html)
        self.assertEqual(html.count("<strong>"), html.count("</strong>"))
        self.assertEqual(html.count("<em>"), html.count("</em>"))

    def test_parse_reads_rows_in_order_and_drops_blank_ones(self):
        post = QueryDict(mutable=True)
        post.setlist("steps__name", ["B1", "", "B3"])
        post.setlist("steps__owner", ["A", "", "C"])
        post.setlist("steps__description", ["x", "", "z"])
        post.setlist("reviewers__name", [f"R{i}" for i in range(10)])
        post.setlist("reviewers__title", ["" for _ in range(10)])
        post.setlist("forms__no", ["", "4", "4"])
        post.setlist("forms__name", ["Mới", "Cũ", "Trùng"])
        content, errors = parse(post, "SOP", issued_max=2)
        self.assertEqual([s["name"] for s in content["steps"]], ["B1", "B3"])
        self.assertEqual(len(content["reviewers"]), 8)
        self.assertTrue(any("tối đa 8" in e for e in errors))
        self.assertEqual([f["no"] for f in content["forms"]], [5, 4, 6])

    def test_form_numbers_issued_before_are_not_reused(self):
        rows = number_forms([{"no": ""}, {"no": "1"}], issued_max=3)
        self.assertEqual([r["no"] for r in rows], [4, 1])
        with self.assertRaises(ValidationError):
            number_forms([{"no": ""}], issued_max=99)

    def test_checks_follow_the_guide(self):
        account = admin()
        document = services.create_document(
            account, doc_type="SOP", department_id=department().pk, title="Quy trình C"
        )
        edition = complete(
            document,
            forms=[
                {"no": 1, "name": "Phiếu đề nghị", "storage": "", "unit": ""},
                {"no": 2, "name": "Biên bản", "storage": "Giấy", "unit": "Kho"},
            ],
            steps=[
                {"name": "Lập", "owner": "NV", "description": "x", "forms": "BM01, BM07"}
            ],
        )
        found = checks(edition)
        texts = " | ".join(text for _, text in found)
        self.assertIn("BM02 ở mục 7 chưa được nêu", texts)
        self.assertIn("nêu BM07 nhưng mục 7 chưa có", texts)
        self.assertIn("BM01: ghi Hình thức lưu trữ", texts)
        self.assertIn("Chưa cấp mã", texts)
        self.assertFalse([t for level, t in found if level == "error"])
        edition.content["steps"] = []
        self.assertIn("Mục 5.2 chưa có bước", " ".join(t for _, t in checks(edition)))

    def test_registered_paper_documents_are_not_checked(self):
        account = admin()
        document = services.register_existing(
            account, doc_type="HD", department_id=department().pk, number=1, title="HD",
            edition_number=1, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        self.assertEqual(checks(document.current_edition), [])
        self.assertEqual(Document.objects.get().state, "active")

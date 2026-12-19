"""Pages, permissions through the software's middleware, printing and files."""

from unittest.mock import patch

from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse

from activity_log.models import Activity
from inventory.models import StoredFile
from inventory.test_support import grant_functions
from workflows import services
from workflows.models import Attachment, Document, Edition, Member

from .support import (
    EFFECTIVE,
    ISSUE,
    admin,
    complete,
    department,
    docx_upload,
    issued,
    member,
    pdf_upload,
    user,
)


def said(response):
    return " | ".join(str(m) for m in get_messages(response.wsgi_request))


def module_keys(response):
    return [m["key"] for m in response.context["navigation_modules"]]


@override_settings(DEBUG=True, PRIVATE_MEDIA_PROVIDER="database")
class ProcessHttpTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.kho = department("KHO", "Kho vận")
        cls.manager = user("qt-manager", first_name="Quản lý")
        member(cls.manager, Member.MANAGER)
        cls.author = user("qt-author")
        member(cls.author, Member.AUTHOR, cls.riskc)
        cls.viewer = user("qt-viewer")
        member(cls.viewer, Member.VIEWER, cls.kho)
        cls.outsider = user("qt-outsider")
        grant_functions(cls.outsider, ["products_view"])
        cls.active = issued(cls.admin, cls.riskc, title="Quy trình đang dùng")
        cls.draft = services.create_document(
            cls.author, doc_type="SOP", department_id=cls.riskc.pk, title="Quy trình nháp"
        )


class AccessTests(ProcessHttpTestCase):
    def test_people_outside_the_module_see_nothing_of_it(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse("products"))
        self.assertNotIn("processes", module_keys(response))
        for name, args in [
            ("processes", []),
            ("process_new", []),
            ("process_guide", []),
            ("process_detail", [self.active.pk]),
            ("process_print", [self.active.pk, 1]),
            ("process_departments", []),
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("process_submit", args=[self.draft.pk])).status_code, 403
        )

    def test_viewer_sees_every_department_in_force_but_only_own_drafts(self):
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("processes"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("processes", module_keys(response))
        self.assertContains(response, self.active.code)
        self.assertNotContains(response, "Quy trình nháp")
        self.assertNotContains(response, reverse("process_new"))
        self.assertEqual(self.client.get(reverse("process_detail", args=[self.active.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("process_print", args=[self.active.pk, 1])).status_code, 200)
        self.assertEqual(self.client.get(reverse("process_detail", args=[self.draft.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("process_new")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("process_revise", args=[self.active.pk])).status_code, 403
        )
        kho_draft = services.create_document(
            self.admin, doc_type="HD", department_id=self.kho.pk, title="Nháp kho"
        )
        self.assertEqual(self.client.get(reverse("process_detail", args=[kho_draft.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("process_edit", args=[kho_draft.pk])).status_code, 403)

    def test_author_cannot_reach_manager_actions(self):
        self.client.force_login(self.author)
        for name in ("process_code", "process_issue", "process_retire"):
            with self.subTest(name=name):
                response = self.client.post(reverse(name, args=[self.draft.pk]))
                self.assertEqual(response.status_code, 403)
        for name in ("process_register", "process_departments", "process_members"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.draft.refresh_from_db()
        self.assertIsNone(self.draft.code)

    def test_read_only_pages_refuse_posts(self):
        self.client.force_login(self.manager)
        for name, args in [("processes", []), ("process_detail", [self.active.pk])]:
            with self.subTest(name=name):
                self.assertIn(self.client.post(reverse(name, args=args)).status_code, (403, 405))

    def test_menu_by_role(self):
        def labels(account):
            self.client.force_login(account)
            response = self.client.get(reverse("processes"))
            module = next(m for m in response.context["navigation_modules"] if m["key"] == "processes")
            return [i["label"] for s in module["sections"] for i in s["items"]]

        self.assertEqual(labels(self.viewer), ["Tài liệu theo phòng ban", "Hướng dẫn soạn"])
        self.assertIn("Soạn tài liệu mới", labels(self.author))
        self.assertIn("Thành viên", labels(self.manager))
        self.assertIn("Phòng ban", labels(self.admin))


class EditorTests(ProcessHttpTestCase):
    def form_data(self, edition, **extra):
        data = {
            "revision": edition.updated_at.isoformat(),
            "title": "Quy trình nhập kho",
            "author__name": "Người Soạn",
            "author__title": "Chuyên viên",
            "approver__name": "Người Duyệt",
            "approver__title": "Giám đốc",
            "reviewers__name": ["Soát 1", "Soát 2"],
            "reviewers__title": ["Trưởng kho", "Kế toán"],
            "purpose": "Mục đích <b>thử</b>",
            "scope": "Phạm vi",
            "audience": "- Kho",
            "steps__name": ["Lập phiếu", "Duyệt"],
            "steps__owner": ["Nhân viên", "Trưởng kho"],
            "steps__time": ["Trong ngày", "1 ngày"],
            "steps__description": ["Lập phiếu BM01", "Duyệt phiếu"],
            "steps__forms": ["BM01", "N/A"],
            "steps__tools": ["Phần mềm", "Phần mềm"],
            "steps__receiver": ["Trưởng kho", "Kế toán"],
            "forms__no": [""],
            "forms__name": ["Phiếu đề nghị nhập kho"],
            "forms__storage": ["File mềm"],
            "forms__unit": ["Kho"],
            "distribution__master": "KSNB",
            "after": "stay",
        }
        data.update(extra)
        return data

    def test_author_saves_structured_content_and_submits(self):
        self.client.force_login(self.author)
        edition = self.draft.editions.get()
        url = reverse("process_edit", args=[self.draft.pk])
        response = self.client.get(url)
        self.assertContains(response, "5.2. Tên quy trình")
        self.assertContains(response, 'id="tpl-steps"')
        response = self.client.post(url, self.form_data(edition))
        self.assertRedirects(response, url)
        edition.refresh_from_db()
        self.assertEqual(edition.title, "Quy trình nhập kho")
        self.assertEqual([s["name"] for s in edition.content["steps"]], ["Lập phiếu", "Duyệt"])
        self.assertEqual(edition.content["forms"][0]["no"], 1)
        self.assertEqual(len(edition.content["reviewers"]), 2)
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.title, "Quy trình nhập kho")
        response = self.client.post(reverse("process_submit", args=[self.draft.pk]))
        self.assertIn("Đã gửi trình ký", said(response))
        edition.refresh_from_db()
        self.assertEqual(edition.status, "review")
        self.assertEqual(self.client.get(url).status_code, 302)  # locked while waiting

    def test_stale_page_does_not_overwrite_a_newer_save(self):
        self.client.force_login(self.author)
        edition = self.draft.editions.get()
        old = self.form_data(edition)
        url = reverse("process_edit", args=[self.draft.pk])
        self.client.post(url, self.form_data(edition, title="Bản mới hơn"))
        response = self.client.post(url, old)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "vừa được người khác lưu")
        self.assertContains(response, 'value="Quy trình nhập kho"')  # typed text kept
        edition.refresh_from_db()
        self.assertEqual(edition.title, "Bản mới hơn")

    def test_text_document_editor_and_after_print(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("process_new"),
            {"doc_type": "QD", "department": self.kho.pk, "title": "Quy định kho"},
        )
        document = Document.objects.get(title="Quy định kho")
        self.assertRedirects(response, reverse("process_edit", args=[document.pk]))
        edition = document.editions.get()
        response = self.client.get(reverse("process_edit", args=[document.pk]))
        self.assertContains(response, "Đơn vị quản lý bản gốc")
        self.assertNotContains(response, "5.2. Tên quy trình")
        response = self.client.post(
            reverse("process_edit", args=[document.pk]),
            {
                "revision": edition.updated_at.isoformat(),
                "title": "Quy định kho",
                "applies_to": "Áp dụng cho phòng Kho vận",
                "master_unit": "Kiểm soát nội bộ",
                "sections__heading": ["Phạm vi", "Nội dung"],
                "sections__body": ["Kho", "- Ý 1\n- Ý 2"],
                "after": "print",
            },
        )
        self.assertRedirects(response, reverse("process_print", args=[document.pk, 1]))
        edition.refresh_from_db()
        self.assertEqual([s["heading"] for s in edition.content["sections"]], ["Phạm vi", "Nội dung"])


class PrintTests(ProcessHttpTestCase):
    def test_sop_print_follows_bm01(self):
        complete(
            self.draft,
            purpose="<script>alert(1)</script>",
            reviewers=[{"name": "Soát Một", "title": "Trưởng kho"}],
        )
        self.client.force_login(self.author)
        response = self.client.get(reverse("process_print", args=[self.draft.pk, 1]))
        self.assertContains(response, "size: A4 landscape")
        self.assertContains(response, "BM: HD-RISKC-001-BM01")
        self.assertContains(response, "QUY TRÌNH NHÁP")
        self.assertContains(response, 'rowspan="8"')  # 8 Soát xét rows as in the template
        self.assertContains(response, "Soát Một")
        self.assertContains(response, "BẢN DỰ THẢO")
        self.assertContains(response, "Kiểm soát phân phối")
        self.assertContains(response, "[Mã gốc]-BM01")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    def test_issued_text_document_print_has_control_table_and_code_footer(self):
        document = issued(self.admin, self.riskc, doc_type="QD", title="Quy định đặt mã")
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("process_print", args=[document.pk, 1]))
        self.assertContains(response, "size: A4 portrait")
        self.assertContains(response, 'content: "QĐ-RISKC-001"')
        self.assertContains(response, "Thông tin kiểm soát tài liệu")
        self.assertContains(response, "QUY ĐỊNH ĐẶT MÃ")
        self.assertContains(response, "04/11/2026")
        self.assertNotContains(response, "BẢN DỰ THẢO")
        self.assertContains(response, "1. Quy ước")

    def test_superseded_edition_is_marked_and_paper_documents_have_no_layout(self):
        services.revise(self.active.pk, self.admin)
        complete(self.active, change_summary="x")
        Edition.objects.filter(document=self.active, number=2).update(change_summary="Sửa")
        services.submit(self.active.pk, self.admin)
        services.issue(self.active.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("process_print", args=[self.active.pk, 1]))
        self.assertContains(response, "HẾT HIỆU LỰC")
        paper = services.register_existing(
            self.admin, doc_type="HD", department_id=self.riskc.pk, number=1, title="HD giấy",
            edition_number=1, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        response = self.client.get(reverse("process_print", args=[paper.pk, 1]))
        self.assertRedirects(response, reverse("process_detail", args=[paper.pk]) + "#files")


class ManagerFlowTests(ProcessHttpTestCase):
    def test_code_issue_with_signed_pdf_then_viewer_downloads_it(self):
        complete(self.draft)
        services.submit(self.draft.pk, self.author)
        self.client.force_login(self.manager)
        detail = reverse("process_detail", args=[self.draft.pk])
        self.assertContains(self.client.get(detail), "Số tiếp theo")
        response = self.client.post(reverse("process_code", args=[self.draft.pk]), follow=True)
        self.assertContains(response, "Đã cấp mã SOP-RISKC-002.")
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.code, "SOP-RISKC-002")
        response = self.client.post(
            reverse("process_issue", args=[self.draft.pk]),
            {"issue_date": "2026-11-02", "effective_date": "2026-11-04", "signed": pdf_upload()},
        )
        self.assertRedirects(response, detail)
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.state, "active")
        signed = Attachment.objects.get(kind="signed")
        self.assertEqual(signed.edition_id, self.draft.current_edition_id)
        activity = Activity.objects.filter(action="process_issue").get()
        self.assertEqual((activity.category, activity.label), ("process", "Ban hành tài liệu"))
        page = self.client.get(detail)
        self.assertContains(page, reverse("process_file", args=[signed.pk]))
        self.assertNotContains(page, "Chưa tải bản đã ký")
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("process_file", args=[signed.pk]))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(response["Content-Security-Policy"], "default-src 'none'; sandbox")

    def test_form_files_check_word_files_and_follow_draft_visibility(self):
        complete(self.draft)
        self.client.force_login(self.author)
        url = reverse("process_file_add", args=[self.draft.pk])
        edition = self.draft.editions.get()
        response = self.client.post(
            url, {"edition": edition.pk, "kind": "form", "form_no": 1, "file": docx_upload(macro=True)}
        )
        self.assertIn("có macro", said(response))
        response = self.client.post(
            url, {"edition": edition.pk, "kind": "signed", "file": pdf_upload()}
        )
        self.assertEqual(response.status_code, 403)
        self.client.post(
            url, {"edition": edition.pk, "kind": "form", "form_no": 1, "file": docx_upload()}
        )
        attachment = Attachment.objects.get()
        self.assertEqual(attachment.form_no, 1)
        self.assertTrue(StoredFile.objects.filter(context_key=f"process:{self.draft.pk}").exists())
        self.client.force_login(self.viewer)  # other department, draft not visible
        self.assertEqual(self.client.get(reverse("process_file", args=[attachment.pk])).status_code, 403)
        self.client.force_login(self.author)
        self.client.post(reverse("process_file_remove", args=[attachment.pk]))
        attachment.refresh_from_db()
        self.assertIsNotNone(attachment.removed_at)
        self.assertEqual(self.client.get(reverse("process_file", args=[attachment.pk])).status_code, 403)

    def test_departments_members_and_register_pages(self):
        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("process_departments"),
            {"code": "kt", "name": "Kế toán", "reserved_sop": 2, "reserved_qd": 0, "reserved_hd": 0, "is_active": "on"},
        )
        self.assertRedirects(response, reverse("process_departments"))
        self.assertTrue(self.riskc.__class__.objects.filter(code="KT", reserved_sop=2).exists())
        staff = user("qt-new")
        response = self.client.get(reverse("process_members"))
        self.assertNotContains(response, 'value="manager"')  # managers cannot appoint managers
        response = self.client.post(
            reverse("process_members"),
            {"user": staff.pk, "role": "author", "departments": [self.kho.pk]},
        )
        self.assertRedirects(response, reverse("process_members"))
        row = Member.objects.get(user=staff)
        response = self.client.post(
            reverse("process_member_edit", args=[row.pk]),
            {"user": staff.pk, "role": "manager", "departments": []},
        )
        self.assertEqual(response.status_code, 200)
        row.refresh_from_db()
        self.assertEqual(row.role, "author")
        manager_row = Member.objects.get(user=self.manager)
        self.assertEqual(
            self.client.get(reverse("process_member_edit", args=[manager_row.pk])).status_code, 403
        )
        response = self.client.post(
            reverse("process_register"),
            {
                "doc_type": "QD", "department": self.riskc.pk, "title": "Quy định đặt mã tài liệu",
                "number": 1, "edition_number": 1, "issue_date": "2026-11-02",
                "effective_date": "2026-11-04", "signed": pdf_upload(),
            },
        )
        document = Document.objects.get(code="QĐ-RISKC-001")
        self.assertRedirects(response, reverse("process_detail", args=[document.pk]))
        self.assertEqual(document.current_edition.attachments.get().kind, "signed")

    def test_list_tabs_filters_and_department_summary(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("processes"))
        self.assertContains(response, "Đang soạn / chờ ký")
        self.assertContains(response, self.active.code)
        self.assertNotContains(response, "Quy trình nháp")
        response = self.client.get(reverse("processes") + "?tab=drafts")
        self.assertContains(response, "Quy trình nháp")
        response = self.client.get(reverse("processes") + f"?tab=all&department={self.kho.pk}")
        self.assertNotContains(response, self.active.code)
        response = self.client.get(reverse("processes") + "?tab=all&q=đang dùng")
        self.assertContains(response, self.active.code)
        response = self.client.get(reverse("processes") + "?tab=bogus&type=XX&department=abc")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get(reverse("process_guide")).status_code, 200)


class DriveFolderTests(ProcessHttpTestCase):
    def test_files_go_to_their_own_drive_folder(self):
        from inventory import drive
        from inventory.models import DriveConnection

        DriveConnection.objects.create(
            connected_by=self.admin,
            folder_id="goc",
            folder_name="Thư mục thử",
            account_email="thu@example.test",
            encrypted_refresh_token="thu",
        )
        made = []

        def folder(token, parent, title, key):
            made.append((parent, title, key))
            return f"thu-muc-{len(made)}"

        with (
            patch("inventory.drive.access_token", return_value="thu"),
            patch("inventory.drive.folder", side_effect=folder),
            patch(
                "inventory.drive.google_request",
                side_effect=[{"files": []}, {"id": "tep-1", "size": "3"}],
            ),
        ):
            drive.upload(
                b"abc",
                "application/pdf",
                "sha",
                {"kind": "process", "key": "7", "name": "SOP-RISKC-001 · Thử", "department": "RISKC", "year": "2026"},
                "ban-ky.pdf",
            )
        self.assertEqual(
            made,
            [
                ("goc", "QuyTrinhTaiLieu", "processes"),
                ("thu-muc-1", "RISKC", "process-department-RISKC"),
                ("thu-muc-2", "SOP-RISKC-001 · Thử", "process-7"),
            ],
        )

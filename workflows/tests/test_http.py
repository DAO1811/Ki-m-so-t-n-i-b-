"""Pages, permissions through the software's middleware, the Kiểm soát ->
Phê duyệt screens, printing and files."""

import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from activity_log.models import Activity
from inventory.models import StoredFile
from inventory.test_support import grant_functions
from workflows import services
from workflows.models import Attachment, Document, Edition, Member, Signer

from .support import (
    EFFECTIVE,
    ISSUE,
    admin,
    complete,
    department,
    director,
    docx_upload,
    issued,
    member,
    pass_review,
    pdf_upload,
    reviewer,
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
        cls.author = user("qt-author", first_name="Người Soạn")
        member(cls.author, Member.AUTHOR, cls.riskc)
        cls.viewer = user("qt-viewer")
        member(cls.viewer, Member.VIEWER, cls.kho)
        cls.checker = reviewer()
        cls.boss = director()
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
        for name in ("process_submit", "process_review", "process_approve", "process_withdraw"):
            with self.subTest(name=name):
                self.assertEqual(
                    self.client.post(reverse(name, args=[self.draft.pk])).status_code, 403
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
        self.assertEqual(self.client.get(reverse("process_print", args=[self.draft.pk, 1])).status_code, 403)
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
        for name in ("process_issue", "process_retire", "process_reopen"):
            with self.subTest(name=name):
                response = self.client.post(reverse(name, args=[self.draft.pk]))
                self.assertEqual(response.status_code, 403)
        for name in ("process_register", "process_departments", "process_members"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)
        self.draft.refresh_from_db()
        self.assertIsNone(self.draft.code)

    def test_a_member_not_chosen_cannot_decide(self):
        complete(self.draft)
        services.submit(self.draft.pk, self.author)
        self.client.force_login(self.viewer)  # a member, but not on the signature table
        response = self.client.post(
            reverse("process_review", args=[self.draft.pk]), {"decision": "accept"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.draft.editions.get().status, Edition.REVIEW)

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
            "author__user": [self.author.pk],
            "author__title": ["Chuyên viên"],
            "author__legacy": [""],
            "reviewer__user": [self.checker.pk],
            "reviewer__title": ["Trưởng kho"],
            "reviewer__legacy": [""],
            "approver__user": [self.boss.pk],
            "approver__title": [""],
            "approver__legacy": [""],
            "purpose": "Mục đích <b>thử</b>",
            "scope": "Phạm vi",
            "audience__names": ["Kho vận"],
            "steps__name": ["Lập phiếu", "Duyệt"],
            "steps__owner": ["Kho vận", "Kho vận\nKế toán trưởng"],
            "steps__time": ["Trong ngày", "1 ngày"],
            "steps__description": ["Lập phiếu BM01", "Duyệt phiếu"],
            "steps__forms": ["BM01", "N/A"],
            "steps__tools": ["Phần mềm", "Phần mềm"],
            "steps__receiver": ["Kho vận", "N/A"],
            "forms__no": [""],
            "forms__name": ["Phiếu đề nghị nhập kho"],
            "forms__storage": ["File mềm"],
            "forms__unit": ["Kho vận"],
            "distribution__master__names": ["Kiểm soát nội bộ"],
            "distribution__online__all": "1",
            "distribution__photo__names": ["Kho vận"],
            "distribution__training__names": ["Kho vận"],
            "after": "stay",
        }
        data.update(extra)
        return data

    def test_editor_offers_choices_from_existing_data(self):
        self.client.force_login(self.author)
        response = self.client.get(reverse("process_edit", args=[self.draft.pk]))
        self.assertContains(response, "5.2. Tên quy trình")
        self.assertContains(response, 'id="tpl-steps"')
        self.assertContains(response, 'name="reviewer__user"')
        self.assertContains(response, 'name="approver__user"')
        options = response.context["people"]
        self.assertIn(self.boss.pk, [o["id"] for o in options[Signer.APPROVER]])
        self.assertNotIn(self.checker.pk, [o["id"] for o in options[Signer.APPROVER]])
        self.assertNotIn(self.outsider.pk, [o["id"] for o in options[Signer.REVIEWER]])
        self.assertCountEqual(response.context["department_names"], ["Kiểm soát nội bộ", "Kho vận"])
        self.assertEqual(
            [d["value"] for d in response.context["sources"]["documents"]], [self.active.code]
        )
        self.assertContains(response, "Cấp khi Phê duyệt")

    def test_author_saves_chosen_content_and_sends_it_for_review(self):
        self.client.force_login(self.author)
        edition = self.draft.editions.get()
        url = reverse("process_edit", args=[self.draft.pk])
        response = self.client.post(url, self.form_data(edition))
        self.assertRedirects(response, url)
        edition.refresh_from_db()
        self.assertEqual(edition.title, "Quy trình nhập kho")
        self.assertEqual([s["name"] for s in edition.content["steps"]], ["Lập phiếu", "Duyệt"])
        self.assertEqual(edition.content["steps"][1]["owner"], ["Kho vận", "Kế toán trưởng"])
        self.assertEqual(edition.content["forms"][0]["no"], 1)
        self.assertEqual(edition.content["audience"]["names"], ["Kho vận"])
        self.assertEqual(
            list(edition.signers.values_list("role", "user__username", "title")),
            [
                ("author", "qt-author", "Chuyên viên"),
                ("reviewer", "qt-soat", "Trưởng kho"),
                ("approver", "qt-giamdoc", ""),
            ],
        )
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.title, "Quy trình nhập kho")
        edition.refresh_from_db()
        response = self.client.post(url, self.form_data(edition, after="submit"))
        self.assertRedirects(response, reverse("process_detail", args=[self.draft.pk]))
        self.assertIn("Chờ bạn kiểm soát", said(response))
        edition.refresh_from_db()
        self.assertEqual(edition.status, Edition.REVIEW)
        self.assertIsNone(Document.objects.get(pk=self.draft.pk).code)
        self.assertEqual(self.client.get(url).status_code, 302)  # locked while in review

    def test_submit_from_the_editor_saves_and_explains_what_is_missing(self):
        self.client.force_login(self.author)
        edition = self.draft.editions.get()
        url = reverse("process_edit", args=[self.draft.pk])
        response = self.client.post(
            url, self.form_data(edition, after="submit", reviewer__user=[""], purpose="")
        )
        self.assertRedirects(
            response, reverse("process_detail", args=[self.draft.pk]) + "#checks"
        )
        text = said(response)
        self.assertIn("Đã lưu bản dự thảo.", text)
        self.assertIn("ít nhất một người Kiểm soát", text)
        edition.refresh_from_db()
        self.assertEqual((edition.status, edition.title), (Edition.DRAFT, "Quy trình nhập kho"))

    def test_values_outside_the_lists_are_refused_and_the_input_is_kept(self):
        self.client.force_login(self.author)
        edition = self.draft.editions.get()
        url = reverse("process_edit", args=[self.draft.pk])
        response = self.client.post(
            url,
            self.form_data(
                edition,
                approver__user=[self.checker.pk],  # not allowed to approve
                audience__names=["Phòng không có"],
                forms__unit=["Kho tự gõ"],
                title="Tên mới chưa lưu",
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "không thể nhận vai trò Phê duyệt")
        self.assertContains(response, "Phòng ban không có trong danh sách: Phòng không có.")
        self.assertContains(response, "chọn Đơn vị lưu trữ trong danh sách phòng ban")
        self.assertContains(response, 'value="Tên mới chưa lưu"')
        edition.refresh_from_db()
        self.assertEqual(edition.title, "Quy trình nháp")
        response = self.client.post(
            url, self.form_data(edition, approver__user=["999999"])
        )
        self.assertContains(response, "không còn trong phân hệ Quy trình")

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

    def test_legacy_typed_signers_stay_until_an_account_is_chosen(self):
        edition = self.draft.editions.get()
        Signer.objects.create(
            edition=edition, role=Signer.REVIEWER, name="Nguyễn Thanh Cũ", title="Pháp chế"
        )
        self.client.force_login(self.author)
        url = reverse("process_edit", args=[self.draft.pk])
        response = self.client.get(url)
        self.assertContains(response, "Ghi tay trước đây: <strong>Nguyễn Thanh Cũ</strong>")
        response = self.client.post(
            url,
            self.form_data(
                edition,
                reviewer__user=[""],
                reviewer__title=["Pháp chế"],
                reviewer__legacy=["Nguyễn Thanh Cũ"],
            ),
        )
        self.assertRedirects(response, url)
        self.assertEqual(
            list(edition.signers.filter(role=Signer.REVIEWER).values_list("user", "name")),
            [(None, "Nguyễn Thanh Cũ")],
        )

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
                "author__user": [self.manager.pk],
                "approver__user": [self.boss.pk],
                "applies_to__names": ["Kho vận"],
                "master_unit": "Kiểm soát nội bộ",
                "related_docs": self.active.code,
                "sections__heading": ["Phạm vi", "Nội dung"],
                "sections__body": ["Kho", "- Ý 1\n- Ý 2"],
                "after": "print",
            },
        )
        self.assertRedirects(response, reverse("process_print", args=[document.pk, 1]))
        edition.refresh_from_db()
        self.assertEqual([s["heading"] for s in edition.content["sections"]], ["Phạm vi", "Nội dung"])
        self.assertEqual(edition.content["related_docs"], [self.active.code])
        response = self.client.get(reverse("process_print", args=[document.pk, 1]))
        self.assertContains(response, "Áp dụng cho Kho vận tại Lemon Digital")
        self.assertContains(response, self.active.code)


class DecisionPageTests(ProcessHttpTestCase):
    def test_full_flow_through_the_pages(self):
        complete(self.draft)
        self.client.force_login(self.author)
        response = self.client.post(reverse("process_submit", args=[self.draft.pk]))
        self.assertIn("Đã gửi trình duyệt", said(response))
        detail = reverse("process_detail", args=[self.draft.pk])

        self.client.force_login(self.checker)
        page = self.client.get(reverse("processes"))
        self.assertContains(page, "Việc chờ bạn")
        self.assertContains(page, "Chờ bạn kiểm soát")
        self.assertContains(page, detail + "#decide")
        self.assertContains(self.client.get(detail), 'value="return"')
        response = self.client.post(
            reverse("process_review", args=[self.draft.pk]), {"decision": "return", "comment": ""}
        )
        self.assertIn("Ghi rõ nội dung cần sửa", said(response))
        response = self.client.post(
            reverse("process_review", args=[self.draft.pk]),
            {"decision": "return", "comment": "Bước 1 thiếu thời gian"},
        )
        self.assertIn("Đã trả về người soạn thảo", said(response))

        self.client.force_login(self.author)
        page = self.client.get(reverse("processes"))
        self.assertContains(page, "Cần sửa và gửi lại")
        self.assertContains(self.client.get(detail), "Bước 1 thiếu thời gian")
        self.client.post(reverse("process_submit", args=[self.draft.pk]))

        self.client.force_login(self.checker)
        response = self.client.post(
            reverse("process_review", args=[self.draft.pk]), {"decision": "accept"}
        )
        self.assertIn("chuyển sang Phê duyệt", said(response))

        self.client.force_login(self.boss)
        page = self.client.get(reverse("processes"))
        self.assertContains(page, "Chờ bạn phê duyệt")
        self.assertContains(self.client.get(detail), "Phê duyệt và cấp mã")
        response = self.client.post(
            reverse("process_approve", args=[self.draft.pk]), {"decision": "accept"}
        )
        self.assertIn("Mã tài liệu: SOP-RISKC-002", said(response))
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.code, "SOP-RISKC-002")
        self.assertEqual(
            Activity.objects.filter(action="process_approve").get().category, "process"
        )

        self.client.force_login(self.manager)
        page = self.client.get(reverse("processes"))
        self.assertContains(page, "Đã phê duyệt – chờ in ký và ban hành")
        page = self.client.get(detail)
        self.assertContains(page, "In bản đã duyệt để ký")
        self.assertContains(page, 'id="issue"')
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
        self.assertEqual(
            list(self.draft.current_edition.events.values_list("action", flat=True)),
            ["submitted", "returned", "submitted", "accepted", "approved", "issued"],
        )

        self.client.force_login(self.viewer)
        page = self.client.get(detail)
        self.assertContains(page, "Xem tài liệu (lần 01)")
        self.assertNotContains(page, "Lịch sử trình duyệt")  # other department: not the drafts
        response = self.client.get(reverse("process_file", args=[signed.pk]))
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertEqual(response["Content-Security-Policy"], "default-src 'none'; sandbox")

    def test_withdraw_and_reopen_through_the_pages(self):
        complete(self.draft)
        services.submit(self.draft.pk, self.author)
        self.client.force_login(self.author)
        detail = reverse("process_detail", args=[self.draft.pk])
        self.assertContains(self.client.get(detail), "Rút về để sửa")
        response = self.client.post(
            reverse("process_withdraw", args=[self.draft.pk]), {"note": "Thêm bước"}
        )
        self.assertIn("Đã rút về dự thảo", said(response))
        self.assertEqual(self.draft.editions.get().status, Edition.DRAFT)
        pass_review(self.draft, self.author)
        self.client.force_login(self.manager)
        response = self.client.post(reverse("process_reopen", args=[self.draft.pk]), {"note": ""})
        self.assertIn("Ghi lý do trả về", said(response))
        response = self.client.post(
            reverse("process_reopen", args=[self.draft.pk]), {"note": "Sai tên biểu mẫu"}
        )
        self.assertIn("Mã tài liệu vẫn giữ", said(response))
        self.draft.refresh_from_db()
        self.assertEqual((self.draft.code, self.draft.editions.get().status), ("SOP-RISKC-002", "draft"))

    def test_list_view_buttons_open_the_right_version(self):
        self.client.force_login(self.manager)
        response = self.client.get(reverse("processes"))
        row = next(r for r in response.context["rows"] if r["doc"].pk == self.active.pk)
        self.assertEqual(row["view"], reverse("process_print", args=[self.active.pk, 1]))
        self.assertContains(response, 'target="_blank"')
        response = self.client.get(reverse("processes") + "?tab=drafts")
        row = next(r for r in response.context["rows"] if r["doc"].pk == self.draft.pk)
        self.assertEqual(row["view"], reverse("process_print", args=[self.draft.pk, 1]))
        paper = services.register_existing(
            self.admin, doc_type="HD", department_id=self.riskc.pk, number=1, title="HD giấy",
            edition_number=1, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        response = self.client.get(reverse("processes"))
        row = next(r for r in response.context["rows"] if r["doc"].pk == paper.pk)
        self.assertIsNone(row["view"])  # no signed file yet: only "Chi tiết"
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("processes") + "?tab=all")
        self.assertNotIn(self.draft.pk, [r["doc"].pk for r in response.context["rows"]])


class PrintTests(ProcessHttpTestCase):
    def test_sop_print_follows_bm01(self):
        complete(self.draft, purpose="<script>alert(1)</script>")
        self.client.force_login(self.author)
        response = self.client.get(reverse("process_print", args=[self.draft.pk, 1]))
        self.assertContains(response, "size: A4 landscape")
        self.assertContains(response, 'counter(page) " | " counter(pages)')
        self.assertContains(response, "lemon-digital-logo-bm01.png")
        self.assertContains(response, "QUY TRÌNH NHÁP")
        self.assertContains(response, 'rowspan="8"')  # 8 Kiểm soát rows as in the template
        self.assertContains(response, 'rowspan="2"')  # 2 Soạn thảo rows
        self.assertContains(response, "Soát Xét")
        self.assertContains(response, "Giám Đốc")
        self.assertContains(response, "BẢN DỰ THẢO")
        self.assertContains(response, "KIỂM SOÁT PHÂN PHỐI")
        self.assertContains(response, "[Mã gốc]-BM01")
        self.assertContains(response, "Mã tài liệu cấp khi Phê duyệt")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    def test_approved_print_is_the_one_to_sign(self):
        complete(self.draft)
        pass_review(self.draft, self.author)
        self.client.force_login(self.manager)
        response = self.client.get(reverse("process_print", args=[self.draft.pk, 1]))
        self.assertContains(response, "Đã phê duyệt – bản in để ký")
        self.assertContains(response, "Mã số: SOP-RISKC-002")
        self.assertNotContains(response, "pt-watermark")
        self.assertContains(response, "SOP-RISKC-002-BM01")  # mục 7: full code
        # Bước thực hiện: the form's name and its short number, which fits the
        # 26.5 mm column of BM01.
        self.assertContains(response, '- Phiếu đề nghị <span class="bm-nowrap">(BM01)</span>')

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
        self.assertContains(response, "<td>Soát xét</td><td>N/A</td>")

    def test_superseded_edition_is_marked_and_paper_documents_have_no_layout(self):
        services.revise(self.active.pk, self.admin)
        Edition.objects.filter(document=self.active, number=2).update(change_summary="Sửa")
        pass_review(self.active, self.admin)
        services.issue(self.active.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("process_print", args=[self.active.pk, 1]))
        self.assertContains(response, "HẾT HIỆU LỰC")
        response = self.client.get(reverse("process_print", args=[self.active.pk, 2]))
        self.assertNotContains(response, "pt-watermark")
        self.assertContains(response, "- Sửa")  # Kiểm soát sửa đổi, one "- " line per change
        paper = services.register_existing(
            self.admin, doc_type="HD", department_id=self.riskc.pk, number=1, title="HD giấy",
            edition_number=1, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        response = self.client.get(reverse("process_print", args=[paper.pk, 1]))
        self.assertRedirects(response, reverse("process_detail", args=[paper.pk]) + "#files")


class ManagerFlowTests(ProcessHttpTestCase):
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
        services.submit(self.draft.pk, self.author)
        response = self.client.post(reverse("process_file_remove", args=[attachment.pk]))
        self.assertEqual(response.status_code, 403)  # locked while in review
        services.withdraw(self.draft.pk, self.author)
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
        self.assertNotContains(response, 'name="can_approve"')  # nor approvers
        self.assertContains(response, "Được phê duyệt")  # the director is listed as approver
        response = self.client.post(
            reverse("process_members"),
            {"user": staff.pk, "role": "author", "departments": [self.kho.pk], "can_approve": "on"},
        )
        self.assertRedirects(response, reverse("process_members"))
        row = Member.objects.get(user=staff)
        self.assertFalse(row.can_approve)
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
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("process_member_edit", args=[row.pk]),
            {"user": staff.pk, "role": "author", "departments": [self.kho.pk], "can_approve": "on"},
        )
        self.assertRedirects(response, reverse("process_members"))
        row.refresh_from_db()
        self.assertTrue(row.can_approve)
        self.client.force_login(self.manager)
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
        self.assertContains(response, "Đang soạn / trình duyệt")
        self.assertContains(response, self.active.code)
        self.assertNotContains(response, "Quy trình nháp")
        response = self.client.get(reverse("processes") + "?tab=drafts")
        self.assertContains(response, "Quy trình nháp")
        response = self.client.get(reverse("processes") + f"?tab=all&department={self.kho.pk}")
        self.assertNotIn(self.active.pk, [r["doc"].pk for r in response.context["rows"]])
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


class ClarityAndSafetyTests(ProcessHttpTestCase):
    """v135-thu3: the edition in force, refusals explained on the page, no
    double sending, confirmations, the editor's unsaved copy, search."""

    def issue_for_later(self, days=10):
        services.revise(self.active.pk, self.admin)
        Edition.objects.filter(document=self.active, number=2).update(change_summary="Sửa")
        pass_review(self.active, self.admin)
        today = timezone.localdate()
        services.issue(
            self.active.pk, self.admin, issue_date=today, effective_date=today + timedelta(days=days)
        )
        return today + timedelta(days=days)

    def untyped_buttons(self, url):
        """Buttons of the module's page without type= (the software's
        double-sending guard only acts on type="submit")."""
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        html = response.content.decode()
        content = html.split('<div class="content">', 1)[-1].split("<footer>", 1)[0]
        return [
            tag
            for tag in re.findall(r"<button(?![^>]*\btype=)[^>]*>", content)
            if "message-dismiss" not in tag  # the software's own message box
        ]

    def row(self, response, document):
        return next(r for r in response.context["rows"] if r["doc"].pk == document.pk)

    def test_the_edition_in_force_stays_until_the_new_one_applies(self):
        later = self.issue_for_later()
        self.client.force_login(self.viewer)
        response = self.client.get(reverse("processes"))
        row = self.row(response, self.active)
        self.assertEqual((row["state"], row["edition"].number, row["later"].number), ("active", 1, 2))
        self.assertEqual(row["view"], reverse("process_print", args=[self.active.pk, 1]))
        self.assertContains(response, f"Lần 02 từ {later:%d/%m/%Y}")
        detail = self.client.get(reverse("process_detail", args=[self.active.pk]))
        self.assertContains(detail, f"Hiệu lực từ {later:%d/%m/%Y}")
        self.assertContains(detail, "Lần ban hành mới")
        self.assertContains(detail, "(2 năm kể từ ngày hiệu lực của lần 02)")
        self.assertNotContains(detail, "Đã thay thế")
        self.assertEqual(
            [e.badge[0] for e in detail.context["editions"]], ["upcoming", "active"]
        )
        first = self.client.get(reverse("process_print", args=[self.active.pk, 1]))
        self.assertNotContains(first, "pt-watermark")
        self.assertContains(first, "Lần 01: Đang hiệu lực")
        second = self.client.get(reverse("process_print", args=[self.active.pk, 2]))
        self.assertContains(second, f"Lần 02: Hiệu lực từ {later:%d/%m/%Y}")
        # From that day lần 02 applies and lần 01 is marked as replaced.
        with patch("django.utils.timezone.localdate", return_value=later):
            response = self.client.get(reverse("processes"))
            row = self.row(response, self.active)
            self.assertEqual((row["edition"].number, row["later"]), (2, None))
            first = self.client.get(reverse("process_print", args=[self.active.pk, 1]))
            self.assertContains(first, "HẾT HIỆU LỰC")
            self.assertContains(first, "Lần 01: Đã thay thế")

    def test_issue_and_retire_dates_are_checked_on_the_pages(self):
        complete(self.draft)
        pass_review(self.draft, self.author)
        self.client.force_login(self.manager)
        tomorrow = timezone.localdate() + timedelta(days=1)
        page = self.client.get(reverse("process_detail", args=[self.draft.pk]))
        self.assertContains(page, f'name="issue_date" value="{timezone.localdate():%Y-%m-%d}"')
        self.assertContains(page, f'max="{timezone.localdate():%Y-%m-%d}"')
        response = self.client.post(
            reverse("process_issue", args=[self.draft.pk]),
            {"issue_date": tomorrow.isoformat(), "effective_date": tomorrow.isoformat()},
        )
        self.assertIn("Ngày ban hành không được sau hôm nay", said(response))
        self.assertEqual(self.draft.editions.get().status, Edition.APPROVED)
        page = self.client.get(reverse("process_detail", args=[self.active.pk]))
        self.assertContains(page, 'name="retired_on"')
        self.assertContains(page, 'min="2026-11-04"')  # lần 01 took effect on 04/11/2026
        response = self.client.post(
            reverse("process_retire", args=[self.active.pk]),
            {"retired_on": tomorrow.isoformat(), "reason": "Không dùng"},
        )
        self.assertIn("không được sau hôm nay", said(response))
        self.active.refresh_from_db()
        self.assertEqual(self.active.state, "active")

    def test_a_refused_action_is_explained_on_the_document_page(self):
        complete(self.draft)
        services.submit(self.draft.pk, self.author)
        services.review(self.draft.pk, self.checker, accept=True)
        Member.objects.filter(user=self.boss).update(can_approve=False)
        self.client.force_login(self.boss)
        response = self.client.post(
            reverse("process_approve", args=[self.draft.pk]), {"decision": "accept"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("process_detail", args=[self.draft.pk]))
        self.assertIn("không còn quyền phê duyệt", said(response))
        self.assertEqual(self.draft.editions.get().status, Edition.APPROVAL)
        self.client.force_login(self.outsider)  # not in the module: still refused
        response = self.client.post(
            reverse("process_approve", args=[self.draft.pk]), {"decision": "accept"}
        )
        self.assertEqual(response.status_code, 403)

    def test_cancel_is_offered_only_to_those_allowed(self):
        complete(self.draft)
        pass_review(self.draft, self.author)
        services.reopen(self.draft.pk, self.admin, "Sai tên biểu mẫu")
        detail = reverse("process_detail", args=[self.draft.pk])
        self.client.force_login(self.author)
        page = self.client.get(detail)
        self.assertFalse(page.context["can_cancel"])
        self.assertNotContains(page, "Hủy bản này")
        self.client.force_login(self.manager)
        self.assertContains(self.client.get(detail), "Hủy bản này")

    def test_waiting_work_includes_drafts_and_issues_without_a_signed_copy(self):
        self.client.force_login(self.author)
        page = self.client.get(reverse("processes"))
        self.assertContains(page, "Bản dự thảo bạn đang soạn (chưa gửi)")
        self.assertContains(page, reverse("process_edit", args=[self.draft.pk]))
        self.assertNotContains(page, "chưa tải bản đã ký")
        # A draft you started whose signers were typed by hand (v135-thu) is
        # still yours to finish; another member's draft is not listed.
        started = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Bản ghi tay cũ"
        )
        started.editions.get().signers.all().delete()
        theirs = services.create_document(
            self.admin, doc_type="SOP", department_id=self.riskc.pk, title="Bản của người khác"
        )
        page = self.client.get(reverse("processes"))
        self.assertContains(page, reverse("process_edit", args=[started.pk]))
        self.assertNotContains(page, reverse("process_edit", args=[theirs.pk]))
        self.client.force_login(self.manager)
        page = self.client.get(reverse("processes"))
        self.assertContains(page, "Đã ban hành – chưa tải bản đã ký")
        self.assertContains(page, reverse("process_detail", args=[self.active.pk]) + "#files")
        edition = self.active.current_edition
        self.client.post(
            reverse("process_file_add", args=[self.active.pk]),
            {"edition": edition.pk, "kind": "signed", "file": pdf_upload()},
        )
        page = self.client.get(reverse("processes"))
        self.assertNotContains(page, "chưa tải bản đã ký")

    def test_search_ignores_accents_and_capitals(self):
        self.client.force_login(self.manager)
        for q in ("dang dung", "ĐANG DÙNG", "  quy   trinh   dang ", "sop-riskc-001"):
            response = self.client.get(reverse("processes"), {"tab": "all", "q": q})
            self.assertIn(
                self.active.pk, [r["doc"].pk for r in response.context["rows"]], q
            )
        response = self.client.get(reverse("processes"), {"tab": "all", "q": "dang dung kho"})
        self.assertEqual(response.context["rows"], [])

    def test_buttons_send_once_and_irreversible_actions_ask_first(self):
        complete(self.draft)
        self.client.force_login(self.admin)
        pages = [reverse("process_edit", args=[self.draft.pk])]
        for url in pages:  # the editor while drafting
            self.assertEqual(self.untyped_buttons(url), [], url)
        pass_review(self.draft, self.author)
        pages = [
            reverse("process_detail", args=[self.draft.pk]),
            reverse("process_detail", args=[self.active.pk]),
            reverse("processes"),
            reverse("process_members"),
            reverse("process_departments"),
            reverse("process_new"),
            reverse("process_register"),
        ]
        for url in pages:
            self.assertEqual(self.untyped_buttons(url), [], url)
        detail = self.client.get(reverse("process_detail", args=[self.draft.pk]))
        self.assertContains(detail, "workflows/actions.js")
        self.assertContains(detail, 'data-confirm="Ban hành SOP-RISKC-002 lần 01?')
        self.assertContains(detail, 'data-confirm="Trả bản đã phê duyệt về dự thảo?')
        active = self.client.get(reverse("process_detail", args=[self.active.pk]))
        self.assertContains(active, "data-confirm=\"Thu hồi SOP-RISKC-001?")
        self.assertContains(active, "data-confirm=\"Mở lần ban hành mới cho SOP-RISKC-001?")

    def test_approve_asks_first_and_comments_are_required_to_send_back(self):
        complete(self.draft)
        services.submit(self.draft.pk, self.author)
        self.client.force_login(self.checker)
        page = self.client.get(reverse("process_detail", args=[self.draft.pk]))
        self.assertContains(page, 'rows="3" maxlength="2000" required')
        self.assertContains(page, 'value="accept" formnovalidate')
        services.review(self.draft.pk, self.checker, accept=True)
        self.client.force_login(self.boss)
        page = self.client.get(reverse("process_detail", args=[self.draft.pk]))
        self.assertContains(page, "Phần mềm cấp mã tài liệu ngay.")

    def test_the_editor_refuses_a_stale_page_and_restores_without_saving(self):
        editor = EditorTests.form_data
        edition = self.draft.editions.get()
        url = reverse("process_edit", args=[self.draft.pk])
        self.client.force_login(self.author)
        page = self.client.get(url)
        self.assertContains(page, f'data-draft-key="pt-draft-{edition.pk}"')
        self.assertContains(page, 'id="pt-restore"')
        stale = editor(self, edition, revision="2020-01-01T00:00:00+00:00", title="Bản cũ")
        response = self.client.post(url, stale)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "vừa được người khác lưu")
        self.assertContains(response, 'value="2020-01-01T00:00:00+00:00"')  # stays refused
        self.assertEqual(self.draft.editions.get().title, "Quy trình nháp")
        restored = editor(self, edition, after="restore", title="Khôi phục")
        response = self.client.post(url, restored)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Đã khôi phục nội dung chưa lưu")
        self.assertContains(response, 'value="Khôi phục"')
        self.assertContains(response, "data-restored")
        self.assertEqual(self.draft.editions.get().title, "Quy trình nháp")  # not saved
        response = self.client.post(url, editor(self, edition, title="Đã lưu"))
        self.assertRedirects(response, url)
        self.assertEqual(self.draft.editions.get().title, "Đã lưu")

    def test_reviewers_see_what_changed_since_they_last_saw_it(self):
        complete(self.draft)
        services.submit(self.draft.pk, self.author)
        event = self.draft.editions.get().events.get(action="submitted")
        self.assertEqual(event.snapshot["title"], "Quy trình nháp")
        self.assertEqual(event.snapshot["content"]["purpose"], "Mục đích thử")
        detail = reverse("process_detail", args=[self.draft.pk])
        self.client.force_login(self.checker)
        self.assertNotContains(self.client.get(detail), 'id="changes"')  # first time sent
        services.review(self.draft.pk, self.checker, accept=False, comment="Ghi rõ mục đích")
        edition = self.draft.editions.get()
        edition.content["purpose"] = "Mục đích thử cho kho"
        edition.save()
        self.client.force_login(self.author)
        page = self.client.get(detail)  # the author checks the changes before sending
        self.assertContains(page, "So với lần gửi trước")
        self.assertContains(page, "Mục đích thử<ins> cho kho</ins>")
        services.submit(self.draft.pk, self.author)
        self.client.force_login(self.checker)
        page = self.client.get(detail)
        self.assertContains(page, 'id="changes"')
        self.assertContains(page, '<a href="#changes">Thay đổi</a>')
        self.assertContains(page, "1 chỗ thay đổi")
        self.assertContains(page, "Mục đích thử<ins> cho kho</ins>")
        sets = page.context["change_sets"]
        self.assertEqual([s["key"] for s in sets], ["sent"])
        self.client.force_login(self.viewer)  # other department: no draft, no changes
        self.assertEqual(self.client.get(detail).status_code, 403)

    def test_a_revision_shows_what_changed_since_the_edition_issued(self):
        services.revise(self.active.pk, self.admin)
        edition = Edition.objects.get(document=self.active, number=2)
        edition.content["scope"] = "Phạm vi mới"
        edition.change_summary = "Sửa phạm vi"
        edition.save()
        self.client.force_login(self.manager)
        page = self.client.get(reverse("process_detail", args=[self.active.pk]))
        sets = page.context["change_sets"]
        self.assertEqual([s["key"] for s in sets], ["issued"])
        self.assertEqual(sets[0]["title"], "So với lần ban hành 01")
        labels = [section["label"] for section in sets[0]["sections"]]
        # The change summary belongs to each edition: not shown as a change.
        self.assertEqual(labels, ["2. Phạm vi áp dụng"])
        self.assertContains(page, "Phạm vi <del>thử</del><ins>mới</ins>")

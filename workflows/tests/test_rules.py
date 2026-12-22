"""Codes (QĐ-RISKC-001), the Kiểm soát -> Phê duyệt flow and content rules
(HD-RISKC-001)."""

from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import QueryDict
from django.test import TestCase
from django.utils import timezone

from workflows import access, changes, services
from workflows.content import blocking, checks, number_forms, parse
from workflows.markup import render
from workflows.models import Document, Edition, EditionEvent, Member, Signer

from .support import (
    EFFECTIVE,
    ISSUE,
    admin,
    complete,
    department,
    director,
    issued,
    member,
    pass_review,
    reviewer,
    sign,
    user,
)


def open_edition(document):
    return document.editions.get(status__in=Edition.OPEN)


class CodeTests(TestCase):
    """The code is given when the approver approves, never before."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.kho = department("KHO", "Kho vận")

    def approved(self, doc_type="SOP", dept=None, title="Tài liệu"):
        document = services.create_document(
            self.admin, doc_type=doc_type, department_id=(dept or self.riskc).pk, title=title
        )
        complete(document)
        return pass_review(document, self.admin)

    def test_codes_follow_type_department_and_continuous_number(self):
        codes = [
            self.approved().code,
            self.approved().code,
            self.approved("QD").code,
            self.approved("HD").code,
            self.approved(dept=self.kho).code,
        ]
        self.assertEqual(
            codes,
            ["SOP-RISKC-001", "SOP-RISKC-002", "QĐ-RISKC-001", "HD-RISKC-001", "SOP-KHO-001"],
        )

    def test_numbers_used_on_paper_are_skipped(self):
        self.riskc.reserved_sop = 5
        self.riskc.save()
        services.register_existing(
            self.admin, doc_type="SOP", department_id=self.riskc.pk, number=7,
            title="Quy trình cũ", edition_number=2, issue_date=ISSUE, effective_date=EFFECTIVE,
        )
        self.assertEqual(self.approved().code, "SOP-RISKC-008")

    def test_no_code_while_drafting_or_under_review(self):
        document = services.create_document(
            self.admin, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình A"
        )
        complete(document)
        services.submit(document.pk, self.admin)
        document.refresh_from_db()
        self.assertIsNone(document.code)
        services.review(document.pk, reviewer(), accept=True)
        document.refresh_from_db()
        self.assertIsNone(document.code)
        self.assertEqual(open_edition(document).status, Edition.APPROVAL)
        services.approve(document.pk, director(), accept=True)
        document.refresh_from_db()
        self.assertEqual(document.code, "SOP-RISKC-001")

    def test_cancelled_document_keeps_its_code_and_number_is_never_reused(self):
        document = self.approved()
        services.cancel(document.pk, self.admin, "Không dùng nữa")
        document.refresh_from_db()
        self.assertEqual((document.state, document.code), ("cancelled", "SOP-RISKC-001"))
        self.assertEqual(self.approved().code, "SOP-RISKC-002")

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
        self.assertEqual(self.approved("QD").code, "QĐ-RISKC-002")

    def test_department_code_is_frozen_once_documents_have_codes(self):
        self.approved()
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


class ReviewFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.kho = department("KHO", "Kho vận")
        cls.author = user("qt-author", first_name="Người Soạn")
        member(cls.author, Member.AUTHOR, cls.riskc)
        cls.first = reviewer("qt-soat-1")
        cls.second = reviewer("qt-soat-2")
        cls.boss = director()

    def draft(self, doc_type="SOP", reviewers=None):
        document = services.create_document(
            self.author, doc_type=doc_type, department_id=self.riskc.pk, title="Quy trình A"
        )
        complete(document, signers=False)
        sign(
            document,
            reviewers=[self.first, self.second] if reviewers is None else reviewers,
            approver=self.boss,
        )
        return document

    def test_submit_needs_required_sections_then_locks_content(self):
        document = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình A"
        )
        with self.assertRaisesMessage(ValidationError, "Mục đích"):
            services.submit(document.pk, self.author)
        complete(document)
        services.submit(document.pk, self.author)
        document.refresh_from_db()
        edition = open_edition(document)
        self.assertEqual((document.state, edition.status, edition.round), ("review", "review", 1))
        with self.assertRaisesMessage(ValidationError, "khóa nội dung"):
            services.save_draft(
                document.pk, self.author, title="B", content={}, change_pages="", change_summary=""
            )

    def test_every_reviewer_must_accept_before_the_approver_decides(self):
        document = self.draft()
        services.submit(document.pk, self.author)
        with self.assertRaisesMessage(ValidationError, "chưa qua bước Kiểm soát"):
            services.approve(document.pk, self.boss, accept=True)
        services.review(document.pk, self.first, accept=True)
        self.assertEqual(open_edition(document).status, Edition.REVIEW)
        with self.assertRaisesMessage(ValidationError, "đã cho ý kiến"):
            services.review(document.pk, self.first, accept=True)
        with self.assertRaises(PermissionDenied):  # not chosen as reviewer
            services.review(document.pk, self.boss, accept=True)
        services.review(document.pk, self.second, accept=True)
        self.assertEqual(open_edition(document).status, Edition.APPROVAL)
        with self.assertRaises(PermissionDenied):  # only the chosen approver
            services.approve(document.pk, self.admin, accept=True)
        edition = services.approve(document.pk, self.boss, accept=True, comment="Đồng ý ban hành")
        self.assertEqual((edition.status, edition.approved_by), (Edition.APPROVED, self.boss))
        self.assertEqual(
            list(edition.events.values_list("action", flat=True)),
            ["submitted", "accepted", "accepted", "approved"],
        )

    def test_a_reviewer_sends_it_back_then_the_author_edits_and_resubmits(self):
        document = self.draft()
        services.submit(document.pk, self.author)
        services.review(document.pk, self.first, accept=True)
        with self.assertRaisesMessage(ValidationError, "Ghi rõ nội dung cần sửa"):
            services.review(document.pk, self.second, accept=False, comment=" ")
        services.review(document.pk, self.second, accept=False, comment="Sửa bước 1")
        document.refresh_from_db()
        edition = open_edition(document)
        self.assertEqual((document.state, edition.status), ("draft", "draft"))
        self.assertIn("Sửa bước 1", edition.return_note)
        self.assertIsNone(document.code)
        with self.assertRaisesMessage(ValidationError, "không còn ở bước Kiểm soát"):
            services.review(document.pk, self.first, accept=True)
        services.save_draft(
            document.pk, self.author, title="Quy trình A (sửa)", content=edition.content,
            change_pages="", change_summary=edition.change_summary,
        )
        services.submit(document.pk, self.author)
        edition = open_edition(document)
        self.assertEqual(edition.round, 2)
        self.assertEqual(
            set(edition.signers.filter(role=Signer.REVIEWER).values_list("decision", flat=True)),
            {Signer.PENDING},  # everyone decides again on the new round
        )

    def test_the_approver_can_send_it_back_and_no_code_is_given(self):
        document = self.draft()
        services.submit(document.pk, self.author)
        services.review(document.pk, self.first, accept=True)
        services.review(document.pk, self.second, accept=True)
        services.approve(document.pk, self.boss, accept=False, comment="Bổ sung mục 6")
        document.refresh_from_db()
        self.assertIsNone(document.code)
        self.assertEqual(open_edition(document).status, Edition.DRAFT)
        self.assertIn("Bổ sung mục 6", open_edition(document).return_note)

    def test_the_author_can_withdraw_until_approval(self):
        document = self.draft()
        services.submit(document.pk, self.author)
        services.review(document.pk, self.first, accept=True)
        services.withdraw(document.pk, self.author, "Sửa lỗi chính tả")
        self.assertEqual(open_edition(document).status, Edition.DRAFT)
        with self.assertRaisesMessage(ValidationError, "Chỉ rút về"):
            services.withdraw(document.pk, self.author)
        pass_review(document, self.author)
        with self.assertRaisesMessage(ValidationError, "Chỉ rút về"):
            services.withdraw(document.pk, self.author)
        with self.assertRaises(PermissionDenied):
            services.withdraw(document.pk, self.first)

    def test_document_control_reopens_an_approved_edition_and_the_code_stays(self):
        document = pass_review(self.draft(), self.author)
        with self.assertRaises(PermissionDenied):
            services.reopen(document.pk, self.author, "Sai")
        with self.assertRaisesMessage(ValidationError, "lý do"):
            services.reopen(document.pk, self.admin, " ")
        services.reopen(document.pk, self.admin, "Sai ngày ở mục 7")
        document.refresh_from_db()
        edition = open_edition(document)
        self.assertEqual((edition.status, document.code), ("draft", "SOP-RISKC-001"))
        self.assertIsNone(edition.approved_by)
        pass_review(document, self.author)
        document.refresh_from_db()
        self.assertEqual(document.code, "SOP-RISKC-001")  # not a second code

    def test_a_text_document_without_reviewers_goes_straight_to_approval(self):
        document = self.draft("QD", reviewers=[])
        edition = services.submit(document.pk, self.author)
        self.assertEqual(edition.status, Edition.APPROVAL)
        services.approve(document.pk, self.boss, accept=True)
        document.refresh_from_db()
        self.assertEqual(document.code, "QĐ-RISKC-001")

    def test_an_sop_needs_a_reviewer_and_roles_are_separate(self):
        document = self.draft(reviewers=[])
        with self.assertRaisesMessage(ValidationError, "ít nhất một người Kiểm soát"):
            services.submit(document.pk, self.author)
        sign(document, reviewers=[self.boss], approver=self.boss)
        with self.assertRaisesMessage(ValidationError, "Người Phê duyệt không được đồng thời Kiểm soát"):
            services.submit(document.pk, self.author)
        sign(document, reviewers=[self.author], approver=self.boss)
        with self.assertRaisesMessage(ValidationError, "Người Soạn thảo không được"):
            services.submit(document.pk, self.author)

    def test_only_approvers_can_be_chosen_to_approve(self):
        document = self.draft()
        with self.assertRaises(ValidationError):
            services.signer_rows(document, [(Signer.APPROVER, self.first, "")])
        with self.assertRaises(ValidationError):  # not a member of the module
            services.signer_rows(document, [(Signer.REVIEWER, user("qt-out"), "")])
        rows = services.signer_rows(
            document,
            [(Signer.APPROVER, self.boss, ""), (Signer.REVIEWER, self.first, "Trưởng kho")],
        )
        self.assertEqual([r.role for r in rows], [Signer.APPROVER, Signer.REVIEWER])
        self.assertEqual(rows[1].title, "Trưởng kho")  # typed: the account has no job title
        with self.assertRaisesMessage(ValidationError, "tối đa 1"):
            services.signer_rows(
                document, [(Signer.APPROVER, self.boss, ""), (Signer.APPROVER, self.admin, "")]
            )

    def test_an_approver_who_lost_the_right_cannot_approve(self):
        document = self.draft()
        services.submit(document.pk, self.author)
        services.review(document.pk, self.first, accept=True)
        services.review(document.pk, self.second, accept=True)
        with self.assertRaisesMessage(ValidationError, "đang có tài liệu chờ phê duyệt"):
            services.save_member(
                self.admin, self.boss, role=Member.VIEWER, department_ids=[],
                existing=self.boss.process_member, can_approve=False,
            )
        Member.objects.filter(user=self.boss).update(can_approve=False)
        access.forget(self.boss)
        with self.assertRaisesMessage(PermissionDenied, "không còn quyền phê duyệt"):
            services.approve(document.pk, self.boss, accept=True)
        with self.assertRaisesMessage(ValidationError, "Kiểm soát / Phê duyệt 1 tài liệu"):
            services.remove_member(self.admin, Member.objects.get(user=self.boss))

    def test_signers_see_the_edition_given_to_them_even_from_another_department(self):
        document = self.draft()
        outsider = user("qt-kho")
        member(outsider, Member.VIEWER, self.kho)
        self.assertFalse(access.can_see(outsider, document))
        self.assertTrue(access.can_see(self.first, document))  # chosen reviewer
        self.assertEqual(
            list(services.pending_decisions(self.first)), []
        )  # nothing to decide before it is sent
        services.submit(document.pk, self.author)
        self.assertEqual(services.pending_decisions(self.first).count(), 1)

    def test_legacy_names_are_kept_but_must_be_replaced_before_sending(self):
        document = self.draft()
        rows = services.signer_rows(
            document,
            [
                (Signer.AUTHOR, self.author, ""),
                (Signer.REVIEWER, None, "Pháp chế", "Nguyễn Văn Cũ"),
                (Signer.APPROVER, self.boss, ""),
            ],
        )
        self.assertEqual((rows[1].user, rows[1].name, rows[1].title), (None, "Nguyễn Văn Cũ", "Pháp chế"))
        services.save_draft(
            document.pk, self.author, title="Quy trình A", content=open_edition(document).content,
            change_pages="", change_summary="", signers=[
                (Signer.AUTHOR, self.author, ""),
                (Signer.REVIEWER, None, "Pháp chế", "Nguyễn Văn Cũ"),
                (Signer.APPROVER, self.boss, ""),
            ],
        )
        with self.assertRaisesMessage(ValidationError, "Nguyễn Văn Cũ"):
            services.submit(document.pk, self.author)


class EditionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.kho = department("KHO", "Kho vận")
        cls.author = user("qt-author")
        member(cls.author, Member.AUTHOR, cls.riskc)

    def test_only_managers_issue_and_only_approved_editions(self):
        document = services.create_document(
            self.author, doc_type="QD", department_id=self.riskc.pk, title="Quy định A"
        )
        complete(document)
        services.submit(document.pk, self.author)
        with self.assertRaises(PermissionDenied):
            services.issue(document.pk, self.author, issue_date=ISSUE, effective_date=EFFECTIVE)
        with self.assertRaisesMessage(ValidationError, "đã được Phê duyệt"):
            services.issue(document.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        services.approve(document.pk, director(), accept=True)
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

    def test_revision_keeps_code_copies_content_and_signers_and_supersedes_on_issue(self):
        document = issued(self.admin, self.riskc)
        first = document.current_edition
        with self.assertRaisesMessage(ValidationError, "Chỉ sửa đổi"):
            services.revise(services.create_document(
                self.admin, doc_type="SOP", department_id=self.riskc.pk, title="Nháp"
            ).pk, self.admin)
        second = services.revise(document.pk, self.author)
        self.assertEqual((second.number, second.status), (2, "draft"))
        self.assertEqual(
            sorted(second.signers.values_list("role", flat=True)),
            sorted(first.signers.values_list("role", flat=True)),
        )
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
        pass_review(document, self.author)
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

    def test_only_document_control_cancels_an_approved_document(self):
        document = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình B"
        )
        complete(document)
        pass_review(document, self.author)
        with self.assertRaises(PermissionDenied):
            services.cancel(document.pk, self.author, "Hủy")
        with self.assertRaisesMessage(ValidationError, "lý do"):
            services.cancel(document.pk, self.admin, " ")
        services.cancel(document.pk, self.admin, "Không dùng")
        self.assertEqual(
            list(EditionEvent.objects.values_list("action", flat=True))[-1], "cancelled"
        )

    def test_issue_dates_must_be_sensible(self):
        document = services.create_document(
            self.admin, doc_type="HD", department_id=self.riskc.pk, title="Hướng dẫn"
        )
        complete(document)
        pass_review(document, self.admin)
        far = timezone.localdate() + timedelta(days=3 * 366)
        with self.assertRaises(ValidationError):
            services.issue(document.pk, self.admin, issue_date=far, effective_date=far)
        with self.assertRaises(ValidationError):
            services.issue(document.pk, self.admin, issue_date=None, effective_date=far)
        self.assertEqual(Edition.objects.get(document=document).status, "approved")


    # -- v135-thu3: dates and the edition in force -------------------------

    def revise_and_approve(self, document):
        services.revise(document.pk, self.admin)
        Edition.objects.filter(document=document, number=2).update(change_summary="Sửa")
        pass_review(document, self.admin)

    def test_an_edition_issued_for_a_later_date_applies_only_from_that_date(self):
        document = issued(self.admin, self.riskc)
        first = document.current_edition
        self.revise_and_approve(document)
        today = timezone.localdate()
        later = today + timedelta(days=10)
        second = services.issue(document.pk, self.admin, issue_date=today, effective_date=later)
        document.refresh_from_db()
        self.assertEqual(document.current_edition_id, second.pk)
        # Until "Ngày hiệu lực" of lần 02, lần 01 is the one people follow.
        self.assertEqual(services.editions_today(document), (first, second))
        self.assertEqual(services.display_state(document), ("active", "Đang hiệu lực"))
        self.assertEqual(services.editions_today(document, later), (second, None))
        # Thu hồi applies at once: no later date, nor a date before lần 01 applied.
        with self.assertRaisesMessage(ValidationError, "không được sau hôm nay"):
            services.retire(
                document.pk, self.admin, retired_on=today + timedelta(days=1), reason="x"
            )
        with self.assertRaisesMessage(ValidationError, "không được trước ngày hiệu lực (04/11/2026)"):
            services.retire(
                document.pk, self.admin, retired_on=EFFECTIVE - timedelta(days=1), reason="x"
            )
        services.retire(document.pk, self.admin, retired_on=today, reason="Thay bằng quy trình khác")
        document.refresh_from_db()
        self.assertEqual(services.editions_today(document), (None, None))
        self.assertEqual(services.display_state(document)[0], "retired")

    def test_a_first_edition_issued_for_a_later_date_is_upcoming(self):
        document = services.create_document(
            self.admin, doc_type="QD", department_id=self.riskc.pk, title="Quy định mới"
        )
        complete(document)
        pass_review(document, self.admin)
        today = timezone.localdate()
        edition = services.issue(
            document.pk, self.admin, issue_date=today, effective_date=today + timedelta(days=5)
        )
        document.refresh_from_db()
        self.assertEqual(services.editions_today(document), (None, edition))
        self.assertEqual(services.display_state(document), ("upcoming", "Sắp hiệu lực"))
        with self.assertRaisesMessage(ValidationError, "không được trước ngày ban hành"):
            services.retire(
                document.pk, self.admin, retired_on=today - timedelta(days=1), reason="x"
            )

    def test_issue_dates_follow_the_signed_paper_and_earlier_editions(self):
        document = issued(self.admin, self.riskc)  # lần 01: ban hành 02/11/2026
        self.revise_and_approve(document)
        today = timezone.localdate()
        with self.assertRaisesMessage(ValidationError, "Ngày ban hành không được sau hôm nay"):
            services.issue(
                document.pk, self.admin,
                issue_date=today + timedelta(days=1), effective_date=today + timedelta(days=2),
            )
        with self.assertRaisesMessage(
            ValidationError, "không được trước ngày ban hành của lần 01 (02/11/2026)"
        ):
            services.issue(
                document.pk, self.admin,
                issue_date=ISSUE - timedelta(days=1), effective_date=EFFECTIVE,
            )
        self.assertEqual(open_edition(document).status, "approved")
        services.issue(document.pk, self.admin, issue_date=ISSUE, effective_date=EFFECTIVE)
        document.refresh_from_db()
        self.assertEqual(document.current_edition.number, 2)

    def test_a_save_from_a_page_opened_before_the_last_save_is_refused(self):
        document = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình C"
        )
        edition = open_edition(document)
        opened = edition.updated_at.isoformat()
        fields = {
            "title": "Quy trình C",
            "content": edition.content,
            "change_pages": "",
            "change_summary": "",
        }
        services.save_draft(document.pk, self.author, revision=opened, **fields)
        with self.assertRaisesMessage(ValidationError, "vừa được người khác lưu"):
            services.save_draft(
                document.pk, self.author, revision=opened, **{**fields, "title": "Cũ"}
            )
        self.assertEqual(open_edition(document).title, "Quy trình C")
        fresh = open_edition(document).updated_at.isoformat()
        services.save_draft(document.pk, self.author, revision=fresh, **{**fields, "title": "Mới"})
        self.assertEqual(open_edition(document).title, "Mới")

    def test_cancel_rights_match_what_the_detail_page_offers(self):
        document = services.create_document(
            self.author, doc_type="SOP", department_id=self.riskc.pk, title="Quy trình D"
        )
        complete(document)
        pass_review(document, self.author)
        services.reopen(document.pk, self.admin, "Sai tên biểu mẫu")
        document.refresh_from_db()
        self.assertTrue(document.code)  # the code stays after "Trả về dự thảo"
        with self.assertRaisesMessage(PermissionDenied, "đã được cấp mã"):
            services.cancel(document.pk, self.author, "Không dùng")
        services.cancel(document.pk, self.admin, "Không dùng")
        document.refresh_from_db()
        self.assertEqual(document.state, "cancelled")


class MemberTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = admin()
        cls.riskc = department()
        cls.manager = user("qt-manager")
        member(cls.manager, Member.MANAGER)
        cls.staff = user("qt-staff")

    def test_only_admin_appoints_managers_and_approvers(self):
        with self.assertRaises(PermissionDenied):
            services.save_member(self.manager, self.staff, role=Member.MANAGER, department_ids=[])
        row = services.save_member(
            self.manager, self.staff, role=Member.AUTHOR, department_ids=[self.riskc.pk]
        )
        self.assertTrue(access.can_author(self.staff))
        with self.assertRaises(PermissionDenied):
            services.save_member(
                self.manager, self.staff, role=Member.AUTHOR, department_ids=[self.riskc.pk],
                existing=row, can_approve=True,
            )
        with self.assertRaises(PermissionDenied):
            services.remove_member(self.manager, Member.objects.get(user=self.manager))
        services.save_member(
            self.admin, self.staff, role=Member.MANAGER, department_ids=[], existing=row,
            can_approve=True,
        )
        self.assertTrue(access.is_manager(self.staff))
        self.assertTrue(access.can_approve(self.staff))
        self.assertFalse(access.can_approve(self.manager))

    def test_author_needs_a_department_and_admin_needs_no_row(self):
        with self.assertRaisesMessage(ValidationError, "ít nhất một phòng ban"):
            services.save_member(self.admin, self.staff, role=Member.AUTHOR, department_ids=[])
        with self.assertRaisesMessage(ValidationError, "Admin"):
            services.save_member(self.admin, admin("qt-admin-2"), role=Member.VIEWER, department_ids=[])
        self.assertFalse(access.can_use(self.staff))
        self.assertTrue(access.can_use(self.admin))
        self.assertTrue(access.can_approve(self.admin))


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

    def test_parse_reads_rows_in_order_and_chosen_lists(self):
        post = QueryDict(mutable=True)
        post.setlist("steps__name", ["B1", "", "B3"])
        post.setlist("steps__owner", ["Kho vận\nTrưởng kho", "", "N/A\nKế toán"])
        post.setlist("steps__description", ["x", "", "z"])
        post.setlist("steps__forms", ["BM05", "", "N/A"])
        post.setlist("forms__no", ["", "4", "4"])
        post.setlist("forms__name", ["Mới", "Cũ", "Trùng"])
        post.setlist("audience__names", ["Kho vận", "Phòng lạ"])
        post["distribution__online__all"] = "1"
        post.setlist("distribution__online__names", ["Kho vận"])
        post.setlist("distribution__master__names", ["Kho vận", "Kế toán"])
        post.setlist("related_docs", ["QĐ-RISKC-001\nHD-LA-001"])
        content, errors = parse(
            post, "SOP", issued_max=2, departments=["Kho vận", "Kế toán"],
            documents=["QĐ-RISKC-001"],
        )
        self.assertEqual([s["name"] for s in content["steps"]], ["B1", "B3"])
        self.assertEqual(content["steps"][0]["owner"], ["Kho vận", "Trưởng kho"])
        self.assertEqual(content["steps"][1]["owner"], ["Kế toán"])  # N/A is alone or nothing
        self.assertEqual([f["no"] for f in content["forms"]], [5, 4, 6])
        self.assertEqual(content["steps"][0]["forms"], ["BM05"])
        self.assertEqual(content["audience"]["names"], ["Kho vận"])
        self.assertEqual(content["distribution"]["online"], {"names": [], "all": True, "note": ""})
        self.assertEqual(content["distribution"]["master"]["names"], ["Kho vận"])  # one keeper
        self.assertEqual(content["related_docs"], ["QĐ-RISKC-001"])
        self.assertTrue(any("Phòng lạ" in e for e in errors))
        self.assertTrue(any("Tài liệu áp dụng cùng" in e for e in errors))

    def test_parse_refuses_forms_not_in_section_7_and_unknown_storage(self):
        post = QueryDict(mutable=True)
        post.setlist("steps__name", ["B1"])
        post.setlist("steps__forms", ["BM09"])
        post.setlist("forms__no", ["1"])
        post.setlist("forms__name", ["Phiếu"])
        post.setlist("forms__storage", ["Giấy dán tường"])
        post.setlist("forms__unit", ["Kho vận"])
        content, errors = parse(post, "SOP", departments=["Kho vận"])
        self.assertEqual(content["steps"][0]["forms"], [])
        self.assertEqual(content["forms"][0]["storage"], "")
        self.assertTrue(any("mục 7" in e for e in errors))
        self.assertTrue(any("Hình thức lưu trữ" in e for e in errors))
        kept, errors = parse(post, "SOP", departments=["Kho vận"], keep={
            "steps": [{"forms": ["BM09"]}],
            "forms": [{"no": 1, "storage": "Giấy dán tường", "unit": "Kho vận"}],
        })
        self.assertEqual((kept["steps"][0]["forms"], errors), (["BM09"], []))

    def test_parse_keeps_renamed_departments_already_saved(self):
        post = QueryDict(mutable=True)
        post.setlist("applies_to__names", ["Phòng cũ"])
        post["master_unit"] = "Phòng cũ"
        content, errors = parse(
            post, "QD", departments=["Kho vận"],
            keep={"applies_to": {"names": ["Phòng cũ"]}, "master_unit": "Phòng cũ"},
        )
        self.assertEqual((content["applies_to"]["names"], content["master_unit"]), (["Phòng cũ"], "Phòng cũ"))
        self.assertEqual(errors, [])
        content, errors = parse(post, "QD", departments=["Kho vận"])
        self.assertEqual(content["master_unit"], "")
        self.assertEqual(len(errors), 2)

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
                {"no": 2, "name": "Biên bản", "storage": "File cứng", "unit": "Kho"},
            ],
            steps=[
                {"name": "Lập", "owner": ["NV"], "description": "x", "forms": ["BM01", "BM07"]}
            ],
        )
        found = checks(edition)
        texts = " | ".join(text for _, text in found)
        self.assertIn("BM02 ở mục 7 chưa được chọn", texts)
        self.assertIn("BM01: chọn Hình thức lưu trữ", texts)
        self.assertIn("Mã tài liệu được cấp tự động khi người Phê duyệt duyệt", texts)
        self.assertEqual(
            blocking(found),
            ["Mục 5.2 chọn BM07 nhưng mục 7 không có biểu mẫu này (đã xóa hoặc đổi). "
             "Chọn lại biểu mẫu ở bước đó."],
        )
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


class ChangeTests(TestCase):
    """"Thay đổi": what the people who check a document see as changed."""

    def version(self, **content):
        base = {
            "title": "Quy trình nhập kho",
            "change_pages": "",
            "change_summary": "",
            "signers": [["author", "An", "Chuyên viên"], ["reviewer", "Bình", "Trưởng kho"],
                        ["approver", "Giám Đốc", ""]],
            "content": {"purpose": "Kiểm tra hàng khi nhập kho", "steps": [], "forms": []},
        }
        base["content"] = {**base["content"], **content}
        return base

    def step(self, name, **extra):
        return {"name": name, "owner": ["Kho vận"], "time": "", "description": "",
                "forms": [], "tools": "", "receiver": [], **extra}

    def test_nothing_changed_gives_nothing(self):
        same = self.version(purpose="Kiểm tra   hàng khi\nnhập kho")  # spaces only
        self.assertEqual(changes.compare(self.version(), same, "SOP"), [])

    def test_words_rows_and_signers_are_reported(self):
        old = self.version(steps=[self.step("Lập phiếu", time="1 ngày"), self.step("Duyệt")])
        new = self.version(
            purpose="Kiểm tra số lượng hàng khi nhập kho",
            steps=[self.step("Lập phiếu", time="2 ngày"), self.step("Kiểm tra"), self.step("Duyệt")],
        )
        new["signers"][1] = ["reviewer", "Cường", "Trưởng kho"]
        found = changes.compare(old, new, "SOP")
        self.assertEqual(
            [s["label"] for s in found], ["Người ký", "1. Mục đích", "5.2. Các bước thực hiện"]
        )
        signers, purpose, steps = (s["items"] for s in found)
        self.assertEqual(signers[0]["what"], "Kiểm soát")
        self.assertIn("<del>Bình – Trưởng kho</del>", signers[0]["html"])
        self.assertIn("<ins>Cường – Trưởng kho</ins>", signers[0]["html"])
        self.assertEqual(str(purpose[0]["html"]), "Kiểm tra<ins> số lượng</ins> hàng khi nhập kho")
        self.assertEqual(
            [i["what"] for i in steps],
            ["Bước 1 “Lập phiếu” – Thời gian", "Thêm bước 2 “Kiểm tra”"],
        )
        self.assertEqual(changes.count(found), 4)
        removed = changes.compare(new, old, "SOP")[-1]["items"]
        self.assertIn("Bỏ bước 2 “Kiểm tra”", [i["what"] for i in removed])

    def test_typed_text_is_escaped(self):
        found = changes.compare(
            self.version(purpose="<b>cũ</b>"), self.version(purpose="<script>x</script>"), "SOP"
        )
        html = str(found[0]["items"][0]["html"])
        self.assertNotIn("<script>", html)
        self.assertNotIn("<b>", html)
        self.assertEqual(html, "&lt;<del>b&gt;cũ&lt;/b</del><ins>script&gt;x&lt;/script</ins>&gt;")

    def test_long_unchanged_text_is_shortened(self):
        text = " ".join(f"từ{i}" for i in range(300))
        html = str(changes.words(text, text.replace("từ150", "TỪ150")))
        self.assertIn('<span class="pt-gap">…</span>', html)
        self.assertNotIn("từ10 ", html)
        self.assertIn("<del>từ150</del><ins>TỪ150</ins>", html)

    def test_a_rewritten_phrase_reads_as_one_change(self):
        # Spaces in common are no match: not "Ban Bổ hành sung và nguyên…".
        self.assertEqual(
            str(changes.words("Ban hành và áp dụng lần đầu.", "Bổ sung nguyên tắc 4 về biểu mẫu.")),
            "<del>Ban hành và áp dụng lần đầu</del><ins>Bổ sung nguyên tắc 4 về biểu mẫu</ins>.",
        )
        self.assertEqual(
            str(changes.words("Cuối mỗi tháng", "Ngày làm việc cuối cùng của tháng")),
            "<del>Cuối mỗi</del><ins>Ngày làm việc cuối cùng của</ins> tháng",
        )
        # A word in common still separates two changes.
        self.assertEqual(str(changes.words("A B C", "X B Y")), "<del>A</del><ins>X</ins> B <del>C</del><ins>Y</ins>")

    def test_what_reads_the_same_on_paper_is_no_change(self):
        # "Tài liệu áp dụng cùng": typed "N/A" (v135-thu) and nothing chosen
        # both print "N/A".
        old = self.version(related_docs="N/A", sections=[], applies_to="")
        new = self.version(related_docs=[], sections=[], applies_to="")
        self.assertEqual(changes.compare(old, new, "QD"), [])
        # A text field: "N/A" typed or left empty (printed "N/A").
        self.assertEqual(
            changes.compare(self.version(notes="n/a "), self.version(notes=""), "SOP"), []
        )
        new = self.version(related_docs=["SOP-KHO-001"], sections=[], applies_to="")
        found = changes.compare(old, new, "QD")
        self.assertEqual([s["label"] for s in found], ["Tài liệu áp dụng cùng"])
        self.assertEqual(str(found[0]["items"][0]["html"]), "<ins>SOP-KHO-001</ins>")

    def test_change_control_can_be_left_out(self):
        old = self.version()
        new = {**self.version(), "change_pages": "2", "change_summary": "Sửa mục 2"}
        self.assertEqual(
            [s["label"] for s in changes.compare(old, new, "SOP")], ["Kiểm soát sửa đổi"]
        )
        self.assertEqual(changes.compare(old, new, "SOP", change_control=False), [])

    def test_punctuation_is_compared_apart_from_words(self):
        self.assertEqual(
            str(changes.words("Khớp với thực tế.", "Khớp với thực tế, phát hiện sớm.")),
            "Khớp với thực tế<ins>, phát hiện sớm</ins>.",
        )
        # Text typed with separate accent marks stays whole words.
        import unicodedata

        old = unicodedata.normalize("NFD", "Kiểm kê cuối tháng")
        new = unicodedata.normalize("NFD", "Kiểm kê ngày cuối tháng")
        self.assertEqual(
            str(changes.words(old, new)),
            unicodedata.normalize("NFD", "Kiểm kê <ins>ngày </ins>cuối tháng"),
        )

    def test_text_documents_compare_sections(self):
        old = {"title": "Quy định", "signers": [], "content": {
            "sections": [{"heading": "Mục đích", "body": "Thống nhất cách đặt mã"}],
            "applies_to": {"names": [], "all": True, "note": ""}, "master_unit": "Kiểm soát nội bộ",
        }}
        new = {"title": "Quy định", "signers": [], "content": {
            "sections": [{"heading": "Mục đích", "body": "Thống nhất cách đặt mã tài liệu"}],
            "applies_to": {"names": ["Kho vận"], "all": False, "note": ""},
            "master_unit": "Kiểm soát nội bộ",
        }}
        found = changes.compare(old, new, "QD")
        self.assertEqual([s["label"] for s in found], ["Áp dụng cho", "Nội dung"])
        self.assertEqual(found[1]["items"][0]["what"], "Mục 1 “Mục đích” – Nội dung")

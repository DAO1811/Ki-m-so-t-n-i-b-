"""v135-thu -> v135-thu2 (migrations 0002 schema, 0003 data): editions that waited "Chờ trình ký"
go back to draft, names typed on the signature table are kept as signer rows,
and nothing else changes."""

from django.contrib.auth import get_user_model
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from workflows.models import Document, Edition, Signer

BEFORE = [("workflows", "0001_initial")]


class UpgradeTests(TransactionTestCase):
    def test_review_editions_return_to_draft_and_typed_names_are_kept(self):
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate(BEFORE)
            old = MigrationExecutor(connection).loader.project_state(BEFORE).apps
            Department = old.get_model("workflows", "Department")
            OldDocument = old.get_model("workflows", "Document")
            OldEdition = old.get_model("workflows", "Edition")
            account = get_user_model().objects.create_user(
                "qt-legacy", password="x", first_name="Người", last_name="Tạo"
            )
            password = account.password
            dept = Department.objects.create(code="RISKC", name="Kiểm soát nội bộ")

            def document(title, state, code=None, number=None):
                return OldDocument.objects.create(
                    doc_type="SOP", department=dept, title=title, state=state,
                    code=code, number=number, created_by_id=account.pk,
                )

            waiting = document("Quy trình chờ ký", "review", "SOP-RISKC-001", 1)
            typed = {
                "purpose": "Mục đích",
                "author": {"name": "Đinh Văn Soạn", "title": "Chuyên viên KSNB"},
                "reviewers": [
                    {"name": "Nguyễn Văn Soát", "title": "Chuyên viên Pháp chế"},
                    {"name": " ", "title": ""},
                ],
                "approver": {"name": "Tô Văn Duyệt", "title": "Giám đốc"},
                "distribution": {"master": "Kiểm soát nội bộ", "online": "Team Livestream"},
            }
            OldEdition.objects.create(
                document=waiting, number=1, status="review", title=waiting.title,
                content=typed, created_by_id=account.pk, submitted_at=timezone.now(),
            )
            blank = document("Quy trình chưa ghi tên", "draft")
            OldEdition.objects.create(
                document=blank, number=1, status="draft", title=blank.title,
                content={"purpose": ""}, created_by_id=account.pk,
            )
            active = document("Quy trình đang dùng", "active", "SOP-RISKC-002", 2)
            issued_at = timezone.now()
            current = OldEdition.objects.create(
                document=active, number=1, status="issued", title=active.title,
                content={"author": {"name": "Người Cũ", "title": "Trưởng phòng"}},
                created_by_id=account.pk, issued_at=issued_at,
            )
            OldDocument.objects.filter(pk=active.pk).update(current_edition=current)

            MigrationExecutor(connection).migrate(latest)

            edition = Edition.objects.get(document_id=waiting.pk)
            self.assertEqual(
                (edition.status, Document.objects.get(pk=waiting.pk).state), ("draft", "draft")
            )
            self.assertIn("Kiểm soát → Phê duyệt", edition.return_note)
            self.assertEqual(Document.objects.get(pk=waiting.pk).code, "SOP-RISKC-001")
            self.assertEqual(
                list(edition.signers.values_list("role", "user", "name", "title", "decision")),
                [
                    ("author", None, "Đinh Văn Soạn", "Chuyên viên KSNB", "pending"),
                    ("reviewer", None, "Nguyễn Văn Soát", "Chuyên viên Pháp chế", "pending"),
                    ("approver", None, "Tô Văn Duyệt", "Giám đốc", "pending"),
                ],
            )
            self.assertNotIn("author", edition.content)
            self.assertNotIn("reviewers", edition.content)
            self.assertEqual(edition.content["purpose"], "Mục đích")
            self.assertEqual(edition.content["distribution"]["online"], "Team Livestream")

            draft = Edition.objects.get(document_id=blank.pk)
            self.assertEqual(
                list(draft.signers.values_list("role", "user", "name")),
                [("author", account.pk, "Người Tạo")],  # its creator, as a new draft has
            )
            old_signer = Signer.objects.get(edition_id=current.pk)
            self.assertEqual(
                (old_signer.name, old_signer.decision, old_signer.decided_at),
                ("Người Cũ", "accepted", issued_at),
            )
            self.assertEqual(Document.objects.get(pk=active.pk).state, "active")
            self.assertEqual(get_user_model().objects.get(pk=account.pk).password, password)
        finally:
            restore = MigrationExecutor(connection)
            restore.migrate(restore.loader.graph.leaf_nodes())

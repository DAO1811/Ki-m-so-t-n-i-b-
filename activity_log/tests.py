"""Nhật ký hoạt động (owner request 02/12/2026)."""

from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection, transaction
from django.test import Client, TestCase
from django.urls import reverse

from inventory.models import Document, Line, Product, Warehouse
from inventory.test_support import grant_functions

from .models import Activity

PASSWORD = "Mat-khau-Rat-Rieng-2026"


def texts(row):
    return " ".join(
        str(getattr(row, field.name) or "")
        for field in Activity._meta.fields
        if field.get_internal_type() == "CharField"
    )


class ActivityLogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("chu_log", "a@example.test", PASSWORD)
        cls.staff = User.objects.create_user(
            "nv_log", password=PASSWORD, first_name="Lan", last_name="Nguyễn"
        )
        grant_functions(cls.staff, {"warehouses_view", "dashboard_view"})
        cls.warehouse = Warehouse.objects.create(code="LOG-A", name="Kho nhật ký")
        cls.product = Product.objects.create(sku="LOG-1", name="Hàng nhật ký")

    def new_rows(self, before):
        return list(Activity.objects.filter(id__gt=before).order_by("id"))

    def last_id(self):
        row = Activity.objects.order_by("-id").first()
        return row.id if row else 0

    def test_sign_in_sign_out_and_failed_sign_in_never_store_secrets(self):
        login = reverse("login")
        self.client.post(login, {"username": "nv_log", "password": "sai-mat-khau"})
        # A password typed into the user name box must not be kept.
        self.client.post(login, {"username": PASSWORD, "password": "x"})
        self.client.post(login, {"username": "nv_log", "password": PASSWORD})
        self.client.post(reverse("logout"))
        rows = Activity.objects.order_by("id")
        self.assertEqual(
            [r.action for r in rows],
            ["login_failed", "login_failed", "login", "logout"],
        )
        wrong, typo, signed_in, signed_out = rows
        self.assertEqual((wrong.user, wrong.username), (self.staff, "nv_log"))
        self.assertEqual(wrong.result, "failed")
        self.assertIsNone(typo.user)
        self.assertEqual(typo.username, "")
        self.assertEqual(typo.note, "Tên đăng nhập không có trong phần mềm")
        self.assertEqual(signed_in.label, "Đăng nhập bằng mật khẩu")
        self.assertEqual(signed_in.full_name, "Lan Nguyễn")
        self.assertEqual(signed_out.label, "Đăng xuất")
        for row in rows:
            self.assertNotIn(PASSWORD, texts(row))
            self.assertNotIn("sai-mat-khau", texts(row))
            self.assertEqual(row.category, "auth")

    def test_change_is_recorded_with_result_message_and_record_link(self):
        self.client.force_login(self.admin)
        before = self.last_id()
        response = self.client.post(
            reverse("warehouse_new"), {"code": "LOG-B", "name": "Kho mới"}
        )
        self.assertEqual(response.status_code, 302)
        created = Warehouse.objects.get(code="LOG-B")
        self.client.post(
            reverse("warehouse_edit", args=[created.pk]),
            {"code": "LOG-B", "name": "Kho mới đổi tên"},
        )
        add, edit = self.new_rows(before)
        self.assertEqual(
            (add.label, add.category, add.result), ("Thêm kho", "catalog", "ok")
        )
        self.assertEqual(add.user, self.admin)
        self.assertIn("Đã lưu thông tin kho", add.note)
        self.assertEqual(add.status, 302)
        self.assertEqual(edit.label, "Sửa kho / phân công")
        self.assertEqual(edit.target, "LOG-B · Kho mới")  # as it was before saving
        self.assertEqual(
            (edit.object_type, edit.object_id), ("warehouse", str(created.pk))
        )
        page = self.client.get(reverse("activity_log"))
        self.assertContains(page, reverse("warehouse_edit", args=[created.pk]))

    def test_refused_and_unsaved_actions_are_marked(self):
        self.client.force_login(self.staff)
        before = self.last_id()
        refused = self.client.post(
            reverse("warehouse_new"), {"code": "LOG-X", "name": "Không có quyền"}
        )
        self.assertEqual(refused.status_code, 403)
        self.client.force_login(self.admin)
        self.client.post(reverse("warehouse_new"), {"code": "", "name": ""})
        rows = [r for r in self.new_rows(before) if r.action != "login"]
        self.assertEqual(
            [(r.username, r.result) for r in rows],
            [("nv_log", "denied"), ("chu_log", "invalid")],
        )
        self.assertFalse(Warehouse.objects.filter(code="LOG-X").exists())

    def test_document_decisions_name_the_document(self):
        doc = Document.objects.create(
            kind="IN",
            created_by=self.staff,
            destination=self.warehouse,
            note="Phiếu thử",
        )
        Line.objects.create(
            document=doc, product=self.product, quantity=1, unit_price=10
        )
        self.client.force_login(self.admin)
        before = self.last_id()
        self.client.post(
            reverse("document_close", args=[doc.pk, "reject"]),
            {"reason": "Thiếu chứng từ"},
        )
        (row,) = self.new_rows(before)
        self.assertEqual(row.label, "Yêu cầu sửa phiếu")
        self.assertEqual(row.target, str(doc))
        self.assertEqual(row.category, "inventory")
        self.assertEqual((row.object_type, row.object_id), ("document", str(doc.pk)))

    def test_views_locks_chat_and_csrf_failures_are_not_recorded(self):
        self.client.force_login(self.admin)
        before = self.last_id()
        self.client.get(reverse("dashboard"))
        self.client.get(reverse("warehouse_list"))
        self.client.post(reverse("warehouse_scope"), {"warehouse": ""})
        self.client.post(reverse("app_unlock_ping"))
        self.client.post("/face/api/challenge/", {}, content_type="application/json")
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.admin)
        after_login = self.last_id()
        refused = strict.post(reverse("warehouse_new"), {"code": "LOG-C", "name": "C"})
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(
            [r.action for r in self.new_rows(before) if r.id <= after_login], ["login"]
        )
        self.assertEqual(self.new_rows(after_login), [])

    def test_downloads_are_recorded_with_file_name(self):
        self.client.force_login(self.admin)
        before = self.last_id()
        response = self.client.get(reverse("documents"), {"export": "1"})
        self.assertEqual(response.status_code, 200)
        (row,) = self.new_rows(before)
        self.assertEqual((row.label, row.category), ("Xuất danh sách phiếu", "data"))
        self.assertEqual(row.note, "Tệp: chung-tu-kho.csv")

    def test_a_logging_failure_never_breaks_the_action(self):
        self.client.force_login(self.admin)
        with patch.object(Activity.objects, "create", side_effect=RuntimeError("db")):
            response = self.client.post(
                reverse("warehouse_new"), {"code": "LOG-D", "name": "Vẫn lưu"}
            )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Warehouse.objects.filter(code="LOG-D").exists())

    def test_rows_cannot_be_changed_or_deleted(self):
        self.client.force_login(self.staff)
        row = Activity.objects.get(action="login")
        row.note = "sửa"
        with self.assertRaises(PermissionError):
            row.save()
        with self.assertRaises(PermissionError):
            row.delete()
        with self.assertRaises(PermissionError):
            Activity.objects.filter(pk=row.pk).update(note="sửa")
        with self.assertRaises(PermissionError):
            Activity.objects.all().delete()

    @skipUnless(connection.vendor == "postgresql", "database trigger")
    def test_database_refuses_raw_updates_and_deletes(self):
        self.client.force_login(self.staff)
        row = Activity.objects.get(action="login")
        for sql in (
            "UPDATE activity_log_activity SET note = 'x' WHERE id = %s",
            "DELETE FROM activity_log_activity WHERE id = %s",
        ):
            with self.subTest(sql=sql), self.assertRaises(DatabaseError):
                with transaction.atomic(), connection.cursor() as cursor:
                    cursor.execute(sql, [row.pk])
        self.assertTrue(Activity.objects.filter(pk=row.pk, note="").exists())

    def test_deleting_an_account_keeps_its_history(self):
        self.client.force_login(self.staff)
        self.client.logout()
        self.staff.delete()
        rows = Activity.objects.filter(username="nv_log")
        self.assertEqual(rows.count(), 2)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("activity_log")), "nv_log")

    def test_only_admin_reads_filters_and_exports_the_log(self):
        url = reverse("activity_log")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(reverse("dashboard")), url)
        self.client.post(reverse("login"), {"username": "nv_log", "password": "sai"})
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("dashboard")), url)
        page = self.client.get(url, {"user": self.staff.pk})
        self.assertContains(page, "Nhật ký hoạt động")
        self.assertEqual({r.username for r in page.context["page_obj"]}, {"nv_log"})
        failed = self.client.get(url, {"result": "failed"})
        self.assertEqual(
            [r.action for r in failed.context["page_obj"]], ["login_failed"]
        )
        self.assertEqual(failed.context["summary"]["failed_logins"], 1)
        found = self.client.get(url, {"q": "Đăng nhập sai"})
        self.assertEqual(len(found.context["page_obj"]), 1)
        before = self.last_id()
        export = self.client.get(url, {"export": "1"})
        self.assertIn("attachment", export["Content-Disposition"])
        self.assertIn("Đăng nhập sai", export.content.decode("utf-8-sig"))
        (row,) = self.new_rows(before)
        self.assertEqual(row.label, "Xuất nhật ký hoạt động")
        self.assertEqual(self.client.get(url, {"from": "x"}).status_code, 200)

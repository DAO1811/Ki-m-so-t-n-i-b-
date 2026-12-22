"""The module must not change anything outside itself (AGENTS.md, 03/11/2026)."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from activity_log.catalog import category
from inventory.permission_middleware import FunctionAccessMiddleware
from inventory.test_support import grant_functions
from workflows import access, services
from workflows.models import Department, Document, Edition, Member

from .support import admin, member, user


class IsolationTests(TestCase):
    def test_no_django_permissions_or_groups_are_added(self):
        self.assertFalse(Permission.objects.filter(content_type__app_label="workflows").exists())
        self.assertEqual(Permission.objects.filter(codename="add_document").count(), 1)

    def test_warehouse_rights_grant_nothing_here_and_module_roles_nothing_there(self):
        clerk = user("qt-clerk")
        grant_functions(clerk, ["products_view", "documents_view", "team_view"])
        self.assertFalse(access.can_use(clerk))
        self.client.force_login(clerk)
        response = self.client.get(reverse("products"))
        keys = [m["key"] for m in response.context["navigation_modules"]]
        self.assertNotIn("processes", keys)
        self.assertNotIn("human_resources", keys)
        writer = user("qt-writer")
        self.client.force_login(writer)
        names = ("products", "documents", "team", "deviation_list", "chat_home", "human_resources")
        before = {name: self.client.get(reverse(name)).status_code for name in names}
        self.assertEqual(self.client.get(reverse("processes")).status_code, 403)
        member(writer, Member.MANAGER)
        after = {name: self.client.get(reverse(name)).status_code for name in names}
        self.assertEqual(before, after)
        self.assertEqual(self.client.get(reverse("processes")).status_code, 200)

    def test_human_resources_stays_an_admin_only_placeholder(self):
        writer = user("qt-writer")
        member(writer, Member.MANAGER)
        self.client.force_login(writer)
        self.assertEqual(self.client.get(reverse("human_resources")).status_code, 403)
        self.client.force_login(admin())
        response = self.client.get(reverse("human_resources"))
        self.assertContains(response, "Chưa triển khai")

    def test_middleware_refuses_unknown_and_read_only_routes(self):
        from workflows.access import route_allowed

        writer = user("qt-writer")
        member(writer, Member.MANAGER)
        self.assertFalse(route_allowed(writer, "process_unknown", "GET"))
        self.assertFalse(route_allowed(writer, "processes", "POST"))
        self.assertTrue(route_allowed(writer, "process_issue", "POST"))
        writer.is_active = False
        self.assertFalse(route_allowed(writer, "processes", "GET"))
        self.assertTrue(FunctionAccessMiddleware)

    def test_activity_category_is_the_module_s_own(self):
        self.assertEqual(category("process_issue"), "process")
        self.assertEqual(category("deviation_new"), "deviation")
        self.assertEqual(category("rental_booking_new"), "rental")

    @override_settings(APP_ENVIRONMENT="production")
    def test_demo_data_never_loads_outside_the_test_copy(self):
        admin()
        call_command("seed_process_demo", "--auto", verbosity=0)
        self.assertFalse(Department.objects.exists())

    @override_settings(APP_ENVIRONMENT="staging")
    def test_demo_data_loads_once_on_staging(self):
        call_command("seed_staging", stdout=StringIO())  # thu_admin, thu_nguoilap…
        call_command("seed_process_demo", "--auto", stdout=StringIO())
        output = StringIO()
        call_command("seed_process_demo", "--auto", stdout=output)
        self.assertIn("đã đủ, không thay đổi", output.getvalue())
        self.assertEqual(Department.objects.count(), 3)
        self.assertEqual(
            sorted(Document.objects.values_list("code", flat=True).exclude(code=None)),
            ["HD-RISKC-001", "QĐ-RISKC-001", "SOP-KHO-001"],
        )
        director = get_user_model().objects.get(username="thu_giamdoc")
        self.assertTrue(access.can_approve(director))
        waiting = Document.objects.get(title="Quy trình xuất kho hàng hóa")
        self.assertIsNone(waiting.code)
        self.assertEqual(waiting.editions.get().status, Edition.REVIEW)
        checker = get_user_model().objects.get(username="thu_nguoiduyet")
        self.assertEqual(services.pending_decisions(checker).count(), 2)
        again = Document.objects.get(title="Quy trình kiểm kê kho định kỳ")
        edition = again.editions.get()
        self.assertEqual((edition.status, edition.round, again.code), (Edition.REVIEW, 2, None))
        sent = edition.events.filter(action="submitted").order_by("pk")
        self.assertEqual([len(e.snapshot["content"]["steps"]) for e in sent], [3, 4])
        self.assertTrue(edition.events.filter(action="returned").exists())

    @override_settings(APP_ENVIRONMENT="staging")
    def test_demo_data_is_topped_up_on_a_test_copy_seeded_before(self):
        call_command("seed_staging", stdout=StringIO())
        call_command("seed_process_demo", "--auto", stdout=StringIO())
        Document.objects.filter(title="Quy trình xuất kho hàng hóa").delete()
        Member.objects.filter(user__username="thu_giamdoc").delete()
        output = StringIO()
        call_command("seed_process_demo", "--auto", stdout=output)
        self.assertIn("thành viên Phê duyệt", output.getvalue())
        self.assertIn("chờ Kiểm soát", output.getvalue())
        self.assertEqual(Document.objects.filter(title="Quy trình xuất kho hàng hóa").count(), 1)
        Document.objects.filter(title="Quy trình kiểm kê kho định kỳ").delete()
        output = StringIO()
        call_command("seed_process_demo", "--auto", stdout=output)
        self.assertIn("đã sửa theo ý kiến Kiểm soát", output.getvalue())

    @override_settings(APP_ENVIRONMENT="staging")
    def test_demo_data_without_the_test_accounts_does_not_fail(self):
        admin()
        call_command("seed_process_demo", stdout=StringIO())
        self.assertEqual(Department.objects.count(), 3)
        self.assertEqual(
            Document.objects.get(title="Quy trình nhập kho hàng hóa").state, Document.DRAFT
        )

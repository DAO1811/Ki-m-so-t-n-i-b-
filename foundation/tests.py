from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from inventory.test_support import grant_functions

from . import modules
from .middleware import FunctionAccessMiddleware
from .navigation import build_modules
from .permissions import access_context


class RegistryTests(TestCase):
    def test_every_company_module_registers_itself_in_menu_order(self):
        keys = [module.key for module in modules.registered()]
        self.assertEqual(
            keys,
            [
                "warehouse",
                "deviations",
                "chat",
                "rental",
                "processes",
                "human_resources",
                "administration",
                "system_storage",
                "assistant",
            ],
        )

    def test_a_key_cannot_be_taken_by_a_different_module(self):
        clash = modules.Module(key="warehouse", label="Khác", icon="box", order=1)
        with self.assertRaises(ValueError):
            modules.register(clash)

    def test_views_are_routed_to_the_module_that_owns_them(self):
        owner = modules.module_for_view
        self.assertEqual(owner("inventory.views.stock").key, "warehouse")
        self.assertEqual(owner("chat.views").key, "chat")
        self.assertEqual(owner("deviations.views").key, "deviations")
        self.assertEqual(owner("core.views").key, "administration")
        self.assertEqual(owner("system_storage.drive_views").key, "system_storage")
        self.assertIsNone(owner("rental.views"))  # rental checks its own rights
        self.assertIsNone(owner("passkeys.views"))

    def test_page_titles_come_from_each_module(self):
        labels = modules.page_labels()
        self.assertEqual(labels["stock"], "Tồn kho")
        self.assertEqual(labels["chat_room"], "Cuộc trò chuyện")
        self.assertEqual(labels["deviations"], "Xử lý sai lệch")
        self.assertEqual(labels["rental_bookings"], "Đơn thuê")
        self.assertEqual(labels["team"], "Nhân viên & phân quyền")


@override_settings(APP_LOCK_ENABLED=False, FACE_LOGIN_ENABLED=False)
class MenuAndGuardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser("foundation-admin")
        self.staff = User.objects.create_user("foundation-staff")
        grant_functions(self.staff, ["chat_use"])
        self.factory = RequestFactory()

    def menu_for(self, user, route="dashboard"):
        request = self.factory.get("/")
        request.user = user
        return build_modules(request, route, access_context(user))

    def test_placeholder_modules_are_shown_to_admins_only(self):
        admin_keys = [m["key"] for m in self.menu_for(self.admin)]
        staff_keys = [m["key"] for m in self.menu_for(self.staff)]
        self.assertIn("processes", admin_keys)
        self.assertNotIn("processes", staff_keys)
        self.assertIn("chat", staff_keys)
        self.assertNotIn("warehouse", staff_keys)  # no warehouse rights granted

    def test_warehouse_is_the_default_active_module(self):
        menu = self.menu_for(self.admin, route="unknown_route")
        self.assertEqual(next(m for m in menu if m["active"])["key"], "warehouse")

    def test_module_without_guard_is_left_to_its_own_views(self):
        request = self.factory.get("/")
        request.user = self.staff
        view = type("View", (), {"__module__": "rental.views"})
        self.assertIsNone(
            FunctionAccessMiddleware(lambda r: None).process_view(request, view, (), {})
        )

    def test_guard_denies_staff_and_lets_admin_through(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("stock")).status_code, 403)
        self.assertEqual(self.client.get(reverse("processes")).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("stock")).status_code, 200)
        self.assertEqual(self.client.get(reverse("processes")).status_code, 200)

    def test_password_change_stays_open_to_every_account(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)

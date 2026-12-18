from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from . import services
from .models import LoginThrottle

PASSWORD = "dung-mat-khau-thu"
WRONG = "sai-mat-khau"
LOCKED = "liên hệ quản trị viên để mở khóa"


class LoginLockoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("nv_thu", password=PASSWORD)

    def setUp(self):
        patcher = patch("login_guard.services.logger")
        self.logger = patcher.start()
        self.addCleanup(patcher.stop)

    def login(self, username="nv_thu", password=WRONG, ip="203.0.113.5"):
        return self.client.post(
            "/login/",
            {"username": username, "password": password},
            REMOTE_ADDR=ip,
        )

    def test_correct_login_still_works_and_clears_account_counter(self):
        for _ in range(3):
            self.assertContains(self.login(), "auth-error")
        response = self.login(password=PASSWORD)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            LoginThrottle.objects.filter(scope="user", key="nv_thu").exists()
        )

    def test_account_locks_at_threshold_even_with_correct_password(self):
        for attempt in range(1, 5):
            response = self.login(ip=f"203.0.113.{attempt}")
            self.assertNotContains(response, LOCKED)
        self.assertContains(self.login(ip="203.0.113.9"), LOCKED)
        # Locked: the correct password is refused and authentication is skipped.
        with patch("django.contrib.auth.forms.authenticate") as authenticate:
            response = self.login(password=PASSWORD, ip="198.51.100.7")
        authenticate.assert_not_called()
        self.assertContains(response, LOCKED)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unknown_account_gets_identical_messages(self):
        for name in ("nv_thu", "khong_ton_tai"):
            for _ in range(4):
                first = self.login(username=name)
            locked = self.login(username=name)
            with self.subTest(name=name):
                self.assertContains(first, "auth-error")
                self.assertContains(locked, LOCKED)
        self.assertEqual(LoginThrottle.objects.filter(scope="user").count(), 2)

    def test_username_case_and_spaces_share_one_counter(self):
        for name in ("NV_THU", " nv_thu", "Nv_Thu ", "nv_thu"):
            self.login(username=name)
        self.assertContains(self.login(username="NV_thu"), LOCKED)

    def test_employee_lock_never_expires_until_admin_unlocks(self):
        for _ in range(5):
            self.login()
        row = LoginThrottle.objects.get(scope="user", key="nv_thu")
        self.assertTrue(row.admin_unlock_required)
        self.assertIsNone(row.locked_until)
        LoginThrottle.objects.update(
            window_started_at=timezone.now() - timedelta(days=30),
            updated_at=timezone.now() - timedelta(days=30),
        )
        call_command("cleanup_login_throttle", stdout=StringIO())
        self.assertContains(self.login(password=PASSWORD, ip="198.51.100.3"), LOCKED)
        # Admin unlocks through the admin action; the employee signs in again.
        admin_user = get_user_model().objects.create_superuser("quan_tri")
        self.client.force_login(admin_user)
        page = self.client.get("/")
        self.assertContains(page, "1 tài khoản bị khóa đăng nhập")
        self.client.post(
            "/admin/login_guard/loginthrottle/",
            {
                "action": "unlock_selected",
                "_selected_action": list(
                    LoginThrottle.objects.values_list("pk", flat=True)
                ),
            },
        )
        self.assertFalse(
            LoginThrottle.objects.filter(admin_unlock_required=True).exists()
        )
        self.assertNotContains(self.client.get("/"), "bị khóa đăng nhập")
        self.client.logout()
        self.assertEqual(self.login(password=PASSWORD).status_code, 302)

    def test_admin_account_lock_expires_by_itself(self):
        get_user_model().objects.create_superuser("sep", password=PASSWORD)
        for _ in range(5):
            self.login(username="sep")
        row = LoginThrottle.objects.get(scope="user", key="sep")
        self.assertFalse(row.admin_unlock_required)
        self.assertIsNotNone(row.locked_until)
        self.assertContains(self.login(username="sep", password=PASSWORD), LOCKED)
        LoginThrottle.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.login(username="sep", password=PASSWORD).status_code, 302)

    def test_employee_does_not_see_lock_notice(self):
        for _ in range(5):
            self.login(username="khac")
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get("/"), "bị khóa đăng nhập")

    def test_old_failures_outside_window_reset(self):
        for _ in range(4):
            self.login()
        LoginThrottle.objects.update(
            window_started_at=timezone.now() - timedelta(minutes=16)
        )
        self.assertNotContains(self.login(), LOCKED)
        self.assertEqual(
            LoginThrottle.objects.get(scope="user", key="nv_thu").failures, 1
        )

    @override_settings(LOGIN_IP_MAX_FAILURES=3)
    def test_ip_limit_blocks_spraying_many_accounts(self):
        for index in range(3):
            self.login(username=f"spray{index}", ip="192.0.2.50")
        self.assertContains(self.login(username="spray9", ip="192.0.2.50"), LOCKED)
        # Another IP is unaffected.
        self.assertEqual(
            self.login(password=PASSWORD, ip="192.0.2.51").status_code, 302
        )

    def test_existing_sessions_are_not_logged_out(self):
        other = self.client_class()
        other.force_login(self.user)
        for _ in range(6):
            self.login()
        self.assertEqual(other.get("/").status_code, 200)

    def test_password_is_never_stored(self):
        for _ in range(5):
            self.login(password="bi-mat-khong-luu")
        for row in LoginThrottle.objects.values():
            self.assertNotIn("bi-mat-khong-luu", str(row))
        self.logger.warning.assert_called_once()
        self.assertNotIn("bi-mat-khong-luu", str(self.logger.warning.call_args))

    def test_passkey_login_options_still_available_when_password_locked(self):
        for _ in range(5):
            self.login()
        response = self.client.post(
            "/passkeys/login/options/", REMOTE_ADDR="203.0.113.5"
        )
        self.assertNotEqual(response.status_code, 404)
        self.assertNotIn(LOCKED, response.content.decode())

    def test_cleanup_keeps_real_account_locks_only(self):
        for _ in range(5):
            self.login()
        for _ in range(5):
            self.login(username="khong_ton_tai", ip="198.51.100.2")
        self.login(username="cu", ip="198.51.100.1")
        LoginThrottle.objects.update(updated_at=timezone.now() - timedelta(days=2))
        call_command("cleanup_login_throttle", stdout=StringIO())
        # Old counters, IP counters and locks of names with no account are gone.
        self.assertEqual(
            sorted(LoginThrottle.objects.values_list("key", flat=True)),
            ["nv_thu"],
        )


class ClientIpTests(TestCase):
    def request(self, remote="10.0.0.1", xff=None):
        meta = {"REMOTE_ADDR": remote}
        if xff is not None:
            meta["HTTP_X_FORWARDED_FOR"] = xff
        return RequestFactory().post("/login/", **meta)

    @override_settings(LOGIN_TRUSTED_PROXY_HOPS=0)
    def test_without_proxy_ignores_forwarded_header(self):
        ip = services.client_ip(self.request(xff="1.2.3.4"))
        self.assertEqual(ip, "10.0.0.1")

    @override_settings(LOGIN_TRUSTED_PROXY_HOPS=1)
    def test_one_trusted_proxy_uses_the_address_it_appended(self):
        spoofed = self.request(xff="6.6.6.6, 198.51.100.20")
        self.assertEqual(services.client_ip(spoofed), "198.51.100.20")
        self.assertEqual(
            services.client_ip(self.request(xff="198.51.100.21")), "198.51.100.21"
        )

    @override_settings(LOGIN_TRUSTED_PROXY_HOPS=1)
    def test_invalid_or_missing_header_falls_back_to_remote_addr(self):
        self.assertEqual(services.client_ip(self.request(xff="not-an-ip")), "10.0.0.1")
        self.assertEqual(services.client_ip(self.request()), "10.0.0.1")


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class SignedInSignInPageTests(TestCase):
    """v131: a session that is still signed in and opens the sign-in page (app
    icon saved on that page, an old tab, the Back button) goes on into the app,
    instead of a face scan that can only answer "Bạn đã đăng nhập." forever."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user("nv_vao_lai", password=PASSWORD)
        cls.other = User.objects.create_user("nv_khac", password=PASSWORD)

    def test_signed_out_still_gets_the_sign_in_page(self):
        response = self.client.get("/login/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="password"')
        response = self.client.get("/login/", {"next": "/rental/"})
        self.assertContains(response, 'name="next" value="/rental/"')

    def test_signed_in_goes_on_into_the_app(self):
        self.client.force_login(self.user)
        response = self.client.get("/login/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        response = self.client.head("/login/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_signed_in_keeps_a_safe_next_page(self):
        self.client.force_login(self.user)
        response = self.client.get("/login/", {"next": "/rental/bookings/?q=1"})
        self.assertRedirects(
            response, "/rental/bookings/?q=1", fetch_redirect_response=False
        )
        # Only whole path parts count: these are not the sign-in/lock pages.
        for value in ("/loginhistory/", "/faces/", "/unlocked/"):
            with self.subTest(next=value):
                response = self.client.get("/login/", {"next": value})
                self.assertRedirects(response, value, fetch_redirect_response=False)

    def test_never_back_to_sign_in_lock_or_face_pages_nor_another_site(self):
        self.client.force_login(self.user)
        for value in (
            "/login/",
            "/login/?next=/login/",
            "/login",
            "/logout/",
            "/face/?next=/rental/",
            "/face/api/login/",
            "/unlock/?next=/",
            "https://evil.example/",
            "//evil.example/",
            "/\\evil.example/",
            "javascript:alert(1)",
            "",
        ):
            with self.subTest(next=value):
                response = self.client.get("/login/", {"next": value})
                self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_lock_still_applies_on_the_way(self):
        self.client.force_login(self.user)
        session = self.client.session
        session["app_locked"] = True
        session.save()
        response = self.client.get("/login/", follow=True)
        self.assertEqual(
            response.redirect_chain[:2], [("/", 302), ("/unlock/?next=/", 302)]
        )
        self.assertTrue(self.client.session["app_locked"])

    @override_settings(FACE_LOGIN_ENABLED=True)
    def test_face_check_still_applies_on_the_way(self):
        self.client.force_login(self.user)
        response = self.client.get("/login/", {"next": "/rental/"}, follow=True)
        self.assertEqual(
            response.redirect_chain[:2],
            [("/rental/", 302), ("/face/?next=/rental/", 302)],
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "face_login/scan.html")

    def test_sign_in_form_on_an_old_page_still_works(self):
        # Only opening the page changed: sending the form still signs in,
        # also as another account, with the same lockout rules.
        self.client.force_login(self.user)
        response = self.client.post(
            "/login/", {"username": "nv_khac", "password": PASSWORD}
        )
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.other.pk)
        self.client.force_login(self.user)
        response = self.client.post(
            "/login/", {"username": "nv_khac", "password": WRONG}
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "auth-error")

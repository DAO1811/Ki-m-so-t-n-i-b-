"""Pages left open while signing in again, also in another tab (v132).

Signing in renews the security token (CSRF): the csrftoken cookie, shared by
all tabs, gets the new value, and the copy written into a page opened before is
refused with Django's HTML 403 page. The browser scripts therefore send the
cookie first and fall back to the copy in the page (static/face/scan.js since
v131). These tests replay what such an old tab sends to every endpoint those
scripts post to, and guard the scripts' reading order.
"""

import json
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from chat import services as chat
from chat.models import Message
from inventory.models import Product, Warehouse
from inventory.stocktakes import start_session
from inventory.test_support import OPERATOR, grant_functions

HOST = {"HTTP_HOST": "localhost"}
PASSWORD = "mat-khau-thu-tab-cu"


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    ALLOWED_HOSTS=["localhost", "testserver"],
)
class OldTabTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_user("tab-cu", password=PASSWORD)
        cls.other = User.objects.create_user("tab-ban", password=PASSWORD)
        cls.owner = User.objects.create_superuser("tab-admin", password=PASSWORD)
        grant_functions(
            cls.staff, OPERATOR | {"chat_use", "assistant_use", "assistant_chat"}
        )
        grant_functions(cls.other, ["chat_use"])
        cls.room = chat.create_room(cls.staff, [cls.other.pk])
        cls.warehouse = Warehouse.objects.create(code="TABCU", name="Kho tab cũ")
        cls.warehouse.members.add(cls.staff)
        cls.product = Product.objects.create(sku="TAB-1", name="Hàng thử", unit="Cái")
        cls.count = start_session(cls.warehouse, cls.staff)

    def sign_in(self, browser, user):
        browser.get("/login/", **HOST)
        response = browser.post(
            "/login/",
            {
                "username": user.username,
                "password": PASSWORD,
                "csrfmiddlewaretoken": browser.cookies["csrftoken"].value,
            },
            **HOST,
        )
        self.assertEqual(response.status_code, 302)

    def old_tab(self, user, page):
        """Open `page`, then sign out and in again as another tab would.

        Returns the browser, the token copy written into the page and the
        current csrftoken cookie."""
        browser = Client(enforce_csrf_checks=True)
        self.sign_in(browser, user)
        response = browser.get(page, **HOST)
        self.assertEqual(response.status_code, 200)
        page_copy = str(response.context["csrf_token"])
        before = browser.cookies["csrftoken"].value
        signed_out = browser.post(
            "/logout/", {"csrfmiddlewaretoken": before}, **HOST
        )
        self.assertEqual(signed_out.status_code, 302)
        self.sign_in(browser, user)
        cookie = browser.cookies["csrftoken"].value
        self.assertNotEqual(cookie, before)
        return browser, page_copy, cookie

    def assertRefused(self, response):
        # Django's CSRF page: HTML, which the scripts cannot read as an answer.
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("application/json", response["Content-Type"])

    def json(self, browser, url, data, token):
        return browser.post(
            url,
            json.dumps(data),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            **HOST,
        )

    def test_settings_let_scripts_read_the_cookie(self):
        self.assertFalse(settings.CSRF_COOKIE_HTTPONLY)
        self.assertFalse(settings.CSRF_USE_SESSIONS)

    def test_chat_message(self):
        # static/chat.js sends FormData without the page copy, token in the header.
        browser, page_copy, cookie = self.old_tab(
            self.staff, f"/chat/rooms/{self.room.pk}/"
        )
        url = reverse("chat_send", args=[self.room.pk])

        def send(token):
            return browser.post(
                url,
                {"text": "Gửi từ tab cũ", "client_key": str(uuid4())},
                HTTP_X_CSRFTOKEN=token,
                **HOST,
            )

        self.assertRefused(send(page_copy))
        response = send(cookie)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            Message.objects.filter(room=self.room, text="Gửi từ tab cũ").count(), 1
        )
        read = self.json(
            browser,
            reverse("chat_read", args=[self.room.pk]),
            {"seq": response.json()["seq"]},
            cookie,
        )
        self.assertEqual(read.json(), {"ok": True})

    def test_assistant_question(self):
        browser, page_copy, cookie = self.old_tab(self.staff, "/")
        url = reverse("assistant_context")
        data = {"question": "Hướng dẫn thao tác tại mục này", "page": "/"}
        self.assertRefused(self.json(browser, url, data, page_copy))
        response = self.json(browser, url, data, cookie)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["answer"])

    def test_ai_chat_question(self):
        # static/assistant-cloud.js; Groq stays off, so the view answers 503.
        browser, page_copy, cookie = self.old_tab(self.staff, "/")
        data = {
            "question": "Soạn lời nhắn kiểm kê",
            "page": "/",
            "consent": True,
            "client_key": str(uuid4()),
        }
        with patch("ai_assistant.cloud_jobs.is_enabled", return_value=False):
            self.assertRefused(
                self.json(browser, "/assistant/api/cloud/start/", data, page_copy)
            )
            response = self.json(browser, "/assistant/api/cloud/start/", data, cookie)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["code"], "not_configured")

    def test_app_lock_ping_and_password_unlock(self):
        # static/app-lock.js (keep-alive) and static/passkeys.js (lock screen).
        browser, page_copy, cookie = self.old_tab(self.staff, "/")
        ping = reverse("app_unlock_ping")
        self.assertRefused(self.json(browser, ping, {}, page_copy))
        self.assertEqual(self.json(browser, ping, {}, cookie).json(), {"ok": True})
        unlock = reverse("app_unlock_password")
        data = {"password": PASSWORD, "next": "/"}
        self.assertRefused(self.json(browser, unlock, data, page_copy))
        response = self.json(browser, unlock, data, cookie)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["redirect"], "/")

    def test_stocktake_count(self):
        # static/stocktake.js sends a form body without the page copy.
        browser, page_copy, cookie = self.old_tab(
            self.staff, f"/stocktakes/{self.count.pk}/"
        )
        url = reverse("stocktake_count", args=[self.count.pk])

        def count(token):
            return browser.post(
                url,
                urlencode(
                    {
                        "code": self.product.sku,
                        "mode": "ADD",
                        "quantity": "",
                        "unit_price": "",
                        "note": "",
                        "revision": "1",
                        "request_id": str(uuid4()),
                    }
                ),
                content_type="application/x-www-form-urlencoded",
                HTTP_X_CSRFTOKEN=token,
                **HOST,
            )

        self.assertRefused(count(page_copy))
        response = count(cookie)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Decimal(response.json()["quantity"]), 1)

    def test_drive_folder_choice(self):
        # static/drive-picker.js: the token request, then the folder form it
        # sends itself with the current token. Drive is not connected here.
        browser, page_copy, cookie = self.old_tab(self.owner, "/settings/drive/")
        token_url = reverse("drive_picker_token")
        self.assertRefused(
            browser.post(token_url, HTTP_X_CSRFTOKEN=page_copy, **HOST)
        )
        response = browser.post(token_url, HTTP_X_CSRFTOKEN=cookie, **HOST)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Google Drive", response.json()["error"])
        folder = reverse("drive_folder")
        self.assertRefused(
            browser.post(
                folder, {"folder_id": "x", "csrfmiddlewaretoken": page_copy}, **HOST
            )
        )
        response = browser.post(
            folder, {"folder_id": "x", "csrfmiddlewaretoken": cookie}, **HOST
        )
        self.assertRedirects(
            response, reverse("drive_settings"), fetch_redirect_response=False
        )


class ScriptsReadTheCookieFirstTests(SimpleTestCase):
    SCRIPTS = {
        "app-lock.js",
        "assistant.js",
        "assistant-cloud.js",
        "chat.js",
        "drive-picker.js",
        "passkeys.js",
        "stocktake.js",
        "scan.js",
        "editor.js",  # Quy trình: restoring unsaved work posts the form again
    }

    def test_scripts_read_the_cookie_before_the_copy_in_the_page(self):
        folders = [settings.BASE_DIR / "static", *settings.BASE_DIR.glob("*/static")]
        checked = set()
        for folder in folders:
            for path in folder.rglob("*.js"):
                if "vendor" in path.parts:
                    continue
                source = path.read_text(encoding="utf-8")
                if "csrfmiddlewaretoken" not in source:
                    continue
                checked.add(path.name)
                with self.subTest(script=str(path.relative_to(settings.BASE_DIR))):
                    cookie = source.find("csrftoken=")
                    self.assertGreater(cookie, -1)
                    self.assertLess(cookie, source.find("csrfmiddlewaretoken"))
        self.assertEqual(checked, self.SCRIPTS)

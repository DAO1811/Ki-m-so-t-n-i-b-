"""Page scripts can tell why a request was refused (v132).

A refusal of access reaches scripts as JSON with its reason; pages the
browser opens keep the HTML "Chưa có quyền truy cập" page; the refusal of an
out-of-date page (security token) stays Django's HTML 403, which is how the
scripts recognise it.
"""

import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, TestCase, override_settings

from inventory.test_support import grant_functions

HOST = {"HTTP_HOST": "localhost"}
JSON = {"HTTP_ACCEPT": "application/json"}
FORBIDDEN = "Bạn chưa được admin cấp quyền cho mục hoặc thao tác này."


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RefusalReasonTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("chua-co-quyen", password="x")
        grant_functions(cls.user, [])

    def setUp(self):
        self.browser = Client(enforce_csrf_checks=True)
        self.browser.get("/login/", **HOST)
        self.browser.post(
            "/login/",
            {
                "username": "chua-co-quyen",
                "password": "x",
                "csrfmiddlewaretoken": self.browser.cookies["csrftoken"].value,
            },
            **HOST,
        )
        self.token = self.browser.cookies["csrftoken"].value

    def post_json(self, url, token):
        return self.browser.post(
            url,
            json.dumps({"question": "Tồn kho", "page": "/"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=token,
            **HOST,
        )

    def assertReason(self, response, message=FORBIDDEN):
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"error": message, "code": "forbidden"})

    def test_script_requests_get_the_reason(self):
        # static/assistant.js (POST with the token header), static/chat.js and
        # chat-notifications.js (GET under /api/), stocktake.js (Accept JSON).
        self.assertReason(self.post_json("/assistant/api/context/", self.token))
        self.assertReason(self.browser.get("/chat/api/summary/?compact=1", **HOST))
        self.assertReason(self.browser.get("/assistant/api/cloud/status/", **HOST))
        self.assertReason(self.browser.get("/stock/", **HOST, **JSON))

    def test_the_reason_written_for_the_refusal_is_kept(self):
        self.assertReason(
            self.browser.get("/settings/activity/", **HOST, **JSON),
            "Chỉ quản trị viên được xem nhật ký hoạt động.",
        )

    def test_pages_keep_the_html_page(self):
        for url in ("/stock/", "/chat/", "/settings/activity/"):
            with self.subTest(url=url):
                response = self.browser.get(url, **HOST)
                self.assertEqual(response.status_code, 403)
                self.assertContains(
                    response, "Chưa có quyền truy cập", status_code=403
                )
                self.assertTemplateUsed(response, "403.html")

    def test_out_of_date_page_stays_html(self):
        response = self.post_json("/assistant/api/context/", "x" * 32)
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("application/json", response["Content-Type"])


class ScriptsNameTheOutOfDatePageTests(SimpleTestCase):
    def test_a_403_page_is_reported_as_an_out_of_date_page(self):
        # Before v132 these scripts called it a change of access.
        for name in ("assistant.js", "assistant-cloud.js", "chat.js", "stocktake.js"):
            source = (settings.BASE_DIR / "static" / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertIn('"Trang đã cũ', source)
                self.assertNotIn("Quyền dùng trợ lý đã thay đổi", source)
                self.assertNotIn("Quyền trò chuyện AI đã thay đổi", source)

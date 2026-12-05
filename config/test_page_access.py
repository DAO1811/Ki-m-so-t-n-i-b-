"""Every page refuses a signed-in account that has no functions (v133).

Walks every URL of the software and opens it (GET and POST) with an account
the admin has granted nothing. Only the pages listed in OPEN_TO_EVERYONE may
answer; any other page that opens fails this test, so a new page cannot be
added without an access check by mistake.
"""

import re

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import URLResolver, get_resolver

from inventory.test_support import grant_functions

HOST = {"HTTP_HOST": "localhost"}
SAMPLE = {
    "int": "1",
    "str": "abc",
    "slug": "abc",
    "path": "abc",
    "uuid": "00000000-0000-0000-0000-000000000001",
}
# (URL name, method): why everyone signed in may use it.
OPEN_TO_EVERYONE = {
    ("dashboard", "GET"): "workspace home, shows only granted modules",
    ("dashboard", "POST"): "same view as the home page",
    ("warehouse_scope", "POST"): "chooses among the warehouses already granted",
    ("password_change", "GET"): "own password",
    ("password_change", "POST"): "own password",
    ("passkeys_manage", "GET"): "own passkeys",
    ("passkeys_remove", "POST"): "own passkeys",
    ("device_sessions", "GET"): "own signed-in devices",
    ("device_sessions", "POST"): "own signed-in devices",
    ("device_sessions_logout_others", "POST"): "own signed-in devices",
    ("app_unlock", "GET"): "lock screen of the own session",
    ("face_scan", "GET"): "face check of the own session",
    ("login", "GET"): "sign-in page",
    ("login", "POST"): "sign-in page",
    # Deviation records: every employee may read; each record and every
    # change is checked in deviations.access and the services.
    ("deviations", "GET"): "deviations: read",
    ("deviation_list", "GET"): "deviations: read",
    ("deviation_reports", "GET"): "deviations: read",
}


def walk(patterns, prefix=""):
    for pattern in patterns:
        if isinstance(pattern, URLResolver):
            yield from walk(pattern.url_patterns, prefix + str(pattern.pattern))
        else:
            yield prefix + str(pattern.pattern), pattern


def concrete(route):
    return "/" + re.sub(
        r"<(?:(\w+):)?\w+>", lambda m: SAMPLE.get(m.group(1) or "str", "abc"), route
    )


def refused(response):
    if response.status_code >= 400:
        return True
    location = response.get("Location", "")
    return response.status_code in (301, 302) and "/login/" in location


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PageAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("khong-duoc-cap", password="x")
        grant_functions(cls.user, [])

    def browser(self):
        # A new session each time: some pages sign out or lock the session.
        client = Client()
        client.force_login(self.user)
        return client

    def test_every_page_refuses_an_account_without_functions(self):
        routes = [
            (route, pattern)
            for route, pattern in walk(get_resolver().url_patterns)
            if "(?P" not in route and not route.startswith("admin/")
        ]
        self.assertGreater(len(routes), 150)
        opened = set()
        for route, pattern in routes:
            url = concrete(route)
            for method in ("GET", "POST"):
                response = getattr(self.browser(), method.lower())(url, **HOST)
                if refused(response):
                    continue
                opened.add((pattern.name, method))
                with self.subTest(url=url, method=method):
                    self.assertIn((pattern.name, method), OPEN_TO_EVERYONE)
        # The list stays exact: an entry no longer needed is removed.
        self.assertEqual(opened, set(OPEN_TO_EVERYONE))

    def test_admin_site_refuses_an_account_without_functions(self):
        response = self.browser().get("/admin/", **HOST)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

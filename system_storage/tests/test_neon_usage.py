"""Neon totals on the storage page (owner request 01/12/2026: whole Neon,
including other projects such as catte-royal-online)."""

import io
import json
import urllib.error
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.cache import caches
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from config.tests import settings_in_subprocess
from system_storage import neon_usage
from system_storage.storage_audit import cache_key

KEY = "napi_test_secret_never_rendered"
PID = "bold-resonance-26000114"
ORG = "org-test-123"
GIB = 1024**3


def project(pid, name):
    return {
        "id": pid,
        "name": name,
        "org_id": ORG,
        "branch_logical_size_limit_bytes": GIB,
    }


def branch(logical, parent=None, written=0, state="ready"):
    item = {
        "logical_size": logical,
        "written_data_bytes": written,
        "current_state": state,
    }
    if parent:
        item["parent_id"] = parent
    return item


ROUTES = {
    f"/projects/{PID}": {
        "project": {
            **project(PID, "Phần mềm KSNB"),
            "owner": {"branches_limit": 10, "subscription_type": "free_v3"},
        }
    },
    f"/projects/{PID}/branches": {
        "branches": [
            branch(44_900_352),
            branch(44_417_024, parent="br-root"),  # untouched restore branch
            branch(44_253_184, parent="br-root", written=5_000_000, state="archived"),
        ]
    },
    "/projects": {
        "projects": [
            project("lucky-sea-2", "ksnb-thu"),
            project(PID, "Phần mềm KSNB"),
            project("purple-flower-1", "catte-royal-online"),
        ],
        "pagination": {"cursor": "purple-flower-1"},
    },
    "/projects/purple-flower-1/branches": {"branches": [branch(32_768_000)]},
    "/projects/lucky-sea-2/branches": {
        "branches": [branch(37_388_288, state="archived")]
    },
}


class FakeNeon:
    def __init__(self, **overrides):
        self.routes = {**ROUTES, **overrides}
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        assert request.full_url.startswith(neon_usage.API)
        path = request.full_url.removeprefix(neon_usage.API).split("?")[0]
        payload = self.routes[path]
        if isinstance(payload, int):
            raise urllib.error.HTTPError(request.full_url, payload, "x", None, None)
        return io.BytesIO(json.dumps(payload).encode())


@override_settings(NEON_API_KEY=KEY, NEON_PROJECT_ID=PID)
class NeonUsageTests(TestCase):
    def setUp(self):
        caches["storage"].clear()
        self.addCleanup(caches["storage"].clear)
        self.admin = get_user_model().objects.create_superuser(
            "neon-owner", password="1"
        )

    def refresh(self, fake):
        self.client.force_login(self.admin)
        with patch("urllib.request.urlopen", fake):
            response = self.client.post(reverse("storage_measure"))
        self.assertEqual(response.status_code, 302)
        return [str(m) for m in get_messages(response.wsgi_request)]

    def test_whole_account_counts_every_project_including_other_apps(self):
        fake = FakeNeon()
        self.refresh(fake)
        result = neon_usage.cached()
        current = result["project"]
        self.assertEqual(current["root_bytes"], 44_900_352)
        self.assertEqual(current["child_bytes"], 5_000_000)  # min(changes, size)
        self.assertEqual(current["branches"], 3)
        self.assertEqual(result["branches_limit"], 10)
        account = result["account"]
        self.assertEqual(account["count"], 3)
        self.assertEqual(
            account["used_bytes"], 44_900_352 + 5_000_000 + 32_768_000 + 37_388_288
        )
        self.assertEqual(account["limit_bytes"], 20 * GIB)
        names = [row["name"] for row in account["projects"]]
        self.assertEqual(names, ["Phần mềm KSNB", "ksnb-thu", "catte-royal-online"])
        self.assertTrue(account["projects"][1]["archived"])
        # Read only, always the configured key, never anything but GET.
        for request in fake.requests:
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer " + KEY)
        page = self.client.get(reverse("storage_settings"))
        self.assertContains(page, "catte-royal-online")
        self.assertContains(page, "Tổng mọi dự án đang dùng")
        self.assertContains(page, "20 GB cho cả tài khoản")
        self.assertContains(page, "phần mềm này")
        self.assertNotContains(page, KEY)
        download = self.client.get(reverse("storage_download"))
        self.assertIn("catte-royal-online", download.content.decode())
        self.assertNotIn(KEY, download.content.decode())

    def test_project_key_without_account_access_still_shows_this_project(self):
        self.refresh(FakeNeon(**{"/projects": 403}))
        result = neon_usage.cached()
        self.assertIsNone(result["account"])
        self.assertEqual(
            result["account_error"], "khóa Neon không có quyền với mục này"
        )
        page = self.client.get(reverse("storage_settings"))
        self.assertContains(page, "Chỉ đọc được dự án của phần mềm")
        self.assertContains(page, "Dự án này đang dùng")
        self.assertNotContains(page, "catte-royal-online")

    def test_neon_failure_is_reported_and_the_database_check_still_runs(self):
        notes = self.refresh(FakeNeon(**{f"/projects/{PID}": 401}))
        self.assertIn(
            "Chưa đọc được số của Neon: khóa Neon không hợp lệ hoặc đã bị thu hồi.",
            notes,
        )
        self.assertIsNotNone(caches["storage"].get(cache_key()))
        self.assertIsNone(neon_usage.cached())
        self.assertEqual(self.client.get(reverse("storage_settings")).status_code, 200)

    def test_result_is_cached_and_page_visits_never_call_neon(self):
        fake = FakeNeon()
        with patch("urllib.request.urlopen", fake):
            neon_usage.measure()
            calls = len(fake.requests)
            neon_usage.measure()
            self.client.force_login(self.admin)
            self.client.get(reverse("storage_settings"))
        self.assertEqual(len(fake.requests), calls)

    def test_unconfigured_or_invalid_project_never_contacts_neon(self):
        for key, pid in (("", PID), (KEY, ""), (KEY, "../projects")):
            with (
                self.subTest(pid=pid),
                override_settings(NEON_API_KEY=key, NEON_PROJECT_ID=pid),
            ):
                fake = FakeNeon()
                self.refresh(fake)
                self.assertEqual(fake.requests, [])
                self.assertIsNone(neon_usage.measure())
                page = self.client.get(reverse("storage_settings"))
                self.assertContains(page, "Tổng dung lượng Neon (mọi dự án)")
                self.assertContains(page, "NEON_API_KEY")


class NeonKeyIsolationTests(SimpleTestCase):
    def test_staging_discards_a_neon_key_set_by_mistake(self):
        env = {"DEBUG": "1", "NEON_API_KEY": KEY, "NEON_PROJECT_ID": PID}
        staging = settings_in_subprocess(
            {**env, "APP_ENVIRONMENT": "staging"}, "repr(s.NEON_API_KEY)"
        )
        self.assertEqual(staging.returncode, 0, staging.stderr)
        self.assertEqual(staging.stdout.strip(), "''")
        production = settings_in_subprocess(env, "s.NEON_API_KEY == " + repr(KEY))
        self.assertEqual(production.returncode, 0, production.stderr)
        self.assertEqual(production.stdout.strip(), "True")

"""Permissions and file storage are reached through core (v133).

core/permissions.py and core/files.py are the entry points every module uses;
the warehouse module (inventory) still holds the implementation. These tests
check that the entry points hand calls over unchanged, and that no module
reaches into the warehouse module for them again.
"""

import re
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from core import files, permissions
from inventory import access, hierarchy
from inventory.models import FunctionAccess, StoredFile
from inventory.test_support import grant_functions

APPS = [
    "activity_log",
    "ai_assistant",
    "chat",
    "config",
    "core",
    "deviations",
    "device_sessions",
    "face_login",
    "login_guard",
    "passkeys",
    "people",
    "rental",
    "workflows",
]
DIRECT = re.compile(
    r"^\s*from inventory(?:\.(?:access|hierarchy|media|drive) import"
    r"|\.models import .*\b(?:FunctionAccess|StoredFile)\b"
    r"| import (?:access|hierarchy|media|drive)\b)",
    re.MULTILINE,
)


class EntryPointTests(TestCase):
    def test_permissions_answer_as_the_warehouse_module(self):
        User = get_user_model()
        admin = User.objects.create_superuser("cua-chung-admin", password="x")
        staff = User.objects.create_user("cua-chung", password="x")
        grant_functions(staff, ["chat_use"])
        for user in (admin, staff):
            with self.subTest(user=user.username):
                self.assertEqual(permissions.is_admin(user), access.is_admin(user))
                self.assertEqual(
                    permissions.function_codes(user), access.function_codes(user)
                )
                for code in ("chat_use", "assistant_use"):
                    self.assertEqual(
                        permissions.has_function(user, code),
                        access.has_function(user, code),
                    )
                self.assertEqual(
                    permissions.approval_level(user), hierarchy.approval_level(user)
                )
        self.assertIs(permissions.FunctionAccess, FunctionAccess)
        self.assertIs(permissions.FUNCTION_ROWS, access.FUNCTION_ROWS)
        self.assertEqual(
            permissions.normalize_permissions(["chat_use"]),
            access.normalize_permissions(["chat_use"]),
        )

    def test_files_hand_over_to_the_warehouse_module(self):
        self.assertIs(files.StoredFile, StoredFile)
        with patch("inventory.media.validate_upload", return_value="ok") as check:
            self.assertEqual(files.validate_upload("tep", photo=True), "ok")
        check.assert_called_once_with("tep", photo=True)
        with patch("inventory.media.store_file", return_value="luu") as store:
            self.assertEqual(files.store_file("tep", "ngu-canh", "a.pdf"), "luu")
        store.assert_called_once_with("tep", "ngu-canh", "a.pdf")
        with patch("inventory.drive.download", return_value=b"x") as download:
            self.assertEqual(files.download("tep"), b"x")
        download.assert_called_once_with("tep")


class NoDirectReachTests(SimpleTestCase):
    def test_modules_use_the_entry_points(self):
        checked = 0
        for app in APPS:
            for path in (settings.BASE_DIR / app).rglob("*.py"):
                relative = path.relative_to(settings.BASE_DIR).as_posix()
                if (
                    "/tests/" in relative
                    or path.name.startswith("test")
                    or "/migrations/" in relative
                    or relative in {"core/permissions.py", "core/files.py"}
                ):
                    continue
                checked += 1
                with self.subTest(file=relative):
                    self.assertIsNone(DIRECT.search(path.read_text(encoding="utf-8")))
        self.assertGreater(checked, 100)

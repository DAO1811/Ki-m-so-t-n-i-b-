"""Static file names that change with their content (v132).

collectstatic runs here with the storage production uses, into a temporary
folder, and the tests check what browsers then receive: hashed links in pages,
script imports and stylesheets, and nothing else rewritten.
"""

import difflib
import json
import re
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase, override_settings

HASHED = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "config.static_storage.HashedStaticStorage"},
}
HOST = {"HTTP_HOST": "localhost"}
STATIC_TAG = re.compile(r"""\{%\s*static\s+['"]([^'"]+)['"]""")


class HashedStaticFilesTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.root = Path(tempfile.mkdtemp())
        cls.settings = override_settings(STATIC_ROOT=cls.root, STORAGES=HASHED)
        cls.settings.enable()
        call_command("collectstatic", interactive=False, verbosity=0)
        manifest = json.loads((cls.root / "staticfiles.json").read_text())
        cls.paths = manifest["paths"]

    @classmethod
    def tearDownClass(cls):
        cls.settings.disable()
        shutil.rmtree(cls.root, ignore_errors=True)
        super().tearDownClass()

    def collected(self, name):
        return (self.root / name).read_text(encoding="utf-8")

    def test_production_settings_use_the_hashed_storage(self):
        source = (settings.BASE_DIR / "config" / "settings.py").read_text()
        self.assertIn('"BACKEND": "config.static_storage.HashedStaticStorage"', source)

    def test_every_file_linked_from_a_template_has_a_hashed_name(self):
        # A missing name would stop the page from opening in production.
        names = set()
        for folder in [settings.BASE_DIR / "templates", *settings.BASE_DIR.glob("*/templates")]:
            for path in folder.rglob("*.html"):
                names.update(STATIC_TAG.findall(path.read_text(encoding="utf-8")))
        self.assertIn("chat.js", names)
        for name in sorted(names):
            with self.subTest(name=name):
                self.assertIn(name, self.paths)
                self.assertRegex(self.paths[name], r"\.[0-9a-f]{12}\.\w+$")

    def test_pages_link_the_hashed_names(self):
        login = Client().get("/login/", **HOST)
        self.assertEqual(login.status_code, 200)
        self.assertContains(login, "/static/" + self.paths["login.css"])
        self.assertContains(login, "/static/" + self.paths["manifest.json"])
        self.assertNotContains(login, '/static/login.css"')
        user = get_user_model().objects.create_superuser("tep-tinh", password="x")
        browser = Client()
        browser.force_login(user)
        home = browser.get("/", **HOST)
        self.assertEqual(home.status_code, 200)
        for name in ("app.css", "assistant.js", "chat-notifications.js"):
            with self.subTest(name=name):
                self.assertContains(home, "/static/" + self.paths[name])

    def test_module_scripts_import_the_hashed_names(self):
        imports = {
            "assistant.js": "assistant-cloud.js",
            "face/login-page.js": "face/scan.js",
            "face/scan.js": "face/engine.js",
        }
        for script, imported in imports.items():
            with self.subTest(script=script):
                hashed = Path(self.paths[imported]).name
                self.assertIn(f'from "./{hashed}";', self.collected(self.paths[script]))

    def test_stylesheet_links_use_the_hashed_names(self):
        css = self.collected(self.paths["app.css"])
        self.assertIn(self.paths["chat-assets/stickers.png"].split("/")[-1], css)
        self.assertIn("/static/" + self.paths["fonts/be-vietnam-pro-400-latin.woff2"], css)
        self.assertNotIn('"/static/fonts/be-vietnam-pro-400-latin.woff2"', css)

    def test_only_links_change_in_the_collected_scripts_and_styles(self):
        link = re.compile(r"""^\s*import .* from "\./[\w./-]+\.[0-9a-f]{12}\.js";$|url\(""")
        own = [
            name
            for name in self.paths
            if name.endswith((".js", ".css")) and not name.startswith("admin/")
        ]
        self.assertIn("chat.js", own)
        for name in own:
            original = self.collected(name).splitlines()
            hashed = self.collected(self.paths[name]).splitlines()
            changed = [
                line
                for line in difflib.unified_diff(original, hashed, lineterm="", n=0)
                if line.startswith("+") and not line.startswith("+++")
            ]
            with self.subTest(name=name):
                for line in changed:
                    self.assertRegex(line[1:], link)

    def test_plain_names_stay_available_for_links_inside_scripts(self):
        # static/chat.js fetches /static/chat-assets/emoji.json and
        # static/face/engine.js loads /static/face/vendor/ by their plain names.
        self.assertTrue((self.root / "chat-assets" / "emoji.json").exists())
        self.assertTrue((self.root / "face" / "engine.js").exists())

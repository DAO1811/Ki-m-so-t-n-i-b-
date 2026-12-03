"""Face sign-in (owner request 30/11/2026): register like Apple's Face ID set-up,
then the face signs in; new devices also need the password; photos, wrong
people and look-alikes of other accounts are refused; an emergency switch
turns it off."""

import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from face_login import checks, crypto
from face_login.models import FaceAttempt, FaceDevice, FaceProfile

from .helpers import Device, identity, mix, points, scan

PASSWORD = "Preview-only-password-8142"
HOST = {"HTTP_HOST": "localhost"}
ON = {
    "FACE_LOGIN_ENABLED": True,
    "PASSWORD_HASHERS": ["django.contrib.auth.hashers.MD5PasswordHasher"],
    "ALLOWED_HOSTS": ["localhost", "testserver"],
}


def post(client, path, data):
    return client.post(path, json.dumps(data), content_type="application/json", **HOST)


@override_settings(**ON)
class FaceLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user(
            "alice", password=PASSWORD, first_name="Nguyễn Thị An"
        )
        cls.bob = User.objects.create_user(
            "bob", password=PASSWORD, first_name="Trần Văn Bình"
        )
        cls.boss = User.objects.create_superuser("boss", password=PASSWORD)
        cls.face_a, cls.face_b, cls.face_x = identity(1), identity(2), identity(3)

    def password_login(self, user):
        client = Client()
        response = client.post(
            "/login/", {"username": user.username, "password": PASSWORD}, **HOST
        )
        self.assertEqual(response.status_code, 302)
        return client

    def challenge(self, client, purpose="enroll", username=None):
        if purpose == "login":
            response = post(
                client, "/face/api/login/challenge/", {"username": username}
            )
        else:
            response = post(client, "/face/api/challenge/", {"purpose": purpose})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def enroll(self, user, face, device=None, **kwargs):
        client = self.password_login(user)
        device = device or Device()
        ch = self.challenge(client, "enroll")
        payload, signature = scan(ch, "enroll", device, face, **kwargs)
        response = post(
            client,
            "/face/api/enroll/",
            {
                "challenge": ch["challenge"],
                "payload": payload,
                "signature": signature,
                "device": {"id": device.id, "key": device.jwk},
                "consent": True,
                "next": "/account/password/",
            },
        )
        return client, device, response

    def verify(self, client, face, device, **kwargs):
        ch = self.challenge(client, "verify")
        payload, signature = scan(ch, "verify", device, face, **kwargs)
        return post(
            client,
            "/face/api/verify/",
            {
                "challenge": ch["challenge"],
                "payload": payload,
                "signature": signature,
                "device": {"id": device.id, "key": device.jwk},
                "next": "/account/password/",
            },
        )

    def face_login(self, client, user, face, device, **kwargs):
        ch = self.challenge(client, "login", user.username)
        payload, signature = scan(
            ch, "login", device, face, username=user.username, **kwargs
        )
        return post(
            client,
            "/face/api/login/",
            {
                "challenge": ch["challenge"],
                "username": user.username,
                "payload": payload,
                "signature": signature,
                "device": {"id": device.id},
                "next": "/account/password/",
            },
        )

    # --- Switch -----------------------------------------------------------
    @override_settings(FACE_LOGIN_ENABLED=False)
    def test_switch_off_changes_nothing(self):
        client = self.password_login(self.alice)
        self.assertEqual(client.get("/account/password/", **HOST).status_code, 200)
        self.assertEqual(client.get("/face/", **HOST).status_code, 302)
        self.assertEqual(
            post(client, "/face/api/challenge/", {"purpose": "enroll"}).status_code, 404
        )

    # --- Registration -------------------------------------------------------
    def test_new_account_must_register_face_before_using_the_app(self):
        client = self.password_login(self.alice)
        page = client.get("/account/password/", **HOST)
        self.assertEqual(page.status_code, 302)
        self.assertTrue(page["Location"].startswith("/face/?next=/account/password/"))
        api = client.get("/chat/api/summary/", HTTP_ACCEPT="application/json", **HOST)
        self.assertEqual(api.status_code, 423)
        scan_page = client.get(page["Location"], **HOST)
        self.assertContains(scan_page, 'data-face-mode="enroll"')
        self.assertContains(scan_page, "không lưu ảnh hay video")

    def test_register_like_apple_then_use_the_app(self):
        client, device, response = self.enroll(self.alice, self.face_a)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["redirect"], "/account/password/")
        self.assertEqual(client.get("/account/password/", **HOST).status_code, 200)
        profile = FaceProfile.objects.get(user=self.alice)
        self.assertGreaterEqual(profile.template_count, 6)
        stored = crypto.unseal(self.alice.pk, profile.templates)
        self.assertEqual(len(stored), profile.template_count)
        plain = json.dumps(stored)[:24].encode()
        self.assertNotIn(plain, bytes(profile.templates))  # encrypted at rest
        with self.assertRaises(Exception):
            crypto.unseal(self.bob.pk, profile.templates)  # bound to the account
        self.assertTrue(
            FaceDevice.objects.filter(user=self.alice, device_id=device.id).exists()
        )

    def test_register_needs_consent(self):
        client = self.password_login(self.alice)
        device = Device()
        ch = self.challenge(client, "enroll")
        payload, signature = scan(ch, "enroll", device, self.face_a)
        response = post(
            client,
            "/face/api/enroll/",
            {
                "challenge": ch["challenge"],
                "payload": payload,
                "signature": signature,
                "device": {"id": device.id, "key": device.jwk},
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(FaceProfile.objects.exists())

    def test_still_picture_fed_as_video_cannot_register(self):
        _client, _device, response = self.enroll(self.alice, self.face_a, frozen=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Ảnh tĩnh", response.json()["error"])
        self.assertFalse(FaceProfile.objects.exists())

    def test_scan_is_one_straight_on_look(self):
        # Owner request 01/12/2026: no head turns, no screen flashes.
        client = self.password_login(self.alice)
        challenge = self.challenge(client, "enroll")
        self.assertEqual((challenge["turns"], challenge["flashes"]), ([], []))

    def test_one_face_cannot_register_two_accounts(self):
        self.assertEqual(self.enroll(self.alice, self.face_a)[2].status_code, 200)
        _client, _device, response = self.enroll(self.bob, self.face_a, seed=7)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(FaceProfile.objects.filter(user=self.bob).exists())

    # --- Signing in -----------------------------------------------------------
    def test_registered_device_signs_in_with_the_face_only(self):
        _client, device, _ = self.enroll(self.alice, self.face_a)
        phone = Client()
        response = self.face_login(phone, self.alice, self.face_a, device, seed=3)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["username"], "alice")
        self.assertEqual(phone.get("/account/password/", **HOST).status_code, 200)

    def test_unregistered_device_or_forged_signature_cannot_sign_in(self):
        _client, device, _ = self.enroll(self.alice, self.face_a)
        stranger = Device()
        self.assertEqual(
            self.face_login(Client(), self.alice, self.face_a, stranger).status_code,
            403,
        )
        phone = Client()
        ch = self.challenge(phone, "login", "alice")
        payload, _sig = scan(ch, "login", device, self.face_a, username="alice")
        forged = stranger.sign(payload)
        response = post(
            phone,
            "/face/api/login/",
            {
                "challenge": ch["challenge"],
                "username": "alice",
                "payload": payload,
                "signature": forged,
                "device": {"id": device.id},
            },
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("_auth_user_id", phone.session)

    def test_challenge_cannot_be_replayed(self):
        _client, device, _ = self.enroll(self.alice, self.face_a)
        phone = Client()
        ch = self.challenge(phone, "login", "alice")
        payload, signature = scan(
            ch, "login", device, self.face_a, username="alice", seed=4
        )
        body = {
            "challenge": ch["challenge"],
            "username": "alice",
            "payload": payload,
            "signature": signature,
            "device": {"id": device.id},
        }
        self.assertEqual(post(phone, "/face/api/login/", body).status_code, 200)
        thief = Client()
        self.assertEqual(post(thief, "/face/api/login/", body).status_code, 400)

    def test_new_device_needs_password_then_face(self):
        self.enroll(self.alice, self.face_a)
        laptop = self.password_login(self.alice)
        self.assertEqual(laptop.get("/account/password/", **HOST).status_code, 302)
        new_device = Device()
        response = self.verify(laptop, self.face_a, new_device, seed=5)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(laptop.get("/account/password/", **HOST).status_code, 200)
        self.assertTrue(
            FaceDevice.objects.filter(user=self.alice, device_id=new_device.id).exists()
        )

    def test_someone_else_is_refused_and_five_failures_lock_for_admin(self):
        self.enroll(self.alice, self.face_a)
        intruder = self.password_login(self.alice)  # knows the password, not the face
        device = Device()
        for attempt in range(5):
            response = self.verify(intruder, self.face_x, device, seed=10 + attempt)
            self.assertIn(response.status_code, (400, 403))
        self.assertEqual(intruder.get("/account/password/", **HOST).status_code, 302)
        profile = FaceProfile.objects.get(user=self.alice)
        self.assertTrue(profile.admin_unlock_required)
        response = self.verify(intruder, self.face_a, device, seed=20)
        self.assertEqual(response.status_code, 403)
        self.assertIn("liên hệ quản trị viên", response.json()["error"])
        self.assertEqual(
            FaceAttempt.objects.filter(user=self.alice, success=False).count(), 5
        )

    def test_face_closer_to_another_account_is_refused(self):
        self.enroll(self.alice, self.face_a)
        self.enroll(self.bob, self.face_b)
        lookalike = mix(self.face_a, self.face_b, 0.75, 0.66)
        laptop = self.password_login(self.alice)
        response = self.verify(laptop, lookalike, Device(), seed=30)
        self.assertEqual(response.status_code, 400)
        self.assertIn("tài khoản khác", response.json()["error"])

    def test_weak_screen_light_still_works(self):
        _client, device, _ = self.enroll(self.alice, self.face_a)
        response = self.face_login(
            Client(), self.alice, self.face_a, device, strong_light=False, seed=6
        )
        self.assertEqual(response.status_code, 200, response.content)

    # --- Lock screen and emergency paths --------------------------------------------
    def test_locked_session_unlocks_only_with_the_face(self):
        client, device, _ = self.enroll(self.alice, self.face_a)
        client.get("/unlock/", **HOST)  # locks the session
        page = client.get("/account/password/", **HOST)
        self.assertEqual(page.status_code, 302)
        password = post(client, "/unlock/password/", {"password": PASSWORD})
        self.assertEqual(password.status_code, 403)
        self.assertEqual(client.get("/unlock/", **HOST)["Location"][:6], "/face/")
        self.assertEqual(
            self.verify(client, self.face_a, device, seed=8).status_code, 200
        )
        self.assertEqual(client.get("/account/password/", **HOST).status_code, 200)

    def test_admin_can_let_an_unregistered_account_in_without_camera(self):
        from datetime import timedelta

        from django.utils import timezone

        from face_login.models import FaceExemption

        FaceExemption.objects.create(
            user=self.bob,
            until=timezone.now() + timedelta(hours=24),
            reason="Máy không có camera",
        )
        laptop = self.password_login(self.bob)
        self.assertEqual(laptop.get("/account/password/", **HOST).status_code, 200)
        FaceExemption.objects.filter(user=self.bob).update(
            until=timezone.now() - timedelta(minutes=1)
        )
        self.assertEqual(laptop.get("/account/password/", **HOST).status_code, 302)

    def test_admin_can_allow_password_for_a_day(self):
        from datetime import timedelta

        from django.utils import timezone

        self.enroll(self.alice, self.face_a)
        FaceProfile.objects.filter(user=self.alice).update(
            exempt_until=timezone.now() + timedelta(hours=24)
        )
        laptop = self.password_login(self.alice)
        self.assertEqual(laptop.get("/account/password/", **HOST).status_code, 200)

    # --- Old pages (v131) --------------------------------------------------------
    def test_signed_in_session_is_told_where_to_go(self):
        # static/face/scan.js follows this answer instead of repeating it.
        client = self.password_login(self.alice)
        for path in ("/face/api/login/challenge/", "/face/api/login/"):
            with self.subTest(path=path):
                response = post(client, path, {"username": "alice"})
                self.assertEqual(response.status_code, 409)
                self.assertEqual(
                    response.json(), {"error": "Bạn đã đăng nhập.", "redirect": "/"}
                )

    def test_scan_after_the_session_ended_answers_401(self):
        # static/face/scan.js then opens the sign-in page instead.
        for path, data in (
            ("/face/api/challenge/", {"purpose": "verify"}),
            ("/face/api/verify/", {}),
            ("/face/api/enroll/", {}),
        ):
            with self.subTest(path=path):
                self.assertEqual(post(Client(), path, data).status_code, 401)

    def test_page_left_open_while_signing_in_elsewhere(self):
        """Signing in renews the security token. A page opened before it sends
        the old copy and is refused; the cookie, which scan.js now reads first,
        always carries the current one."""
        from django.conf import settings

        self.assertFalse(settings.CSRF_COOKIE_HTTPONLY)
        self.assertFalse(settings.CSRF_USE_SESSIONS)
        browser = Client(enforce_csrf_checks=True)
        page = browser.get("/login/", **HOST)
        old_copy = str(page.context["csrf_token"])
        other_tab = browser.post(
            "/login/",
            {
                "username": "alice",
                "password": PASSWORD,
                "csrfmiddlewaretoken": old_copy,
            },
            **HOST,
        )
        self.assertEqual(other_tab.status_code, 302)
        url = "/face/api/login/challenge/"
        body = json.dumps({"username": "alice"})
        stale = browser.post(
            url,
            body,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=old_copy,
            **HOST,
        )
        self.assertEqual(stale.status_code, 403)
        self.assertNotEqual(stale["Content-Type"], "application/json")
        cookie = browser.cookies["csrftoken"].value
        fresh = browser.post(
            url, body, content_type="application/json", HTTP_X_CSRFTOKEN=cookie, **HOST
        )
        self.assertEqual(fresh.status_code, 409)
        self.assertEqual(fresh.json()["redirect"], "/")


class GeometryTests(TestCase):
    def test_real_face_turning_shows_nose_parallax_and_photo_does_not(self):
        self.assertGreater(checks.parallax(points(0), points(24)), checks.PARALLAX_MIN)
        self.assertLess(
            checks.parallax(points(0, flat=True), points(24, flat=True)), 0.01
        )

    def test_yaw_sign_matches_turning_to_the_persons_left(self):
        self.assertGreater(checks.pose(points(24))["yaw"], checks.TURN_YAW_MIN)
        self.assertLess(checks.pose(points(-24))["yaw"], -checks.TURN_YAW_MIN)
        self.assertLess(abs(checks.pose(points(0))["yaw"]), 0.02)

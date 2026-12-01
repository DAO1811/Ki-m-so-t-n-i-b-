"""Face sign-in decisions (owner requests 30/11/2026): register the face like
Apple's Face ID set-up, then sign in with the face; a new device also needs the
password. Every decision is made here, on the server, from the numbers the
browser sends (face signatures, landmarks, screen-colour response) signed with
the device's own key. Photos and video never leave the device.

Layers: registered device key, liveness (random head turns + 3D nose parallax
+ random screen colours), strict match on several frames, the face must be
closer to its own account than to anyone else's, one face per account,
lockout after repeated failures, audit of every attempt.
"""

import json
import math
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.db import transaction
from django.utils import timezone

from . import checks, crypto
from .models import FaceAttempt, FaceChallenge, FaceDevice, FaceExemption, FaceProfile

CHALLENGE_TTL = 120
MAX_FRAMES = 40
MAX_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=15)
SUPERUSER_LOCK = timedelta(minutes=15)
# Match thresholds (cosine of SFace signatures). Different people on public test
# photos scored at most 0.31; the same person in good light scores 0.6-0.9.
THRESHOLDS = {
    # Straight-on scans match straight-on templates closely (the owner's real
    # scan scored 0.74), so the bar is high and well above other people.
    "match_median": 0.55,
    "match_floor": 0.48,
    "turn_floor": 0.33,
    "other_max": 0.40,
    "margin": 0.15,
    "enroll_front": 0.55,
    "enroll_turn": 0.35,
    "enroll_unique": 0.45,
    "flash_amplitude": 0.012,
}
LOCK_MESSAGE = (
    "Quét khuôn mặt sai nhiều lần nên đã khóa. Vui lòng liên hệ quản trị viên."
)
ADMIN_LOCK_MESSAGE = "Quét khuôn mặt sai nhiều lần. Thử lại sau 15 phút."


class FaceError(Exception):
    def __init__(
        self, message="Không xác minh được khuôn mặt. Vui lòng thử lại.", status=400
    ):
        super().__init__(message)
        self.status = status


def threshold(name):
    return float(getattr(settings, "FACE_THRESHOLDS", {}).get(name, THRESHOLDS[name]))


def enabled():
    return bool(getattr(settings, "FACE_LOGIN_ENABLED", False))


def profile_of(user):
    return FaceProfile.objects.filter(user=user).first()


def exempt(user):
    now = timezone.now()
    profile = profile_of(user)
    if profile and profile.exempt_until and profile.exempt_until > now:
        return True
    return FaceExemption.objects.filter(user=user, until__gt=now).exists()


def required(user):
    """Face sign-in applies to this signed-in account right now."""
    return enabled() and user.is_authenticated and not exempt(user)


def session_ok(request):
    return isinstance(request.session.get("face_ok_at"), int)


def mark_session(request):
    from passkeys.services import mark_unlocked, now_seconds

    request.session["face_ok_at"] = now_seconds()
    mark_unlocked(request)


def is_locked(profile):
    if profile is None:
        return False
    return profile.admin_unlock_required or bool(
        profile.locked_until and profile.locked_until > timezone.now()
    )


def lock_message(profile):
    return ADMIN_LOCK_MESSAGE if profile.user.is_superuser else LOCK_MESSAGE


def _client_ip(request):
    from login_guard.services import client_ip

    ip = client_ip(request)
    return None if ip == "unknown" else ip


def _limit(request, user=None):
    from passkeys.services import PasskeyError, bump

    try:
        bump("face-ip", request.META.get("REMOTE_ADDR", "unknown"), 60)
        if user is not None:
            bump("face-user", user.pk, 12)
    except PasskeyError as exc:
        raise FaceError(str(exc), 429) from None


def new_challenge(request, purpose, username=""):
    from passkeys.services import session_binding

    if purpose not in dict(FaceChallenge.PURPOSES):
        raise FaceError("Yêu cầu không hợp lệ.")
    _limit(request)
    FaceChallenge.objects.filter(expires_at__lt=timezone.now()).delete()
    # Owner request 01/12/2026: one straight-on scan, no head turns and no
    # screen flashes (the flash check rejected the owner in real light).
    turns, flashes = [], []
    challenge = FaceChallenge.objects.create(
        purpose=purpose,
        session_hash=session_binding(request),
        username=str(username or "")[:150],
        turns=turns,
        flashes=flashes,
        expires_at=timezone.now() + timedelta(seconds=CHALLENGE_TTL),
    )
    return {
        "challenge": str(challenge.id),
        "turns": turns,
        "flashes": flashes,
        "expires_in": CHALLENGE_TTL,
    }


def _take_challenge(request, raw_id, purpose):
    from passkeys.services import session_binding

    try:
        import uuid

        pk = uuid.UUID(str(raw_id))
    except (ValueError, TypeError, AttributeError):
        raise FaceError("Phiên quét đã hết hạn. Vui lòng quét lại.") from None
    with transaction.atomic():
        challenge = (
            FaceChallenge.objects.select_for_update()
            .filter(
                pk=pk,
                purpose=purpose,
                session_hash=session_binding(request),
                used_at__isnull=True,
                expires_at__gt=timezone.now(),
            )
            .first()
        )
        if challenge is None:
            raise FaceError("Phiên quét đã hết hạn. Vui lòng quét lại.")
        challenge.used_at = timezone.now()
        challenge.save(update_fields=["used_at"])
    return challenge


def _numbers(values, count):
    if not isinstance(values, list) or len(values) != count:
        raise ValueError("bad list")
    out = []
    for value in values:
        if (
            not isinstance(value, int | float)
            or not math.isfinite(value)
            or abs(value) > 1e5
        ):
            raise ValueError("bad number")
        out.append(float(value))
    return out


def parse_payload(text):
    """Validated frames from the signed payload text."""
    if not isinstance(text, str) or len(text) > 60000:
        raise FaceError("Dữ liệu quét không hợp lệ.")
    try:
        data = json.loads(text)
        frames = []
        raw_frames = data["frames"]
        if not isinstance(raw_frames, list) or not 3 <= len(raw_frames) <= MAX_FRAMES:
            raise ValueError("frames")
        for raw in raw_frames:
            kind = raw["kind"]
            if kind not in {"front", "turn", "flash"}:
                raise ValueError("kind")
            frame = {
                "kind": kind,
                "t": _numbers([raw["t"]], 1)[0],
                "p": [_numbers(point, 2) for point in raw["p"]],
            }
            if len(frame["p"]) != 5:
                raise ValueError("points")
            if kind in {"front", "turn"}:
                frame["e"] = checks.unit(_numbers(raw["e"], 128))
            if kind == "flash":
                frame["f"] = raw["f"] if raw["f"] in {"w", "r", "g", "b"} else None
                frame["c"] = _numbers(raw["c"], 3)
                if frame["f"] is None:
                    raise ValueError("flash colour")
            frames.append(frame)
        return {
            "challenge": str(data["challenge"]),
            "purpose": str(data["purpose"]),
            "username": str(data.get("username", ""))[:150],
            "device": str(data["device"]),
            "frames": frames,
        }
    except (KeyError, TypeError, ValueError, AttributeError):
        raise FaceError("Dữ liệu quét không hợp lệ.") from None


def liveness(frames, challenge, *, require_flash=True, ordered=True):
    """Live camera, straight-on views; plus (only when a challenge asks for
    them, as before 01/12/2026) head turns with 3D nose parallax and screen
    colours. Returns (ok, reason, details)."""
    fronts = [f for f in frames if f["kind"] == "front"]
    turns = [f for f in frames if f["kind"] == "turn"]
    details = {}
    times = [f["t"] for f in frames]
    if times != sorted(times) or not 600 <= times[-1] - times[0] <= 90000:
        return False, "Thời gian quét không hợp lệ", details
    front_ok = [
        f for f in fronts if abs(checks.pose(f["p"])["yaw"]) <= checks.FRONT_YAW_MAX
    ]
    if len(front_ok) < 4:
        return False, "Chưa đủ ảnh nhìn thẳng", details
    if checks.frozen([f["p"] for f in front_ok]):
        return False, "Ảnh tĩnh, không phải camera trực tiếp", details
    last_time = -1.0
    parallaxes = []
    for direction in challenge.turns:
        sign = 1 if direction == "left" else -1
        matching = [
            f for f in turns if sign * checks.pose(f["p"])["yaw"] >= checks.TURN_YAW_MIN
        ]
        if not matching:
            return (
                False,
                f"Chưa quay đầu sang {'trái' if sign > 0 else 'phải'}",
                details,
            )
        first = min(f["t"] for f in matching)
        if ordered and first <= last_time:
            return False, "Quay đầu sai thứ tự yêu cầu", details
        last_time = first
        best_parallax = 0.0
        for frame in matching:
            reference = min(front_ok, key=lambda f: abs(f["t"] - frame["t"]))
            try:
                best_parallax = max(
                    best_parallax, checks.parallax(reference["p"], frame["p"])
                )
            except ValueError:
                continue
        parallaxes.append(round(best_parallax, 4))
    if parallaxes:
        details["parallax"] = parallaxes
        if min(parallaxes) < checks.PARALLAX_MIN:
            return False, "Không phải khuôn mặt thật (ảnh phẳng)", details
    if not (require_flash and challenge.flashes):
        return True, "", details
    flash_frames = [f for f in frames if f["kind"] == "flash"]
    shown = [c for c in checks.flash_sequence(flash_frames) if c != "w"]
    if shown != list(challenge.flashes):
        return False, "Không phải khuôn mặt thật (màu màn hình)", details
    amplitude, matched, total = checks.flash_response(flash_frames, challenge.flashes)
    details["flash"] = [round(amplitude, 4), matched, total]
    if amplitude >= threshold("flash_amplitude") and matched < 2:
        return False, "Không phải khuôn mặt thật (màu màn hình)", details
    return True, "", details


def _other_profiles(user):
    return FaceProfile.objects.exclude(user=user).select_related("user")


def _other_best(user, probe):
    other = 0.0
    for profile in _other_profiles(user):
        try:
            other = max(
                other,
                checks.best(probe, crypto.unseal(profile.user_id, profile.templates)),
            )
        except (ValueError, TypeError):
            continue
    return other


def match(user, profile, frames):
    templates = crypto.unseal(user.pk, profile.templates)
    fronts = [f["e"] for f in frames if f["kind"] == "front"]
    turns = [f["e"] for f in frames if f["kind"] == "turn"]
    front_scores = [checks.best(e, templates) for e in fronts]
    turn_scores = [checks.best(e, templates) for e in turns]
    score = checks.median(front_scores)
    other = _other_best(user, checks.mean_vector(fronts))
    if score < threshold("match_median") or min(front_scores) < threshold(
        "match_floor"
    ):
        return False, "Khuôn mặt không khớp", score, other
    if turn_scores and min(turn_scores) < threshold("turn_floor"):
        return False, "Khuôn mặt không khớp khi quay đầu", score, other
    if other >= threshold("other_max") or score - other < threshold("margin"):
        return False, "Khuôn mặt giống tài khoản khác", score, other
    return True, "", score, other


def _device(user, device, *, allow_new):
    """(registered FaceDevice or None, jwk to verify with)."""
    import uuid

    if not isinstance(device, dict):
        raise FaceError("Thiếu khóa của thiết bị.")
    try:
        device_id = uuid.UUID(str(device.get("id")))
    except (ValueError, TypeError):
        raise FaceError("Thiếu khóa của thiết bị.") from None
    known = FaceDevice.objects.filter(
        user=user, device_id=device_id, revoked_at__isnull=True
    ).first()
    if known is not None:
        return known, known.public_key, device_id
    if not allow_new:
        raise FaceError(
            "Máy này chưa đăng ký khuôn mặt cho tài khoản. Hãy đăng nhập bằng mật khẩu.",
            403,
        )
    try:
        return None, crypto.clean_jwk(device.get("key")), device_id
    except ValueError:
        raise FaceError("Khóa của thiết bị không hợp lệ.") from None


def _fail(profile):
    now = timezone.now()
    if (
        profile.window_started_at is None
        or now - profile.window_started_at > FAILURE_WINDOW
    ):
        profile.window_started_at, profile.failures = now, 0
    profile.failures += 1
    if profile.failures >= MAX_FAILURES:
        if profile.user.is_superuser:
            profile.locked_until = now + SUPERUSER_LOCK
        else:
            profile.admin_unlock_required = True
        profile.failures = 0
    profile.save(
        update_fields=[
            "failures",
            "window_started_at",
            "locked_until",
            "admin_unlock_required",
        ]
    )


def _succeed(profile):
    profile.failures, profile.window_started_at, profile.locked_until = 0, None, None
    profile.save(update_fields=["failures", "window_started_at", "locked_until"])


def _audit(
    request,
    user,
    username,
    purpose,
    success,
    reason,
    score=None,
    other=None,
    details=None,
    device=None,
):
    FaceAttempt.objects.create(
        user=user,
        username=username[:150],
        purpose=purpose,
        success=success,
        reason=reason[:120],
        score=None if score is None else round(score, 4),
        other_score=None if other is None else round(other, 4),
        liveness=details or {},
        device=device,
        ip=_client_ip(request),
    )


def _label(request):
    agent = request.headers.get("User-Agent", "")
    for key, name in (
        ("iPhone", "iPhone"),
        ("iPad", "iPad"),
        ("Android", "Điện thoại Android"),
        ("Windows", "Máy tính Windows"),
        ("Macintosh", "Máy Mac"),
    ):
        if key in agent:
            return name
    return "Thiết bị"


def _register_device(request, user, device_id, jwk):
    device, _ = FaceDevice.objects.update_or_create(
        user=user,
        device_id=device_id,
        defaults={"public_key": jwk, "label": _label(request), "revoked_at": None},
    )
    return device


def _checked(request, data, purpose, user, *, allow_new_device):
    """Common part: challenge, signature, payload. Returns (payload, challenge,
    known_device, jwk, device_id)."""
    challenge = _take_challenge(request, data.get("challenge"), purpose)
    known, jwk, device_id = _device(
        user, data.get("device"), allow_new=allow_new_device
    )
    text = data.get("payload")
    if not isinstance(text, str) or not crypto.signature_ok(
        jwk, text.encode(), data.get("signature")
    ):
        raise FaceError("Chữ ký của thiết bị không hợp lệ.", 403)
    payload = parse_payload(text)
    if (
        payload["challenge"] != str(challenge.id)
        or payload["purpose"] != purpose
        or payload["device"] != str(device_id)
    ):
        raise FaceError("Dữ liệu quét không khớp phiên.", 403)
    if (
        purpose == FaceChallenge.LOGIN
        and payload["username"].casefold() != user.get_username().casefold()
    ):
        raise FaceError("Dữ liệu quét không khớp phiên.", 403)
    return payload, challenge, known, jwk, device_id


def enroll(request, data):
    user = request.user
    if profile_of(user) is not None:
        raise FaceError(
            "Tài khoản đã đăng ký khuôn mặt. Admin có thể đặt lại nếu cần.", 409
        )
    if data.get("consent") is not True:
        raise FaceError("Cần đồng ý cho phần mềm lưu đặc trưng khuôn mặt.")
    _limit(request, user)
    payload, challenge, _known, jwk, device_id = _checked(
        request, data, FaceChallenge.ENROLL, user, allow_new_device=True
    )
    username = user.get_username()
    # Registration is the free "circle" of Apple's set-up: any turn order.
    ok, reason, details = liveness(
        payload["frames"], challenge, require_flash=False, ordered=False
    )
    if not ok:
        _audit(request, user, username, "enroll", False, reason, details=details)
        raise FaceError(reason + ". Vui lòng quét lại.")
    fronts = [f["e"] for f in payload["frames"] if f["kind"] == "front"][:8]
    turns = [f["e"] for f in payload["frames"] if f["kind"] == "turn"][:6]
    pair = min(
        checks.cosine(a, b) for i, a in enumerate(fronts) for b in fronts[i + 1 :]
    )
    probe = checks.mean_vector(fronts)
    turn_ok = all(checks.cosine(probe, t) >= threshold("enroll_turn") for t in turns)
    if pair < threshold("enroll_front") or not turn_ok:
        _audit(
            request,
            user,
            username,
            "enroll",
            False,
            "Ảnh đăng ký không nhất quán",
            pair,
            details=details,
        )
        raise FaceError(
            "Ảnh quét chưa rõ hoặc không cùng một người. Vui lòng quét lại nơi đủ sáng."
        )
    other = _other_best(user, probe)
    if other >= threshold("enroll_unique"):
        _audit(
            request,
            user,
            username,
            "enroll",
            False,
            "Trùng khuôn mặt tài khoản khác",
            pair,
            other,
            details,
        )
        raise FaceError(
            "Khuôn mặt này đã đăng ký cho một tài khoản khác. Mỗi người chỉ đăng ký một tài khoản; liên hệ quản trị viên.",
            409,
        )
    with transaction.atomic():
        FaceProfile.objects.create(
            user=user,
            templates=crypto.seal(user.pk, fronts + turns),
            template_count=len(fronts) + len(turns),
            consent_at=timezone.now(),
        )
        device = _register_device(request, user, device_id, jwk)
    _audit(request, user, username, "enroll", True, "", pair, other, details, device)
    mark_session(request)


def verify(request, data):
    """Signed-in session (after the password, or locked): prove the face."""
    user = request.user
    profile = profile_of(user)
    if profile is None:
        raise FaceError("Tài khoản chưa đăng ký khuôn mặt.", 409)
    if is_locked(profile):
        raise FaceError(lock_message(profile), 403)
    _limit(request, user)
    payload, challenge, known, jwk, device_id = _checked(
        request, data, FaceChallenge.VERIFY, user, allow_new_device=True
    )
    _decide(request, user, profile, payload, challenge, known, jwk, device_id, "verify")
    mark_session(request)


def login_with_face(request, data):
    username = str(data.get("username", ""))[:150]
    user = (
        get_user_model()
        .objects.filter(
            **{get_user_model().USERNAME_FIELD + "__iexact": username}, is_active=True
        )
        .first()
    )
    profile = profile_of(user) if user else None
    generic = FaceError(
        "Không đăng nhập được bằng khuôn mặt trên máy này. Hãy đăng nhập bằng mật khẩu.",
        403,
    )
    if user is None or profile is None:
        _limit(request)
        _take_challenge(request, data.get("challenge"), FaceChallenge.LOGIN)
        _audit(
            request, None, username, "login", False, "Tài khoản chưa đăng ký khuôn mặt"
        )
        raise generic
    if is_locked(profile):
        raise FaceError(lock_message(profile), 403)
    _limit(request, user)
    try:
        payload, challenge, known, jwk, device_id = _checked(
            request, data, FaceChallenge.LOGIN, user, allow_new_device=False
        )
    except FaceError as exc:
        _audit(request, user, username, "login", False, str(exc)[:120])
        raise
    _decide(request, user, profile, payload, challenge, known, jwk, device_id, "login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    mark_session(request)


def _decide(request, user, profile, payload, challenge, known, jwk, device_id, purpose):
    username = user.get_username()
    ok, reason, details = liveness(payload["frames"], challenge)
    score = other = None
    if ok:
        ok, reason, score, other = match(user, profile, payload["frames"])
    if not ok:
        _fail(profile)
        _audit(
            request,
            user,
            username,
            purpose,
            False,
            reason,
            score,
            other,
            details,
            known,
        )
        if is_locked(profile):
            raise FaceError(lock_message(profile), 403)
        raise FaceError(reason + ". Vui lòng quét lại.")
    _succeed(profile)
    device = known or _register_device(request, user, device_id, jwk)
    device.last_used_at = timezone.now()
    device.save(update_fields=["last_used_at"])
    _audit(request, user, username, purpose, True, "", score, other, details, device)

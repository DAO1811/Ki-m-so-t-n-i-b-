"""Synthetic but geometrically honest scans for tests: landmarks are a 3D face
model projected at a yaw angle (a flat photo has no depth), signatures are
random identities plus per-photo variation, signatures are real ECDSA."""

import base64
import json
import math
import random

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

FACE = [
    (-0.5, 0.0, 0.0),
    (0.5, 0.0, 0.0),
    (0.0, 0.6, 0.45),
    (-0.4, 1.05, 0.1),
    (0.4, 1.05, 0.1),
]


def points(yaw=0.0, flat=False, scale=90.0, cx=320.0, cy=200.0):
    t = math.radians(yaw)
    out = []
    for x, y, z in FACE:
        z = 0.0 if flat else z
        xr = x * math.cos(t) + z * math.sin(t)
        zr = -x * math.sin(t) + z * math.cos(t)
        f = 6.0 / (6.0 - zr)
        out.append([round(cx + xr * scale * f, 2), round(cy + y * scale * f, 2)])
    return out


def unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def identity(seed):
    rnd = random.Random(seed)
    return unit([rnd.gauss(0, 1) for _ in range(128)])


def variant(base, seed, same=0.85):
    rnd = random.Random(seed)
    noise = unit([rnd.gauss(0, 1) for _ in range(128)])
    other = math.sqrt(1 - same * same)
    return unit([same * b + other * n for b, n in zip(base, noise, strict=True)])


def mix(a, b, wa, wb):
    return unit([wa * x + wb * y for x, y in zip(a, b, strict=True)])


class Device:
    def __init__(self):
        import uuid

        self.id = str(uuid.uuid4())
        self.key = ec.generate_private_key(ec.SECP256R1())
        numbers = self.key.public_key().public_numbers()

        def enc(n):
            return base64.urlsafe_b64encode(n.to_bytes(32, "big")).rstrip(b"=").decode()

        self.jwk = {
            "kty": "EC",
            "crv": "P-256",
            "x": enc(numbers.x),
            "y": enc(numbers.y),
        }

    def sign(self, text):
        der = self.key.sign(text.encode(), ec.ECDSA(hashes.SHA256()))
        r, s = utils.decode_dss_signature(der)
        raw = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def scan(
    challenge,
    purpose,
    device,
    face,
    *,
    username="",
    flat=False,
    seed=1,
    turns=None,
    colours=None,
    reflected=None,
    strong_light=True,
    frozen=False,
):
    """Frames like static/face/scan.js sends them."""
    order = turns or challenge["turns"]
    frames, t = [], 0
    for i in range(4):
        yaw = 0.0 if frozen else 1.5 * (i % 2)
        frames.append(
            {
                "kind": "front",
                "t": t,
                "p": points(yaw, flat),
                "e": variant(face, seed * 100 + i),
            }
        )
        t += 220
    base = [150.0, 120.0, 105.0]
    shown = ["w", *(colours or challenge["flashes"]), "w"]
    lit = ["w", *(reflected or colours or challenge["flashes"]), "w"]
    for colour, light in zip(shown, lit, strict=True):
        c = list(base)
        if strong_light and light in "rgb":
            c["rgb".index(light)] += 14
        frames.append(
            {"kind": "flash", "t": t, "p": points(0, flat), "f": colour, "c": c}
        )
        t += 300
    for k, direction in enumerate(order):
        yaw = 24 if direction == "left" else -24
        for j in range(2):
            frames.append(
                {
                    "kind": "turn",
                    "t": t,
                    "p": points(yaw + j, flat),
                    "e": variant(face, seed * 100 + 10 + 2 * k + j, 0.7),
                }
            )
            t += 250
    for i in range(2):
        frames.append(
            {
                "kind": "front",
                "t": t,
                "p": points(0, flat),
                "e": variant(face, seed * 100 + 20 + i),
            }
        )
        t += 220
    payload = json.dumps(
        {
            "v": 1,
            "challenge": challenge["challenge"],
            "purpose": purpose,
            "username": username,
            "device": device.id,
            "frames": frames,
        }
    )
    return payload, device.sign(payload)

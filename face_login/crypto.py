"""Encryption of face signatures at rest and device-key signatures."""

import base64
import json
import os

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings

VERSION = b"f1"


def b64url(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError("bad base64url")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _key():
    configured = getattr(settings, "FACE_TEMPLATE_KEY", "")
    if configured:
        key = base64.b64decode(configured)
        if len(key) != 32:
            raise ValueError("FACE_TEMPLATE_KEY must be 32 bytes (base64)")
        return key
    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"ksnb-face-login",
        info=b"face-templates-v1",
    ).derive(settings.SECRET_KEY.encode())


def seal(user_id, vectors):
    """AES-GCM, bound to the user id so rows cannot be swapped between users."""
    nonce = os.urandom(12)
    data = json.dumps([[round(x, 6) for x in v] for v in vectors]).encode()
    sealed = AESGCM(_key()).encrypt(nonce, data, f"user:{user_id}".encode())
    return VERSION + nonce + sealed


def unseal(user_id, blob):
    blob = bytes(blob)
    if blob[:2] != VERSION:
        raise ValueError("unknown template format")
    plain = AESGCM(_key()).decrypt(blob[2:14], blob[14:], f"user:{user_id}".encode())
    return json.loads(plain)


def public_key(jwk):
    """P-256 public key from a WebCrypto JWK; raises ValueError if malformed."""
    if not isinstance(jwk, dict) or jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("not a P-256 key")
    x, y = b64url(jwk.get("x", "")), b64url(jwk.get("y", ""))
    if len(x) != 32 or len(y) != 32:
        raise ValueError("bad key size")
    numbers = ec.EllipticCurvePublicNumbers(
        int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()
    )
    return numbers.public_key()


def clean_jwk(jwk):
    public_key(jwk)
    return {"kty": "EC", "crv": "P-256", "x": jwk["x"], "y": jwk["y"]}


def signature_ok(jwk, payload, signature):
    """WebCrypto ECDSA P-256/SHA-256 signature (raw r||s, base64url)."""
    try:
        raw = b64url(signature)
        if len(raw) != 64:
            return False
        der = utils.encode_dss_signature(
            int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")
        )
        public_key(jwk).verify(der, payload, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False

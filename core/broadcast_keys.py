"""Ed25519 signing for MarwanaOS broadcasts.

Replaces the forgeable SHA-256 "digest signature" with real public-key
cryptography. The owner installation holds the private key; every broadcast
carries the detached signature plus the public key and a key fingerprint
(``key_id``). Clients verify against a pinned trust store.

Trust model
-----------
- ``broadcast_signing_pubkey`` in ``config.json`` is the strongest pin: a
  manually provisioned public key that clients MUST match.
- Otherwise the first broadcast ever seen establishes the root of trust
  (TOFU): its ``key_id`` -> ``signing_pubkey`` pair is stored in
  ``trusted_signing_keys.json``. Later messages with the same ``key_id``
  must carry the identical public key, and messages signed by an unknown
  ``key_id`` are rejected once any key is pinned.
- Key rotation therefore requires either the config pin or a manual entry
  in ``trusted_signing_keys.json`` — an attacker who compromises the feed
  cannot silently introduce a new key after bootstrap.

Files (all under ``APP_DATA_DIR / "broadcasts"``):
- ``broadcast_signing_key.pem``    private key (owner only, never leaves disk)
- ``trusted_signing_keys.json``   {key_id: public_key_b64} trust store
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from core.config import APP_DATA_DIR, load_config
from core.logger import get_logger
from core.storage import atomic_write, read_json

logger = get_logger("BroadcastKeys")

KEYS_DIR = APP_DATA_DIR / "broadcasts"
PRIVATE_KEY_FILE = KEYS_DIR / "broadcast_signing_key.pem"
TRUSTED_KEYS_FILE = KEYS_DIR / "trusted_signing_keys.json"
CONFIG_PIN_KEY = "broadcast_signing_pubkey"

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    _HAS_CRYPTO = True
except Exception:  # pragma: no cover - cryptography is a hard dependency
    _HAS_CRYPTO = False


def crypto_available() -> bool:
    return _HAS_CRYPTO


def _ensure_dir() -> None:
    KEYS_DIR.mkdir(parents=True, exist_ok=True)


def public_key_b64(public_key: "Ed25519PublicKey") -> str:
    raw = public_key.public_bytes(
        serialization.Encoding.Raw,
        serialization.PublicFormat.Raw,
    )
    return base64.urlsafe_b64encode(raw).decode("ascii")


def key_id_for_public_b64(pubkey_b64: str) -> str:
    """Stable fingerprint of a public key (first 16 hex chars of SHA-256)."""
    try:
        raw = base64.urlsafe_b64decode(pubkey_b64.encode("ascii"))
    except Exception:
        raw = pubkey_b64.encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def _load_private_key() -> "Ed25519PrivateKey | None":
    if not _HAS_CRYPTO or not PRIVATE_KEY_FILE.exists():
        return None
    try:
        pem = PRIVATE_KEY_FILE.read_bytes()
        return serialization.load_pem_private_key(pem, password=None)
    except Exception as err:
        logger.warning("Could not load broadcast signing key: %s", err)
        return None


def _save_private_key(private_key: "Ed25519PrivateKey") -> None:
    _ensure_dir()
    pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    atomic_write(PRIVATE_KEY_FILE, pem)
    try:
        os.chmod(PRIVATE_KEY_FILE, 0o600)
    except OSError:
        pass  # Windows ACLs differ; best-effort only


def owner_keypair() -> tuple["Ed25519PrivateKey", "Ed25519PublicKey"] | None:
    """Return the owner's (private, public) keypair, generating on first use."""
    if not _HAS_CRYPTO:
        return None
    private_key = _load_private_key()
    if private_key is None:
        private_key = Ed25519PrivateKey.generate()
        _save_private_key(private_key)
        logger.info("Generated new broadcast ed25519 signing key.")
    return private_key, private_key.public_key()


def owner_public_key_b64() -> str | None:
    """Public key of the owner signing keypair, or None if unavailable."""
    pair = owner_keypair()
    if pair is None:
        return None
    return public_key_b64(pair[1])


def canonical_payload(message: dict[str, Any]) -> bytes:
    """Deterministic bytes that are covered by the signature.

    Everything except the ``signature`` field itself is signed, so the
    payload binds id, content, status, retraction timestamp and the key
    material fields.
    """
    payload = {k: v for k, v in message.items() if k != "signature"}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sign_message(message: dict[str, Any]) -> dict[str, Any]:
    """Sign a broadcast dict in place; returns it. Falls back to clearing
    the signature fields when no key is available (message stays unsigned)."""
    pair = owner_keypair()
    if pair is None:
        message["signature_alg"] = ""
        message["key_id"] = ""
        message["signing_pubkey"] = ""
        message["signature"] = ""
        return message
    private_key, public_key = pair
    pubkey_b64 = public_key_b64(public_key)
    message["signature_alg"] = "ed25519"
    message["key_id"] = key_id_for_public_b64(pubkey_b64)
    message["signing_pubkey"] = pubkey_b64
    signature = private_key.sign(canonical_payload(message))
    message["signature"] = signature.hex()
    return message


def resign_if_signed(message: dict[str, Any]) -> dict[str, Any]:
    """Re-sign a message that was previously ed25519-signed (e.g. after a
    status change such as retraction). Legacy digest-only messages are left
    untouched."""
    if message.get("signature_alg") != "ed25519":
        return message
    return sign_message(message)


def _load_trusted_keys() -> dict[str, str]:
    data = read_json(TRUSTED_KEYS_FILE, default={})
    return data if isinstance(data, dict) else {}


def _save_trusted_keys(keys: dict[str, str]) -> None:
    _ensure_dir()
    atomic_write(TRUSTED_KEYS_FILE, json.dumps(keys, indent=2))


def _config_pinned_pubkey() -> str | None:
    try:
        value = load_config().get(CONFIG_PIN_KEY)
    except Exception:
        return None
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _resolve_public_key(message: dict[str, Any]) -> tuple[str | None, str]:
    """Return ``(public_key_b64, rejection_reason)`` for a broadcast.

    A non-empty reason means the key is not trusted and the message must be
    dropped before signature verification is even attempted.
    """
    key_id = str(message.get("key_id") or "")
    pubkey_b64 = str(message.get("signing_pubkey") or "")

    if not key_id or not pubkey_b64:
        return None, "missing key material"
    if key_id_for_public_b64(pubkey_b64) != key_id:
        return None, "key_id does not match signing_pubkey"

    pinned = _config_pinned_pubkey()
    if pinned is not None:
        if pinned != pubkey_b64:
            return None, "signing key differs from configured pin"
        return pinned, ""

    trusted = _load_trusted_keys()
    known = trusted.get(key_id)
    if known is not None:
        if known != pubkey_b64:
            return None, "public key changed for a known key_id"
        return known, ""

    if not trusted:
        # Bootstrap: first broadcast ever seen becomes the trust root.
        from core.data_lock import data_lock
        with data_lock():
            trusted = _load_trusted_keys()
            trusted[key_id] = pubkey_b64
            _save_trusted_keys(trusted)
        logger.info("Trusted broadcast signing key pinned (TOFU): %s", key_id)
        return pubkey_b64, ""

    return None, f"unknown signing key_id {key_id}"


def verify_message(message: dict[str, Any]) -> tuple[bool, str]:
    """Verify a broadcast's ed25519 signature. Returns ``(ok, reason)``."""
    if not _HAS_CRYPTO:
        return False, "crypto library unavailable"
    if message.get("signature_alg") != "ed25519":
        return False, "not an ed25519-signed broadcast (legacy/unsigned)"
    signature_hex = str(message.get("signature") or "")
    if not signature_hex:
        return False, "missing signature"

    pubkey_b64, reason = _resolve_public_key(message)
    if reason:
        return False, reason

    try:
        raw = base64.urlsafe_b64decode(pubkey_b64.encode("ascii"))
        public_key = Ed25519PublicKey.from_public_bytes(raw)
        public_key.verify(bytes.fromhex(signature_hex), canonical_payload(message))
        return True, ""
    except Exception as err:
        return False, f"signature mismatch: {err}"


def owner_key_status() -> dict[str, Any]:
    """Summary for UI display. Read-only: does NOT generate a key — key
    generation happens lazily on the first signed publish."""
    if not _HAS_CRYPTO:
        return {"available": False, "key_id": "", "pubkey_b64": ""}
    private_key = _load_private_key()
    if private_key is None:
        return {"available": False, "key_id": "", "pubkey_b64": ""}
    pubkey_b64 = public_key_b64(private_key.public_key())
    return {
        "available": True,
        "key_id": key_id_for_public_b64(pubkey_b64),
        "pubkey_b64": pubkey_b64,
    }

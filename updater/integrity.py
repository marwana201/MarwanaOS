"""Cryptographic integrity and authenticity primitives for MarwanaOS.

Implements Ed25519 digital signature verification and SHA-256 payload verification.
The private signing key is strictly kept offline/out-of-tree; only the public verification
key is embedded in the client.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

# Default official MarwanaOS Release Verification Public Key (Ed25519 hex-encoded)
# Generated offline for production release signing.
OFFICIAL_RELEASE_PUBLIC_KEY = (
    "df6e24e5f596d4ddecdb133f23afccbfceaf99dfeeb070aa955e576dfd67092f"
)


class SignatureVerificationError(RuntimeError):
    """Raised when release signature verification fails or cryptographic primitives are missing."""


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute hex-encoded SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest().lower()


def verify_sha256(path: Path, expected: str) -> bool:
    """Verify that a file matches an expected SHA-256 hex digest."""
    return sha256_file(path).lower() == expected.lower().strip()


def verify_ed25519_signature(
    public_key_hex: str,
    message: bytes,
    signature_hex: str,
) -> bool:
    """Verify an Ed25519 digital signature against a byte payload.

    Returns True if valid.
    Raises SignatureVerificationError or returns False on failure.
    """
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError as exc:
        raise SignatureVerificationError(
            "Cryptography provider not available for Ed25519 verification."
        ) from exc

    try:
        pub_bytes = bytes.fromhex(public_key_hex.strip())
        sig_bytes = bytes.fromhex(signature_hex.strip())
        if len(pub_bytes) != 32 or len(sig_bytes) != 64:
            return False

        public_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)
        public_key.verify(sig_bytes, message)
        return True
    except Exception:
        return False


def canonicalize_manifest_payload(manifest_data: dict[str, Any]) -> bytes:
    """Return canonical JSON UTF-8 bytes for signing/verifying a release manifest.

    Excludes any outer 'signature' or 'ed25519_signature' field and sorts keys.
    """
    payload = {k: v for k, v in manifest_data.items() if k not in {"signature", "ed25519_signature"}}
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_manifest_authenticity(
    manifest_dict: dict[str, Any],
    public_key_hex: str = OFFICIAL_RELEASE_PUBLIC_KEY,
) -> bool:
    """Verify authenticity of a release manifest.

    Checks:
    1. Presence of 'ed25519_signature' (or 'signature') in hex format.
    2. Verification of canonical payload with the embedded public key.
    """
    sig = manifest_dict.get("ed25519_signature") or manifest_dict.get("signature")
    if not isinstance(sig, str) or not sig.strip():
        return False

    payload_bytes = canonicalize_manifest_payload(manifest_dict)
    return verify_ed25519_signature(public_key_hex, payload_bytes, sig)

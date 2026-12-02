"""Central Owner Authentication and Session Management for MarwanaOS.
Provides strict owner authentication, authorization lock, and anti-tamper tracking:
- Explicit single-owner provisioning model requiring an out-of-band Master Provisioning Token
- Persistent tamper-resistant registration state (lock token) preventing unauthenticated re-registration
- Memory-hard password verification using standard library hashlib.scrypt
- Token-based time-limited sessions with revocation
- Audit logging of all access and management attempts
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
from typing import Any

from core import audit_chain
from core.config import APP_DATA_DIR
from core.logger import get_logger
from core.storage import atomic_write, read_json

logger = get_logger("OwnerAuth")

SECURITY_DIR = APP_DATA_DIR / "security"
OWNER_DATA_FILE = SECURITY_DIR / "owner_registry.json"
OWNER_LOCK_FILE = SECURITY_DIR / "owner_lock.json"
PROVISIONING_TOKEN_FILE = SECURITY_DIR / "provisioning.token"
AUDIT_LOG_FILE = SECURITY_DIR / "owner_audit.json"

SESSION_DURATION_HOURS = 2


@dataclass
class OwnerProfile:
    owner_id: str
    owner_handle: str
    password_hash: str
    salt: str
    registered_at: str
    is_provisioned: bool = True
    public_signing_key: str = ""


@dataclass
class OwnerSession:
    token: str
    owner_id: str
    created_at: str
    expires_at: str
    revoked: bool = False

    def is_valid(self) -> bool:
        if self.revoked:
            return False
        try:
            return datetime.now() < datetime.fromisoformat(self.expires_at)
        except Exception:
            return False


class OwnerAuthService:
    """Manages secure authentication, session verification and audit tracking for the owner."""

    _instance: OwnerAuthService | None = None
    _lock = threading.RLock()

    def __new__(cls) -> OwnerAuthService:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._lock = threading.RLock()
        self._active_sessions: dict[str, OwnerSession] = {}
        self._failed_attempts = 0
        self._lockout_until: datetime | None = None
        self._ensure_storage()

    def _ensure_storage(self) -> None:
        SECURITY_DIR.mkdir(parents=True, exist_ok=True)

    def is_provisioned(self) -> bool:
        """Return True if an official owner profile has already been provisioned."""
        with self._lock:
            data = read_json(OWNER_DATA_FILE, default=None)
            return isinstance(data, dict) and bool(data.get("is_provisioned"))

    def is_lock_active(self) -> bool:
        """Return True if the immutable registration lock is active."""
        with self._lock:
            data = read_json(OWNER_LOCK_FILE, default=None)
            return isinstance(data, dict) and bool(data.get("lock_active"))

    def is_tampered(self) -> bool:
        """Detect if owner_registry.json was deleted or corrupted while lock is active."""
        with self._lock:
            if self.is_lock_active():
                # Lock is active: owner_registry.json MUST exist, be valid JSON, and have matching owner_id
                data = read_json(OWNER_DATA_FILE, default=None)
                lock = read_json(OWNER_LOCK_FILE, default={})
                if not isinstance(data, dict) or not data.get("is_provisioned"):
                    return True
                if data.get("owner_id") != lock.get("owner_id"):
                    return True
            return False

    def get_owner_handle(self) -> str | None:
        """Return the handle of the provisioned owner, or None."""
        with self._lock:
            data = read_json(OWNER_DATA_FILE, default=None)
            if isinstance(data, dict):
                return data.get("owner_handle")
            return None

    def has_provisioning_token(self) -> bool:
        """Return True if an authorized provisioning token file exists."""
        with self._lock:
            return PROVISIONING_TOKEN_FILE.is_file() and PROVISIONING_TOKEN_FILE.stat().st_size > 0

    def generate_provisioning_token(self) -> str:
        """Generate a one-time provisioning token via explicit local admin invocation."""
        with self._lock:
            if self.is_provisioned() or self.is_lock_active():
                raise RuntimeError("Cannot generate token: Owner is already provisioned or locked.")
            token = secrets.token_hex(24)
            data = {
                "token_hash": hashlib.sha256(token.encode("utf-8")).hexdigest(),
                "created_at": datetime.now().isoformat(),
            }
            atomic_write(PROVISIONING_TOKEN_FILE, json.dumps(data, indent=2))
            self._record_audit("PROVISIONING_TOKEN_GENERATED", "Provisioning authorization token generated.", True)
            return token

    def verify_provisioning_token(self, candidate_token: str) -> bool:
        """Verify the candidate provisioning token against the stored hash."""
        with self._lock:
            if not self.has_provisioning_token():
                return False
            data = read_json(PROVISIONING_TOKEN_FILE, default={})
            stored_hash = data.get("token_hash", "")
            cand_hash = hashlib.sha256(candidate_token.strip().encode("utf-8")).hexdigest()
            return hmac.compare_digest(cand_hash, stored_hash)

    def provision_owner(
        self,
        owner_handle: str,
        secret: str,
        provisioning_token: str,
    ) -> tuple[bool, str]:
        """Securely provision the first official owner.
        Requires valid out-of-band provisioning authorization token.
        Cannot be re-run once provisioned or if lock is active.
        """
        with self._lock:
            if self.is_tampered():
                self._record_audit("PROVISION_TAMPER_DETECTED", "Tampering detected: Lock active but registry altered", False)
                return False, "Security Lock Active: Owner registration has been tampered with or locked."

            if self.is_provisioned() or self.is_lock_active():
                self._record_audit("PROVISION_FAILED", "Owner already provisioned or locked", False)
                return False, "Owner profile has already been provisioned."

            # Verify provisioning authorization token
            if not self.has_provisioning_token():
                self._record_audit("PROVISION_NO_TOKEN", "Provisioning attempted without authorization token", False)
                return False, "Registration not authorized: No provisioning token found. Generate via management CLI."

            if not self.verify_provisioning_token(provisioning_token):
                self._record_audit("PROVISION_INVALID_TOKEN", "Invalid provisioning token presented", False)
                return False, "Invalid provisioning authorization token."

            handle = str(owner_handle).strip()
            if len(handle) < 3:
                return False, "Owner handle must be at least 3 characters."
            if len(secret) < 10:
                return False, "Master Passphrase must be at least 10 characters."

            # Generate random salt
            salt = secrets.token_hex(32)
            # scrypt memory-hard key derivation (N=16384, r=8, p=1)
            derived = hashlib.scrypt(
                secret.encode("utf-8"),
                salt=salt.encode("utf-8"),
                n=16384,
                r=8,
                p=1,
                maxmem=32 * 1024 * 1024,
            ).hex()

            owner_id = secrets.token_hex(16)
            profile = OwnerProfile(
                owner_id=owner_id,
                owner_handle=handle,
                password_hash=derived,
                salt=salt,
                registered_at=datetime.now().isoformat(),
                is_provisioned=True,
            )

            # Write primary registry
            atomic_write(OWNER_DATA_FILE, json.dumps(asdict(profile), indent=2))

            # Write separate immutable lock record
            lock_data = {
                "lock_active": True,
                "owner_id": owner_id,
                "owner_handle": handle,
                "locked_at": datetime.now().isoformat(),
            }
            atomic_write(OWNER_LOCK_FILE, json.dumps(lock_data, indent=2))

            # Consume / destroy one-time provisioning token
            try:
                PROVISIONING_TOKEN_FILE.unlink(missing_ok=True)
            except Exception:
                pass

            self._record_audit("OWNER_PROVISIONED", f"Owner '{handle}' successfully provisioned and locked.", True)
            logger.info("Owner profile provisioned successfully for '%s'.", handle)
            return True, "Owner profile provisioned successfully."

    def authenticate(self, handle: str, secret: str) -> tuple[OwnerSession | None, str]:
        """Authenticate the owner and issue a time-limited session token.
        Enforces lockout on brute-force attempts.
        """
        with self._lock:
            now = datetime.now()
            if self._lockout_until and now < self._lockout_until:
                diff = int((self._lockout_until - now).total_seconds())
                self._record_audit("AUTH_LOCKOUT", f"Attempt during lockout ({diff}s remaining)", False)
                return None, f"Too many failed attempts. Try again in {diff} seconds."

            if self.is_tampered():
                self._record_audit("AUTH_TAMPER", "Tampering detected during authentication", False)
                return None, "Security Error: Authentication files tampered or damaged."

            data = read_json(OWNER_DATA_FILE, default=None)
            if not isinstance(data, dict) or not data.get("is_provisioned"):
                self._record_audit("AUTH_NO_PROFILE", "Authentication attempted without provisioned owner", False)
                return None, "No owner profile provisioned."

            stored_handle = data.get("owner_handle", "")
            if not hmac.compare_digest(handle.strip().lower(), stored_handle.lower()):
                self._handle_failed_attempt()
                self._record_audit("AUTH_HANDLE_MISMATCH", f"Invalid handle attempt: {handle}", False)
                return None, "Invalid owner handle or secret."

            salt = data.get("salt", "")
            stored_hash = data.get("password_hash", "")
            candidate_hash = hashlib.scrypt(
                secret.encode("utf-8"),
                salt=salt.encode("utf-8"),
                n=16384,
                r=8,
                p=1,
                maxmem=32 * 1024 * 1024,
            ).hex()

            if not hmac.compare_digest(candidate_hash, stored_hash):
                self._handle_failed_attempt()
                self._record_audit("AUTH_INVALID_SECRET", f"Invalid secret for {handle}", False)
                return None, "Invalid owner handle or secret."

            # Successful authentication
            self._failed_attempts = 0
            self._lockout_until = None

            # Auto-sync missing owner_lock.json for existing authenticated owner
            owner_id = data.get("owner_id", "owner")
            if not self.is_lock_active():
                lock_data = {
                    "lock_active": True,
                    "owner_id": owner_id,
                    "owner_handle": handle,
                    "locked_at": now.isoformat(),
                    "lock_migrated_at": now.isoformat(),
                }
                atomic_write(OWNER_LOCK_FILE, json.dumps(lock_data, indent=2))
                self._record_audit("OWNER_LOCK_MIGRATED", f"Owner lock auto-synchronized for existing owner '{handle}'.", True)
                logger.info("Owner lock migrated and synchronized for '%s'.", handle)

            token = secrets.token_urlsafe(48)
            expires_at = (now + timedelta(hours=SESSION_DURATION_HOURS)).isoformat()
            session = OwnerSession(
                token=token,
                owner_id=owner_id,
                created_at=now.isoformat(),
                expires_at=expires_at,
                revoked=False,
            )
            self._active_sessions[token] = session
            self._record_audit("AUTH_SUCCESS", f"Owner '{handle}' authenticated successfully", True)
            logger.info("Owner session created successfully for '%s'.", handle)
            return session, "Authentication successful."

    def verify_session(self, token: str) -> bool:
        """Verify that a session token is active, valid and not expired/revoked."""
        with self._lock:
            session = self._active_sessions.get(token)
            if session is None or not session.is_valid():
                return False
            return True

    def revoke_session(self, token: str) -> bool:
        """Revoke a currently active session token."""
        with self._lock:
            session = self._active_sessions.get(token)
            if session:
                session.revoked = True
                self._record_audit("SESSION_REVOKED", f"Session token revoked for {session.owner_id}", True)
                return True
            return False

    def _handle_failed_attempt(self) -> None:
        self._failed_attempts += 1
        if self._failed_attempts >= 5:
            self._lockout_until = datetime.now() + timedelta(minutes=5)
            logger.warning("Owner authentication rate limit reached: locked out for 5 minutes.")

    def _record_audit(self, action: str, details: str, success: bool) -> None:
        """Append an immutable audit entry."""
        try:
            entry = {
                "timestamp": datetime.now().isoformat(),
                "action": action,
                "details": details,
                "success": success,
            }
            log = read_json(AUDIT_LOG_FILE, default=[])
            if not isinstance(log, list):
                log = []
            log.append(entry)
            # Retain last 200 security audit events
            if len(log) > 200:
                log = log[-200:]
            atomic_write(AUDIT_LOG_FILE, json.dumps(log, indent=2))
        except Exception as err:
            logger.error("Failed to write security audit log: %s", err)

        # Tamper-evident hash-chained companion log (Phase A). The v1 file
        # above stays the primary record; the chain adds seq/prev_hash
        # integrity and monthly rotation. Never raises.
        audit_chain.append_event(
            AUDIT_LOG_FILE,
            action=action,
            details=details,
            success=success,
        )

    def get_audit_log(self, token: str) -> list[dict[str, Any]] | None:
        """Return the security audit entries if caller holds a valid session token."""
        if not self.verify_session(token):
            return None
        with self._lock:
            log = read_json(AUDIT_LOG_FILE, default=[])
            return list(reversed(log)) if isinstance(log, list) else []

    # ------------------------------------------------------------------
    # Phase A: Security Center support (local owner security only)
    # ------------------------------------------------------------------

    @staticmethod
    def _session_handle(token: str) -> str:
        """Non-reversible short handle for a session token (safe to display)."""
        return hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]

    @staticmethod
    def _secret_matches(profile_data: dict[str, Any], secret: str) -> bool:
        """Verify a passphrase against stored scrypt hash/salt."""
        salt = str(profile_data.get("salt", ""))
        stored_hash = str(profile_data.get("password_hash", ""))
        if not salt or not stored_hash:
            return False
        candidate_hash = hashlib.scrypt(
            secret.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=16384,
            r=8,
            p=1,
            maxmem=32 * 1024 * 1024,
        ).hex()
        return hmac.compare_digest(candidate_hash, stored_hash)

    def get_security_overview(self) -> dict[str, Any]:
        """Snapshot of local owner security state for the Security Center."""
        with self._lock:
            lockout = self.get_lockout_status()
            active = [
                s for s in self._active_sessions.values()
                if not s.revoked and s.is_valid()
            ]
            return {
                "provisioned": self.is_provisioned(),
                "handle": self.get_owner_handle(),
                "lock_active": self.is_lock_active(),
                "tampered": self.is_tampered(),
                "failed_attempts": self._failed_attempts,
                "lockout": lockout,
                "active_session_count": len(active),
                "session_duration_hours": SESSION_DURATION_HOURS,
            }

    def get_lockout_status(self) -> dict[str, Any]:
        """Current brute-force lockout state (in-memory, per-process)."""
        with self._lock:
            now = datetime.now()
            remaining = 0
            locked = False
            if self._lockout_until and now < self._lockout_until:
                locked = True
                remaining = int((self._lockout_until - now).total_seconds())
            return {
                "locked": locked,
                "remaining_seconds": remaining,
                "failed_attempts": self._failed_attempts,
                "max_attempts": 5,
            }

    def list_sessions(self, current_token: str) -> list[dict[str, Any]]:
        """List active/recent owner sessions WITHOUT exposing tokens.

        Each entry carries a non-reversible ``handle`` (SHA-256 prefix of
        the token) usable with ``revoke_session_by_handle``.
        """
        if not self.verify_session(current_token):
            return []
        with self._lock:
            rows = []
            for token, session in self._active_sessions.items():
                rows.append({
                    "handle": self._session_handle(token),
                    "created_at": session.created_at,
                    "expires_at": session.expires_at,
                    "revoked": session.revoked,
                    "valid": session.is_valid(),
                    "is_current": hmac.compare_digest(token, current_token),
                })
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return rows

    def revoke_session_by_handle(
        self, current_token: str, session_handle: str
    ) -> tuple[bool, str]:
        """Revoke a non-current session identified by its display handle."""
        if not self.verify_session(current_token):
            return False, "Unauthorized: valid owner session required."
        with self._lock:
            for token, session in self._active_sessions.items():
                if (
                    self._session_handle(token) == session_handle
                    and not hmac.compare_digest(token, current_token)
                ):
                    if session.revoked:
                        return False, "Session already revoked."
                    session.revoked = True
                    self._record_audit(
                        "SESSION_REVOKED",
                        f"Session {session_handle} revoked via Security Center",
                        True,
                    )
                    return True, "Session revoked."
            return False, "Session not found."

    def revoke_other_sessions(self, current_token: str) -> tuple[int, str]:
        """Revoke every valid session except the caller's. Returns count."""
        if not self.verify_session(current_token):
            return 0, "Unauthorized: valid owner session required."
        with self._lock:
            count = 0
            for token, session in self._active_sessions.items():
                if hmac.compare_digest(token, current_token):
                    continue
                if not session.revoked and session.is_valid():
                    session.revoked = True
                    count += 1
            if count:
                self._record_audit(
                    "SESSIONS_REVOKED",
                    f"{count} other owner session(s) revoked via Security Center",
                    True,
                )
            return count, f"{count} session(s) revoked."

    def change_password(
        self, token: str, current_secret: str, new_secret: str
    ) -> tuple[bool, str]:
        """Change the owner passphrase after re-authentication.

        On success ALL sessions are revoked (including the caller's) — the
        owner must sign in again with the new passphrase. Preserves
        owner_id/owner_handle and all other registry fields.
        """
        if not self.verify_session(token):
            return False, "Unauthorized: valid owner session required."
        if self.is_tampered():
            self._record_audit("PASSWORD_CHANGE_TAMPER", "Tamper state during password change", False)
            return False, "Security Error: Authentication files tampered or damaged."

        new_secret = str(new_secret)
        if len(new_secret) < 10:
            self._record_audit("PASSWORD_CHANGE_WEAK", "Password change rejected: too short", False)
            return False, "New passphrase must be at least 10 characters."

        with self._lock:
            data = read_json(OWNER_DATA_FILE, default=None)
            if not isinstance(data, dict) or not data.get("is_provisioned"):
                return False, "No owner profile provisioned."

            if not self._secret_matches(data, str(current_secret)):
                self._record_audit("PASSWORD_CHANGE_BAD_CURRENT", "Password change failed: current passphrase incorrect", False)
                return False, "Current passphrase is incorrect."

            salt = secrets.token_hex(32)
            new_hash = hashlib.scrypt(
                new_secret.encode("utf-8"),
                salt=salt.encode("utf-8"),
                n=16384,
                r=8,
                p=1,
                maxmem=32 * 1024 * 1024,
            ).hex()

            updated = dict(data)
            updated["password_hash"] = new_hash
            updated["salt"] = salt
            updated["credentials_changed_at"] = datetime.now().isoformat()

            if not atomic_write(OWNER_DATA_FILE, json.dumps(updated, indent=2)):
                self._record_audit("PASSWORD_CHANGE_WRITE_FAIL", "Password change failed: registry write error", False)
                return False, "Failed to update owner registry."

            # Invalidate every session — full re-authentication required.
            self._active_sessions.clear()
            self._record_audit(
                "OWNER_PASSWORD_CHANGED",
                f"Owner passphrase changed for '{data.get('owner_handle', '?')}'",
                True,
            )
            logger.info("Owner passphrase changed; all sessions revoked.")
            return True, "Passphrase changed. All sessions revoked — sign in again."


# Global Singleton
owner_auth_service = OwnerAuthService()

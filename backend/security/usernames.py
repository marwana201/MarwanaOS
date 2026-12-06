"""Username normalization and validation (Phase C.1).

Rules:
- 3–24 characters after normalization.
- Lowercase ASCII letters, digits, ``_``, ``.`` and ``-`` only.
- Must start and end with a letter or digit (no ``_.-`` edges).
- Stored normalized → uniqueness is case-insensitive by construction.
- Reserved/system names are rejected so accounts cannot impersonate the
  platform, its owner, administrators or support identities.
"""

from __future__ import annotations

import re

USERNAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9_.\-]{1,22}[a-z0-9])$")
USERNAME_MIN, USERNAME_MAX = 3, 24

# Names that must never be claimable by a normal account.
RESERVED_USERNAMES = frozenset({
    "admin", "administrator", "admins", "root", "system", "sys",
    "owner", "marwana", "marwanaos", "marwanos", "official",
    "support", "help", "helpdesk", "staff", "team", "mod", "mods",
    "moderator", "security", "abuse", "postmaster", "hostmaster",
    "webmaster", "noreply", "no-reply", "donotreply", "null", "none",
    "undefined", "api", "www", "mail", "email", "contact", "info",
    "billing", "legal", "privacy", "terms", "login", "signin",
    "register", "signup", "account", "accounts", "profile", "settings",
    "console", "dashboard", "official", "verified", "staff", "employee",
    "test", "demo", "guest", "anonymous", "user", "users",
})


def normalize_username(username: str) -> str:
    """Canonical storage/comparison form: trimmed + lowercased."""
    return str(username or "").strip().lower()


def validate_username(username: str) -> str | None:
    """Return an error string, or None when acceptable."""
    norm = normalize_username(username)
    if not norm:
        return "Username is required."
    if len(norm) < USERNAME_MIN or len(norm) > USERNAME_MAX:
        return f"Username must be {USERNAME_MIN}–{USERNAME_MAX} characters."
    if not USERNAME_RE.match(norm):
        return ("Username may only contain lowercase letters, digits, "
                "'_', '.' and '-', and must start and end with a "
                "letter or digit.")
    if norm in RESERVED_USERNAMES:
        return "This username is reserved."
    return None


def is_reserved(username: str) -> bool:
    return normalize_username(username) in RESERVED_USERNAMES

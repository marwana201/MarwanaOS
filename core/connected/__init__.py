"""MarwanaOS Connected — desktop integration package.

The ONLY package allowed to perform MarwanaOS-platform network I/O.
Everything is synchronous-but-nonblocking-by-convention: callers must run
these APIs on worker threads, never on the Tkinter GUI thread.

Local-first: every public entry point degrades gracefully when the
backend is unreachable — it raises ``OfflineError``/``ConnectedError``
subclasses that UIs can catch, and never crashes the host app.
"""

from core.connected.admin_auth import AdminAuthService, admin_auth
from core.connected.admin_client import AdminClient, AdminMe, AdminTokenPair
from core.connected.admin_session import AdminSession, AdminSessionManager
from core.connected.client import AccountClient, TokenPair
from core.connected.config import ConnectedConfig, get_config
from core.connected.errors import (
    AuthError, ConnectedError, OfflineError, RateLimitedError,
    SessionExpiredError,
)
from core.connected.session import AccountSession, SessionManager

__all__ = [
    "AccountClient", "AccountSession", "AdminAuthService", "AdminClient",
    "AdminMe", "AdminSession", "AdminSessionManager", "AdminTokenPair",
    "AuthError", "ConnectedConfig", "ConnectedError", "OfflineError",
    "RateLimitedError", "SessionExpiredError", "SessionManager", "TokenPair",
    "admin_auth", "get_config",
]

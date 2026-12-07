"""One-shot network reachability probe for the configured database.

WP-Connected-7L: determines whether the Render instance can reach the
Supabase Transaction Pooler through DNS -> TCP -> TLS, without
authenticating to PostgreSQL, sending SQL, or logging any connection
details (no URL, host, port, credentials or exception messages).

Design guarantees:
- Runs exactly once per process, in a daemon thread — never blocks or
  delays application startup, and dies with the process (no lingering
  background task after shutdown).
- TCP and TLS stages have explicit short timeouts; DNS uses the OS
  resolver (typically a few seconds, OS-bounded).
- TLS stage replicates the PostgreSQL SSLRequest negotiation
  (8-byte request, 1-byte 'S'/'N' reply) before the TLS handshake —
  a raw TLS handshake would falsely fail against pgbouncer-style
  poolers that require SSL negotiation first.
- Certificate and hostname verification stay fully enabled
  (``ssl.create_default_context``).
"""

from __future__ import annotations

import logging
import socket
import ssl
import threading

from sqlalchemy.engine.url import make_url

from app.config import get_settings

_log = logging.getLogger("marwanaos")

_TCP_TIMEOUT = 4.0
# PostgreSQL SSLRequest: Int32 length=8, Int32 code=80877103 (0x04D2162F)
_SSLREQUEST = b"\x00\x00\x00\x08\x04\xd2\x16\x2f"

_started = False
_lock = threading.Lock()


def _emit(stage: str, result: str,
          errno_class: str = "-", reason: str = "-") -> None:
    _log.warning(
        "NETPROBE: stage=%s result=%s errno_class=%s reason=%s",
        stage, result, errno_class, reason)


def _safe_close(sock: socket.socket | None) -> None:
    if sock is not None:
        try:
            sock.close()
        except OSError:
            pass


def _run_probe() -> None:
    stage = "dns"
    sock: socket.socket | None = None
    try:
        url = make_url(get_settings().database_url)
        if url.get_backend_name() != "postgresql":
            _emit("dns", "skipped", reason="non_postgres_backend")
            return
        host = url.host
        port = url.port or 5432
        if not host:
            _emit("dns", "fail", reason="no_host_in_url")
            return

        # --- DNS ---
        try:
            infos = socket.getaddrinfo(
                host, port, family=socket.AF_UNSPEC,
                type=socket.SOCK_STREAM)
        except OSError as exc:
            _emit("dns", "fail", errno_class=type(exc).__name__)
            return
        addrs = [i[4][0] for i in infos]
        if not addrs:
            _emit("dns", "fail", reason="no_addresses")
            return
        _emit("dns", "ok")

        # --- TCP (connect to resolved address; hostname kept only for
        # TLS SNI — never logged) ---
        stage = "tcp"
        try:
            sock = socket.create_connection(
                (addrs[0], port), timeout=_TCP_TIMEOUT)
        except OSError as exc:
            _emit("tcp", "fail", errno_class=type(exc).__name__)
            return
        _emit("tcp", "ok")
        sock.settimeout(_TCP_TIMEOUT)

        # --- TLS: PostgreSQL SSLRequest negotiation, then handshake ---
        stage = "tls"
        try:
            sock.sendall(_SSLREQUEST)
            resp = sock.recv(1)
        except OSError as exc:
            _emit("tls", "fail", errno_class=type(exc).__name__)
            return
        if resp != b"S":
            _emit("tls", "skipped",
                  reason="ssl_not_offered" if resp == b"N"
                  else "unexpected_response")
            return
        try:
            ctx = ssl.create_default_context()
            tls_sock = ctx.wrap_socket(
                sock, server_hostname=host, do_handshake_on_wrap=True)
        except (ssl.SSLError, OSError) as exc:
            _emit("tls", "fail", errno_class=type(exc).__name__)
            sock = None  # wrap_socket owns/closes on failure paths vary
            return
        _safe_close(tls_sock)
        sock = None
        _emit("tls", "ok")
    except Exception as exc:  # noqa: BLE001 — diagnostics must not crash
        _emit(stage, "fail", errno_class=type(exc).__name__)
    finally:
        _safe_close(sock)


def start() -> None:
    """Spawn the one-shot probe thread. Idempotent per process."""
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(
        target=_run_probe, name="marwana-netprobe", daemon=True).start()

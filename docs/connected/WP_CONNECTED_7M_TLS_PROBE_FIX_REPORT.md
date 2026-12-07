# WP-Connected-7M — PostgreSQL TLS Probe TypeError: Diagnosis & Fix

## Proven root cause

`ssl.SSLContext.wrap_socket()` has **no `do_handshake_on_wrap` parameter** —
the correct name is `do_handshake_on_connect` (default `True`). The probe
passed the wrong kwarg, so every TLS attempt raised
`TypeError: SSLContext.wrap_socket() got an unexpected keyword argument
'tdo_handshake_on_wrap'` — reproduced locally against the real pooler,
independent of Render. The fake `FakeCtx` in tests accepted any kwargs,
which is why the bug shipped.

## Exact correction

- `backend/app/netprobe.py`: `ctx.wrap_socket(sock, server_hostname=host,
  do_handshake_on_wrap=True)` → `ctx.wrap_socket(sock, server_hostname=host)`
  (handshake-on-connect is the default; cert + hostname verification
  unchanged — `ssl.create_default_context()`).
- `backend/tests/test_netprobe.py`: `FakeCtx.wrap_socket` signature now
  mirrors the real `SSLContext.wrap_socket` — a wrong kwarg raises
  TypeError in tests exactly as in production (regression coverage).

## Test commands & results

```
.venv/Scripts/python -m pytest tests/test_netprobe.py \
  tests/test_readiness_driver.py tests/test_readiness_transport.py \
  tests/test_readiness_diag.py tests/test_security.py \
  tests/test_auth_api.py tests/test_prod_import.py
→ 91 passed, 1 warning (pre-existing), ~5s
```

Manual verification (read-only, no credentials): SSLRequest → `b'S'`
from pooler; corrected `wrap_socket` performs a real handshake.

## Important secondary finding (evidence for the real outage)

Two live probes against `aws-0-eu-west-1.pooler.supabase.com:6543`
(fake user, no credentials) established:

1. **psycopg3 `sslmode=prefer` does NOT perform CA/hostname verification**
   — `sslmode=require/prefer/allow/disable` all reach the server. The
   probe's strict `create_default_context()` handshake **fails locally**
   with `SSLCertVerificationError: self-signed certificate in chain`.
   ⇒ After this fix, Render will log `stage=tls result=fail
   errno_class=SSLCertVerificationError` — **expected and NOT the app
   failure cause** (the app never verifies under `prefer`).
2. **The pooler rejects connections lacking a tenant identifier with a
   startup FATAL that carries NO SQLSTATE**: `FATAL: (ENOIDENTIFIER)
   no tenant identifier provided`. psycopg3 surfaces this as
   `OperationalError` with `sqlstate=None` — **the exact production
   signature** (`connection_failure / psycopg.OperationalError /
   sqlstate=-`). A wrong/missing `.<project-ref>` username suffix, or a
   ref belonging to a different project, produces the same class of
   FATAL → same log signature.

**This makes "pooler-level tenant/user rejection" the leading root-cause
hypothesis** — ahead of transport failure (DNS+TCP already proven OK).

## Remaining limitations

- NETPROBE TLS uses strict verification (per WP requirements) and will
  report `SSLCertVerificationError` against the pooler even though the
  app's `sslmode=prefer` path does not verify — interpret accordingly.
- psycopg3 flattens startup FATALs (tenant/auth) into sqlstate-less
  `OperationalError`; distinguishing "no tenant" vs "wrong password"
  vs "transport" still requires either the exception message (never
  logged) or a structural signal.
- **A real Render TLS handshake has NOT yet been verified** — first
  data point arrives after the next deploy.

## Suggested follow-up (not implemented)

If NETPROBE shows `dns=ok tcp=ok tls=SSLCertVerificationError`, the app
failure is almost certainly pooler-side rejection. Smallest safe next
diagnostic: log a boolean `tenant_suffix=present|absent` derived from
`url.username` containing a `.` — reveals structure only, never the
value — or owner re-verifies the Render username is exactly
`postgres.<project-ref>` for the migrated project.

## Changed files

- `backend/app/netprobe.py` (1-line fix)
- `backend/tests/test_netprobe.py` (mock signature now matches real API)
- `docs/connected/WP_CONNECTED_7M_TLS_PROBE_FIX_REPORT.md` (this file)

No commits, pushes, deploys, or config changes. All WIP preserved.

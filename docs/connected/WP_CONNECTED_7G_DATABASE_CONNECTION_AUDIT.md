# WP-Connected-7G — Render ↔ Supabase Database Connection Root-Cause Audit

**Status:** read-only audit. No code, config, deployment or database state was changed.
**Live symptom:** `GET /api/v1/ready` → `{"status":"not_ready"}`;
log line `READINESS: probe failed category=connection_failure exc=OperationalError sqlstate=-`;
`/api/v1/health` → 200.

---

## 1. Executive verdict

The failure is **transport-level, before any PostgreSQL server response**.
`sqlstate=-` proves the connection never reached authentication or query
processing: psycopg3 raised `OperationalError` without a SQLSTATE, which
only happens for client-side failures — DNS resolution, TCP
connect/timeout, or TLS negotiation — or for a URL that parses but
resolves to the wrong endpoint (e.g. an unencoded special character in
the password shifting the `@`/`:` delimiters).

**Server-side causes are effectively ruled out:** bad credentials →
`28P01` (authentication_failure); missing database → `3D000`
(database_unavailable); pooler tenant errors → SQLSTATE-bearing
server errors. None of those produce `sqlstate=-`.

**Driver mismatch is also ruled out:** a missing psycopg2 (plain
`postgresql://` under SQLAlchemy 2.0.x) raises `ModuleNotFoundError` /
`ImportError` at connect — classified `unexpected_error`, not
`OperationalError`. The observed `OperationalError` means the psycopg3
dialect loaded and attempted a real connection.

The endpoint itself is healthy: DNS resolves, TCP/6543 accepts
connections (verified locally, read-only, no auth attempted).

**Most probable root cause (confidence: medium-high):** the
`MARWANA_DATABASE_URL` value stored in Render differs from the string
used for the successful local migration — most likely an **unencoded
special character in the password** (e.g. `@`, `#`, `%`, `?`, `/`)
corrupting URL parsing so psycopg connects to a wrong/nonexistent host,
or a subtly wrong host/port/scheme prefix. Second candidate: Render-side
network egress to the pooler (low — Render has unrestricted IPv4 egress).

---

## 2. Confirmed facts

| Fact | Evidence |
|---|---|
| Readiness probe = `SELECT 1 FROM users LIMIT 1`; any exception → `not_ready`, logged as `category / exc-class / sqlstate` only | `backend/api/v1/health.py` (commit `8fbc989`) |
| `sqlstate=-` ⇒ no SQLSTATE returned ⇒ failure occurred **before** a server error response | psycopg3/SQLAlchemy behavior; test `test_readiness_diag.py` covers 08006/28P01/42P01 paths |
| `exc=OperationalError` ⇒ psycopg3 driver loaded and attempted connect | rules out dialect/driver-mismatch hypotheses |
| Pooler endpoint healthy: DNS → 3 IPv4 addrs (AWS ELB eu-west-1); TCP 6543 accepts connections | local `nslookup` + socket test, 2025 audit run |
| Local migration reached `0009_collaboration (head)` — but only proves the **local-target DB** is migrated | owner-reported `alembic current` |
| Migration files are pure DDL, no data manipulation | `migrations/versions/0001–0009` scan (WP-7D) |
| App boots ⇒ `create_engine` parsed `MARWANA_DATABASE_URL` successfully ⇒ value is non-empty and syntactically valid | `app/db.py` eager URL parse at import; `/health` 200 |
| Env names match: `env_prefix="MARWANA_"` + `database_url` field | `app/config.py:11-13` |
| `.env` is gitignored ⇒ not in image; Render env vars are the only DB config source | `.gitignore`, `Dockerfile.render` (`COPY . .` of git clone) |
| `postgresql+psycopg://` is version-proof; plain `postgresql://` resolves to psycopg2 on SQLAlchemy 2.0.x (not installed) but to psycopg3 on 2.1.x | local check: SA 2.1.9 → driver `psycopg`; `requirements.txt` has `sqlalchemy>=2.0` unpinned |
| `prepare_threshold=None` is applied for postgres URLs in `app/db.py` but **not** in `migrations/env.py` (NullPool, per-statement — safe in practice) | `app/db.py:26-28`, `migrations/env.py` |
| SQLite fallback exists if `MARWANA_DATABASE_URL` unset — but that path would fail on missing `users` table **only after a successful sqlite connect**, and `category` would still be `connection_failure`? **No** — sqlite connect succeeds, then `SELECT 1 FROM users` → `OperationalError` (no such table) **without sqlstate** → also `connection_failure`, `sqlstate=-`. | `app/config.py:18` default; `health.py` |

**Important nuance:** a SQLite fallback would produce the *same*
observed log signature (`OperationalError`, `sqlstate=-`,
`connection_failure`) because "no such table" on SQLite carries no
SQLSTATE. So hypothesis "env var missing → SQLite" is **not excluded**
by the log line alone — but the startup `CONFIG:` warning
(`MARWANA_DATABASE_URL is still the SQLite dev default`) would have
appeared in Render logs at boot. Owner should check for it.

---

## 3. Ranked hypotheses

| # | Hypothesis | Confidence | Evidence for | Evidence against / how to confirm |
|---|---|---|---|---|
| 1 | **Password special chars unencoded** in Render's `MARWANA_DATABASE_URL` → URL parses to wrong host → DNS/connect failure | **Medium-high** | Produces exactly `OperationalError`+`sqlstate=-`; local migration succeeded with a possibly differently-typed string | Requires password containing `@ # % ? / & = +` — owner can check char classes without revealing the value |
| 2 | **`MARWANA_DATABASE_URL` unset/empty on Render** → SQLite fallback → "no such table: users" | Medium | Same log signature; Dockerfile explicitly permits fallback | `CONFIG:` startup warning would be in Render logs; owner says var is "present" (empty ≠ absent) |
| 3 | **Wrong endpoint detail**: port `5432` vs `6543`, session vs transaction pooler, host typo, trailing whitespace/quote in env value | Medium | All produce transport failure pre-auth | Owner visually verified host/port/user — but whitespace/quotes/invisible chars are easy to miss |
| 4 | Render egress/network path to `*.pooler.supabase.com:6543` blocked or IPv6-only assumption | Low | Render free egress is unrestricted IPv4; pooler has IPv4 | Endpoint proven reachable; would affect all Render users — unlikely |
| 5 | TLS/SSL negotiation failure (psycopg3 `sslmode=prefer`, ELB cert) | Low | `prefer` falls back to plain; ELB presents valid certs | No known Supabase pooler TLS issue; would likely also break local run |
| 6 | Supabase project paused | Very low | Free tier pauses after ~7 days inactivity | Migration ran successfully from owner's machine days/hours ago — project is active |

**Disproven:** wrong credentials (would be `28P01` →
`authentication_failure`), missing `users` table on the real Postgres
target (would be `42P01` → `missing_relation`), wrong database name
(`3D000` → `database_unavailable`), driver/psycopg2 mismatch
(`ModuleNotFoundError` → `unexpected_error`), pool config / prepared
statements (`prepare_threshold=None` already set; irrelevant pre-connect).

---

## 4. Exact configuration & code path

```
Render env MARWANA_DATABASE_URL
  → pydantic-settings (env_prefix="MARWANA_", env_file=".env" — .env absent in image)
  → settings.database_url  (default "sqlite:///./marwanaos_dev.db" if unset)
  → app/db.py::_make_engine(url)
      postgres* → pool_size/max_overflow/pool_recycle + connect_args{prepare_threshold:None}
      create_engine(url) — URL parsed EAGERLY at import (app boot proves parseable)
  → /api/v1/ready → get_db → SessionLocal → db.execute(SELECT 1 FROM users)
      → engine.connect → psycopg3 → OperationalError (no sqlstate)
  → _readiness_diagnostic → "connection_failure", sqlstate ""
  → log: READINESS: probe failed category=connection_failure exc=OperationalError sqlstate=-
```

Readiness diagnostic (`_readiness_diagnostic`) is working as designed:
it surfaced exactly the transport-failure class. It cannot distinguish
DNS vs refused vs TLS vs wrong-host because psycopg wraps all of these
in `OperationalError` without SQLSTATE — **the remaining ambiguity is
inside the connect attempt itself**.

---

## 5. Dependency & driver compatibility

- `requirements.txt`: `sqlalchemy>=2.0`, `psycopg[binary]>=3.1` — **unpinned**;
  image resolved versions at build time are not recorded in the repo.
  Local venv: SQLAlchemy 2.1.9, psycopg 3.3.9. Image almost certainly
  resolved the same majors (built same week), but this is **unverified**.
- On SA 2.1.x, `postgresql://` already maps to psycopg3 — `+psycopg`
  suffix is belt-and-braces, not the cause either way (an
  `OperationalError` proves a psycopg-family driver ran).
- Transaction Pooler (6543) + psycopg3 + `prepare_threshold=None` +
  `pool_pre_ping` + bounded pool: correct and proven by the successful
  **local** migration through the same pooler.
- Alembic `env.py` uses `NullPool` without `connect_args` — psycopg3
  default `prepare_threshold=5` never triggers for one-shot DDL; safe.

---

## 6. What remains unverified

1. **The full `MARWANA_DATABASE_URL` value in Render** — specifically
   the scheme prefix, password encoding, and absence of surrounding
   whitespace/quotes. Host/port/user were visually checked; the parts
   most likely to be wrong were not.
2. Whether Render logs contain the startup `CONFIG:` SQLite warning
   (would confirm hypothesis #2 instantly).
3. The exact psycopg/SQLAlchemy versions inside the image (unpinned
   requirements; no lockfile).
4. Whether Render's `not_ready` responses correlate with cold starts
   (free-tier spin-down) — first probe after wake can time out at the
   TCP level → same `connection_failure` signature. **If `not_ready`
   only appears on the first request after idle and later requests
   return `ready`, this is a cold-start artifact, not a config bug.**
   Owner should curl `/api/v1/ready` twice ~60 s apart.

---

## 7. Smallest safe next diagnostic action

**Owner-side, zero code, zero cost — do this first:**

1. Render dashboard → service → **Environment**: re-check
   `MARWANA_DATABASE_URL` for (a) prefix `postgresql+psycopg://` or
   `postgresql://`, (b) password percent-encoding (`%40` for `@`, `%23`
   for `#`, etc. — Supabase dashboard's "Connection string" URI is
   already encoded; a hand-assembled string may not be), (c) no
   leading/trailing spaces or quotes.
2. Render **Logs**: look for `CONFIG: MARWANA_DATABASE_URL is still the
   SQLite dev default` at startup → confirms/excludes hypothesis #2.
3. Curl `GET /api/v1/ready` twice, ~60 s apart → distinguishes
   cold-start timeout from persistent failure.

If all three are clean, the decisive next step is a **small approved
code change** (separate WP): extend `_readiness_diagnostic` to classify
the *cause* of the `OperationalError` via the exception chain —
`socket.gaierror`→`dns_failure`, `ConnectionRefusedError`→
`connection_refused`, `TimeoutError`→`connect_timeout`,
`ssl.SSLError`→`tls_error` — still logging only categories/class names,
never messages. This pinpoints the transport cause without any secret
exposure, at the cost of one commit + redeploy.

---

## 8. Proposed remediation plan (not implemented)

| If diagnosis shows | Fix |
|---|---|
| Unencoded password chars | Re-enter env var using Supabase's URI-encoded connection string |
| Missing/empty env var | Set `MARWANA_DATABASE_URL` correctly |
| Cold-start artifact only | Accept (free tier) or move to Render Starter later |
| DNS/refused persistent with correct URL | Escalate: test from a Render one-off context or check Supabase network restrictions |
| TLS error | Pin `sslmode=require` explicitly in the URL |

**No remediation has been implemented. Awaiting owner direction.**

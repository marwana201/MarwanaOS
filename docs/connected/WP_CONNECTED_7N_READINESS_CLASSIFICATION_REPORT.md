# WP-Connected-7N — Safe PostgreSQL Startup Error Classification

## Root cause findings & evidence

- psycopg3 surfaces pooler/Postgres **startup FATALs without SQLSTATE**
  and **without a usable exception chain** (`__cause__`/`__context__`
  empty — verified against psycopg 3.3.9 source and live probes).
- Live reproduction (WP-7M, fake user, no credentials): the Supabase
  Transaction Pooler answers tenant-less connections with
  `FATAL: (ENOIDENTIFIER) no tenant identifier provided` → psycopg3
  `OperationalError`, `sqlstate=None`, `diag` fields all empty.
- **Available structured attributes:** `exc.orig` (DBAPI error),
  `.sqlstate`/`.pgcode` (None here), `.diag` (exists but all fields
  empty for startup FATAL), `.pgconn` (`FinishedPGconn`, no stage info).
  ⇒ The rejection detail exists **only in the exception text**.
- Per WP rules the text is inspected **in memory only** against a strict
  allowlist of fixed protocol phrases; it is never logged, returned, or
  propagated.

## Implementation

`backend/api/v1/health.py`:
- `_SQLSTATE_EXACT` += `3D000 → database_not_found`.
- New `_startup_signature(exc)`: lowercases `str(orig)`/`str(exc)`
  in memory; matches allowlisted phrases:
  - `enoidentifier` / `no tenant identifier` → `pooler_missing_tenant`
  - `password authentication failed` / `authentication failed` →
    `authentication_failure`
  - `database "` + `does not exist` → `database_not_found`
  - any other `fatal` marker → `pooler_startup_rejected`
- Called inside the existing connection-ish branch **after** the
  `ConnectionTimeout` check and **before** the transport walk —
  server-responded rejections are more specific than transport classes.
- SQLSTATE classification still takes absolute precedence.
- Log output gains nothing new structurally: same
  `category=/exc=/cause=/driver=/sqlstate=` fields; only the category
  vocabulary expanded. Public `/ready` response unchanged.

## Categories now distinguishable

| Situation | Category |
|---|---|
| Pooler tenant rejection (ENOIDENTIFIER) | `pooler_missing_tenant` |
| Startup FATAL, unrecognized | `pooler_startup_rejected` |
| Auth rejection w/o SQLSTATE | `authentication_failure` |
| DB missing (3D000 or signature) | `database_not_found` |
| psycopg connect timeout | `connect_timeout` |
| DNS/refused/reset/TLS/unreachable | existing transport categories |
| Unknown | `connection_failure` / `unexpected_error` |

## Still indistinguishable

- psycopg3-flattened transport failures without chained socket errors
  (plain `OperationalError`, no signature, no chain) remain generic
  `connection_failure` — DNS vs refused vs TLS-inside-psycopg cannot be
  separated without the message text.
- `pooler_startup_rejected` is intentionally broad — any unrecognized
  startup FATAL lands there rather than guessing.

## Tests

```
pytest tests/test_readiness_startup.py tests/test_readiness_driver.py \
  tests/test_readiness_transport.py tests/test_readiness_diag.py \
  tests/test_netprobe.py tests/test_security.py tests/test_auth_api.py \
  tests/test_prod_import.py
→ 102 passed, 1 warning (pre-existing), ~5.4s
```

New file `test_readiness_startup.py` (11 tests): ENOIDENTIFIER →
pooler_missing_tenant, non-psycopg orig equivalence, generic FATAL →
pooler_startup_rejected, auth/db-not-found signatures, SQLSTATE
precedence, 3D000, transport fallback preserved, ProgrammingError
isolation, secret-leak proofs (URL/IP/password/tenant phrase never in
logs), response contract unchanged.

## Changed files

- `backend/api/v1/health.py` (signatures + classifier branch)
- `backend/tests/test_readiness_startup.py` (new)
- `docs/connected/WP_CONNECTED_7N_READINESS_CLASSIFICATION_REPORT.md`
- WP-7M files preserved untouched in working tree.

## Remaining uncertainty & next action

- Render's actual failure is **not yet proven** — the ENOIDENTIFIER
  reproduction is local; Render could equally produce a different
  startup FATAL or a flattened transport error.
- **Next:** commit+push (incl. WP-7M netprobe fix) → Render redeploy →
  one `/ready` call → the log's `category=` will now say
  `pooler_missing_tenant`, `pooler_startup_rejected`,
  `authentication_failure`, or remain `connection_failure` — each
  pointing to a different remediation.
- Owner confirmed the Render username already contains
  `postgres.<ref>` — if the log shows `pooler_missing_tenant` anyway,
  suspect a *different* project ref or password-encoding corruption of
  the username field.

No commits, pushes, deploys, or config changes. All WIP preserved.

# WP-Connected-7H — Secret-Safe Database Connection Root-Cause Diagnostics

**Status:** implemented locally, tested, **not committed, not deployed**.
**Scope:** additive diagnostic improvement to `GET /api/v1/ready` failure
logging. Public response contract unchanged.

---

## 1. What changed and why

WP-Connected-7G established that the live failure
(`category=connection_failure exc=OperationalError sqlstate=-`) is
transport-level but could not distinguish DNS vs refused vs timeout vs
TLS vs unreachable — psycopg3 wraps all of these in `OperationalError`
with no SQLSTATE.

`backend/api/v1/health.py` now walks the **full exception chain**
(SQLAlchemy wrapper → `.orig` DBAPI error → `__cause__`/`__context__`,
bounded at 16 nodes, cycle-safe) and classifies transport failures by
**exception type only** — never by message text.

### Classification precedence
1. **SQLSTATE present** → existing server-side categories win
   (`authentication_failure`, `missing_relation`, `database_unavailable`,
   …). Server errors are never masked by transport noise.
2. **No SQLSTATE + connection-ish error** (`OperationalError`/
   `InterfaceError`) → transport chain walk:
   `socket.gaierror`→`dns_failure`, `ssl.SSLError`→`tls_error`,
   `ConnectionRefusedError`→`connection_refused`, builtin
   `TimeoutError`→`connect_timeout`, `ConnectionResetError`→
   `connection_reset`, `ConnectionAbortedError`→`connection_aborted`,
   `OSError` w/ ENETUNREACH/EHOSTUNREACH/ENETDOWN→`network_unreachable`.
3. **Class fallback** (unchanged): `SATimeoutError`→`timeout`,
   `OperationalError`/`InterfaceError`→`connection_failure`,
   `ProgrammingError`→`schema_error`, `DBAPIError`→`database_error`,
   else→`unexpected_error`.

Transport digging is **gated to connection-ish SQLAlchemy errors** — a
`ProgrammingError` with an unrelated `OSError` in its context cannot be
misclassified (tested).

### Log format
```
READINESS: probe failed category=<category> exc=<ExcClass> cause=<CauseClass|-> sqlstate=<code|->
```
Only category, exception class names, and SQLSTATE are emitted. No
messages, URLs, hosts, usernames, passwords, SQL, params, or env values.

### Expected log lines per scenario
| Scenario | Log output |
|---|---|
| DNS failure | `category=dns_failure exc=OperationalError cause=gaierror sqlstate=-` |
| Refused | `category=connection_refused exc=OperationalError cause=ConnectionRefusedError sqlstate=-` |
| Timeout | `category=connect_timeout exc=OperationalError cause=TimeoutError sqlstate=-` |
| TLS | `category=tls_error exc=OperationalError cause=SSLError sqlstate=-` |
| Reset | `category=connection_reset exc=OperationalError cause=ConnectionResetError sqlstate=-` |
| Unreachable | `category=network_unreachable exc=OperationalError cause=OSError sqlstate=-` |
| Bad password | `category=authentication_failure exc=OperationalError cause=- sqlstate=28P01` |
| Missing table | `category=missing_relation exc=ProgrammingError cause=- sqlstate=42P01` |
| Unknown conn. | `category=connection_failure exc=OperationalError cause=- sqlstate=-` |

---

## 2. Files changed

| File | Change |
|---|---|
| `backend/api/v1/health.py` | +`_iter_chain`, `_transport_diagnostic`, `_NET_UNREACHABLE_ERRNOS`, `_TRANSPORT_CHECKS`; `_readiness_diagnostic` now returns `(category, cause, sqlstate)`; log line gains `cause=%s`. Public response identical. |
| `backend/tests/test_readiness_transport.py` | New — 12 tests. |

No other files touched. No config, env, pool, driver, migration, schema,
or deployment changes.

## 3. Test results

```
pytest tests/test_readiness_transport.py tests/test_readiness_diag.py \
       tests/test_security.py tests/test_auth_api.py tests/test_prod_import.py
→ 68 passed, 1 warning (pre-existing Starlette deprecation), 4.96s
```

New coverage: dns_failure, connection_refused, connect_timeout,
tls_error, connection_reset, network_unreachable, nested chains,
SQLSTATE precedence (28P01, 42P01), unknown fallback, non-connection
isolation, response purity.

## 4. Secret-leak evidence

Every transport test embeds `user:SECRET@db.internal:5432/postgres
password=hunter2` inside fake exception **messages** and asserts the
captured log contains none of: `SECRET`, `hunter2`, `postgresql`,
`db.internal`, `5432`, `driver detail`, or the probe SQL. Classification
uses `isinstance`/errno/SQLSTATE exclusively — message text is never
read. `test_response_never_contains_diagnostics` proves the HTTP body
stays exactly `{"status": "not_ready"}`.

## 5. Remaining limitations

- If psycopg3 surfaces a connect failure as a bare `OperationalError`
  with **no** chained socket/SSL exception (driver-dependent), the log
  falls back to `connection_failure cause=-` — still safe, just less
  specific. The Render log after redeploy will show which case applies.
- `socket.gaierror` vs timeout ambiguity is resolved by type, but a
  firewall silently dropping packets manifests as `connect_timeout`
  (correct category — it *is* a timeout).
- Requires commit + Render redeploy before the new categories appear in
  production logs. **Not done — awaiting owner approval.**

## 6. Confirmations

- No commit, push, staging, branch, tag, deploy, or release performed.
- No Render/Supabase config, env vars, migrations, or DB state touched.
- No secrets requested, logged, or written to any file.
- All unrelated WIP preserved (working tree unchanged apart from the two
  files above + this report).

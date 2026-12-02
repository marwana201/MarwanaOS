# Desktop Integration — `core/connected/`

The desktop side of MarwanaOS Connected. **Only this package performs
network I/O for accounts** — GUI code never opens sockets directly.

## Module map

```
core/connected/
  __init__.py        package exports
  errors.py          ConnectedError + OfflineError/AuthError/
                     SessionExpiredError/RateLimitedError
  config.py          ConnectedConfig (base_url, timeouts) + get_config()
                     env override: MARWANA_CONNECTED_BASE_URL
  http.py            HttpClient — urllib-based, JSON, Bearer header,
                     maps HTTP statuses + network failures to
                     ConnectedError subclasses; rejects non-object/
                     non-array JSON payloads as bad_response.
                     Never raises anything else.
  credentials.py     CredentialStore protocol;
                     DpapiFileStore (Windows DPAPI), MemoryCredentialStore
  session.py         AccountSession + SessionManager (thread-safe,
                     persists tokens only via CredentialStore)
  client.py          AccountClient — typed wrappers for every
                     /api/v1/auth endpoint
  status.py          ConnectionStatus — cached health/ready probe
  auth.py            AccountAuthService — login/register/restore/
                     logout orchestration → AuthOutcome
```

## Usage pattern (worker thread → UI)

```python
from core.connected.auth import account_auth

# In a worker thread (never the Tkinter main loop):
outcome = account_auth.login(email, password)
# then hand the result back via queue/window.after()
```

`AuthOutcome(ok, code, message, user, offline)` is plain data — safe to
pass between threads.

## Local-first / offline behavior

- Every network call can raise `OfflineError` (DNS/refused/timeout) or
  return `AuthOutcome(offline=True)`. Nothing crashes.
- `restore_session()` on startup: valid access token → fetch profile;
  expired → refresh; backend down → `offline=True` and the persisted
  session is **kept** (not cleared).
- `ConnectionStatus.probe()` caches for 15 s and never raises; UI can
  poll cheaply to show "backend unavailable".
- No retry loops, no background threads spawned by the package — the
  app decides when to call.

## Credential protection

- `create_credential_store()` returns `DpapiFileStore` on Windows
  (DPAPI `CryptProtectData`, per-user) writing to a file under the app
  data dir; falls back to `MemoryCredentialStore` elsewhere (tokens
  then live only in RAM — documented limitation, not plaintext disk).
- Session JSON contains access+refresh tokens; it is only ever handed
  to `CredentialStore.save()`, which encrypts at rest on Windows.
- No tokens are logged; `ConnectedError` messages carry no credentials.

## Configuration

| Setting | Env var | Default |
|---------|---------|---------|
| Base URL | `MARWANA_CONNECTED_BASE_URL` | `http://localhost:8000/api/v1` |
| Request timeout | — | 10 s (`ConnectedConfig.timeout`) |
| Health timeout | — | 3 s |

## What is NOT here (later phases)

No UI, no auto-refresh timer, no workspace/chat/notification calls.
Owner Console integration and a sign-in section in Settings are future
work — the service interfaces are ready for them.

# WP-Connected-4 — Implementation Report

Dev backend only; isolated data; no commits/pushes/deps/tags.

## PART A — beta.5 "backend unavailable" investigation

### Verified facts (code-level)
- `core/connected/config.py`: resolution order = explicit arg →
  `MARWANA_CONNECTED_BASE_URL` env → `connected.base_url` in
  config.json → **default `http://localhost:8000`**.
- There is **no hosted/production backend** (explicitly out of 1.0.0
  scope). Therefore any installed build without a local backend
  process or configured URL targets `localhost:8000`.
- On the dev laptop the FastAPI dev backend runs on :8000 → works.
  On another laptop nothing listens → `URLError`/`ConnectionRefused`
  → every facade surfaced the same generic `OfflineError("offline")`
  → UI showed a generic unavailable message.

### Root cause (high confidence, verified in code)
**Architectural, not a network fluke:** beta.5 assumes a backend at
`localhost:8000`. With no hosted backend and no per-machine
`connected.base_url` config, Connected on any other PC is
deterministically offline. Contributing UX defect: ALL network
failures (DNS, refused, timeout, TLS, HTTP 5xx) collapsed into one
"Backend unreachable" message, so the real cause was invisible.
Historical beta.5 logs/laptop unavailable — exact socket-level error
on that machine is a *hypothesis* (almost certainly
`connection_refused`); the configuration defect itself is verified.

### Implemented corrections
- `core/connected/http.py`: new `_classify_net_error()` maps failures
  to stable codes — `dns_failure`, `connection_refused`, `timeout`,
  `tls_error`, `offline` — with non-technical Dutch messages. Applied
  to both request and SSE paths. No tokens/URLs-with-credentials in
  messages.
- `core/connected/status.py`: probe detail now carries the code
  (`code: message`) for diagnostics.
- `ui/connected_window.py`: startup runs one cached
  `connection_status.probe(force=True)` and shows a specific status
  ("Geen verbinding: De backend draait niet…" / backend-fout), not a
  login prompt — backend outage ≠ expired session (auth state
  untouched, session preserved).

### Cross-device simulation (no second laptop used)
`test_wb_doc_ipc.NetErrorClassificationTests` — 5 tests: refused,
DNS gaierror, timeout, TLS cert failure, default-config assertion —
**all PASS**. These are simulated socket errors, clearly not a
physical second-laptop test.

### Remaining deployment assumption (owner decision required)
Connected needs *some* reachable backend per installation: either
(a) documented LAN/hosted URL via `MARWANA_CONNECTED_BASE_URL` or
config.json, or (b) a bundled/local backend. Production hosting is
outside approved 1.0.0 scope — flagged, not changed.

## PART B — Whiteboard document-open IPC

### New contract (mirrors the proven `__wb_lesson` pattern)
- `POST /__wb_open_doc {request_id, doc}` → structural validation
  (dict, ≤8 MB), request_id idempotency (≤100 rids), enqueues
  `{"__wb_doc__": true, "request_id", "doc"}` on the SAME ordered
  pending queue → 202.
- `POST /__wb_doc_result` / `GET /__wb_doc_result?request_id=` —
  bounded result cache (50), identical to lesson_result.
- Implemented in BOTH hosts: `apps/whiteboard_window.py`
  (pywebview) and `apps/whiteboard.py` `_FallbackHandler` (browser).
- Webapp `main.js`: `drainQueue` routes `__wb_doc__` envelopes →
  `openSharedDocument()` with durable localStorage rid→result dedup
  (same as lessons — restart-safe, no double-open).

### Document lifecycle & safety
- `openSharedDocument()` re-validates via `WhiteboardDocument.fromJSON`
  (the ONLY accepted shape — native `format_version` docs).
- **Unsaved-changes protection:** `docStore.storageInfo()
  .has_unsaved_changes` → explicit `confirm()`; cancel →
  `{ok:false,error:'cancelled'}`.
- `docStore.flush()` → `replace(doc)` → `loadDocument(doc)` →
  document_id preserved, toast feedback, result POSTed back.
- Python `open_shared_document(app, doc)` ensures host, posts
  `/__wb_show`, queues, polls result ≤8 s → typed errors
  (`invalid_document`, `queue_failed`, `timeout`, `no_host`).

### Honest limitation — canonical Share format
Shared `.mwb` documents use the **collab canonical format**
(`format:"MarwanaOS Whiteboard"`, `version`, `pages[].objects`) —
verified in `backend/services/collab_state.py`. The webapp has **no
converter** for it (objects are free-form `kind` strings with no spec
in the webapp). `openSharedDocument` therefore returns
`unsupported_format` for canonical docs rather than half-loading.
Connected detects `format_version` and uses IPC only for native docs;
canonical docs keep the save+open fallback. A canonical→
WhiteboardDocument converter is the documented next step.

## PART C — Connected UX state

Unchanged structure (4 tabs, org chip, auth gate, logout, colleague
discovery, doc cards, grouped Activity). "Openen" now attempts true
in-session open for native docs. No further pixel polish claimed.

## PART D — Tests

`python -m unittest test.test_wb_doc_ipc test.test_connected_shell`
→ **17 tests: 14 pass, 3 env-skips** (backend deps on system python);
`.venv` → **17/17 OK**. Includes: IPC endpoints present in both
hosts, webapp drain contract, connected wiring, doc validation,
net-error classification, localhost-default documentation.

Whiteboard JS harnesses not re-run this WP (no harness-covered code
paths touched: main.js drain is additive; existing `__wb_pending`
item flow unchanged — envelopes are a new item type, old items
unaffected).

## Preservation

Additive only: new endpoints alongside existing ones, new envelope
type alongside item/lesson types, new UI branch with fallback kept.
No deletions, no commits/pushes/deps; parallel WIP untouched.

## Next steps

1. **Owner decision**: backend hosting story for Connected
   (LAN URL config vs bundled backend) — required for real
   cross-device use.
2. Canonical share-format → WhiteboardDocument converter (needs the
   objects-kind spec) to complete in-session open for all shared docs.
3. WP-Connected-5: Activity deep-links + visual polish pass.

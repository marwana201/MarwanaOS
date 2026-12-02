# Current Architecture Audit

Date: 2026-11-28 · Branch: `main` (1 ahead, 2 behind origin; extensive local WIP)
Method: full read-only code audit of `core/`, `ui/`, `apps/`, `updater/`,
`tools/`, `docs/`, `installer/`, plus git/worktree/stash inspection.

> **Warning found during audit:** `core/broadcast_service.py` "signatures"
> are plain unsalted SHA-256 digests — integrity checks only, **not**
> authentication. The remote `broadcasts.json` feed on GitHub is forgeable by
> anyone who can modify that file. See `SECURITY_AND_PRIVACY.md` §6.

---

## 1. Application shell

- `main.py` — `MarwanaOS(ctk.CTk)` root. Single-instance mutex
  `MarwanaOS_SingleInstance`. Boot screen → desktop. Startup checks at +3 s:
  update check, broadcast fetch, auto-backup; then a **60 s recurring remote
  broadcast poll** on a daemon thread.
- `ui/desktop.py`, `ui/start_menu.py`, `ui/taskbar.py` — shell UI.
- `core/window_manager.py` — custom window chrome for all app windows
  (`overrideredirect`), snap hotkeys, window lifecycle events.
- `core/app_registry.py` — static registry of 22 apps (`AppDefinition`),
  eager import of `apps/*.py` `open_*` functions.
- `core/app_contract.py` — optional mixin giving apps typed publish/subscribe
  on the event bus with automatic cleanup on window destroy.
- `core/event_bus.py` — **in-process only** pub/sub (exact topics + `"*"`
  wildcard, GUI-thread marshaling, recursion cap). No network, no persistence.
- `core/event_catalog.py` — canonical topic constants (System, Window,
  Document, Note, Calendar, Whiteboard events).

## 2. Storage & configuration

- Root: `%LOCALAPPDATA%\MarwanaOS` (`core/config.py:11`).
- `core/storage.py` — `atomic_write` (tempfile + fsync + `os.replace`),
  `read_json`/`write_json`/`safe_modify_json`. Backbone of all persistence.
- `core/data_store.py` — `APP_DATA_DIR/data/` JSON stores (notes,
  lessons, library, math studio docs).
- `core/config.py` — `marwanaos.json`, deep-merge defaults, mtime-cached.
  Contains **no secrets**.
- Other dirs: `ai_lab/` (chat sessions, catalogs), `broadcasts/`,
  `security/` (owner files), `boot-markers/`, `update-backups/`, `backups/`.

## 3. Owner system (single-owner, local)

`core/owner_auth.py` (360 lines) — `OwnerAuthService` singleton:

- `owner_registry.json`: `OwnerProfile{owner_id, owner_handle,
  password_hash (scrypt N=16384,r=8,p=1), salt, public_signing_key
  (declared, never populated)}`.
- `provisioning.token` (SHA-256 hash only), `owner_lock.json` tamper lock,
  `owner_audit.json` capped at 200 entries.
- Sessions: **in-memory only**, `secrets.token_urlsafe(48)`, 2 h expiry,
  revocable. Do not survive restart.
- 5 failed logins → 5 min in-memory lockout.
- `is_tampered()` blocks auth/provisioning on registry/lock mismatch.

`core/owner_recovery.py` (586 lines) — transactional credential recovery:
mutex-held, journaled, archived+rollback, `tools/recover_owner.py` CLI,
thorough unittest suite (`tools/test_owner_recovery.py`). **Untracked WIP.**

`ui/owner_console.py` (610 lines) — auth gate + tabs: Dashboard (3 static
cards), Broadcast Center (publish + git push), Update Manager (check-now
only), Message History (no retraction), Security & Audit (read-only log).
Any local user can open the window; the gate enforces auth.

## 4. Broadcast system (the only "network" feature)

- `core/broadcast_service.py` — `BroadcastMessage` (id, title≤120,
  body≤2000, category, priority, expires_at +14 d, target_version,
  "signature" = plain SHA-256 digest). `publish_broadcast` requires owner
  session. Clients dedup via `client_processed.json` and feed
  `notification_service`.
- `core/broadcast_sync.py` — transport is **git push/pull of
  `broadcasts.json`** on `raw.githubusercontent.com/.../main/broadcasts.json`,
  polled every 60 s. Owner push uses local `git` subprocess.
- `broadcasts.json` (repo root) — live feed, 3 test entries.
- Targeting: only `target_version` string; unused in filtering.
  **No scheduling, no retraction, no per-user targeting.**

## 5. Notifications (strong local core)

- `core/notification_service.py` — singleton; `Notification` dataclass with
  id/title/message/source_app/timestamp/priority
  (low|normal|high|critical)/category
  (system|application|update|calendar|note|backup|security)/read/
  action_event deep-link/persistent. Persisted to `notifications.json`,
  history cap 100, retention 7 d.
- Entry: `notify()` or `system.notification.dispatch` event; read/dismiss
  APIs publish lifecycle events.
- Config gating: enabled, per-app filters, min priority, quiet hours
  (with calendar-aware mode); high/critical break through.
- `ui/toast.py` — ToastManager/ToastCard (priority colors, countdown,
  hover-pause, action button, positions, sounds).
- `ui/notification_center.py` — slide-out drawer, grouping, filters,
  detail popup, live refresh via bus events.
- **Gaps:** single-user, no recipients/targeting, no remote delivery,
  no per-channel preferences beyond local filters.

## 6. Chat — local AI only

- `apps/marwana_chat.py` (~3000 lines) — local Ollama chat UI (4 themes,
  attachments inlined as text ≤512 KB, reactions, variants, exports
  txt/md/html/json/pdf, session import/export).
- `core/chat_sessions.py` — JSON store `ai_lab/chat_sessions.json`;
  session/message schema is clean and reusable (id, title, favorite,
  pinned, archived, messages[]{id, role, content, at, attachments,
  reactions, quality}) but roles are hardwired `user|assistant`.
- **No user-to-user messaging exists anywhere.**

## 7. Content apps & data formats

| App | Storage | Format | Sharing today |
|-----|---------|--------|---------------|
| Notes (`apps/notes.py`) | `data/notes.json` via data_store | `{id,title,body,favorite,updated}` plain text | none |
| Whiteboard V2 (`apps/whiteboard_shell_v2.py` + `core/whiteboard/`) | `.mwb` files, atomic tmp+fsync+replace, `.bak`, autosave recovery, schema v1→v5 migration | JSON `MarwanaOS Whiteboard` v5, pages/objects/viewport | none; PNG export key stubbed/unimplemented |
| Lesson Planner | `data/lessons.json` | `{title,date,goals,phases,notes}` | TXT export only |
| Teaching Library | `data/library.json` | metadata `{name,path,category,favorite,notes}` — **absolute local paths** | none |
| Math Studio | `data/math_studio_*.json` | documents/questions JSON | PDF worksheet export |
| Chat sessions | `ai_lab/chat_sessions.json` | versioned JSON | export files only |

`experiments/quickdraw-prototype/` — next-gen JS whiteboard (`.mwbd`
format, Quickdraw-derived, math objects, mathlive), fully tested, **not yet
integrated** into the Python shell.

## 8. Updater (mature, reusable)

`updater/` package + `updater_app.py` (separate PyInstaller process):

- Check: `core/auto_update.py` → `GitHubReleaseProvider` fetches
  **Ed25519-signed** `updater_manifest.json` from GitHub raw; legacy
  unsigned `version.json` fallback is notification-only.
- Verify: canonical-JSON Ed25519 signature (`updater/integrity.py`),
  embedded `OFFICIAL_RELEASE_PUBLIC_KEY`; per-asset SHA-256;
  SemVer channel/minimum-version/no-downgrade; arch detection via PE
  header (correct under ARM64 emulation).
- Install: safe-zip validation (traversal/device-name/ADS/symlink
  blocked), staged version check, parent-pid wait, install-dir backup,
  atomic dir swap, post-install verify, relaunch + **boot-marker
  handshake**, full rollback with lock-retry.
- **No Authenticode/PE signing** — integrity rests on manifest+SHA-256.
- Inno Setup installer (`installer/MarwanaOS.iss`) — admin install,
  x64-compatible, version string currently stale (beta.1 vs beta.2.1);
  never touches `%LOCALAPPDATA%` data.

## 9. Design system & i18n

- `ui/design.py` — "Scientific Minimalism": layered dark navy palette
  (`#070B12`→`#20303F` borders), semantic colors, configurable accent
  (default cyan-teal `#58D6E8`), Segoe UI + Cascadia Mono type scale,
  widget factories (card/panel/section_label/buttons/scroll theming).
- `ui/motion.py`, `ui/animation_engine.py` — cancellable tweens,
  reduced-motion aware.
- `core/i18n.py` + `locales/{en,nl}.json` — flat key catalogs, `tr()`
  with fallback; **partially adopted** (much UI hardcoded).

## 10. Tests & release

- `tools/test_*.py` — ~31 standalone `unittest` scripts;
  `tools/run_tests.py` CI harness (180 s timeout, SDL dummy drivers).
  Hermetic via monkeypatched path constants.
- `tests/quality_pipeline/` — pytest suite for the AI quality pipeline.
- `.github/workflows/release.yml` — Python 3.13, compileall → tests →
  both PyInstaller specs → portable ZIP + sha256 → Inno Setup artifact.
  No GitHub Release creation, no manifest signing in CI (offline signing
  via `tools/sign_manifest.py`).

## 11. Networking inventory (complete)

| Endpoint | Purpose | Auth |
|----------|---------|------|
| `raw.githubusercontent.com/.../updater_manifest.json` | signed update manifest | Ed25519 sig |
| `raw.githubusercontent.com/.../version.json` | legacy version pointer | none (notify-only) |
| `github.com/.../releases/download/...` | update ZIP assets | SHA-256 in manifest |
| `raw.githubusercontent.com/.../broadcasts.json` | broadcast feed (60 s poll) | **none (forgeable)** |
| `api.github.com` | AI Lab research metadata | none |
| `127.0.0.1:11434` | local Ollama | n/a (loopback) |

No `requests`/`websocket`/`socket`/`http.client` usage anywhere; all HTTP
is `urllib.request` with timeouts. **No backend client, no auth tokens on
the wire, no realtime transport, no remote file storage.**

## 12. Gap summary vs MarwanaOS Connected

| Area | Exists | Missing |
|------|--------|---------|
| Owner auth | scrypt, lockout, tamper lock, recovery, audit | persisted sessions, MFA, DPAPI protection, audit integrity, multi-admin |
| Owner console | auth gate + 5 tabs | real dashboard, security center, audit search/export, broadcast scheduling/targeting/retraction, signed broadcasts |
| Broadcast | publish + git-feed sync + notification fan-out | cryptographic signing, backend delivery, targeting, scheduling |
| Notifications | full local platform | recipients, remote delivery, per-channel prefs, workspace targeting |
| Accounts | — | everything (registration, sessions, profiles, recovery) |
| Chat | AI chat + reusable session schema | conversations, participants, delivery, moderation |
| Invitations | — | everything |
| Collaboration | event bus + app contracts | workspaces, roles, shared documents |
| Share | export dialogs, `.mwb` format | share service, links, permissions, web viewer |
| Backend | — | API, DB, auth service, realtime, object storage |
| Design | mature token system | Connected-surface components |

## 13. Local WIP status (untouched)

`git status` shows extensive uncommitted modifications across `apps/`,
`core/`, `ui/`, `locales/`, `main.py`, plus untracked `core/owner_recovery.py`,
`core/quality_strategy.py`, `core/response_classifier.py`,
`core/task_intent.py`, `tools/recover_owner.py`, `tools/test_owner_recovery.py`,
`tests/`, `docs/interpreter-startup-audit.md`, `docs/quality_pipeline.md`,
and many `experiments/quickdraw-prototype` files plus `tools/_tmp_*` debug
artifacts. **None of it was modified by this audit.** Several worktrees
exist under `%TEMP%` for updater fixes and release betas.

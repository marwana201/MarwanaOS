# S1 — E2E API Workflow Suite — Report

**Date:** 2026-12-04 · **Work package:** S1 · **Type:** test-only implementation
**Scope authorized:** new `backend/tests/test_e2e_workflows.py` + this report. No production code, no migrations, no schema changes, no commits/pushes.

---

## 1. Scope

Implement a genuine API-level E2E suite proving the Connected components work
*together* through real FastAPI routes, auth dependencies, services and DB
persistence — workflows A–G + negative scenarios + DB validation.

## 2. Initial repository state

- Branch `main`, HEAD `6372ac0` (manifest publish commit, `origin/main` synced).
- Git status at baseline: ~169 entries (~94 untracked, 17 modified tracked).
- Active unrelated WIP preserved: Math Studio 2.6C (`apps/math_studio.py`,
  `core/math_html.py`, `tools/test_math_html.py`), user's `core/github_client.py`/
  `installer_script.py`/`release_config.py` edits, `tools/ai_test_manifest.json`,
  `tools/test_math_export_flow.py`/`test_math_studio_editor.py` fixture changes.
- Prior audit baselines verified fresh this round: backend suite **318 passed**,
  `tools/test_connected.py` **66/66** (pre-change).

## 3. Test architecture

- **File:** `backend/tests/test_e2e_workflows.py` — 20 tests, 8 classes.
- Reuses existing fixtures from `backend/tests/conftest.py`: session-scoped
  `TestClient`, `register_user`, per-test table cleanup via `_clean_tables`,
  SQLite test DB in tempdir, `MARWANA_REGISTRATION_ENABLED=true`,
  `MARWANA_DEV_MODE=true`, argon2 cheapened. **No new fixtures, no mocks.**
- Helper `make_user()` performs real register→login→`/auth/me` per user;
  `_mwb()`/`_b64()`/`_create_share_doc()` replicate the share-test contract
  (only `whiteboard` doc_type is supported by `share_service.SUPPORTED_TYPES`).
- DB assertions use the existing models (`WorkspaceMember`, `DocumentShare`,
  `SharedDocument`, `NotificationRecipient`, `Session`, `ChatMessage`) via
  `db_session` — real persistence checks, not API-only.

## 4. Implemented workflows — all VERIFIED TESTED

| Workflow | Tests | Result |
|---|---|---|
| **A — Auth** | register/login/me/logout, refresh rotation, session revocation (DB `revoked_at` → 401), unauth+garbage-token 401s, cross-user denial | ✅ 3 tests |
| **B — Chat** | direct conversation create→send→read by both members, non-member 403, empty-content rejection w/ DB count unchanged, group lifecycle + outsider 403, duplicate direct-conversation dedup | ✅ 3 tests |
| **C — Workspaces** | create/detail/role, non-member 403 + list isolation, rename persists, member-cannot-rename 403, invalid payloads | ✅ 2 tests |
| **D — Invitations** | full lifecycle (invite→received list→no access pre-accept→wrong-user accept denied→accept→member role), revoke→accept fails, invalid ID | ✅ 3 tests |
| **E — Share** | account share create→shared-with-me→content read, viewer-cannot-edit/manage, unrelated 404, revoke→access lost, invalid doc_type/content rejected, DB row verification | ✅ 3 tests |
| **F — Notifications** | workspace invite produces real notification + `notification_recipients` row for correct user, unrelated user sees none, read-state update persists, detail isolation | ✅ 2 tests |
| **G — Full journey** | register A+B+C → workspace → invite → notification → accept → access → share doc → B reads → chat A↔B → DB verifies membership+share rows; C denied throughout | ✅ 1 test |
| **Negatives** | missing auth on all surfaces, invalid auth, cross-user resource access (doc/content/versions/shares), malformed register/workspace/message payloads leave zero DB rows | ✅ 3 tests |

## 5. Negative scenarios covered

Missing auth (all 7 surfaces) · garbage Bearer token · revoked session ·
cross-user read/write/manage on docs · non-member workspace/chat access ·
wrong-recipient invitation accept · revoked invitation accept · invalid
invitation ID · invalid doc_type · invalid whiteboard content · empty
message/workspace/register payloads (DB-count verified unchanged) ·
duplicate direct-conversation dedup.

## 6. Database validation performed

- `SharedDocument` row: `owner_user_id`, `status=active`, `size_bytes>0`.
- `WorkspaceMember`: `status=active` for accepted invitee.
- `DocumentShare`: `permission=viewer` for correct `recipient_user_id`.
- `NotificationRecipient`: row exists for invitee's `user_id`.
- `Session.revoked_at` → subsequent `/auth/me` returns 401 (real revocation).
- Negative payloads verified via `func.count()` before/after — no partial rows.

## 7. Test execution results

| Suite | Command | Result |
|---|---|---|
| New E2E | `pytest tests/test_e2e_workflows.py -q` | **20 passed** (3.49s) |
| Full backend | `pytest tests -q` | **338 passed** (51s; was 318 + 20 new) |
| Connected | `python tools/test_connected.py` | **66/66 OK** (13.8s) |

Environment: `.venv` Python, SQLite test DB (tempdir), Windows. Warnings:
pre-existing Starlette/httpx deprecation notices only; none introduced by S1.

## 8. Coverage limitations

- **API layer only** — GUI/desktop windows still unexercised end-to-end
  (S2 candidate; requires interactive session or GUI test harness).
- **Single backend process** — SSE/presence multi-worker behavior remains
  architecturally limited by design (documented in Stabilization Audit R2);
  E2E suite does not test realtime delivery.
- **SQLite only** — PostgreSQL compatibility covered by existing dedicated
  suite, not re-run here.
- **Offline scenarios** — client-side offline/queue behavior is desktop-side,
  not API-testable.
- Share covers `whiteboard` doc_type only (sole supported type).
- No rate-limit exhaustion or concurrent-write race tests (existing suites
  cover service-level idempotency via `client_key`).

## 9. Remaining defects or blockers

**None found.** Every workflow A–G succeeded against real routes on first
correct run; the only fixes needed were test-side response-shape corrections
(`{"conversation": …}`, `{"message": …}`, `NotificationRecipient` model).
No production defect discovered — no production code was touched.

## 10. Recommendations for S2

1. **S2 candidate — Desktop/GUI E2E:** scripted or manual smoke of Connected
   windows (chat send, workspace open, invite accept, share open) against a
   live local backend — closes the last "never run product-level E2E" gap
   (Audit risk R3 residual).
2. Consider adding a PostgreSQL variant run of this suite if CI gains a PG
   service — the suite is DB-agnostic via conftest.
3. Optional: SSE delivery assertion using TestClient streaming endpoint —
   currently only polling paths are exercised.

## 11. Preservation confirmation

- No commits, pushes, merges, releases.
- New files only: `backend/tests/test_e2e_workflows.py`,
  `docs/connected/S1_E2E_WORKFLOW_REPORT.md`.
- All pre-existing WIP (Math Studio 2.6C, user core/installer edits,
  ~170 git-status entries) untouched and preserved.
- Git status delta vs baseline = +2 files (test + report).

**Status: S1 COMPLETE — all 16 acceptance criteria met.**

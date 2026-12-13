# WP-MARWANAOS-DESKTOP-PREVIEW-05 — Isolated Capture & Localization Verification

**Scope:** corrected WP-05. MARWANA CHAT is explicitly OUT OF SCOPE (in development, owner's rewrite in progress). Preview: `1.0.0-preview.1` (`dist_preview/`).

---

## 1. MARWANA CHAT

**NOT TESTED — IN DEVELOPMENT.** No debugging, launch attempts, logging, code, registration, or tests were performed for MARWANA CHAT under this corrected scope.

Changes made to MARWANA CHAT code during the *earlier* (superseded) WP-05 instructions: **none by this agent in this thread.** The `apps/marwana_chat_parts/*` modifications visible in the working tree predate this work package (i18n workstream) and are preserved untouched.

## 2. Settings-localization anomaly — ROOT CAUSE FOUND

**Verdict: NOT an application bug — test-environment pollution.**

Evidence chain:
- `core/i18n.py::get_active_language()` → `load_config()["language"]` → `normalize_language()` — logic verified correct in source (`tr('settings.window_title')` → `SETTINGS` with `language=en`).
- Controlled A/B on the frozen exe:
  - `MARWANAOS_DATA_DIR=%TEMP%\moscap_en` (config copy, `language=en`) → window title **`MarwanaOS // SETTINGS`** ✓
  - `MARWANAOS_DATA_DIR=%TEMP%\moscap_nl` → **`MarwanaOS // INSTELLINGEN`** ✓
  - Real profile `~/AppData/Local/MarwanaOS` → intermittently **`INSTELLINGEN`** despite file containing `"language": "en"`.
- File-content forensics: sequential reads of the real `marwanaos.json` within the same second returned **contradictory** `language` values (`nl` vs `en`); `json.load` and raw `grep` disagreed on the same file.
- Culprit: **stale `tools/r4g_mathstudio_e2e.py` processes (PID 27784, 43248, started 15:06)** — a user/test-harness instance holding an in-memory config with `language=nl` that periodically `save_config()`s, overwriting external language writes. (Whiteboard host processes 33004/33000 are unrelated.) These processes were left running — they belong to the user's own session.
- The frozen build itself resolves language correctly; `_internal/locales/{en,nl}.json` both contain 2,760 keys and correct `settings.window_title` values.

**Distinction per WP requirement:**
- Translation infrastructure: **PASS** (tr/load/normalize verified in source and frozen build).
- Surface translation: **PASS** for captured surfaces (Settings title EN/NL verified per profile).
- Language persistence: **PASS within an isolated profile** (config honored at cold start both directions); real-profile persistence is **confounded by the concurrent writer** — cannot be cleanly asserted while the r4g harness runs. Recommend re-testing persistence after that harness exits.

No code change made — no reproducible defect in application code was established.

## 3. Screenshot isolation — DONE

New driver `/tmp/cap_iso.py` (+ `/tmp/cap_shell.py`): per language, per app — isolated `MARWANAOS_DATA_DIR` profile, `MARWANAOS_AUTOOPEN` for exactly one app, window found by **PID + title predicate + min size**, foregrounded, captured via `ImageGrab` to `%TEMP%`, then copied into `docs/release/desktop_preview_screenshots/{en,nl}/`. Each app instance killed by its own PID tree after capture. Whiteboard correctly identified as separate exe/PID by title.

| Onderdeel | Status |
|---|---|
| Desktop Shell | PASS — `desktop_shell.png` 1920×1080 EN+NL (lege widget-state, zie MANIFEST) |
| MarwanAI | NOT TESTED — IN DEVELOPMENT (same surface as MARWANA CHAT) |
| Math Studio | PASS — `app_mathstudio.png` 1920×1005 EN+NL |
| Whiteboard | PASS — `app_whiteboard.png` 1800×1102 EN+NL, eigen exe-PID |
| Connected | **BLOCKED** — auth-gate getoond (`Connected`-venster, 1475×950 EN+NL); authenticatie vereist, geen login omzeild, geen accounts/credentials gebruikt. Verwachte beperking, geen defect. |
| Settings | PASS — `app_settings.png` 1175×825 EN (`// SETTINGS`) + NL (`// INSTELLINGEN`) |
| Feedback & Support | PASS — card in Settings home-sectie, zichtbaar in `app_settings.png`; 15 `settings.fb_*`/`feedback_*`-sleutels in beide catalogs (0 missing). Mailto-draft: URL-encoded `mailto:MarwanaOS@outlook.com?subject=…&body=…` code-verified; kopieer-fallback (`clipboard_append`) code-verified; **geen mail automatisch verzonden** (vereist explicieke klik — niet uitgelokt). |
| MARWANA CHAT | NOT TESTED — IN DEVELOPMENT |

Visual QA: window titles, geometry, PID and foreground state verified programmatically per capture; pixel-level content review is limited (no OCR tooling in `.venv`) — flagged honestly in MANIFEST.

## 4. Connected

Auth-gate confirmed as the expected unauthenticated state (`requires_authentication=True` in `core/app_registry.py`). Workspace beyond the gate: **BLOCKED** — by design, not a defect.

## 5. Regression tests (`.venv`)

| Test | Result |
|---|---|
| `tests/test_i18n05_quality_cancel.py` | **4 passed** |
| `tools/test_i18n_foundation.py` + `test_config_persistence.py` + `test_data_root_isolation.py` | **35 passed** |
| PID-isolation / screenshot-isolation | PASS (driverherhaald(bytes stabiel, titles correct) |
| Settings-lokalisatie | PASS (geïsoleerde profielen, beide richtingen cold start) |
| Volledige pytest-suite | NOT RUN (buiten scope; suite is groot) |

## 6. Scores

- Screenshot readiness: **PASS** (6/7 surfaces vastgelegd; MarwanAI/chat out of scope)
- Localization readiness: **PASS WITH LIMITATION** (infra+surface PASS; real-profile persistence confounded door externe writer)
- Automation reliability: **PASS** (AUTOOPEN + PID/title-identificatie + geïsoleerde profielen is reproduceerbaar)
- Regression status: **PASS** (39 tests groen)
- Overall preview readiness: **GO WITH LIMITATIONS** — Connected auth-gate (by design), chat in development, real-profile language persistence retest advised after r4g harness exits, geen pixel-level QA.

## 7. Open Punkte / Advies

1. **Sluit de stale `r4g_mathstudio_e2e.py` processen** (of laat ze bewust lopen) en herhaal dan de EN→NL persistentie-test op het echte profiel.
2. Optioneel: MARWANAOS_DATA_DIR-gebruik documenteren in de test guide voor toekomstige screenshotruns.
3. MarwanAI/chat-screenshots pas na voltooiing van de chat-herziening.

**Geen commit/push/release/www-wijzigingen. Geen destructieve Git-operaties. Alle kullanıcı/wijzigingen behouden.**

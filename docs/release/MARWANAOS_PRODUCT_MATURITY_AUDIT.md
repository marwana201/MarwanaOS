# MarwanaOS Product Maturity & Release Strategy Audit

**Date:** 2026-12-02
**Auditor:** Devin (independent audit, read-only)
**Scope:** Full product — not only RC11 or Connected
**Constraint honored:** no code changes, no builds, no publication, all WIP preserved

---

## 1. Managementsamenvatting

MarwanaOS is a large, ambitious product: a full custom Windows desktop
environment (boot sequence, wallpaper, start menu, taskbar, command
palette, widgets, notification center, quick settings) plus ~25
applications, a local AI layer (Ollama + optional cloud providers), a
FastAPI "Connected" backend with accounts/admin/workspaces/chat, an
interactive whiteboard, a math content studio, and a lesson-controller
recommendation engine.

The engineering is real and unusually well-tested *for a solo project*:
98 test files, packaged smoke suites, real-GUI verification harnesses,
cryptographically signed update manifests with rollback, DPAPI-protected
credentials, and eleven rounds of adversarial release audits.

**However, the product is not yet a coherent 1.0.** Three structural
facts dominate the assessment:

1. **RC11 — the only verified release artifact — is already significantly
   behind the current source.** Post-build WIP includes a *whiteboard
   data-persistence fix* (verified absent from the RC11 binary), Math
   Studio block-model v2, lesson-controller suppression rework, and the
   toast shutdown guard. RC11's Whiteboard loses documents on restart.
2. **Connected cannot work for external users today.** The backend
   defaults to `http://localhost:8000`; there is no hosted backend, no
   public TLS endpoint, and no in-app way for a beta user to configure
   one. Connected features degrade to "unavailable" — honest, but the
   feature set is effectively dev-only.
3. **Version/documentation drift.** `version.json`, release notes,
   installer script and updater manifest all still say
   `1.0.0-beta.2.1`/`beta.1` while the product contains features far
   beyond that label (Connected accounts, admin console, Math Studio,
   lesson controller). 426 files are modified-uncommitted in the working
   tree — there is no clean VCS baseline for what ships.

**Verdict (§16): B — PUBLIC BETA NA BEPERKTE REPARATIES.** The product
is genuinely close to a credible public beta, but RC11 as-is should not
be published: the Whiteboard persistence defect is a headline-feature
data-loss bug, and the Connected backend story must be resolved or
explicitly gated. Both fixes largely *exist in source already* — the
remaining work is a rebuild (RC12), re-verification, and honest release
metadata. 1.0 Stable is not yet justified.

---

## 2. Productinventarisatie

### 2.1 Repository scale

| Area | Contents |
|---|---|
| `apps/` | 26 modules: calculator, calendar, classroom_mode, classroom_timer, display_guard, file_manager, lesson_assistant, lesson_planner, marwana_ai, marwana_chat, marwanacraft (game), math_studio, math_toolbox, model_catalog, notes, settings, system_monitor, task_manager, teacher_workspace, teaching_library, terminal, whiteboard, whiteboard_window, ahk_center |
| `ui/` | 38 modules: desktop, boot (5 modules), start_menu, taskbar, command_palette, window_overview, notification_center, notifications_window, quick_settings, toast, glass/design/motion/animation, account_window, auth_gate, owner_* (6 owner-console modules), recommendation_panel, chat_window, workspaces_window, invitations_window, share_window, password_field, search_actions, focus, ambient_light, desktop_editor, desktop_widgets, i18n-facing strings |
| `core/` | ~55 modules + subpackages: app_registry, window_manager, config, storage, data_store, logger, event_bus, i18n, hotkeys, search_engine, auto_update, updater glue, backup, proc_guard, perf_profile, broadcast_service/sync, greeting, display_geometry, notification_service, owner_auth, version; `connected/` (22 modules); `lesson_controller/` (12 modules); `math_content/`; `ai_providers/` (base, local_ollama, gemini, router, budget, privacy, secrets, chat_bridge); `ai_tools/` (catalog, executor, orchestrator, policy, registry); display_guard/ |
| `updater/` | manifest, integrity, download_manager, installer, orchestrator, package, release_provider, rollback, update_checker |
| `backend/` | FastAPI app: api/, app/, core/, models/, repositories/, migrations (alembic), docker-compose, Dockerfile |
| `whiteboard/` | quickdraw engine (JS packages + tests), app/ assets incl. test harness pages |
| `tools/` | 140 scripts; **98 `test_*.py` suites** + GUI verification harnesses |
| Packaging | 3 PyInstaller specs + `build_release.ps1` + Inno Setup script + GitHub Actions release workflow |

### 2.2 Maturity classification (source-level, current tree)

| Component | Class | Evidence |
|---|---|---|
| Desktop shell (boot/desktop/taskbar/palette/widgets/notifications) | **Volledig** | Packaged smoke 29/0/0; persistent layout; mutex; boot markers |
| Window manager / focus / display geometry | **Volledig** | `core/window_manager.py`, multi-monitor geometry, focus job lifecycle |
| Settings / personalization / i18n (en, nl) | **Volledig** | locales bundled; settings app integrated |
| Notes, Calculator, Calendar, Terminal, File Manager, Task Manager, System Monitor | **Volledig–Gedeeltelijk** | Smoke-tested launch/close; autosave verified for Notes; depth varies |
| Display Guard | **Volledig** | Smoke-tested open/close ×2; geometry engine + guard module |
| Classroom Timer / Classroom Mode / Math Toolbox / Lesson Planner / Lesson Assistant / Teaching Library / Teacher Workspace | **Functioneel, diepgaand** | Extensive lesson_controller + math_content subsystems; G4.x acceptance docs show rigorous staged testing |
| Whiteboard | **Functioneel maar net gecorrigeerd** | Editor mature (quickdraw engine, JS test suites); **persistence fixes landed post-RC11** — RC11 binary non-persistent |
| Math Studio | **Gedeeltelijk→volwassen (WIP)** | Block model v2 (answer/explanation/points) + LaTeX display helpers landed post-RC11; PDF export, exam mode exist |
| MARWANA AI | **Functioneel met externe afhankelijkheid** | Ollama local + Gemini provider + router/budget/privacy; graceful "no Ollama" state; requires user-installed Ollama for full function |
| Marwana Chat | **Functioneel (Connected)** | WYSIWYG math editor, lesson design, coaching; depends on Connected backend for full function |
| Connected (accounts/chat/workspaces/share/broadcast/admin) | **Functioneel in dev; niet extern bruikbaar** | Full auth stack verified (DPAPI, refresh rotation, admin authz server-side); default base URL `http://localhost:8000`, no hosted backend |
| Updater | **Volwassen ontwerp** | Ed25519 signed manifest, SHA-256 verify, backup + rollback + retry-on-lock; manifest currently only published for beta.2.1 |
| marwanacraft | **Prototype/game** | Bundled game; lowest maturity, self-contained |
| Owner Console / admin accounts | **Functioneel (Connected)** | Owner gate verified 10/10 GUI; admin sign-in verified dev+packaged |

---

## 3. Productvolwassenheid per onderdeel (score 0–5)

| Onderdeel | Score | Bewijsgrond |
|---|---|---|
| Desktop- en core-ervaring | **4** | Comprehensive smoke coverage, persistent layout, animations, recovery markers; single-hardware validation only; CTk teardown noise remains |
| Vensterbeheer & multitasking | **4** | window_manager with focus jobs, snapping, workspace presets; packaged-verified |
| Start Menu / Taskbar / Command Palette | **4** | Real-GUI verified open/launch/close cycles; search covers multiple domains |
| Widgets & personalization | **4** | Add/remove/persist-across-restart verified in packaged smoke |
| Notifications & Toasts | **3** | Lifecycle tested incl. new shutdown guard (source only — not in RC11); CTk `after` teardown noise at exit |
| Accounts & local auth | **4** | DPAPI storage, password field masking verified in real GUI, account window close races fixed+tested |
| Administrator Sign-In | **4** | `show='0'` defect found & fixed; dev 10/10 + packaged 10/10 real-GUI |
| Connected auth/session | **3** | Architecture sound (rotation, revocation, separation); but unreachable for external users (localhost default, no hosted backend) |
| Whiteboard editor | **4** | Deep engine + JS tests; magnetic alignment, MathLive, lesson mode, Math Studio bridge |
| Whiteboard persistence | **2 in RC11 / 4 in source** | **RC11 binary verified to lack all persistence fixes** (private_mode, storage_path, fixed port) → documents lost on restart; source fixed + GUI-verified post-build |
| Math Studio | **3** | Rich feature set (blocks, exam mode, PDF, grading); v2 model + LaTeX display are post-RC11 WIP |
| Lesson Controller / recommendations | **3** | Sophisticated context/recommendation engine; Fase 2.8 suppression rework post-RC11; heavy WIP |
| MARWANA AI | **3** | Multi-provider router, privacy layer, graceful degradation; dependent on external Ollama install; cloud path needs API key |
| Display Guard | **4** | Geometry engine, packaged open/close verified |
| Updater & release pipeline | **4** | Signed manifest + rollback + hardened DistPath (9/9 tests); CI parity good; manifest publication is manual |
| Installer (Inno) | **3** | Script exists and is sane (never touches user data); version hardcoded beta.1; last built artifact is beta.1 — stale |
| Security & privacy posture | **4** | DPAPI everywhere, server-side authz, no token logging, secrets in env; no public security review beyond internal audit |
| Documentation (dev) | **4** | Extensive phase docs, audit reports, release pipeline docs — unusually thorough internally |
| Documentation (user-facing) | **2** | INSTALL/RELEASE_NOTES stale (beta.1/beta.2.1); no user guide; GITHUB_PAGE.md is an unpublished concept |
| Performance | **3** | perf_profile capability tiers, perf audit docs exist; no published benchmarks; single-device validation |
| Hardware compatibility | **3** | x64-under-Prism ARM64 verified consistent; single test machine; no native ARM64 |
| Test coverage | **4** | 98 suites; source+GUI+packaged tiers; gaps: long-session soak, multi-monitor, real-worldConnected load |

**Average ≈ 3.4** — "functioneel, maar metgebrareerde beperkingen", dragged down by user-facing docs, Connected reachability, and the RC11/source divergence.

---

## 4. Desktop- en UX-audit

**Strengths (evidence-backed):**
- Boot → desktop handoff is animated and verified; boot markers + corrupt-config recovery tested in packaged smoke.
- Single-instance mutex enforced and tested (second launch blocked).
- Layout persistence across restart verified; widget library add/remove/persist verified.
- Command palette launches real apps; search spans question bank/notes/plans/whiteboards.
- Design system is coherent: `ui/design.py`, `glass.py`, `motion.py`, `animation_engine.py` centralize the "Elegant Floating Glass" language; consistent tokens (MUTED etc.) across apps.
- i18n: en + nl locale files bundled; Dutch-first strings throughout.

**Weaknesses / risks:**
- CustomTkinter teardown produces `invalid command name` stderr noise (CTk-internal `after` jobs) — cosmetic, exit-only.
- The toast shutdown TclError is fixed in source but **RC11 still contains it** (stderr noise during exit).
- UX consistency at depth is asserted by design docs more than by usability testing; no formal UX study exists.
- Performance feel is validated on one ARM64 laptop only.

**Coherence verdict:** architecturally one environment (shared design tokens,
window manager, event bus); the *experience* coherence is plausible and
partially verified, not proven at beta scale.

---

## 5. Applicatie-audit

### MARWANA AI (`apps/marwana_ai.py`, `core/ai_*`)
- Ollama status/models surfaced honestly ("Geen lokale Ollama-service…").
- Streaming chat with cancel event + diagnostics; model unload on switch.
- Providers: local_ollama, gemini; router + budget + privacy modules exist.
- **Gap:** full function requires user-installed Ollama or a configured
  Gemini key — neither is bundled; beta docs must set expectations.
- Score 3: functional, externally dependent, graceful degradation verified
  only at source level.

### Whiteboard (`apps/whiteboard*.py`, `whiteboard/`)
- Editor: quickdraw engine, magnetic alignment (doc'd), MathLive, rich
  text, pages, zoom/pan, lesson mode, Math Studio ↔ Whiteboard bridge,
  Teacher Workspace delivery (G4.7.4: 19/19 + 31/31 browser + 13/13 GUI).
- **RC11 binary proof (PYZ extraction):** lacks `private_mode=False`,
  `storage_path`, `WB_PREFERRED_PORT`/`47832`, `__wb_formula_result`.
  → **All documents are lost on every restart in RC11.** Source fixed
  and GUI-verified post-build. This is the single most important
  finding of this audit.
- Dev-only JS test pages ship inside `_internal/whiteboard/app/test/`
  and are reachable on 127.0.0.1 while the host runs (localhost-only → LOW).

### Math Studio (`apps/math_studio.py`, `core/math_studio.py`, `core/math_content/`)
- Blocks, undo/redo, dirty-state, PDF export, exam/grading mode,
  teaching-library integration.
- v2 content model (answer/explanation/points kwargs, `latex_to_text`,
  `block_field_display`) and `new_block` signature changes are **post-RC11
  WIP** — PYZ check: `explanation` absent from RC11's `apps.math_studio`.
- Score 3: capable but mid-refactor; the shipped RC11 model is the older one.

### Teacher Workspace / Lesson Controller (`apps/teacher_workspace.py`, `core/lesson_controller/`)
- 12-module context/recommendation engine; workspace presets, lesson
  flow, recommendation panel with accept/dismiss.
- Fase 2.8 suppression rework (relevance fingerprint) post-RC11 —
  PYZ check confirms `set_relevance_fingerprint` absent.
- Score 3: sophisticated, actively evolving; recommend labelling
  preview/experimental in beta notes.

### Overige apps
Notes (autosave verified), Display Guard (verified), Calculator,
Calendar, Terminal (real runner), File Manager, Task Manager, System
Monitor, Classroom Timer/Mode, Math Toolbox, Lesson Planner/Assistant,
Teaching Library — all launch/close verified in packaged smoke;
depth per-app varies; none show evidence of prototype-quality in the
shell paths tested. `marwanacraft` is a self-contained game — fine as a
bonus, irrelevant to core verdict.

---

## 6. Connected- en accountaudit

Verified in Rounds 11.5/12/13 and re-confirmed against current code:

- **Auth lifecycle:** startup restore → token validation → refresh
  rotation → profile → greeting; logout invalidation; account switching;
  offline state honest. No duplicate auth state found.
- **Storage:** DPAPI for session tokens, admin session, API key;
  no secrets in logs; server-side authorization with separate token
  types (user vs admin); admin provisioning refuses overwrite without
  `--add`, uses getpass + server-side hashing; no default credentials.
- **Admin Sign-In:** `show='0'` defect root-caused and fixed; real-GUI
  verified on dev (10/10) and packaged RC11 (10/10).
- **Critical reachability gap:** `core/connected/config.py:17` —
  `DEFAULT_BASE_URL = "http://localhost:8000"`. `backend_host.py`
  explicitly only supervises a *local dev* backend and returns
  `remote`/`unavailable` otherwise. **There is no hosted backend, no
  public TLS endpoint, no user-configurable URL in the UI.** For public
  beta users, every Connected feature (account sign-in, chat, workspaces,
  share, broadcasts, admin) is dead on arrival unless the owner deploys
  infrastructure and ships a new default/configuration.
- Also note `http://` default — credentials would traverse plaintext if
  a remote URL were configured without TLS.

**Verdict:** architecture 4, external readiness 1–2. For beta:
either host the backend properly (HTTPS, domain, manifest update) or
explicitly gate Connected behind "requires server — coming soon".

---

## 7. Hardwarecompatibiliteit

| Claim | Status |
|---|---|
| x64 Windows 10 1903+/11 | **Theoretically compatible** — PyInstaller x64 bundle; not physically tested (no x64 machine available) |
| ARM64 via Prism/emulation | **Physically tested** on Samsung Galaxy Book4 Edge (Snapdragon X Plus, 16 GB) — all exes + python DLLs are x64 (`0x8664`), consistent bundle |
| Native ARM64 | Not built; not claimed |
| Multi-monitor / DPI scaling | Code paths exist (display_geometry, check_dpi_scaling); partially exercised; no formal multi-monitor test |
| Low-end hardware | `perf_profile.py` tiers (light/balanced/high) — but the profile logic itself was just reworked post-RC11; untested at scale |
| GPU variation | CustomTkinter/SDL2 — generic; untested beyond one device |

**Honesty requirement:** all compatibility claims currently rest on ONE
laptop. Beta notes must say "tested on Windows 11 ARM64; x64 via
emulation; other configurations may vary".

---

## 8. Prestaties en betrouwbaarheid

- Boot→desktop, app launch/close, widget persistence, autosave, atomic
  writes — packaged-verified.
- `perf_profile` capability scoring exists; PERFORMANCE_* docs show
  phased optimization work; **no published boot-time/memory benchmarks**.
- Long-session soak, memory-leak observation, repeated open/close
  endurance — **NOT TESTED** formally.
- Crash behavior: boot markers + corrupt-config fallback tested; no
  crash-reporter exists (worth noting for beta feedback loop).
- Background processes: whiteboard host is singleton kill-on-close;
  watchdog verified; zero orphans observed across all test runs.

**Recommendation:** before beta, capture simple metrics (boot ms, idle
RAM, per-app open/close ×20) on the test machine and publish them —
cheap, high-credibility.

---

## 9. Security en privacy

From Round 11.5 Part I + re-verification:

- DPAPI-protected: session tokens, admin session, API key, owner creds.
- Refresh-token rotation implemented; revocation handled; separate
  user/admin token types; authorization server-side only.
- No token/secret logging found; provisioning uses getpass; no default
  admin credential; `--add` required to extend.
- Updater: Ed25519-signed manifest + SHA-256 package verification +
  backup/rollback — solid design.
- Whiteboard IPC binds 127.0.0.1 only; payload caps present (2 MB).
- Local data confined to `%LOCALAPPDATA%\MarwanaOS`; installer never
  touches it.
- **Gaps for public beta:** no privacy policy document; no crash-report
  pipeline (good for privacy, but no diagnostics channel); AI features
  send prompts to Ollama-local or Gemini-cloud depending on provider —
  privacy posture per provider exists in code (`ai_providers/privacy.py`)
  but is undocumented for users; no security.txt / disclosure contact.

No CRITICAL/HIGH security defect found. The honest summary: solid
engineering, missing *public-facing* privacy documentation.

---

## 10. Installatie en updates

User journey check:
1. Download — zip + installer via CI artifacts; **no published release yet**.
2. Install — Inno script correct in design (Program Files/per-user,
   Start Menu, Apps&Features uninstall, never touches user data) —
   **but last built installer is beta.1; script version hardcoded beta.1**.
3. First run — boot sequence, owner provisioning, Connected optional.
4. Account — local owner works offline; Connected needs backend (§6).
5. Updates — signed manifest path exists; **published manifest is
   beta.2.1 only**; notification-fallback works without it; manual ZIP
   path documented.
6. Recovery — corrupt config → defaults (tested); updater rollback
   implemented with lock-retry.
7. Uninstall — folder delete + optional data delete documented; Inno
   uninstaller preserves user data by design.
8. Data safety — `%LOCALAPPDATA%` separation verified; atomic writes.

**RC11 as distribution base:** technically coherent (3 exes + merged
`_internal` + docs + SHA256SUMS) — but content-stale (§4/§5 findings)
and version-stale.

---

## 11. Testdekking

| Tier | Evidence |
|---|---|
| Unit/integration | 98 `test_*.py` suites; latest runs all green (66/66 connected, 9/9 distpath, 7/7 password, etc.) |
| GUI (dev source) | admin login 10/10, account GUI 19/19, password GUI 6/6, toast 6/6 |
| GUI (packaged RC11) | admin login 10/10, packaged smoke 29/0/0 (fresh/apps/widgets/lifecycle/failure/display_guard) |
| Whiteboard deep | G4.7.4: 19/19 Python + 31/31 browser + 13/13 real GUI incl. persistence-over-restart — **but this acceptance post-dates RC11** |
| Update pipeline | distpath validation 9/9; manifest verification code-reviewed; no live update executed (by rule) |
| NOT TESTED | long-session soak, multi-monitor, x64 physical, low-RAM, real Connected server load, upgrade path from beta.3/4 artifacts (artifacts not present to verify), crash reporting, accessibility |

Coverage is genuinely strong for a project this size — the gap is
*breadth of environment*, not depth of logic.

---

## 12. Documentatie

| Document | State |
|---|---|
| `INSTALL.md` (shipped) | Accurate structure but references `beta.1` zip name — stale |
| `RELEASE_NOTES.md` (shipped) | Says `1.0.0-beta.2.1`, Nov 2026 — **massively stale** vs feature set |
| `_internal/version.json` | `1.0.0-beta.2.1` — stale label for current feature set |
| `updater_manifest.json` | signed, beta.2.1 — needs republication for any new release |
| `installer/MarwanaOS.iss` | `AppVersion 1.0.0-beta.1` hardcoded — stale |
| `docs/GITHUB_PAGE.md` | unpublished concept; good release-notes template; no privacy policy |
| Internal docs | extensive and current (phase reports, audits) |
| User guide / known-issues list | **absent** |
| Privacy policy / support channel / feedback process | **absent** (GitHub Issues referenced but repo state unknown) |

For public beta, user-facing docs are the weakest area after Connected
reachability.

---

## 13. Beta versus Stable vergelijking

| Criterion | Public beta bar | 1.0 Stable bar | MarwanaOS today |
|---|---|---|---|
| Core workflows usable | yes | yes | ✅ desktop/apps/shell verified |
| Headline feature integrity | expected | required | ❌ RC11 whiteboard loses documents |
| Known limitations disclosed | required | — | ❌ release notes stale |
| User data protected | required | required | ✅ DPAPI, atomic writes, backup/rollback |
| Install/update/recovery reliable | "reliable enough" | required | ✅ design+tests; stale installer artifact |
| Feedback process | required | required | ⚠️ GitHub Issues referenced; no crash channel |
| No critical/high product defects | — | required | ❌ whiteboard persistence (RC11), Connected unreachable |
| Docs complete | partial OK | required | ❌ stale/missing user docs |
| Honest compat claims | required | required | ⚠️ single-device evidence |
| Maintainable process | — | required | ⚠️ 426 uncommitted files, no VCS baseline |

**Beta:** achievable after a *limited* repair set (§15).
**Stable:** not justified — multiple HIGH items + no VCS hygiene +
single-environment validation + Connected not production-ready.

---

## 14. Risicoregister

| # | Finding | Severity | Beta blocks? | Stable blocks? |
|---|---|---|---|---|
| R1 | **RC11 Whiteboard non-persistent** (PYZ-verified: no private_mode/storage_path/fixed-port/formula fixes) → all documents lost on restart | **HIGH** | **YES** (or explicit prominent known-issue + quick RC12) | YES |
| R2 | **Connected unreachable externally** — localhost default, no hosted backend/TLS/config UI | **HIGH** | YES unless gated/documented | YES |
| R3 | Source↔RC11 divergence beyond toast: math_studio v2, lesson_controller 2.8, perf_profile, whiteboard JS (Escape-restore) all post-build; 426 uncommitted files | **HIGH** (process) | YES for any *new* build claim; RC11 itself unaffected but stale | YES |
| R4 | Version/metadata drift: version.json, RELEASE_NOTES, INSTALL, .iss, updater_manifest all beta.1/2.1 | MEDIUM | YES (must fix before publish) | YES |
| R5 | Installer artifact stale (beta.1); script version hardcoded | MEDIUM | YES if installer offered; ZIP path unaffected | YES |
| R6 | Whiteboard dev test pages bundled & served on 127.0.0.1 | LOW | No | No |
| R7 | Tk/CTk `after` teardown stderr noise; toast TclError in RC11 binary | LOW | No (cosmetic) | No |
| R8 | No privacy policy / support channel / feedback template / crash reporting | MEDIUM | SHOULD fix (cheap docs) | YES |
| R9 | Compatibility claims rest on one ARM64 laptop; x64 untested physically | MEDIUM | No if honestly worded | YES for broad claims |
| R10 | No long-session soak / memory-leak / endurance testing | MEDIUM | Accept as beta risk if disclosed | YES |
| R11 | `http://` default base URL — plaintext if remote configured | MEDIUM | YES if Connected enabled | YES |
| R12 | AI features need external Ollama/Gemini — undocumented expectation | LOW | No if documented | No |
| R13 | No VCS baseline for shipped source (all changes uncommitted) | MEDIUM | No (process debt) | YES |
| R14 | marwanacraft + experimental subsystems ship enabled | INFO | No | Consider gating |

No CRITICAL findings. Three HIGH — all addressable without new feature
development.

---

## 15. Aanbevolen vervolgstappen

**Before public beta (limited repairs — mostly already done in source):**

1. **RC12 build** from current source — picks up: whiteboard persistence
   (private_mode/storage_path/preferred port/formula endpoint), toast
   guard, Math Studio v2, lesson-controller 2.8, whiteboard JS fixes.
   Then re-run: packaged smoke 29-check, whiteboard persistence-over-
   restart GUI check, admin GUI, toast suite. *(Est. effort: build +
   verification cycles, not development.)*
2. **Connected decision:** either (a) deploy backend with HTTPS + set
   `DEFAULT_BASE_URL`/config + republish signed manifest, or (b) gate
   Connected UI as "server required — not yet available" for beta.
   Option (b) is honest and cheap.
3. **Metadata pass:** bump `version.json` to the real beta version
   (e.g., `1.0.0-beta.3`), rewrite `RELEASE_NOTES.md` for the actual
   feature set, update `INSTALL.md` filenames, parameterize
   `MarwanaOS.iss` version, republish `updater_manifest.json`.
4. **Docs pack:** privacy note (what's stored locally, what AI sends
   where), known-issues list (whiteboard caveats until RC12 verified,
   Connected status, ARM64-tested wording), uninstall instructions,
   SHA-256 verification instructions, feedback channel.
5. **VCS hygiene:** commit the current tree (or at least tag the RC12
   source state) so the shipped artifact has a traceable baseline.
6. **Optional cheap wins:** exclude `whiteboard/app/test/` from the
   bundle; capture boot-time/RAM numbers on the test machine.

**Explicitly NOT required for beta:** native ARM64 build, x64 physical
test, crash reporter, formal UX study, Connected production hardening
(if gated).

**Before 1.0 Stable (the real gap):** all of the above PLUS hosted
Connected productionization, multi-environment hardware validation,
long-session soak, complete user documentation, and a committed
maintenance process.

---

## 16. Definitief releaseadvies

### **B — PUBLIC BETA NA BEPERKTE REPARATIES**

MarwanaOS is a credible public-beta candidate *after* the limited repair
set in §15 — principally an RC12 rebuild (the fixes already exist in
source), an honest Connected story, and truthful release metadata.

It is **not** ready for 1.0 Stable: headline-feature data integrity was
broken in the only verified artifact, Connected cannot serve external
users, user-facing documentation is stale, and validation rests on a
single device with an uncommitted source tree.

### Antwoorden op de expliciete vragen

1. **Klaar voor publieke beta?** Niet als RC11. Ja na RC12 + Connected-
   beslissing + metadata/docs pass.
2. **Klaar voor 1.0 Stable?** Nee —; structureel(productvolwassenheid ~3.4/5, geen VCS-baseline, single-device-validatie, Connected niet extern).
3. **Meest volwassen:** desktop-shell, vensterbeheer, accounts/local auth, updater-pipeline, security-postuur, testdiscipline.
4. **Loopt achter:** user-facing docs, Connected externe readiness, whiteboard-persistentie (in RC11), Math Studio/Lesson Controller (mid-refactor WIP), prestatie-benchmarks.
5. **Moet experimental blijven:** lesson-controller recommendations, Math Studio v2 blokken, marwanacraft, MARWANA AI cloud-path, Connected (tot backend-hosting).
6. **Noodzakelijke werkzaamheden:** §15 steps 1–5.
7. **Risico externe gebruikers:** MATIG — installer/first-run/data safety are solid; main risks are whiteboard data loss (fixed in source), dead Connected features (if advertised), and unknown-hardware rough edges typical of beta.
8. **Verstandigste releasevorm:** **public beta** (niet stable) — de productdiepte rechtvaardigt externe feedback nu, mits de kerndata-integriteit (whiteboard) in deقه artifact zit.

### Realistische restinspanning (geen deadlines)

- RC12 build + volledige packaged/browser-herrun van de gewijzigde subsystemen: **één focussed verificatiecyclus**.
- Connected gating of backend-hosting: **klein (gating) tot middel (hosting)**.
- Metadata + docs pack: **klein**.
- VCS commit/tag: **klein**.
- 1.0 Stable distance: Sawel dat plus productierijpe Connected, multi-device testing, soak tests en volledige docs — denk in marketplaces, niet in rondes.

---

*Audit uitgevoerd zonder enigerlei wijziging aan code, builds, RC10/RC11,
`dist/`, of publicatiekanalen. Alle WIP (inclusief door de gebruiker
bezigde whiteboard/math-studio/lesson-controller werk) is onaangeroerd
gebleven.*

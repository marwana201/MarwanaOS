# WP-1.0-REMAINING-01 — Final Scope & WIP Reconciliation Report

**Status:** AUDIT COMPLETE — geen code gewijzigd, geen commits.
**HEAD:** `3194e54` · **Git-status:** ~308 rules (gewijzigd + untracked) · **version.json:** `1.0.0-preview.1`.

---

## 1. Afgeronde integraties (bewezen HEAD-basis)

| WP | Commits | Status |
|---|---|---|
| WP-RLS-01 Release Management + Owner Console | `38f8143`→`c1c9ba8` (4) | CLOSED WITH LIMITATIONS — 412 tests groen |
| WP-STARTUP-01 Startup/Core | `fffe09d`→`4f4da34` (4) | CLOSED WITH LIMITATIONS — crafted blobs, regressies gedocumenteerd |
| WP-MARWANAI-01 MarwanAI Reimagined | `8a33640`→`75587bc` (5) | CLOSED WITH LIMITATIONS — WebView2-default, `marwana_ai.py` verwijderd, 190+ tests |
| WP-WHITEBOARD-01 Whiteboard | `ba310d6`→`2ca18de` (5) | CLOSED WITH LIMITATIONS — GeoGebra/Share uitgesloten, 80+ tests |
| WP-MATH-01 Math Studio + Generator | `28bdc67`→`f1d6b42` (4) | CLOSED WITH LIMITATIONS — ~700 tests, 2 defecten gefixt |
| WP-CONNECTED-01 Connected Core | `abd0d18`→`201c69e` (4) | CLOSED WITH LIMITATIONS — Share overgedragen |
| WP-SHARE-01 Share + viewer | `fde4895`→`ed7cd83` (6) | CLOSED WITH LIMITATIONS — publish/idempotency/viewer, 62 tests |
| WP-SHARE-02 Conceptmap-renderer | `3d9c236`→`42b014f` (2) | CLOSED WITH LIMITATIONS — GeoGebra deferred |
| WP-SHARE-03 Snapshot-parity | `6038d40`→`3194e54` (2) | CLOSED — 9 contract-tests |

**Onomkeerbare Closing:** Connected, Share-kern, MarwanAI, Whiteboard-core, Math Studio, Release-engine — niet heropenen.

## 2. Resterende 1.0.0-onderdelen (scope-tabel)

| Onderdeel | Scope-besluit | Resterend werk | Categorie |
|---|---|---|---|
| **i18n-residuals** | IN (NL/EN) | `locales/{en,nl}.json` (+40/-40 hunks elk): marwanai-rename-rest, `whiteboard.geo.*`, `tw.*`, settings, les-strings | **A — WP-I18N-02** |
| **Display Guard** | IN (Q5, eigen WP) | `core/display_guard/{runtime.py(new),config_api,detector,models,recovery_manager,snapshot,watcher}`, `apps/display_guard.py`, `tools/test_display_guard_{fase2-4,lifecycle}.py` | **A — WP-DISPLAY-GUARD-01** |
| **Vloeiendheid F-01/F-20** | IN, KLEIN (Q6) | Boot-pacing/acrylic/first-paint grotendeels DONE in WP-STARTUP-01; residual = menu_skin adopters + `_ttag`-interactie | **A — klein, WP-FLOW-01 of rider** |
| **GeoGebra** | CONDITIONAL (Q4) | WP-05x NIET groen (licentie + multi-monitor open) → deferred | **B — owner-besluit** |
| **Presentation/Classroom** | impliciet IN via Connected/Desktop | `core/presentation_mode.py`(new), `lesson_controller/state.py`, `notification_service`-residual, `apps/classroom_{mode,timer}.py`, `core/desktop_layout` classroom-hunks, `ui/desktop{,_widgets}` lesson/presentation-hunks, `core/volume.py`+quick_settings-volume, `windows_desktops.py`(new) | **A — WP-PRESENTATION-01** |
| **Lifecycle/install_history** | startup-residual | `core/app_lifecycle.py`, `core/install_history.py`(new), `main.py`-hunks, `tools/test_install_history.py` | **A — WP-LIFECYCLE-01 of startup-rider** |
| **MarwanAI/registry-residual** |-afgerond maar restanten | `core/app_registry.py` (GeoGebra-entry + MarwanAI-rest), `core/nav_groups.py` (MarwanAI), `apps/marwana_chat.py`, `apps/marwanai_web/host.py`, `ui/beta_gate.py` | **A — kleine rider-WP** |
| **Whiteboard storage/asset-WIP** | Whiteboard IN, maar deze substream niet_named | `persistence.js` IndexedDB(+214), `images.js`, `contextmenu.js`, `backgrounds.js`, `conceptmap/model.js`(+6), quickdraw `shapes.js`/`index.js`, `main.js`-residual(geo+IndexedDB+asset), `package.json`, `archive-compat`/`conceptmap-test`/`storage-indexeddb` tests | **A — WP-WHITEBOARD-02 (storage/asset)** |
| **AI Math Animations WP-12** | IN (Q7, 2D) | **Actief user-WIP**: `math_animation_{designs,engine,gen}` `@user`-tween + `animationRuntime.js` + `animationPreviewApp.js` + tests — in-flight, niet_UIDC | **A — WP-MATH-ANIM-12 (loopt)** |
| **Startup/core residual** | grotendeels DONE | `main.py` tutorial/app_lifecycle/install_history-hunks, `ui/desktop.py` +246 (presentation/lesson/focus/_ttag/workspace), `desktop_widgets` +383, `window_overview` +94, `quick_settings` +126 | verweven met hierboven — per-hunk Crafted bij owning-WP |
| **Tutorials** | **DEFER (Q3)** | `core/tutorials/`, `ui/tutorials/`, `test_tutorial_*` (7), `_ttag`-hunks in ~15 files, `apps/settings.py` tutorial-hunks, `main.py` tutorial-hunks | **C — post-1.0.0, WIP behouden** |
| **MarwanCraft update-mode** | DEFER | `apps/marwanacraft/game.py`, `docs/WP_MARWANACRAFT_UPDATE_MODE_*`, `tools/test_marwanacraft.py` | **C — post-1.0.0** |
| **GeoGebra-development** | deferred | `geogebra/`, `apps/geogebra_{studio,window}.py`, `whiteboard geogebra.js`+tests, `MarwanaOS-Geogebra.spec`, `test_geogebra_studio.py`, geo-hunks in `whiteboard_window.py`/`main.js`/`app_registry` | **B/C — WIP behouden** |
| **Junk/experiments** | niet-scope | `experiments/`, `spikes/`, `dist_preview/`, `*_log`, `*.db-shm/wal`, `_selftest_*`, `math_studio_documents.json`, `"X core.config"`, `nul`, `tools/_*` artifacts, docs/phase_v shots | **E — opruim-WP (niet blocker)** |

## 3. WIP-audit per categorie

### A. Verplicht voor 1.0.0 (open)
1. **WP-I18N-02** — locale-residuals (marwanai/geo/tw/settings/les). Klein, crafted-JSON.
2. **WP-DISPLAY-GUARD-01** — eigen stabiliteits/lifecycle-WP per Q5; test-set bestaat.
3. **WP-PRESENTATION-01** — presentation_mode + classroom + lesson-floor-combinatie + volume + windows_desktops (indien in desktop-scope).
4. **WP-WHITEBOARD-02** — IndexedDB-persistence + asset-archief + main.js-residual (afscheiden van geo-hunks).
5. **WP-MATH-ANIM-12** — @user-param-tween (user-WIP, nearly done).
6. **Lifecycle-rider** — app_lifecycle/install_history/volume/windows_desktops classification.
7. **Registry/i18n/misc-rider** — app_registry geo-entry, nav_groups, marwana_chat, beta_gate, i18n-only app-hunks.
8. **F-01/F-20 rider** — restanten van vloeiendheid (menu_skin-adopties die missing zijn).

### B. Voorwaardelijk
- **GeoGebra (WP-05x):** license + multi-monitor open → **niet voor 1.0.0** tenzij owner expliciet licentie accepteert. WIP volledig behouden.

### C. Post-1.0.0 (bewust)
- Tutorials (Q3), MarwanCraft update-mode, 3D-animaties (Q7), alle experimenten/junk.

### D. Geaccepteerde beperkingen
- 10 unmanaged Tk-regressies (Q8), math_html SVG-duplicatie (Q9), R3/R4/R10-R11 MarwanAI-gaps, i18n-consumer-wiring-skips.

### E. Overbodig
- Logs/db-junk/temp-artifacts — opruimen in aparte cleanup-WP (optioneel).

## 4. Afhankelijkheden & volgorde

```text
WP-I18N-02 ──Independent──┐
WP-DISPLAY-GUARD-01 ──────┤
WP-MATH-ANIM-12 (loopt) ──┤── parallel Mogelijk ──┐
WP-WHITEBOARD-02 ─────────┤                        ├─→ WP-REL-02 prep
WP-PRESENTATION-01 ───────┘                        │
WP-LIFECYCLE/REGISTRY-rider ───────────────────────┘
GeoGebra: BLOKKERT tot WP-05x-groen (license+monitor) — niet in kritieke pad
```

- **WP-I18N-02** moet ná WP-PRESENTATION-01/WP-WHITEBOARD-02 (die nieuwe sleutels toevoegen) — of als laatste rider.
- **WP-REL-02** pas als A-items closed of expliciet als limitation geaccepteerd.

## 5. Test- & kwaliteitsstatus

- **Bewezen groen:** ~1.200+ tests over alle WP's (release 412, math ~700, connected 42+20, share 42+20+16, startup 35).
- **Gedeeltelijk:** JS-browser-suites (share/whiteboard) — headless-deels gedekt, browser-runner handmatig.
- **Onbewezen:** volledige `run_tests.py`-suite (bekende hangs: `test_4d9_storage_safety`, 1_CONNECTED_-timing), installer end-to-end, live share-roundtrip, multi-monitor, echte cloud-generatie.
- **Flaky:** 1 TclError-rerun (menu_skin), autosave-timing races (opgelost in WP-MATH-01).

## 6. Definitie "klaar voor WP-REL-02"

1. Alle **A-items** closed of als limitation gedocumenteerd.
2. `version.json` = `1.0.0-preview.1` → stabiel `1.0.0`-besluit door owner.
3. Installer-build gevalideerd (R6-CI-gate bestaat; echte build niet gedraaid).
4. `run_tests.py` zonder hangs/regressies buiten gedocumenteerde WIP.
5. Owner-review van deze reconciliatie + scope-lock confirmation.

## 7. Concrete vervolg-WP-prompts (aanbevolen volgorde)

1. **WP-I18N-02** — NL/EN-residuals (klein, crafted).
2. **WP-DISPLAY-GUARD-01** — stabiliteit/lifecycle-validatie.
3. **WP-WHITEBOARD-02** — IndexedDB/asset-storage + main.js-residual (geo uitgesloten).
4. **WP-PRESENTATION-01** — presentation/classroom/volume/windows_desktops.
5. **WP-MATH-ANIM-12** — @user-tween afronden (user-WIP).
6. **WP-LIFECYCLE-01** — app_lifecycle/install_history/volume.
7. **WP-CLEANUP-01** (optioneel) — junk/logs/temp-artifacts.
8. **WP-REL-02** — stabiele 1.0.0-releasevoorbereiding (owner-gate).

**GeoGebra:** geen WP starten; owner-besluit over licentie vereist.

**Stop na audit — awaiting owner review.**

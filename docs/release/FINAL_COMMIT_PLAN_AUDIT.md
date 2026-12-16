# WP-RELEASE-1.0.0-FINAL-COMMIT-PLAN-AUDIT — Eindrapport

Datum: 2026-12-16 · Status: **read-only audit** — niets gestaged, commits,
pushes, tags of deploys uitgevoerd.
Bronnen: `OWNER_PREPARATION_REPORT.md`, `FINAL_CLEANUP_REPORT.md`,
`GITHUB_AUTH_AND_FINAL_PRECHECK_REPORT.md`, live `git status` van beide
repos.

---

## 1. MarwanaOS — feat inventory

Huidige stand: **123 modified + ~151 untracked** (na .gitignore-schoonmaak;
was 377 paden). Geen deletions (`D`) in de status — geen risico op
per ongeluk verwijderen van tracks.

### GEGEVENSGROEPEN (voorstel voor commit-splitsing)

**C1 — Release Center & release-infrastructuur** (logisch samenhangend)
- Modified: `core/release_authorization.py`, `core/release_candidate.py`,
  `core/release_credentials.py`, `core/release_execution.py`,
  `core/release_manager_service.py`, `core/release_publication_client.py`,
  `core/artifact_validator.py`, `ui/release_manager_window.py`,
  `ui/owner_console.py`, `tools/build_release.ps1`,
  `tools/build_installer.ps1`, `tools/test_release_{candidate,cli,config,
  orchestrator,r5,r6,artifact_validator}.py`, `.github/workflows/release.yml`
- Nieuw: `core/release_pipeline.py`, `core/release_live_client.py`,
  `core/release_git_remote.py`, `core/website_deploy.py`,
  `tools/test_release_{pipeline,live_client,status_gate}.py`,
  `release-config.json`, `docs/release/{OWNER_CONSOLE_RELEASE_CENTER,
  RELEASE_CENTER_LIVE_READINESS,WP_RELEASE_1_0_0_FINAL_READINESS,
  OWNER_PREPARATION_REPORT,GITHUB_AUTH_AND_FINAL_PRECHECK_REPORT,
  FINAL_CLEANUP_REPORT,FINAL_COMMIT_PLAN_AUDIT}.md`
- Release-meta: `version.json`, `CHANGELOG.md`, `RELEASE_NOTES.md`,
  `RELEASE_NOTES_NL.md`, `broadcasts.json` (`[]`), `.gitignore`

**C2 — App-status, beta-gate & Settings**
- `core/app_status.py` (nieuw), `ui/beta_gate.py`, `apps/settings.py`,
  `locales/{en,nl}.json`, `tools/test_release_status_gate.py`

**C3 — Owner Console / auth / permissions**
- `core/release_authorization.py` (PUBLISH_RELEASE),
  `ui/owner_console.py`, `core/owner_auth.py`-*gewijzigd?* — check:
  `core/owner_auth.py` staat NIET in modified → ongewijzigd.
  `ui/owner_notifications.py` → bij C9.

**C4 — Connected backend** (in-ontwikkeling app, maar code is product)
- `core/connected/{admin_accounts,admin_auth,auth,chat,collab,directory,
  invitations,notifications,profile,share,workspaces}.py` (11 files),
  `test/test_connected_notif_sse.py`, `docs/WP_CONNECTED_01_INTEGRATION_REPORT.md`

**C5 — Whiteboard 3.0** (stabiel)
- `whiteboard/app/**` (21 modified: conceptmap, contextmenu, history,
  i18n-nl, library, main, math/*, selection, styles, tests),
  `whiteboard/quickdraw/packages/core/src/editor.js`,
  `MarwanaOS-Whiteboard.spec`, `MarwanaOS.spec`,
  `apps/whiteboard.py`, `apps/whiteboard_window.py`
- Nieuw (WP-06 — expliciet behouden): `whiteboard/app/animation-embed.html`,
  `whiteboard/app/src/math/animationEmbedApp.js`,
  `whiteboard/app/test/{conceptmap-repro.html,conceptmap-repro.js,
  modcheck.html,touch-universal-test.js,touch-universal.html}`,
  `whiteboard/app/src/math/animationPreviewApp.js` (fetcher-fix +
  fitBounds/refit — modified), `tools/animation_construct_pixels_qa.py`
  (QA-script), `tools/qa_artifacts/animation_preview*/` + `construct_pixels/`
  (screenshots), `tools/animation_preview_qa.py`,
  `docs/WP_WHITEBOARD_*.md`, `docs/WP_WHITEBOARD_TOUCH_UNIVERSAL_SELECTION_01.md`

**C6 — Math/animation engine + MarwanAI**
- `core/math_animation{,_designs,_gen}.py`, `core/animation_library.py`,
  `core/math_lesson.py`, `apps/marwanai_web/{accept_driver,chat_engine,
  foundation_selftest.json,host}.py`, `tools/{marwanai_owner_preview,
  animation_preview_qa,test_math_animation_designs,test_animation_library_24d,
  test_math_lesson_24a,test_math_lesson_24c,test_ai_*}.py`,
  `tools/run_ai_tests.py`, `tools/ai_test_manifest.json`,
  `docs/marwanai/**` (18 bestands: ANIMATION_23C–24E, MARWANAI_1_0_0/
  STABLE_02/STABLE_RELEASE_READINESS, USER_GUIDE_EN/NL),
  `docs/WP_MARWANAI_01_INTEGRATION_REPORT.md`

**C7 — Overige stabiele apps & fixes**
- `apps/{calculator,calendar,file_manager,lesson_assistant,math_toolbox,
  notes}.py`, `main.py`, `core/{app_registry,auto_update,backup,config,
  desktop_layout,lesson_workflow}.py`, `updater/orchestrator.py`,
  `core/broadcast_{service,sync}.py`, `core/broadcast_keys.py` (nieuw),
  `apps/marwanacraft/game.py` (Update Mode), `tools/test_marwanacraft.py`,
  `tools/test_update_game_mode.py`, `docs/WP_MARWANACRAFT_UPDATE_MODE_0{1,2}.md`

**C8 — Tutorials-systeem** (nieuw productgedeelte)
- `core/tutorials/` (10 .py), `ui/tutorials/`,
  `tools/test_tutorial_*.py` (12 bestanden), `tests/test_tutorial_*.py` is
  niet aanwezig — tools-tests dekken het.

**C9 — UI/UX &/i18n & diversen**
- `ui/{command_palette,desktop,glass,start_menu}.py`, `ui/owner_notifications.py`,
  `locales/{en,nl}.json` (gedeeld met C2 — één commitvolgorde bepalen),
  `apps/settings.py`

**C10 — Tests & testinfra**
- `tests/{test_i18n05_quality_cancel,test_m66_fase3,test_m66_fase4}.py`,
  `tests/ai/{evaluation/cases.py,latest_results.json}`,
  `tests/quality_pipeline/*` (4 modified), `test/test_{connected_notif_sse,
  geogebra_studio}.py`, resterende `tools/test_*.py` (dialog/consistency/
  file_manager/first_run/fullscreen/icon/escape/data_root/install-versie)

**C11 — Documentatie**
- `docs/**/*.md` (44 untracked .md): WP_*, UNIFIED_EXPERIENCE_*,
  I18N_COMMIT_01, MASTER_*, localization/roadmap/testing .md's
- Modified docs: `docs/MASTER_ROADMAP_STATUS.md`,
  `docs/PERFORMANCE_PHASE_3_5_FINAL.md`, `docs/phase_v/shots/*.png` (16
  regenerated screenshots — tracked, binary diff, acceptabel)

**C12 — Build/installer assets (VERPLICHT — installer-afhankelijkheid)**
- `assets/icons/{marwanaos.ico,marwanaos_512.png}` (SetupIconFile),
  `installer/assets/{wizard_image,wizard_small_image}.bmp`
  (WizardImageFile) — **beide untracked maar vereist door .iss**;
  zonder commit kan CI/verse clone de installer niet bouwen.
- `installer/MarwanaOS{,-arm64}.iss` (modified — versie-template)

### Explicit UITGESLOTEN (niet committen)

| Pad | Reden |
|---|---|
| `installer/archive/` (**207 MB**, 3 beta-exe's) | build-artifact archief; niet genegeerd door .gitignore → **voeg `installer/archive/` toe** |
| `experiments/` (571 files, quickdraw-prototype) | experimenteel; owner's keuze — adviseer gitignore of apart repo |
| `spikes/` | idem |
| `tools/qa_artifacts/*.log` (10 logs) | loggeroutput; **behoud** png/json/scripts (WP-06) |
| `tools/{_*,g26_*,tb8*,ambient_*,aurora_capture,taskbar_8_0_proto,
  proto_formula_pdf.html,soak_*,mixed_soak,verify_motion_gui,
  accept_24b_final,math_lesson_24a_gui}.py` | ad-hoc probes — dev tooling, optioneel (zie §4) |
| `tools/{mwai_anim_e2e_result,r4g_e2e_result,r4g_selftest_local{,2},
  r4g_stability_result}.json` | regeneratable test-output |
| `docs/{_compass_*.png,_craft_shots,installer_shots,installer_shots2,
  installer_shots3,preview,ux_audit_1_0,localization}` | screenshots/werkbestanden (~60 MB); `.md`-rapporten in deze dirs WEL meenemen |
| `__pycache__/` overal | al genegeerd |

### Bevindingen requiring correction

1. **`installer/archive/` (207 MB) staat niet in .gitignore** — bij
   `git add installer/` of grove staging sluipt het erin. Fix:
   `.gitignore` += `installer/archive/` (archief is local-only).
2. **`assets/icons/` + `installer/assets/` zijn vereist maar untracked**
   — zonder expliciete staging falen verse installer-builds. Moeten in
   C12.
3. **`tools/qa_artifacts/` is gemengd**: 57 png + 2 json (WP-06-behoud)
   vs 10 .log (uitsluiten). Faseer: `git add tools/qa_artifacts/` daarna
   `git reset tools/qa_artifacts/*.log` of alleen subdirs.
4. **`docs/localization/` = 38 MB screenshots** — classificatie:
   optioneel/niet:nooit voor release (ruis); `.md` erin wel.
5. **`docs/ux_audit_1_0/` = 269 files** — zelfde: rapporten-.md meenemen,
   screenshots optioneel.
6. **Geen secrets gevonden** in untracked set (scan op
   ghp_/github_pat_/PRIVATE KEY/api_key/password/secret/token:
   alleen code-verwijzingen, geen literals).
7. **`apps/marwanai_web/foundation_selftest.json`** — selftest-fixture,
   geen user-data → C6.
8. **Geen deletions** in status → geen accidental removal.

### Volledigheidcheck 1.0.0-functionaliteit

Alle WP-01 t/m WP-08 deliverables uit vorige trajecten zijn in de
inventaris terug te vinden: app_status/beta_gate (C2), updater+
MarwanaCraft Update Mode (C7), website (aparte repo), release notes/
changelog/version (C1), Release Center (C1+C3), tests (C10), docs (C11).
MarwanAI = beta-app → C6 correct (geen stable-claim).

---

## 2. U6B-exclusies & WP-06

- **U6B G1–G9 commits bestaan al** in history (`7cbe0e5`…`962ffc4` + docs).
  De exclusion gold voor die commits; die zijn histórico correct.
  Voor de NIEUWE commits geldt: AI Math Animations-paden
  (`core/math_animation*`, `core/animation_library.py`,
  `apps/marwanai_web/*`, `docs/marwanai/**`) gaan in **eigen 그룹en
  (C6)** — niet vermengd met release-infra of UE-gerelateerde commits.
  GeoGebra: `test/test_geogebra_studio.py` +
  `tools/test_geogebra_release_packaging.py` → C10 (release-packaging
  test, niet experimental).
- **WP-06 expliciet behouden**: `animationPreviewApp.js`-wizigingen
  (fetcher-fix, fitBounds/refit), `animationEmbedApp.js` +
  `animation-embed.html` (nieuw), `tools/animation_construct_pixels_qa.py`,
  `tools/qa_artifacts/{animation_preview*,construct_pixels}/`,
  `tools/animation_preview_qa.py`, bijbehorende whiteboard-tests.
  → alles in **C5**.

---

## 3. Website-repo — 17 paden

| Pad | Classificatie |
|---|---|
| `community.html`, `download.html`, `getting-started.html`, `index.html`, `product.html` | root/EN-content — 1.0.0 updates ✅ |
| `en/{community,download,getting-started,index,product}.html` | EN-spiegel — consistent ✅ |
| `nl/{community,download,getting-started,index,product}.html` | NL-spiegel — consistent ✅ |
| `styles.css` | `status-stable` class ✅ |
| `.gitignore` | `docs/website/screenshots/` exclusion ✅ |

Verificaties:
- **NL/EN consistentie**: identieke bestandssets per locale;
  `softwareVersion: "1.0.0"` in JSON-LD op alle drie de homepage's;
  status-pills `beta→stable` consistent.
- **Versie-informatie**: `1.0.0` overal; resterende "beta"-mentions
  zijn historisch/legitiem (updater-historie, echte beta-apps).
- **Downloadlinks**: wijzen naar `v1.0.0`-tag + GitHub Releases —
  correct forward-reference (release publiceert ze).
- **SEO/sitemap/hreflang**: `sitemap.xml` heeft geen versie-referenties
  → geen wijziging nodig; `hreflang` op `nl/`+`en/` intact;
  root `index.html` had al 0 hreflang in HEAD (pre-existing, geen
  regressie — root is EN-canonical).
- **Share-proxy**: `functions/` is tracked op main + in HEAD na merges;
  **niet gewijzigd** in de 17 → deploy-commit raakt hem niet;
  inert zonder Pages-env's.
- **Uitgesloten**: 54 ongetrackte `docs/website/*.md` (niet in
  `git add -u`-scope), `docs/website/screenshots/` (gitignore),
  geen screenshots/test-artifacts in de 17.

Deploy-mechanisme: `git add -u` + optionele `include_paths` →
depot-commit bevat exact deze 17 bestanden.

---

## 4. Resterende owner-beslissingen (klein)

1. `experiments/` + `spikes/` (±570 files): committen of definitief
   negeren? Advies: negeren + gitignore-regel.
2. Ad-hoc probes (`tools/tb8*`, `ambient_*`, `g26_*`, `taskbar_8_0_proto`,
   `soak_*`, `proto_formula_pdf.html`): meenemen als "dev tooling" of
   negeren? Advies: negeren — regenerable, geen productcode.
3. `docs/` screenshot-mappen (±60 MB): meenemen of niet? Advies:
   `.md`-rapporten wel, png-mappen optioneel (docs/phase_v/shots is al
   tracked precedent).
4. `tools/qa_artifacts/*.log` (10 stuks): uitsluiten — recommended.

## 5. Exacte owner-goedkeuring vereist

```
GOEDKEURING VOOR SELECTIEVE COMMITS — MarwanaOS repo:
  C1 release-infra + C2 app-status + C3 owner-console +
  C4 connected + C5 whiteboard (+WP-06) + C6 math-ai +
  C7 app-fixes + C8 tutorials + C9 ui/i18n + C10 tests +
  C11 docs(.md) + C12 build-assets
  UITGESLOTEN: installer/archive, experiments, spikes,
  qa_artifacts/*.log, docs-screenshot-mappen (option),
  ad-hoc probes (option), test-output JSON's

GOEDKEURING VOOR WEBSITE:
  git add -u (17 bestanden) + .gitignore → preview/next-01
``n```

## 6. Resterende risico's

- **Geen secrets** gevonden; signing key staat buiten repo ✅
- **`git add -u`-deploy is veilig** maar vereist dat owner geen
  "vergeten" nieuwe website-bestanden heeft — de 54 docs zijn bewust
  outside scope.
- **32Ahead commits MarwanaOS**: push is FF, maar groot — review van
  `git log origin/main..HEAD` is owner's .
- **`functions/` Share-proxy**: op main aanwezig (inert); geen actie.
- **`.gitignore`-toevoeging `installer/archive/`** is de enige
  code-wijziging die de audit adviseert — 1 regel, veilig.

## Conclusie

Het plan is substantieel compleet maar vereiste expliciete
uitsluitingen en de `installer/archive/`-gitignore-regel. Met de
correcties in §1 is de staging deterministisch en controleerbaar.

**READY FOR OWNER COMMIT APPROVAL**

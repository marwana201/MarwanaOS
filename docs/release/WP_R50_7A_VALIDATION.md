# WP-R50-7A — Whiteboard Harness Remediation & Release Manager Owner-Gate Validation

**Date:** 2026-12-04 · **Type:** strictly bounded validation round (no new features)
**Verdict: VALIDATION PASS**

Vervolg op WP-R50-6 (`OWNER SCOPE RATIFIED — REMAINING VALIDATION REQUIRED`;
scopebaseline `docs/release/V1_SCOPE.md`, decisions D1–D8 + X1–X4).
Geen release, freeze, publicatie of destructieve Git-operatie.
**Geen productcode gewijzigd.** Alle/bevindingen freshly uitgevoerd op de
Galaxy Book4 Edge (ARM64).

> Let op: een eerdere conceptherinnering van dit rapport deed de
> snap-scene-afwijking ten onrechte "niet reproduceerbaar". Deze
> definitieve versie vervangt die analyse door de werkelijke,
> deterministisch bewezen harness-root-cause (zie §3).

---

## 1. Git-status

- Vóór: ~460 porcelain entries (dé lopende parallelle WIP) · Ná: 466.
- toename = dit rapport + twee harness-correcties (§6) + doorlopende
  gebruiker-WIP; **geen** productcode, config, locale of scope-wijzigingen.
- Geen commits, pushes, merges, tags, releases of publicaties.
- Geen wijzigingen aan de geratificeerde owner-scopebesluiten D1–D8/X1–X4.

## 2. math-geom — HARNESS-FIX (API-drift), geen productdefect

- WP-R50-6 baseline: 25 passed / 1 failed — `TypeError` op `test.js:151`.
- Root cause: de test las `page.extensions.math.objects` direct. Voor
  QD-only pagina's is `extensions.math` undefined ⇒ TypeError. De
  productcontract is `mathObjects(page)` (gebruikt door de rest van de
  suite en door de productcode).
- Fix (alleen harness): `math-geom-test.js:151` →
  `mathObjects(page).map(...)`. Geen assertions verwijderd of verzwakt;
  de drag-intentie (object-ID's voor/na parametrische drag) is identiek.
- Hering.run: **59 passed / 0 failed** (suite groeide 26→59 tests door
  parallelle G0-D6.x tangent-WIP; alle 59 groen).

## 3. snap-scene — HARNESS-FIX (deterministische off-by-one), geen productdefect

- WP-R50-6 baseline: 51 passed / 1 failed —
  `qd: Alt-drag dupliceert (aantal): n=3 vs 1+1`.
- Reproductie: **deterministisch** (3/3 runs identiek, n=3).
- Root cause (code-inspectie `editor.js` + test): de Alt-drag zelf is
  correct — `_beginTranslate` roept `duplicateSelection(0)` exact één
  keer aan (`editor.js:1219-1226`); er is geen tweede duplicatie-route.
  De test telde de baseline `n0` **vóór** `store.put(rec)`: de pagina
  bevatte al 1 shape ⇒ na put 2 shapes, na Alt-drag 3 shapes, terwijl de
  assert `=== n0+1` (=2) een duplicaat te weinig verwachtte. Product
  werkte exact volgens contract (originée + exact 1 kopie).
- Fix (alleen harness): `const n0` verplaatst naar ná `store.put(rec)`
  (`snap-scene-test.js`, nu ~regel 370). Assert zelf ongewijzigd.
- Hering.run: **52 passed / 0 failed** (suite groeide 51→52 tests).
- Geen productcode-, geometry- of snapping-wijziging; geen
  timing-workarounds.

## 4. Release Manager owner-gate hardening — GEVERIFIEERD

### Code-inspectie (`core/release_manager_service.py`)

- `_require_owner()` (fail-closed, l.135-152): alleen live, unab,
  niet-gerevoceerde owner-session via `owner_auth_service.verify_session`
  óf een expliciet geïnjecteerde `owner_authorizer`. **Geen** admin-,
  user- of Connected-fallback.
- **Alle 20 publieke entrypoints** gated: 14× direct `_require_owner()`,
  6× via `require(permission)`/`authorize()` die zelf `_require_owner()`
  aanroepen. Interne helpers (`_workspace_of`, `_latest_plan`) zijn
  private en uitsluitend callable na een gated public call.
- `owner_authorizer` heeft **geen** productiekalers: alleen
  service-definitie, UI-parameterdoorvoer (`ui/release_manager_window.py`)
  en tests.
- Sessieverificatie gebeurt per call (token opgeslagen, nooit een
  gecachte autorisatie) ⇒ logout/expiry/revocation direct fail-closed.

### CLI (`tools/release_manager.py`)

- `_owner_token()`: `owner_auth_service.authenticate(handle, secret)`
  → session-token → service her-verifieert elke call. Geen bypass-route.
- Credentials: `--owner-handle` + `MARWANAOS_OWNER_PASSPHRASE` of
  `getpass` prompt; prompt alleen als **stdin én stdout** TTY
  (Windows NUL/DEVNULL-val correct afgedekt) ⇒ geen oneindige
  non-interactieve prompt.
- Geen credential/token/passphrase in logs of foutmeldingen.

### Bereikbaarheid & lifecycle

- RM **niet** in App Registry, geen Start Menu-entry (comment + code in
  `core/app_registry.py:64-67`); alleen via Owner Console "releases"-tab.
- Owner Console zelf toont bij ontbrekende/ongeldige sessie alleen de
  auth-gate; denied RM-weergave bevat géén workflows/data
  (`_load_workflows` overgeslagen, `rm.owner.denied`).
- `_cleanup()` idempotent; `<Destroy>`-bindingen op beide destructie-
  paden (toplevel én embedded host); `_closed` gate't `_post`/`_deliver`/
  `_bg_done`/`_set_status` ⇒ geen post-destroy callbacks of UI-queue-
  restanten; EventBus-sink verwijderd.

## 5. Volledige testmatrix (deze ronde, fresh)

### Whiteboard JS-harnesses — pywebview 6.2 + hidden WebView2, localhost:8138

24/24 suites groen, **0 failures, 1600 assertions**:

| Suite | Passed | Failed | |
|---|---|---|---|
| archive | 33 | 0 | |
| archive-compat | 46 | 0 | |
| formula | 32 | 0 | |
| geo-construct | 474 | 0 | retry 300s (zware suite) |
| geo-deps | 128 | 0 | summary `DONE x/y`-formaat |
| history-keys | 31 | 0 | |
| history-mixed | 40 | 0 | |
| history-mixed-ops | 37 | 0 | |
| history-unified | 56 | 0 | |
| lesson-ipc | 46 | 0 | |
| math-func | 46 | 0 | |
| math-geom | 59 | 0 | was 25/1 → harness-fix |
| math-integration | 35 | 0 | |
| math-measure | 44 | 0 | |
| math-snap | 39 | 0 | |
| runs-model | 47 | 0 | |
| select-unified | 85 | 0 | retry 300s |
| selection-keys | 38 | 0 | |
| snap-always | 28 | 0 | |
| snap-qd | 105 | 0 | |
| snap-scene | 52 | 0 | was 51/1 → harness-fix |
| storage-bq2 | 31 | 0 | |
| ux-b | 32 | 0 | |
| ux-c | 36 | 0 | |

Timeouts in de 90s-batch bleken runtime-limieten (zware suites +
orphan-webview-venstermanagement na kill), **geen** failures; alle vier
met 300s-deadline herhaald ⇒ groen. `geo-deps` gebruikt summary-formaat
`DONE 128/128` (poll-keyword-dekking uitgebreid; 128/128 verified).

### Release Management — Python unittest-suites

| Suite | Resultaat |
|---|---|
| test_release_owner_console | **19/19 OK** |
| test_release_r6 | 58 OK |
| test_release_r5 | 37 OK |
| test_release_approval / _cli | 20 + 10 OK |
| test_release_cli / execution_cli | 12 + 5 OK |
| test_release_candidate/config/events/execution/gates/integrity/orchestrator/preview/publication_plan/recovery/signing/state/workspace | 257 OK (integrity: 1 skip) |
| test_manifest_pipeline | 30 OK |
| **Totaal release+manifest+owner** | **442 tests — 441 pass, 1 skip, 0 fail** (baseline 441/1 exact gehaald) |

### Updater-regressies

| Suite | Resultaat |
|---|---|
| test_update_engine | 59 OK |
| test_update_status | 5 OK |
| test_auto_update_runtime (`PYTHONPATH=.`) | 23 OK |
| test_release_signing | 47 OK (in release-batch) |
| test_update_foundation | **ENV-BEGRENSING** — zie noot |

**Noot test_update_foundation:** op deze host is `sys.executable` een
0-byte WindowsApps Store-alias (onleesbare reparse-point) ⇒
`binary_architecture()` returneert correct `None` (contract: "never
raises") en de assert `== "x64"` faalt; de suite abort. Met een
temp-diagnostische kopie waarin `sys.executable` naar de échte
package-`python3.13.exe` (x64 PE) werd gewezen: **"Update foundation
tests passed"** — volledige dekking incl. PE-detectie, arch-voorrang,
manifest, sha256, rollback. Productcode correct; falen is
executie-omgeving (in productie is sys.executable = MarwanaOS.exe,
leesbare PE). Geen product- of testwijziging nodig.

## 6. Gewijzigde bestanden (deze WP)

- `whiteboard/app/test/math-geom-test.js` — 1 regel: API-drift-herstel
  (`mathObjects(page)`).
- `whiteboard/app/test/snap-scene-test.js` — 1 verplaatste regel:
  baseline `n0` ná `store.put(rec)` (off-by-one).
- `docs/release/WP_R50_7A_VALIDATION.md` — dit rapport.
- `%TEMP%`-helpers (`wb_one*.py`, `wb_all2.py`,
  `test_update_foundation_envfix.py`) — geen repo-bestanden.
- **Geen** productcode, geometry-functionaliteit, config of locale
  gewijzigd; geen assertions verwijderd/verzwakt.

## 7. Niet-opgeloste punten

- Geen openstaande harness- of productfouten in de 24 WB-suites.
- `test_update_foundation` op de stock interpreter: environment-
  beperking (§5 noot); optioneel een env-guard in de test (toekomstige
  test-hygiene, niet-blocking).
- Geaccepteerde beperkingen uit `V1_SCOPE.md` §9 blijven van kracht
  (live updater-e2e pre-RC, multi-monitor, ~5 MB whiteboard-plafond).

## 8. WIP-conflicten / risico's

- Zware parallelle WIP (`math/*`, `math_gen_engine`, M6-6,
  G0-D6.x tangent, BQ storage-warning, desktops COM, Escape-fixes,
  release-integrity/approval): hun suites zijn hier groen gedraaid,
  maar **inclusion per stream** blijft een owner-beslistelling
  (V1_SCOPE §4/§10) — deze WP valideert, maggeet niet in.
- Geen conflict tussen deze twee harness-edits en lopende WIP
  (beide tests zijn stabiele, tracked/untracked testbestanden;
  productcode onaangeroerd).

## 9. Scopebehoud

- Geometry (G0-D3/D4 + D6.x): alle geo/constructies-suites groen ⇒
  de X1 include-voorwaarde is aantoonbaar vervuld; de formele
  include-beslissing blijft een owner-stap.
- `installer_assets[]` blijft uitgesteld; credential broker geparkeerd;
  geen productiebackend toegevoegd; Connected ongewijzigd in scope.

## 10. Bevestigingen

- Geen commits, pushes, merges, tags, releases of publicaties.
- Geen destructieve Git-operaties (geen checkout/restore/reset/clean).
- Geen freeze- of release-activiteit; WP-R50-7A is **geen**
  freeze-beslissing — de weg is vrij voor de WP-R50-7-style
  eind-sweep en de expliciete owner freeze-beslissing.
- Alle parallelle WIP (466 porcelain) intact.

---

## Eindstatus

**VALIDATION PASS** — alle drie de aandachtsgebieden (math-geom,
snap-scene, owner-gate) zijn aantoonbaar gevalideerd; beide
harness-problemen bleken deterministische test-infrastructuurbugs
(API-drift + baseline-off-by-one), geen productdefecten; RM
owner-gate is fail-closed geverifieerd met de volledige R1–R6 +
release/manifest/updater regressie op baseline.

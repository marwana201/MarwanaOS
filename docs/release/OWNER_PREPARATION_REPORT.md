# WP-RELEASE-1.0.0-OWNER-PREPARATION — Eindrapport

Datum: 2026-12-16
Scope: alle lokaal uitvoerbare voorbereidingen voor MarwanaOS 1.0.0 (First Stable).
Grenzen gerespecteerd: geen commit, push, tag, GitHub Release, website-deploy,
credential- of sleutelwijziging, geen publicatie.

---

## 1. Repositorycontrole (MarwanaOS)

### Status
- Branch: `main` (HEAD `bf6ec54`), tracking origin.
- 377 gewijzigde paden: **123 modified + 254 untracked**.
- Alle 123 modified bestanden zijn legitieme bron-/doc-wijzigingen
  (core, ui, apps, whiteboard, locales, docs, tests, specs, version.json,
  CHANGELOG, RELEASE_NOTES). Geen junk in de modified-set.
- `version.json` = `1.0.0` (was `1.0.0-preview.1`).

### broadcasts.json — BLOCKER (owner-beslissing vereist)
Bestand is **git-tracked** en bevat 4 test-items:

| status | titel | body |
|---|---|---|
| retracted | HALLO | HI WORLD |
| retracted | HELLO WORLD! | Hi! Im marwana20! |
| **actief (geen status)** | NEW UPDATE COMMING SOON! | Whiteboard 3.0 coming out soon! |
| retracted | Test | Hello world |

De Release-Pipeline blokkeert hierop in **twee** fases:
- Prepare: `"HI WORLD" in text` of `"test"` (case-insensitive, quoted) → `TEST_DATA`.
- Validate: idem → blocking issue.

Selfds na verwijderen van de "HI WORLD"-regels blijft de entry met
`"title": "Test"` blockerend (`"test"` komt lowercase in de JSON voor).
**Actie:** broadcasts.json opschonen of emptied (`[]`) — owner's
content-beslissing, want één item is een *actieve* broadcast.

### Verdachte rootbestanden (allemaal untracked → exclusion, geen commit)

| Bestand | Inhoud | Oordeel |
|---|---|---|
| `nul` | 54 bytes, "INFO: Could not find files..." | junk (per ongeluk aangemaakt) |
| `%TEMP%ggb-host.log` | 19 bytes log | junk |
| `X core.config` | gemarshalde .pyc-achtig binair | junk (per ongeluk weggeschreven bytecode) |
| `_selftest_out.txt` / `_selftest_err.txt` | leeg / 47 bytes | junk |
| `math_studio_documents.json` | 1.2 KB runtime-data | user-data, niet committen |
| `dist_100/` | **379 MB** PyInstaller-output | build-artifact; `.gitignore` dekt `dist*/` maar NIET `dist_100`/`dist_preview`/`dist_stable02` (underscore) — gat in gitignore |
| `dist_preview/`, `dist_stable02/` | idem, builders | idem |
| `experiments/`, `spikes/` |.onderzoek-code | owner-beslissing: committen of negeren |
| `backend/*.log`, `backend/*.db-shm`, `*.db-wal` | logs + SQLite sidecars | junk, nooit committen |
| `installer/MarwanaOS-x64.tempout.iss` | Inno temp-output | junk |
| `tests/_*.py/png/csv`, `tools/_*` (±80 bestanden) | ad-hoc probes, screenshots, CSV's | test-afval; selectief (enkele `tools/test_*.py` zónder underscore zijn echte tests) |
| `docs/_compass_*.png`, `docs/_craft_shots/`, `docs/installer_shots*/`, `docs/preview/`, `docs/ux_audit_1_0/`, `docs/testing/` | screenshots/platen | owner's keuze; reports (.md) wel committen |
| `assets/icons/` (untracked) | iconen | **controleren of app ze nodig heeft — mogelijk WEL committen** |
| `core/tutorials/`, `ui/tutorials/`, `core/animation_library.py`, `core/math_lesson.py`, `core/app_status.py`, `core/broadcast_keys.py`, `core/release_{pipeline,live_client,git_remote}.py`, `core/website_deploy.py` | nieuwe productcode | **committen** |
| `tools/test_release_{pipeline,live_client,status_gate}.py`, `tools/test_{tutorial_*,update_game_mode,data_root_isolation,...}.py`, `tools/run_ai_tests.py`, `tools/ai_test_manifest.json` | nieuwe tests | **committen** |
| `docs/**/*.md` (±60 rapporten), `docs/release/*` (3 nieuwe), `docs/marwanai/*`, `docs/roadmap/`, `docs/localization/` | documentatie | **committen** (conventie: docs leven in repo) |
| `.github/workflows/ai-tests.yml` | CI | **committen** |
| `whiteboard/app/...` (nieuwe test/html/js) | whiteboard code | **committen** |

### Selectief commitplan (voor owner-uitvoering; níet uitgevoerd)

1. **Commit A — release 1.0.0 code**: alle `M` bestanden + nieuwe
   `core/`, `ui/`, `apps/`, `updater/`, `whiteboard/`, `locales/`,
   `tests/`, `test/`, `tools/test_*.py` (zonder `_`-prefix),
   `assets/icons/` (na verificatie), `version.json`, `CHANGELOG.md`,
   `RELEASE_NOTES*.md`, `*.spec`, `installer/*.iss`,
   `.github/workflows/ai-tests.yml`, `release-config.json`,
   `docs/` (.md + evt. screenshots na owner's keuze), `experiments/`,
   `spikes/` (owner-keuze).
2. **Nooit committen / eerst opschonen**: `nul`, `%TEMP%*`, `X core.config`,
   `_selftest_*`, `math_studio_documents.json`, `dist_100`, `dist_preview`,
   `dist_stable02`, `dist_ownerprep`, `build/`, `backend/*.log`,
   `backend/*.db-*`, `installer/*.tempout.iss`, `tools/_*`, `tests/_*`,
   `tools/qa_artifacts/`, `*.log`, `*.csv`-probes.
3. **Optioneel**: verruim `.gitignore` met `dist_*/`, `dist_*/`,
   `tools/_*`, `tests/_*`, `*.tempout.iss`, `nul` — voorkomt herhaling.

---

## 2. Website-repository

Pad: `..\marwanaos-website` · remote `github.com/marwana201/marwanaos-website` ·
branch **`preview/next-01`** (8 ahead / **8 behind `main`** — diverged).

### Working tree
- **16 modified** (M): exact de goedgekeurde 1.0.0-updates —
  `index/community/download/getting-started/product.html` + `en/` + `nl/`
  varianten + `styles.css`. (+232/−231 regels.)
- **72 untracked**, onderverdeeld:

| Groep | Inhoud | Deploy-relevantie |
|---|---|---|
| `functions/` (3 bestanden, 16 KB) | Cloudflare Pages Functions: `/les-api`, `/les-app`, `/les/[token]` — Share les-viewer proxy (WP-SHARE-03) | **Activeren = Share-feature live zetten**; Share is "in ontwikkeling". owner's keuze — NIET blind meecommitten |
| `docs/website/WP_WEB_*.md` (±56 rapporten) | website-WP documentatie | repo-conventie: `docs/` heeft al 141 tracked files → wel committen |
| `docs/website/screenshots/` (**15 MB**) | wp20b/wp20c screenshots | owner's keuze; dupliceert mogelijk bestaande site's assets |

### BLOCKERS voor website-publicatie
1. **Branch-divergentie**: `WebsiteDeployer` pusht `HEAD:refs/heads/main`.
   Lokaal staat op `preview/next-01`, 8 commits achter `main` →
   **non-fast-forward → push faalt**. Owner moet eerst `main` mergen
   (of de releasestappen op `main` afhandelen).
2. **`git add -A` footprint**: deployer commit ALLES — inclusief
   `functions/` (activeert Share-proxy), 15 MB screenshots en 56
   ongetrackte rapporten. Selectieve staging of `.gitignore`/`exclude`
   nodig, of owner's expliciete "alles is goed"-besluit.
3. Deploy self is git-connected Cloudflare Pages; productie-URL
   verificatie zit in `website_deploy.py` (version-marker check).

---

## 3. Signing key

- Privésleutel aanwezig: `%LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem`
  (Ed25519, alleen bestaan geverifieerd — geen sleutelmateriaal getoond).
- **Publieke sleutel MATCHT `OFFICIAL_RELEASE_PUBLIC_KEY`** in
  `updater/integrity.py` (hex-vergelijking uitgevoerd, prefix `df6e24e5…`).
- Geen menselijke sleutelverificatie nodig voor beschikbaarheid;
  signing zelf gebeurt pas in pipeline-fase D.
- `updater_manifest.json` bevat nog **beta.5**-manifest (verkeerde
  URL's naar `marwana20`-repo, arm64-asset wijst naar x64-zip) —
  wordt door de pipeline opnieuw gegenereerd + gesigneerd.
  Issue om tekennen: arm64-asset bug in manifest-generatie checken
  (`core/release_manifesting.py`) vóór signing.

---

## 4. Buildvoorbereiding

- Configuraties compleet: `MarwanaOS.spec`, `MarwanaOS-Updater.spec`,
  `MarwanaOS-Whiteboard.spec`, `MarwanaOS-Geogebra.spec`,
  `installer/MarwanaOS.iss` + `arm64.iss`, `tools/build_release.ps1`,
  `tools/build_installer.ps1` (Inno Setup 7 aanwezig op machine).
- `build_installer.ps1` eist `dist\MarwanaOS\` (beschermde echte
  release-map; `-DistPath` wordt geweigerd voor `dist`).
- Bestaande builds `dist/` = `dist_100/` (byte-identiek, 15 dec 19:53)
  — **verouderd**:-built vóór de Release-Center-code en latere
  app-wijzigingen; niet bruikbaar als 1.0.0-artifact.
- **Geïsoleerde verificatiebuild SUCCESVOL**: `build_release.ps1
  -DistPath dist_ownerprep` — alle 4 specs (MarwanaOS, Updater,
  Whiteboard, Geogebra) gebouwd, `_internal/geogebra/` aanwezig,
  `SHA256SUMS.txt` geschreven. Build is reproduceerbaar proven.
- **Release-zip geproduceerd**: `release/MarwanaOS-1.0.0-win-x64.zip`
  (120.8 MB) + `.sha256` (hash `37c59d05…bfac`). Inhoud=numergestructure
  uit `dist_ownerprep/MarwanaOS/` (4 exe's + `_internal/`).
- **Echte dry-run NU TOT `DRY_RUN_COMPLETED`** (readiness
  `READY_FOR_REVIEW`, 16 pass / 0 warn / 0 fail) zodra alleen de
  1.0.0-zip in de discovery-dir lag. Eerdere runs:blockeerden
  correct op stale beta-artifacts en een `INSTALL.md`-top-level
  warning — beide zijn hereby opgelost/gediagnosticeerd.

---

## 5. Release Center — dry-run & beveiliging

- `release-config.json` aangemaakt (1.0.0, channel `stable`,
  marwana201/MarwanaOS, assets: zip + installer + checksum).
- **Echte dry-run uitgevoerd** via `ReleaseOrchestrator` op de
  actuele repo (workspace: temp-dir):
  - config ✅ → workspace ✅ → source `main@bf6ec54` ✅ →
    discovery: 8 artefacten → **validation: BLOCKED**.
  - Correct gedrag: oude beta-zips/installers in `release/` en
    `installer/output/` werden gevonden maar **afgewezen**
    (versie-mismatch, ontbrekende `MarwanaOS-Geogebra.exe`,
    ontbrekende `_internal/geogebra/`). De gates werken op echte data.
- **Dubbel-publicatie-bescherming geverifieerd**: tweede dry-run op
  zelfde version → `BLOCKED: workspace already exists` (nooit
  overschrijven). Per-workflow lock in `ReleasePipeline.run` en
  idempotente resume zijn mock-getest (16 tests).
- **Website-only retry**: `retry_website_deploy` gedekt door tests
  (GITHUB_DONE_WEBSITE_FAILED → alleen website-fase herhaald,
  geen dubbele release/tag).
- Owner-token/pasword-auth: CLI `release_manager.py` weigert zonder
  owner-passphrase (scrypt, fail-closed) — owner-actie voor UI-flow.
- `broadcasts.json`-guard in prepare én validate confirmed in code.

---

## 6. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_release_pipeline.py` | 16/16 ✅ (mock) |
| `test_release_live_client.py` | 27/27 ✅ (fake transport) |
| `test_release_r5/r6/config` e.a. | 120/120 ✅ |
| Isolated build `dist_ownerprep` | **SUCCES** — 4/4 specs, checksums |
| Dry-run vs stale artefacten | correct BLOCKED (13 issues) ✅ |
| Dry-run vs echte 1.0.0-zip | **DRY_RUN_COMPLETED**, READY_FOR_REVIEW ✅ |

Totaal release-gerelateerde tests: **163 groen** (eerdere volledige
suite: 398).

### Gedane code-fix tijdens
- `core/artifact_validator.py`: `"INSTALL.md"` toegevoegd aan
  `EXPECTED_ZIP_TOP_LEVEL` — het bestand zit structureel in onze
  release-bundels (beta's hadden dezelfde warning). zonder fix bleef
  elke zip op `validation_status=warning` en blokkeerde de
  manifest-fase (`pass` vereist).

---

## 7. Afgeronde voorbereidingen

- `release-config.json` 1.0.0-stable aangemaakt.
- Signing-key beschikbaarheid + pubkey-match geverifieerd.
- **Isolated rebuild SUCCESVOL** (`dist_ownerprep`, 4/4 specs).
- **`release/MarwanaOS-1.0.0-win-x64.zip` + `.sha256` geproduceerd**.
- **Dry-run end-to-end DRY_RUN_COMPLETED** op echte 1.0.0-zip.
- Validator-fix (`INSTALL.md` top-level) applied.
- Commitplan + website-inventaris + blockers gedocumenteerd.
- Nog NIET gedaan (bewust): installer-exe (vereist echte `dist\`-build
  of script-aanpassing), checksum-file op config-pad, broadcasts.json
  opschoning, commits, website-merge.

## 8. Repositorystatus / buildstatus / signing / website

- Repo: 123M + 254?? — commitplan klaar, niets gecommit.
- Build: zip 1.0.0 aanwezig en gevalideerd; installer nog te bouwen.
- Signing: key OK, pubkey OK; manifest moet gesigneerd worden.
- Website: content klaar (16 files), maar branch-divergentie +
  `git add -A`-scope + `functions/`-activatie zijn owner-beslissingen.
- **Let op**: oude beta-zips in `release/` blockeren elke dry-run —
  verplaats ze naar een archive-map vóór publicatie.
- Checksum-file: config verwacht `release/SHA256SUMS-1.0.0.txt`;
  discovery-pattern is `shasums*`/`sha256sums.txt` — spec-path werkt,
  maar realised-bestand moet op dat pad komen te staan.

## 9. Nog benodigde eigenaaracties (concreet)

1. ** broadcasts.json**: test-items verwijderen/emptien (besluit over
   de actieve "NEW UPDATE COMMING SOON!"-broadcast).
2. **Committen** volgens plan §1 (of goedkeuring om mij te laten
   committen — expliciete toestemming vereist).
3. `.gitignore` uitbreiden voor `dist_*/`, `tools/_*`, `tests/_*`.
4. **GitHub credential**: fine-grained PAT (`Contents: Read and
   write` op MarwanaOS + marwanaos-website) → `MARWANAOS_GITHUB_TOKEN`
   env of GCM.
5. **Website-repo**: `main` mergen in `preview/next-01` (of release
   vanaf `main`), en beslissen over `functions/` + screenshots +
   ongetrackte docs vóór `git add -A`-deploy.
6. **Release-artifacts**: na successful build → zip-package maken,
   `dist\` vullen + `build_installer.ps1`, SHA256SUMS, dan
   `release-config.json` assets-controleren.
7. **Owner Console**: dry-run → plan → approval → Publish
   (owner-passphrase vereist).
8. `updater_manifest.json` arm64-asset bug nalopen in
   `core/release_manifesting.py` vóór signing.

## 10. Exacte procedure eerste publicatie

```
1. broadcasts.json opschonen + committen (goedkeuringsplan §1)
2. Oude beta-artifacts uit release\ verplaatsen (zip's blokkeren dry-run)
3. tools\build_release.ps1            → dist\ (echte release-build)
   óf dist_ownerprep hergebruiken + build_installer.ps1 aanpassen
4. tools\build_installer.ps1          → installer\output\MarwanaOS-Setup-1.0.0-win-x64.exe
5. release\SHA256SUMS-1.0.0.txt genereren (zip + installer + exe's)
6. Website-repo: main mergen in preview/next-01, selectief committen,
   push main (anders faalt deploy non-fast-forward)
7. Owner Console → Release Management → dry-run (moet READY zijn)
8. → publication plan → approval → Publish MarwanaOS 1.0.0
   (bevestigingsdialoog; phased A→F automatisch:
    GitHub draft→assets→publish→manifest, daarna website-deploy)
9. Controleer Owner Console finale status + live URL's
```

*Geen externe actie uitgevoerd. Publicationstart = owner's expliciete
bevestiging in de Owner Console.*

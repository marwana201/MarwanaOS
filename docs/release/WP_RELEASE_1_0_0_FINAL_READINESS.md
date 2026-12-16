# WP-RELEASE-1.0.0-FINAL-READINESS — Eindrapport

**Doel:** MarwanaOS voorbereiden op de eerste stabiele release **1.0.0**
(geen beta.6). Dit rapport dekt WP-01 t/m WP-08 van het werkpakket.

**Eindadvies: GO WITH LIMITATIONS** — de codebase en website zijn
release-gereed, maar publicatie vereist nog owner-acties die expliciet
buiten de strafste kaders van dit werkpakket vallen (commit, build,
ondertekening, GitHub Release, website-deploy).

---

## 1. Definitieve applicatiestatussen

Enkele bron van waarheid: **`core/app_status.py`** (nieuw). Drie
statussen: `stable`, `beta`, `in_development`. Onbekende apps vallen
altijd onder `beta` — nooit per ongeluk stabiel.

| Status | Apps |
|---|---|
| **STABLE (16)** | Digital Whiteboard, Settings, Calculator, Terminal, File Manager, System Monitor, Task Manager, Display Guard, Calendar, Classroom Timer, Teacher Workspace, Notes, Teaching Library, Math Studio, Lesson Planner, Math Toolbox |
| **BETA** | MarwanAI (expliciet), plus alle overigen: Owner Console, Invitations, AHK Center, Classroom Mode, GeoGebra Studio, MarwanaCraft |
| **IN DEVELOPMENT (6)** | Connected, My Account, MarwanaOS Share, Notifications, Chat, Workspaces |

Geverifieerd tegen alle 28 `AppDefinition`-registraties in
`core/app_registry.py` — geen afwijkingen.

## 2. Overzicht van alle wijzigingen

### WP-01 — App-statussen
- Nieuw: `core/app_status.py` — `status_for()`, `is_stable()`,
  `needs_warning()`, de drie frozen sets.

### WP-02 — Waarschuwingsdialoog
- `ui/beta_gate.py`: nieuwe `ensure_release_status_ack()` +
  `status_acknowledged()` / `reset_status_ack()` /
  `status_ack_entries()`. Dialoog in MarwanaOS-stijl (open_dialog,
  modal, escape-sluit, design-tokens), drie keuzes:
  Annuleren / Doorgaan / Niet meer weergeven. Voorkeuren per app in
  `config["release_status_ack"]`. Fail-open bij elke fout.
- `core/app_registry.py` `launch()`: gate aangeroepen vóór
  `record_recent` — dekt álle launchpaden (launcher, palette,
  deep-links, widgets). Geannuleerde apps komen niet in recents.
- `apps/settings.py` (Apps-pagina): overzicht van apps met
  onderdrukte waarschuwingen + "warn again" per app + "reset all".
- `locales/en.json` + `nl.json`: `release_gate.*` en
  `settings.release_*` sleutels (NL+EN).

### WP-03 — Updater-validatie
- Bestaande pipeline geverifieerd: Ed25519-manifest
  (`ReleaseManifest.from_dict` weigert unsigned/invalid), strikt
  schema (HTTPS-only, arch, sha256-formaat, veilige filenames),
  atomische download (`.part` → rename), safe ZIP-extractie
  (traversal/drive-letter/device-names/symlinks geweigerd),
  SHA-256 van package, versie-controle, backup → directory-swap →
  post-install versie-check → boot-marker handshake → relaunch.
- **Toegevoegd:** `_ensure_disk_space()` + `_zip_uncompressed_size()`
  in `updater/orchestrator.py` — fail-vroeg bij volle schijf op
  work_root én install-volume (package + unpack + 512 MB marge).
- **Echte Windows-runtimevalidatie:** `updater_app.py` als
  subprocess gedraaid in geisoleerde test-install: manifest
  geverifieerd, package geverifieerd, swap uitgevoerd,
  post-install check gepasseerd; launch van de fake exe faalde →
  **rollback herstelde de oude installatie correct** (version.json en
  exe vueltaan). Geen corruptie achtergebleven.

### WP-04 — MarwanaCraft Update Mode + 30s grace
- `updater/orchestrator.py`: grace period gewijzigd van willekeurig
  10–20s naar **vast 30s** (`craft_extra_min/max` default 30/30).
  `_finish_craft()` pollt nu met stappen van 0,25s en stopt direct
  wanneer de game zelf afsluit — de 30s is een maximum, geen minimum.
  Sleep-tijd wordt gesommeerd (geen wandklok-deadline) zodat
  injectable `sleep_fn` in tests geen oneindige loop geeft.
- `apps/marwanacraft/game.py`: bij close-flag toont de game ~1,2s een
  professionelere status-overlay ("MarwanaOS wordt bijgewerkt — Je
  wereld wordt veilig opgeslagen…") vóór save + exit. Vervangt de
  directe `_quit_game()`.
- Bestaande waarborgen intact: game start vóór download, close-vlag
  polling, abort vóór bestandswijziging bij onwillige game, crash →
  update loopt door, save in `%LOCALAPPDATA%` (buiten install-dir).

### WP-05 — Website (`../marwanaos-website`, 15 HTML-pagina's ×3 varianten)
- Alle versieverwijzingen `1.0.0-beta.5` → `1.0.0`; status
  "public beta/prerelease" → "Stable/Stabiel".
- App-statussen aligned: stabiele apps → nieuwe `status-stable` pill
  (CSS toegevoegd), MarwanAI → Bèta/Beta, Connected-suite →
  In ontwikkeling, MarwanaCraft-toolcard toegevoegd incl. Update
  Mode-beschrijving.
- **MARWANA CHAT verwijderd** (is nu MarwanAI) uit eco-cards,
  tool-cards en community-lijsten.
- Downloadpagina: asset-links → `releases/download/v1.0.0/…`,
  verzonnen SHA-256-hashes verwijderd (links naar SHA256SUMS.txt),
  onnauwkeurige bestandsgroottes verwijderd, FAQ's herschreven
  ("Is there a stable release?" → ja), JSON-LD + meta descriptions
  bijgewerkt.
- Getting-started: tool-tags `(beta)` → `(stable)` voor stabiele
  tools, legend herschreven, SmartScreen-tekst generiek gemaakt.
- Community: "test de beta" → "test de release", roadmap-item
  "Stable 1.0.0" verwijderd, preview-pill gecorrigeerd.
- Geen deployment uitgevoerd (buiten strafste kaders).

### WP-06 — GitHub/release-audit
- `version.json`: `1.0.0-preview.1` → **`1.0.0`** (enige bron voor
  CI/installer-render conform `release.yml`).
- `CHANGELOG.md`: `[1.0.0]`-entry toegevoegd.
- `RELEASE_NOTES.md` + `RELEASE_NOTES_NL.md`: herschreven naar 1.0.0
  stable (EN+NL).
- `updater_manifest.json`: nog beta.5 — **moet bij release opnieuw
  gegenereerd en Ed25519-ondertekend worden** (kan niet geforged;
  private key is offline).
- Bevindingen (niet hersteld, wel gemeld):
  - `broadcasts.json` is getrackt en bevat test-broadcasts
    ("HI WORLD") —_Runtime-data in de repo; owner-besluit nodig
    (untrack ofOpschonen voor release).
  - Untracked junk in repo-root: `nul`, `%TEMP%ggb-host.log`,
    `_selftest_out.txt`, `_selftest_err.txt`, `X core.config`,
    `math_studio_documents.json` — niet mee in builds (untracked),
    maar opruimen aanbevolen.
  - ~359 modified/untracked files in `git status` — **de release-build
    moet vanuit een gecommitte state gebeuren**; niemand heeft
    gestaged.

### WP-07 — Integrale regressiecontrole
- `py_compile` op alle 171 gewijzigde `.py`-bestanden: OK.
- `pytest test/` (24 bestanden): **390 passed, 1 skipped** na één
  fix (zie onder).
- `pytest tools/`: update-suite 98/98, release-status-gate 8/8,
  app_registry 13/13, unified_launcher 21/21, settings-gerelateerde
  suites 30/30.
- `locales/en.json` + `nl.json`: valide JSON, alle nieuwe sleutels
  aanwezig in beide talen.
- **Fix in regressie:** `test/test_connected_notif_sse.py` — de fake
  `_Auth` miste `refresh_session()` die `core/connected/notifications`
  (aangepaste WIP-code) aanroept; test-fake aangevuld. Geen
  productiebreuk — de echte `AccountAuthService.refresh_session`
  bestaat wel.

## 3. Gewijzigde bestanden (dit werkpakket)

| Bestand | Wijziging |
|---|---|
| `core/app_status.py` | NIEUW — status-bron van waarheid |
| `ui/beta_gate.py` | release-status gate + ack-store |
| `core/app_registry.py` | gate-hook in `launch()` |
| `apps/settings.py` | Apps-pagina: reset-waarschuwingen |
| `locales/en.json`, `locales/nl.json` | release_gate + settings-sleutels |
| `updater/orchestrator.py` | disk-space precheck, 30s grace, early-exit |
| `apps/marwanacraft/game.py` | update-sluit overlay |
| `tools/test_release_status_gate.py` | NIEUW — 8 tests |
| `tools/test_update_game_mode.py` | 30s-grace tests + early-quit |
| `test/test_connected_notif_sse.py` | fake `_Auth.refresh_session` |
| `version.json` | → 1.0.0 |
| `CHANGELOG.md`, `RELEASE_NOTES.md`, `RELEASE_NOTES_NL.md` | 1.0.0 |
| Website (15 HTML + styles.css) | 1.0.0-statussen, links, content |

## 4. Updater-testresultaten

| Scenario | Resultaat |
|---|---|
| Manifest ophalen + verifiëren | ✅ (signature + schema,) |
| Ongeldige handtekening | ✅ geweigerd (`ManifestError`) |
| Download + SHA-256 | ✅ mismatch → abort |
| Onvoldoende schijfruimte | ✅ nieuw: fail-vroeg pre-check |
| Downloadonderbreking | ✅ `.part` opgeruimd, `DownloadError` |
| Mislukte installatie/launch | ✅ rollback herstelt oude versie (live E2E) |
| Boot-marker verificatie | ✅ pid+version+timestamp gevalideerd |
| Geen corruptie achterlaten | ✅ backup + `.failed`-quarantaine |
| Vers/weergave na update | ✅ `version.json` uit package gevalideerd |

## 5. MarwanaCraft-testresultaten

| Scenario | Resultaat |
|---|---|
| Speeltijd tijdens download+verificatie | ✅ craft start vóór download |
| 30s grace bij 'klaar voor installatie' | ✅ vast 30s, ~120 poll-sleeps |
| Eerder afsluiten door speler | ✅ updater gaat direct verder |
| Crash tijdens update | ✅ update loopt normaal door |
| Niet veilig afsluiten (stubborn) | ✅ abort vóór bestandswijziging |
| Save-corruptie | ✅ world.json + .bak-rotatie |
| Statusmelding bij afsluiten | ✅ overlay ~1,2s + save |
| Frozen-build E2E | ⚠️ niet gedraaid (geen rebuild in scope) |

## 6. Website-audit

- 15 pagina's ×3 taalvarianten geactualiseerd naar 1.0.0 stable.
- App-statussen consistent met `core/app_status.py`.
- MarwanAI = Bèta; Connected-suite = In ontwikkeling; MarwanaCraft =
  Bèta met Update Mode-beschrijving.
- Geen verouderde bètaclaims als stabiel gepresenteerd; geen verzonnen
  data (checksums/sizes verwijderd i.p.v. gefabuleerd).
- **Publish-time dependency:** download-links wijzen naar
  `releases/download/v1.0.0/` — deze 404'en tot de GitHub Release
  gepubliceerd is. Website-deploy hoort dus ná de release-publicatie.

## 7. GitHub-audit

- `version.json` = 1.0.0; `release.yml` leest die als canonieke bron.
- `updater_manifest.json` = beta.5 — **moet opnieuw ondertekend**
  worden voor 1.0.0 (private signing key offline).
- `broadcasts.json` bevat test-data in git — opruimen/untrack
  owner-besluit.
- Untracked junk-bestanden in root (zie §6) — opruimen aanbevolen.
- ~359 uncommitted wijzigingen — commit vereist vóór build.

## 8. Testresultaten en regressies

- `test/`: 390 passed, 1 skipped, 0 failed.
- `tools/` (relevante suites): 98 updater + 8 gate + 13 registry +
  21 launcher + 30 settings-gerelateerd — allemaal groen.
- Alle 171 gewijzigde `.py` compileren.
- **Beperkingen:** volledige GUI-smoke (alle 16 stabiele apps
  interactief openen, frozen build draaien) is niet binnen dit
  traject uitgevoerd — vereist owner-acceptatie op de echte
  Windows-omgeving.

## 9. Openstaande problemen

1. `updater_manifest.json` opnieuw genereren + Ed25519-signeren voor
   1.0.0 (vereist private key — owner/besloten pipeline).
2. `broadcasts.json` test-data uit git verwijderen of negeren.
3. Untracked junk-bestanden opruimen.
4. ~359 uncommitted files committen (goedgekeurd staggering nodig).

## 10. Bekende beperkingen

- Installer is niet Authenticode-ondertekend → SmartScreen-waarschuwing.
- Windows op ARM64 alleen via x64-emulatie.
- Connected-backend niet publiek gehost → Connected-suite is
  functioneel "in development".
- Website-downloadlinks 404'en tot Release v1.0.0 bestaat.
- MarwanaCraft/MarwanAI zijn bèta en tonen de waarschuwingsdialoog.

## 11. Installatie- en releasegereedheid

| Stap | Status |
|---|---|
| Code stabiel + getest | ✅ |
| Versiebronnen aligned (1.0.0) | ✅ |
| Website content aligned | ✅ (deploy ná release) |
| Updater + rollback gevalideerd | ✅ |
| MarwanaCraft Update Mode | ✅ code+tests; frozen-E2E open |
| Commit van WIP | ❌ owner-actie vereist |
| Build + sign 1.0.0-artifacts | ❌ owner-actie vereist |
| updater_manifest 1.0.0 + sign | ❌ owner-actie vereist |
| GitHub Release v1.0.0 publiceren | ❌ owner-actie vereist |
| Website deployen | ❌ ná release |

## 12. Eindadvies

**GO WITH LIMITATIONS**

De engineeringsscope van WP-01 t/m WP-07 is voltooid en gevalideerd:
statussen, waarschuwingsdialoog, updater (incl. echte Windows
rollback-E2E), MarwanaCraft 30s-grace, website-content en
versiemetadata zijn consistent op 1.0.0. De resterende stappen zijn
bewust buiten de strafste kaders van dit werkpakket gelaten:
committen, builden, ondertekenen en publiceren. Zodra de eigenaar die
uitvoert — in de volgorde commit → build/sign → manifest signeren →
GitHub Release v1.0.0 → website deploy — is MarwanaOS 1.0.0 klaar
voor de eerste stabiele release.

**De release wordt pas gepubliceerd nadat de eigenaar de definitieve
resultaten heeft beoordeeld en expliciet toestemming heeft gegeven.**

---

## Addendum — WP-OWNER-CONSOLE-RELEASE-CENTER-01 (Release Center)

Na dit rapport is de Owner Console uitgebreid met een **Release Center**
(Publish-sectie in Release Management): one-click publicatie van GitHub
Release + updater-manifest + website-deploy, met gefaseerde
validatie, owner-bevestiging, idempotente hervatting en
partial-failure-herstel. Details: `docs/release/OWNER_CONSOLE_RELEASE_CENTER.md`.

Nieuwe componenten: `core/release_pipeline.py`,
`core/release_live_client.py`, `core/release_git_remote.py`,
`core/website_deploy.py`, write-credentials in
`core/release_credentials.py`, `Permission.PUBLISH_RELEASE`,
publish-sectie in `ui/release_manager_window.py`.

Testdekking: `tools/test_release_pipeline.py` (16 tests, mocks) +
398 bestaande release-tests groen. Live publicatie vereist een
GitHub-write credential (`MARWANAOS_GITHUB_TOKEN` of GCM-PAT) en de
bestaande signing key — zonder die is de publish-knop disabled met
zichtbare blockers.

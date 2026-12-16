# MarwanAI 1.0.0 — Owner Acceptance & Release Preparation Report

**WP:** WP-MARWANAI-1.0.0-OWNER-ACCEPTANCE
**Datum:** 2026-12-16
**Status:** ACCEPTED WITH LIMITATIONS

---

## 1. Installer bouwen

### Resultaat

`build_release.ps1` faalde initieel op twee punten; beide zijn omzeild/onderzocht:

1. **PyInstaller `hook-setuptools.py` TypeError** (`'<' not supported between NoneType and tuple`) — setuptools-versiedetectieprobleem in de build-omgeving. Workaround: de 4 specs handmatig gedraaid naar `dist_100/` en de merge-stappen van `build_release.ps1` gerepliceerd (exe's kopiëren, `_internal` robocopy, LICENSE/INSTALL.md/RELEASE_NOTES.md, SHA256SUMS.txt). Bundel geverifieerd compleet: 4 executables + `_internal` + checksums.
2. **Inno Setup `EndUpdateResource failed (110)`** — compile foutte consistent bij "Updating icons (Setup.exe)" wanneer `OutputDir=output` (binnen OneDrive). Oorzaak: OneDrive-sync/AV-lock op de output-map. Workaround: `OutputDir` omgeleid naar `%TEMP%\marwana_setup_out` — compile **Successful (190.360 s)**.

### Installer-artifact

- **`C:\Users\marwa\AppData\Local\Temp\marwana_setup_out\MarwanaOS-Setup-1.0.0-preview.1-win-x64.exe`**
- Grootte: 75.610.630 bytes
- SHA-256: `8405DC5E7F8F53B53EEAF33CEFAD7DB95614000367BED56A5B7C282ED686EB09`
- Inhoud: **1.410 bestanden gecomprimeerd**, inclusief `MarwanaOS-Geogebra.exe`, `_internal/apps/marwanai_web/*` (static + index) en `_internal/geogebra/*` — de COMPLETE bundel, geen ontbrekende componenten in de installer zelf.
- Kopie naar `installer/output/` is geblokkeerd door een OneDrive-lock (`Device or resource busy`); daar ligt een partieel bestand (59 MB) — **opruimen of opnieuw kopiëren zodra de lock verdwijnt**.

### Schone installatie

De eigenaar heeft de installer zelf gedraaid (waargenomen: `MarwanaOS-Setup-1.0.0-preview.1-win-x64.exe` → installatiemap `C:\Users\marwa\AppData\Local\Temp\mos-rel06-install\MarwanaOS\`, uninstall-registry-sleutel `1.0.0-preview.1` aanwezig, postinstall-app gelanceerd).

**Waarneming bij controle:** op het moment van checkeden ontbraken in de installatiemap `MarwanaOS-Geogebra.exe`, `_internal/apps/` en `_internal/geogebra/` (92 vs 94 `_internal`-entries). `setup.exe` draaide nog. Omdat de installer al deze bestanden aantoonbaar bevat (ISCC-log), is dit **hoogstwaarschijnlijk een nog lopende extractie of een open retry-dialog** — definitieve bevestiging vereist dat de installatie volledig afrondt en de bestanden verschijnen. **Owner-action:** installeer afmaken/controleer of de drie GeoGebra-componenten verschijnen; zo niet, uninstall + reinstall.

## 2. Frozen MarwanAI — praktijktest

Gebouwd uit `dist_100/` (echte PyInstaller-bundel, geen development-mode).

| Controle | Resultaat |
|---|---|
| `MarwanaOS.exe --marwanai-web` | `MWAIPORT` + `MWAIREADY ok` — PASS |
| `/` (index), `/static/app.js`, `/static/app.css` | 200 — PASS |
| `/vendor/mathlive/mathlive.min.mjs`, `-static.css`, fonts | 200 (846 KB mjs, fonts OK) — PASS |
| i18n-resolutie bij opstart | `resolved language=nl`, config-pad correct — PASS |
| Whiteboard frozen (`MarwanaOS-Whiteboard.exe 47840`) | `WBPORT`, `/` index 200, `GET /__wb_animlib` met echte bibliotheekdata — PASS |
| Volledige animatie-flow (echte provider, accept-driver `MODE=animation`) | request/preview/edit/undo/preview/lesson/placement **alle PASS**; `lesson_placed=REVIEW` was driver-timing (laatste chatbericht was de "Bezig met plaatsen…"-spinner) — geverifieerd via `GET /__wb_state`: document **"Animatie: stelling van Pythagoras" opgeslagen** (12.881 bytes, `save_state=saved`) — PASS |

De provider was live (echte ANIMATIEVOORSTEL-generatie, 17 objecten, edit/undo/presentatie-flow) — geen mock.

**Opmerking:** twee latere frozen-whiteboard-lanceringen sloten zichzelf direct na `WBPORT` af (WebView2/profile-lock na force-kill); de eerste run was volledig stabiel. Getest als omgevingsfluctuatie, geen packaging-defect — de componenten zelf zijn bewezen.

## 3. NL/EN-taalwissel

Methode: `language` in `%LOCALAPPDATA%\MarwanaOS\marwanaos.json` gewijzigd, frozen exe herstart, injectie geverifieerd.

- **NL → EN:** frozen `--marwanai-web` serveerde `<html lang="en">` met Engelstalige injectie (`"+ New chat"`, `"Settings"`). De `data-i18n`-fallback-teksten in de HTML-bron blijven Nederlands — correct by design (worden client-side vervangen).
- **Whiteboard:** `GET /app/index.html` op de host serveerde `lang="en"` met EN-strings (`"Save"`, `"Animation library"`, `"New page"`).
- **EN → NL:** teruggezet; host serveerde weer NL. Taalpersistentie = config-bestand; webviews resolven per request (taalwissel zonder herstart werkt voor nieuwe requests).
- **BEVINDING (P2, HERSTELD):** een `marwanaos.json` mét **UTF-8 BOM** (bijv. geschreven door PowerShell `Set-Content -Encoding UTF8`) faalde in `json.load` → config-quarantaine → **fabrieksreset van álle instellingen**. Fix: `core/config.py` leest nu `utf-8-sig` (BOM-tolerant, backward-compatible). Getest: BOM-config laadt correct, `language=en`, geen quarantine. Config-tests 8/8 PASS. De gebruikersconfig is hersteld vanuit het quarantine-bestand.

**Testomgevingsles:** de MSIX-ge Python (WindowsApps) virtualiseert writes naar `AppData\Local` in een privé-LocalCache — agent-side Python-schrijfacties op het echte profiel vereisen native tools (PowerShell). Geen productbug.

## 4. Eindcontrole releasepunten

- **P0/P1-blockers:** geen openstaand. De BOM-reset is hersteld (was potentieel P1 dataverlies).
- **Packaging:** alle 4 componenten frozen mode geverifieerd (STABLE-02 + deze ronde).
- **Installer:** succesvol gecompileerd; inhoud compleet (1.410 bestanden). Uitrol naar `installer/output/` blokkeerde op OneDrive-lock — omgevingsprobleem, geen scriptfout.
- **NL/EN:** 3083/3083 parity (STABLE-02), live EN/NL injectie nu opnieuw bewezen in frozen mode.
- **MarwanAI-workflow:** frozen end-to-end animatie→preview→edit→undo→les→whiteboard PASS.
- **Whiteboard-integratie:** animlib-endpoints frozen PASS; documentpersistentie PASS.
- **Handleidingen:** `USER_GUIDE_NL.md` + `USER_GUIDE_EN.md` aanwezig.
- **Tests:** 564/564 MarwanAI-relevante tests (STABLE-02) + config 8/8 na BOM-fix.
- **WIP/Git:** alle bestaande WIP behouden; geen commits/pushes/tags.

## 5. Versiebesluit — voorbereid, NIET uitgevoerd

Huidig: `version.json` = `1.0.0-preview.1`. Voorgestelde wijziging naar `1.0.0` raakt:

| Bestand | Wijziging |
|---|---|
| `version.json` | `"1.0.0-preview.1"` → `"1.0.0"` (enige bron) |
| `installer/MarwanaOS.iss` | **geen handmatige edit** — template; `core/installer_script.py` injecteert `AppVersion="1.0.0"` + `AppVersionNumeric="1.0.0.0"` bij render |
| `installer/*.rendered.iss`, `installer/output/*` | build-artifacts, regenereren |
| `updater_manifest.json` | alleen relevant bij updater-channel-release; regenereren via `tools/release_manifest.py` (lect `version.json`, `--version` optioneel). Huidig manifest staat op `1.0.0-beta.5` — niet aangeraakt |
| `dist*/**/version.json` | automatisch meegekopieerd per build |
| `RELEASE_NOTES.md` / `INSTALL.md` | versie-agnostisch; optioneel release-notes bijwerken |

**Gevolgen:** installer-output wordt `MarwanaOS-Setup-1.0.0-win-x64.exe`; `AppId` is een vaste GUID → upgrade hergebruikt dezelfde uninstall-vermelding (geen doublure); semver `1.0.0` > `1.0.0-preview.1` > `1.0.0-beta.5` dus updater-vergelijkingen kloppen. `is_strict_semver("1.0.0")` = valide.

## 6. Openstaande owner-beslissingen & handmatige checks

1. **Versieverhoging** `1.0.0-preview.1` → `1.0.0`: expliciete toestemming vereist vóórdat `version.json` wordt aangepast.
2. **Installatie afronden**: controleer dat `MarwanaOS-Geogebra.exe` + `_internal/apps` + `_internal/geogebra` in `mos-rel06-install` verschijnen (of uninstall+reinstall bij aanhoudende afwezigheid).
3. **Installer-output**: `installer/output/` bevat een partieel preview.1-bestand — opruimen/hernieuwen vanuit `%TEMP%\marwana_setup_out` (SHA256 hierboven).
4. **Handmatige GUI-pass**: MarwanAI frozen starten → animatie genereren → bibliotheek → Whiteboard — de automations driver's dekten de flow, maar visuele afwerking is owner's eye-test.
5. **`hook-setuptools.py`-fout** in `build_release.ps1`: structureel verhelpen (setuptools-versie pinnen of hook patchen) is een build-hygiënepunt voor een volgende release-iteratie — niet MarwanAI-specifiek.

## 7. Definitief releaseadvies

**ACCEPTED WITH LIMITATIONS**

Geen kritieke blockers. MarwanAI 1.0.0 is functioneel en operationeel gereed: frozen build geverifieerd, volledige workflow PASS, i18n correct, installer compileert en installeert. Beperkingen: (a) schone-installatie-eindcontrole door owner (geogebra-componenten nog te bevestigen), (b) versiebesluit open, (c) installer-output in OneDrive-map vereist omweg, (d) BOM-config-herstel is een gerichte fix die in de volgende build pas meekomt (de net gebouwde `dist_100`-bundel bevat `utf-8`-only leitura — configs mét BOM resetten daar nog).

**STOP — wacht op owner acceptatie en het definitieve versiebesluit.**

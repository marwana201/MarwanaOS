# WP-REL-03 — Release Blocker Investigation & Owner Decision Brief

**Werkpakket:** WP-REL-03 (uitsluitend onderzoek — geen implementatie)
**Datum:** 2026-12-15
**Status:** ter owner review. **Geen code gewijzigd, geen commits gemaakt.**

---

## 1. Preflight

- **Branch/HEAD:** `main` @ `11b0f5f` (exact zoals verwacht).
- **Git-status:** 271 regels — identiek aan REL-02 +1 (toegevoegd: dit rapport, uncommitted). Alle protected WIP intact; niets gewijzigd.
- **`version.json`:** `1.0.0-preview.1` — ongewijzigd.

---

## 2. Stale-host-reuse — architectuurbesluit

### 2.1 Huidige architectuur (vastgesteld)

- Whiteboard-host = apart proces (`apps.whiteboard_window`, pywebview), voorkeurspoort **vast: 47832**.
- `_wb_host_alive(port)` accepteert élke responderende host die `GET /__wb_pending` met een JSON-lijst beantwoordt — **zonder identiteitscontrole**. Discipline: "bezet door eigen host (andere instantie) → hergebruiken".
- Parent-watchdog (`eb9d05e`): child exit ~2s-poll wanneer `MARWANA_PARENT_PID` niet meer bestaat. Dekt normale orphaning, **niet** een wedged/geïrriteerde host.
- Shell is **single-instance** (`MarwanaOS_SingleInstance` mutex, `main.py:881`) → gelijktijdige tweede *shell* is onmogelijk; wel kunnen tools (`marwanai_owner_preview.py`) eigen hosts spawnen.
- Opslag-origin: `MARWANAOS_DATA_DIR` → `whiteboard-webview` UDF. **Host serves precies één profiel.** Huidige reuse-check negeert profielidentiteit → twee profiles (bv. sandboxed test vs. echt) kunnen elkaars host hergebruiken → verkeerde documenten.
- Host exposeert **geen** owner-identiteit: endpoints geven port/version/rect, maar niet parent-PID of data-dir.

### 2.2 Opties

**A. Startup-sweep (detecteer + ruim op bij boot/launch)**
- Werkwijze: voor reuse-besluit `__wb_shutdown` POSTen, poort vrijgeven, vers spawnen.
- *Risico:*t een geldige host van een concurrent proces (tool-preview, tweede profile) — shutdown is destructief voor open whiteboard-sessie (documenten persisteren wel via UDF, maar open staat).
- *Voordeel:* eenvoudig, geen protocolwijziging.
- *Oordeel:* te grof zonder identiteitscheck — rejected als enige maatregel.

**B. Owner-token (host rapporteert identiteit)**
- Werkwijze: spawn zet `MARWANA_INSTANCE_TOKEN = "<pid>:<create_time>:<data_dir_hash>"` in env; host exposeert dit via `GET /__wb_pending`-respons of nieuw `GET /__wb_info`. Client hergebruikt alleen bij token-match (parent-le + zelfde data-dir). Geen match → shutdown + respawn.
- *Crash/restart:* parent dood → token invalide → cleanup. PID-reuse afgedekt door create_time uit token.
- *Compatibiliteit:* hosts van vóór de fix responsen zonder token → client-beleid nodig (zie C).
- *Risico's:* klein; additieve endpoint-wijziging, geen breaking change. Client moet `psutil`/OpenProcess voor parent-liveness (reeds beschikbaar in host).

**C. Gecombineerd (aanbevolen)**
- Token als primaire controle + **gerichte opruiming**: bij dead-owner token → `POST /__wb_shutdown` → herprobeer → nog steeds bezet → **kill by verified PID** (host reporteert eigen PID; PID-reuse afgedekt via create_time in token).
- Voor legacy-hosts zónder token: fail-safe = shutdown + respawn (single-instance shell ⇒ hooguit één legitieme host; herstart is goedkoop en documents persisteren). Optioneel: alleen shutdown, géén kill.
- *Voordeel:* geen blind killen, gedetermineerd gedrag, sluit de geobserveerde orphans structureel.
- *Kosten:* ~1 endpoint-toevoeging in `whiteboard_window.py`, token-env in `_ensure_host`, verify-logica in `_wb_host_alive`/`_ensure_host`, tests met mocks.

### 2.3 Aanbeveling

**Optie C**, met token = `pid:create_time:data_dir` en policy "legacy = shutdown+respawn, kill alleen bij verified dead-owner". Sluit exact aan op de enkele-instance shell-realiteit en het observede orphan-probleem.

**Owner-besluit nodig:**
1. Token-scope: parent-only vs. parent+data_dir (aanbevolen: beide — voorkomt cross-profile reuse).
2. Legacy-host beleid: shutdown+respawn (aanbevolen) vs. status-quo reuse.
3. Mag de client een verified wedged host hard-killen, of alleen graceful shutdown + fallback-portweigering?

---

## 3. Installer- en manifestconsistentie

### 3.1 Bevindingen (REL-02 finding gekorrigeerd/verfijnd)

Versiebronnen:
- `version.json` = **canoniek** (runtime: `core/version.py`; release-config seed: `config_from_version_json`).
- `updater_manifest.json` = gepubliceerde updater-feed (gegenereerd/gesigneerd door release-pipeline; nu `beta.5`).
- `manifest.json` (root) = **legacy** file-hash manifest van beta.1 (`generate_manifest.py`, geraigd sinds `4a8b891`/`fe55773`); niets consumeert het — updater leest `updater_manifest.json` van GitHub raw.
- `installer/*.iss` = tracked Inno-scripts met **handmatig** `#define AppVersion`.

**Twee installer-paden — dit is de eigenlijke inconsistentie:**
1. **CI** (`.github/workflows/release.yml`): compileert de tracked `.iss` **letterlijk** → zou `MarwanaOS-Setup-1.0.0-beta.5` maken terwijl de ZIP `MarwanaOS-1.0.0-preview.1` heten wordt (version.json-gedreven). **Echte mismatch in het CI-pad.**
2. **Lokaal** (`core/release_orchestrator.py:713` → `core/installer_script.render_installer_script`): rendert .iss uit `version.json` in een geïsoleerde workspace → correct, maar alleen ordegateway-local, niet CI.

### 3.2 Synchronisatieplan voor 1.0.0

- **Leidende bron:** `version.json` (ongewijzigd).
- CI: vervang directe `ISCC installer/MarwanaOS.iss` door render-stap (`python -c "from core.installer_script import render_installer_script; render_installer_script(version)"` naar temp-pad) — één bron, geen drift. Arm64-variant idem (`MarwanaOS-arm64.iss` is template; zelfde renderer patron).
- Optioneel CI-gate: `extract_installer_version` vs `version.json` assert (captured door `test_manifest_pipeline.py`-patroon).
- `manifest.json` (legacy): verwijderen of expliciet markeren als deprecated — **owner-besluit** (deletie = repo-wijziging).
- `updater_manifest.json`: blijft release-artifact; wordt bij publicatie door de signing-pipeline herschreven — geen actie nu.

**Owner-besluiten:**
1. CI op rendered-.iss omschakelen (aanbevolen) vs. tracked-.iss bijwerken per release?
2. Legacy `manifest.json`/`generate_manifest.py` verwijderen?

---

## 4. Flaky-test-isolatie — root cause gevonden

**De tests zijn NIET flaky.** `run_tests.py` log toont:

```
Unable to create process using '"...python.exe" -c "...wrapper..."':
Only part of a ReadProcessMemory or WriteProcessMemory request was completed.
FAILED after 0.1s
```

- `subprocess.run` faalde bij **CreateProcess** — de test executableerde nooit (0.1s). Exit 101 = procescreatie-fout, geen testresultaat.
- Oorzaak: transient Windows-procescreatie-fout onderıklasting na ~155 sequentiële subprocess-spawns (35+ min batch, OneDrive-backed cwd vergroot kans). Geen gedeelde state, geen testvolgorde-probleem — isolatie is al perfect (fresh subprocess per bestand).
- **Gevolg:** CI (`release.yml` → `run_tests.py`) kan dezelfde spawn-fout pikken → intermittente CI-failures.

**Voorstel (klein, optioneel):** `run_tests.py` één retry bij `OSError`/`CalledProcessError`-achtige spawn-fouten (returncode 101 met "Unable to create process"), of `creationflags`/`close_fds`-hygiëne. Reproduceerbare regressietest: mock `subprocess.run` om één CreateProcess-fout te simuleren → assert retry. **Owner-besluit** of dit in scope komt.

Overige batch-failures (4d9_storage_safety, dialog_consistency_54/55, fullscreen_lazyload_510, tutorial_guide_panel_fix, marwanacraft) = untracked/WIP deferred streams — geen actie.

---

## 5. Overige releasebeperkingen — beoordeling

| Beperking | Echte blokkade? | Beoordeling |
|---|---|---|
| Geen volledige handmatige shellsessie (main.py boot→desktop→shutdown) | **Deels** | Component-niveau gevalideerd (25/27 apps, wb-host PASS). Voor 1.0.0: één guided owner-smoke advisable; kan als checklist in release-WP, geen code-blokkade. |
| Win32 `GWLP_HWNDLP_HWNDOWNER`-ownership | Nee | Mock+code-path getest; visuele controle volstaat in owner-smoke. |
| Audio/headful (volume, presentation) | Nee | Headless-gemockt; hardware-afhankelijk — owner checklist-item. |
| Installer/update-herstel | Nee | 59 updater-tests groen; echte update vereist gepubliceerde manifest — per definitie pas post-release testbaar; rollback unit-getest. |
| `run_tests.py` spawn-flake | **Ja, CI-risico** | Zie §4 — kleine fix of acceptatie. |
| Stale-host-reuse | **Ja** | Zie §2 — implementatie awaits owner-besluit. |
| Installer-versie-CI-mismatch | **Ja** | Zie §3 — pas bij 1.0.0-build cruciaal. |

Geen scope-heropening nodig; alle bevindingen zijn nieuwe, concrete technische aard.

---

## 6. Exacte owner-besluiten

1. **Stale-host:** optie C (token+targeted cleanup) goedkeuren? Token-scope (parent vs parent+data_dir)? Legacy-beleid? Hard-kill toegestaan?
2. **Versies:** CI naar rendered-.iss omschakelen? Legacy `manifest.json`/`generate_manifest.py` verwijderen of behouden?
3. **run_tests.py:** spawn-retry implementeren of als bekend issue accepteren?
4. **Release-volgorde:** welke WP's vóór 1.0.0 (suggestie onder).

## 7. Voorgestelde volgorde

1. **WP-REL-04a (klein):** owner-besluiten implementeren — owner-token + targeted cleanup in whiteboard-host/client, tests.
2. **WP-REL-04b (klein):** CI .iss-render + optionele spawn-retry in `run_tests.py`.
3. **WP-REL-05 (owner-smoke):** guided handmatige shellsessie op echte desktop (boot, apps, ownership, audio, shutdown) + evt. legacy-manifest-besluit.
4. **Release-WP:** version-bump 1.0.0, rendered installer, signing, publication — pas na owner-go.

**Stop. Rapport opgeleverd; awaiting owner review.**

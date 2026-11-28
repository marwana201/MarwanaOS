# Audit: `Failed to start embedded Python interpreter` — updater-startup

Status: **audit + reproductietest afgerond — oorspronkelijke oorzaak onopgelost**
Scope: diagnóstico van de fout bij beta.2 → beta.2.1 op ARM64- en x64-laptops.
De PE-architectuurfix (`feat/pe-arch-detection`, gemerged in `main` @ `5e97538`)
is een **afzonderlijke** zaak en maakt geen deel uit van deze fout.

---

## 1. Samenvatting

De foutmelding komt uit de **PyInstaller-bootloader** (`pyi_python.c`,
`pyi_python_start_interpreter`), niet uit MarwanaOS-code. Ze treedt op bij
`Py_InitializeFromConfig` — **vóór** er één regel Python-code draait.

De officiële beta.2.1-release is in een gecontroleerde reproductietest
(Fase 2B) **niet** defect bevonden: hij start foutloos op de ARM64-laptop
onder x64-emulatie. De oorspronkelijke fout is **niet reproduceerbaar**
met het officiële artifact onder de huidige omstandigheden.

**Conclusie:** de release is niet aangetoond defect. De oorspronkelijke
oorzaak blijft onbekend en kan samenhangen met tijdelijke
uiteringsomstandigheden, een afwijkende extractie of een ander artifact.

---

## 2. Bewezen bevindingen

### 2.1 Herkomst van de foutmelding

Uit PyInstaller-broncode (`bootloader/src/pyi_python.c`): de bootloader
laadt `python313.dll`, zet home-pad, module-search-paths en argv, en roept
daarna `Py_InitializeFromConfig` aan. Elke stap ervóór heeft een eigen
foutmelding ("Failed to load Python DLL", "Failed to set python home
path", ...). Onze melding is de **laatste**:

- `python313.dll` is **geladen** (anders andere fout)
- home-pad en module-search-paths zijn **gezet**
- de fout zit **binnen** interpreter-initialisatie — meest waarschijnlijk
  `encodings`/stdlib niet importeerbaar (bv. `base_library.zip`
  momentaan onleesbaar) of een runtime-afhankelijkheid tijdens init

### 2.2 Updater-installatieflow (getraceerd)

`core/auto_update.py:248-317` → `updater_app.py:75-140` →
`updater/orchestrator.py:102-184`:

1. App → `install_update()` → `Popen(MarwanaOS-Updater.exe, --install-dir,
   --manifest-url, --parent-pid, --current-version)` (of `ShellExecute
   runas` bij "program files"-paden)
2. Updater: manifest-signature-verify → arch-gate → `UpdateEngine.run()`
3. `run()`: download → **SHA-256** → extractie naar
   `%TEMP%\marwanaos-updates\staged-*` → wacht parent-exit → backup
   (copytree) → `install_dir.rename(.old-*)` → `shutil.move(staged →
   install_dir)` → check exe + `version.json` → **`Popen` relaunch** →
   sleep 10s → `poll()` → cleanup

### 2.3 Vals-succes bug (code-proven, aparte branch)

`orchestrator.py:170-179`: na launch slaapt de updater 10s en controleert
`process.poll()`. De windowed-bootloader toont bij init-fout een **modale
dialoog** — het proces **blijft leven** tot de gebruiker klikt →
`poll()` = None → updater logt vals "Updated to ..." → **geen rollback**
→ `rmtree(previous_dir)` verwijdert de oude werkende install → kapotte
install blijft achter. Opgelost op branch `fix/updater-startup-verify`
(boot-marker handshake) — **niet gemerged**.

### 2.4 Artifact-verificatie (Fase 2B, stap 1)

- Bestand: `release\MarwanaOS-1.0.0-beta.2.1-win-x64.zip`
  (92.977.962 bytes)
- SHA-256: `e674ca2ea18b4e8e4f8794406a080ed3a94dfa926c7eefd07be2fd3454f80989`
- Manifest `zip_sha256`: **identiek — MATCH** → officieel release-artifact
- Kritieke interpreter-bestanden (`python313.dll`, `python3.dll`,
  `base_library.zip`, `VCRUNTIME140*.dll`, `tcl86t/tk86t.dll`) byte-identiek
  aan schone lokale build

### 2.5 Gecontroleerde reproductietest (Fase 2B, stap 2-4)

Testlocatie: **`C:\MarwanaOS-Beta21-Test\`** (vers aangemaakt, bestond
niet eerder; niets overschreven).

| Meting | Resultaat |
|---|---|
| Extractie | Compleet; `_internal\version.json` = `1.0.0-beta.2.1` |
| Start van `MarwanaOS.exe` | **Succesvol** — GUI open (`MainWindowTitle='MarwanaOS'`) |
| Geheugen | ~182 MB — interpreter volledig geïnitialiseerd |
| Foutmelding `Failed to start embedded Python interpreter!` | **VERSCHIJNT NIET** |
| Responding | True |
| Hash-controle (`verify-marwanaos-install.ps1`) | **BYTE-PERFECT: 1144/1144 OK** — 0 missing, 0 size/hash-afwijkingen, 0 extra |

### 2.6 ARM64-machine-inventaris (Fase 2A)

- Updater-log: **nooit** een beta.2.1-poging — arch-gate blokkeerde
  ("No release asset for architecture 'arm64'") → fout op ARM64 came
  **uitsluitend** van handmatige run
- Geen beta.2.1-install/zip-restanten op de machine
- App-log: geen beta.2.1-trace (bootloader faalt vóór Python → logt nooit)
- Event Viewer + WER: **nul** MarwanaOS-events — bootloader-fout is clean
  exit, geen crash → geen faulting-module-data beschikbaar
- Defender: RealTimeProtection aan, **0 detections**
- Alle install-paden lokaal NTFS (Downloads, `C:\MOS-rel`) — geen
  OneDrive-placeholders

---

## 3. Conclusie

De oorspronkelijke interpreter-startfout is **niet reproduceerbaar** met
het officiële beta.2.1-releaseartifact onder de huidige omstandigheden.
De officiële release is daarmee **niet aangetoond defect**.

De oorspronkelijke oorzaak blijft **onbekend** en kan samenhangen met:

- tijdelijke uitvoeringsomstandigheden (AV-scan op first-execute,
  filter-driver-state)
- een afwijkende extractie (onvolledige/onderbroken extractie op dat moment)
- een ander artifact dan de release-zip (afwijkende AI-build)

## 4. Niet-bewezen hypotheses (uitsluitend als vermoeden)

| Hypothese | Status |
|---|---|
| Defender/AV-lock of -scan op launch-instant | **Hypothese** — geen detecties, transient locks laten geen spoor na |
| Filter-driver (o.a. cloud-sync) maakt bestanden moment unavailable | **Hypothese** — install-paden waren lokaal, maar destijds pad onbekend |
| Onvolledige/onderbroken extractie | **Hypothese** — zip-inhoud is authentiek, maar danmalige map is weg |
| Afwijkende AI-build i.p.v. release-zip | **Hypothese** — er kan een ander artifact gedraaid zijn |
| Cross-volume `shutil.move` partial copy | **Hypothese** — vereist install op andere drive dan %TEMP% |
| Path-length >260 | **Onwaarschijnlijk** — exe is `longPathAware`, paden kort |

Geen van deze wordt als definitieve verklaring gepresenteerd.

## 5. Ontbrekende informatie

1. Hoe exact beta.2.1 op de ARM64-laptop is gedraaid (welk artifact, welke
   map, wanneer verwijderd)
2. Exacte tijd van de mislukte run
3. Browser-download-geschiedenis (welk bestand, wanneer)
4. OneDrive-recycle-bin (als via gesyncte map verwijderd)
5. x64-laptop-diag (buiten scope sinds Fase 2A — gepauseerd)

## 6. Administratie

- `verify-marwanaos-install.ps1` had **twee fouten**, inmiddels hersteld:
  1. PowerShell 5.1-encoding/BOM — multibyte-tekens braken de parser
     (opgelost: UTF-8 BOM + ASCII-string)
  2. Tellerweergave — `PSObject.Properties.Count` gaf gespreide digits
     (opgelost: `Measure-Object`)
- Daarna succesvol gedraaid: **1144/1144 bestanden OK**
- **Testlocatie `C:\MarwanaOS-Beta21-Test\` mag NIET worden verwijderd of
  gewijzigd** — blijft staan als referentie

## 7. Vervolg

- Oorzaak van de oorspronkelijke fout: **onopgelost** — transient van aard, niet meer te reconstrueren zonder nieuwe reproductie
- Vals-succes bug: opgelost op `fix/updater-startup-verify` (niet gemerged)
- PE-arch fix: gemerged in `main` @ `5e97538` — afgerond, geen parte.
- Verdere actie alleen op nieuwe reproduceerbare casus of user's bevel.

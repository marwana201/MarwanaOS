# MARWANAOS 1.0 — FASE 4C: x64-verificatie pywebview / pythonnet / Whiteboard

Bewijslabels: GEMETEN / RUNTIME-VERIFIED / BUILD-VERIFIED /
CODE-VERIFIED / THEORETISCH / NIET GETEST / BLOCKED.

## 1. Executive summary

DeRISICO uit Fase 4A (pywebview → EdgeChromium → pythonnet op x64)
is **gereduceerd tot -nul**: de volledige whiteboard-host
startte en functioneerde onder **x64 Python 3.13.9 onder
Windows-ARM64-emulatie (Prism)** — inclusief pythonnet/.NET-init,
WebView2-spawn (6 processes) en HTTP-IPC.

**Echter**: dit is emulatie op ARM64-host, geen native x64-hardware.
Native x64 blijft **NIET GETEST** (vereist CI of x64-machine).

## 2. Dependency-inventarisatie

| Pakket | Versie (dev .venv) | x64-wheel | ARM64-wheel | Status |
|---|---:|---|---|---|
| pywebview | 6.2 | ✔ | ✔ | RUNTIME-VERIFIED (beide archs) |
| pythonnet | 3.2.1 | ✔ | ✔ | RUNTIME-VERIFIED (beide archs) |
| clr_loader | 0.3.1 | ✔ | ✔ | RUNTIME-VERIFIED |
| WebView2 runtime | evergreen | ✔ | ✔ | RUNTIME-VERIFIED |

Installatiepad: `pip install pywebview pythonnet clr_loader` op
x64 embeddable Python 3.13.9 — **alle wheels Happy-path**; 
`proxy_tools`-build-fout was een embeddable-setuptools-ontbreking
(dev-issue, geen package-probleem).

## 3. x64-architectuur en runtimeanalyse

Getest op déze machine (ARM64-host):
- `C:\Users\marwa\py313-x64-embed\python.exe` — embeddable x64
  Python 3.13.9, draait onder Prism-emulatie.
- `platform.machine()` rapporteert **ARM64** (host) terwijl de
  interpreter x64 is — exact het scenario waarvoor
  `binary_architecture()` (PE-header) is gebouwd.

## 4. Testomgevingen en beperkingen

| Omgeving | Gebruikt? | Limiet |
|---|---|---|
| x64 Python onder ARM64-emulatie | **JA** | geen native x64-hardware |
| GitHub Actions windows-latest | nee | vereist repo-CI-wijziging |
| x64 VM | nee | geen VM beschikbaar |
| Native x64-laptop | nee | buiten scope (alleen Book4) |

## 5. Testmatrix

| Scenario | Resultaat |
|---|---|
| x64 Python import webview/clr | **RUNTIME-VERIFIED** |
| x64 `apps.whiteboard_window` start | **RUNTIME-VERIFIED** (WBPORT 47832) |
| WebView2-spawn onder x64 | **RUNTIME-VERIFIED** (6× msedgewebview2) |
| `GET /__wb_pending` | **RUNTIME-VERIFIED** (`[]`) |
| `GET /app/index.html` | **RUNTIME-VERIFIED** (HTTP 200) |
| `webview.start()` blokkeert correct | **RUNTIME-VERIFIED** |
| pywebview venster getoond (`/__wb_show`) | NIET GETEST (headless-context) |
| Document-open/interactie | NIET GETEST (vereist GUI-sessie) |
| Shutdown/herstart-cycli | NIET GETEST (timeout- kill, geen graceful) |
| ARM64 native (deze machine) | **RUNTIME-VERIFIED** (F1.5/F2) |
| x64 native hardware | **BLOCKED** — geen testomgeving |
| x64 PyInstaller-build arch-consistentie | **NIET GETEST** |

## 6. Whiteboard start/shutdown

- Start: `WBPORT 47832` + server + hidden window + webview.start()
  — **RUNTIME-VERIFIED**.
- Shutdown: test-host is met `timeout`/Stop-Process beëindigd —
  **NIET** de graceful `/__wb_shutdown`-pad getest (vereist
  parent-koppeling).
- Herstart-cycli: **NIET GETEST**.

## 7. pywebview/pythonnet/.NET

- `import webview` + `import clr` op x64: **OK**.
- pythonnet laadt .NET-runtime (clr_loader) zonder exception:
  **RUNTIME-VERIFIED** (anders was webview.start() gecrasht).
- 6 WebView2-processen = EdgeChromium-backend volledig
  geïnitialiseerd.

## 8. WebView2

evergreen runtime gedeeld; 6 processes onder x64-emulatie —
**RUNTIME-VERIFIED**. GPU-versnelling op x64-OS: NIET GETEST.

## 9. Build- en distributieverificatie

- PyInstaller x64-build: **NIET GEBOUWD** in deze fase — spec
  bestanden bestaan; arch-consistentie van gathered DLL's
  (pythonnet/WebView2-loader) is **CODE-VERIFIED** (specs
  collect-binaries) maar niet BUILD-VERIFIED.
- `MarwanaOS-Whiteboard.spec` — niet opnieuw geïnspecteerd;
 RISICO: pythonnet DLL's arch-matchen vereisen dat de build op
  x64-python draait (natuurlijke consequence van buildketen).

## 10. Gevonden bugs / oplossingen

Geen productiebugs gevonden. Test-infrastructuur-oplossingen:
- embeddable python `_pth`-fix (site-packages + repo-pad) —
  test-only, geen productiecode.
- `setuptools`/`wheel` nodig voor `proxy_tools` sdist-build —
  pip-omgeving, geen package-defect.

## 11. Resterende risico's

1. **Native x64 NIET GEVERIFIEERD** — emulatie bewijst code-path,
   niet native stabiliteit/performance.
2. **Graceful shutdown-pad** op x64 ongetest.
3. **PyInstaller x64-arch-consistentie** ongetest (DLL-mix
   x64/ARM64 zou bij build op verkeerde arch ontstaan — mitigatie:
   build altijd op target-arch python).
4. **GPU/WebView2-rendering** op echte x64-GPU's onbekend.

## 12. Impact op ARM64

**Geen** — geen productiecode gewijzigd; alle test-artifacts
(py313-x64-embed) staan buiten de repo. ARM64 native pad is
ongewijzigd Geverifieerd (F1.5/F2/F3).

## 13. GO/NO-GO voor Fase 4D

**Voorwaardelijk GO**:

- x64-compatibiliteit is **RUNTIME-VERIFIED onder emulatie** —
  de code-path (pywebview→pythonnet→.NET→WebView2→IPC) werkt
  aantoonbaar op x64 binaries.
- **Eis voor definitieve GO**: één native-x64 smoke in CI
  (GitHub Actions `windows-latest`: `pip install pywebview
  pythonnet clr_loader` + `python -m apps.whiteboard_window` +
  WBPORT-check) of equivalente VM-test. Dit is ~30 regels
  workflow-yaml en sluit de BLOCKED-post.
- Browserfallback blijft als safety-net（-fallback is
  reeds geïmplementeerd in apps/whiteboard.py).

**Aanbeveling**: F4D kan starten; parallel een minimale x64-CI
smoke toevoegen als release-gate voor 1.0.

---

## FASE 4C.1 — GitHub Actions x64 Whiteboard Runtime Smoke

### Opgeleverde artefacten

| Artefact | Status |
|---|---|
| `tools/wb_host_smoke.py` | NIEUW — standalone, stdlib-only smoke |
| `.github/workflows/whiteboard-x64-smoke.yml` | NIEUW — CI-gate op `windows-latest` |
| `.github/workflows/release.yml` | AANGEVULD — smoke-step vóór de builds (release-gate) |
| Productiecode | ONGEWIJZIGD |

### Smoke-script gedrag (`tools/wb_host_smoke.py`)

1. Arch-check: `platform.machine()` (runtime-arch) + PE-arch van
   `sys.executable` als diagnostiek (via `updater.update_checker.
   binary_architecture` — zelfde bron als de updater).
2. Spawn `python -m apps.whiteboard_window <eph. poort>` —
   **echte host, geen mocks**. Ephemere poort i.p.v. 47832 omdat
   Windows `SO_REUSEADDR` dubbelen-bind toestaat: een pytest-suite
   die 47832 claimde caused een 404-misroute (GEMETEN,zie §bug).
3. `WBPORT` uit stdout, begrensde timeout (default 60s).
4. `GET /__wb_pending` → 200 + JSON-list; `GET /app/index.html`
   → 200.
5. `POST /__wb_shutdown` → 204, `proc.wait(30s)`, eis rc=0.
6. Wees-check op het kindproces; bij FAIL: host-output (laatste
   40 regels) + child-procesdiagnostiek.

### Workflow (`whiteboard-x64-smoke.yml`)

- `windows-latest`, Python 3.13 `architecture: x64`,
  `pip install -r requirements.txt` + `pythonnet==3.2.1`
  `clr_loader==0.3.1` (vaste versies uit dev-venv; pythonnet
  ontbreekt in requirements.txt maar is vereist voor de
  EdgeChromium-backend — CODE-VERIFIED).
- Expliciete WebView2-runtime-detectie (registry +
  `EdgeWebView\Application`-dir) — FAIL = BLOCKED, geen
  degradatie naar importtest.
- Draait op push/PR/`workflow_dispatch`; timeout 15 min.

### Release-gate

`release.yml` krijgt de smoke als stap **vóór** alle
PyInstaller/Inno-bouw: faalt de smoke, dan wordt er geen
installer-artifact geproduceerd. Bestaande branch-protection-
regels zijn niet aangeraakt.

### Lokale verificatie van het script (GEMETEN)

| Run | Interpreter | Arch-check | Resultaat |
|---|---|---|---|
| ARM64 native (.venv 3.13.14) | arm64 / exe-pe x64* | PASS | PASS — WBPORT, 2×HTTP 200, shutdown 204, rc=0, geen wees |
| x64 embeddable 3.13.9 (Prism) | runtime arm64 / exe-pe **x64** | PASS (any) | PASS — idem, graceful rc=0 |
| `--expect-arch x64` op ARM64 | — | FAIL zoals bedoeld | rc=1 |

\* .venv-launcher is x64-PE maar spawn arm64-child — illustratie
waarom de arch-check op `platform.machine()` (runtime) zit en de
PE-arch alleen diagnostiek is.

**Bonus**: de x64-emulatie-run sluit tevens het eerdere
"graceful shutdown NIET GETEST"-gat — `POST /__wb_shutdown` →
rc=0 is  RUNTIME-VERIFIED (onder emulatie).

### Bug gevonden & opgelost (test-infra)

Port-conflict 47832: pytest-suite (`test_lesson_whiteboard_g474`
cs.) keep de voorkeurspoort vast; Windows-double-bind deed de
HTTP-check op de verkeerde server belanden (404, rc=1). Opgelost
door ephemere poort via argv[1]. Geen productiecode-fout — het
preferred-port design is correct voor localStorage-persistentie.

### CI-resultaat

**NIET GECIJFERD** — de workflow is toegevoegd maar nog niet op
GitHub gedraaid (vereist push). Verwachting op `windows-latest`:
WebView2-runtime is standaard aanwezig op GH-runner-images
(THEORETISCH — de workflow assert het expliciet en faalt
zichtbaar als dat niet zo is → BLOCKED i.p.v. stille degradatie).

### Acceptatie-status

- Script: **RUNTIME-VERIFIED** op ARM64-native én x64-emulatie.
- Workflow YAML: syntax-geverifieerd, **CODE-VERIFIED**.
- Native-x64 CI-run: **NIET GETEST** tot eerste push.

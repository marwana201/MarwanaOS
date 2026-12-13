# MARWANAOS 1.0 — FASE 4A: UNIVERSAL COMPATIBILITY & HARDWARE ADAPTATION AUDIT

Audit-only; geen productiecode gewijzigd. Evidence-status:
**GEMETEN** / **CODE-VERIFIED** / **THEORETISCH** / **NIET GETEST** /
**RISICO**.

## A. Executive summary

MarwanaOS is architectuur-agnostisch ontworpen (pure-Python deps,
universele Win32-calls, physical-pixel DPI). De **ARM64 is de
enigste geteste machine (ARM64); **x64 is volledig ongetest** —
inclusief de InstallShield-verplichting en pythonnet op x64.

Kritieke bevindingen:
1. **Installer is x64-only** (`ArchitecturesAllowed=x64compatible`)
   — ARM64-distributie vereist Inno ARM64-config of aparte build.
2. **pythonnet 3.2.1 werkt op ARM64** (whiteboard geverifieerd) maar
   x64-wheels/build zijn **NIET GETEST**.
3. **perf_profile-matrix is correct** op alle 6 hardwareprofielen
   (getest t/m F3.5).
4. **Idle-soak PASS** (0MB/50min) — maar alleen idle; actieve
   belastingstests ontbreken.

## B. Bestaande architectuur

| Component | Status | Bewijs |
|---|---|---|
| `core/perf_profile.py` | CODE-VERIFIED | multidimensionale detectie, 7+6 scenario's correct |
| `core/proc_guard.py` | GEMETEN | Job Objects, F1.5 runtime-verified |
| `core/app_registry.py` | GEMETEN | lazy loading, 0 eager imports, 25/26 smoke |
| `ui/motion.py` | CODE-VERIFIED | profile-geschaalde steps |
| `ui/glass.py` | CODE-VERIFIED | acrylic/ownership gefixt F-sessies |
| `ui/desktop_widgets.py` | CODE-VERIFIED | LIGHT→2s tick |
| Whiteboard host | GEMETEN | Job Object + shutdown, ~400MB priv |
| Config recovery | GEMETEN | quarantine+last-good, getest |
| Display Guard | CODE-VERIFIED | topology watcher 2.5s |

## C. CPU- en architectuurcompatibiliteit

- **Geen arch-detectie in code** —_marwanaos is arch-neutraal;
  `platform.machine()` alleen in `ai_lab` (diagnostiek).
- **Geen hardcoded binaries** — subprocessen via `sys.executable`
  (`_host_cmd`, `settings.py:1788/1903` pythonw-afleiding,
  `MarwanaOS-Whiteboard.exe` frozen-pad).
- **Win32 API**: universeel (kernel32/user32/shell32/dwmapi/uxtheme/
  crypt32/shcore) — ARM64-gelijk.
- **Emulatie**: op ARM64 draait x64-python onder Prism-emulatie —
  **NIET TESTED**; perf would degrade maar functioneel.
- **Risico**: pythonnet/.NET op x64 — zie G.

## D. GPU- en renderingcompatibiliteit

- **Tk/CustomTkinter**: software-rendering — GPU-onafhankelijk,
  werkt op élke GPU (Intel/AMD/NVIDIA/Adreno) via GDI/DWM.
- **Glass/acrylic**: DWM-accent-policy — driver-level, universeel
  op Win10/11; **CODE-VERIFIED** arcade calls, **NIET GETEST** op
  non-Adreno GPU's.
- **WebView2**: GPU-versnelling via Edge-runtime; Adreno-X1 is
  geverifieerd (deze machine); Intel/AMD/NVIDIA **NIET GETEST**.
  WebView2 heeft software-fallbacks.
- **Animaties**: finite `after`-tweens — geen GPU-belasting;
  geometry-only varianten voor zwakke GPU's bestaan.
- **Risico**: NVIDIA Optimus/hybrid-GPU laptops — WebView2 zou op
  discrete GPU kunnen landen; **theoretisch**, niet getest.

## E. RAM- en performancecompatibiliteit

perf_profile-matrix (gesimuleerd, F3.5-gecorrigeerd):

| Profiel | cores | RAM | → profile |
|---|---:|---:|---|
| Instaplaptop | 4 | 8 | **light** |
| Energiezuinig | 4 | 16 | balanced |
| Gemiddeld | 8 | 16 | high |
| Krachtig | 8 | 32 | high |
| Workstation | 16 | 32 | high |
| Beperkt-RAM | 16 | 8 | balanced |

Alle 6 **correct** — geen ongeschikt extremeprofiel.

RAM-feiten (GEMETEN, Book4 Edge):
- Idle: ~327–342 MB tree, ~160 MB private (soak)
- Whiteboard open: ~400 MB private (2py+6WebView2)
- Startup: 11.6s, idle CPU ~1.5%/core

**8GB-RAM-laptop**: light-profiel halveert widget-tick en mindert
animatiestappen — FUNCTIONEEL equivalent; whiteboard zou ~400MB
 Suites op 8GB machine wave tight maar workable. **THEORETISCH**.

## F. Display-, DPI- en inputcompatibiliteit

- **DPI**: `core/display_geometry.py` physical-pixel helpers +
  `SetProcessDpiAwareness` — scale-onafhankelijk ontworpen;
  taskbar/widget metrics in physical px. **CODE-VERIFIED**.
- **Resolutions**: responsive margins (`_layout_taskbar` schaalt);
  1366×768 **NIET GETEST** (kleinste realistische).
- **Multi-monitor**: display-guard watcher detecteert topology;
  taskbar poll upt op work-area. **CODE-VERIFIED**, recovery
  niet live getest.
- **Touchscreen**: geen custom touch-laag; Tk-events volstaan
  theoretisch. **NIET GETEST**.
- **Portrait**: geen expliciete portrait-layouts gevonden —
  **bekende beperking**.

## G. Dependency- en installercompatibiliteit

| Pakket | Versie | ARM64 | x64 | Opmerking |
|---|---:|---|---|---|
| customtkinter | 6.0.0 | ✔ | ✔ | pure-Python |
| Pillow | 13.0.0 | ✔ | ✔ | wheels |
| psutil | 7.2.2 | ✔ | ✔ | wheels |
| pygame | 2.6.1 | ✔ (hier) | ✔ | ARM64 wheel bestaat |
| av | 19.0.2 | ✔ (hier) | ✔ | idem |
| cryptography | 50.0.2 | ✔ | ✔ | Rust-wheels beide |
| pywebview | 6.2 | ✔ (hier) | **RISICO** | EdgeChromium→pythonnet |
| pythonnet | 3.2.1 | ✔ (hier) | **NIET GETEST** | .NET-binding |
| clr_loader | 0.3.1 | ✔ | **NIET GETEST** | idem |
| pyinstaller | 6.22.3 | ✔ | ✔ | spec-files bestaan |

**Installer**: `installer/MarwanaOS.iss` —
`ArchitecturesAllowed=x64compatible`, output `win-x64`.
**ARM64-build vereist**: Inno ARM64-ondersteuning (Inno Setup 6.3+
heeft `arm64` architectuur) of aparte spec. **RISICO P1**.

**Updater**: `MarwanaOS-Updater.spec` + `core/auto_update.py` —
arch-detectie in updater **NIET GEVERIFIEERD** (grep: geen
platform.machine()-branches gevonden).

## H. Applicatiecompatibiliteit

| App | Architectuur-risico | Status |
|---|---|---|
| Desktop/window-mgmt | geen | GEMETEN (F1.5 smoke) |
| Whiteboard | pywebview/pythonnet | GEMETEN op ARM64; x64 RISICO |
| Math Studio | geen native deps | CODE-VERIFIED |
| MARWANA AI | Ollama externe | model-availability afhankelijk |
| Connected backend | uvicorn | Job Object geverifieerd |
| Display Guard | Win32 universeel | CODE-VERIFIED |
| Updater | arch-detectie? | NIET GETEST |

## I. Testinfrastructuur

Bestaand: ~2.256 testfuncties (unittest), `tools/gui_smoke_apps.py`
(E2E app-launch), soak-monitor, perf_profile scenario-matrix.

**Ontbrekend voor F4**:
- x64 CI-build (GitHub Actions windows-latest is x64 → kan
  pywebview/pythonnet builden+smoken)
- ARM64 VM-test (Windows 11 ARM64 VM op x64 host — nested virt
  problematisch; Windows Sandbox is x64)
- DPI-matrix test (100–200%)
- Touch-input test
- Updater arch-detectie test

## J. Risicoregister

| Risico | Component | Bewijs | Ernst | Kans | Prioriteit |
|---|---|---|---|---|---|
| Installer x64-only | installer/*.iss | GEMETEN | P1 | hoog | **P1** |
| pythonnet x64 ongetest | pywebview | RISICO | P1 | medio | **P1** |
| Updater arch-detectie | auto_update | NIET GETEST | P1 | medio | P1 |
| WebView2 non-Adreno GPU | whiteboard | THEORETISCH | P2 | laag | P2 |
| 1366×768 layout | desktop | NIET GETEST | P2 | medio | P2 |
| Portrait-orientation | desktop | NIET GETEST | P3 | laag | P3 |
| Touchscreen | heel OS | NIET GETEST | P2 | laag | P3 |
| Actieve belasting-stabiliteit | heel OS | idle-only soak | P1 | medio | **P1** |
| Ollama model op zwakke HW | marwana_ai | afhankelijk | P2 | medio | P2 |
| Emulatie x64-python op ARM64 | dev-flow | NIET TESTED | P3 | laag | P3 |

## K. Aanbevolen implementatievolgorde

Voorgestelde F4-indeling **aangepast** op basis van audit:

1. **F4B (first)**: installer/updater arch-detectie + ARM64-build
   pad — **blokkeert** distributie; zonder dit geen 1.0.
2. **F4C**: x64-verificatie van pywebview/pythonnet (CI-build op
   windows-latest) — go/no-go voor whiteboard op x64.
3. **F4D**: actieve belastingstests (app-cycli, whiteboard
   lifecycle, 60min actief) — sluit de idle-soak-leemte.
4. **F4E**: GPU/DPI-rendering matrix (virtueel waar mogelijk).
5. **F4F**: perf_profile fine-tuning obv F4C/D-data.

De volgorde B→C→D→E→F is veiliger dan de voorgestelde volgorde,
omdat installer + x64-whiteboard de twee echte onzekere
 blokkers zijn.

## L. GO/NO-GO voor FASE 4B

**GO** — met twee prioritaire:

1. **F4B moet starten met installer/updater arch-detectie** —
   zonder dit is er geen distributeerbare 1.0 (x64-only Currently).
2. **F4C moet pywebview/pythonnet op x64 verifiëren** — als dit
   faalt heeft x64 geen whiteboard; workaround = browser-fallback
   (reeds aanwezig).

De audit toonde geen structurele architectuurfouten; alle
bevindingen zijn testeerde Gaten of verificatie-punten, geen
harde blockers in de codebase zelf.
EOF

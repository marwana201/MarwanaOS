# HARDWARE_BASELINE — Increment 3.7 Phase A

Verzameld: 2026-12-04 op de **feitelijke testmachine** (de machine
waarop deze sessie draait — `hostname`/screenshot-context
bevestigt: dit IS de Samsung Galaxy Book4 Edge).

## Methode

`platform`/`struct`/`sys` (Python), `Get-CimInstance` (CPU/OS/GPU/
geheugen), `Get-ItemProperty` (WebView2-runtime, DPI),
`pip show`/`find` (native deps + loaders), `tasklist`
(proces-toestand). Geen apparaat-ID's vastgelegd.

## Geverifieerde waarden

| Component | Gemeten | Verwacht (spec) | Match |
|---|---|---|---|
| CPU | Snapdragon X Plus **X1P-42100**, 8-core Oryon | X1P-42100, 8-core | ✅ |
| Architectuur | **ARM64** (`platform.machine()`="ARM64", 64-bit) | ARM64 | ✅ |
| RAM | 15.6 GiB available (~16 GB LPDDR5) | 16 GB | ✅ |
| GPU | Qualcomm **Adreno X1-45** | Adreno X1-45 | ✅ |
| OS | Windows 11 **Home build 26300** | build 26200 | ⚠️ nieuwer (26300 > 26200) |
| Display | **1920×1080 @ 60 Hz**, 1 scherm, Adreno | — | vastgelegd |
| Python | **3.13.14, native ARM64** (`struct.calcsize('P')*8`=64) | — | ✅ native, géén emulatie |
| WebView2 | Runtime **158.0.4370.45** (EdgeUpdate) | — | ✅ aanwezig |
| WebView2Loader | pywebview bundelt `runtimes/win-arm64/native/WebView2Loader.dll` | — | ✅ **native ARM64 loader** |

## Native deps (pip, ARM64-wheels aanwezig)

`pywin32 312`, `pillow 13.0.0`, `pywebview 6.2`,
`customtkinter 6.0.0`, `comtypes 1.5.0`, `pywinauto 0.6.9`.
Alle gebruiken CPython-ARM64-wheels of pure-Python — geen
x64-only binaries aangetroffen in de actieve venv.

## Proces-toestand

`tasklist`: **geen** `python.exe`/`MarwanaOS.exe` actief →
desktop niet draaiend → geen riscover conflicts; verificatie
mag niet-disturbing.

## Architectuur-beoordeling

- **Runtime:** native ARM64 CPython — code is
  architectuur-onafhankelijk Python.
- **GUI:** CustomTkinter (Tkinter) is ARM64-native op Win11;
  WebView2-loader is explicit `win-arm64`.
- **IPC:** localhost HTTP/socket — arch-onafhankelijk.
- **Bewust x64-only sporen:** `core/release_*` asset-gates
  defaulten `expected_architecture="x64"` — dat is **release-
  pipeline**, geen runtime-pad; `SUPPORTED_ARCHITECTURES`
  bevat al `("x64","arm64")` en `release_orchestrator` detecteert
  arm64 uit artefactnaam. Geen runtime-blokkade.
- `ai_catalog.py` is expliciet ARM64-bewust ("Windows ARM64,
  16 GB RAM, ~9 GB heavy-model-drempel").

## Onbeschikbaar / niet gemeten

- GPU-frame-timing, dedicated-VRAM, echte DPI-schaal (LogPixels
  leverde geen waarde → waarschijnlijk 100 %).
- Thermische throttling onder last (niet gemeten).
- Externe monitor: **niet aanwezig** → multi-monitor = niet
  verifieerbaar (zie DISPLAY_AND_SCALING.md).

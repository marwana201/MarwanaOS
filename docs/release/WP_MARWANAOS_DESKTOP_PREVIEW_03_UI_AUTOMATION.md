# WP-MARWANAOS-DESKTOP-PREVIEW-03 · UI Automation

## Onderzochte methoden
| Methode | Resultaat |
|---|---|
| `SendKeys` (WScript.Shell) | **Onbetrouwbaar** — Tkinter/customtkinter-focus niet gegarandeerd; earlier pogingen faalden stil |
| `capwin.ps1` (user32 EnumWindows + CopyFromScreen) | **Werkt** voor capture van bestaande vensters, maar geen element-interactie |
| **`pywinauto` (win32 backend) in `.venv`** | **Gekozen** —-geïnstalleerd, desktop-window enumeratie, `set_focus`, `rectangle`, proces-id filtering |
| Windows UIAutomationClient (.NET via PowerShell) | Lade OK; niet nodig omdat pywinauto volstaat voor HWND-niveau |
| UIA-elementen in Tkinter/CTk | **Beperkt** — CTk-widgets hebben generieke titels (`CTkToplevel`) en minimale UIA-structuur; keyboard-navigatie + hotkeys is de praktischere route |

## PoC-resultaten (`.venv/Scripts/python.exe` + pywinauto)
- **Window detectie: PASS** — preview-exe (pid 11444) toont: `MarwanaOS` shell + 3× `CTkToplevel` + menu/IME-helpers. Pywinauto enumerates all met handles, rects, pid.
- **Activation/focus: PASS** — `set_focus()` werkt; `ImageGrab` capture per-rect werkt (1920×1080 shell + 1328×533 dialog vastgelegd).
- **PID-filtering: PASS** — stale python-processen (oude `python main.py` sessies) werden correct uitgesloten; alleen pid 11444 tellt als preview.
- **App-launch via hotkey (`Alt+a` + typen + Enter): PARTIAL/ONBETROUWBAAR** — palette-opkomst niet bevestigd; geen nieuw venster waargenomen. Tkinter-vensters vereisen waarschijnlijk echte muis-/toetsenbordinteractie op widget-niveau of een app-specifiek launch-mechanisme.
- **Cleanup: PASS** — capturesvector is read-only; geen state gewijzigd.

## Belangrijke bevinding
De preview-exe herbergt app-vensters als `CTkToplevel` zonder eigen window-title — window-title-based detectie volstaat NIET voor app-identificatie. Toekomstige automation moet ofwel (a) app-specifieke IPC/launch API gebruiken, ofwel (b) venster-volgorde/geometry-based mapping, ofwel (c) op UIA--niveau met customtkinter-ondersteuning.

## Herbruikbare testarchitectuur (voorstel)
1. `tests/ui/` map met pywinauto-harness: `connect(pid)` → `wait_window(predicate)` → `activate()` → `assert_visible()` → `capture(path)`.
2. Per-app launch via_command palette: focus shell → `{ALT}a` → type query → `{ENTER}` → wait op nieuw top-level window (rect>200px, != shell handle).
3. Screenshot manifest (JSON) per run: filename, pid, title, rect, language, timestamp.
4. CI-vriendelijk: pytest-marker `@ui` zodat headless CI ze overslaat.

## Status
- Detectie/activatie/capture van **bestaande** vensters: **PASS** (3+ windows).
- Openen van apps vanuit shell: **NOT SOLVED** — vereist volgende iteratie (app-launch API of dieper UIA).
- Dit is een bruikbare basis, geen volledige framework-herschrijving.

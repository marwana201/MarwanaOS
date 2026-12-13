# Screenshot manifest — MarwanaOS preview 1.0.0-preview.1

Doelmap: `docs/release/desktop_preview_screenshots/` — alle captures komen van de echte preview-exe (`dist_preview/MarwanaOS/MarwanaOS.exe`), geen mockups.

**WP-PREVIEW-05 update:** alle app-captures zijn herhaald met **geïsoleerde testprofielen** (`MARWANAOS_DATA_DIR=%TEMP%\moscap_{en,nl}`) — thus zijn ze immuun voor gelijktijdige writes van andere MarwanaOS-processen enONTTREKKEN ze de echte gebruikersdata niet. Vensters zijn per run precies één voor één geopend, naar voren gebracht, getiteld geverifieerd (PID + window title) en vastgelegd.

| Bestand | Taal | Onderdeel | Resolutie | Methode | Status |
|---|---|---|---|---|---|
| `en/desktop_shell.png` | EN | Desktop Shell | 1920×1080 | pywinauto+ImageGrab, vast PID | VERIFIED — titel `MarwanaOS`, geen widgets (lege staat,Zie PREVIEW_02) |
| `en/desktop_shell_1920.png` | EN | Desktop Shell | 1920×1080 | pywinauto+ImageGrab (oudere run) | SUPERSEDED door desktop_shell.png |
| `en/dialog_capture.png` | EN | Onbekend dialog (CTkToplevel 1328×533) | 1328×533 | pywinauto+ImageGrab | CAPTURED — identificatie ONBEPAALD |
| `en/app_settings.png` | EN | Settings (incl. Feedback & Support card in home-sectie) | 1175×825 | AUTOOPEN + PID/title verify | VERIFIED — titel `MarwanaOS // SETTINGS` |
| `en/app_mathstudio.png` | EN | Math Studio | 1920×1005 | AUTOOPEN + PID/title verify | VERIFIED — titel `MarwanaOS // MATH STUDIO` |
| `en/app_whiteboard.png` | EN | Whiteboard (aparte exe, eigen PID) | 1800×1102 | AUTOOPEN + title verify | VERIFIED — titel `MarwanaOS Whiteboard` |
| `en/app_connected.png` | EN | Connected (auth-gate, geen login) | 1475×950 | AUTOOPEN + title verify | VERIFIED — auth-gate is verwachte toestand |
| `en/app_chat.png` | EN | MARWANA CHAT → 'MarwanAI' webvenster | 1600×1000 | AUTOOPEN + title verify | NOT TESTED — IN DEVELOPMENT (buiten scope WP-05) |
| `nl/desktop_shell.png` | NL | Desktop Shell | 1920×1080 | pywinauto+ImageGrab, vast PID | VERIFIED — lege widget-state |
| `nl/app_settings.png` | NL | Settings (incl. Feedback & Support) | 1175×825 | AUTOOPEN + PID/title verify | VERIFIED — titel `MarwanaOS // INSTELLINGEN` |
| `nl/app_mathstudio.png` | NL | Math Studio | 1920×1005 | AUTOOPEN + PID/title verify | VERIFIED — titel `MarwanaOS // MATH STUDIO` |
| `nl/app_whiteboard.png` | NL | Whiteboard (aparte exe) | 1800×1102 | AUTOOPEN + title verify | VERIFIED — titel `MarwanaOS Whiteboard` |
| `nl/app_connected.png` | NL | Connected (auth-gate) | 1475×950 | AUTOOPEN + title verify | VERIFIED — auth-gate is verwachte toestand |
| `nl/app_chat.png` | NL | MARWANA CHAT → 'MarwanAI' | — | AUTOOPEN | NOT TESTED — IN DEVELOPMENT |

## Feedback & Support
De Feedback & Support-card resides in de **home-sectie van Settings** (`apps/settings.py::build_home` → `_open_feedback`). Hij staat in de eerste viewport van het Settings-venster; een aparte scroll-capture was niet nodig/herhaalbaar. De card is Included in `app_settings.png` (EN+NL). 8 categorieën, `mailto:MarwanaOS@outlook.com`-draft met URL-encoded subject/body, kopieer-adres fallback — code-verified; mail wordt nooit automatisch verzonden (vereist expliciete klik).

## Verwijderde bestanden (vervangen door schone isolated captures)
- `en/app_MarwanaOS____INSTELLINGEN.png`, `en/app_MarwanaOS____MATH_STUDIO.png` (oude niet-geïsoleerde captures)
- `nl/app_MarwanaOS____INSTELLINGEN.png`, `nl/app_MarwanaOS____MATH_STUDIO.png`, `nl/app_Bètatest.png`

## Regels
- Geen persoonlijke data, geen foutmeldingen, geen dev-tools.
- Toekomstige captures: ALTJD `MARWANAOS_DATA_DIR` op een eigen testprofiel + AUTOOPEN voor één app tegelijk.

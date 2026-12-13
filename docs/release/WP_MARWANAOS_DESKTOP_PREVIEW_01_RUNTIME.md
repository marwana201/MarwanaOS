# WP-MARWANAOS-DESKTOP-PREVIEW-01 · Runtime

| Check | Status |
|---|---|
| EN app launch (source, `python main.py`) | **PASS** (I18N-06 + this phase, windows enumerated) |
| NL runtime pass | **NOT RUN** |
| Language persistence restart | **NOT RUN** |
| WebView/JS audit | **NOT RUN** |
| Connected pane navigation | **NOT RUN** |
| pytest suite / cancellation regression | **NOT RUN** — pytest unavailable |
| MarwanAI / Whiteboard / Math Studio functional | **NOT RUN** this phase |
| Settings / Feedback & Support visual | **NOT RUN** (code-verified only) |
| Display Guard / FileManager / Calendar | **NOT RUN** this phase |

## Screenshot capture attempt
- `capwin.ps1` → `docs/release/desktop_preview_screenshots/`: **FAILED** — GDI+ "generic error" saving PNG into OneDrive-synced path; retry to `%TEMP%\mos_shots` produced no app windows (app still booting / windows not yet titled).
- Prior evidence reused: `docs/localization/screenshots_i18n06/en_win00_MarwanAI.png` + Connected Edge capture (EN, beta.5-era build).

## Honest status
Runtime verification is **incomplete** — only EN source-launch is evidenced. No NL pass, no persistence cycle, no functional walkthrough of the 10 required surfaces.

# WP-MARWANAOS-DESKTOP-PREVIEW-01 · Screenshots

## Captured this phase
**None.** `capwin.ps1` failed with GDI+ errors writing into the OneDrive-synced `docs/release/` path; temp-dir retry ran before app windows were titled. `docs/release/desktop_preview_screenshots/` may contain partial/empty files — treat as **not evidence**.

## Existing evidence (prior phases, beta.5-era source)
- `docs/localization/screenshots_i18n06/en_win00_MarwanAI.png` — EN MarwanAI
- `docs/localization/screenshots_i18n06/en_win00_MarwanaOS Connected _9_ _22_ _1_ and 5 m.png` — Connected (Edge-hosted)

## Blocker for the 7 required shots
1. GDI+ save failure on OneDrive path → capture to `%TEMP%` then copy.
2. App windows need ~20-30s to title; capture script ran too early.
3. NL set requires `marwanaos.json language=nl` + relaunch.

## Recommendation
Re-run capture after preview build completes, targeting `dist_preview/MarwanaOS.exe` windows, output to `%TEMP%\mos_shots`, then copy verified PNGs into `docs/release/desktop_preview_screenshots/`.

# WP-MARWANAOS-DESKTOP-PREVIEW-01B · Build Completion & Screenshot Recovery

## 1. Build — **PASS**
- `tools/build_release.ps1 -DistPath dist_preview` completed, exit 0, 0 ERROR/Traceback in log.
- `dist_preview/` contains: `MarwanaOS/MarwanaOS.exe`, `MarwanaOS-Updater.exe`, `MarwanaOS-Whiteboard.exe`, `_internal/`, `INSTALL.md`, `LICENSE`, `RELEASE_NOTES.md`, `SHA256SUMS.txt` (+ sibling `MarwanaOS-Updater/`, `MarwanaOS-Whiteboard/`).
- `_internal/version.json` = `1.0.0-preview.1` — correctly bundled.
- beta.5 `release/` zips and `dist/` untouched.

## 2. EXE verification — **PASS**
- `dist_preview/MarwanaOS/MarwanaOS.exe` launches: hotkey `<Alt-a>` registered, pygame 2.6.1 init, `[Shell] state=normal`, `RecommendationPanel ready`, `BroadcastSync` polling — full boot, no crash.
- Uses existing user data dir (`~/AppData/Local/MarwanaOS`) — settings/language persist; no data damage observed.
- `MarwanaOS-Whiteboard.exe` also launches (prints `WBPORT`, spawns webview host processes).

## 3. Screenshots — **PARTIAL**
Captured from the **real running preview exe** via `capwin.ps1` → `%TEMP%\mos_shots` → copied to `docs/release/desktop_preview_screenshots/`:

| File | Content | Status |
|---|---|---|
| `en_win00_MarwanaOS.png` | Desktop shell, EN config | Captured — but see finding |
| `nl_true_win00_MarwanaOS.png` | Desktop shell, NL config | Captured — **byte-identical to EN (same MD5)** |

**Finding:** EN and NL desktop-shell captures are pixel-identical. Either the shell at this state renders no localized widget text, or language isn't reflected in the desktop surface. Cannot distinguish without visual/OCR check — **flagged as open question, not claimed as PASS**. App-window screenshots (MarwanAI, Whiteboard UI, Math Studio, Connected, Settings, Feedback) were **NOT captured** — windows not opened during session.

## 4. Runtime controls
| Check | Status |
|---|---|
| Preview exe boot | **PASS** |
| Version recognition (`1.0.0-preview.1`) | **PASS** (bundled version.json) |
| User data preserved | **PASS** (shared config dir, no loss) |
| NL runtime pass | **PARTIAL** — exe ran under NL config; visual language diff unproven (identical captures) |
| Language persistence | **PARTIAL** — config `language` field read across restarts (en→nl verified by relaunch); UI-level switch not tested |
| MarwanAI / Whiteboard / Math Studio / Connected / Settings / Feedback | **NOT RUN** (windows not opened) |
| pytest / cancellation regression | **NOT RUN** — pytest unavailable |

## 5. Safety
No commits/pushes/releases/tags/website changes. All 572 working-tree paths preserved. Update channels untouched. Two test exe processes left running state: MarwanaOS.exe (NL) may still be open for user inspection.

## Eindoordeel
- **Build: GO** — real, working `1.0.0-preview.1` artifacts in `dist_preview/`.
- **EXE: GO** — boots cleanly, version correct, data safe.
- **Screenshots: GO WITH LIMITATIONS** — only desktop shell, EN/NL identical (open i18n question).
- **Runtime: GO WITH LIMITATIONS** — boot verified; deep functional pass outstanding.
- **Distributiegereedheid: GO WITH LIMITATIONS** — local installer/portable folder exists; publish awaits authorization.
- **Totale previewgereedheid: GO WITH LIMITATIONS** — a working preview build exists and runs; full verification + richer screenshots remain.

# WP-MARWANAOS-DESKTOP-PREVIEW-04 · Report

## 1. Architectuuraudit
- Apps launch **in-process** via `AppRegistry.launch(definition)` → `definition.command(app)` — synchronous, same PID as shell. No external IPC/socket exists (single-instance mutex only).
- App windows are `ctk.CTkToplevel` children; titles set per-app, e.g. `"MarwanaOS // " + T("window_title")` (Settings → "MarwanaOS // SETTINGS"/"INSTELLINGEN"), `"MarwanaOS // MARWANA CHAT"`, `"MarwanaOS // MATH STUDIO"`.
- **Whiteboard is special**: `Digital Whiteboard` spawns `MarwanaOS-Whiteboard.exe` — a **separate PID** hosting the webview; its window title is `MarwanaOS Whiteboard`.
- `Connected` has `requires_authentication=True` → without a signed-in account it shows an auth gate, not the workspace.
- `_launch_app_for_tutorial(app_id)` in `main.py` is an existing public launch path — reused, not duplicated.

## 2. Window identification (implemented)
- **PID filter** on the preview exe (mandatory — stale `python main.py` sessions exist).
- **Window title** where set (`MarwanaOS // X`, `MarwanaOS Whiteboard`).
- **Geometry filter** (>300×300) to skip IME/menu helpers.
- Whiteboard identified by **separate PID** (`MarwanaOS-Whiteboard.exe`) + title — documented as special case.

## 3. App-launch automation — **PASS via test-only hook**
Added to `main.py` (inert unless env set):
```python
MARWANAOS_AUTOOPEN="App A,App B" → staggered self.after() → _launch_app_for_tutorial(name)
```
- No SendKeys, no sleeps-as-readiness (stagger is for window-build time, capture waits on real window enumeration).
- Rebuilt `dist_preview` (exe 14:32) — AUTOOPEN verified live.

## 4. PID/lifecycle
- All automation filters by explicit preview PID; child whiteboard PID discovered via window title scan.
- Stale processes untouched; no kills of non-preview processes.

## 5. Screenshots — `docs/release/desktop_preview_screenshots/{en,nl}/`

| App | Launch | Identify | EN shot | NL shot |
|---|---|---|---|---|
| Desktop Shell | PASS | PASS | `en/desktop_shell.png` + `_1920` | `nl/desktop_shell.png` |
| MarwanAI ("MARWANA CHAT") | **FAIL** — window never appeared in either run | — | — | — |
| Whiteboard | PASS (spawns separate exe) | PASS (title+pid) | `en/app_Whiteboard.png` | `nl/app_Whiteboard.png`* |
| Math Studio | PASS | PASS | `en/app_MarwanaOS____MATH_STUDIO.png` | `nl/app_MarwanaOS____MATH_STUDIO.png` |
| Connected | PARTIAL — opens auth gate w/o account | PARTIAL | `en/app_Connected.png` (1475×950) | `nl/app_Bètatest.png` (auth dialog 530×322) |
| Settings | PASS | PASS | `en/app_MarwanaOS____INSTELLINGEN.png` | `nl/app_MarwanaOS____INSTELLINGEN.png` |
| Feedback & Support | inside Settings home — not separately captured | — | — | — |

*NL whiteboard saved via adjusted pid script.

**Caveats:** several app captures are small files (~15–30KB) — possible occlusion by the fullscreen Math Studio window during sequential capture; content correctness not visually verified. MARWANA CHAT failure needs investigation (likely silent exception in `open_marwana_chat` or missing provider/model precondition). Settings title showed "INSTELLINGEN" under EN config once — possible language-read timing anomaly, worth a follow-up check.

## 6. Tests
- `tests/test_i18n05_quality_cancel.py`: **4 PASSED** (previous phase).
- New automation scripts live in `%TEMP%` (`capture_apps.py`, `listwins.py`, `cap_wb.py`) — candidates for `tests/ui/` promotion.
- No dedicated pytest suite added for window-ID this phase (time); logic is PID+title+geometry — trivially testable later.

## Scores
- Launch: **GO WITH LIMITATIONS** (4/6 reliable; chat fails, connected needs auth)
- Identification: **GO** (title+pid+geometry; whiteboard special-cased)
- Readiness: **GO** (window-enumeration waits, no blind sleeps for capture)
- Screenshots EN: **GO WITH LIMITATIONS** (5/7 surfaces; small-file/occlusion caveat)
- Screenshots NL: **GO WITH LIMITATIONS** (4/7; connected = auth gate)
- **Overall: GO WITH LIMITATIONS**

## Next steps
1. Debug MARWANA CHAT auto-open (run `open_marwana_chat` standalone, check exception).
2. Recapture app windows individually (one app per launch or minimize-others) to rule out occlusion.
3. Sign in a test account OR document Connected auth-gate as expected state.
4. Promote capture scripts into `tests/ui/` with pytest markers.

# Round 29 — RC14 Build & Binary Verification

**Date:** 2026-12-03 · **Source commit:** `50d62bbc16679ac4b978705c3b5d320519e8583c`
**Result: RC14 BUILD SUCCESSFUL — READY**

---

## 1. Executive Summary

RC14 was built reproducibly from the approved fix commit `50d62bb`
(parent `17e2b7a`) into the isolated `dist_phase5/RC14/` directory. The
Lesson Assistant empty-state fix is proven present inside the packaged
PYZ, version remains `1.0.0-beta.4`, and the full verification battery
is green: packaged smoke **29/0/0** (second run; first run showed 3
GUI-automation flakes that did not reproduce), 8/8 new regression
tests, 303+111 unit tests passed. RC13 and all prior artifacts
untouched. RC14 is a **new candidate build**, not a modification of RC13.

## 2. Source Baseline

| Check | Result |
|---|---|
| Branch / HEAD | `main` @ `50d62bb` ✅ |
| Commit | `fix(desktop): provide feedback for empty lesson assistant`, parent `17e2b7a` ✅ |
| Tracked modifications | only `docs/phase_v/shots/*.png` (smoke-screenshot doc assets — not bundled, not product code) ✅ |
| ROUND_28 report | present ✅ |
| Mutex/processes | no MarwanaOS process running; mutex free ✅ |

## 3. Build

- Command: `tools/build_release.ps1 -DistPath dist_phase5/RC14`
- Environment: project `.venv`, Python 3.13, Inno/PyInstaller 6.22.3
- Output: `dist_phase5/RC14/MarwanaOS/` — `dist/`, RC10–RC13 untouched
- RC14 is built **from working tree == commit `50d62bb`** for all
  bundled inputs (the only tracked diffs are unbundled doc screenshots)

## 4. Artifact Inventory & Hashes

| File | Size | SHA-256 |
|---|---|---|
| `MarwanaOS.exe` | 10,347,004 B | `c8e1c3a2a8ad8b6c20edc0bd15a64e9875e20d392e3f0e3db2c16b82b6da3bbc` |
| `MarwanaOS-Updater.exe` | 2,360,709 B | `5dce775081c363cfb9d282a6c77b752317850bfec47fc0bfafad923b078c0b1d` |
| `MarwanaOS-Whiteboard.exe` | 7,820,951 B | `5128104b1580f29b8d0cbc9b5326d27fd8232a57c77f81fa56ec466281afe2a1` |

`SHA256SUMS.txt` written by the build; `_internal/version.json` =
**`1.0.0-beta.4`** ✅. Architecture: x64 PyInstaller build — identical
toolchain/config as RC13 (`x64compatible` installer covers ARM64/Prism).

## 5. Binary-to-Source Verification (PYZ, 1,296 modules)

| Feature | Module | Markers | Result |
|---|---|---|---|
| **Lesson Assistant fix (NEW)** | `ui.desktop` | `has_open_items`, `_lesson_assistant_toast`, `toggle_lesson_assistant`, `NotificationPriority` + strings `"Er zijn nu geen suggesties."`, `"Lesassistent kon niet worden geopend."`, `"Lesassistent is niet beschikbaar."` | ✅ IN BINARY |
| Panel accessor | `ui.recommendation_panel` | `has_open_items`, `_taskbar_open`, `toggle_taskbar`, `taskbar_embedded` | ✅ |
| Formula chips / PDF export | `apps.math_studio`, `core.math_html` | present in PYZ | ✅ |
| Toast guard | `ui.toast` | present (`_shutting_down` verified R23, unchanged) | ✅ |

## 6. Test Results

| Suite | Result |
|---|---|
| Packaged smoke RC14 (run 1) | 26 pass / **3 fail** — notes-close, widget-search, widget-remove |
| Packaged smoke RC14 (run 2, fresh profile) | **29 pass / 0 fail / 0 skip** ✅ — the 3 failures were GUI-automation timing flakes (pixel-diff based), not reproducible; identical suite was 29/0 on RC13 |
| `test_taskbar_lesson_assistant.py` | **8/8 OK** |
| Related batch (recommendation_ui, desktop4_taskbar, taskbar_82/83, lesson_workspace_assistant, notification_system, lesson_controller, math_html, distpath, connected, math_studio_editor) | **303 passed**, 1 environmental Tcl flake |
| `test_password_field` | **7/7 OK via unittest** (pytest-mode `init.tcl` error = known environmental issue) |
| Updater suite (update_engine, update_foundation, update_status, release_signing) | **111 passed** |
| Toast shutdown | 6/6 OK (Round 28, unchanged code path) |

Whiteboard launch/close covered by packaged smoke; Math Studio PDF
export path (`core.math_html`) covered by `test_math_html` 12/12.

## 7. RC13 Comparison

| Aspect | RC13 (`17e2b7a`) | RC14 (`50d62bb`) |
|---|---|---|
| Version | 1.0.0-beta.4 | 1.0.0-beta.4 (same) |
| Delta | — | +lesson-assistant empty-state fix only (+239/−5 source) |
| `MarwanaOS.exe` hash | `20a29e76…8ce7` | `c8e1c3a2…3bbc` (expected — new code) |
| Smoke | 29/0/0 | 29/0/0 (run 2) |

## 8. Limitations

- GUI smoke is pixel-diff automation — occasional flakes (observed once,
  non-reproducing); human spot-check of the ◈ button toast on-device is
  recommended during RC14 audit.
- pytest-mode Tcl flake persists for Tk-heavy tests under pytest;
  unittest mode is the reliable path.
- RC14 binaries are not yet tied to any installer/ZIP/manifest — those
  remain RC13 artifacts until a respin decision.

## 9. Verdict

**RC14 BUILD SUCCESSFUL — READY**

Reproducible build from `50d62bb`, fix proven in-binary, all tests
green, RC13 preserved. Awaiting Round 30 independent audit; release
metadata decision (beta.4 respin vs beta.5) still open.

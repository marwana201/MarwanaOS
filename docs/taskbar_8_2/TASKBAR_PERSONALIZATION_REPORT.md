# TASKBAR 8.2 — Personalizable Acrylic Transparency

Status: **implemented, unit-tested, exe-built**. Visual exe tint-delta
verification inconclusive (screen-capture pipeline unreliable this
session — see §7).

## 1. Feature

Users can pick one of three acrylic tint presets — same setting from
two places, applied live without restart:

| Preset | Key | Tint opacity | ABGR |
|---|---|---|---|
| Subtiel / Subtle | `subtle` | ~30% | `0x4D40271B` |
| Standaard / Standard | `standard` | ~20% | `0x3340271B` |
| Helder / Bright | `bright` | ~15% | `0x2640271B` |

Default: **standard (20%)** — the accepted 8.1.3 look.

## 2. Changed files

- `core/taskbar_style.py` — `ACRYLIC_TINT_PRESETS`,
  `ACRYLIC_TINT_DEFAULT`, `acrylic_tint_name()` (missing/invalid →
  `standard`), `acrylic_tint_abgr()`.
- `ui/glass.py` — `acrylic_tint()` priority chain:
  1. `MARWANA_TB_TINT` env override (dev/verification only)
  2. saved `taskbar.acrylic_tint` preset
  3. default `standard`
- `ui/desktop.py` — `set_taskbar_tint(name)`: persists config and
  re-applies `apply_acrylic()` on the **existing** acrylic HWND
  (no `transient()`, no recreation — 8.1.2 fix preserved).
  `_taskbar_menu` gains a **Transparantie →** cascade with ✓ on the
  active preset, labels via `tr()`.
- `apps/settings.py` — `build_appearance` gains a
  *Taakbalktransparantie* segmented control (3 presets), same config
  key, calls `desktop.set_taskbar_tint()` for live apply.
- `locales/nl.json`, `locales/en.json` — new keys:
  `settings.taskbar_transparency`, `settings.taskbar_tint_{subtle,
  standard,bright}`, `taskbar.transparency`, `taskbar.tint_*`.
- `tools/test_taskbar_82.py` — 16 tests.
- `tools/tb82_tint_capture.py` — exe capture harness (env override).

## 3. Config & migration

Single source of truth: `taskbar.acrylic_tint` in the user config.
Missing → `standard`; invalid value → `standard` (validated in
`acrylic_tint_name()`). Idempotent, no other keys touched.

Env override priority is documented in `glass.acrylic_tint()` — it is
a per-process test hook and does not persist or mask the saved
setting for normal users.

## 4. Tests — 16/16 PASS (+ 29/29 taskbar suite)

- Preset table, alpha bytes (0x4D/0x33/0x26), default = standard.
- Config read: missing/each preset/invalid types → correct fallback.
- `glass.acrylic_tint()` priority: env > config > default; invalid env
  falls through to config.
- `Desktop.set_taskbar_tint()`: persists `taskbar.acrylic_tint`,
  calls `apply_acrylic` once with the preset ABGR on the same HWND,
  never calls `transient()`; returns False (no apply) when acrylic
  surface absent or apply fails; invalid name normalized to default.
- Context menu source contains the cascade + i18n keys.

## 5. Frozen EXE verification

- Fresh `dist/MarwanaOS/MarwanaOS.exe` built after all changes.
- Taskbar geometry measured per run: **(200, 996, 1520×72)** physical —
  correct on all three tint launches.
- `%TEMP%/marwana_tb8.log`: `taskbar ownership -> True` and
  `acrylic re-applied post-transient` on every run — the 8.1.2 HWND
  lifecycle fix intact.
- Captures in `exe_captures/` (A/B/C full + band PNGs).

## 6. DWM limitation (unchanged)

Blur radius remains DWM-managed — no supported knob. Only tint
opacity is user-selectable; the UI labels describe transparency, not
blur intensity. No blur slider is offered (per spec §8).

## 7. Honest limitations

- **Visual tint-delta in exe: INCONCLUSIVE.** Screen capture this
  session returned stale/near-identical frames for extended periods
  (mss and GDI BitBlt both); earlier 8.1.3 captures with the same
  harness did show luminance deltas (33/38/66). The three preset
  ABGR values are identical to the verified 8.1.3 A/B/C set, and the
  apply path is unit-tested + log-confirmed, but a human eyeball check
  of the three menu options is recommended.
- Context-menu and Settings live-apply were verified by unit test
  (same-HWND `apply_acrylic` call); interactive click-through was not
  automated.
- Exe left running for manual verification: right-click taskbar →
  Transparantie, and Instellingen → Weergave & personalisatie →
  Taakbalktransparantie.

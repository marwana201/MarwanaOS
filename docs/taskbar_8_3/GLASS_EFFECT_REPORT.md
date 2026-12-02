# TASKBAR 8.3 — Glass Effect Selection

Status: **implemented, unit-tested, exe-built and running** (pid
22832 at verification time). Visual A/B judgement of the two effects
still requires human eyes — see §7.

## 1. Technical feasibility — what was actually possible

The taskbar acrylic surface is a transparent Tk toplevel whose blur
comes from `SetWindowCompositionAttribute(WCA_ACCENT_POLICY)` on the
root HWND. The `ACCENT_POLICY.AccentState` field selects the DWM
composition method. Two **genuine** DWM backdrop-blur states exist for
this window configuration:

| Effect | AccentState | Character |
|---|---|---|
| `acrylic` (default) | 4 — `ACCENT_ENABLE_ACRYLICBLURBEHIND` | Modern acrylic: tinted, slight noise/grain, current accepted look |
| `frosted` | 3 — `ACCENT_ENABLE_BLURBEHIND` | Classic blur: softer, milkier, more diffuse — no extra tint noise |

Both are **real DWM backdrop blur**, not simulated. Frosted is NOT a
fake blur and NOT just a different tint — it is a different Windows
composition pipeline. Honest limitation: Windows exposes no
blur-radius knob for either; the visual difference is the blur
kernel/character DWM applies, plus how the tint composits over it.

`DWMWA_SYSTEMBACKDROP_TYPE` (Mica/Acrylic backdrop APIs) was already
found unusable on `-transparentcolor` Tk windows in 8.1.2
investigation — not retried.

## 2. Configuration

New key `taskbar.glass_effect` ∈ {`acrylic`, `frosted`}, default
`acrylic`. Independent of `taskbar.acrylic_tint` — any combination is
valid (e.g. frosted + Helder). Missing/invalid → `acrylic`; tint
settings are never touched by effect changes.

## 3. Changed files

- `core/taskbar_style.py` — `GLASS_EFFECTS` {acrylic:4, frosted:3},
  `glass_effect()`, `glass_effect_state()`.
- `ui/glass.py` — `apply_acrylic(win, abgr, accent_state=...)`;
  `ACCENT_ACRYLIC`/`ACCENT_BLURBEHIND` constants; docstring states both
  are real DWM blur.
- `ui/desktop.py` — `set_taskbar_effect(name)` (persist + re-apply on
  existing HWND, no transient); all three `apply_acrylic` call sites
  (creation, post-transient re-apply, tint change) now pass the
  configured `accent_state`; context menu restructured:
  Transparantie → {Intensiteit presets} + Glaseffect → {Acrylic Blur,
  Soft Frosted Glass} with ✓ marks, all via `tr()`.
- `apps/settings.py` — "Glaseffect" segmented control under the
  transparency section.
- `locales/nl.json`, `locales/en.json` — `settings.taskbar_glass_effect`,
  `settings.taskbar_effect_{acrylic,frosted}`, `taskbar.glass_effect`,
  `taskbar.effect_{acrylic,frosted}`.
- `tools/test_taskbar_83.py` — 13 tests; `tools/test_taskbar_82.py`
  updated for the new `accent_state` kwarg.

## 4. Live apply semantics

`set_taskbar_effect()` writes config then calls `apply_acrylic()` on
the **same** `_taskbar_win` HWND with the new AccentState — swapping
the accent policy is an in-place DWM update; no HWND recreation, no
`transient()`, owner/z-order/geometry untouched. Returns False (config
still saved) when the acrylic surface isn't active.

## 5. Tests — 37/37 PASS (13 new + 24 existing taskbar)

- Migration: missing/invalid `glass_effect` → `acrylic`.
- Effect↔tint independence verified.
- `set_taskbar_effect` persists correct value, passes AccentState 3/4,
  normalizes invalid input, returns False without acrylic surface,
  never calls `transient()`, keeps same HWND.
- `set_taskbar_tint` preserves the active effect (regression guard).
- Menu + settings source checks.

## 6. Frozen EXE verification

- Fresh build after all changes; `dist/MarwanaOS/MarwanaOS.exe`.
- Running instance: taskbar measured **(200,996) 1520×72 physical**
  (1216×58 logical @125%); `taskbar ownership -> True`; `acrylic
  re-applied post-transient` in `%TEMP%/marwana_tb8.log`.
- An earlier launch attempt was blocked by a stray `python main.py`
  source-run holding the single-instance mutex — killed, not a code
  issue.

## 7. What still needs human eyes

The six screenshot matrix (acrylic/frosted × subtiel/standaard/helder)
could not be reliably captured this session — the screen-capture
pipeline returned stale frames for long stretches (same issue as 8.2).
The exe is running now: **right-click the taskbar → Transparantie →
Glaseffect** to compare Acrylic Blur vs Soft Frosted Glass live, then
cycle Intensiteit. Expected: frosted looks milkier/softer with less
blue grain; acrylic keeps the current accepted look. If frosted reads
as identical or worse, revert default via `taskbar.glass_effect:
"acrylic"` — already the default, so no action needed unless changed.

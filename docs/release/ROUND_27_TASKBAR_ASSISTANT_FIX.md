# Round 27 — Taskbar Lesson Assistant Empty-State Fix

**Date:** 2026-12-03 · **Baseline:** `main` @ `17e2b7a` (+ this fix, uncommitted)
**Scope:** targeted bugfix only — no release actions

---

## 1. Exact Cause (confirmed)

The `◈` taskbar button is `Desktop.lesson_button` →
`toggle_lesson_assistant()` → `RecommendationPanel.toggle_taskbar()`.

`toggle_taskbar()` flips `_taskbar_open` to `True`, but `_render()`
(`ui/recommendation_panel.py`) immediately executes:

```python
if not items:
    self._taskbar_open = False
    self._hide()
    return
```

With zero open recommendations — the normal state outside lesson
context — the toggle is silently reverted: **no window, no feedback**.
The functionality itself (RecommendationPanel + adapter +
LessonController) exists and works; the button was correct but felt
dead. Exceptions were additionally swallowed by a bare
`except Exception: pass`.

## 2. Changed Files

| File | Change |
|---|---|
| `ui/recommendation_panel.py` | +`has_open_items()` accessor (5 lines) |
| `ui/desktop.py` | import `Notification*` types; rewrote `toggle_lesson_assistant()`; added `_lesson_assistant_toast()` helper |
| `tools/test_taskbar_lesson_assistant.py` | **new** — 8 regression tests |

No other taskbar buttons, panels, or UI touched. RC13, installer, ZIP,
and manifest untouched.

## 3. Implementation

- `has_open_items()` → `bool(self._items())` — reuses the adapter's
  existing item cache; no new engine calls.
- `toggle_lesson_assistant()` now:
  - `rp is None` → toast "Lesassistent is niet beschikbaar."
  - `not has_open_items()` → toast **"Lesassistent — Er zijn nu geen
    suggesties."** and returns (no toggle, no window)
  - items present → unchanged path (`_close_sibling_panels("lesson")`
    + `toggle_taskbar()`)
  - exception → logged via `core.logger` (`desktop` channel,
    WARNING) **and** toast "Lesassistent kon niet worden geopend." —
    no longer silent
- `_lesson_assistant_toast()` builds a `Notification` and calls
  `toast_manager.show_toast()` **directly** — bypasses
  `notification_service.notify()`, so nothing enters notification
  history; `persistent=False`, `priority=low` (~3 s auto-dismiss).

## 4. Test Results

| Suite | Result |
|---|---|
| `tools/test_taskbar_lesson_assistant.py` (new) | **8/8 OK** — empty→toast, items→toggle, panel-None→toast, exception→log+toast, no history pollution, empty-panel-stays-closed contract |
| Related regression batch (lesson_recommendation_ui, desktop4_taskbar, taskbar_82/83, lesson_workspace_assistant, notification_system, lesson_controller) | **180 passed** |
| `test_toast_shutdown` (unittest) | **6/6 OK** |

## 5. Regressions

None observed. Existing contract preserved: empty panel still never
opens a window (`_render` reset untouched); badge/count behavior
unchanged; sibling-panel policy unchanged.

## 6. Release Impact

This is a **post-`17e2b7a` source change** — RC13 does NOT contain it.
The fix is documented as a beta.4 release-correction candidate. To ship
it requires: commit (authorized separately) → **RC14 rebuild** →
re-verification → re-signing of `updater_manifest.json` (asset hashes
change) → installer rebuild. Alternatively it can ride a later beta if
timing prefers — decision belongs to the release owner.

**No commit, no build, no signing performed. Stopped per instructions.**

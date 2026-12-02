# INCREMENT 6 — Screenshot Report

## Harness

`tools/aurora_capture.py` — launches the real `create_desktop()` path
(same as `main.py` minus boot/auth/hotkeys) in an **isolated temp
profile** (`MARWANAOS_DATA_DIR`), so the user's real config/layout is
never touched. Captures only the app window via `PIL.ImageGrab` with
DPI scaling; `pump()` keeps Tk events flowing (wallpaper scaling,
animations, panel timers are all `after()`-driven).

## Captures (all real GUI, 1920×1044 @125% DPI)

| File | Content | Verified |
|------|---------|----------|
| 01_desktop_empty.png | Clean desktop, no widgets | wallpaper + greeting + glow |
| 02_desktop_widgets.png | Starter preset applied | post-fix: all 6 widgets at intended rects |
| 03_start_menu.png | Start menu open | `is_open()=1`, bottom-left panel |
| 04_quick_settings.png | Quick Settings open | `is_open()=1`, bottom-right |
| 05_notification_center.png | Notification Center | `is_open()=True`, top-right |
| 06_window_overview.png | Window Overview | empty state (no managed windows) |
| 07_taskbar_compact.png | Density=compact | shorter capsule |
| 07_taskbar_spacious.png | Density=spacious | taller capsule |
| 08_editor.png | Desktop editor | toolbar + selection chrome |

## Inspection method — honest limitation

The reviewing model **cannot display images**. Inspection used:
luminance ASCII renderings, region pixel statistics, dominant-color
analysis, and before/after diffs. This catches structural defects
(missing wallpaper, clipped taskbar, dead panels, wrong colors) but
NOT aesthetic quality. The PNGs are the evidence for human review.

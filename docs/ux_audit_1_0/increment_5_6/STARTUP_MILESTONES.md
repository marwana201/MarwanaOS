# Startup Milestones — code path (current source)

```
Popen (M0)
 └─ PyInstaller bootloader + embedded Python init      (~0.5-1s est.)
 └─ module imports (main.py top-level)                 ~0.41s (5.0 measured)
 └─ MarwanaOS.__init__
     ├─ DPI awareness, CTk root, withdraw
     ├─ AppRegistry, AnimationEngine, AIRuntimeManager (bg)
     ├─ ShortcutManager, load_config (text_scale)
     └─ create_boot_screen → BootController.start()
          ├─ AWAKENING 1400ms + MOMENTUM 2200ms
          ├─ 5 status steps × 500ms = 2500ms
          ├─ IDENTITY 1800ms + TRANSITION 1600ms
          └─ planned total ≈ 9500ms  ← DOMINANT, deliberate
 └─ start_desktop(): create_desktop(...)               (desktop build)
 └─ first <Map> / after(1200) → write_boot_marker      (M5 marker)
 └─ after(3000) startup checks, tutorial eval (bg)
```

## Interpretation

- Marker ≈ process spawn + imports + __init__ + **9.5s planned
  animation** + desktop construction + ~1.2s fallback delay.
- Observed 12.0–14.9s ⇒ non-animation overhead ≈ 2.5–5.4s
  (spawn + imports + init + desktop build), consistent with
  ARM64 + PyInstaller cold-ish cache.
- Desktop construction happens UNDER the boot overlay
  (`prepare_desktop` during animation) — overlaps animation,
  so it may not add wall time unless it exceeds ~9.5s.

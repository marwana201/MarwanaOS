# MS-06ae — Import-Time Census Results

Command (dev venv, unfrozen, warm FS cache):

```
.venv/Scripts/python.exe -X importtime -c "import main" 2> importtime.txt
```

375 import records. `import main` executes module-level code only (no
window, no `main()`) — measures the import block that precedes every
startup phase.

## Headline numbers (unfrozen venv)

| Module (cumulative) | Time |
|---|---|
| **`main` total** | **4,608,565 µs ≈ 4.61 s** |
| `ui.boot` | 3,533,952 µs ≈ 3.53 s (77% of total) |
| └ `ui.boot_renderer` | 3,524,147 µs |
| &nbsp;&nbsp;└ `ui.boot_video` | 3,522,177 µs |
| &nbsp;&nbsp;&nbsp;&nbsp;└ **`av` (PyAV)** | **3,521,084 µs ≈ 3.52 s** |
| `ui.desktop` | 381,651 µs ≈ 0.38 s |
| `customtkinter` | 376,162 µs ≈ 0.38 s |
| `core.ai_runtime` | 135,749 µs |
| `core.startup_trace` | 55,672 µs (includes first-import children) |
| `core.event_bus` | 36,079 µs |
| `ui.command_palette` | 18,083 µs |
| `core.app_registry` | 7,826 µs |

## Findings

1. **`av` is ~76% of total import time** in the venv — 3.52 s cumulative,
   dominated by `av.audio.codeccontext`/`av.frame`/`av.codec.*` C-extension
   chains. `ui.boot` is essentially `av` (99.6% of its cumulative).
2. **`pygame` is absent** from the entire import graph — confirmed lazy
   (imported only inside `boot_audio` methods). No pygame cost at startup.
3. **`PIL` is cheap** (~3-30 ms observed subtree) — Pillow C extensions
   load fast; wallpaper decode cost is runtime, not import.
4. `customtkinter` ≈ 0.38 s, `ui.desktop` ≈ 0.38 s — moderate, mostly PIL/
   ui.* subtree.
5. No heavy `cryptography`/`psutil`/`pywebview` imports at startup.

## Boundaries — do NOT extrapolate directly to the 8.837 s figure

- This is **unfrozen**: no PyInstaller bootloader, no PYZ decompression,
  no `_internal` DLL resolution, warm OS file cache, dev-machine CPU.
- Frozen `av` cost may be *higher* (av.libs DLLs resolved from `_internal`)
  or similar; the import-time *ordering* (av dominant) is the transferable
  fact, the absolute seconds are not.
- The frozen gap `python_entry → imports_done` measured on-runner will
  bound the import-block share of the 8.8 s; baseline exe bounds the
  bootloader+interpreter floor. Together they decompose the total.

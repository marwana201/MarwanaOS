# MS-06af — Import-Time Comparison (O1 applied)

Same command, same venv, warm cache:
`.venv/Scripts/python.exe -X importtime -c "import main"`

## Results

| Metric | Before (MS-06ae) | After (MS-06af) | Δ |
|---|---|---|---|
| `import main` cumulative | 4,608,565 µs (4.61 s) | **569,264 µs (0.57 s)** | **−87.7%** |
| `av` in import tree | 3,521,084 µs (76%) | **absent — 0 records** | −3.52 s |
| `ui.boot` cumulative | 3,533,952 µs | 13,816 µs | −3.52 s |
| `customtkinter` | 376,162 µs | 299,116 µs | −77 ms (noise/cache) |
| `ui.desktop` | 381,651 µs | 79,710 µs | −302 ms (av subtree removal) |
| `core.ai_runtime` | 135,749 µs | 76,686 µs | noise |
| `core.startup_trace` | 55,672 µs | 58,285 µs | ~same (first-import children) |

Startup-trace `imports_done` (venv, `import main`): 753 ms → **411 ms**.

## Interpretation

- `av` is completely out of the normal import tree — confirmed by zero
  `av` records in importtime and `'av' not in sys.modules` after
  `import main`/`ui.boot`/constructing `VideoPlayer` (subprocess tests).
- Remaining import cost is ordinary: customtkinter ~0.3 s, ui.desktop
  ~0.08 s, core.* small. No other heavy optional dependency on the path.
- **Limitations**: unfrozen venv ≠ packaged MSIX. Frozen adds
  bootloader+DLL+PYZ costs (bounded later by the baseline exe) and `av`
  DLLs still ship in `_internal` — they are now simply never loaded at
  boot. Whether window P50 drops below 5 s on the runner is **not yet
  proven** — requires the authorized on-runner measurement (trace env +
  baseline exe). Do not claim the gate is met from importtime alone.

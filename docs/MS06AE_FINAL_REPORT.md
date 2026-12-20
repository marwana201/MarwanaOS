# MS-06ae — Phase A Final Report: Startup Instrumentation

Baseline `f59c3a6`. Phase A delivered: opt-in tracer + marks, import census,
minimal baseline exe, methodology, tests, docs. **Nothing committed/pushed;
no CI dispatched; no production behavior changed.**

## File-change inventory (all uncommitted)

| File | Change |
|---|---|
| `core/startup_trace.py` | NEW — env-gated JSONL phase tracer |
| `main.py` | +10 `mark()` calls at phase boundaries (imports, mutex, channel, construct, root, boot screen, window shown, desktop build, marker, mainloop) |
| `ui/boot.py` | +1 mark in `transition_to_desktop` (animation-complete boundary) |
| `tools/test_startup_trace.py` | NEW — 9 tests, all pass |
| `tools/minimal_baseline.py` | NEW — diagnostic-only baseline app |
| `MarwanaOS-Baseline.spec` | NEW — diagnostic-only PyInstaller spec |
| `docs/MS06AE_*.md` | 6 reports (this set) |
| `dist-baseline/`, `build-baseline/` | Build output (untracked artifacts) |

## Measured facts

- Dev-venv `import main` = **4.61 s**, of which **`av` (PyAV) = 3.52 s
  (76%)** via `ui.boot → boot_renderer → boot_video`. `pygame` absent
  (lazy confirmed); PIL/customtkinter each ~0.38 s.
- Baseline exe local smoke: window P50 **0.517 s**, RSS 49.8 MB — harness-
  compatible floor measurement works.
- Trace verified end-to-end (`python_entry`→`imports_done` = 753 ms venv).
- 9/9 new tests pass.

## Estimates (not yet measured on-runner)

- Frozen `imports_done - python_entry` on the CI runner — expected to be
  the largest single app-side block given the census, but frozen DLL/PYZ
  costs differ from venv.
- Baseline-on-runner window time — bounds bootloader+interpreter+Tk floor.

## Hypotheses (for Phase B, unchanged ranking)

1. `av` lazy-import → largest expected win if import block dominates.
2. PyInstaller collection trim → smaller AV-scan surface.
3. Deferred `ui.*` imports → moderate.
4. If baseline-on-runner ≈ app time, bottleneck is packaging/runner, not
  app code — pivot to O3/O6.

## Instrumentation boundaries

Bootloader→PYZ→interpreter-init precedes `python_entry` (unmeasurable
in-process; bounded by baseline exe). Per-import frozen detail unavailable
(`-X importtime` unfrozen-only). `window_shown` ≈ smoke's visible-window
detection ±250 ms poll.

## Safety confirmation

- Tracing disabled by default; zero-cost cached check; no sensitive data;
  isolated temp output only.
- Baseline exe is diagnostic-only, separate spec/dist dir, never in MSIX.
- No lazy-import/architecture/animation/collection changes made — those
  are Phase B and remain unauthorized.
- ECLIPSE WIP untouched.

**Awaiting owner approval for Phase B (e.g., authorized CI dispatch with
trace env to get on-runner decomposition, or approval to implement O1
lazy-`av`).**

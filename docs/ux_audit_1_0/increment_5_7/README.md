# Increment 5.7 — README

Current-source diagnostic benchmark — **DONE**.

- Built isolated diagnostic exe: `dist-diag57/MarwanaOS/
  MarwanaOS.exe` via existing `MarwanaOS.spec` + PyInstaller
  6.22.3. `dist/MarwanaOS/` untouched.
- **Correction to 5.6 assumption**: BOTH exes are PE x64
  (0x8664), running under Prism emulation — no native ARM64
  build exists on this machine (only x64 Python 3.13.14).
- Benchmark (same harness/marker contract, warm, n=3):
  **13.532 / 11.464 / 11.400s → median 11.464s**.
- vs 5.6 stale beta.2.1 (median 14.158s): ~2.7s faster
  median; ranges nearly touch — likely small real delta +
  variance, NOT attributable to specific commits.
- Boot animation still dominant (~9.5s planned ≈ 70-83%).
- Dirty-tree caveat: 461 uncommitted entries incl. user WIP —
  exe = working tree, documented not hidden.
- Tests: `test_startup_benchmark_57.py` 8/8 (2 skip-guards
  resolved post-build → rerun below), 56 suite 10/10.

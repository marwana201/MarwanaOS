# Regression Report

| Suite | Command | Resultaat | Bron |
|---|---|---|---|
| test_fullscreen_lazyload_510 | `python tools/test_fullscreen_lazyload_510.py` | 6/6 PASS | fresh 5.10 |
| startup_benchmark_56 | pytest (batch) | PASS | fresh 5.10 |
| startup_benchmark_57 | pytest (batch) | PASS | fresh 5.10 |
| consistency_pack_59 | pytest (batch) | PASS | fresh 5.10 |
| **Totaal batch** | `pytest 3 suites -q` | **35 passed** | fresh 5.10 |

Geen regressie mogelijk: nul productcode gewijzigd. De test-suite
verifieert contracten die de audit concludeerde (lazy-import,
one-shot fullscreen, launch-only-via-command).

Pre-existing: `test_install_history` pytest-isolatie fails
(B6-7.3.3 gedocumenteerd; `data_root()` call-time resolution is
juist de fix die de user intussen bouwde — buiten scope).

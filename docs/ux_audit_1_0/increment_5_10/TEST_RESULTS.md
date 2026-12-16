# Test Results — freshly executed in 5.10

## Nieuw

`tools/test_fullscreen_lazyload_510.py` → **6/6 PASS**

- `test_lazy_callable_defers_import` — `_lazy()` resolved callable
  pas bij call; `import_module` in contract.
- `test_no_eager_app_imports_in_registry_module` — geen
  `import apps.*`/`from apps`/`import ui.*` top-level in
  `core/app_registry.py`.
- `test_fullscreen_flag_is_one_shot` — `_pending_fullscreen` set +
  reset, geen leak.
- `test_fullscreen_apps_list_stable` — flags + C-04 apps aanwezig.
- `test_desktop_does_not_launch_apps_at_boot` — alle launch-sites
  ingesprongen (method-handlers); `_open_calendar_app` aan
  `command=` gebonden.
- `test_window_manager_consumes_fullscreen_once` —
  `want_fullscreen = _pending_fullscreen` + reset Contract.

## Regression (fresh, deze increment)

`pytest tools/test_startup_benchmark_56.py
tools/test_startup_benchmark_57.py tools/test_consistency_pack_59.py -q`
→ **35 passed / 0 failed** (12.75s)

Dekking: startup-benchmark-harness (5.6/5.7) + consistency-pack
(config batching, motion, locale parity, contrast) — alles wat de
audit zou kunnen raken is groen.

## Eerlijkheid

- Geen GUI-tests gedraaid — er is geen GUI-wijziging om te testen.
- Geen frozen-exe gelanceerd — spec §2/§8: geen onnodige launches.
- ``test_install_history`` pytest-isolatie-defect (B6-7.3) is
  pre-existing, niet door 5.10 veroorzaakt, niet in scope.

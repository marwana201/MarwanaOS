# MS-06af — Test Results

## New: `tools/test_lazy_av_boot_video.py` — 9/9 PASS

Import purity (fresh interpreter per test, `sys.modules` unpolluted):

| Test | Result |
|---|---|
| `test_import_main_does_not_load_av` | PASS — `'av' not in sys.modules` after `import main` |
| `test_import_ui_boot_does_not_load_av` | PASS |
| `test_import_boot_video_does_not_load_av` | PASS |
| `test_construct_player_does_not_load_av` | PASS — construct leaves `is_valid=False`, av unloaded |

Runtime (real `signature_intro.mp4`, real av in venv):

| Test | Result |
|---|---|
| `test_start_loads_av_and_becomes_valid` | PASS — worker imports av, probe sets `is_valid` ≤15 s |
| `test_missing_av_uses_fallback` | PASS — `sys.modules['av']=None` ⇒ `is_valid` stays False, `get_current_frame`→None, no raise |
| `test_missing_file_stays_invalid` | PASS |
| `test_decoder_exception_swallowed` | PASS — corrupt file, worker exception contained |
| `test_boot_marker_contract_untouched` | PASS — `boot-ok-<pid>.json` contract intact |

## Regression

- `tools/test_boot_renderer_lifecycle.py` + `tools/test_boot_smoke.py`:
  all existing boot tests pass unchanged (VideoPlayer is mocked there —
  lifecycle contract preserved).
- `ast.parse` clean; no other `import av` site exists in the codebase
  (grep-verified: `boot_video.py` was the only one).
- Combined run: **15/15 pass** in ~10 s.

## Not covered here (needs authorization)

- Frozen/MSIX packaged run — av.libs DLLs still bundled; lazy import
  means they are never loaded at boot, but on-runner window P50 is
  unproven until a dispatch with trace env.
- Visual check that boot video still plays — worker probe is fast but a
  human/CI screenshot diff would confirm first-frame timing visually.

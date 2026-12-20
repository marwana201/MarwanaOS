# MS-06ai — Workflow Fix: `msix-bench.yml`

## Defect (observed in run 50660815087)

`tools/msix_tier3_smoke.py` exits 1 when the perf gate is unmet. The
pwsh step ended with `if ($LASTEXITCODE -ne 0) { Write-Warning ... }` —
the warning did not reset `$LASTEXITCODE`, so pwsh exited 1, the step
failed, and the 10 measured app runs were skipped. Benchmark execution
success was conflated with performance acceptance.

## Fix (diagnostic-only, no threshold changes)

Each smoke step now:

1. Runs the harness.
2. Captures `$LASTEXITCODE` into `bench-exit-codes.txt`
   (`<phase>_exit=<code>`) — the raw gate result is preserved as evidence.
3. Emits a `Write-Warning` when non-zero.
4. **`exit 0`** — the step succeeds because *measurement completed*;
   acceptance is reported separately.

New **"Benchmark verdict vs acceptance criteria"** step (before artifact
upload):

- Fails (exit 1) ONLY if `bench-baseline.json` or `bench-app.json` is
  missing — a genuine evidence/measurement failure.
- Otherwise reads each summary and prints per-criterion PASS/FAIL
  (window P50 <5.0 s, RSS <1536 MB, crashes =0) plus P50/P95 into
  `bench-verdict.txt` — performance outcome is a reported RESULT, never
  silently converted to success and never allowed to abort remaining
  measured runs.
- `bench-exit-codes.txt` + `bench-verdict.txt` added to the artifact
  upload list.

Thresholds unchanged (5.0 s / 1536 MB / 0 crashes). No
`continue-on-error` blanket — real failures (missing exe, missing JSON,
cleanup residue) still fail the job.

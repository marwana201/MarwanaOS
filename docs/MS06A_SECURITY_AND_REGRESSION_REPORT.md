# MS-06a — Security & Regression Report

## Security assessment

| Area | Assessment |
|---|---|
| Secrets | ReleaseRecord recursively rejects secret-like field names; no keys, tokens or credentials anywhere in new code. CI workflow uses `contents: read` only. |
| Signing boundaries | Untouched — offline Ed25519 architecture preserved; no production signing performed or enabled. |
| Publication safety | ReleasePhase table has no build/test→publication shortcut; `assert_publish_allowed` requires complete gate evidence + `approval_state=granted`; missing/SKIPPED required gates block (missing evidence ≠ PASS). No external service is contacted by new code. |
| Evidence integrity | Finalize-once digest + `verify_evidence()` recompute; `__setattr__` guard blocks post-seal evidence mutation; `record_gate_result` blocked after finalize. |
| Probe safety | Tier-2 probes use synthetic data only; temp dirs removed at exit; dedicated loopback ports; only harness-owned child process assigned to Job Object; channel probes never touch real user data dir. |
| Fail-closed design | Inventory gate rejects unclassified/beta/dev/duplicate/unknown; static checks warn (never silently pass) when evidence absent; channel detection updater_allowed only for proven github. |
| Supply chain | No new dependencies added — stdlib only (ctypes, hashlib, json, xml.etree, http.server). |

## Regression assessment

- All changes additive: 5 new core/tools modules, 1 workflow, 5 test
  files, appended lifecycle section in `release_state.py`.
- `WorkflowState`/`TRANSITIONS`/`WorkflowRecord` untouched — existing
  state machine semantics preserved.
- 26/30 release test files pass; 4 failures verified unrelated
  (UI controller `_after_ids`/`_Sink`, time-dependent identity status,
  installer-script version drift) — pre-existing repo state, documented
  not repaired (out of scope).
- No existing test deleted or weakened.

## Residual risks

- `ReleaseRecord.__setattr__` guards attribute assignment but not
  in-place mutation of mutable fields (e.g. `record.integrity["x"]=1`
  post-finalize would evade the guard yet break `verify_evidence()` —
  detectable, which is the designed detection layer). Acceptable:
  tamper-evidence, not tamper-proof.
- Tier-2 probes prove OS-API behavior, not packaged behavior —
  Tier-3 remains BLOCKED.
- Channel probe vendored logic duplicates ms03-prototype semantics;
  if production channel detection lands, probes should switch to it.

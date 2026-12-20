# MS-06f — Risk Register

| ID | Risk | Likelihood | Impact | Mitigation | Status |
|---|---|---|---|---|---|
| R1 | `makeappx`/`signtool` absent on `windows-latest` image | LOW | MED | dynamic resolution + fail-closed step; fallback = pin SDK install step | OPEN — first run confirms |
| R2 | `Add-AppxPackage` rejects test-signed package (trust policy) | MED | HIGH | TrustedPeople import is the documented sideload path; failure surfaces with signature evidence; fallback = `-AllowUnsigned` research or dev-mode | OPEN — first run confirms |
| R3 | PyInstaller build fails on runner (missing wheel, e.g. `av`/`pygame`) | LOW-MED | MED | same requirements.txt already exercised on GH runners for other workflows; failure is loud | OPEN |
| R4 | Smoke window-detection flaky (runner session has no interactive desktop) | MED | MED | EnumWindows+pid+visibility is the standard approach; GH Windows runners do host GUI sessions; if flaky → mark BLOCKED honestly | OPEN |
| R5 | Cold-start P50 ≥5s on shared CI hardware | MED | LOW (finding, not defect) | reported honestly; threshold is owner's — a FAIL is a real measurement, not a pipeline bug | OPEN |
| R6 | Peak RSS ≥1.5GB (PyInstaller + pygame/av footprint) | MED | LOW-MED | same — real measurement; may trigger G5 discussion | OPEN |
| R7 | Cert cleanup residue | VERY LOW | HIGH | verified removal + subject sweep + fail-job-on-residue; ephemeral VM destroys all anyway | MITIGATED by design |
| R8 | Workflow modified maliciously via push access | LOW | MED | same trust boundary as all CI; `contents: read`, no secrets exist to steal | ACCEPTED |
| R9 | `msix-build-metadata.json` packed inside MSIX payload | CERTAIN (by design) | TRIVIAL | benign provenance file; documented | ACCEPTED |
| R10 | Channel detection returns `store` instead of `unknown` | VERY LOW | MED | only if `store.package_family` gets set — it is unset; smoke asserts marker == `unknown` and would catch a regression | MITIGATED |
| R11 | Second launch during smoke hits single-instance mutex → dialog blocks | LOW | LOW | runs are sequential with kill between; mutex released on process death | MITIGATED |
| R12 | Smoke `crashed` flag conflates "no window" with real crash | LOW | TRIVIAL | `exit_code` + `killed_cleanly` fields disambiguate in JSON | ACCEPTED |

## Gate impact statement

- G3 (test environment): this workflow IS the proposed environment —
  its first successful run is the gate evidence.
- G4 (test-signing authorization): D-C authorized ephemeral runner
  signing; lifecycle documented + enforced.
- G5 (performance): harness ready; thresholds applied; results pending.
- G1/G2: untouched — still require Partner Center.

No gate is closed by this phase. First CI execution will produce the
evidence that either satisfies or fails each criterion honestly.

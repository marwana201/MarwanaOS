# MS-06f — Cleanup Verification (Phase 6)

## Cleanup matrix

| Item | Removal mechanism | Verification | Status |
|---|---|---|---|
| MSIX package | `Remove-AppxPackage` (cleanup step, `if: always()`) | `Get-AppxPackage -Name MarwanaOS` must return empty | implemented; executes in CI |
| Test certificate (private key) | `Remove-Item` by thumbprint in `Cert:\CurrentUser\My` | re-`Get-Item` must fail | implemented; executes in CI |
| Trusted-people entry | `Remove-Item` by thumbprint in `Cert:\CurrentUser\TrustedPeople` | re-`Get-Item` must fail | implemented; executes in CI |
| Same-subject duplicates | subject sweep over both stores | any match → cleanup failure | implemented; executes in CI |
| Synthetic smoke data | `Remove-Item $RUNNER_TEMP\msix-smoke -Recurse` | n/a (best-effort, `-ErrorAction SilentlyContinue`) | implemented |
| Staged layout | `Remove-Item pkg-layout -Recurse` | n/a | implemented |
| `.msix` binary + blockmap | remain in workspace until runner destruction | ephemeral VM teardown | by design |
| Evidence artifacts | `upload-artifact`, retention 30 days | contain only JSON/txt/metadata — no keys, no certs, no user data | implemented |

## What is deliberately NOT cleaned

- `dist/`, `build/` PyInstaller output — workspace files on a
  single-use VM; destroyed with it.
- `msix-smoke-results.json`, reports — uploaded as evidence.

## Real user data

- `MARWANAOS_DATA_DIR` pointed every launch at `$RUNNER_TEMP` — the
  package-private LOCALAPPDATA was never the data target.
- No step reads, copies or migrates real profile data. There IS no real
  user profile on an ephemeral runner beyond the service account's
  empty one.
- Daily Galaxy Book4 Edge: never touched — no step can reach it.

## Failure semantics

Cleanup verification failure → `exit 1` → job fails → visible in the
Actions UI and (for `push` runs) notifications. This satisfies "if
cleanup cannot be verified, fail the workflow and report the incident."

## Local session cleanup (this dev machine)

The local PyInstaller pre-verification build wrote only to
`dist-ci-test/`, `build-ci-test/` inside the repo workspace — build
artifacts, no user data, no certs, no installs. Left in place for
inspection; can be deleted on request.

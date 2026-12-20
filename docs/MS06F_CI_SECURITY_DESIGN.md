# MS-06f — CI Security Design (Phase 1)

## Verified facts

| Check | Result | Evidence |
|---|---|---|
| Repository visibility | PUBLIC | `github.com/marwana201/MarwanaOS` HTTP 200 unauthenticated |
| Actions eligibility | YES — free unlimited minutes for public repos | public repo + existing workflows (`msix-static.yml`, `tier2-probes.yml`, etc.) already run on `windows-latest` |
| Runner image | `windows-latest` (windows-2025) | GUI-capable session; `Add-AppxPackage`, `New-SelfSignedCertificate`, `signtool`/`makeappx` all available |
| Windows SDK tools | `makeappx.exe` + `signtool.exe` under `C:\Program Files (x86)\Windows Kits\10\bin\<ver>\x64` | workflow resolves dynamically, fails closed if absent |
| Workflow permissions | `contents: read` only | least privilege; no id-token, no packages write |
| Trusted-branch restriction | triggers: `push` to `main`/`master` + `workflow_dispatch` only | **NO `pull_request` trigger** — fork/untrusted PR code can never reach the signing job |
| Signing-job isolation | single job on ephemeral runner; cert generated in-job | private key exists only in runner memory/`Cert:\CurrentUser\My` for job lifetime |
| Artifact retention | `upload-artifact@v4`, `retention-days: 30`, evidence files only (JSON/txt/metadata) | no `.pfx`, no `.cer` with private key, no package binary secrets — the `.msix` itself is NOT uploaded |
| Cleanup guarantee | dedicated `if: always()` step + in-runner ephemeral destruction | cert removal verified programmatically; failure → step fails → workflow fails |

## Threat model addressed

- **Untrusted code + signing**: eliminated structurally — no `pull_request`
  trigger means only pushes to the trusted branch (and manual dispatch by
  someone with write access) can execute the workflow. A fork PR cannot
  modify the workflow AND run it with secrets — there are no secrets at
  all.
- **Key exfiltration**: no private key is ever exported (`signtool /sha1`
  uses the in-store key directly); nothing key-related is uploaded;
  `New-SelfSignedCertificate -KeyExportPolicy Exportable` is set only so
  the cert CAN be used by signtool — no export step exists.
- **Trust persistence**: cert is added ONLY to `Cert:\CurrentUser\
  TrustedPeople` (not Root), on an ephemeral VM destroyed after the job.
- **Accidental production trust**: the daily laptop is never involved;
  the workflow cannot run locally.

## Residual risks (documented, accepted for test scope)

- Anyone with push access to `main` can modify the workflow — same trust
  level as all existing CI; no new privilege introduced.
- `workflow_dispatch` can be triggered by anyone with write access —
  same boundary.
- The runner image is Microsoft-controlled; standard CI trust assumption.

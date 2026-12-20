# MS-06f — Certificate Lifecycle (Phase 2)

## Lifecycle of the ephemeral test certificate

| Stage | Detail |
|---|---|
| Generation | `New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=MarwanaOS Test Publisher" -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddDays(1) -KeyExportPolicy Exportable -HashAlgorithm SHA256 -KeyAlgorithm RSA -KeyLength 2048` |
| Private key location | `Cert:\CurrentUser\My` on the ephemeral runner ONLY — machine-key store of a disposable VM |
| Export | **NONE.** `signtool sign /sha1 <thumbprint>` uses the in-store private key directly; no `.pfx`/`.p12` is ever created |
| Trust scope | Public cert imported to `Cert:\CurrentUser\TrustedPeople` only (NOT `Root`, NOT `LocalMachine`) — minimum scope for sideload testing |
| Expiry | explicit `NotAfter` = generation + 1 day; cert is useless after job end regardless |
| Persistence | none — runner VM destroyed at job end; no repo secret, no artifact, no cache |
| Signing use | exactly one `signtool sign` invocation on `MarwanaOS-Test.msix` |

## Pre-generation hygiene

The cert step first removes any pre-existing cert with the same subject
in `Cert:\CurrentUser\My` — guards against runner-image residue (fresh
VMs make this theoretical, but it is enforced anyway).

## Cleanup verification (enforced, not assumed)

The `if: always()` cleanup step:

1. `Remove-AppxPackage` if the package is still registered.
2. Removes the cert by thumbprint from BOTH `Cert:\CurrentUser\My` and
   `Cert:\CurrentUser\TrustedPeople`.
3. **Verifies** absence by thumbprint in both stores.
4. **Sweeps** both stores for ANY cert with subject
   `CN=MarwanaOS Test Publisher` (catches a regenerated duplicate).
5. Deletes `$RUNNER_TEMP\msix-smoke` and `pkg-layout`.
6. Verifies `Get-AppxPackage -Name MarwanaOS` returns nothing.
7. Any residue → `Write-Error` + `exit 1` → workflow FAILS. Cleanup
   failure is a first-class failure, per requirements.

## Incident handling

If the runner dies mid-job (infra failure), the ephemeral VM — including
the private key — is destroyed by GitHub. There is no persistent state
to clean. The only "incident" possible is a same-subject cert surviving
on a REUSED runner; GitHub-hosted runners are single-job ephemeral, so
this cannot occur; the subject-sweep covers it regardless.

## What this cert is NOT

- Not a production/Store certificate.
- Not the future Partner Center identity.
- Not trusted beyond the ephemeral runner's `CurrentUser`.
- Not exportable into any artifact (never exported at all).

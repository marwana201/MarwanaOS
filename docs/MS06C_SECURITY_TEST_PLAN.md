# MS-06c — Security Test Plan

Static/unit coverage exists; packaged cells NOT TESTED. No real certs,
keys or production credentials are created in any step.

## Test cases

| # | Area | Test | Level | Status |
|---|---|---|---|---|
| S1 | Capabilities | manifest declares only runFullTrust + internet* + privateNetwork* | static (manifest gate) | DONE static; packaged effect NOT TESTED |
| S2 | Least privilege | app functions without admin; no elevation prompts | packaged manual | NOT TESTED |
| S3 | Data isolation | package writes only to `%LOCALAPPDATA%\MarwanaOS` + user-picked locations | packaged | NOT TESTED |
| S4 | DPAPI | secrets encrypted at rest; unprotect only same user/machine | unit (tier2 probe B1) + packaged verify | probe PASS; packaged NOT TESTED |
| S5 | Secret handling | no secrets in logs, package payload, or evidence files | static scan + packaged log review | static partial; packaged NOT TESTED |
| S6 | Certificate lifecycle | test cert creation→trust→expiry→removal in isolated env only | isolated env, owner-approved test cert | NOT TESTED — needs env + authorization |
| S7 | Signature validation | tampered .msix rejected by Add-AppxPackage | isolated env | NOT TESTED |
| S8 | Tampering | modified payload file → checksum/signature mismatch detected | isolated env | NOT TESTED |
| S9 | Evidence digest | ReleaseRecord digest changes on any evidence mutation; finalized record immutable | unit (MS-06a tests) | DONE |
| S10 | TOCTOU approval | approval bound to exact evidence; stale approval rejected | unit (MS-06a tests) | DONE |
| S11 | Publish blocking | `assert_publish_allowed` denies without gates+approval; unreachable in production paths | unit + code audit | DONE (MS-06a audit) |
| S12 | Package contents | no secrets/keys inside payload; scan staged layout | static (`msix_package` checksums + manual scan) | partial — scan staged layout when bundle exists |

## Rules

- Test certificates ONLY in the isolated environment, never trusted on
  the daily machine.
- Signature/tamper tests use deliberately corrupted copies — never the
  release artifact itself.
- Any secret found in payload/logs is a STOP condition → report, don't
  fix silently.

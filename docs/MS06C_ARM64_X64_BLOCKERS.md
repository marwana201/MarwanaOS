# MS-06c — ARM64 / x64 Blocker Analysis (MS06-AUDIT-02)

## The inconsistency (unchanged, still BLOCKING)

`updater_manifest.json` (signed, published) declares an **arm64 asset
that points to the x64 ZIP**. An ARM64 device selecting arm64 would
download x64 payload — which actually WORKS via Prism emulation on
Snapdragon, but is mislabeled evidence and wrong for a native-ARM64
claim.

## Technical cause

The last manifest signing bundled the only built artifact (x64) under
both arch keys. A signed manifest is immutable — the fix requires a NEW
signing event with correct per-arch assets.

## Consequences

- ARM64 GitHub installs may receive x64 payloads labelled arm64 —
  functional via emulation, but dishonest arch metadata.
- Blocks any "native ARM64" distribution claim.
- Does NOT block x64 Store packaging (separate asset pipeline).

## Required solution (owner-authorized, future)

1. Build a REAL arm64 artifact (PyInstaller arm64 on ARM64 host or CI).
2. At next manifest signing: arm64 asset → arm64 ZIP; x64 asset → x64
   ZIP. Signing is owner-controlled (`tools/sign_manifest.py`, offline
   Ed25519 — no Partner Center needed).
3. Re-validate updater selection per arch.

## Owner authorization needed

- Permission to run the next manifest signing with corrected assets.
- Decision whether arm64 GitHub channel stays emulated-x64 (honest
  label) until native arm64 build exists.

## What MS-06c does NOT do

- Does not modify the signed manifest (immutable by design).
- Does not claim native ARM64 distribution.
- Does not re-sign anything.

## Relation to MSIX

Separate concern: MSIX arm64 package would need its own arm64 build +
manifest `ProcessorArchitecture="arm64"` (spec generation already
supports it — `msix_version`/`ARCH_MAP`). The updater-manifest issue is
GitHub-channel only.

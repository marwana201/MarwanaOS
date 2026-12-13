# Round 26 — Release Signing & Final Integrity Verification

**Date:** 2026-12-03 · **Baseline:** `main` @ `17e2b7a` · **Target:** v1.0.0-beta.4
**Verdict: SIGNED MANIFEST VERIFIED — RELEASE PACKAGE READY**

---

## 1. Executive Summary

The official offline Ed25519 signing key was located outside the
repository, its public half verified against the embedded
`OFFICIAL_RELEASE_PUBLIC_KEY`, and the definitive beta.4 updater manifest
was generated and signed. Independent verification confirms the signature,
schema compliance, correct update semantics, and tamper rejection. The
complete release package is assembled in
`dist_phase5/RC13/ReleasePackage/`. No product code changed; repo
`updater_manifest.json` left untouched (still signed beta.2.1 — correct
until publish).

## 2. Baseline & Artifact Integrity

| Artifact | SHA-256 | vs Round 25 |
|---|---|---|
| `MarwanaOS.exe` | `20a29e767d18f1224b569c0e829a4b50afa8a382c3a27c7b952cc066da558ce7` | identical ✅ |
| `MarwanaOS-Updater.exe` | `0b5209cf5c0ed8283f76d54c48a6fcd19df7b6a0e6b963b9933f424fac87f739` | identical ✅ |
| `MarwanaOS-Whiteboard.exe` | `e06e1cdec6be56b39b526ad9dcb89e0afafa25d82f94e80269343c7fd59fa9a1` | identical ✅ |
| `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` | `2f54d3ce6c451b54c8fd1becc9ea0814e5584589c0d7d4e661a782a98bb738a4` | identical ✅ |
| `MarwanaOS-1.0.0-beta.4-win-x64.zip` | `942e648151ad64f3ace15ccb7d97c5da97cf7eb18d405174b0ae98c9d76197a9` | identical ✅ |

Version `1.0.0-beta.4` confirmed in `version.json`, `_internal/version.json`,
installer name/version-info fields, and all docs.

## 3. Signing Key

- Location: `%LOCALAPPDATA%\MarwanaOS-Keys\marwanaos_release_private.pem`
  (outside the repository; second (empty) candidate dir
  `Documenten\MarwanaOS-Keys` noted).
- Type: Ed25519 PKCS8 PEM, unencrypted.
- **Public half derived and compared: exact match** with
  `OFFICIAL_RELEASE_PUBLIC_KEY` (`df6e24e5…092f`) in
  `updater/integrity.py`. Private key material never printed or logged.
- Backups taken before signing:
  `dist_phase5/RC13/Installer/backup/updater_manifest.beta2.1.json` and
  `updater_manifest.draft.json`.

## 4. Definitive Manifest

Generated via `tools/release_manifest.py` (hashes computed from the real
ZIP, not copied):

```json
{
  "version": "1.0.0-beta.4",
  "channel": "beta",
  "release_notes": "MarwanaOS 1.0.0-beta.4 — formula chips and professional PDF export in Math Studio; see RELEASE_NOTES.md",
  "minimum_version": "1.0.0-beta.1",
  "assets": [{
    "architecture": "x64",
    "url": "https://github.com/marwana20/MarwanaOS/releases/download/v1.0.0-beta.4/MarwanaOS-1.0.0-beta.4-win-x64.zip",
    "sha256": "942e648151ad64f3ace15ccb7d97c5da97cf7eb18d405174b0ae98c9d76197a9",
    "filename": "MarwanaOS-1.0.0-beta.4-win-x64.zip"
  }]
}
```

Signed via `tools/sign_manifest.py` →
`dist_phase5/RC13/ReleasePackage/updater_manifest.json`
(`ed25519_signature` appended; canonical-payload scheme identical to the
beta.2.1 manifest the updater already trusts).

## 5. Independent Verification

Executed against `updater/integrity.py` + `updater/manifest.py` — the
same code path shipped in RC13:

| Check | Result |
|---|---|
| `verify_manifest_authenticity(signed)` | **True** ✅ |
| `ReleaseManifest.from_dict(require_signature=True)` | parses: `1.0.0-beta.4`, `beta`, min `1.0.0-beta.1`, x64 asset ✅ |
| Tampered copy (`version`→9.9.9) | **rejected** ✅ |
| Unsigned draft | **rejected** ✅ |
| Update semantics (`newer_than`) | beta.3/beta.2.1/beta.1 → update offered; beta.4 → up-to-date; `minimum_version` blocks none ✅ |
| Channel logic | beta.4 is prerelease → `beta` channel match ✅ |

## 6. Release Package — `dist_phase5/RC13/ReleasePackage/`

| File | SHA-256 |
|---|---|
| `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` (73.2 MB) | `2f54d3ce6c451b54c8fd1becc9ea0814e5584589c0d7d4e661a782a98bb738a4` |
| `MarwanaOS-1.0.0-beta.4-win-x64.zip` (109.3 MB) | `942e648151ad64f3ace15ccb7d97c5da97cf7eb18d405174b0ae98c9d76197a9` |
| `updater_manifest.json` (signed) | `7d65c79f177b40dc6faf0e52550a72fa07778096593f590a703bc383dff533f7` |
| `RELEASE_NOTES.md` (EN) | `4b5ef3c42d77d14650ed32fc631202856bb95d94271e5e57a5628ec1a9e23473` |
| `RELEASE_NOTES_NL.md` (NL, new) | `8693d8c3c9f6f90e1912545c0ea16d4f702a2e04f5a5d4e5efe4d079a3f0a84a` |
| `SHA256SUMS.txt` | (self-excluded, standard) |

The manifest asset `sha256` equals the ZIP hash — updater will verify
download integrity end-to-end.

## 7. Documentation Check

- EN notes (`RELEASE_NOTES.md`): consistent with RC13 — chips ✅,
  conditional PDF export ✅, Connected preview-only ✅,
  Snapdragon-only hardware ✅, rich-text engine excluded ✅.
- NL notes: authored this round mirroring EN claims 1:1 (draft in
  ROUND_17 was stale — superseded, not copied verbatim).
- `CHANGELOG.md` beta.3 entry preserved; beta.4 entry on top ✅.

## 8. Deviations / Notes

1. **Repo `updater_manifest.json` intentionally NOT replaced** — it is a
   tracked file and publication (git push of the signed manifest to
   `main`, which the updater fetches via raw.githubusercontent.com) is a
   Round-27 action. The signed file is ready in the release package.
2. `minimum_version: 1.0.0-beta.1` carried over from the Round-25 draft —
   blocks no real install; confirm policy at publish if desired.
3. The manifest asset URL assumes GitHub Release tag
   `v1.0.0-beta.4` — must match the tag created in Round 27.
4. Private key is an **unencrypted** PEM on this machine — acceptable
   per existing protocol (offline/out-of-tree), but recommend the user
   move it to removable/encrypted storage after release.

## 9. Publication Status

**READY FOR ROUND 27 — GITHUB RELEASE & PUBLICATIE**

Package complete and cryptographically verified. Pending only:
GitHub Release `v1.0.0-beta.4` (upload Setup exe + ZIP + notes),
git tag, commit/push of signed `updater_manifest.json` to `main`,
and post-publish manifest fetch verification — all requiring explicit
authorization.

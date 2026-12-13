# Round 32 — RC14 Release Manifest, Offline Signing & Integrity

**Date:** 2026-12-03 · **Source commit:** `50d62bb` · **Base:** RC14
**Result: SIGNED MANIFEST VERIFIED**

---

## 1. Executive Summary

The definitive beta.4-respin updater manifest was generated from the
validated RC14 ZIP via the official tooling and signed offline with the
existing Ed25519 release key. All signature, tamper, asset-binding, and
update-semantics checks pass under the same verification code the RC14
updater ships. The complete RC14 release package is assembled. The RC13
manifest remains intact and — critically — must **not** be published for
the respin (it would deliver RC13 binaries).

## 2. Preflight

| Check | Result |
|---|---|
| HEAD | `50d62bbc1667…` ✅ |
| RC14 ZIP hash | `54273ddb6bbaf3aac8a530a92b75fb324608beebf1b459140a15d9d4bbcbf7f9` — matches Round 31 ✅ |
| RC14 Setup hash | `546793d88bde96942a2f70a1d32b607299e738e314a16481ea0e0426ed3b1cd2` ✅ |
| `SHA256SUMS.distrib.txt` | present, consistent ✅ |
| Version | `1.0.0-beta.4` everywhere ✅ |
| RC13 artifacts | untouched ✅ |

## 3. Manifest Generation & Signing

- `tools/release_manifest.py` → unsigned manifest (asset sha256 computed
  from the real ZIP, not copied).
- `tools/sign_manifest.py` + `%LOCALAPPDATA%\MarwanaOS-Keys\
  marwanaos_release_private.pem` → signed manifest.
- Derived public key == `OFFICIAL_RELEASE_PUBLIC_KEY`
  (`df6e24e5…092f`) — private key never displayed, copied, or logged.
- RC13 backups untouched; repo `updater_manifest.json` **not replaced**.

## 4. Manifest Content

```json
{
  "version": "1.0.0-beta.4",
  "channel": "beta",
  "release_notes": "MarwanaOS 1.0.0-beta.4 — formula chips, professional PDF export in Math Studio, and taskbar lesson-assistant feedback; see RELEASE_NOTES.md",
  "minimum_version": "1.0.0-beta.1",
  "assets": [{
    "architecture": "x64",
    "url": "https://github.com/marwana20/MarwanaOS/releases/download/v1.0.0-beta.4/MarwanaOS-1.0.0-beta.4-win-x64.zip",
    "sha256": "54273ddb6bbaf3aac8a530a92b75fb324608beebf1b459140a15d9d4bbcbf7f9",
    "filename": "MarwanaOS-1.0.0-beta.4-win-x64.zip"
  }]
}
```

Signed manifest SHA-256:
`d375320062a6242aec07647155b055d00ac8f9e35cb5e6be00efb092e5ad66ad`

## 5. Independent Verification (updater's own code path)

| Test | Result |
|---|---|
| `verify_manifest_authenticity(RC14 signed)` | **True** ✅ |
| `ReleaseManifest.from_dict(require_signature=True)` | parses: beta.4 / beta / min beta.1 / x64 ✅ |
| Tampered version → rejected | ✅ |
| Tampered asset sha256 → rejected | ✅ |
| Unsigned manifest → rejected | ✅ |
| Wrong public key → rejected | ✅ |
| Manifest sha256 == RC14 ZIP | ✅ (`verify_sha256` on file: True) |
| RC13 manifest vs RC14 ZIP | asset hash differs → **RC13 manifest would deliver RC13 binaries; MUST NOT be published for the respin** ⚠️ |

**Encoding note (resolved):** an initial verification attempt failed
because the test harness read the signed file with the Windows-default
cp1252 codec while the file stores a literal UTF-8 em-dash. The updater
reads `response.read().decode("utf-8")` — under correct UTF-8 handling
the signature verifies. No defect in manifest or tooling; the unsigned
intermediate uses `\u2014` escaping (ASCII-safe) and the signed output
stores literal UTF-8 — both parse identically as UTF-8.

## 6. Update Semantics (target `1.0.0-beta.4`)

| Installed | Update offered? |
|---|---|
| 1.0.0-beta.1 / beta.2.1 / beta.3 | **YES** ✅ |
| 1.0.0-beta.4 (RC14 itself) | no — up to date ✅ |
| 1.0.0-beta.5 / 1.0.0 | no — not treated as older ✅ |
| `minimum_version` 1.0.0-beta.1 | blocks no supported install ✅ |

## 7. Release Package — `dist_phase5/RC14/ReleasePackage/`

| File | SHA-256 |
|---|---|
| `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` | `546793d88bde96942a2f70a1d32b607299e738e314a16481ea0e0426ed3b1cd2` |
| `MarwanaOS-1.0.0-beta.4-win-x64.zip` | `54273ddb6bbaf3aac8a530a92b75fb324608beebf1b459140a15d9d4bbcbf7f9` |
| `updater_manifest.json` (signed) | `d375320062a6242aec07647155b055d00ac8f9e35cb5e6be00efb092e5ad66ad` |
| `RELEASE_NOTES.md` (EN) | `4b5ef3c42d77d14650ed32fc631202856bb95d94271e5e57a5628ec1a9e23473` |
| `RELEASE_NOTES_NL.md` (NL) | `8693d8c3c9f6f90e1912545c0ea16d4f702a2e04f5a5d4e5efe4d079a3f0a84a` |
| `SHA256SUMS.txt` | self-excluded, covers all above |

Manifest asset sha256 == ZIP sha256 — updater verifies download
integrity end-to-end before install.

## 8. Remaining Risks / Notes

1. **Publish the RC14 manifest, never the RC13 one** — version strings
   are identical; only the asset hash distinguishes them.
2. Manifest URL assumes GitHub Release tag `v1.0.0-beta.4` — tag must
   match at publication.
3. Release notes don't itemize the minor assistant-toast fix —
   acceptable (highlight-level notes); can be added at publish if wanted
   (would require a notes-only commit, separate authorization).
4. Private key remains an unencrypted PEM on this machine — recommend
   moving to encrypted/removable storage post-release.
5. Repo `updater_manifest.json` intentionally untouched — publication
   phase replaces it via git.

## 9. Verdict

**SIGNED MANIFEST VERIFIED**

RC14 release package is complete and cryptographically sound. Awaiting
Round 33: Final Release Readiness Review & Publication Preparation —
publication itself remains separately authorized.

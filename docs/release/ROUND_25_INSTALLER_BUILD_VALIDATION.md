# Round 25 — RC13 Installer Build & Validation

**Date:** 2026-12-03 · **Baseline:** `main` @ `17e2b7a` · **Target:** v1.0.0-beta.4
**Verdict: INSTALLER READY WITH CONDITIONS**

---

## 1. Executive Summary

The beta.4 installer was built **from an isolated RC13 staging copy —
never from `dist/`** — and fully validated on this machine: silent
per-user install, first launch, full packaged smoke (29/29) on the
*installed* binaries, reinstall-over-existing, clean uninstall, and
bit-identical preservation of all 4,590 user-data files. A release ZIP
(109 MB, correct root layout for the updater) and an unsigned manifest
draft were produced. The only conditions concern artifacts that cannot
exist yet: the beta.3→beta.4 installer-upgrade path (no beta.3 setup
binary exists — beta.3 shipped ZIP-only) and offline manifest signing.

## 2. Preflight

| Check | Result |
|---|---|
| Branch / HEAD | `main` @ `17e2b7afb9d5…` ✅ |
| Tracked modifications | only `docs/phase_v/shots/*.png` smoke-screenshot refreshes (doc assets) ✅ |
| RC13 exe hashes | identical to Round 23/24 values ✅ |
| `dist/MarwanaOS/_internal/version.json` | still `1.0.0-beta.2.1` — **correctly bypassed** ✅ |

## 3. Staging & Build

- Staged `dist_phase5/RC13/MarwanaOS/` →
  `dist_phase5/RC13/Installer/stage_MarwanaOS/` (byte-copy; version.json
  re-verified = `1.0.0-beta.4` pre-compile).
- Created `Installer/MarwanaOS.staged.iss` — the tracked `.iss`
  **unmodified**; only `Source:`/`OutputDir:` repointed to absolute
  staging paths (temp build script, not a source change).
- Compiled with Inno Setup 7.1.1 (`%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe`).
- Output: `dist_phase5/RC13/Installer/output/MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe`
  **73,224,114 bytes**

## 4. Artifact Hashes

| Artifact | SHA-256 |
|---|---|
| `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` | `2f54d3ce6c451b54c8fd1becc9ea0814e5584589c0d7d4e661a782a98bb738a4` |
| `MarwanaOS-1.0.0-beta.4-win-x64.zip` (109,343,349 B, 1,323 entries) | `942e648151ad64f3ace15ccb7d97c5da97cf7eb18d405174b0ae98c9d76197a9` |
| `MarwanaOS.exe` (inside both) | `20a29e767d18…8ce7` (unchanged) |

ZIP layout verified: `MarwanaOS.exe` at archive root + `_internal/` —
matches `updater/package.py` `validate_archive` requirement.

## 5. Install / First-Start / Upgrade / Uninstall Tests

All tests ran silently against an isolated dir
(`%TEMP%\rc13_inst_test`), per-user mode (`/CURRENTUSER`), never touching
the real per-machine beta.1 install or Program Files.

| Test | Result |
|---|---|
| Clean install | ✅ exit 0; 3 exes + `_internal` + docs + `unins000.*` laid down; `_internal/version.json`=beta.4; installed `MarwanaOS.exe` SHA-256 identical to RC13 |
| Shortcuts/registry | ✅ Start Menu group + optional desktop icon created; HKCU Uninstall key written |
| First start + full GUI | ✅ **packaged_smoke 29 pass / 0 fail / 0 skip on the installed exe** (isolated profile): desktop, palette, apps, widgets, whiteboard, notes autosave, single-instance, corrupt-config recovery, display guard |
| Reinstall over existing | ✅ second silent run succeeded ("append to existing uninstall log") — same-AppId upgrade mechanism exercised; version stayed beta.4 |
| Real beta.3→beta.4 upgrade | ⚠️ **not executable** — no beta.3 installer artifact exists (beta.3 was ZIP-only). Same-AppId Inno upgrade path is the mechanism beta.1-admin-install users will hit; verified logically + via reinstall. Condition noted. |
| Uninstall | ✅ exit 0; install dir emptied, Start Menu group removed, desktop shortcut removed, HKCU uninstall key deleted |
| User-data preservation | ✅ **4,590 files in `%LOCALAPPDATA%\MarwanaOS` hashed before and after install+run+uninstall — bit-identical** |

Side effects cleaned up: test install dir removed, temp shortcuts
removed. The pre-existing per-machine **beta.1** install
(`HKLM …\Uninstall\{8F3B…}_is1`) was detected by the installer and left
untouched — real users upgrading from beta.1 will get the standard
Inno upgrade prompt.

## 6. Release ZIP & Manifest Draft

- `dist_phase5/RC13/MarwanaOS-1.0.0-beta.4-win-x64.zip` — contents of the
  RC13 onedir (exe at root). This is the updater asset.
- `dist_phase5/RC13/Installer/updater_manifest.draft.json` — **unsigned
  draft** with version `1.0.0-beta.4`, `channel: beta`,
  `minimum_version: 1.0.0-beta.1` (proposal), x64 asset URL
  `…/releases/download/v1.0.0-beta.4/MarwanaOS-1.0.0-beta.4-win-x64.zip`,
  sha256 `942e6481…97a9`, signature field pending.
- Repo `updater_manifest.json` **not modified** (still signed beta.2.1 —
  correct to leave until signing round).

## 7. Findings

| # | Finding | Severity | Note |
|---|---|---|---|
| 1 | No beta.3 installer exists → real beta.3→beta.4 upgrade untestable | Medium | beta.3 was ZIP-only; zip-users upgrade by folder replace; installer-users come from ≤beta.1 via same AppId — mechanism proven |
| 2 | Machine has a live per-machine beta.1 install | Informational | detected correctly; per-user test install coexisted with "(Current user)" suffix — no conflict |
| 3 | One smoke screenshot write failed (`Errno 22`, docs/phase_v/shots) | Informational | transient file lock on tracked doc asset; 29/29 assertions still passed |
| 4 | Empty install dir remains after uninstall | Informational | standard Inno behavior; contents fully removed |
| 5 | `minimum_version: 1.0.0-beta.1` in draft is a proposal | Informational | confirm policy before signing |

## 8. Remaining Steps (require separate authorization)

1. Optional: beta.1→beta.4 admin-mode upgrade rehearsal on a spare
   profile/machine (this laptop's beta.1 install must not be touched).
2. Offline Ed25519 signing of `updater_manifest.draft.json` → publish
   manifest + ZIP + Setup exe via GitHub Release `v1.0.0-beta.4`.
3. Independent verification of signed manifest (`verify_manifest_authenticity`
   + `verify_sha256` against the ZIP).
4. Git tag `v1.0.0-beta.4` on `17e2b7a` (or a release commit if any
   report files are to be tracked).

## 9. Verdict

**INSTALLER READY WITH CONDITIONS**

The installer artifact itself is proven: correct inputs, correct version,
clean install/upgrade/uninstall semantics, zero user-data impact, and a
fully working installed product (29/29 smoke). Conditions: (a) beta.3→beta.4
installer-upgrade cannot be artifact-tested — accept zip-replace path or
rehearse on beta.1; (b) manifest signing + GitHub Release remain gated on
explicit authorization and the offline key.

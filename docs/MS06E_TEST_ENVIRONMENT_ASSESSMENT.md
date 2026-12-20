# MS-06e — Packaged-Test Environment Assessment (Workstream D)

READ-ONLY reassessment. Daily Galaxy Book4 Edge stays untouched.

## Verdict: **CONDITIONALLY UNBLOCKED — new €0 candidate identified**

## Previously established (unchanged)

- Windows Sandbox: ABSENT on Win11 Home (exe missing, feature Pro-gated).
- Hyper-V / WSL2: Pro-gated or unavailable.
- Daily machine: no MSIX installs, no cert trust, no system changes —
  all hard boundaries.

## NEW finding — GitHub Actions hosted runner (reassessment)

The repo `github.com/marwana201/MarwanaOS` is **public** (verified:
HTTP 200 unauthenticated). For public repos, GitHub Actions
`windows-latest` runners are:

- **€0** — unlimited minutes on public repos.
- **Fully isolated** — ephemeral Azure VM, destroyed after job; the
  daily laptop is never touched.
- **Capable** — Windows 11/Server image, can install a test-signed
  `.msix`, run the app headlessly or with a desktop session, execute
  Tier-3 install/uninstall/WebView2/file-access probes.

### What a CI-runner Tier-3 pass CAN validate

- MSIX install/uninstall/upgrade lifecycle.
- Packaged launch, single-instance mutex, channel detection
  (`store` vs `github`).
- Shared-data map resolution under package identity.
- WebView2 runtime behavior, file-access boundaries.
- x64 package on x64 runner.

### What it CANNOT validate (honest limits)

- **ARM64-native** performance/behavior — runners are x64; ARM64
  would run emulated at best (and `windows-latest` has no ARM64 SKU).
- **Store-signed** package — CI uses a TEST cert (G4), not Store
  identity (G1); Store certification itself remains a Microsoft gate.
- Real user-data migration scenarios needing owner data.

### Prerequisites (all future authorized work)

1. Owner approval to add/extend a CI workflow (new workflow file —
   code change, future phase).
2. G4 test-signing authorization (ephemeral cert generated IN the
   runner — see SIGNING_SECURITY_PLAN).
3. A buildable `.msix` — `tools/msix_build.py` works with a TEST
   publisher identity for validation purposes (identity_blocked only
   applies to REAL store identity; a test CN suffices for Tier-3
   mechanics).

## Other options reassessed

| Option | Verdict |
|---|---|
| Second physical device | Still valid if owner has one (N1 unanswered) |
| VM software on daily machine | Requires install = system change → NOT allowed without explicit owner authorization; €0 tools exist (Hyper-V absent; VirtualBox/VMware Workstation Player free) but installing them IS a system change |
| Cloud VM (€0 tiers) | GitHub Actions runner IS the €0 cloud VM — superior to generic cloud free tiers (no card, no expiry traps) |

## Recommendation

**G3 → CONDITIONALLY READY via GitHub Actions runner**, pending owner
approval of the CI-workflow approach + G4 signing authorization. This
does NOT close the gate — it defines the execution path. ARM64-native
validation remains blocked pending hardware/VM decision (N1/N2).

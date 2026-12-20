# MS-06c.1 — Zero-Cost Test Environment (owner decision D3: €0)

## Verified facts (read-only checks performed)

- `C:\Windows\System32\WindowsSandbox.exe` — **NOT PRESENT**.
- `WindowsSandboxClient.exe` — **NOT PRESENT**.
- `Get-WindowsOptionalFeature` requires elevation → could not query
  feature state without admin (boundary: no system changes; elevation
  query itself was denied).
- Conclusion: **Windows Sandbox is unavailable** on this Win11 Home
  machine (feature absent, and Sandbox requires Pro/Enterprise anyway).

## €0 options re-assessed

| Option | Cost | ARM64 native | Feasible on this hardware? | Verdict |
|---|---|---|---|---|
| Windows Sandbox | €0 | yes | **NO — absent/Pro-gated** | ELIMINATED |
| Hyper-V VM | €0 | yes | NO — Hyper-V not on Home | ELIMINATED |
| WSL2 | €0 | n/a (Linux) | yes but can't run Windows apps | USELESS for MSIX |
| Dev Drive / second OS partition | €0 | yes | would need reinstall/dual-boot = system change | REJECTED (boundary) |
| Windows 11 Enterprise **eval** VM image | €0 (90-day eval, legal) | x64 only (no ARM64 eval image known) | needs a host that can virtualize — Hyper-V absent → could use VirtualBox/VMware Workstation Player (free) IF ARM64 guest support exists — VirtualBox added ARM64 Windows support experimentally; UNVERIFIED | CONDITIONAL — x64 eval on VM possible; ARM64 native still uncovered |
| Free cloud tiers (GitHub Codespaces, Azure free trial) | €0 tier / trial | x64 Linux/Windows limited | Codespaces = Linux only; Azure free trial needs card + creates account = owner action | NOT viable for Windows GUI testing without owner account |
| Second physical PC | hardware cost | depends | owner-owned | only if owner already has one |

## Honest conclusion

**There is NO verified €0 path to ARM64-native packaged MSIX testing
on the current hardware/software.** The options that remain:

1. **VirtualBox/VMware Player + Windows 11 ARM64 or x64 eval** —
   free software, but: (a) needs owner authorization to install
   virtualization software (system change on daily machine — borderline
   under "no system modifications"), (b) ARM64 Windows guest under
   VirtualBox on Snapdragon is experimental/unverified, (c) x64 guest
   under emulation would itself be emulated — weak evidence.
2. **Owner's existing second device** — if any Windows PC exists in the
   household, it solves isolation + possibly x64 natively at €0.
3. **Defer packaged validation** until hardware/software situation
   changes — legitimate choice; keeps everything else ready.
4. **Paid cloud/second PC** — excluded by D6 (€0).

## Recommendation

Ask owner: (a) does a second Windows device exist? (b) is installing
free virtualization software on the daily machine acceptable, or must
the daily machine stay completely untouched? Until answered:
**Tier-3 packaged validation = BLOCKED (environment)**, all prep READY.

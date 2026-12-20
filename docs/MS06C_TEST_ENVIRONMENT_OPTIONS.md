# MS-06c — Test Environment Options

Daily machine (fixed constraints): Galaxy Book4 Edge, Snapdragon X Plus
(ARM64), Windows 11 **Home**, 16 GB RAM. Treated as production — NO
cert-trust, MSIX installs, admin changes or system modifications.

## Options compared

| Option | Cost | Setup effort | ARM64 native? | Isolation quality | Win11 Home compat | Verdict |
|---|---|---|---|---|---|---|
| **A. Daily machine** | €0 | none | yes | NONE — forbidden by boundary | yes | REJECTED for installs |
| **B. Windows Sandbox** | €0 | low | yes (if available) | excellent (disposable) | requires Pro/Enterprise — **Home likely lacks it** | VERIFY availability; probably BLOCKED on Home |
| **C. Hyper-V/WSL2 VM on daily host** | €0 | medium | yes (ARM64 VM) | good | requires virtualization — on Home, Hyper-V is NOT available; WSL2 works but is Linux-only | PARTIAL — WSL2 can't run Windows apps |
| **D. Second Windows PC (x64)** | hardware (owner) | medium | no (x64 native!) | good | any edition | BEST long-term — covers native x64 gap; needs owner hardware |
| **E. Cloud Windows VM (Azure/MS dev tools)** | paid (~€€/mo) | medium | x64 only | good | yes | cost — no spending authorized |
| **F. Free Windows dev VM images** | €0 software; needs host capable of running them | high | x64 eval images exist (90-day) | good | yes | Windows 11 Enterprise eval is x64 — does NOT cover ARM64 native; ARM64 Windows eval availability limited |
| **G. Test-signing on daily machine** | €0 | low | yes | POOR — modifies trust store (forbidden) | yes | REJECTED — cert-trust banned |

## Realistic assessment

1. **Verify Windows Sandbox first** — `WindowsSandbox.exe` may exist even
   on some Home builds via optional features; CHECK ONLY (read-only
   check is allowed: `Get-WindowsOptionalFeature` or file presence).
   If present → best €0 isolated ARM64-native path.
2. **If Sandbox absent**: ARM64-native packaged testing has NO €0
   isolated path on this hardware — options are owner hardware (D) or
   paid cloud (E). This is a genuine OWNER DECISION.
3. **x64 coverage**: a cheap/used x64 Windows PC solves BOTH native-x64
   validation AND provides an isolated install target. Highest-value
   owner action.
4. **Synthetic/prep work that needs NO package**: migration executor
   tests, static validation, channel-logic tests — all already done or
   doable without any environment.

## Recommended sequence (when unblocked)

```
1. Check Sandbox availability (read-only) → if yes: all Tier-3 there
2. Else: owner decides — second PC vs cloud vs defer ARM64 packaged tests
3. x64 PC (if acquired) → native x64 matrix + isolated installs
4. Daily machine remains untouched throughout
```

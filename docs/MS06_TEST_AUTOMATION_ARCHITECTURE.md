# MS-06 — Test Automation Architecture

Design only. Maps the required 4 tiers onto automation reality,
using verified MS-04.4 results honestly.

## Evidence legend
PASS = executed & passed · STATIC = structure verified, no runtime ·
BLOCKED = cannot run in current authorized environment ·
EMU = x64-under-Prism, NOT x64 proof.

## Tier 1 — Static (fully automatable, GO)

| Test | Automation | Env | Privileges | Reliability | Evidence | Status |
|---|---|---|---|---|---|---|
| Manifest XML/schema validation | script (promote `ms04-prototype/static_check.py`) | any OS | none | high | static | DONE (MS-04, ARM64 host) |
| Package file inventory vs payload | script | any | none | high | static | DONE |
| Blockmap/signature presence | script | any | none | high | static | DONE |
| Arch/dependency declarations | script | any | none | high | static | DONE |
| App-inventory audit (16-stable, no beta in Store variant) | new script vs `app_status.py` | any | none | high | static | NOT BUILT — MS-06 task |
| requirements lockfile check | pip-compile diff | any | none | high | static | partial |

## Tier 2 — Isolated runtime probes (automatable, GO on x64 runner)

| Test | Automation | Env | Privileges | Reliability | Evidence | Status |
|---|---|---|---|---|---|---|
| DPAPI round-trip | `ms04-prototype/tier1_tests.py` pattern | Win x64 runner | user | high | runtime | PASS on ARM64-native; rerun on x64 runner |
| Job Object kill-on-close tree | same harness | Win x64 | user | high | runtime | PASS (ARM64) |
| Loopback IPC stress | dedicated port, ephemeral | Win x64 | user | high | runtime | PASS 60/60 (ARM64) |
| Channel detection pos/neg | marker-based probes | any | none | high | runtime | PASS 6/6 (ARM64) |
| Migration copy/verify/rollback | synthetic data only | any | none | high | runtime | PASS (ARM64) |

All Tier-2 tests run WITHOUT install/cert-trust → safe on CI runners.
Port them into `tools/tier1_tests.py` for CI reuse.

## Tier 3 — Packaged runtime (requires install rights; CONDITIONAL)

| Test | Automation | Env | Privileges | Reliability | Evidence | Status |
|---|---|---|---|---|---|---|
| MSIX install/uninstall | Add-AppxPackage | isolated Win11 x64 (test laptop/VM) | admin for some ops | high | packaged | **BLOCKED** — no authorized env |
| Start/stop packaged app | launch installed package | same | user | high | packaged | BLOCKED |
| WebView2 under package | UI automation/smoke | same | user | medium | packaged | BLOCKED |
| StartupTask registration | manifest + log check | same | user | high | packaged | BLOCKED |
| Packaged file access (broadFS?) | capability test | same | user | medium | packaged | BLOCKED |
| Package identity detection | registry/Appx check | same | user | high | packaged | BLOCKED |
| Packaged channel detection | install both variants? | same | user | high | packaged | BLOCKED |
| Migration with real app data | synthetic→real-data rehearsal | same | user | medium | packaged | BLOCKED |

Prerequisite: authorized isolated x64 environment (MS-04.2 laptop —
NOT authorized — or equivalent). Self-signed test cert allowed ONLY
inside that environment.

## Tier 4 — Distribution validation (manual/owner; CONDITIONAL)

| Test | Automation | Env | Privileges | Evidence | Status |
|---|---|---|---|---|---|
| Store-signed package install | Partner Center submission → Store install | real Windows + Store account | owner/publisher | distribution | BLOCKED — needs account + submission |
| Store update behavior | release two builds via Store | same | publisher | distribution | BLOCKED |
| GitHub install + updater E2E | download release → install → update | any Win x64 | user | distribution | partially proven unpackaged; needs tagged release |
| Channel coexistence | Store + GitHub installs side-by-side | test machine | user | distribution | BLOCKED |

## CI integration plan

- `release.yml` gains: Tier-1 static job (always), Tier-2 probe job
  (windows-latest, no admin), Tier-3 job **gated** — runs only on
  self-hosted isolated runner when available; skipped≠pass (gate
  evaluator treats SKIPPED required gate as blocking per
  `core/release_gates.py` semantics).
- Tier-4 never in CI — owner-executed checklist.
- Every test emits machine-readable result (extend
  `ms04-prototype/tier1_results.json` schema) → feeds release gates.

## Honesty rules (carry-over from MS-04)

- ARM64-native probe results ≠ x64 or packaged evidence.
- x64-under-Prism (tools) ≠ native x64.
- SKIPPED/BLOCKED must surface in Owner Console; never auto-PASS.

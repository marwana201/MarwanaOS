# MS-06c.5 — Security Hardening Backlog (P1–P5 recorded, NOT implemented)

From MS-06c.4 remediation plan. Single canonical lockfile architecture
preserved — no additional lock mechanisms proposed.

| ID | Item | Classification | Rationale |
|---|---|---|---|
| **P1** | `data.lock` lockfile around shared-file read-modify-write (config, install_history, notifications, broadcast) via `msvcrt.locking` | **RECOMMENDED BEFORE RELEASE** | Closes the only real data-integrity gap (lost updates vs non-app writers). Not a hard gate because N7 mutex already prevents the primary concurrent-app scenario; but cheap, proven-pattern, high-value hardening that SHOULD land before Store users exist. |
| **P2** | `schema_version` field in `marwanaos.json` + tolerant upgrade path | **RECOMMENDED BEFORE RELEASE** | Future-proofs config migrations; near-zero cost; prevents ambiguous upgrades once real users have data. |
| **P3** | Channel-namespaced runtime dirs (`data\_runtime\<channel>\`) for updater caches | **POST-RELEASE HARDENING** | Prevents theoretical cache collisions; no current corruption path; defer until needed. |
| **P3b** | `.channel` marker + improved second-launch message with channel suffix | **RECOMMENDED BEFORE RELEASE** | Directly serves N7's "clear, actionable explanation" + "identify channel where detectable" — an approved owner requirement; small UX change. |
| **P5** | Orphan temp-file sweep (`.*_*.tmp`) on startup | **POST-RELEASE HARDENING** | Cosmetic cleanup; atomic_write already prevents corruption. |

## Explicit non-goals (per instructions)

- No implementation in this phase.
- No additional lock mechanisms — ONE lockfile only.
- No weakening of existing gates.

## Classification summary

- Required before Store release (hard gates): NONE of P1–P5 — the five
  hard gates are external (identity/env/signing/thresholds).
- Recommended before release: P1, P2, P3b (owner-facing correctness).
- Post-release hardening: P3, P5.

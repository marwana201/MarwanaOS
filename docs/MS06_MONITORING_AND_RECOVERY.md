# MS-06 — Monitoring, Audit & Recovery

Design only.

## Audit trail layers

| Layer | Mechanism | Retention |
|---|---|---|
| Release events | `core/release_events.py` + `_workflows/*.json` | local, append-only |
| Approvals | `core/release_approval.py` append-only store | permanent (local) |
| CI logs | GitHub Actions run logs + artifacts | GitHub retention (90d default logs; artifacts per config) |
| Test evidence | `tier1_results.json`-style machine-readable results per run | attach to release record |
| Signing registry | record of signed manifests (version, key id, timestamp, signer=owner) | permanent |
| Store submissions | Partner Center submission history + CLI status captures | Microsoft-side + local snapshots |
| Artifact registry | release record → artifact hashes, locations | permanent |

## What gets logged per release

- release record: version, channel, arch, commit SHA, builder, timestamps
- every gate verdict incl. SKIPPED/BLOCKED (never silently PASS)
- approval decision + approver id (`local-unverified` honesty preserved)
- publication transaction ops with op_ids and outcomes incl.
  REMOTE_RESULT_UNKNOWN reconciliations
- manifest signing event (offline step recorded manually)
- Store submission IDs, certification status transitions, rollout %

## Error handling & alerting

- CI failure → workflow status + release state `BUILD_FAILED`/
  `TESTS_FAILED`; Owner Console surfaces it.
- REMOTE_RESULT_UNKNOWN → mandatory reconcile before retry
  (existing transaction design — keep).
- Store certification failure → status poll captures reasons;
  owner notified via console.
- Updater failures client-side → existing safe-fail behavior (refuses
  install, keeps running version) — document in support runbook.

## Recovery procedures

| Scenario | Procedure |
|---|---|
| Bad GitHub release published | publish new patch version (preferred — updaters refuse downgrades); or re-point signed manifest to last-good assets with new version metadata |
| Corrupted manifest commit | manifests append-only; commit corrective signed manifest; never rewrite history |
| Store submission failed certification | fix + resubmit via CLI/Partner Center; previous live version unaffected |
| Store rollout regression | CLI `rollout` halt / Partner Center halt; users keep prior version |
| Compromised Ed25519 key | revoke→rotate per signing doc; ship build with new pubkey BEFORE new manifests |
| Compromised Entra/Store creds | revoke secret/cert in Entra; rotate; audit events |
| User-data safety | updates never touch `%LOCALAPPDATA%\MarwanaOS` (invariant); rollback swaps install dir only — verify packaged in Tier-3 |

## Retention policy (proposal)

- Workflow artifacts: 30 days (current) — sufficient; release assets
  live on GitHub Releases permanently.
- Test evidence JSON: keep with release record indefinitely (small).
- CI logs: GitHub default; export critical run summaries into release
  record before expiry.
- Failed-submission artifacts: keep until root-caused, then archive.

## Status

**GO for design** — extends existing `release_events`/approval/
transaction infrastructure; no new subsystem needed.

# Increment 5.2 — Open Findings

## Resolved this increment

- 6 dead panel-level Escape bindings → rebound on toplevels.
- Window Overview dead arrow/Return nav → restored.
- 5.1 doc error corrected: `<Escape>` alias is NOT dead on
  CTkToplevel (focus artifact); real defect was CTkFrame→canvas
  proxy binding.

## Still open

| Item | Status |
|---|---|
| GUI verification of 6 fixed popups | PENDING-USER (~5 min checklist in GUI_VERIFICATION.md) |
| F-07-rest overall | PARTIALLY RESOLVED — contract + Escape-dismiss layer now consistent for shell popups; Tier-2 dialog migrations (owner_accounts, protected-WIP grabs) remain for a later scoped pass |
| `confirm_dialog` adoption | available, unused — native messagebox covers existing confirms |
| Focus-restore explicit assertion | test-hardening item, unchanged |
| Full dialog matrix (68 sites) | Tier 3/4 classified by pattern; per-site reads not exhaustive |

## Classroom acceptance

8/8 PENDING-USER — unchanged; no classroom component touched.

## F-07-rest accurate status

The *Escape-dismissal* sub-problem is now resolved for all
desktop shell popups. Remaining F-07-rest scope = per-app
modal-classification migrations (Tier 2), which are
lower-risk now that the contract exists.

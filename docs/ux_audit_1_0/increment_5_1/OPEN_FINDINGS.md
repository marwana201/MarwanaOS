# Increment 5.1 — Open Findings

## F-07-rest status after 5.1

**PARTIALLY RESOLVED — contract exists and is proven; bulk
migration deliberately deferred.**

- ✅ Shared contract (`ui/dialogs.py`) implemented + tested.
- ✅ Modality explicitly classified (MODALITY_CLASSIFICATION.md).
- ✅ 1 high-priority dialog migrated (owner_console confirm).
- ⏳ ~10 grab_set sites + ~36 Escape sites remain per-app —
  most are app-shell/modeless (correct as-is) or protected WIP.
- ⏳ Dead `<Escape>` bindings: any existing `bind("<Escape>")`
  on a CTkToplevel is silently non-functional — worth a
  follow-up sweep to convert to `<KeyPress-Escape>` or migrate
  to the contract. **This is the most concrete remaining
  defect class.**

## Open items

| Item | Owner | Notes |
|---|---|---|
| Dead `<Escape>` bindings sweep | next increment | grep `bind\("<Escape>"` on CTk widgets; convert or migrate |
| owner_accounts ×4 auth dialogs | next increment | sensitive flows — dedicated review |
| math_studio / marwana_chat_parts grabs | after user WIP lands | B6-MS9 / M6-6 protected |
| chat_window / command_palette modality | next increment | verify modeless intent first |
| Focus-restore assertion | test hardening | relies on Tk grab semantics |
| Exception-path grab release test | test hardening | `_release_grab` swallows by design |
| Full per-dialog matrix (68 sites) | optional | Tier 2-4 classified by pattern, not all read |

## Classroom acceptance

8/8 tests remain **PENDING-USER** — unchanged, no revalidation
needed (owner console not in classroom scope).

## Readiness impact

Dialog consistency moves from "inconsistent, no contract" to
"contract proven on 1 dialog + reusable". F-07-rest cannot be
marked resolved until the Escape-binding sweep and Tier-2
migration decision are done.

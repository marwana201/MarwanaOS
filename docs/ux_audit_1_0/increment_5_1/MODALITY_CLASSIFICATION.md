# Increment 5.1 — Modality Classification

Rule: modality is **explicit**, never inferred. `grab_set` only
where a decision genuinely requires one.

| Class | Behavior | Contract params | Examples |
|---|---|---|---|
| Decision modal | grab + focus + Escape=cancel | `modal=True, escape_closes=True` | owner_console confirm (migrated), owner_accounts auth prompts, destructive confirms |
| Guarded modal | modal + `on_escape` unsaved-work guard | `modal=True, on_escape=guard` | editors with dirty state (none migrated yet — candidates in Tier 2) |
| Modeless utility | no grab; Escape optional | `modal=False, escape_closes=False` | start_menu, quick_settings, window_overview, notification_center |
| App shell | plain CTkToplevel, managed by window_manager | n/a — NOT a dialog | file_manager, notes, settings, calculator main windows |
| Transient info | short-lived, self-dismissing | `modal=False, escape_closes=True` | toasts, tooltips, model_catalog (F-09 false positive — transient by design) |

## Findings that drove the classification

- 10 files hand-rolled `grab_set` with **no Escape binding and
  no explicit release path** — Tk releases grabs on destroy, but
  nothing guaranteed `on_close` cleanup or parent-destroy
  handling. The contract makes release+cleanup unconditional.
- ~36 files implement Escape inconsistently (`<Escape>` alias
  does not fire on CTkToplevel — only `<KeyPress-Escape>`).
  This is a *real defect class*, not cosmetic: several existing
  Escape bindings are silently dead.
- Desktop shell surfaces (start menu, quick settings, overview)
  are intentionally modeless — forcing modal would be a
  regression. They stay Tier 4, un-migrated.

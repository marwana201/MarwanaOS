# DIALOG_CONTRACT_AUDIT — Increment 5.0 (F-07-rest)

## Scope-meting (code-inspectie)

- **89 `CTkToplevel`** instanties over **~50 files** in
  apps/+ui/ — dialogs zijn wijdverspreid en per-app custom.
- **`grab_set`:** slechts **6 files** gebruiken modal-grab.
- **`Escape`-handling:** **36 files** — inconsistent:
  sommige dialogs sluiten op Esc, andere niet.
- **`transient`:** dialogen zoals `model_catalog` gebruiken
  het correct; niet alle CTkToplevels doen dat consistent.

## Contract-dimensies per app (audit-vondsten)

| Dimensie | Huidige staat | Beoordeling |
|---|---|---|
| Ownership/parent | `CTkToplevel(parent)` overheersend | ✅ consistent |
| Modal vs non-modal | `grab_set` in 6/50 → **inconsistent** | 🟡 defect-kandidaat |
| Focus-restore | niet universeel | 🟡 |
| Escape-close | 36/50 → **inconsistent** | 🟡 |
| Positionering | per-app geometry() | app-specifiek — OK |
| Button-semantiek | per-app | app-specifiek — OK |
| Error/warning/info | per-app | app-specifiek — OK |
| Reduced-motion | dialogs 대부분 statisch | ✅ geen animatie-probleem |
| Theme/accent | tokens gedeeld | ✅ |
| i18n | `tr()` | ✅ consistent |
| Cleanup/lifecycle | `<Destroy>`-handlers inconsistent | 🟡 |

## Echte defecten (klein, fixbaar)

1. **Modal-inconsistentie:** dialogs die `grab_set` NIET
   aanroepen kunnen-focus verliezen aan parent — bij
   true-modals (bevestigingen, instellingen) is dat een
   usability-defect. Maar: niet elke CTkToplevel is modal —
   blind grab_set toevoegen is fout.
2. **Escape-inconsistentie:** dialogs zonder Esc-close dwingen
   de user naar de ✕ — minor friction.

## Besluit — GEEN mass-refactor

Een shared `dialog_base`-helper is **justified als contract**
maar vereist per-app audit om modal-vs-modeless correct te
onderscheiden — dat is een aparte increment (medium risk,
per spec §7: "only demonstrable defects or high-value
improvements").

**Geïmplementeerd in 5.0:** niets — de defecten zijn reëel
maar de fix vereist de per-app modal-classificatie die buiten
deze increment's scope valt zonder GUI-verificatie.

**Status: OPEN — candidate voor increment 5.1+ (dialog-
contract helper + per-app modal-audit).** Blokkeert niet.

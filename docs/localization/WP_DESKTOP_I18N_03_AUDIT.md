# WP-DESKTOP-I18N-03 · MarwanAI Triage & Audit

Date: 2026-10-18 · Repo `MarwanaOS` · `main` @ `eef8b3f`

## Initial state

- `git status --short`: **549 paths** — unchanged from I18N-02 close.
- No git mutations; protected whiteboard files untouched.

## MarwanAI per-line classification (this phase's inspection)

Legend: UI=localize · PROMPT=preserve · REGEX=preserve ·
PROTOCOL=preserve · TECHNICAL=review · GENERATED=preserve ·
FALSE POSITIVE=document.

### `apps/marwana_chat_parts/providers.py` (~50 inspected lines)

| Line(s) | Text | Class | Action |
|---|---|---|---|
| 50, 65–68, 80–96 | "Automatisch", "Lokaal (Ollama)…", "Cloud (Gemini)…", provider descriptions, "Cloud geselecteerd…" | **UI** | Localize — provider picker labels/descriptions/status |
| 110–198 | model caps, discovery, status-line assembly (`mode_lbl`, `prov`, `txt`) | **UI** | Localize display strings; keep mode keys (`local_only` etc.) as PROTOCOL |
| 216–246 | "☁ Cloud aangevraagd…", consent dialog title/body/buttons | **UI** | Localize |
| 262–308 | consent persistence, metadata `cloud_consent` | **PROTOCOL** | Preserve |
| 316–347 | stream_queue kinds (`chunk/think/status/fallback/done/error`), "Onvolledige provider-response." | TECHNICAL/PROTOCOL | "Onvolledige provider-response." is a user-visible error → UI; queue kinds preserve |

### `apps/marwana_chat_parts/transcript.py`

| Line(s) | Text | Class | Action |
|---|---|---|---|
| 41–122 | search tags, debounce comments | TECHNICAL/FALSE | Preserve |
| 146–150 | "MarwanAI-antwoord" (doc title fallback), "Gegenereerd door MarwanAI", "Standaard" | UI/GENERATED boundary | Title/subtitle = UI chrome → localize; `kind:"worksheet"` PROTOCOL |
| 167–188 | "Opgeslagen als lesmateriaal: {title}", "Opslaan mislukt", "PDF-export mislukt", filetypes "PDF" | **UI** | Localize |

### `apps/marwana_chat_parts/quality.py`

| Line(s) | Text | Class | Action |
|---|---|---|---|
| 46–84 | config keys, message extraction | PROTOCOL | Preserve |
| 137 | "Kwaliteitscontrole mislukt: {exc}" | **UI** | Localize |
| 157–164 | variants/quality payload | PROTOCOL | Preserve |
| 180–183 | status labels "✓ goedgekeurd", "⚠ aandacht", "◐ gedeeltelijk", "✗ controle mislukt" | **UI** | Localize |
| 208 | "annuleerd"/"geannuleerd" error sniffing | TECHNICAL (NL-dependent!) | **Bug-risk**: EN errors won't match — flag for follow-up, do NOT blindly change (behavioral) |
| 219–326 | variant notice, quality dialog title/sections/labels | **UI** | Localize (incl. "Het oorspronkelijke antwoord…", window title) |

### `apps/marwana_chat_parts/sessions.py` (~90 inspected lines)

| Line(s) | Text | Class | Action |
|---|---|---|---|
| 52–77 | sort modes, categories "Vandaag/Gisteren/Deze week/Deze maand/Eerder" | **UI** | Localize category labels ("category" values feed grouping — check whether stored or derived; derived → safe) |
| 117–137 | pin/fav/archive markers, "Nieuw gesprek", "Leeg gesprek", "{n} bericht{en}" | **UI** | Localize (plural suffix is NL-specific — needs plural-aware key) |
| 172–181 | context menu: Openen/Hernoemen/Dupliceren/Favoriet/Vastzetten/Archiveren/Verwijderen | **UI** | Localize |
| 191–202 | rename dialog "Gesprek hernoemen"/"Naam:" | **UI** | Localize |
| 225–253 | archive/delete status + confirm dialogs | **UI** | Localize |
| 263–264 | sort mapping "Laatst bijgewerkt/Naam A-Z/Aangemaakt" | **UI** (menu labels) | Localize labels; keep mapping keys PROTOCOL |
| 286–324 | multi-select counts, bulk archive/delete confirms | **UI** | Localize (plural forms) |
| 429–511 | 3-dot menu: Dupliceren/Opnieuw genereren/Vervolgacties items/Vergelijk modus/export/hernoem/zoek/lesmateriaal/PDF/archive/import/Theme/Lettertype/Weergave/Sneltoetsen/Verwijderen | **UI** | Localize all labels; `show_timestamps` etc. keys PROTOCOL |
| 437–440 | followup prompts ("Leg het vorige antwoord uit…") | PROMPT (sent to model) | **Preserve** — these are LLM instructions, not UI |
| 525–551 | filetype labels "Markdown/HTML/JSON/Tekst", export/import status | **UI** | Localize labels; extensions PROTOCOL |

### Not yet inspected this phase (deferred to I18N-04)

`chat_engine.py` (~92 hits), `marwana_chat.py`,
`marwana_chat_parts/{commands,conversation,dialogs,lesson_flow,memory,worksheet_flow,attachments}.py`,
shell widgets, remaining apps, Connected panes, WebView audit.

## Counts

- Lines inspected: ~230 across 4 files
- UI findings identified: ~80 (not yet implemented)
- PROMPT/REGEX/PROTOCOL preserved: ~60%
- Code changes this phase: **none** (triage-only; implementation
  deferred — see report for reason)

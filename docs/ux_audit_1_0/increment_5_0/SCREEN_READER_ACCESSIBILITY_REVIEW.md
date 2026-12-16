# SCREEN_READER_ACCESSIBILITY_REVIEW — Increment 5.0 (F-13)

## Platform-feiten (code-inspectie)

- **Framework:** CustomTkinter 6.0.0 op Tkinter — CTk-widgets
  renderen via canvas/text-items, **geen** native Win32
  accessibility-tree.
- **Tkinter-a11y:** basis `takefocus`/`-text` bestaan; er is
  **geen** UI Automation/MSAA-provider in Tkinter — screen
  readers (NVDA/JAWS) zien CTk-canvasItems **niet** als
  focusbare controls.
- **Gevolg:** screen-reader-ondersteuning is **platform-
  beperkt**, geen app-defect.

## Application-level-checks (wat WEL werkt)

| Vereiste | Status |
|---|---|
| Keyboard focus/tab-order | ✅ CTk Buttons/Entries takefocus |
| Visible focus indicator | ✅ focus-color op controls |
| Accessible naming (text-labels) | ✅ buttons hebben text |
| Keyboard navigation | ✅ Tab/Enter/Escape (36 files) |
| Reduced-motion | ✅ unified authority |
| Contrast | ✅ tokens |
| State communication (pressed/disabled) | ⚠️ visueel, niet SR |

## Realistische verbeteringen (zonder framework-wissel)

1. **`-text`/label-consistency** — buttons zonder text
   (icon-only ✕/📎/😊) missen accessible names. Toevoegen
   `text` of `-name`/tooltip is **klein en veilig**.
2. **ARIA-achtige tooltips** — CTkTooltip bestaat; consistent
   gebruik op icon-buttons verbetert discoverability.
3. **Focus-visible styling** — consistent focus-ring op alle
   interactive controls (deels aanwezig).

## Besluit

- **Geen framework-migratie** (spec: "do not migrate away from
  CustomTkinter").
- **Geen SR-claim** zonder echte NVDA-test → PENDING.
- Icon-only buttons zonder accessible name zijn een **kleine,
  echte a11y-defect** — maar mass-toevoegen van tooltips is
  een aparte UX-pass (per-app).

**Status: OPEN — platform-limited; kleine app-level wins
geïdentificeerd maar niet in 5.0 geforceerd.** Blokkeert
aacceptatie als "known limitation".

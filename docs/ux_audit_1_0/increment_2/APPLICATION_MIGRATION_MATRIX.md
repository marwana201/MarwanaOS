# VLOEIENDHEID INCREMENT 2.0 — APPLICATION MIGRATION MATRIX (F-08)

Per-app migratiestatus. Geverifieerd via literal-grep + import-checks.
Math Studio/Whiteboard/Glass/Owner = WIP → intentional defer.

| App | Bevindingen | Gewijzigd | Exceptions | Verificatie |
|---|---|---|---|---|
| **settings** | 9 literals: 6 token-dupes (#28536F×3,#4A242E×2,#5A2B36) + accent swatches (#FF9800/#EC407A/#7C3AED) + #FFFFFF/#E6F1F8 | 6 → PANEL_ACTIVE_HOVER/DANGER_HOVER/DANGER_HOVER_STRONG | swatches = accent-keuzes zelf; #FFFFFF/#E6F1F8.theme-specifiek | compile+import OK |
| **display_guard** | 4 literals: #28536F×3 + #E08A8A | 3 → PANEL_ACTIVE_HOVER | #E08A8A soft-error variant → app-specific | compile+import OK |
| **classroom_timer** | 2 literals: #28536F + #1B2836 | 1 → PANEL_ACTIVE_HOVER | #1B2836 eigen surface-shade | compile+import OK |
| **lesson_planner** | 1 literal: #28536F | → PANEL_ACTIVE_HOVER | — | compile+import OK |
| **notes** | 1 literal: #28536F (selection hover) | → PANEL_ACTIVE_HOVER | — | compile+import OK |
| **calculator** | 3 literals: #28536F/#4A242E/#235066 | → PANEL_ACTIVE_HOVER/DANGER_HOVER/accent_soft_hover() | — | compile+import OK |
| **marwana_chat** | 46 literals → overweldigend app-specifiek (scientific_dark theme: bubbles/syntax/grays); 5 exacte token-dupes | #FF6B6B→DANGER, #3A1E24→DANGER_SOFT, #EAF3F8→TEXT, #9FB3C8→MUTED×2 | ~41 theme/syntax/status literals = intentional | compile+import OK |
| **lesson_assistant** | ACCENT_SOFT×5 (geen literals) | geen wijziging — erft accent via alias | — | import OK |
| **glass.py** | ACCENT_SOFT×3 (GLASS_SELECTED+fallback) | geen wijziging — erft accent via alias | — | import OK |
| **math_studio** | 13 literals (#7EE2A8 status-groen, #3D3320 warning-soft dup, #17352A success-soft dup, theme colors) | **GEEN** — user WIP (Fase 2.1 rewrite) | status_badge palette duplication + status tones → deferred tot WIP klaar | — |
| **whiteboard** | web/canvas pad | **GEEN** — WIP + andere rendering-laag | CSS/theming contract, geen CTk | — |
| **owner_*/connected** | eigen UI-laag | **GEEN** — WIP + auth-flow preservatie | — | — |
| **terminal/system_monitor/marwana_ai** | 1-2 literals (#5A6B7A/#7AA2FF/#C6B895×2) | **GEEN** — app-specifieke shades geen token-match | — | — |

## Literal-classificatie (audit ~85 → werkelijke ~30 restanten)

Eerdere `_ux_token_migrate.py` had al surface/text literals
vervangen. Restanten vallen in:

- **Token-dupes (gemigreerd):** ~20 literals → nu tokens.
- **App-specifieke semantics (exceptions):** chat theme, syntax-
  highlight, math status tones, accent swatches, eigen shades.
- **WIP-deferred:** math_studio status-badge palette duplicatie
  (#3D3320/#17352A = SUCCESS_SOFT/WARNING_SOFT tokens) — fixbaar
  maar file is active rewrite.

## Conclusie

Migratie was **selectief**, niet blind: exacte duplicaten gecentraliseerd,
semantic app-colors behouden. Geen app is "hetzelfde gemaakt" —
shared identity via tokens, eigen character behouden.

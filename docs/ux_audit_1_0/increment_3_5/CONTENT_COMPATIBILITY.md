# CONTENT_COMPATIBILITY — Increment 3.5 Phase B

Evidence-based matrix: Math Studio `BLOCK_TYPES` × overdracht via
`document_to_items` → lesson-spec → `insertLesson`.

| Math Studio type | Overdracht | Bestemming | Beperkingen |
|---|---|---|---|
| `text` | **Supported** | text-items (prompt; optioneel antwoord) | — |
| `question` | **Supported** | "N."-kop + prompt; pure-latex prompt → **formula**-item (MathLive); gemengd → platte text | Geen interactions-opgave-types; points → "(n pt)" suffix |
| `graph` | **Supported** | formula-label + **function**-item (echte grafiek) | Ongeldige slope/intercept → placeholder-tekst "(grafiek kon niet worden overgezet)" — expliciet, niet stil |
| `geometry` | **Supported met conversie** | `figure`-veld → polygon/triangle/circle/segment-composities + "Figuur: X"-caption | Alleen rectangle/triangle/circle/cuboid-afbeeldingen; andere figure-strings → caption zonder figuur (zichtbaar, niet stil) |
| `stats` | **Limited** | genummerde kop + prompt-tekst (+figuur indien aanwezig) | Geen-native tabel/chart-objecten — platte tekstweergave |
| `steps` | **Supported met conversie** | "Uitwerking:"-label + prompt | Antwoord-stappen alleen met include_answers |
| `hint` | **Supported met conversie** | "Hint:"-label + prompt | — |
| `answer`/`explanation`/`answer.steps` | **Supported (optioneel)** | "Antwoord:"/"Uitleg:"/"Stap i:"-items in ANSWER_COLOR | **Alleen** als `answers_var` aanstaat; preview waarschuwt expliciet |
| Algebra-resultaat | **Supported** | `algebra_result_to_items` → opgave + solutions als formula-items + interval + stappen | Oplossing is tekst/latex, geen symbolic-engine-object |
| Onbekende block-types | **Supported (degraded)** | zichtbare "Type:"-label + prompt-tekst | Nooit stil weggelaten (`_block_head`) |
| Gemengde latex+tekst in één veld | **Limited** | platte displaytekst (latex NIET gerenderd) | `_latex_only`-regel: alleen exacte-één-latex-segment → formula-item |
| Math Studio editor-state, undo, selections | **Unsupported** | — | Objecten zijn content, geen levend document |
| Whiteboard geometry-constructs (geoStatus etc.) | **Unsupported** | — | WIP-objecten van de webapp; geen export-pad (buiten scope) |

## Item-kind dekking in whiteboard

Geproduceerd: text, formula, function, segment, circle, triangle,
polygon (+ellipse via math_visualizer in les-flow). Allemaal binnen
JS `KINDS`-set → native Quickdraw/math-objecten, geen bitmap-
screenshots.

## Eerlijkheid

- **Geen universele conversie** — matte/platte weergave waar de
  whiteboard geen native equivalent heeft (stats-tabellen, gemengde
  formules).
- Elke fallback is **zichtbaar** (label of placeholder-tekst),
  nooit silent data-loss.
- `skipped_items` in stats is structureel 0 voor dit pad;
  ongeldige items worden al in `normalize_item` geweerd en in de
  preview geteld.

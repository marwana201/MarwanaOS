# DESIGN SYSTEM REVIEW — Post-Increment-2

**Onderzoeksgebied G:** Token/accent/component staat na
Increment 2.0, relevant voor Classroom UX.

## Huidige situatie (BEWEZEN via code + Increment-2 rapport)

### Wat Increment 2.0 leverde

| Wijziging | Status |
|---|---|
| `accent_soft()` live derivation | ✅ Accent-aware, geen restart |
| `ACCENT_SOFT = accent_soft()` alias | ✅ Bestaande consumers auto-compliant |
| 5 nieuwe tokens (`PANEL_ACTIVE_HOVER`, `DANGER_HOVER`, `DANGER_HOVER_STRONG`, `SUCCESS_SOFT`, `WARNING_SOFT`) | ✅ |
| ~20 literals gemigreerd in 7 apps | ✅ |
| `color("accent_subtle")` live resolve | ✅ |
| Component factories accent-compliant | ✅ |

### Open punten uit Increment 2.0 (meegenomen, niet geforceerd)

| Open punt | Status | Classroom-relevantie |
|---|---|---|
| CTk sticky-kleur bij live accent-wijziging | Bestaand gedrag | Middel — widgets updaten niet live |
| `COLORS["accent_hover"]` legacy conditional | Open | Laag — edge case |
| Math Studio badge-duplicatie | Deferred (WIP) | Middel — les-app |
| Visuele handmatige verificatie | Open | **Hoog** — vereist voor classroom claims |
| marwana_chat `scientific_dark` exceptions | Intentional | Laag — app-specifiek |

## Classroom-specifieke designbeoordeling

### Les-gerichtheid van tokens

| Behoefte | Token/Component | Status |
|---|---|---|
| Les-focus (rustig, geen Ablenkung) | `BG`, `SURFACE`, lage accent | ✅ Voldoende |
| Status/feedback (timer, grades) | `SUCCESS_SOFT`, `WARNING_SOFT`, `DANGER_HOVER` | ✅ Nieuw |
| Selectie/active state | `PANEL_ACTIVE_HOVER`, accent_soft | ✅ Nieuw |
| Readability (long lessons) | TEXT primaire + FAINT secondary | ⚠️ FAINT contrast open (P3 uit audit) |
| Touch targets | Geen dedicated size-token | ❌ Zie TOUCH doc |
| Dark/light theme | accent_soft adapts via BG_ALT | ✅ |

### Component-dekking

| Component | Bestaat? | Les-geschikt? |
|---|---|---|
| `button` variants | ✅ | ✅ |
| `card`/`panel` | ✅ | ✅ |
| `empty_state` | ✅ | ✅ |
| `status_badge` | ✅ | ✅ |
| `list_row` | ✅ | ✅ |
| `section_header` | ✅ | ✅ |
| `icon_button` | ✅ | ✅ |
| `tooltip` | ✅ | ✅ |
| **Timer/countdown** | app-level (classroom_timer) | ⚠️ Geen shared timer-component |
| **Lesson progress** | — | ❌ Zou nuttig zijn |
| **Focus/presentation chrome** | — | ❌ Zou nuttig zijn |

### App-specifieke thema's

- **marwana_chat `scientific_dark`** — intentional, les-irrelevant.
- **math_studio badge-duplicatie** — WIP, deferred.
- **whiteboard** — web-side styling, buiten CTk-token-systeem.
- **Overige apps** — token-compliant na Increment-2.

## Tekortkomingen voor Classroom UX

| # | Tekortkoming | Impact |
|---|---|---|
| D-01 | **Geen les-specifieke componenten** — timer, progress, focus-mode ontbreken als shared | Elke app zou eigen bouwen |
| D-02 | **FAINT contrast ongetest** — lange lessen vereisen hoge leesbaarheid | Vermoeidheid |
| D-03 | **CTk sticky-kleur** — live accent-wijziging vereist widget-recreate | Onvolledige live-update |
| D-04 | **Whiteboard buiten tokens** — webapp heeft eigen palette | Visuele discontinuiteit |
| D-05 | **Geen "presentation density"** — geen compact/spacious variant | Canvas-ruimte vs. controles |

## Behoudens (BEWEZEN goed)

- Elegant Floating Glass direction intact.
- Accent propagation werkt nu accent-aware.
- Shared components zijn breed en consistent.
- Geen "dashboard-ification" — rust blijft.

## Acceptatiecriteria (toekomstig)

- Les-specifieke componenten alleen als multi-app need bewezen.
- FAINT contrast ≥4.5:1 op alle surfaces.
- Whiteboard palette alignment (web-side tokens).
- Optionele "presentation density" preset.

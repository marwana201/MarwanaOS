# CLASSROOM_HOME_DESIGN — Increment 3.4 Phase B

## Doel

Wanneer een docent MarwanaOS opent, moet het snel duidelijk zijn:
(1) wat is relevant voor vandaag, (2) wat gebeurt er nu met de les,
(3) wat is de volgende nuttige actie — zonder dashboard-gevoel.

## Ontwerpbeslissing: widget, geen dashboard

De Home-ervaring is **geen** apart scherm of dashboard. Het is één
nieuwe desktop-widget (`lesson_status`) plus één optioneel layout-preset
(`classroom`) bovenop de bestaande widget-infrastructuur. Dit respecteert:

- Één desktop, geen tweede shell (spec 2.1).
- Optioneel & reversibel — preset is selecteerbaar, `clean`/eigen layout
  blijft bestaan (spec 2.2).
- Geen nieuwe state machine — widget leest `lesson_context` read-only
  enstuurt alleen echte actuator-opdrachten (spec 2.3).

## Inhoud per les-toestand

| Toestand (`_ls_key`) | Statusregel | Omgeving | Acties |
|---|---|---|---|
| `idle` | "Geen les actief" (muted) | — | **Les voorbereiden** → MarwanaAI (app-launch, preview→confirm→delivery blijft in chat) |
| `preparing` | "Les wordt voorbereid" | ja | — (alleen status; orchestrator is per-sessie, geen widget-access) |
| `active` | "Les actief" | ja | **Pauzeren**, **Presentatie**, **Focus** |
| `paused` | "Les gepauzeerd" | ja | **Hervatten**, **Presentatie**, **Focus** |
| `ending` | "Les wordt afgerond" | ja | — |
| `unavailable` | "Niet beschikbaar" | — | — |

- Omgeving wordt alleen getoond als die bekend én les relevant is
  (`laptop`/`presentation`/`interactive_board` → NL label).
- Interne termen (LessonMode-waarden, event-namen, fingerprints,
  controller-id's) worden **nooit** getoond — alleen docent-taal.
- `unavailable` ≠ "geen les": facade-fout geeft neutrale
  "Niet beschikbaar", nooit een valse idle-staat.

## Quick actions — alleen echt uitvoerbaar

| Actie | Implementatie | Eerlijk? |
|---|---|---|
| Les voorbereiden | `registry.by_name("MarwanaAI")` + `self_launch` | Ja — echte app-launch, workflow Start in chat |
| Pauzeren / Hervatten | `lesson_controller.get_controller().pause_lesson()/resume_lesson()` | Ja — publieke singleton, `TransitionResult.success` afgehandeld |
| Presentatie / Focus / Desktop | `presentation_mode.get_controller().enter/exit` | Ja — 3.3 authority, geen duplicaat |

**Niet** aangeboden: les beëindigen (ENDING→IDLE vereist orchestrator-
finish die de widget niet kan_safe aanroepen), direct delivery, directe
orchestrator-stappen. Documented in LESSON_FLOW_ENTRY.md.

## Empty state

Zonder les en zonder rooster: widget toont "Geen les actief" + één
rustige primaire knop "Les voorbereiden". Geen verzonnen rooster, geen
lege kaarten, geen misleidende agenda-sectie.

## Visuele richting

Elegant Floating Glass: widget gebruikt bestaande `primary()`,
`font()`, `MUTED`/`ACCENT`/`DANGER`/`TEXT` tokens, `wf._pad()` glass
oppervlak, 26px subtiele knoppen, geen gradients/glows/extra kaarten.
Statuskleur: ACCENT voor lopend, DANGER voor gepauzeerd, MUTED voor
rustig — subtiel, niet schreeuwend.

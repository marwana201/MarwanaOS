# GUI_VERIFICATION — Increment 3.5

## Status: **NIET uitgevoerd** (eerlijk)

Cross-app GUI-verificatie kon in deze sessie niet veilig:

- De repository draait op de OneDrive-map van de gebruiker; een live
  Math-Studio + Whiteboard-samenloop zou de **echte** whiteboard-
  host spawnen en een **echt** document in de docStore schrijven —
  spec §11 verbiedt user-documenten te overschrijven.
- `insertLesson` schrijft per definitie een **nieuw** document in de
  lokale whiteboard-bibliotheek; zelfs een "test" would persistente
  state achterlaten.
- Er is geen sandboxed whiteboard-profiel/fixture die parallel
  draait zonder de user-store te raken (`MARWANAOS_DATA_DIR` is
  wel env-configurable, maar de webapp's localStorage zit in het
  WebView2-profiel — niet triviaal te isoleren).

## Wat WEL is geverifieerd

| Laag | Methode |
|---|---|
| Contract-build/validatie/paginering | 16 headless unittest (groen) |
| Preview-dialog + annuleren + bevestigen | **Echte Tk-interactie** in `test_math_whiteboard_roundtrip.py` — dialog gevonden, VERSTUUR/ANNULEREN echt ingedrukt, deliver op IPC-grens gemockt (44 groen) |
| Whiteboard-insert zelf | Bestaande, aparte dekking: `whiteboard/app/test/lesson-ipc-test.js` (insertLesson+validatie), `tools/_b6ms4_wb_roundtrip_acceptance.py`, `test_lesson_workflow_g476` |
| Document-bescherming | insertLesson-semantiek is ongewijzigde, eerder geteste code; preview-text communiceert "nieuw document" expliciet |

## Handmatige acceptatie-checklist (voor de gebruiker)

1. Open Math Studio → maak werkblad met tekst + vraag + grafiek.
2. Rail "⇥ Whiteboard" → preview toont scope/titel/items/soorten.
3. ANNULEREN → niets gebeurt; herhaal → VERSTUUR.
4. Whiteboard opent met **nieuw** document; vorige whiteboard-doc
   staat nog in de bibliotheek.
5. FormuleItems renderen als MathLive-formules; grafiek als
   echte function-curve; figuren als vector-shapes.
6. `Antw.`-checkbox aan → preview waarschuwt; uit → geen antwoorden.
7. Blok-knop "→ WB" → preview says "Blok", alleen dat blok.
8. Algebra-knop op "2x+3=7"-blok → preview "Algebra-oplossing",
  =formules met oplossingen.
9. Whiteboard host killen → overdracht → nette foutstatus.
10. Dubbelklik/opnieuw versturen → request_id dedup, geen dubbels.

## Conclusie

**Niet GUI-verified.** Componenten zijn los getest; de end-to-end
visuele acceptatie vereist de handmatige checklist hierboven.
Geen valse "gezien"-claim.

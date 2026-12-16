# GUI_VERIFICATION — Increment 3.4

## Status: NIET uitgevoerd (eerlijk)

Deze incremento introduceert zichtbare desktop-wijzigingen, maar GUI-
verificatie kon in deze sessie **niet veilig** worden uitgevoerd:

- De werkrepository draait op een OneDrive-map op de_machine van de
  gebruiker; een live desktop-spawn zou de **echte** MarwanaOS-desktop
  van de gebruiker beïnvloeden (layout overschrijven, widgets
  herschikken, presentatiemodus activeren).
- Er is geen sandboxed/test-desktop Authority in de repo die een
  tweede desktop-instance veilig parallel toestaatoft — `gui_smoke_widgets.py`
  bestaat maar spawn-t de echte surface.
- Spec §11 eist: geen actieve processen terminaten, geen layout van de
  gebruiker overschrijven, geen personalisatie wijzigen zonder restore.
  Een "proef-preset" zou `persist_layout` triggeren → user-layout
  risico. Dat is niet acceptabel zonder expliciete gebruiker-instructie.

## Wat WEL is geverifieerd

- **Code-level integratie:** `_BUILDERS` bevat `lesson_status`;
  `preset_layout("classroom")` produceert gevalideerde instances;
  `validate_layout`/`serialize_layout` ongewijzigd.
- **Logic tests:** 16/16 headless groen (mapping, actions, lifecycle,
  unavailable-paths).
- **Regressies:** 54+23+21 green — geen bestaande widget/preset/mode
  gebroken.
- **Contract-checks:** `TransitionResult.success`, `ModeResult.ok`,
  `subscribe_lifecycle`/`unsubscribe` signatures gematcht tegen bron.

## Handmatige checklist voor de gebruiker (GUI_VERIFICATION follow-up)

1. Open MarwanaOS → desktop normal (ongewijzigd).
2. Open widget/library of layout-presetkeuze → kies **"Klaslokaal"**.
3. Verwacht: `lesson_status`-widget met "Geen les actief" + knop
   "Les voorbereiden"; `classroom_timer`, `agenda`, `clock`, `system`,
   `math_access`, `timer_access`_arranged.
4. Start een les via MarwanaAI → widget updatet naar "Les actief" +
   Omgeving + Pauzeren/Presentatie/Focus.
5. Pauzeer → "Les gepauzeerd" + Hervatten. Hervat → actief.
6. Presentatie/Focus → widget-toestand + desktop-mode consistent;
   "Desktop"-knop keert terug.
7. Verwijder `lesson_status` via widget-menu → geen errors, geen
   layout-corruptie; preset terug naar eigen layout werkt.
8. Controleer: geen overlap, leesbare tekst, accent consistent met
   thema, reduced-motion respected (widget animeert niet).

## Conclusie

**Niet GUI-verified.** Visuele acceptatie is-code-reviewed en
logic-tested maar niet pixel-bevestigd. Dit wordt als open item in het
final report geflagd — geen valse "gezien"-claim.

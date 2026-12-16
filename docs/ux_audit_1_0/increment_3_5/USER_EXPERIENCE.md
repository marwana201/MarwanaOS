# USER_EXPERIENCE — Increment 3.5 Phase F

## Flow (docent)

1. Math Studio: werkblad/blok/algebra voorbereiden (bestaande UI).
2. Bestaande actie kiezen: rail "⇥ Whiteboard", per-blok "→ WB",
   of algebra-knop — **geen nieuwe toolbar-knop toegevoegd**.
3. Preview-dialog: scope, titel, aantal items/pagina's, inhoud-
   soorten, antwoord-waarschuwing, bestemming-notitie.
4. VERSTUUR of ANNULEREN.
5. Bevestigen → status "…overdracht naar Whiteboard…" → whiteboard
   opent/toont met het nieuwe document erop.

## Context-aware gedrag

| Situatie | Gedrag |
|---|---|
| Whiteboard-host draait al | Singleton hergebruikt; `insertLesson` laadt het nieuwe doc in hetzelfde venster — géén tweede instance, géén concurrentie |
| Whiteboard niet open | `_ensure_host` spawn (warmup kan al gedraaid hebben) of browser-fallback; `/__wb_show` toont/maximaliseert |
| Browser-fallback | Zelfde contract; tab per open (bestaand gedrag) |
| Huidig whiteboard-document | Blijft in bibliotheek; docente kan terug via document-lijst |

## Venster-gedrag

- Geen focus-steal buiten de whiteboard-show die de teacher zelf
  bevestigde; geen minimizen van andere apps; geen layout-wijziging;
  Presentation/Focus Mode onaangeroerd (de insert is content, geen
  desktop-operatie).
- Overgang is voorspelbaar: dialog in studio → whiteboard venster
  met het nieuwe doc — één handeling, geen tussenvensters.

## Fout-UX

- NL-statusregel in de studio-statusbar (geen blocking dialogs
  behalve de preview zelf).
- Bekende fouten mapped: host onbereikbaar / timeout / geweigerd /
  generiek met error-code.
- Geen busy-knoppen: dialog sluit direct bij bevestigen; status
  is informatief.

## Toegankelijkheid & i18n

- Dialog: CTk-defaults (Tab-focus, Enter/Space op buttons), leesbare
  contrasten via design-tokens, geen custom key-handling nodig.
- Alle docent-strings NL, consistent met de rest van Math Studio.
- Reduced-motion: dialog animeert niet; geen extra motion
  geïntroduceerd.
- Geen JSON/tech-meta in de preview — docente ziet geen request_id,
  spec_version of item-dicts.

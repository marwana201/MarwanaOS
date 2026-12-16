# PREVIEW_AND_CONFIRMATION — Increment 3.5 Phase D

## Preview-oppervlak

Modal `CTkToplevel` in Math Studio (`_wb_preview_send`), transient +
grab_set — géén nieuwe shell, géén dashboard.

Getoond (alleen docent-taal, geen JSON/metadata):

- **Scope** — "Heel werkblad" / "Blok" / "Algebra-oplossing"
- **Titel** — documenttitel zoals in de studio
- **Omvang** — "N items over M pagina('s)"
- **Inhoud** — soorten in het NL: "tekst, formules,
  functies/grafieken, …" (uit `preview_summary.kinds_nl`)
- **Antwoord-waarschuwing** — alleen als `answers_var` aanstaat:
  "Inclusief antwoorden — die worden zichtbaar op het whiteboard."
  (DANGER-kleur, boven de grijze notitie)
- **Bestemming** — "Er wordt een nieuw Whiteboard-document gemaakt;
  je huidige whiteboard blijft behouden."

Acties: **VERSTUUR** (primary) / **ANNULEREN** (ghost). Escape/close
valt terug op annuleer-gedrag (destroy zonder send).

## Bevestiging

- Bevestigen → dialog sluit → `_wb_deliver_async` → status
  "…overdracht naar Whiteboard…" → async deliver → resultaat.
- De teacher beslist: scope keus (welke knop), answers-vlag,
  bevestigen of annuleren. Geen auto-delivery, geen les-start.

## Bestaand-document-bescherming

`insertLesson()` (ongewijzigd) bouwt een **nieuw**
`WhiteboardDocument` uit de payload; de webapp doet
`docStore.flush()` + `docStore.replace(doc)` + `loadDocument(doc)`.
Het voorgaande document blijft in de bibliotheek staan — commentaar
in `main.js`: "Het bestaande document blijft onaangeroort in de
bibliotheek". **Geen** pagina/objekt-vervanging, **geen** delete,
**geen** overwrite van het actieve document.

## Stale-preview / changed-destination

De preview vastlegt de **payload** (items+spec), niet de
whiteboard-staat. Tussen preview en bevestigen kan de whiteboard
ander content tonen — dat is veilig omdat de insert **altijd een
nieuw document** maakt; er is geen "verwachte pagina" die kan
verouderen. Document-wijziging tijdens transfer is daardoor per
definitie onschadelijk. (Een in-place-variant zou dit wél vereisen —
precies waarom die niet is gekozen.)

## Annuleren

`_cancel()`: grab_release + destroy. Er is op dat moment **geen**
POST gedaan (build+preview zijn pure operaties) → bron-document
ongewijzigd, bestemming ongewijzigd, geen pending transfer,
geen thread, geen request_id verbruikt.

## Fallback-pad (browser-mode)

Zelfde contract: `_ensure_fallback` serveert dezelfde endpoints;
`deliver_lesson` werkt identiek. Browser opent een tab per open —
bestaand gedrag, niet door 3.5 gewijzigd.

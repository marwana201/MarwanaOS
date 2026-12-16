# MarwanAI Animation Roadmap — inventaris na WP-24E

**Datum:** na WP-24D-FINAL + WP-24E
**Status:** inventaris + voorstel volgende fase — geen implementatie

---

## 1. Geleverde fases (geïntegreerde staat)

| Fase | Inhoud | Status |
|---|---|---|
| Phase 1 (WP-01 t/m 20) | Animatie-engine, catalogus-designs, didactische scores, outcome-gate, creative generation | Geaccepteerd (WP-20: GO WITH LIMITATIONS) |
| Phase 2 (WP-22 t/m 23F) | Advanced interacties, constructies, class_question, predict/choice/drag, Teacher-Led Classroom Mode, integrated validation | Geaccepteerd (WP-23F) |
| Phase 3 (WP-24A t/m 24E) | Whiteboard-lesgeneratie, volledige preview-integratie, dia-isolatie, onderwerp-specifieke lessen, standalone animatiebibliotheek + beheer-UI | 24B ACCEPTED WITH LIMITATIONS; 24C GO; 24D ACCEPTED WITH LIMITATIONS; 24E GO |

## 2. Openstaande gaten uit de rapporten (feitelijk, niet verzonnen)

1. **Opslaan vereist chatcommando** — `sla animatie op` werkt, maar er
   is geen "Opslaan"-knop in de MarwanAI-preview-chrome zelf
   (24D-beperking 1).
2. **Beheer alleen in Whiteboard** — hernoemen/verwijderen/zoeken
   happen in de whiteboard-popover; MarwanAI zelf heeft geen
   bibliotheekscherm (24E-beperking 3).
3. **Bibliotheekbron is read-only na opslaan** — spec-bewerking of
   hergenereren van een opgeslagen item bestaat niet (24E-beperking 1).
4. **Catalogus-breedte** — 24C builders dekken 3 onderwerpen
   (middellijn, Pythagoras, lineair); overige onderwerpen vallen terug
   op de generieke pipeline.
5. **Multidoc-live-test** — architectonisch gedekt, live alleen
   beperkt getest (24D/24E).

## 3. Voorgestelde volgende fase: WP-25 — MarwanAI-side bibliotheek & preview-opslag

**Rationale:** het dichtstbijzijnde, in de roadmap expliciet
voorgespelde gat (24D-rapport §8 noemde preview-chrome-save +
MarwanAI-paneel als logische vervolgfase; 24E voerde de
Whiteboard-kant uit). Voltooit de bibliotheek-loop aan de
MarwanAI-kant zonder nieuwe productrichting.

### Concrete scope (voorstel)

- **"Opslaan in bibliotheek"-knop** in de bestaande
  preview-chrome (`animationPreviewApp.js`), zelfde contract als
  chat-commando: naam + onderwerp vragen, `animation_library.save()`
  met `validate_or_raise`. Geen nieuwe runtime.
- **Bibliotheekpaneel in MarwanAI** — read-only overzicht +
  "open in preview" + "invoegen in Whiteboard" (via bestaande
  `/__wb_insert`-brug of deeplink), optioneel hernoemen/verwijderen
  gespiegeld aan de 24E-acties. Rustige UI, zelfde design-identiteit.
- **Terugkoppeling** — na opslaan vanuit preview: bevestiging +
  item direct vindbaar in Whiteboard-popover (zelfde store, geen
  synchronisatieprobleem).

### Expliciet NIET in scope

- Spec-bewerking van bibliotheekitems (groot, apart traject).
- Nieuwe animatie-onderwerpen/designs (catalogus-uitbreiding is een
  eigen WP als de owner dat wil).
- Wijzigingen aan de geaccepteerde preview-runtime of
  Teacher-Led-modus.

### Afhankelijkheden

- Alle WP-24E-componenten (endpoint, store, UI-patronen) herbruikbaar.
- Vereist owner acceptance van 24D/24E als basis.

## 4. Alternatieven die níet gekozen zijn

- Catalogus-uitbreiding: valuevol maar geen directe dependency;
  beter als aparte fase na WP-25.
- Spec-editor: te groot voor een vervolgstap; alleen op owner-verzoek.

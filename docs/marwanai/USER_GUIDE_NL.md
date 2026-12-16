# MarwanAI — Gebruikershandleiding

MarwanAI is de AI-werkruimte van MarwanaOS voor wiskundedocenten:
chat met lescontext, genereren van gedigitaliseerde wiskundige
animaties, een volledige presentatieruntime en een eigen
animatiebibliotheek die direct in Whiteboard werkt.

---

## 1. Eerste start

1. Open MarwanaOS en start **MarwanAI** (instellingen of launcher).
2. MarwanAI opent als eigen venster met chat links en contexts
   rechts.
3. De eerste start kan even duren terwijl de interface laadt —
   geduld is voldoende, er is geen handmatige configuratie nodig.

## 2. AI-provider instellen

MarwanAI werkt met twee soorten providers:

- **Lokaal (Ollama)** — gratis, offline, vereist dat Ollama
  geïnstalleerd en gestart is. Werkt direct als Ollama draait.
- **Cloud (bijv. Gemini)** — vereist internet en eenmalige
  toestemming via het consent-scherm. Configureer de provider in
  **Instellingen → Chat & provider**.

Als er geen provider beschikbaar is, toont MarwanAI een duidelijke
melding (`PROVIDER_OFFLINE`) — controleer Ollama of de
internetverbinding en probeer opnieuw. Animatie- en lesgeneratie
works voor een groot deel **provider-vrij** (catalogus-designs
en regel-gebaseerde pipelines).

## 3. Wiskundige animatie genereren

Typ in de chat iets als:

- `maak een animatie over de loodrechte middellijn`
- `animatie stelling van Pythagoras`
- `lineaire functie y=ax+b`

MarwanAI doorloopt een deterministische flow:

1. Herkenning van het onderwerp.
2. Keuze van een ontwerp of AI-spec (met validatie).
3. Preview met de volledige runtime: scenes, parameters,
   tijdlijn, presentatiemomenten.

Tijdens de flow kun je bijsturen: *"vertraag de animatie"*,
*"verander de kleur"*, *"ja"* voor Math Studio, of
*"zet in een nieuwe les"* voor Whiteboard.

## 4. Preview en interacties gebruiken

De preview is de **volledige presentatieruntime**:

- **Afspelen/pauzeren** — teacher-led: jij bepaalt het tempo.
- **Prev/Next** door scenes; **Replay** start opnieuw.
- **Interacties** verschijnen op het juiste moment:
  - `construct` — klassikaal construeren (stap voor stap).
  - `predict` — voorspellen vóór de animatie het laat zien.
  - `choice` — meerkeuze.
  - `class_question` — klassikale vraag met alleen "Verder".
- **Parameters** kun je live aanpassen (sliders) om een variant
  te verkennen.

## 5. Animatie opslaan

Zodra een animatie in de preview staat, typ in de chat:

```
sla animatie op
```

MarwanAI valideert de volledige spec en slaat haar op in de
animatiebibliotheek (naam = animatietitel, onderwerp automatisch).
De flow blijft open — je kunt daarna nog previewen of places.

## 6. Animatiebibliotheek beheren

De bibliotheek is het centrale archief voor herbruikbare
animaties — onafhankelijk van lessen.

**In Whiteboard:** klik op de toolbar-knop **Animatie**.

- **Overzicht** — alle opgeslagen animaties met onderwerp.
- **Zoeken** — filter op naam.
- **Filter** — dropdown per onderwerp.
- **Voorbeeld** — opent de volledige preview (zelfde runtime als
  MarwanAI) zonder in te voegen.
- **Invoegen** — plaatst een animatie-object op de actieve pagina.
- **Hernoem** — inline hernoemen (Enter = OK, Esc = annuleren).
- **Verwijder** — twee-staps bevestiging; ingevoegde objecten in
  documenten blijven altijd behouden (snapshot-model).

## 7. Animatie invoegen in Whiteboard

1. Open of maak een Whiteboard-document.
2. Klik **Animatie** in de toolbar.
3. Kies een animatie → **Invoegen**.
4. Het object staat nu op de actieve pagina.

**Presenteren:** rechtermuisklik op het object →
**Animatie presenteren**. De volledige MarwanAI-preview opent als
overlay met alle playback en interacties. Sluiten kan via ✕,
Escape of klik op de achtergrond. De presentatie is per-dia:
wisselen van pagina sluit de overlay automatisch.

Dezelfde animatie kun je op meerdere pagina's of in meerdere
documenten invoegen — elk exemplaar is een onafhankelijke
snapshot.

## 8. Les genereren

Vraag bijv. *"les over de loodrechte middellijn"*. MarwanAI
genereert een **onderwerp-afhankelijke** les (geen vaste
5-pagina-template) met:

- Introductie/voorkennis
- Visuele verkenning
- De volledige animatie als centraal onderdeel
- Redenering, toepassing en conclusie

De les verschijnt als set Whiteboard-pagina's; de animatie staat
op de animatie-pagina en is daar te presenteren.

## 9. Opslaan en heropenen

- Whiteboard-documenten opslaan via het documento-menu; alle
  animatieobjecten (met volledige spec) blijven na herstart
  intact.
- Bibliotheekitems staan in
  `%LOCALAPPDATA%\MarwanaOS\ai_lab\animation_library.json`.
- Bij een corrupt bibliotheekbestand wordt automatisch een
  `.corrupt-<datum>`-backup gemaakt — data gaat niet verloren.

## 10. Veelvoorkomende problemen

| Symptoom | Oplossing |
|---|---|
| "Geen actieve provider" | Start Ollama, of configureer een cloud-provider + consent in Instellingen |
| Animatieflow start niet | Controleer de spelfout; gebruik expliciet "animatie over …" |
| Preview blijft leeg | Sluit en heropen de preview; controleer de internetverbinding bij cloud-generatie |
| Bibliotheek "niet bereikbaar" | Herstart de Whiteboard-host; controleer dat MarwanaOS correct draait |
| Animatie presenteert niet | Rechtermuisklik → "Animatie presenteren"; Escape/✕ sluit de overlay |
| Tekst in verkeerde taal | Taal staat in Instellingen/OS-config; herstart MarwanAI na wissel |

---

*Voor defeitelijke technische details zie
`docs/marwanai/` (rapporten per work package).*

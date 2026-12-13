# MarwanaOS Preview 1.0.0-preview.1 — Handmatige testprocedure

## Starten
1. Dubbelklik op `dist_preview\MarwanaOS\MarwanaOS.exe` (in de repository-map).
2. Wacht ~20 seconden tot het bureaublad verschijnt. Er is géén installatie nodig — de map is portable.
3. De app gebruikt je bestaande MarwanaOS-instellingen en data (`%LOCALAPPDATA%\MarwanaOS`).

## Herkennen dat het een preview is
- Versie `[1.0.0-preview.1]` staat in `version.json` en in Venster → Over/instellingen.
- Preview = testversie vóór 1.0.0. Feedback is welkom via Instellingen → Feedback & Support.

## Veilig afsluiten
- Sluit vensters met de normale sluitknop of Alt+F4.
- Laat de app niet frozen achter — controleer in Taakbeheer of `MarwanaOS.exe` weg is.

## Probleem melden
- Instellingen → **Feedback & Support** → kies categorie → "Open email draft" opent je eigen mail-app (MarwanaOS@outlook.com). Je kunt alles aanpassen vóór verzenden.
- Vermeld bij bugreports: wat je deed, wat je verwachtte, wat er gebeurde, en een screenshot (Win+Shift+S).

## Screenshots opslaan
- Win+Shift+S → Sleep selects → plak in Paint/Kladblok → Opslaan als PNG in `docs\release\desktop_preview_screenshots\en\` of `nl\`.

---

## Tests — vink PASS / FAIL / NOT TESTED aan

### Desktop Shell
| Test | Resultaat | Opmerking |
|---|---|---|
| Start | | |
| Navigatie (Startmenu, Command Palette `Alt+A`) | | |
| Taalkieze (EN ↔ NL) | | |
| Vensterbeheer (openen/sluiten/schalen) | | |

### MarwanAI
| Test | Resultaat | Opmerking |
|---|---|---|
| Venster opent | | |
| Interface laadt | | |
| Providerstatus zichtbaar | | |
| Basisnavigatie/sessie | | |

### Whiteboard
| Test | Resultaat | Opmerking |
|---|---|---|
| Venster opent | | |
| Canvas laadt | | |
| Basisobjecten beschikbaar | | |
| Bestaande documenten blijven intact | | |

### Math Studio
| Test | Resultaat | Opmerking |
|---|---|---|
| Venster opent | | |
| Generatorinterface laadt | | |
| Wiskundige invoer werkt | | |
| Opslaan/openen (indien beschikbaar) | | |

### Connected
| Test | Resultaat | Opmerking |
|---|---|---|
| Venster opent | | |
| Overzicht zichtbaar | | |
| Navigatie werkt | | |
| Verbindingstoestand correct | | |

### Settings & Feedback
| Test | Resultaat | Opmerking |
|---|---|---|
| Taalinstelling wijzigen | | |
| Instellingen opslaan | | |
| Herstart → taal behouden | | |
| Feedback & Support zichtbaar | | |
| Mailto-draft opent (juiste ontvanger) | | |
| "Adres kopiëren" werkt | | |

**Opmerkingen / screenshots:**
____________________________________________

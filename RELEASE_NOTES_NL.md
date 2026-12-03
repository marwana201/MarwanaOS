# MarwanaOS 1.0.0-beta.5 Release Notes (NL)

**Releasedatum:** december 2026
**Platform:** Windows x64 (installer beschikbaar)
**Licentie:** Proprietary

---

## Over deze release

Derde publieke beta. Deze release hardent de in-app updater van begin
tot eind en lost een feedback-probleem in de lesassistent op de taskbar
op.

## Nieuw in beta.5

### Updater-betrouwbaarheid & beveiliging
- **Externe updater-runtime** — de updater wordt nu buiten de
  installatiemap geplaatst (`%LOCALAPPDATA%\MarwanaOS\updater-runtime`)
  voordat hij start. Voorheen draaide de updater ín de map die hij
  verving, waardoor bestanden geblokkeerd konden raken en een
  mislukte update een beschadigde installatie kon achterlaten.
- **Integriteitscontroles bij staging** — de gestageerde updater wordt
  geverifieerd via SHA-256 en de volledige `_internal`-payload via een
  deterministische signatuur (aantal bestanden, groottes en paden). Bij
  elke afwijking wordt de overdracht veilig afgebroken en blijft de
  installatie ongemoeid.
- **Opruiming bij fouten** — als de updater niet start, wordt zijn
  gestageerde runtime automatisch verwijderd; verouderde runtimes
  worden bij het opstarten opgeruimd. Opruimen raakt nooit mappen die
  bij een draaiende updater kunnen horen.
- Ondertekende updates (Ed25519-manifest + SHA-256-geverifieerd
  pakket, automatische backup en rollback) blijven ongewijzigd.

### Lesassistent
- **Feedback bij lege staat** — de taskbarknop voor de lesassistent
  (◈) toont nu een tijdelijke melding ("Er zijn nu geen suggesties.")
  wanneer er geen openstaande suggesties zijn, in plaats van niets te
  doen.
- **Zichtbare foutafhandeling** — als het assistent-paneel niet kan
  worden geopend, wordt de fout gelogd en aan de gebruiker getoond in
  plaats van stil te worden genegeerd.

### Desktop-omgeving
- Custom Windows-shell: geanimeerde bootsequentie, versleepbaar
  desktop, startmenu, taskbar, commandopalette, window overview,
  notificatiecentrum en snelinstellingen.
- Widgets met persistente indelingen, personalisatie-opties en
  nl/en-lokalisatie.
- Single-instance-beveiliging en crash-veilige configuratie-herstel.

### Voor wiskundedocenten
- **Whiteboard** — interactief canvas met pagina's, zoom/pan,
  objectselectie, magnetische uitlijning, tekst, MathLive-
  formule-bewerking, lesmodus en documenten die na herstart bewaard
  blijven.
- **Math Studio** — gestructureerde werkbladblokken, LaTeX-segmenten,
  stapsgewijs oplossen van vergelijkingen (lineair, kwadratisch,
  ongelijkheden),
  undo/redo, autosave en PDF-export.
- **Teacher Workspace** — lespresets, lesson controller met
  contextbewuste aanbevelingen, lesplanner, classroom timer en
  classroom mode.
- **Teaching Library** — gecategoriseerde materialen met favorieten,
  metadata en notities.

### Connected Accounts (preview)
- Account-login, workspaces, chat, share en owner broadcasts zijn
  geïmplementeerd en security-reviewed, maar de Connect-backend is
  **nog niet publiek hosted**. Connected toont een expliciete
  preview-melding en alle lokale functies blijven werken zonder.
- Administrator-login voor school-/eigenaar-deployments is
  inbegrepen.

## Updaten naar beta.5

- **Vanaf `1.0.0-beta.3` of ouder:** installeer beta.5 handmatig —
  download de ZIP, sluit MarwanaOS af, pak uit en vervang je
  installatiemap (of pak uit naar een nieuwe map en werk je snelkoppeling
  bij).
- **Vanaf `1.0.0-beta.4`:** de in-app updater biedt deze release normaal
  aan zodra het beta.5-manifest is gepubliceerd.
- Vanaf beta.5 gebruiken alle updates de gehardene externe-runtime
  updater zoals hierboven beschreven.

## Systeemvereisten

- Windows 10 (64-bit, versie 1903+) of Windows 11 (64-bit)
- x64-processor (Intel of AMD). Windows op ARM64 draait MarwanaOS via
  x64-emulatie — fysiek getest op Snapdragon X Plus alleen.
- 4 GB RAM
- 300 MB schijfruimte

## Aan de slag

1. Download `MarwanaOS-1.0.0-beta.5-win-x64.zip` of
   `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` van Releases.
2. Pak de ZIP uit naar een willekeurige map, of voer de installer uit.
3. Start `MarwanaOS.exe`.

## Bekende beperkingen

- Dit is een **beta-release**. Je kunt bugs of onvoltooide functies
  tegenkomen.
- **Connected accounts zijn preview-only** — er is nog geen publieke
  server; het accountvenster geeft dit expliciet aan.
- AI-functies (MARWANA AI, Marwana Chat-assistent) vereisen een
  lokale [Ollama](https://ollama.com)-installatie of een
  geconfigureerde API-sleutel, en zijn geheel optioneel.
- Fysieke validatie is alleen uitgevoerd op een Samsung Galaxy Book4
  Edge (Snapdragon X Plus, Windows 11 ARM64 via x64-emulatie); andere
  hardware kan afwijken.
- Dynamische constructiemeetkunde in het whiteboard (objecten die aan
  hun ankerpunten gekoppeld blijven) is gepland als
  post-beta.5-enhancement en zit niet in deze build.
- Whiteboard-documenten blijven lokaal bewaard; cloud-sync is niet
  beschikbaar.

## Bugs melden

Meld bugs via
[GitHub Issues](https://github.com/marwana20/MarwanaOS/issues).

---

**Bedankt dat je MarwanaOS uitprobeert!**

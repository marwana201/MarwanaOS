# MarwanaOS 1.0.0 Release Notes (NL)

**Releasedatum:** december 2026
**Platform:** Windows x64 (installer beschikbaar)
**Licentie:** Proprietary

---

## Over deze release

MarwanaOS 1.0.0 is de **eerste stabiele release** van MarwanaOS — een
local-first Windows-desktopomgeving voor wiskundeleraressen. Na vijf
publieke beta's is de kernervaring stabiel verklaard: de desktop, de
whiteboard, Math Studio, de classroom-tools en de utilities zijn klaar
voor dagelijks lesgebruik.

## Hoogtepunten

### Stabiele apps
Digitale Whiteboard, Settings, Calculator, Terminal, File Manager,
System Monitor, Task Manager, Display Guard, Calendar, Classroom Timer,
Teacher Workspace, Notes, Teaching Library, Math Studio, Lesson Planner
en Math Toolbox zijn stabiel in 1.0.0.

### Bèta-apps
- **MarwanAI** — hernoemd van MARWANA CHAT; nu een regulier
  app-venster met dezelfde lifecycle als elke andere app.
- **MarwanaCraft** — sandbox-survivalgame met een update-modus die je
  wereld opslaat en veilig afsluit tijdens app-updates.

### In ontwikkeling
Connected, My Account, MarwanaOS Share, Notifications, Chat en
Workspaces worden meegeleverd in 1.0.0 maar zijn duidelijk gelabeld
"in ontwikkeling" — de Connect-backend wordt nog niet publiek gehost.

### App-waarschuwingen
Apps die niet stabiel zijn tonen een professionele
bevestigingsdialoog voordat ze openen. Je kunt altijd doorgaan,
annuleren of de waarschuwing per app uitschakelen; uitgeschakelde
waarschuwingen kun je resetten via Settings → Apps.

### Whiteboard
Interactief canvas met pagina's, zoom/pan, objectselectie met magnetische
uitlijning, rich text, MathLive-formulebewerking, conceptmaps,
GeoGebra Studio-integratie, persistente documenten en echte fullscreen
die de taskbar bedekt.

### Updater
Ondertekende in-app-updates (Ed25519-manifest + SHA-256-verifieerd
pakket), externe updater-runtime, schijfruimte-check vooraf, automatische
backup, boot-marker-opstartverificatie en rollback die bij elke fout een
werkende installatie herstelt. Gebruikersdata in
`%LOCALAPPDATA%\MarwanaOS` wordt nooit aangeraakt.

### MarwanaCraft Update Mode
Tijdens het downloaden en verifiëren van een update kan MarwanaCraft
worden gespeeld. De wereld wordt automatisch opgeslagen; zodra de update
klaarstaat voor installatie krijgt een actieve sessie 30 seconden
grace period, daarna sluit het spel netjes af — altijd voordat er ook
maar één install-bestand wordt aangeraakt.

## Systeemvereisten

- Windows 10 (64-bit, 1903+) of Windows 11 (64-bit), x64
- Windows op ARM64 draait via x64-emulatie
- 4 GB RAM, ~300 MB schijfruimte

## Installatie

- **Installer (aanbevolen):** voer `MarwanaOS-Setup-1.0.0-win-x64.exe` uit.
- **Portable:** pak `MarwanaOS-1.0.0-win-x64.zip` uit op een willekeurige
  locatie en start `MarwanaOS.exe`.

Verifieer downloads met de SHA-256-checksums die op de releasepagina
worden gepubliceerd.

## Updaten

Ondertekende in-app-updates: Settings → Controleren op updates. De
updater verifieert de manifest-handtekening en package-hash, keeps een
backup van de vorige installatie en rolt bij een fout automatisch terug.

## Bekende beperkingen

- Connected-accounts zijn in ontwikkeling; er is geen publieke backend.
- MarwanAI en MarwanaCraft zijn bèta.
- De installer is niet Authenticode-ondertekend; Windows SmartScreen kan
  bij de eerste start waarschuwen.
- Dynamische constructiegeometrie in de whiteboard is gepland voor een
  verbetering na 1.0.0.

## Bugs melden

Meld bugs via [GitHub Issues](https://github.com/marwana201/MarwanaOS/issues).

**Bedankt voor het gebruik van MarwanaOS!**

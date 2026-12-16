# WP-MARWANAOS_DESKTOP_PREVIEW_09 — Findings

Classificatie: **P0** releaseblokkerend/dataverlies · **P1** belangrijk · **P2** merkbare UX/kwaliteit · **P3** polish.

## P0 — releaseblokkerend of dataverliesrisico

**Geen bewezen P0-bevindingen.** Geen crashes, geen dataverlies, geen config-beschadiging in 10 testsessies;
config-herstel naar `nl` geverifieerd, geen leftover-processen.

## P1 — belangrijke functionaliteit of stabiliteit

1. **Connected-accountoppervlakken onbewezen (BLOCKED, geen defect).**
   Auth-gate werkt correct (`ui/auth_gate.py`, `requires_authentication=True` voor Connected/Chat/
   Workspaces/Notifications/Share/Invitations), maar alle ingelogde functionaliteit is zonder account
   niet te testen. Vereist een testaccount of handmatige evaluatie door de eigenaar.
   *Status: accountafhankelijke beperking — voor externe preview moet dit expliciet gecommuniceerd worden.*

2. **Diepe app-interactie niet geautomatiseerd (NOT RUN, niet FAILED).**
   Tekenen/selecteren/verplaatsen opslaan-heropen in Whiteboard (WebView2) en editor-interactie in
   Math Studio (CustomTkinter) zijn niet klik-geautomatiseerd in deze WP. Vensters openen correct met
   gerenderde content (screenshots + std-dev 6–19), maar "werkt-feel" is-code- en launch-bekwamen.
   *Aanbeveling: één handmatige passe van 15 min per prioriteits-app.*

3. **Graceful shutdown niet getest.** Alle sessies eindigden via `taskkill /F` (test-harness-beperking).
   Normaal sluiten via vensterknop is niet geverifieerd — potentieel risico op niet-opgeslagen
   whiteboard/mathstudio-state bij crashes tijdens echt gebruik is thus onvolledig in kaart.

## P2 — merkbare UX- of kwaliteitsverbetering

4. **App-titels deels niet gelokaliseerd.** `// MATH STUDIO` en `Connected` identiek in EN en NL.
   Vermoedelijk productnamen (bewust), maar consistentie met `// SETTINGS`/`// INSTELLINGEN` is
   minimaal — controleer of marquee-titels vertaald moeten worden.

5. **Geheugen per app-venster ~185–190 MB RSS.** Bij meerdere open apps simultaneously kan dit
   optellen; geen meting van multi-app scenario uitgevoerd (beperking van deze eval).

6. **BroadcastSync poll elke 60 s** continu, ook idle. Klein, maar observeerbaar in logs; overweeg
   backoff of event-driven sync in een volgende iteratie.

## P3 — polish en kleine verbeteringen

7. **`nul`-bestanden** in `whiteboard/app/` en `apps/` — Windows-gereserveerde-naam artefacten
   (waarschijnlijk per ongeluk aangemaakt door shell-redirects). Onschuldig maar opruimen waard.

8. **Tooling-deprecation warnings** (Pillow `getdata`) in test-harness — geen productimpact.

## Bewust uitgestelde functionaliteit (geen bevinding)

- **MARWANA CHAT / MarwanAI: NOT TESTED — IN DEVELOPMENT.** Geen releaseblokkade voor preview;
  wel_blokkerend voor stable 1.0.0.
- Connected-login zonder account: expected limitation, niet als defect gerapporteerd.

## Bewijs

- Screenshots: `docs/preview/screenshots/{en,nl}_{shell_full,settings,mathstudio,whiteboard,connected}.png`
- Vensterdata: titles + geometrie correct per taal (EN `// SETTINGS` vs NL `// INSTELLINGEN` — persistentie PASS)
- Metrics: shell 154→186 MB, ~18–20 s CPU bij ~20 s startup venster; identiek patroon alle apps
- i18n: 2760/2760 keys EN=NL parity, 0 missing
- Tests: 39/39 regressietests PASS
- Logs: `BroadcastSync Pulled 0` continu; geen errors/warnings in app-logs

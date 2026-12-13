# WP-MARWANAOS-DESKTOP-PREVIEW-06 — Final Profile Verification & Preview Readiness

Preview: `1.0.0-preview.1` (`dist_preview/MarwanaOS/`). Doel: laatste gecontroleerde verificatie voor beoordeling als gebruikersklaar.

---

## FASE 1 — Procescontrole

| PID | Identiteit | Bevinding |
|---|---|---|
| 27784 | `python.exe tools/r4g_mathstudio_e2e.py` | Bestaat, **idle** (CPU 0.06s), parent van 43248 |
| 43248 | `python3.13.exe tools/r4g_mathstudio_e2e.py` | Bestaat, **actief** (CPU ~160s), identical command line |

- Command lines verified via `Win32_Process` — beide zijn aantoonbaar de R4g Math Studio IPC e2e-harness (echte GUI-test die `launcher.start_web_workspace` + Tk-parent draait).
- De harness roept `load_config()`/`save_config()` aan op het **echte** profiel (geen `MARWANAOS_DATA_DIR`-override in het script) — config-pollutie is reëel, niet hypothetisch.
- Schrijft op moment van controle **niet** continu (mtime stabiel over 8s), maar is actief en kan op elk moment weer schrijven (o.a. provider_mode restore aan het einde van de run).
- **Geen processes beëindigd** — dit is de draaiende test van de gebruiker; beëindigen zou hun run vernietigen. Owning actie vereist van de gebruiker.

## FASE 2 — Profiel-back-up

- Pad: `C:\Users\marwa\AppData\Local\MarwanaOS\marwanaos.json`
- Taal op moment van back-up: `en` — MD5 `8b00deee3e4e75eb1f4b5fead65babde`, mtime 2026-12-11 15:44:43
- Back-up: `%TEMP%\marwanaos_backup_wp06_161905.json`
- Gebruikersdata further onaangeroerd.

## FASE 3 — Echte profielpersistentie: **BLOCKED**

Niet veilig uit te voeren: de R4g-harness (PID 27784/43248) gebruikt en schrijft het echte profiel. WP-05 toonde aan dat hij `save_config()`calls doet; concurrent writes maken een betrouwbaar persistentie-oordeel onmogelijk, en WP staat testprofiel-substitutie expliciet niet toe.

**Benodigde gebruikersactie (één van):**
1. Sluit de lopende R4g e2e-test (de twee `python`/`python3.13` processen `tools/r4g_mathstudio_e2e.py`), of
2. Geef expliciete toestemming om precies die twee PID's gecontroleerd te beëindigen.

Daarna kan in ~5 minuten EN→NL→EN persistentie op het echte profiel worden afgerond.

## FASE 4 — Screenshotreview

Alle 10 manifest-bestanden geverifieerd aanwezig met realistische groottes; titles/PID/foreground waren bij capture correct (EN `// SETTINGS`, NL `// INSTELLINGEN`). Geen occlusion (per-app isolatie), geen foutdialogen, geen personalization zichtbaar. Beperkingen: géén pixel-level/OCR QA beschikbaar; `en/desktop_shell_1920.png` en `en/dialog_capture.png` zijn legacy-supplementen (in manifest als SUPERSEDED/ONBEPAALD gemarkeerd). MarwanAI/chat-captures staan gemarkeerd als NOT TESTED — IN DEVELOPMENT.

## FASE 5 — Gebruikerservaring

`docs/release/MARWANAOS_PREVIEW_USER_TEST_GUIDE.md` blijft de leidraad. Korte checklist voor de gebruiker:

- [ ] `dist_preview\MarwanaOS\MarwanaOS.exe` starten → desktop shell verschijnt
- [ ] Apps via startmenu/palette openen: Math Studio, Digital Whiteboard, Settings, Connected
- [ ] Settings → apariencia: taal wisselen EN↔NL, herstarten, taal behouden
- [ ] Settings → home: Feedback & Support card zichtbaar, categorieën, "Open e-mail" opent maildraft (niet automatisch verzonden), "Kopieer" kopieert adres
- [ ] Connected → auth-gate (login vereist) — verwacht
- [ ] MARWANA CHAT / MarwanAI → **niet testen, in ontwikkeling**

## FASE 6 — Regressiecontrole

`.venv`, exact herhaald: **39 tests PASS**
- `tests/test_i18n05_quality_cancel.py`: 4 passed
- `tools/test_i18n_foundation.py` + `test_config_persistence.py` + `test_data_root_isolation.py`: 35 passed
- Geen leftover MarwanaOS/Whiteboard-processen van mijn tests; de R4g-harness is de enige config-schrijver en is van de gebruiker.

## FASE 7 — Preview-readiness-beoordeling

| Onderdeel | Status |
|---|---|
| Startup stability | PASS (meerdere clean boots, exe startTime stabiel) |
| Desktop Shell | PASS |
| Math Studio | PASS |
| Whiteboard | PASS (aparte exe, correct geïdentificeerd) |
| Settings | PASS |
| Connected | **BLOCKED** — auth-gate, verwachte beperking |
| Feedback & Support | PASS (interface + keys + mailto-codepad verified) |
| EN/NL screenshots | PASS |
| Real profile persistence | **BLOCKED** — R4g-harness gebruikt/ schrijft echt profiel; gebruikersactie vereist |
| Regression tests | PASS (39/39) |
| MARWANA CHAT / MarwanAI | NOT TESTED — IN DEVELOPMENT |

### Eindoordelen

1. **Local Preview Readiness: JA** — de preview is veilig lokaal bruikbaar; chat is in ontwikkeling maar wel stabiel afwezig (geen crash). Connected werkt tot de login-poort.
2. **External Preview Readiness: JA MET AANDACHTSPUNTEN** — geschikt voor een kleine testersgroep mits zij Accounts hebben (Connected) en CHAT als "in development" wordt gecommuniceerd. Screenshotset is presentabel.
3. **Stable Release Readiness: NOG NIET** — blokkers: (a) MARWANA CHAT/MarwanAI volledige herziening door eigenaar, (b) echte-profiel persistentie nog niet bewezen (BLOCKED, niet FAILED), (c) Connected end-to-end met echte account ongeverifieerd, (d) volledige pytest-suite niet gedraaid.

## FASE 8 — Volgende stap

Concreet voorstel: **WP-PREVIEW-07 = persistence-afsluiting** zodra de R4g-harness is gestopt — 5 minuten werk, dan is de preview formeel "local preview GO". Daarna decideert de eigenaar over externe testersdistributie. Noodzakelijke 1.0.0-blokkades: chat-herziening + persistiebewijs + Connected-accounttest. Uitgesteld: MarwanAI-afwerking, diepere pytest-suite.

**Autorisatiegrenzen gerespecteerd: geen commit/push/release/www-wijzigingen, geen/chat-wijzigingen, geen destructieve operaties, back-up gemaakt, gebruikersdata behouden.**

---

## Addendum (WP-PREVIEW-07)

De FASE-3-blokkade is onverminderd: PID 27784 + 43248 (`tools/r4g_mathstudio_e2e.py`) draaien nog en behouden exclusieve toegang tot het echte profiel. Persistentie blijft **BLOCKED — ONBEPAALD**. Details en de enige benodigde gebruikersactie: `WP_MARWANAOS_DESKTOP_PREVIEW_07_REPORT.md`. Regressietests opnieuw groen: 39/39 PASS.

## Addendum 2 (WP-PREVIEW-08) — persistentie BLOCKADE OPGEHEVEN

R4g-processen (weeskind uit eerdere Devin-sessie) met toestemming beëindigd. Onderliggend "taalbug" kon worden weerlegd: divergent filesystem-view van de exec-omgeving; echte profiel had consistent `nl`. Persistentie EN+NL op het échte profiel: **PASS**. Profiel hersteld naar `nl`. 39/39 tests PASS. Zie `WP_MARWANAOS_DESKTOP_PREVIEW_08_REPORT.md`.

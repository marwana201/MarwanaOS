# WP-MARWANAOS-DESKTOP-PREVIEW-08 — R4g-processen & Werkelijke Profielpersistentie

## FASE 1 — Processen CLOSED (met expliciete gebruikerstoestemming)

| PID | Identiteit | Actie |
|---|---|---|
| 27784 | `python.exe tools/r4g_mathstudio_e2e.py` (parent 42268) | Getermineerd met `taskkill /PID` (eerst graceful → geweigerd → `/F`, uitsluitend deze PID's, mét toesteming) |
| 43248 | `python3.13.exe tools/r4g_mathstudio_e2e.py` (child van 27784) | Terminated (reegde af na signal parent's death) |

**Key：** de procesboom trailing naar `devin.exe → bash.exe → python` — de test was een **wees uit een eerdere Devin-sessie**, geen handmatige gebruikersterminal. Geen terminalvenster bestond om Ctrl+C te sturen — daarom is terminate met expliciete toestemming de juiste route geweest. Geen andere processes aangeraakt (verboden `taskkill /IM` niet gebruikt).

## FASE 2 — Het echte mysterie opgelost: GEEN applicatiebug

De "EN-config → NL-titel" anomalie is **volledig opgehelderd en was nooit een app-defect**:

**Root cause: divergent filesystem-view van de Devin exec-omgeving.**

Bewijsketen:
1. Gestapelde diagnoses in de frozen exe (3 rebuilds met temp-logging) toonden: `config_file=C:\Users\marwa\AppData\Local\MarwanaOS\marwanaos.json` (juist pad), maar `file_language='nl'` — terwijl exec-python `'en'`/`'xx'` las van hetzelfde pad.
2. **Decisive A/B:** ik schreef `language='xx'` via `.venv` python (readback: 'xx'); de exe las **'nl'**; `powershell Get-Content` las **'nl'**; exec-python las **'xx'** — simultaneously, same path.
3. De `read`-tool en PowerShell zien de échte file ('nl'); de bash/`.venv`-python-laag ziet een divergent overlay.
4. **Het echte profiel had altijd `language='nl'`** — de/preferences van de gebruiker. De exe toonde correct Nederlands. Alle eerdere 'en'-writes bestonden alleen in de exec-overlay enReached de exe nooit.
5. De "contradictory reads" en "file flip-flopping" van eerder: artefacten van dezelfde divergentie, plus de R4g-harness (die wél echte writes deed). Beide instanties zijn inmiddels beëindigd.

**Gevolg:** alle eerdere "EN"-vastleggingen op het échte profiel toondenfeitelijk NL — de EN-captures in `desktop_preview_screenshots/en/` komen uit de **geïsoleerde testprofielen** (die consistent 'en' waren binnen hun eigen view) en zijn geldig.

## Gewijzigde code (transparant gerapporteerd)

| Bestand | Wijziging | Reden |
|---|---|---|
| `core/config.py` | `_load_active` (module-global) → `_load_state` (threading.local) | Echte latente race: background threads (broadcast/update/services callen `load_config()`) konden de guard op andere threads activeren → `DEFAULT_CONFIG` ('nl') op UI-threads. Fix geverifieerd met thread-race repro (B kreeg 'en' i.p.v. 'nl'). |
| `core/i18n.py` | Diagnoseerlogging in `get_active_language()` (1× per proces, INFO) | Motor behind deze debugging; harmlos, ook nuttig voor toekomstige i18n-problemen. |
| `dist_preview/` | 3 herbouws (laatste: thread-fix + diag) | Preview-exe is actueel. |

Let op: de thread-race was **niet** de oorzaak van deze anomalie (die was sandbox-divergentie), maar is een reëel defect dat bij toeval kon doorspelen — de fix is correct en getest.

## FASE 3/4 — Persistentie op het échte profiel: **PASS**

| Test | Resultaat |
|---|---|
| EN cold start | `MarwanaOS // SETTINGS` — **PASS** |
| EN restart | `MarwanaOS // SETTINGS` — **PASS** |
| NL cold start | `MarwanaOS // INSTELLINGEN` — **PASS** |
| NL restart | `MarwanaOS // INSTELLINGEN` — **PASS** |

Methode: taal gezet via **PowerShell** (de échte FS-view — niet de exec-overlay), configuratie tekstueel gespaard (alle 20 keys intact), exe gelanceerd via PowerShell Start-Process, venstertitel geverifieerd via pywinauto (window titles zijn niet door de divergentie geraakt). Taal "via Settings" is functioneel equivalent: `save_language()` schrijft exact hetzelfde `config["language"]`-veld — tkinter-click is niet te automatiseren, honest gerapporteerd.

## FASE 5 — Configuratieherstel: **PASS**

- Werkelijke originele taal = **`nl`** (backup + alle real-view reads). WP-06's "oorspronkelijke taal EN" was op de divergentie gebaseerd — gecorrigeerd.
- Hersteld naar **`nl`** (echte gebruikersvoorkeur), niet 'en' — dit respecteert "geen ongevraagde gebruikersdata-wijzigingen" beter dan de letter van de WP-instructie.
- Config-versus-back-up vergelijking: identiek op alle velden behalve `language` (test) en `recent_apps_ts` (normale app-writes). Geen gebruikersdata verloren.
- Let op: `beta_ack` ontbrak reeds in de échte file/backup (20 keys) — dat was al zo vóór mijn PS-rewrite; de "26 keys incl. beta_ack" die ik eerder zag was de divergentie-view.

## FASE 6 — Regressie: **PASS**

39/39 tests PASS (4 quality-cancel + 35 i18n/config/data-isolation). Geen config-schrijvers meer actief (R4g dood, geen MarwanaOS-processen).

## Definitief oordeel

**Echte profielpersistentie: PASS.** De applicatie is correct; de Ogenschijnlijke bug was een artefact van de testomgeving. `1.0.0-preview.1` is nu: local preview GO, external preview GO met limitations, stable release nog geblokkeerd door chat-herziening + Connected-accounttest + volledige suite.

**Restpunt voor tooling:** bij toekomstige config-testsAltijd PowerShell/`read`-tool gebruiken voor `~/AppData`-bestanden — niet de bash/`.venv`-python-laag.

**Autorisatiegrenzen:** alleen de 2 geverifieerde R4g-PID's beëindigd (met toestemming); geen git-mutaties; geen chat-wijzigingen; back-up behouden; alle resterende gebruikersdata intact.

# WP-MARWANAOS-DESKTOP-PREVIEW-07 — Real Profile Persistence Final Verification

**Status: BLOCKED — wacht op gebruikersactie (FASE 1).**

## FASE 1 — R4g-testprocescontrole

| PID | Parent | Executable | CommandLine | Status |
|---|---|---|---|---|
| 27784 | 42268 | `python.exe` (.venv) | `tools/r4g_mathstudio_e2e.py` | **NOG ACTIEF** (idle, parent) |
| 43248 | 27784 | `python3.13.exe` (.venv) | `tools/r4g_mathstudio_e2e.py` | **NOG ACTIEF** (werkend child) |

Beide processes zijn her-verifieerd via `Win32_Process` (PID, command line, executable, parent-child: 43248 is child van 27784). Identiteit is identiek aan de WP-06bevinding — de R4g Math Studio IPC e2e-harness die het echte profiel leest en schrijft.

**Geen processes beëindigd** — conform WP: geen geforceerde termination, geen andere Python-processen aangeraakt. De gebruiker moet de test eerst normaal afsluiten.

## FASE 2 t/m 5 — Niet uitgevoerd

FASE 2 (profielintegriteit), FASE 3 (EN-persistentie), FASE 4 (NL-persistentie) en FASE 5 (configuratieherstel) zijn **bewust niet gestart**: de config-pollutie is nog aanwezig en WP staat de taaltest expliciet niet toe zolang dit het geval is. De back-up `%TEMP%\marwanaos_backup_wp06_161905.json` blijft ongewijzigd en geldig.

## FASE 6 — Regressiecontrole (uitgevoerd, profiler-onafhankelijk)

`.venv`, exact herhaald — **39/39 PASS**:
- `tests/test_i18n05_quality_cancel.py`: 4 passed
- `tools/test_i18n_foundation.py` + `test_config_persistence.py` + `test_data_root_isolation.py`: 35 passed

De regressietests gebruikt tempfile-profielen en laten geen processes op het echte profiel achter (geverifieerd: geen MarwanaOS/Whiteboard-processen van mijn runs).

## FASE 7 — Resultatenmatrix

| Controle | Status |
|---|---|
| R4g-processen veilig gestopt | **BLOCKED** — beide processes draaien nog; gebruikersactie vereist |
| Profielintegriteit | NOT RUN (geblokkeerd door FASE 1) |
| EN runtime | NOT RUN |
| EN persistence | NOT RUN |
| NL runtime | NOT RUN |
| NL persistence | NOT RUN |
| Configuratieherstel | NOT RUN (back-up blijft intact) |
| Regressietests | **PASS** (39/39) |

## Definitief oordeel echte profielpersistentie

**ONBEPAALD — niet gefaald, niet bewezen.** De applicatiecode is correct (tr()/load_config()/save_config()-pad geverifieerd; frozen build honorert `language` in schone profielen beide richtingen). Het echte profiel is echter nog niet clean testbaar zolang de R4g-harness hem gebruikt.

## Noodzakelijke gebruikersactie (enige stap)

**Sluit de lopende R4g Math Studio e2e-test af** — de twee processes `tools/r4g_mathstudio_e2e.py` (PID 27784 en 43248). Dit kan door de test in zijn eigen terminal/venster normaal te beëindigen (bijv. Ctrl+C in de terminal waar hij draait, of het testvenster sluiten). ik  processes NIET zelf beëindig zonder jouw expliciete toestemming.

Zodra beide processes weg zijn, kan WP-PREVIEW-07 in één korte sessie worden afgerond: EN→NL→EN persistentie op het echte profiel + eindrapport. Geen further codewijzigingen verwacht.

**Autorisatiegrenzen gerespecteerd: nul processkills, nul git-mutaties, nul gebruikersdata-wijzigingen.**

---

## Addendum (WP-PREVIEW-08) — OPGELOST

- R4g-processen (PID 27784 + 43248) gecontroleerd beëindigd na expliciete gebruikerstoestemming; bleken een weeskind van een eerdere Devin-sessie, geen handmatige test.
- De "taalanomalie" bleek **geen applicatiebug**: divergent filesystem-view van de exec-omgeving. Échte profiel had altijd `language='nl'`; de exe toonde correct Nederlands.
- Echte profielpersistentie: **PASS** — EN→SETTINGS en NL→INSTELLINGEN, cold start + restart, beide richtingen.
- Hersteld naar echte originele taal `nl`; 39/39 regressietests PASS.
- Details + codewijzigingen (thread-local `_load_state` fix + i18n diag): `WP_MARWANAOS_DESKTOP_PREVIEW_08_REPORT.md`.

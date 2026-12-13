# B6-0 — MarwanAI Test Infrastructure

Status: **GO** — 2026-02 (MarwanaOS 1.0-trajectory)

## 1. Testinventaris

107 `tools/test_*.py` scripts_bestaan; ~60 zijn MarwanAI-relevant.
Indeling in `tools/ai_test_manifest.json` (versie 1):

| Categorie | Tests | Inhoud |
|---|---|---|
| `smoke` | 1 | B6-0 release smoke-test (nieuw) |
| `providers_g3` | 8 | G3 providerarchitectuur, router, catalogus, vision |
| `task_intel_g4` | 8 | G4.1–G4.5 task/context/difficulty/math-intelligence |
| `tools_g46` | 6 | G4.6 registry/policy/executor/orchestrator/security |
| `lesson_workflow_g47` | 5 | G4.7.2–G4.7.6 lespipeline + workflow + hardening |
| `chat` | 7 | marwana_chat, chat-formattering, vision, stream |
| `lab` | 2 | ai_lab + ai_vision (MarwanAI Lab-kern) |
| `math_support` | 3 | math_content_model, math_formula, math_vision |

**Totaal offline AI-set: 40 testbestanden** — alle uitgevoerd via
`tools/run_ai_tests.py --all`: **40/40 PASS** (één eerlijke SKIP in de
smoke-test voor de optionele live-Ollama-check).

### Inventarisbevindingen

- **Geen enkele `test_*.py` vereist een echte provider.** Alle
  Ollama/Gemini-aanroepen zijn gemockt (`unittest.mock`,
  `urllib`-stubs, `FakeMathStream`). Live tests bestaan alleen als
  `_manual_*`/`_tmp_*`-scripts.
- **9 diagnostische scripts** (`_tmp_g474/475/476_gui.py`,
  `_manual_g37_live.py`, e.d.):draaien niet mee in
  `run_tests.py` (geen `test_`-prefix) en zijn in het manifest onder
  `live`/`gui_manual` gedocumenteerd.
- **`lesson_controller`-tests** (11 bestanden: recommendation,
  lifecycle, display_context, workspace_assistant, marwanacraft,
  taskbar, desktop) zijn **geen** MarwanAI — ze blijven in de
  volledige `run_tests.py`-suite maar staan bewust buiten de AI-set
  (`excluded_non_ai` in het manifest).
- **Bug gevonden & hersteld:** `run_tests.py` en de nieuwe runner
  draaiden tests via `runpy` vanaf repo-root; sibling-imports zoals
  `from _g46_helpers import ...` faalden (`ModuleNotFoundError`).
  Beide runners insertioneren nu `tools/` op `sys.path` — de 6
  G4.6-testbestanden draaien weer correct in CI-context.

## 2. Teststructuur

Geen verplaatsing van bestaande testbestanden — de bestaande
`tools/test_*.py`-conventie (pytest-functies of unittest, beide
draaibaar via `__main__`) is behouden. De structuur is een
**manifest + runner** bovenop die conventie:

- `tools/ai_test_manifest.json` — categorisering, exclusies,
  live/gui-documentatie. Enige bron van waarheid.
- `tools/run_ai_tests.py` — categorie-runner (zelfde 180s-timeout- en
  faulthandler-contract als `run_tests.py`).

Commando's:

```
python tools/run_ai_tests.py --list                 # inventaris
python tools/run_ai_tests.py --category smoke       # dagelijkse smoke
python tools/run_ai_tests.py --all --fast           # smoke+providers+tools
python tools/run_ai_tests.py --all                  # volledige offline AI-set
python tools/run_tests.py                           # volledige repo-suite (ongewijzigd)
```

## 3. AI release smoke-test

`tools/test_ai_smoke_b60.py` — 11 controles:

| # | Controle | Type |
|---|---|---|
| 1 | Chat-module initialiseert | offline |
| 2 | Providerconfig laadt | offline |
| 3 | `plan_for_chat` routering consistent | offline |
| 4 | Algemene opdracht → task-understanding | offline |
| 5 | Wiskundevraag → `primary_task='mathematics'` | offline |
| 6 | Toolselectie produceert plan | offline |
| 7 | L3 denied + L2 vereist confirm (G4.6-policy) | offline |
| 8 | Lesverzoek → workflow `preview` | offline |
| 9 | Preview bevat lesnaam/niveau | offline |
| 10 | `whiteboard.add_lesson`/`get_state` in catalogus | offline |
| 11 | Ollama live bereikbaar | **live — SKIP zonder `MARWANAI_SMOKE_LIVE=1`** |

Resultaat: **10 passed, 1 skipped** — de skip is expliciet en kan
nooit als PASS meetellen.

## 4. CI-integratie

Nieuwe workflow `.github/workflows/ai-tests.yml`:

- Triggers: `push`/`pull_request` op main/master + `workflow_dispatch`.
- Draait `run_ai_tests.py --category smoke` followed door `--all`.
- `windows-latest`, Python 3.13, `pip install -r requirements.txt`.
- **Geen Ollama-service, geen API-sleutels, geen betaalde calls** —
  de complete AI-set is offline (alle provider-I/O is gemockt).
- De bestaande `release.yml` blijft onaangeroerd: volledige
  `run_tests.py`-suite tijdens release-builds. De AI-workflow is een
  pre-merge gate, geen concurrerende releasepipeline.

## 5. Testresultaten

| Suite | Resultaat |
|---|---|
| `run_ai_tests.py --all` | **40/40 PASS** (~2 min) |
| `test_ai_smoke_b60` | 10 pass / 1 skip |
| `tools/run_tests.py`-fix | sys.path-herstel gevalideerd via runner |

## 6. Resterende beperkingen

- De manifest is handmatig bijgehouden; een nieuwe AI-test moet
  expliciet aan een categorie worden toegevoegd (bewuste keuze:
  geen auto-discovery die per ongeluk live/GUI-tests meetrekt).
- GUI-acceptatie (`_tmp_g4xx_gui.py`) blijft handmatig — vereist
  echte desktop + pywebview-host.
- Live provider-evaluatie (echte Ollama/Gemini) is M6-3-werk.
- `--fast` dekt smoke+providers+tools; `--all` is de volledige
  offline AI-regressie.

## 7. GO/PARTIAL/NO-GO

**GO** — inventaris compleet, 40 offline tests,
smoke-test werkt, CI-gate aanwezig, geen provider-afhankelijkheid,
G3/G4-regressies groen.

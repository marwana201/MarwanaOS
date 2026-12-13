# M6-1 — MarwanAI Lab Convergence

Status: **GO** — Lab chat communiceert nu via de gedeelde G3
provideradapter i.p.v. een eigen Ollama-route.

## 1. Architectuuraudit

### Bevinding

`apps/marwana_ai.py::MarwanaAIChat.send()` riep
`core.ai_lab.ollama_chat_stream()` **direct** aan — geen
providercontract, geen uniform event-model, geen gedeelde
fouttaxonomie. De hoofdchat gebruikt voor zijn lokale pad dezelfde
`ollama_chat_stream`-functie, maarwrapped in de G3-laag wanneer
hybride routing actief is.

### Kernontdekking

De "gedeelde lokale providerinterface" bestond al:
`core/ai_providers/local_ollama.py::OllamaProvider` — een dunne
adapter die `ollama_chat_stream` vervormt tot uniforme
provider-events (`chunk`/`think`/`status`/`done`/`error`/
`fallback`) met `ProviderError`-categorieën en
diagnostics-passthrough. Deze adapter was alleen via de
`router.stream()`-route bereikbaar.

### Gekozen strategie: **Optie B** (expliciete lokale modus via
gedeelde infrastructuur)

Argumenten:

- Optie A (volledige providerrouter voor het Lab) zou
  consent/budget-flow en potentiële cloud-selectie introduceren —
  precies wat de spec verbiedt ("geen automatische
  Gemini-fallback", "Lab blijft standaard lokaal").
- `OllamaProvider` ís de gedeelde interface: zelfde engine,
  zelfde streaming, nu zelfde **contract** en foutafhandeling.
- Geen router nodig → nul privacy-/budget-impact, structureel €0.

## 2. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/ai_providers/local_ollama.py` | `check_intent` nu configureerbaar via `request.metadata["check_intent"]` (default `False` — router/hoofdchat-pad ongewijzigd) |
| `apps/marwana_ai.py` | `MarwanaAIChat.send()` gebruikt `OllamaProvider().chat_stream(ProviderRequest(..., metadata={"check_intent": True}))`; done-metrics → `_stream_diagnostics`; providerindicator in diagnostiekregel |
| `tools/test_marwanai_lab_m61.py` | nieuw, 12 tests |
| `tools/_tmp_m61_gui.py` | nieuwe GUI-acceptatie (echte ctk+Ollama) |
| `tools/ai_test_manifest.json` | test aan `lab`-categorie + GUI-script gedocumenteerd |

## 3. Functionele mapping

| Lab-functionaliteit | Voor | Na |
|---|---|---|
| Modelcatalogus/-selectie | `ollama_models`/`ollama_status` | **ongewijzigd** |
| Streaming | `ollama_chat_stream` direct | `OllamaProvider.chat_stream` → zelfde engine |
| Stoppen | `cancel_event` → stream break | zelfde `cancel_event` via ProviderRequest |
| Social-intent ("hoi" → 0 tokens) | `check_intent=True` default | `metadata.check_intent=True` expliciet |
| Diagnostiek | `diagnostics`-dict in-place | done-event `metrics` → `_stream_diagnostics` |
| Fouten | rauwe exceptions → `finish_error` | `ProviderError`-categorieën → zelfde UI-pad |
| Providerindicator | alleen "Lokaal Ollama-chat" in header | + `provider ollama` in diagnostiekregel |

## 4. Privacy & veiligheid

- Lab importeert **geen** cloud-componenten (test
  `test_lab_stays_local_no_cloud_imports` scant de bron op
  gemini/router/plan_for_chat/consent/budget).
- Geen router → geen consent-flow, geen budget-flow, geen
  modelkeuze-logica — per definitie €0 en altijd lokaal.
- `check_intent`-default `False` in de adapter: de
  hoofdchat/router-route is byte-voor-byte compatibel.
- ProviderError-messages zijn user-safe (geen prompts/keys).

## 5. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_marwanai_lab_m61` (nieuw) | **12/12** |
| `run_ai_tests.py --all` (41 bestanden) | **41/41 PASS** |
| `_tmp_m61_gui.py` echte GUI + echte Ollama | **4/4** |

GUI-details (echte `MarwanaAIChat`-venster, qwen2:1.5b):

- **A** modeldiscoverie: 6 Ollama-modellen geladen.
- **B** "Wat is 2+2?" → streamed antwoord `4`; diagnostiek toont
  `provider ollama` — contract end-to-end zichtbaar.
- **C** "hoi" → `MarwanAI (Lokaal) · sociaal antwoord · 0
  prompttokens` — check_intent-passthrough werkt live.
- **D** stop halverwege 800-woordenverhaal →
  `Generatie gestopt. Het onvolledige antwoord is niet
  opgeslagen.` + `hist_delta=0` — annuleer-pad correct.

Headless provider-proef (zelfde machine): 29s cold-start
(model-load dominant), correct antwoord, done-metrics compleet.

## 6. Resterende beperkingen

- Het Lab blijft bewust '**eenvoudige lokale modus**': geen
  G4-tools, geen lesworkflow, geen Teacher Intelligence — dat is
  een expliciet productonderscheid, geen bug.
- `think`/`status`/`fallback`-events worden in de Lab-UI genegeerd
  (geen thinking-weergave in Lab — consistent metoud gedrag).
- First-token latentie wordt domineerd door model-load
  (~25–30s cold op deze machine) — provider-onafhankelijk,
  bestaand Ollama-gedrag.
- De main chat's lokale pad gebruikt nog de directe
  `ollama_chat_stream`-route (bestaand, geaccepteerd G3-gedrag);
  convergentie van díe route is optioneel toekomstig werk —
  bewust niet in scope.

## 7. GO/PARTIAL/NO-GO

**GO** — directe Ollama-route vervangen door de gedeelde
`OllamaProvider`-adapter; Lab is expliciet lokaal met dezelfde
providercontracten, foutafhandeling en diagnostics als de
hoofdchat-infrastructuur; alle Lab-functionaliteit behouden;
12 nieuwe tests + 4/4 echte GUI PASS; 41/41 offline regressies
groen; nul cloud-padstructureel afwezig.

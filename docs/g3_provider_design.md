# G3.1 — Architecture Audit & Provider Design
## MarwanAI Hybrid Intelligence (Local Ollama + optionele Gemini-cloud)

Status: **ONTWERP — wacht op goedkeuring voordat code wordt geschreven.**

---

## 1. Architectuuraudit (bestaande staat)

### 1.1 Aanroeppad (gemeten in code)

```
apps/marwana_chat.py :: send()
  ├─ intent_recognizer.classify_social_intent()      (lokale shortcut, geen model)
  ├─ core.ai_vision.prepare_images()                  (in-memory decode/resize/base64)
  ├─ core.ai_model_router.route()                     (RAM-drempels, vision-mode keuze)
  ├─ core.ai_math_vision.apply_vision_instruction()   (G2.5)
  └─ worker-thread:
       core.ai_lab.ollama_chat_stream(model, history, msg,
           cancel_event, diagnostics, mode, images=…,
           timeout=180|900, think=…, thinking_sink=…)
         └─ _ollama_payload() → POST 127.0.0.1:11434/api/chat (NDJSON-stream)
              ├─ message.content   → ("chunk", frag) → UI
              ├─ message.thinking  → thinking_sink → alleen teller/timer
              └─ done-event        → diagnostics (prompt/eval tokens, tok/s)
```

- **Modelselectie**: `resolve_model_mode(label)` → `MODEL_MODES` +
  `/api/tags`-inventaris; vision-p_ap gaat via `ai_model_router.route()`
  (drempels: 2B≈3GB, 4B≈5GB vrije RAM; keys `ai.vision_model`,
  `ai.last_vision_mode`).
- **Beelden**: `PreparedImage` (base64, ≤1024px, 20MB cap) → Ollama
  `images`-veld op laatste user message. Nooit opgeslagen in sessies
  (alleen bestandsnamen in `attachments`).
- **Context**: `prompt_profile()` — identity+systeem (~3124 est. tokens),
  conversational digest, token budget `ai.history_token_budget`.
- **Annuleren**: `cancel_event` → `response.close()`; Ollama stopt
  genereren. Geen server-side kill-api gebruikt.
- **Lifecycle**: `AIRuntimeManager.ensure_running` +
  `unload_ollama_model` met in-use guard (`_acquire/_release_model`).
- **Quality Engine**: `math_verifier.verify_math_response` in
  `ollama_chat` (non-stream) en math-stream-integratie;
  `analyze_response` → `assistant_record["math_vision"]`.
- **Secret-opslag**: `core/connected/credentials.py` —
  `DpapiFileStore` (CryptProtectData per-user DPAPI) +
  `MemoryCredentialStore` + `CredentialStore`-protocol.
  **Herbruikbaar voor Gemini-key.**
- **Config**: `core/config.py` geneste dict (`ai.*`), `load_config()`/
  `save_config()`; UI via `apps/settings.py::build_ai` (ctk,
  `switch_row`, `OptionMenu`, `save_section`).

### 1.2 Relevante interfaces om te hergebruiken

| Behoefte | Bestaand |
|---|---|
| Secure key storage | `DpapiFileStore` / `CredentialStore` |
| HTTP-client | `urllib.request` (geen `requests`-dep) |
| Streaming-abstractie | generator van fragmenten + `("chunk"/"error"/"done")` queue |
| ProviderstatusUI | `connection.configure(text=…)` pattern |
| Config-sleutels | `config["ai"]["…"]` + defaults in `_merge_config` |
| Locales | `locales/nl.json`, `en.json` |

---

## 2. Provider-ontwerp

### 2.1 Bestandsstructuur (nieuw, klein)

```
core/ai_providers/
    __init__.py
    base.py            # Provider-Protocol, ProviderRequest/Response,
                       # ProviderError(categorie), StreamEvent
    local_ollama.py    # dunne adapter om ai_lab.ollama_chat_stream
    gemini.py          # Gemini REST-adapter (stdlib urllib)
    router.py          # modus-router: local_only | hybrid_auto | cloud_only
    budget.py          # daglimiet, maandbudget, token-cap, tellers
```

**Waarom niet in `ai_lab.py` zelf:** de cloud-provider heeft eigen
payload-formaat (contents/parts i.p.v. messages), eigen auth-header,
eigen streaming (SSE) en eigen foutsemantiek. `ai_lab` blijft het
*lokale* brein; providers isoleren transport. `marwana_chat.send()`
krijgt één abstract `chat_stream(request) -> events`-interface.

### 2.2 Provider-contract

```python
class Provider(Protocol):
    name: str                       # "ollama" | "gemini"
    def available(self) -> tuple[bool, str]      # status + reden
    def capabilities(self) -> set[str]           # {"text","vision","stream","thinking"}
    def chat_stream(self, req: ProviderRequest,
                    cancel_event=None) -> Iterator[StreamEvent]
    def list_models(self) -> list[ModelInfo]
```

`StreamEvent` = `("chunk", text) | ("think", frag) | ("status", msg) |
("error", ProviderError) | ("done", metrics) | ("fallback", info)`.
De chat-worker 소비ëert deze events exact zoals nu de
`("chunk"/"think"/"error"/"done")`-queue — **UI blijft onaangeroerd**
behalve het provider-label.

`ProviderRequest`: `messages` (role/content), `images`
(`PreparedImage`-lijst), `model`, `max_tokens`, `timeout`,
`think`-voorkeur, `metadata` (session-id voor diagnostics, GEEN
inhoud).

### 2.3 Gemini-adapter (G3.2)

- Endpoint (officiële docs, nov 2026):
  `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`
  en `:streamGenerateContent` (SSE).
- Auth: header `x-goog-api-key: <key>` — key `DpapiFileStore`,
  nooit in config/logs.
- Modelkeuze: **niet hardcoderen** — `GET /v1beta/models` list dynamisch;
  default-voorkeur instelbaar in Settings (bv. `gemini-3.5-flash-lite`
  voor kostenbewust gebruik; instelbaar, geen "gratis"-belofte).
- Vision: `inline_data` (base64+mime) in `parts` — hergebruikt
  `PreparedImage.base64`/`media_type`; alleen als model `vision`
  capability rapporteert.
- Streaming: SSE-regels `data: {json}` parsen tot `candidates[0].content.parts[*].text`;
  `usageMetadata` voor token-tellingen → diagnostics.
- Fouten: HTTPError-code → `ProviderError(category)`:
  `rate_limit(429) | server(5xx) | auth(401/403) | quota |
  timeout | network | invalid_response | user_cancel`.

### 2.3 Router & modi

`ai.provider_mode`: `local_only` (default) | `hybrid_auto` | `cloud_only`.
`ai.provider_fallback_local`: bool (default true, alleen relevant in
hybrid/cloud_only).

Router-beslissing (hybrid_auto), in volgorde:
1. Vision-request → local vision-model (cloud vision alleen als
   `ai.cloud_vision=true` én model Vision-flag heeft).
2. Cloud uitgeschakeld / geen key / budget/límiet bereikt → local.
3. `task_intent` heavyweight (lang rekenwerk) of local model
   onbeschikbaar → cloud (indien toegestaan).
4. Anders → local (voorkeur: privacy + geen kosten).

**Altijd** zichtbaar welke provider actief is (`provider`-veld in
diagnostics + compact label in chat-header).

### 2.4 Fallback (G3.3)

Op `ProviderError` met categorie ∈ {rate_limit, server, timeout,
network, quota}:
- retries met exponential backoff **binnen** cloud-provider
  (max 2, base 0.5s → 2s);/auth-fouten → direct fallback, geen retry.
- fallback → `local_ollama` provider met zelfde request
  (afbeeldingen hergebruiken — geen re-encode).
- UI-event `("fallback", {from,to,reason})` → statusregel
  `↻ Teruggevallen op lokaal model` + diagnostics-entry
  `{provider, error_category, fallback: true}`.
- `user_cancel` → NOOIT fallback (expliciete annulering).
- Geen dubbele answers: fallback start pas na definitieve
  provider-fout; gedeeltelijke chunks worden gelabeld
  (`↻ switching…`) —/geannuleerde partials worden niet als
  antwoord opgeslagen (bestaande `_gen_*`-flow behouden).

### 2.5 Privacy & kosten (G3.4)

- Key: `DpapiFileStore` (`%APPDATA%` of MARWANAOS_DATA_DIR),
  `CredentialStore`-protocol; Settings toont alleen
  `••••<last4>` + "Verbonden/Niet verbonden".
- `ask_before_cloud` (default **true**): eerste cloud-send per
  sessie → bevestigingsdialoog met privacyverklaring
  ("gegevens gaan naar Google"). Per-sessie kun je "niet meer vragen"
  kiezen → storing in config.
- Contextminimalisatie: cloud-request bevat **alleen** de necessary
  tail (zelfde `prompt_profile`-output, maar géén identity-document
  unless nodig — instelbaar `ai.cloud_include_identity`, default
  false) + het gebruikersbericht + optionally images.
- Budget (`core/ai_providers/budget.py`):
  - `ai.cloud_max_tokens_per_request` (default 1024)
  - `ai.cloud_daily_request_limit` (default 50)
  - `ai.cloud_monthly_budget_usd` (default 0.0 = geen cloudbudget
    ⇒ cloud praktisch uit tot gebruiker limiet zet; captive-alert)
  - tellers in `data/cloud_usage.json` (lokale file, geen secrets);
  - `GET /v1beta/models/{m}` geeft geen quota; usageMetadata per
    request → geschatte kost per request (token-telling ×Instelli
    가격kaart-tabel als configureerbare constante, met disclaimer
    "indicatie, geen officiële prijs").
- **Geen** pago upgrades, geen billing-data, geen automatische
  herlading — cloud is fail-closed bij limiet.

### 2.6 Settings UI (G3.5)

Nieuwe sectie in `build_ai`: **AI Providers**
- statusregels: `Local AI ● Verbonden` / `Cloud AI ○ Uitgeschakeld`
  (of `● Verbonden · <model>`), `Actieve provider`, `Laatste fout`.
- Opties: Provider Mode (3-keuze), Enable Cloud AI,
  Cloud Model (optie-menu uit `/v1beta/models`-of handmatig),
  Allow Automatic Local Fallback, Ask Before Sending Data,
  Advanced (uitklapbaar): max tokens, daily limit, monthly budget.
- Privacyverklaring-tekst (nl/en) onder de sectie.
- Bestaande AI-instellingen blijven onaangeroerd.

### 2.7 Chat-UI (G3.5)

- Header-linker Statuslabel uitbreiden:
  `● Ollama · qwen3:1.7b` → `● Gemini · gemini-3.5-flash-lite`
  (of `● Lokaal · <model>`); bij fallback extra tag
  `↻ lokaal overgenomen` (verdwijnt na volgende request).
- Geen dashboard, geen layout-wijziging; streaming/annuleren/
  live-progress ongewijzigd (events identiek).

### 2.8 Vision & Math Vision (G3.6)

- Router_rule: `images` aanwezig → local vision-model **tenzij**
  `ai.cloud_vision=true` én cloud-model Vision-capable is én
  gebruiker cloud toestond. Beeld blijft `PreparedImage` (validatie
  identiek); cloud krijgt `inline_data` PNG/JPEG.
- `apply_vision_instruction` blijft__; math-vision analyse is
  provider-onafhankelijk (analyseert tekst).
- Math Verifier blijft lokaal en onafhankelijk — cloud-antwoorden
  krijgen dezelfde `verify_math_response`-behandeling; cloud mag
  nooit "geverifieerd" claimen (badge alleen via lokale verifier).

---

## 3. Teststrategie (G3.7)

Mocks voor Gemini (`urlopen`-patch per provider-adapter; GEEN echte
API-calls in tests — betaalde requests nooit in CI). Tests:
local-only offline, hybrid routes, 429/500/503-fallback,
timeout, invalid/missing key, geen-local-model, streaming-fallback,
cancel zonder fallback, double-submit-preventie, vision-lokaal/cloud,
privacy-confirm, budget/daglimiet, sessie-regressie, Quality Engine.

---

## 4. Open  / risico's

1. **Gemini free-tier quota** is niet contractueel — UI moet
   "geen garantie"Communiceren; budget=0 default fail-closed.
2. **Thinking-events**: Gemini heeft geen `thinking`-veld;
   live-progress toont dan alleen statussen (geen denkfase) —
   acceptabel, documenteren.
3. **SSE-parsing**: `streamGenerateContent` returned `data: {...}`
   regels; numpy-8859 alien maar implementeerbaar met stdlib.
4. **ORT risk**: cloud traffic verlaat device → privacy gate is
   default-AAN met expliciete toestemming per sessie.
5. Kosten-schatting per request is indicatief (token-telling ×
   configureerbare prijskaart); providerquota unknown → toon
   "onbekend" i.p.v. verzinnen.

## 5. Voorgestelde fasevolgorde (ongewijzigd t.o.v. opdracht)

G3.2 provider-abstraction+gemini → G3.3 routing+fallback →
G3.4 privacy+kosten → G3.5 UI → G3.6 vision/math → G3.7 audit.

**GO/NO-GO-verzoek:** Ontwerp Akkoord?

# MarwanAI Generation 2 — Architectuurblueprint (G2.1)

Status: ontwerpfase. Nog geen productiewijzigingen.

## 0. Huidige staat (geauditeerd)

- Tekst-stack: `core/ai_lab.py` (`ollama_chat`, `ollama_chat_stream`,
  `_ollama_payload`, `MODEL_MODES`, `prompt_profile`), `core/ai_runtime.py`
  (Ollama `serve` lifecycle), `core/config.py` (`ai.*`).
- UI: `apps/marwana_chat.py` — composer met `📎`-knop, `_attached_files`,
  `attachment_bar`, `_build_attachment_context`, sessie-records met
  `attachments: [filenamen]` (referentie-based, géén base64 in JSON).
- Afbeeldingen: `IMAGE_EXTENSIONS` = png/jpg/jpeg/gif/bmp/webp/svg;
  context-builder plaatst alleen de noot "beeldverwerking niet
  ondersteund". Dit is de stub waar G2 op aanhaakt.
- Quality Engine (Fase 5B/6): `run_quality_pipeline(question, answer)`
  blijft onaangeroerd; vision-antwoorden stromen er als gewone tekst
  doorheen.
- Installed: `qwen3-vl:2b` (capabilities: completion, **vision**, tools,
  thinking). Ollama 0.40.16. Hardware: Snapdragon X Plus, 16 GB, ARM64,
  CPU-only inferentie (~9 tok/s op 2B, live gemeten).

## 1. Nieuwe componenten

### `core/ai_vision.py` (nieuw)

```python
prepare_image(path) -> PreparedImage | VisionError
PreparedImage: {name, width, height, media_type, base64, bytes}
```

- Toegestane formaten voor Ollama: **png, jpg, jpeg, webp** (gif/bmp/svg
  worden geweigerd met duidelijke melding — Ollama accepteert die niet
  betrouwbaar; svg is vector en niet rasterizable via PIL).
- Limieten: bestandsgrootte ≤ 20 MB; edge-limiet **1024 px** (langste
  kant, aspect-ratio behouden); EXIF-orientatie corrigeren
  (`ImageOps.exif_transpose`); corrputie vangt `PIL.UnidentifiedImageError`
  e.d. → `VisionError` met NL-melding.
- Base64 **zonder** data-URI-prefix (Ollama-contract).
- Geen temp-bestanden: preprocess in-memory; cleanup = object laten
  vallen. Geen logging van beeldinhoud of paden in reports.

### `core/ai_model_router.py` (nieuw)

```python
route(message, has_images, *, mode_label, config) -> RouteDecision
RouteDecision: {model, mode_name, vision: bool, reason, warning?}
```

- MODEL_MODES uitbreiden met vision-modi (acHT `"vision": True`):
  - `Vision (snel)` → `qwen3-vl:2b`
  - `Vision (kwaliteit)` → `qwen3-vl:4b` (wordt NIET automatisch
    gedownload; `available=False` tot gebruiker `ollama pull` doet)
- Router-logica:
  1. `has_images` → vision-model vereist. Kies `ai.vision_model`-keuze
     of default `Vision (snel)`; unavailable → eerlijke fout, nooit
     stil tekst-model.
  2. Geen images → tekst-model zoals nu (`last_mode`);
     **return to previous text model** is impliciet omdat router per
     bericht beslist.
  3. `mode_label` handmatig gekozen → respecteren; conflict
     (beeld + tekst-mode) → vision-route met warning in UI.
- Availability: `/api/tags` `capabilities` bevat `"vision"` (live
  geverifieerd). RAM-check via `psutil` (patroon uit `host_profile`):
  drempel ~3 GB vrij voor 2B, ~5 GB voor 4B; te krap → weigeren met
  melding i.p.v. swappen.
- `keep_alive`: vision-calls krijgen `"3m"` zodat Ollama het model
  zelf loslaat; geen expliciete unload-logica nodig (behoud simplicity).

### `core/ai_lab.py` (uitbreiding, compatibel)

- `_ollama_payload(..., images=None)`: voegt `images: [b64,...]` toe aan
  de **laatste user-message** (enige bericht dat Ollama nodig heeft;
  meerdere afbeeldingen per bericht ondersteund).
- `ollama_chat_stream(..., images=None)` en `ollama_chat(..., images=None)`
  — keyword-only, bestaande callers onaangeroerd.
- `available_model_modes()` krijgt vision-modus mee via MODEL_MODES.
- Social-intent shortcut (`check_intent`) wordt overgeslagen als er
  images bij zijn (beeldvraag is per definitie substantieel).

## 2. Chat-integratie (`apps/marwana_chat.py`)

- Composer: `📎`-dialoog filtert nu een aparte "Afbeeldingen"-groep
  (png/jpg/jpeg/webp); attachment-bar toont thumbnail (CTkImage,
  ~32px) voor afbeeldingen i.p.v. alleen 📎-icoon.
- Send-pad: `_attached_files` → splits in tekstbestanden (bestaand
  gedrag) en afbeeldingen → `ai_vision.prepare_image` per bestand
  (foutenaggregaat in statusbalk, kapotte niet door).
- Router-call vóór stream; statusregels: "Beeld voorbereiden…",
  "Vision-model laden…", "Beeld analyseren…" (bestaande
  connection-label, geen GUI-freeze — alles blijft worker-thread +
  `stream_queue`/`poll`).
- Message-record: `attachments` blijft `[namen]`; assistant-record
  krijgt optioneel `"vision": true` voor indicator. Geen paden of
  base64 in sessie-JSON.
- Vervolgvragen op een eerdere afbeelding: model-geschiedenis bevat
  perodraai alleen de/images van díe beurt; oudere tours krijgen
  tekstnotitie `[Afbeelding: naam — niet opnieuw meegegeven]`.
  Limitation:G2.1-besissing, documenteer.
- Quality pipeline: ongewijzigd; `question` blijft de tekst, `answer`
  de tekstrespons. Vision-vlag later optioneel in `task`-metadata.

## 3. Privacy & bronnen

- Alles via `127.0.0.1:11434`; geen externe upload, geen cloud.
- Afbeeldingen leven in-memory tijdens de request; sessies slaan
  alleen filenamen op (bestaand contract). Geen bild-inhoud in logs.

## 4. Teststrategie (G2.6)

- `tools/test_ai_vision.py`: png/jpg/webp ok; gif/svg/bmp geweigerd;
  corrupt bestand; >1024px resize; EXIF; size-cap.
- `tools/test_ai_model_router.py`: text-route, image-route, missing
  vision-model, handmatige mode-conflict, RAM-drempel (gemockt).
- `tools/test_ai_lab.py` uitbreiden: payload bevat `images` op laatste
  user message; callers zonder images identiek.
- Live Ollama-test (gemeten, niet "pass" geclaimd): qwen3-vl:2b met
  synthetische afbeelding; latency/tok-s registreren.
- Regressie: alle bestaande suites + Fase-6.7 validator.

## 5. Risico's & open punten

- 4B-model niet geïnstalleerd → "Vision (kwaliteit)" toont
  unavailable; download alleen op expliciet verzoek.
- qwen3-vl:2b is `thinking`-model — evaluate of `think:false` nodig is
  voor chat-latency (test in G2.6).
- History zonder herhaalde images:olderebeeldcontext vervalt na de
  beurt (bewuste keuze i.v.m. opslag/privacy).
- `manifest.json` hashes stale — regenereren bij release, niet nu.

## 6. Fasenplanning

G2.2 vision-backend (ai_vision + payload) → G2.3 chat-integratie →
G2.4 router + mode-beheer → G2.5 math-vision testcases →
G2.6 quality/performance → G2.7 eindaudit.

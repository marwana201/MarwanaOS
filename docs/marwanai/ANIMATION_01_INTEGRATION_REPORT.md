# ANIMATION_01 — Native AI Math Animation & Lesson Integration

**Status:** IMPLEMENTED + VERIFIED (tests) — geen commit, geen release.
**Scope:** WP-MARWANAI-ANIMATION-01 inclusief addendum (generieke
intentherkenning NL/EN, native output, twee praktijktesten).

---

## 1. Probleem A — dubbele gebruikersberichten

**Oorzaak:** frontend-rendering, niet de engine. `send()` tekent een
optimistische user-bubble; de `stream.start`-defensive path
(`onStreamStart` → `adoptOrCreateUserBubble`) en `reattachStreams()`
(session-wissel tijdens een stream) konden een **tweede** bubble voor
hetzelfdebericht aanmaken omdat er geen adoptie/dedup bestond.
De engine emit `chat.message` alleen voor `role=assistant`
(`onChatMessage` returnt early voor user) — dus geen backend-dup.

**Fix (`apps/marwanai_web/static/workspace.js`):**
- `findUserBubble(text)` + `adoptOrCreateUserBubble(text, att)`:
  identieke zichtbare user-bubble wordt geadopteerd i.p.v. gedupliceerd.
- `reattachStreams()` gebruikt adoptie bij het herbouwen van
  user-bubbles na session-switch.
- Selftest-check `user_bubble_dedup` (PASS in WebView2-selftest).

**Engine-zijde:** busy-gate garandeert één generatie per bericht
(test: `test_one_message_one_generation` — tweede send →
`accepted:false, reason:"busy"`).

## 2. Probleem B — echte animatiegeneratie

**Root cause (eerste observatie):** er bestond **geen** intent-route
van chat-berichten naar de `core/math_animation*`-stack. Animatie-
requests vielen door naar de provider, die Python/matplotlib-code +
externe Afbeeldingleverde — geen native output.

**Implementatie:**

- **Nieuw `core/math_animation_gen.py`** — intent + generatielaag:
  - `is_animation_request()` — NL/EN regex-detectie over alle
    addendum-formuleringen: "maak een animatie", "interactieve
    animatie", "visualiseer deze wiskunde", "laat dit dynamisch zien",
    "bewegende uitleg", "schuifregelaars", "zet in een nieuwe les",
    "animate this math function", enz. Rejectt correct: "les over
    animatie" (les-ontwerp), "visualiseer de grafiek", "schrijf python".
  - `wants_lesson_container()` — "in een nieuwe les" /
    "les met animatie" → documenttitel `Les: <topic>`.
  - `extract_topic()` / `_topic_key()` — deterministische
    onderwerp-herkenning (Pythagoras e.d.).
  - `_BUILDERS` — deterministische spec-builders; **Pythagoras
    5-12-13 exact**: a²+b² = 25+144 = **169**, c² = 169, c = 13.
    Rechthoekige driehoek + vierkanten op a, b, c met correcte
    geometrie (zijdenlengte 13 verified in test).
  - `ai_animation_spec()` — best-effort fallback via
    `core.ai_spec_extract.chat_text`; **altijd** `validate_or_raise`
    (syntax én semantiek); bij elke fout → `None` → eerlijke clarify.
    Deterministische builders hebben voorrang (AI kan Pythagoras
    nooit overschrijven — test).
  - `build_animation()` → `AnimationBuild(spec, document, ...)`;
    document = Math-Studio `blank_document()` + `[text, animation]`
    blocks, `meta.origin="marwanai"`, gevalideerd via
    `core.math_content.validate` (0 errors vereist).
  - `preview_text()` — "ANIMATIEVOORSTEL" chat-overzicht.

- **`chat_engine.py`** — nieuwe `_animation_step`-pipeline-slot
  (naast `_lesson_step`/`_worksheet_step`, vóór beide zodat
  "les met animatie" de animatie meeneemt; les-ontwerpen zónder
  animatie worden niet onderschept → G4.7 ongemoeid):
  - request → async build (token/latest-wins, `_anim_pending`) →
    preview-bericht → `ja` opent **echt** Math-Studio-document via
    `open_math_studio(document=...)` of `deps["mathstudio_open"]`;
    `preview` opent de **geïsoleerde** MarwanaMathAnimation-preview
    (`core.math_animation_preview_client`, token-auth loopback,
    niet-persistent); `annuleer` ruimt op; `pas het aan` → eerlijke
    `anim_modify_hint` (spec-editing via chat is nog geen feature).
  - `_AnimFlow` per sessie, TTL 1800s, max 8 flows, preview-client
    disposal; `shutdown()` ruimt op.
  - `deps["animation_build"]` test-hook (provider-vrij testen).

- **`core/chat_sessions.py`** — Windows-race fix: `_write`
  unieke tmp-naam + retry op `PermissionError` (de asynchrone
  animatie-flow legde deze pre-existing race bloot).

- **`locales/nl.json` + `en.json`** — 13 nieuwe `marwanai.engine.anim_*`
  + `thinking_anim` keys.

## 3. Probleem C — "nieuwe les"

**Eerlijk antwoord:** de animatie komt in een **nieuw
Math-Studio-document** (`kind="worksheet"`, titel `Les: <topic>`
bij les-container-verzoeken). Het is een echt,
opslagbaar/bewerkbaar document met `animation`-block dat de
bestaande studio-renderer/preview-client afspeelt.

**Gap (bewust niet geveinsd):** dit is **niet** het G4.7
`lesson_workflow`-objectmodel (lessen met placement/doelen). De
les-content-soorten (`DOCUMENT_KINDS`) kennen geen animation-item;
het document is een worksheet-achtige container. Wensen om een
animatie in een "echte" G4.7-les te plaatsen vereist een aparte
integratie — gerapporteerd als ontbrekende architectuur (§6).

Bevestigingsflow is reëel: `ja` → `open_math_studio(document=...)`
→ native venster; document pas opgeslagen als gebruiker Opslaan
gebruikt (consistent met worksheet-flow). `anim_opened`-tekst zegt
dit expliciet. Fout bij openen → `anim_open_failed`, voorstel
blijft retryable (`test_animation_open_failure_keeps_proposal`).

## 4. Probleem D — wiskundige betrouwbaarheid

Pythagoras-case exact gevalideerd:
- a=5, b=12 → a²=25, b²=144, a²+b²=**169**, c²=**169**, c=**13**.
- Labels `a = 5`, `b = 12`, `c = 13`, areas 25/144/169 in spec.
- Formule-entity toont de kloppende vergelijking (geen "169 is c").
- Vierkants-zijde op hypotenusa = 13 (test: alle 4 zijden ≈13,
  driehoeks Punten A,B ∈ vierkant Punten).
- Timeline-eventsalleen bestaande entity-id's, `at_ms` ∈ [0,
  duration_ms]; `AnimationEngine.state_at(duration)` rendert
  eindtoestand correct.

## 5. Gewijzigde/nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `core/math_animation_gen.py` | NIEUW — intent + spec/document-builders |
| `apps/marwanai_web/chat_engine.py` | `_AnimFlow`, `_animation_step`, `_animation_ai_start`, `_animation_open_preview`, `_ANIM_PREVIEW_RE`, `_ANIM_MODIFY_RE`, `_run`-integratie, shutdown-cleanup |
| `apps/marwanai_web/static/workspace.js` | `findUserBubble`/`adoptOrCreateUserBubble`/`reattachStreams` dedup + selftest `user_bubble_dedup` |
| `core/chat_sessions.py` | `_write`: unieke tmp + PermissionError-retry |
| `locales/nl.json`, `locales/en.json` | 14 nieuwe engine-keys |
| `tools/test_math_animation_gen.py` | NIEUW — 40 tests |
| `tools/test_marwanai_web_animation.py` | NIEUW — 9 engine-flow tests |

## 6. Ontbrekende architectuur / capability-gaps (eerlijk)

1. **G4.7-lesobject**: animatie-document is Math-Studio-worksheet
   getiteld "Les: …", geen lesson_workflow-document.
2. **modify_animation**: geen spec-mutatie via chat; usuário wordt
   naar Math Studio verwezen (`anim_modify_hint`). Preview-client
   ondersteunt `update`/`set_parameter`, maar de chat-flow expose
   die feed niet.
3. **AI-spec fallback**: code + tests aanwezig, maar niet tegen een
   echte provider gedraaid (provider_mode=local_only; de
   deterministische Pythagoras-builder dekt de praktijktest).
4. **Generieke animaties**: alleen Pythagoras heeft een
   deterministische builder; andere topics gaan via AI-spec of
   eerlijke clarify — geen "alles kan"-claim.
5. **Persistente preview-state**: `_AnimFlow` is in-memory; na
   herstart is "ja" op een oude preview niet meer mogelijk
   (`anim_preview_expired` na 30 min TTL).

## 7. Tests

| Suite | Resultaat |
|---|---|
| `test_math_animation_gen.py` | 40/40 PASS |
| `test_marwanai_web_animation.py` | 9/9 PASS |
| Regressie: alle `test_marwanai_web_*` + `test_math_animation*` | **206/206 PASS** |

Getest: intent-detectie (alle addendum-formuleringen + rejects),
Pythagoras-spec validatie + exacte wiskunde + engine-render,
document-bouw + serialize/deserialize roundtrip ("blijft na
heropenen"), clarify zonder topic, ongeldige specs afgewezen
(syntax én semantiek), AI-fallback fault-injectie, preview→ja→
MathStudio-open, cancel, open-failure retry, busy-gate
één-generatie, preview-commando, modify-hint.

**Niet gedraaid:** GUI-e2e/WebView2-selftest voor deze flow
(vereist draaiende app; de preview-client is bestaand getest via
`test_math_animation_preview*`).

## 8. Wat end-to-end werkt

"Kun je een animatie voor mij maken over een pythagoras, maak die
en zet die in een nieuwe les!" → intent herkend → deterministische
spec (exacte 5-12-13-wiskunde) → ANIMATIEVOORSTEL → `ja` →
écht Math-Studio-venster met animation-block → Opslaan = persistent
document. Geen Python-code, geen externe afbeeldingen, geen
verzonnen links; mislukkingen zijn eerlijke clarifies.

"Ik wil een interactieve animatie" → herkend, maar zonder onderwerp
→ eerlijke clarify (geen nep-output). Met onderwerp → zelfde flow.

**Gestopt na deze fase. Geen release/publicatie/preview gestart.**

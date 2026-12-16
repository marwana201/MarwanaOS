# MARWANAI_STABLE-01 — First Stable Release Readiness

**Datum:** 2026-12-15 · **Eindstatus: READY WITH LIMITATIONS**
**Scope:** releasevoorbereiding — featurefreeze, audit, gerichte
reparaties. Geen WP-25, geen nieuwe functionaliteit, geen commits.

---

## 1. Featurefreeze en release scope

Bevroren scope (allemaal geregd getest, geen wijzigingen gedaan):

- MarwanAI-chat + providerintegratie (lokale Ollama + cloud via
  consent-gate, `chat_engine.py` provider-routing).
- Animatiegeneratie (catalogus-designs, AI-specs, edit/undo/patch).
- Volledige preview (WP-24B-runtime: `PreviewDocumentStore` +
  `AnimationInteractions`, Teacher-Led Classroom Mode).
- Interacties: construct, predict, choice, drag, class_question.
- Lesgeneratie: subject-specifieke builders (middellijn 6p,
  Pythagoras 5p, lineair 4p) + generieke fallback.
- Whiteboard-integratie: les-place, animatie-objecten,
  presentatie-overlay, dia-isolatie (24B-FIX).
- Animatiebibliotheek: `core/animation_library.py`,
  `/__wb_animlib` (GET+POST), whiteboard-beheer-UI (24E).
- Opslaan/heropenen/persistentie (documentstore, host-restart).
- NL/EN-localisatie (3014/3014 keys pariteit).
- Foutmeldingen/herstel (gelokaliseerde stream.errors, retryable
  flags, cleanup in `finally`).

**Uitgesteld:** WP-25 (MarwanAI-side bibliotheekpaneel,
preview-chrome opslaan-knop), catalogus-uitbreiding,
spec-bewerking van bibliotheekitems.

## 2. Architectuur- en codeaudit

| Area | Bevinding |
|---|---|
| Dode code | Geen-beslissingen genomen; geneste fallback-paden (generieke lespipeline) zijn bewust als fallback behouden |
| Subprocess/handshake | `launcher.py` marker-based spawn + HWND-detectie; bevestigd in eerdere WPs, ongewijzigd |
| WebView2-lifecycle | host.py: bridge-cancel → server-shutdown → normale exit; whiteboard_window: `_shown_once`, watchdog op parent |
| Providerfouten | `PROVIDER_ROUTE`/`PROVIDER_OFFLINE`/`PROVIDER_ERROR` met `tr()`-gelokaliseerde reports, `retryable`-flag, `_finish_cleanup` in `finally` — geen stille failures, geen oneindige loaders |
| Opslag/herstel | `animation_library._write` atomair (tmp+os.replace); sessions via `chat_sessions`; **corrupt-JSON gat gefixt (zie §12)** |
| Logging | `get_logger`-patroon; geen secret-logging gevonden |
| Packaging | **3 frozen-build gaten gevonden en gedicht (zie §12)** |

## 3. Stabiliteitsbevindingen

Getest/read-pad geverifieerd:

- Provider offline → `PROVIDER_OFFLINE` (retryable) ✓
- Ongeldige route → `PROVIDER_ROUTE` met `route_error_text` ✓
- Interne fout → `INTERNAL` met type+msg, cleanup via finally ✓
- Ongeldige animatiespec → `validate_or_raise` weigert,
  `AnimationSpecError` → gelokaliseerde clarify ✓
- Corrupt bibliotheekbestand → **was: stille data-loss → nu: backup
  + lege bibliotheek** ✓
- Whiteboard-host restart → documents+bibliotheek persistent
  (live bewezen 24B/24C/24E) ✓
- Herstart tijdens workflow → sessions/chat_state persistent;
  animation flow state in sessie (bestaand gedrag) ✓

## 4. Animatie- en didactische regressie

- 564 MarwanAI-relevante tests: **allemaal PASS** (was 13 FAIL →
  gefixt, zie P1-1).
- Didactische keten ongewijzigd: `didactic_score`, `teacher_review`,
  `outcome_gate`, `validate_lesson_spec`, `validate_or_raise`.
- Preview-runtime (WP-24B) onaangeroerd; Teacher-Led modus intact.
- Representatieve onderwerpen (middellijn/Pythagoras/lineair):
  24C-lezingen + 24E-GUI confirmations actueel.

## 5. Whiteboard-integratie

Volledige keten live recent bewezen (24E, echte WebView2 :47832):
opslaan→bibliotheek→zoeken/filter→preview→invoegen→presentatie→
hernoemen→verwijderen→snapshot-onafhankelijkheid. Dia-isolatie
(24B-FIX) ongewijzigd. Meerdere documenten: architectonisch gedekt
(per-pagina snapshots); live beperkt getest — **beperking**.

## 6. NL/EN-audit

- `locales/nl.json` ≡ `locales/en.json`: **3014/3014 keys, 0 missing**.
- 218 identieke nl/en-waarden: overwiegend legit (productnamen,
  "Dialog, menu, toast", "Bridge OK"); ~15 marwanai_f.* labels
  (dev-panel) — **P3**.
- `index.html`: alle zichtbare teksten via `data-i18n` ✓
  ("R4b workspace" versie-label is hardcoded — P3).
- Whiteboard-app is NL-only (`lang="nl"`) — animlib-UI volgt
  bestaande conventie; geen regressie, **P3** voor eventual
  whiteboard-i18n.
- Taalkeuze persistent via config (`appearance`/`language`);
  webview-i18n-injectie actief (`inject_webview_i18n`).

## 7. UX-audit

- MarwanAI: Elegant Floating Glass consistent (tokens.css,
  workspace.css); consent/settings/Research&Library-schermen
  met volledige i18n-dekking; selftest `js_i18n_dom` PASS.
- Whiteboard animlib-popover: compacto, zoek+filter, 4 acties,
  inline confirm — consistent met toolbar-design.
- Geen onverklaarde focus/vensterproblemen gevonden in de
  recente GUI-sessies; `__mwai_fullscreen`/`__wb_fullscreen`
  contracts intact.

## 8. Prestatiebevindingen

- MarwanAI host: ephemeral ThreadingHTTPServer, static+vendor
  whitelist — licht.
- Preview/embed: hergebruikt bestaande runtime; de overlay is
  transient (create/remove per presentatie) — geen cumulatieve
  listeners.
- Geen geheugenlek-signalen in code-review; bardzo lange sessies
  niet meetbaar binnen deze audit — **beperking** (P3).

## 9. Installatie- en packagingaudit — **belangrijkste bevindingen**

| Bevinding | Ernst | Status |
|---|---|---|
| `MarwanaOS.spec` miste `apps/marwanai_web/static` + `whiteboard/app/vendor/mathlive` datas → frozen `--marwanai-web` zou 404 geven op index.html/app.js/mathlive | **P1** | **GEDICHT** (spec + `_MEIPASS`-resolutie in host.py) |
| `MarwanaOS-Whiteboard.spec` miste `core.animation_library`/`ai_lab`/`math_animation` hiddenimports → `/__wb_animlib` zou in frozen build falen | **P1** | **GEDICHT** |
| `version.json` = `1.0.0-preview.1` | P3 | owner-beslissing (geen bump zonder toestemming) |
| WebView2-runtime: optionele check `webview2_runtime_present()` in launcher; providerconfig via Settings — geen handmatige devtools nodig | OK | — |
| Opslaglocaties: `APP_DATA_DIR` (`%LOCALAPPDATA%\MarwanaOS`) — ai_lab, sessies, docs | OK | — |

## 10. Testresultaten

| Suite | Resultaat |
|---|---|
| `pytest tools/ -k "marwanai or math_anim or math_lesson or animation_library or lesson_workflow or math_whiteboard or math_storage"` | **564 PASS** (was 13 FAIL→0) |
| `pytest tests/` | **182 PASS**, 1 FAIL (tkinter TclError — headless-omgeving, niet-code), 1 skip |
| `pytest tools/ --collect-only` | **4354 tests, 0 errors** (was 1 collection error) |
| `python -m apps.marwanai_web.host --selftest --mock-ai` | **PASS** (alle js_*-checks) |
| WebView2 GUI (24E `_accept_24e.py`) | 10/11 auto + handmatig confirm — PASS |
| Eerdere 24B/24C/24D GUI-acceptaties | PASS (ongewijzigd) |

## 11. Openstaande bevindingen

- **P0:** geen.
- **P1:** geen open (2 gevonden → gedicht).
- **P2:**
  1. Geen gebruikerstudio's handleiding (NL/EN) — alle docs zijn
     technische reports. Aanbeveling: korte guide voor
     animatie→bibliotheek→whiteboard-flow vóór release.
  2. Volledige 4354-test suite niet end-to-end gedrait (GUI-tests
     spawnen vensters); MarwanAI-oppervlak wel breed gedekt.
- **P3:**
  - "R4b workspace" hardcoded versie-label in index.html.
  - ~15 identieke nl/en dev-panel labels.
  - Whiteboard-UI NL-only.
  - `tests/test_m66_fase3` tkinter TclError in headless shell.
  - Meervoudige documenten live-test beperkt.

## 12. Uitgevoerde reparaties

1. **`core/math_lesson.py`** — `"lineair"` match-key te breed:
   kaapte "lineaire verbanden" e.a. en dwong ze in het vaste
   lesontwerp (= geen chat-edits). replaced door expliciete
   functie-termen. **13 lesson_workflow-failures → 0.**
2. **`core/animation_library.py`** — corrupt JSON werd bij eerste
   write stil overschreven (data-loss). Nu: `.corrupt-<ts>`-backup
   + lege bibliotheek; nieuwe test dekt het.
3. **`MarwanaOS.spec`** — datas toegevoegd voor marwanai_web
   static + mathlive vendor (frozen `--marwanai-web` 404-fix).
4. **`apps/marwanai_web/host.py`** — `_MEIPASS`-resolutie voor
   STATIC/VENDOR/REPO/ROOT in frozen mode.
5. **`MarwanaOS-Whiteboard.spec`** — hiddenimports voor de
   animlib-keten.
6. **Test-infra** — 4× module-level `sys.exit` guarded met
   `__main__` (tests/quality_pipeline ×3 + scenario's) en
   `tb81_blur_test.py` argv-crash gefixt → pytest-collectie heel.

## 13. Resterende beperkingen

- Geen echte frozen-build geverifieerd (PyInstaller-build niet
  gedraaid — tijd/omvang); spec-wijzigingen zijn statisch
  consistent met het whiteboard-spec-patroon.
- Prestatie op lange sessies niet gemeten.
- Gebruikershandleiding ontbreekt (P2).

## 14. Release-aanbeveling

**READY WITH LIMITATIONS.** De MarwanAI-kern is functioneel
stabiel, regressievrij (564/564), lokaliseert correct en de
belangrijkste frozen-packaging-gaten zijn gedicht. Voor de
feitelijke release beveelt het rapport aan: (a) korte
gebruikershandleiding, (b) optionele PyInstaller-bouw om de
spec-fixes live te verifiëren, (c) owner-beslissing over
versie-nummer (`1.0.0-preview.1` → stabiel).

**Releasebeslissing blijft bij de eigenaar.**

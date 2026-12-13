# M6-6 — MarwanAI Mathematical Chat Experience

**Status: FASE 1 (architectuuraudit + UX-ontwerp) — wacht op goedkeuring.**
Geen productcode gewijzigd in deze fase.

Machine: Samsung Galaxy Book4 Edge (ARM64, Win11) — enige testmachine.

---

## 1. Architectuuraudit

### 1.1 Berichtenweergave (uitvoer)

- `ui/chat_formatting.py` (658 regels) — pure-Tkinter renderer:
  - Markdown: headings, quote, rule, bullets/nummers, `code`-blokken met
    syntax highlighting + regelnummers + kopieerknop (`_insert_code_block`).
  - **Math:** `latex_to_readable()` — deterministische LaTeX→Unicode/2D:
    `\frac` (incl. stacked display + vulgar), `\sqrt[n]`, `^`/`_` →
    super/subscript, `\sum/\int/\prod` met grenzen, `pmatrix/bmatrix/
    matrix/vmatrix` → Unicode-matrix, `cases` → piecewise, `aligned/
    gathered` scaffolding gestript, Griekse letters, operatoren,
    `\mathbb`, accenten, `\text/\mathrm`.
  - Inline fraction-widget (`FractionWidget`, embedded Canvas) voor
    `a/b` in prose.
  - **Streaming:** `_unclosed_math_start` detecteert open `$`/`$$`/`\(`/`\[`
    en toont de staart als `math_pending` (geen raw-LaTeX-flash).
  - Instellingen: `math_rendering`, `emoji_display`, `code_line_numbers`,
    `compact_messages`, `show_timestamps` via `configure_tags`.
  - Beperking: renderer is een **approximerende Unicode/2D-weergave**,
    geen echte math-typesetting (documented in `math_content/display.py`).

- `ui/chat_display.py` (665 regels) — QUALITY-rapporten, metadata,
  correctie-detectie, bestandslezing; niet de primaire renderer.
- `apps/marwana_chat_parts/transcript.py` — `_copy_last_answer`
  (kopieert volledige assistant-content incl. raw `$...$`-bron).

### 1.2 Berichtsinvoer (composer)

- `apps/marwana_chat.py` ~L354-422: `input_frame` (CTkFrame) met
  `input_btns`-rij: 📎 attach, 😊 emoji-picker, **∑ math-input**,
  ☁ prefer-cloud; `self.input` = **CTkTextbox height=68 vast**,
  `<Return>`=send, `<Shift-Return>`=newline, `text_limits.guard_paste`.
- `send_button`/`stop_button` rechts; provider-badge + connection-status.
- `dialogs.py::_open_math_input` — **bestaande WYSIWYG-claim maar
 feitelijk LaTeX-bron-editor**: CTkTextbox voor raw LaTeX + palet
  (7 categorieën: breuken/wortels, machten/indices, integralen,
  operatoren, Grieks, structuur) + live `latex_to_readable`-preview +
  "Inline $…$" / "Display $$…$$"-insert in `self.input`.
  → Dit is precies de editor die de spec afkeurt ("alleen LaTeX-code").

### 1.3 Bestaande herbruikbare formule-componenten (KERNVONDST)

| Component | Locatie | Herbruikbaarheid |
|---|---|---|
| **MathLive 0.111.4 (vendored, MIT, offline)** | `whiteboard/app/vendor/mathlive/` | **Direct herbruikbaar** — geen dependency, geen netwerk |
| WYSIWYG formula-editor (math-field, VK-policy manual, paste-ready) | `whiteboard/app/src/math/formulaEditor.js` | Patronen + code herbruikbaar |
| Formula-render (MathLive→SVG/markup, font-loading) | `whiteboard/app/src/math/formula.js` | Referentie voor render-opties |
| Proto-testpagina | `whiteboard/app/proto/math-input.html` | **Klaar bruikbaar als editor-UI** |
| MathLive→PDF via headless Edge | `core/math_html.py` (`render_html_pdf`, `_edge_executable`) | **Bewijst** dat vendored MathLive + headless Edge op deze machine offline werkt |
| Math-content model (v2 blokken/segmenten) | `core/math_content/` | Math-Studio-specifiek; te zwaar voor chat-invoer |
| `latex_to_readable` / `latex_to_text` | `ui/chat_formatting.py`, `core/math_content/display.py` | Bestaande render-laag; uitbreidbaar |
| Fallback-serverpatroon (`__wb_*` endpoints, ThreadingHTTPServer) | `apps/whiteboard.py` | **Bewijst** in-process HTTP+browser-patroon zonder pywebview |

**pywebview is NIET geïnstalleerd** (M6-4-besogne) → geen embedded-webview-optie zonder nieuwe dependency.

### 1.4 Design-tokens / glass

`ui/design.py`: BG-deepest→BG→BG_ALT→PANEL→PANEL_HOVER→PANEL_ACTIVE,
`accent_soft()`/`accent_soft_hover()` (accent-afgeleid), `ACCENT_SOFT`,
`glass_*` legacy-aliasen, `ui/glass.py` (615 regels floating-glass).
Chat gebruikt theme_config (`input_bg`, `chat_bg`, `sidebar`, `header`,
`selected`, `muted`, `text`) — consistente token-laag aanwezig.

---

## 2. Huidige beperkingen (gap-analyse t.o.v. spec)

| # | Spec-vereiste | Huidige staat | Gap |
|---|---|---|---|
| B1 | Visuele formule-invoer zonder LaTeX typen | LaTeX-bron-editor + palet | **Groot** — editor toont LaTeX-code |
| B2 | Contextgevoelig wiskundig toetsenbord (10 categorieën) | Palet met 7 categorieën, statisch | Middel — herindelen/uitbreiden |
| B3 | Meerdere formules per bericht, inline+display mix | `$..$`/`$$..$$` tokens werken al | Klein — invoer-pad alleen |
| B4 | Tekst+formules in één invoer, tekst behouden | CTkTextbox bevat alles; editor opent modal en sluit, tekst in `self.input` blijft | Klein — editor moet invoegen i.p.v. apartvak |
| B5 | Hoogwaardige LaTeX-rendering (aligned, matrices, cases) | `latex_to_readable` dekt matrix/cases/aligned(deels), approximatief | **Groot** — Unicode/2D is geen typesetting |
| B6 | Formule kopiëren als LaTeX én leesbaar | alleen "laatste antwoord"-kopie (raw bron) | Middel — per-formule bron nodig |
| B7 | Formule heropenen/bewerken | bestaat niet | Middel — LaTeX-bron is in content bewaard |
| B8 | Stap-voor-stap visueel onderscheid | markdown-listweergave generiek | Klein-middel — detectie `x=..`-regels |
| B9 | Verificatieonderscheid (gegenereerd/geverifieerd/onzeker) | `math_verifier_status` in diagnostics; badge op Gemini-pad | Klein — visualisatie/statuslabel |
| B10 | Professionele Chat UI 2.0 | functioneel, sober; composer vast 68px | Middel — polish/focus, geen rewrite |
| B11 | Lange antwoorden/layoutverschuiving streaming | `math_pending` voorkomt LaTeX-flash; scroll `see("end")` | Klein — verifiëren bij lange streams |

---

## 3. UX-ontwerp (ontwerp Proposal)

### 3.1 Composer (invoer)

- Bestaande rij behouden: 📎 😊 **fx** ☁ — `∑` hernoemen naar **fx**
  (duidelijker "formule") of `ƒx`; tooltip "Wiskunde invoeren".
- `self.input` (CTkTextbox): height 68 → **min 68, auto-grow tot ~220px**
  op basis van regel aantal (na paste/insert); scrollbar bij overflow.
- Math Editor opent als **modale dialoog** (bestaand patroon
  `_track_popup`/`animate_popup`); invoegen happen in `self.input` op
  cursorpositie (`insert` mark), niet `end` — meervoudige formules
 (seq. `$..$`/`$$..$$` + space).
- Inline/display-keuze in editor-result; precedent:
  `✦ Inline $…$` / `✦✦ Display $$…$$` (bestaand, behouden).

### 3.2 Berichtenweergave

- Bestaande tag-hiërarchie behouden (`user`/`assistant`/`math`/
  `display_math`/`code_box`); subtiele verfijningen:
  - `display_math` krijgt eigen surface (`BG_DEEPEST` +Acadische
    accent-linkerrand of centrale matte) i.p.v. plat.
  - `math_pending` clearly als " formule wordt opgebouwd…" (zachte
    muted-stijl, geen schrik-effect).
  - Per-assistant-bericht action-rij (hover): Kopiëren (LAATSTE
    antwoord), Kopieer LaTeX-bron, Eventueel "Open in editor".
- Geen cards overal; hiërarchie via spacing/typografie (spec).

### 3.3 Math Editor (dialoog)

- **Vervangt** de LaTeX-bron-editor. Layout:
  - Boven: live WYSIWYG math-field (MathLive, large).
  - Midden: categorie-tabs (10 spec-categorieën) → compacte
    template-knoppen die in het veld invoegen (MathLive-generates
    proper LaTeX, niet raw string-plak).
  - Onder: ✦ Inline $…$ / ✦✦ Display $$…$$ / Meerdere invoegen /
    Wissen.
- Multiple formules: "Invoegen" voegt toe en **houdt dialoog open**;
  "Klaar" sluit. Bewerken: openen met bestaande LaTeX-bron.

### 3.4 Rendering

- Fase 2: `latex_to_readable` uitbreiden (`aligned` rij-splitsing,
  `\begin{pmatrix}` colon-spec, `\overrightarrow`, `\hat/\bar` al
 covered) + pending-math-afronding bij `done`.
- Fase 4 (optioneel, HQ): headless-Edge MathLive→SVG/PNG voor
  display-formules met cache — zelfde pipeline als `math_html.py`;
  inline blijft Unicode/2D. Documenteer als enhancement, niet
  blocker (Tkinter kan geen HTML tonen).

---

## 4. Gekozen formule-editor en onderbouwing

**Keuze: MathLive 0.111.4 via headless browser (default browser) op een
tijdelijke in-process HTTP-server** — het whiteboard-fallbackpatroon.

- Server: `ThreadingHTTPServer` op `127.0.0.1:0` (ephemeral), serveert
  `whiteboard/app/vendor/mathlive/` + een mini chat-math-input pagina
  (gebaseerd op `proto/math-input.html`, MVVM-licht).
- Browser: `webbrowser.open()` →élkeFormula POSTt `{latex, display}`
  terug naar `http://127.0.0.1:<port>/__math_result`; server shutdown
  na eerste geldige respons of dialoog-cancel (timeout-guard).
- Chat Kant: `_open_math_input` start server-thread → opent browser →
  blokkeert op `queue.Queue`/`threading.Event` (max ~120s) → invoegen.
  UI blijft responsief (dialoog in browser, geen Tk-interactie nodig).
- **Waarom niet pywebview:** niet geïnstalleerd; nieuwe dependency
  vermijden. Browser is altijd aanwezig (fallback whiteboard bewijst
  het).
- **Waarom niet tkinter-native WYSIWYG:** onhaalbaar om MathLive-
  kwaliteit te evenaren; spec eist "geen LaTeX-code tonen".
- **Fallback:** als browser/server faalt → bestaande upgraded
  dialoog (palet+preview) blijft als degrade-pad (nooit brak).

**Alternatief overwogen & verworpen:** embedded webview (dep),
MathJax/KaTeX (extra vendor+renderer, chat is Tkinter), pure-LaTeX
(bestaand, spec-afkeur).

---

## 5. Math Input-architectuur

```
∑/fx-knop → _open_math_input()
   ├─ _MathInputServer (ThreadingHTTPServer, 127.0.0.1:0)
   │    GET  /            → chat_math_input.html (vendored mathlive)
   │    GET  /vendor/*    → whiteboard/app/vendor/mathlive/*
   │    POST /__math_result → {latex, mathjson?, display} → queue
   ├─ webbrowser.open(url)
   └─ wait(result, timeout=120s) → insert "$latex$"/"$$latex$$"
        op cursor in self.input (meervoudig, cursor-mark)
```

- LaTeX-bron blijft de interchange-formaat (consistently met
  `latex_to_readable`, `math_verifier`, whiteboard `formula` objects).
- Meerdere formules: server blijft open tot "Klaar" of timeout; elke
  POST = één invoeging.
- Tekstbehoud: `self.input` wordt nooit gewist; invoegen op `insert`.
- Geen alternatieve AI-pipeline: input blijft platte tekst met
  `$..$`/`$$..$$` tokens — exacte bestaande contracten.

## 6. Math Rendering-architectuur

- **Huidig:** `latex_to_readable` Unicode/2D + `FractionWidget` +
  `math`/`display_math`/`math_pending` tags. Behouden en uitbreiden.
- **Optionele HQ-laag (Fase 4):** `core/math_html.py`-patroon:
  headless Edge + vendored MathLive `convertLatexToMarkup` → SVG →
  PNG (Edge screenshot) → `tk.PhotoImage` embed in Text
  `image_create`. Cache per latex-hash. Fallback → `latex_to_readable`.
  Inline-formules blijven native (snel); display-formules krijgen
  typesetting-kwaliteit. **Besluit in Fase 4, niet nu.**
- Ongeldige LaTeX: `latex_to_readable` fallback toont bron leesbaar
  (nooit crash); pending→bij `done` altijd definitieve render.

## 7. Interactie met bestaande AI-componenten

- `ProviderRequest.messages` — ongewijzigd; formules zijn tekst.
- `task_understanding`/`math_task_profile`/`intelligent_routing` —
  untouched; `\(...\)`/`$..$`/`$$..$$` in user-berichten al begrepen.
- `math_verifier`/`math_step_verifier` — untouched; verifier
  LaTeX-bron in content.
- `context_intelligence`/`math_visualizer` — untouched.
- `vision`/`streaming`/`history` — ongewijzigd; session-content
  bewaart raw `$..$`-bron (copy-LaTeX gratis).
- **Geen** G3/G4-contractwijziging; geen Quality-Engine-wijziging;
  geen lesgenerator-wijziging.

## 8. Gewijzigde bestanden (gepland — Fase 2+)

| Bestand | Wijziging |
|---|---|
| `apps/marwana_chat_parts/dialogs.py` | `_open_math_input` → MathLive-serverpad + fallback; editor-result-meerdere-inserts |
| `apps/marwana_chat.py` | composer auto-grow, fx-label, cursor-insert |
| `ui/chat_formatting.py` | `latex_to_readable` uitbreidingen, display_math-surface, pending-afronding |
| `apps/marwana_chat_parts/transcript.py` | per-bericht copy/LaTeX-acties (optioneel) |
| `whiteboard/app/proto/chat-math-input.html` (nieuw klein) | MathLive UI (of inline in dialogs.py-string) |
| `tools/test_math_input_m66.py` (nieuw) | unit/integratie-tests |
| `tools/ai_test_manifest.json` | nieuwe test registreren |

Geen wijziging aan: Quality Engine, G3/G4-contracten, lesson_*,
whiteboard main.js, provider/router.

## 9. Uitgevoerde tests (Fase 1)

- Architectuur-inventaris: read-only inspectie van alle §2-benoemde
  bestanden (chat_*, chat_formatting, chat_display, math_*,
  formulaEditor/formula.js, math_html, design/glass).
- Bevestigd: vendored MathLive aanwezig, `proto/math-input.html`
  werkt, headless-Edge MathLive-pipeline bestaat (`math_html.py`).
- Geen code-tests nodig (geen code gewijzigd).

## 10. GUI-acceptatie (gepland)

Fase 6: echte GUI op testmachine — editor openen/invoegen/bewerken,
meerdere formules, tekstbehoud, streaming+pending, copy, lange
berichten, regressies (attach/vision/provider/lessen/whiteboard).
`tools/_tmp_m66_gui.py`-patroon hergebruiken.

## 11. Resterende beperkingen (bekend bij aanvang)

- Tkinter kan geen HTML/MathJax renderen → "echte" typesetting vereist
  óf de Fase-4 Edge→PNG-laag, óf Unicode/2D blijft ceiling.
- Browser-popup voor editor is extern venster (geen inline embed) —
  acceptabel als modal-flow, documenteer.
- MathLive 0.111.4 is vendored; upgrades = handmatige vendor-update.
- pywebview afwezig → geen embedded variant.

## 12. Fasebeoordeling

**Fase 1: KLAAR — wacht op expliciete goedkeuring.**

Open design-keuzes voor de gebruiker:
1. **Editor-pad:** MathLive-via-browser (aanbevolen) vs upgraded
   LaTeX-palet (goedkoper, spec-marginaal).
2. **Rendering-HQ:** Fase-4 Edge→PNG-optie nu meenemen of later.
3. **Composer auto-grow** en per-bericht-acties: scope-ja/nee.

**STOP — wacht op goedkeuring voor Fase 2.**

---

# FASE 2 — CHAT UI & MATH INPUT FOUNDATION (geïmplementeerd)

Status: **IMPLEMENTED + VERIFIED** (unit/integration/browser/GUI).

## A. Gewijzigde/nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `apps/math_input_server.py` | **NIEUW** — `MathInputServer` (ThreadingHTTPServer 127.0.0.1:0), `MathInputRegistry`, `build_math_snippet`, `extract_math_selection` |
| `apps/marwana_chat_parts/math_editor.html` | **NIEUW** — MathLive-editorpagina (12 categorieën, template-knoppen, VK-toggle, inline/display-POST, autotest-hook) |
| `apps/marwana_chat.py` | composer auto-grow binds + `_schedule_input_autogrow`/`_auto_grow_input`; fx-knop (was ∑); contextmenu-bind op transcript; `_on_messages_context`, `_ctx_copy`, `_extract_latex_sources` |
| `apps/marwana_chat_parts/dialogs.py` | `_open_math_input` → browser-pad + `_math_poll`/`_insert_math_result`/`_math_input_selection`; oude dialoog → `_open_math_input_fallback` (ongewijzigde functionaliteit, nu cursor-insert + autogrow) |
| `ui/chat_formatting.py` | `render_messages` tagt elk bericht (`msguser_i`/`msgasst_i`) + `text._msg_contents` voor context-acties |
| `tools/test_chat_modular_m62.py` | `EXPECTED_TOTAL_METHODS` 116→125 (+9 M6-6-methoden) |
| `tests/test_m66_math_input.py` | **NIEUW** — 21 tests |
| `tests/_m66_browser_check.py`, `tests/_m66_gui_acceptance.py` | verificatie-scripts (echte Edge / echte Tk) |

## B. Architectuur

- **fx-knop** → `_open_math_input`: leest eventuele `$…$`/`$$…$$`/`\(...\)`/`\[…\]`- of kale-LaTeX-selectie → `MathInputRegistry.open(initial_latex, replace_range)` → `webbrowser.open(srv.url)` → `_math_poll`-poller (150ms, UI-thread) drainet POST-resultaten → `_insert_math_result`.
- **Server**: GET `/` (editor), `/__math_init?sid=` (initial latex), `/vendor/mathlive/*` (whitelist: 3 bestandsnamen + `fonts/[A-Za-z0-9_-]+.woff2`), POST `/__math_result` `{sid,latex,display}`, POST `/__math_close`. Bound 127.0.0.1:0, max POST 256KiB, latex ≤20k tekens, sid `secrets.compare_digest`, 30min idle-timeout, max 4 sessies (oudste evicted).
- **Invoegen**: `$…$`/`$$…$$` via `build_math_snippet` (geen dubbele delimiters); op cursor (`insert`) of `end` tijdens sending; `replace_range` vervangt selectie als die nog math-achtig is (heropenen/bewerken).
- **Composer auto-grow**: 68px min → 220px max (displaylines × linespace + 18), debounce 60ms, CTkTextbox scrollt intern daarna. Enter/Shift+Enter ongewijzigd.
- **Per-berichtacties**: rechtermuisklik op transcript → "Kopieer bericht" + (assistant) "Kopieer formules (LaTeX)" via `_extract_latex_sources`; zonder tag → "Kopieer laatste antwoord". Bestaande Ctrl+C-knop intact.
- **Fallback**: server/browser-fout → `_open_math_input_fallback` (oorspronkelijke palet-dialoog, cursor-insert).

## C. Testresultaten

| Soort | Resultaat |
|---|---|
| Unit (`tests/test_m66_math_input.py`) | **21/21 PASS** — lifecycle, whitelist/traversal, sid-isolatie, POST-validatie, limieten, registry-eviction, snippet-delimiters, selecties |
| Integration (HTTP roundtrip) | **PASS** — echte GET/POST tegen draaiende server |
| Browser (echte Edge headless + MathLive) | **PASS** — `x^2`, `\alpha+1`, `\frac{a}{b}`, `\int_0^1 x^2\,dx` → LaTeX exact intact terug via POST |
| GUI (echte Tk/CTk, testmachine) | **12/12 PASS** — composer 68→103→220px cap, inline+display snippet, selectie→latex, replace-bewerking, server start/close, fallback aanwezig |
| Regressie `tools/run_ai_tests.py --all` | **46/46 PASS** (m62-teller bijgewerkt: +9 legitieme methoden) |

## D. Beveiliging

127.0.0.1-only, dynamische poort, geen directory listing, traverse-blokkade, content-type-whitelist, POST-limieten, sid-bound sessies, daemon-threads, `close()`/idle-sweep, UI-wijzigingen alleen op UI-thread (150ms-poller, M6-4-patroon).

## E. Resterende beperkingen (Fase 2)

- Editor is extern browservenster (geen inline embed) — spec-goedgekeurd pad.
- Rendering in chat blijft `latex_to_readable` (Unicode/2D); HQ-typesetting = Fase 4 (Edge→PNG, expliciet deferred).
- Per-berichtacties via contextmenu (rechtermuisklik), niet hover-knoppen — rustiger, Tkinter-conform.
- `_msg_contents`/tags gelden voor via `render_messages` getoonde berichten (incl. streaming-tail na finish); oudere sessies zonder her-render hebben tags pas na reload — acceptabel.
- Virtueel toetsenbord: `mathVirtualKeyboardPolicy="auto"` + handmatige toggle; categorie-tabs dekken de spec-tabel (12 groepen).

## F. Fasebeoordeling

**Fase 2: PASS WITH LIMITATIONS** — alle stopcriteria's uit §11 technisch aangetoond (echte browser, echte GUI, regressies groen). Beperkingen zijn de goedgekeurde scope-grenzen (extern venster, geen HQ-rendering), geen defecten.

**STOP — wacht op expliciete goedkeuring voor Fase 3** (volledige Math-Input-afwerking: nog te bepalen of er restpunten overwomen; Fase 3/4/5/6 van het M6-6-plan blijven open).

---

# FASE 3 — NATIVE MATH RENDERING & FORMULA INTERACTION (geïmplementeerd)

Status: **IMPLEMENTED + VERIFIED** (unit/integration/GUI).

## A. Auditbevindingen (voor implementatie)

1. **Streaming**: chunks gaan als rawe tekst de textbox in; pas bij
   `finish()` → `_render_stream_tail` → `render_messages` →
   `insert_markdown` (regel-voor-regel). `math_pending` werd alleen
   per-regel gebruikt.
2. **Bug gevonden**: `insert_markdown` verwerkte regels individueel →
   multi-line `$$…$$`/`\[…\]` display math brak (opener→pending,
   rest→plaintext).
3. **Bug gevonden (pre-existing)**: `_unclosed_math_start` gebruikte
   `rfind` → de *sluitende* `$$` gold als opener → `$$E=mc^2$$`
   rendert als `math_pending` raw. `$$`-posities alterneren
   open/dicht; oneven aantal → laatste is opener.
4. **`latex_to_readable`**: cases verloren `&`-conditie
   ("x   x≥0" i.p.v. "x als x≥0"); aligned/cases verder OK;
   onbekende commando's worden evident geneutraliseerd (fail-safe).
5. **Intersectie**: geen per-formule tagging → contextmenu kon niet
   "deze formule" treffen.
6. **Fase-2 bug**: `_math_poll` herstartte bij élke fx-klik →
   dubbele pollers (dubbele inserts).
7. **Tk-indexbug**: `index("end")` is constant (impliciete
   trailing-newline); echt invoegpunt = `end-1c`.

## B. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `ui/chat_formatting.py` | `_display_math_unclosed` + math-buffer in `insert_markdown` (multi-line `$$`/`\[\]`); `_tag_math_span`/`_math_sources`/`mathsrc_N`; `_insert_display_math`; cases `&`→"als"; `_unclosed_math_start` `$$`-pariteit-fix |
| `apps/marwana_chat.py` | `_math_source_at`, `_show_math_context` (LaTeX/leesbaar/MathLive per formule) |
| `apps/marwana_chat_parts/dialogs.py` | `_arm_math_poll` (dedup), `_open_math_editor_latex` (heropenen→composer, historie onaangeroerd) |
| `tools/test_chat_modular_m62.py` | teller 125→129 (+4 F3-methoden) |
| `tests/test_m66_fase3.py` | **NIEUW** — 17 tests |
| `tests/_m66_gui_fase3.py` | GUI-verificatie-script |

## C. Gedrag

- **Multi-line display math**: `$$…$$` en `\[…\]` over meerdere regels
  accumuleren tot de sluitende delimiter; ongesloten aan EOF → toch
  als display gerenderd (bron blijft). Code-fences onaangeroerd.
- **Per-formule interactie**: elke gerenderde inline/display-formule
  krijgt `mathsrc_N`-tag + LaTeX-bron in `text._math_sources`.
  Rechtermuisklik op formule → "Kopieer formule (LaTeX)" (exacte
  bron), "Kopieer leesbare tekst", "Bewerk in MathLive (composer)".
- **MathLive-heropenen**: opent editor met initiële LaTeX; resultaat
  gaat naar composer — historisch bericht wordt NIET gewijzigd
  (spec-C3-conforme beperking, documenteer).
- **Streaming**: provider-laag ongewijzigd; tail wordt bij finish
  correct als één geheel gerenderd (inclusief multi-line math).
- **Verifier**: ongewijzigd — badges/diagnosticsflow identiek;
  geen nieuwe claims.

## D. Testresultaten

| Soort | Resultaat |
|---|---|
| Unit/formatter (`test_m66_fase3.py`) | **17/17 PASS** — cases, aligned, multi-line $$, ongesloten EOF, code-fence-vrij, mathsrc-tags, ongeldige LaTeX |
| Bestaande M6-6 tests | 21/21 + 17/17 PASS |
| GUI (echte Tk/CTk) | **7/7 PASS** — multi-line render, tags, bron, `_math_source_at`, poller-dedup, editor-pad, cases-'als' |
| Regressie `run_ai_tests.py --all` | **46/46 PASS** (m62-teller +4) |

## E. Resterende beperkingen

- Rendering blijft Unicode/2D (`latex_to_readable`); echte
  typesetting = Fase 4 (Edge→SVG/PNG, deferred).
- Lange formules wrappen binnen kolombreedte (geen horizontale
  scroll in tk.Text `wrap="word"`) — leesbaar maar geen pan.
- `math_pending`-styling is per-regel; tijdens streaming wordt rawe
  tekst getoond tot `finish()` — floating preview is Fase-5/6.
- Formula-bewerking going naar composer (niet inline in history).

## F. Fasebeoordeling

**Fase 3: PASS WITH LIMITATIONS** — formatter-bugs hersteld, multi-
line display math werkt, per-formule LaTeX-interactie actief,
MathLive-heropenen functioneel, regressies groen. Beperkingen =
bewuste scope-grenzen (geen HQ-rendering, geen inline-history-edit).

**STOP — wacht op expliciete goedkeuring voor Fase 4** (HQ-rendering
via Edge→SVG/PNG).

# FASE 4 — HIGH-QUALITY MATHEMATICAL RENDERING (geïmplementeerd)

## A. Vooraudit & architectuurkeuze

**Route-beslissing (onderbouwd):** MathLive 0.111.4 produceert
uitsluitend HTML/CSS-markup (`convertLatexToMarkup`) — **geen SVG**.
Edge's SVG-rasterisatie is niet als API beschikbaar. De affidabele
route is daarom: headless-Edge `--screenshot` van een lokale pagina →
PIL-autocrop op de formularis bbox → PNG. PNG is spec-toegestaan
("PNG als praktische fallback") en `tk.PhotoImage` toont PNG native.
Dezelfde Edge+MathLive-pipeline als `core/math_html.py` (PDF-export,
bewezen offline op deze machine).

**Geen HTTP-server** (in tegenstelling tot Fase 2): de
renderpagina is statisch per render (`file://` +
`--allow-file-access-from-files`, bewezen in `render_html_pdf`);
de bbox wordt uit de screenshot zelf gehaald (witte achtergrond →
PIL-drempelcrop) — robuuster dan een POST-race en zonder server.

## B. Gewijzigde/nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `core/math_render.py` | **Nieuw** — renderpipeline, cache, async queue |
| `ui/chat_formatting.py` | `_insert_math_visual`, hooks, `apply_math_image`, `MARWANA_MATH_RENDER=off`-pad |
| `apps/marwana_chat.py` | hook-registratie in `__init__` |
| `apps/marwana_chat_parts/dialogs.py` | `_arm_render_poll`/`_render_poll` (+2 methoden) |
| `tools/test_chat_modular_m62.py` | teller 129→131 |
| `tests/test_m66_fase4.py` | 23 tests (unit + optionele live) |
| `tests/_m66_gui_fase4.py` | GUI-acceptatie |

## C. Renderingpipeline

1. `latex_to_readable` placeholder-inhoud wordt **direct** in een
   `tk.Label` (Cambria Math) getoond — de chat blokkeert nooit.
2. `math_render.request(latex, display)` → cache-key
   `sha256(version|profile|latex)`; hit → direct `PhotoImage`.
3. Miss → bounded `ThreadPoolExecutor(2)` → temporaire HTML
   (MathLive `convertLatexToMarkup`, `\displaystyle` voor display,
   font 18px inline / 30px display, `max_w`-transform-schaal —
   nooit afkappen, aspectratio exact) → headless Edge
   `--screenshot` (2400×1600, DSF=1, virtual-time-budget 20s,
   detached+poll-patroon uit `render_html_pdf`) → PIL-crop
   (wit-drempel, 3px pad) → atomair in cache.
4. `_render_poll` (200ms, UI-thread) drained `_DONE`-queue →
   `apply_math_image` → placeholder wordt PNG.
5. Fout/timeout/ongeldige LaTeX → placeholder-tekst blijft;
   mathsrc_N + `_math_sources` + contextmenu onaangeroerd.

**Cache:** `%LOCALAPPDATA%\MarwanaOS\math_render_cache\`, max 300
PNG's (LRU op mtime), PNG-magic-validatie, `.tmp`→`os.replace`.

## D. Integratie & interactie

- Inline én display formules als `window_create`-widgets; tag-range
  `mathsrc_N` dekt het widget-char → `_math_source_at` werkt
  ongewijzigd.
- Rechtermuisklik op de **afbeelding** → zelfde menu (kopieer LaTeX,
  kopieer leesbaar, bewerk in MathLive) via `_visual_click_hook`.
- `MARWANA_MATH_RENDER=off` → exact Fase-3 tekstgedrag (headless
  tests zonder Edge).
- Eenvoudige `\frac{a}{b}`-inline behoudt FractionWidget
  (crisp, sync) — overige formules gaan de PNG-route.

## E. Testresultaten

| Soort | Resultaat |
|---|---|
| Unit (`test_m66_fase4.py`) | **22 PASS + 1 skip** (live opt-in) — cachekey/hit/miss/LRU, corrupt-cache, PIL-crop, HTML-escaping, `\displaystyle`, validatie, async-plumbing, off-mode |
| Bestaande M6-6 | 17/17 Fase-3 + 21/21 Fase-2 PASS |
| GUI echt (Edge+cache) | **9/9 PASS** — 4 formules → PNG (90–174px breed), tags, bronnen, pending→0, cache-hit direct |
| Regressie `run_ai_tests.py --all` | **46/46 PASS** (m62-teller +2) |

## F. Performancemetingen (echt, deze machine)

| Scenario | Meting |
|---|---|
| Cold render (Edge-launch) | ~1.2–11.4s (eerste run 11.4s, warm-OS ~1.2s) |
| Cache-hit | **3.2 ms** |
| Pool | max 2 workers — geen Edge-storm |
| GUI-acceptatie | 4 formules async in <90s-wachtlus, alle 4 correct |

## G. Resterende beperkingen

- **Inline baseline**: tk.Text heeft geen typografische baseline voor
  window-widgets — de PNG zit op de regelbodem;981px-verschil met
  tekst is cosmetisch, niet functioneel.
- **Display-n centrering**: window-widgets kunnen niet horizontaal
  centreren in tk.Text → display-formules links uitgelijnd (Fase-3
  tekst was gecentreerd). Beperkte visuele regressie, gedocumenteerd.
- **Lange formules**: `max_w`-transform schaalt proportioneel
  (nooit afkappen); extreme breedtes worden klein maar leesbaar.
- **Warmte**: eerste render per unieke formule ~1–11s async met
  placeholder — acceptabel, cache dekt herhaling/history.
- Beeld niet visueel beoordeeld in deze sessie; pixel-maten,
  cache- en GUI-gebeurtenissen wel geverifieerd.

## H. Fasebeoordeling

**Fase 4: PASS WITH LIMITATIONS** — echte Edge→MathLive→PNG
pipeline werkt asynchroon in de chat; cache aantoonbaar;
fallback waterdicht; interacties intact; regressies groen.
Beperkingen = Tkinter-inherent (baseline/centrering) + eerste-render
latency. **STOP — wacht op expliciete beoordeling.**

# M6-6 FINAL — INTEGRATION, VISUAL ACCEPTANCE & CLOSURE AUDIT

## A. Gevonden defecten & herstel (binnen scope)

| # | Defect | Ernst | Herstel |
|---|---|---|---|
| 1 | **Witte PNG-achtergrond** op donkere chat (screenshot wit→RGB) | Hoog (visueel) | `_crop_png` → RGBA, wit→transparant via ink-alpha; `RENDER_VERSION` v1→v2 (cache-bust). Verifieerd: Tk rendert PNG-alpha correct (ImageGrab-test op=#123456). |
| 2 | **`ms_math_*` temp-lek** — tmpdir werd nooit opgeruimd | Middel | Deferred `threading.Timer(120s)` cleanup in `_render_png`-finally (dekt alle paden). |
| 3 | **29 rest-Edge-processen** na renders (crashpad/utility-kinderen) | Middel | `_render_png`-finally terminate directe `_udd_lingering_pids(udd)` + bestaande deferred sweep. |
| 4 | **Corrupt cache-bestand** → eeuwige re-render-poging | Laag | `cached_png` verwijdert ongeldig PNG-bestand zodat volgende request herstelt. |
| 5 | **Dubbele renders** van identieke formules in één antwoord | Laag | `_INFLIGHT`-dedup: cache_key → [req_id,…]; één Edge-run lethandigt aan allen. |

Geen architectuurwijzigingen; alle fixes binnen de bestaande Fase-4-pipeline.

## B. End-to-end acceptatie (`tests/_m66_final_acceptance.py`)

Echte MarwanaChat + echte headless Edge + echte cache. **13/13 PASS**:

- 12 formule-widgets (inline ×5, display ×6, unknowncmd ×1) in één
  assistant-bericht;compileer 0s (cache) tot ~16s (koud).
- Alle geldige formules → PhotoImage; `\unknowncmd{zzz}` → eerlijke
  PNG van de bron (geen crash, geen vals succes).
- `mathsrc_N`: 11 unieke bronstrings via `_math_source_at` — elke
  formule eigen mapping, contextmenu-pad intact.
- Cache-hit: identieke latex → direct photo, geen pending.
- Corrupt cache → rejected + opgeruimd; off-mode → Fase-3 tekst-pad;
  markdown-lijst/tabel/code-fence onaangeroerd (`$x$` in code blijft
  literal).
- Resource: render-Edge restanten = **0**; temp dirs >130s = **0**;
  pending drained; poller gestopt na idle.

## C. Visuele acceptatie

Screenshots van de echte chatweergave (1920×1005):
`tests/_m66_visual/fase4_placeholders.png` (readable placeholders)
en `fase4_rendered.png` (na PNG-upgrade; 4998 vs 1483.unique kleuren).

**Eerlijke status:** pixelanalyse bevestigt dat formules als
afbeeldingen aanwezig zijn (3.4× kleurdetail, juiste regio's).
Esthetische beoordeling (scherpte, baseline, witruimte, centrering)
vereist menselijk oog — **NOT VERIFIED door deze agent** (beeld-
lezen niet beschikbaar in deze sessie). De PNG's zijn correct
geproduceerd (RGBA, getranspondeerde wit, dimensies 20–306px breed
afhankelijk van complexiteit) en de Tk-integratie is_pix-verifieerd
(alpha-blending op donkere achtergrond objectief bevestigd).
Gebruiker kan `tests/_m66_visual/` openen voor definitieve
visuele acceptatie.

## D. Prestaties & resourcebeheer (gemeten)

| Scenario | Meting |
|---|---|
| Cold render (warm OS) | ~1.2s; eerste EVER run 11.4s |
| Cache-hit | 3.2 ms |
| Batch 12 formules | ~16s async (placeholder dekt) |
| In-flight dedup | identieke latex = 1 Edge-run |
| RSSDelta (8 renders) | +13 MB |
| Pool | max 2 workers — geen Edge-storm |
| Render-Edge restanten | 0 na cleanup-fix |
| Cache | LRU 300 PNG's, ~0.0 MB gemeten (kleine PNG's) |

## E. Bekende beperkingen (beoordeling)

| Beperking | Oordeel |
|---|---|
| Geen typografische baseline (PNG op regelbodem) | **Acceptabel** — cosmetisch, geen functieverlies; baseline-engine isarchitectuurwijziging (buiten scope). |
| Display-formules links i.p.v. gecentreerd | **Acceptabel met kanttekening** —consistent met assistant-body links-uitlijn; gecentreerde window-widgets zijn in tk.Text niet mogelijk zonder refactor. |
| Eerste render 1–11s async | **Acceptabel** — placeholder is direct leesbaar; cache + dedup dekken herhaling; pool begrensd. |
| Visuele esthetiek | **NOT VERIFIED** — objectief correct, menselijk oog ontbreekt. |

## F. Regressie

| Suite | Resultaat |
|---|---|
| `run_ai_tests.py --all` | **46/46 PASS** |
| `test_m66_math_input.py` | 21/21 PASS |
| `test_m66_fase3.py` | 17/17 PASS |
| `test_m66_fase4.py` | 22 PASS + 1 skip (live opt-in) |
| `_m66_gui_fase3.py` | 7/7 PASS (eerder) |
| `_m66_gui_fase4.py` | 9/9 PASS (eerder) |
| `_m66_final_acceptance.py` | **13/13 PASS** |

G3/G4/G4.7/Quality Engine/verifiers onaangeroerd — geen wijzigingen
buiten `core/math_render.py`, `ui/chat_formatting.py`,
`apps/marwana_chat*.py`, tests en docs.

## G. Eindbeoordeling

**M6-6: PASS WITH LIMITATIONS** — de vier fasen vormen één
samenhangende workflow: MathLive-invoer → composer → streaming →
async HQ-PNG-rendering met cache en waterdichte fallback → per-
formule interactie. Vijf concrete defecten gevonden én hersteld
(transparentie, temp-lek, Edge-restanten, corrupt cache, dedup).
Enige open punt: **menselijke visuele acceptatie** van de
screenshots in `tests/_m66_visual/` — objectief bewijs is compleet,
esthetisch oordeel vereist de gebruiker.

**M6-6 AFGEROND.** Geen commits, geen nieuwe fase — wacht op
beoordeling.

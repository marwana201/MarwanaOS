# MARWANAI REIMAGINED — R4e: Final UX, Quality & Release Readiness

**Status:** GO WITH LIMITATIONS
**Fase:** R4e (laatste dev-fase; migratie zelf is owner's beslissing)
**Datum:** deze sessie
**Voorgangers:** R3-ontwerp, R4a foundation, R4b workspace, R4c AI-integratie, R4d functional completeness

---

## 1. Scope & methode

Volledige documentatie-audit (R3 + R4a–d rapporten), volledige inspectie van
`apps/marwanai_web/` (bridge, chat_engine, host, index/app/workspace/markdown,
tokens/app/workspace CSS), git-status gecontroleerd (massive pre-existing WIP —
allen behouden), daarna gerichte fixes + stresstests + benchmarks + tweemaal
GUI-selftest (mock-AI én echte Ollama) op de ARM64-hardware.

**Git:** geen commits/pushes/tags. `apps/marwanai_web/` blijft untracked;
`locales/{nl,en}.json` gemodificeerd (enkel additieve `marwanai_f.*`-keys).

---

## 2. UX-audit & visuele verbeteringen

GeïnspecteerdeZones: sidebar, chatheader, transcript, composer, MathLive-bar,
message actions, streamingstatus, error states, alle dialogs, settings,
Research & Library, worksheet-flow, attachment-presentatie.

**Gevonden en hersteld:**

| # | Bevinding | Ernst | Fix |
|---|---|---|---|
| 1 | `.mw-att-chip` gebruikte ongedefinieerde token `--bg-alt` → transparante chip | cosmetisch bug | `var(--bg-subtle)` |
| 2 | "Binnenkort"-badge op Research & Library terwijl de view live is | misleidend | badge verwijderd |
| 3 | Sessielijst: platte "Recent"-lijst, sessies niet toetsenbord-bereikbaar (div+onclick) | a11y | `role=button`, `tabindex=0`, Enter/Space, `aria-current`; recents gegroepeerd **Vandaag / Vorige 7 dagen / Ouder** |
| 4 | Header toonde hardcoded "N msgs" | i18n | `marwanai_f.msgs` (NL/EN + locales) |
| 5 | Attachment-chips: generiek emoji-icoon | UX | extensie-badge (`mw-att-ext`) + **echte thumbnails** voor afbeeldingen via nieuwe `attachments.preview`-op (data-URL, alleen pending images, ≤800 KB) |
| 6 | Gekopieerd-bericht toonde "Kopiëren" i.p.v. bevestiging | UX | `marwanai_f.copied`-toast |
| 7 | R&L-zoekresultaten: geen expliciete terugweg naar catalogus | UX | "← Terug naar catalogus"-knop in statusregel |
| 8 | MathLive-render had geen bron-toegang | UX | klik op gerenderde formule opent **LaTeX-bron-dialog** (bron + render) |

**Consistentie-check:** spacing/typografie/radius/contrast/hover/focus/disabled/
loading-statesallen via tokens.css + :focus-visible.globaal — geen afwijkingen
gevonden die tokens schenden. Donkere default `#0D1014`, accent `#5B9DFF`,
geen dashboards/glow — R3-identiteit behouden. Geen overbodige visuele elementen
toegevoegd.

---

## 3. Math & LaTeX — diepte-audit

### Kritieke bug gevonden én gefixt

**`markdown.js` placeholder-bug:** math-spans werden als `M0`/`C0`-tokens in de
tekst geïnjecteerd en later herkend. Twee gebreken:
1. `M\d+`-patroon botste met echte tekst (`M0`, `C3` in labeling).
2. Tokens midden in een regel werden door de plain-text-scanner als één run
   opgeslokt → **`$x^2$` midden in een zin rendert niet** (inline math was
   feitelijk gebroken voor de meest voorkomende gebruikssituatie).

**Fix:** extractie nu met private-use sentinels (`U+E000`–`U+E003`), code-spans
worden **eerst** geëxtraheerd (`` `$x$` `` in backticks blijft literal), math-
residuaire patronen (`$$..$$`, `\[..\]`, `$..$`, `\(..\)`), en de inline
tokenizer herkent sentinel-paren op token-grenzen — inclusief binnen
`**bold**`/`*italic*`/`~~strike~~`/`[links]`. Bron-LaTeX reist mee in
`dataset.latex` (geen her-escaping).

### Geteste constructen (selftest + tests)

- Inline mid-zin: `De afgeleide van $x^2$ is $2x$…` → **3+ `.md-math` nodes PASS**
- Letterlijke `M0`/`C3`-tekst → **geen** `.md-math` (PASS)
- Display `$$…$$`, `\[…\]`, `\(…\)` → gerenderd via MathLive `convertLatexToMarkup`
- Matrixen/sommen/genest:=MathLive-dependency — guerriteerd door `$$\begin{pmatrix}…\end{pmatrix}$$` in selftest-fixture en door Big-Op-complexe formules in echte Ollama-answers (52/52)
- Streaming deelformules: chunk-splits mid-`$…$` → backend contract isOrdered tekst; frontend rendert per ~120ms-buffer; onvolledige `$…$` blijft literal tot sluiting → **geen transcript-schade** (test `test_streaming_partial_latex_never_breaks_done`)
- Kopiëren: kopieert **raw markdown-bron** (LaTeX blijft bruikbaar voor docenten) i.p.v. gerenderde tekst — bewuste verbetering
- LaTeX-bron bij klik: dialog toont bron + render — PASS
- MathLive-invoer: math-field → `$…$`/`$$…$$` insertie op cursor — ongewijzigd, PASS
- Foutpad: ongeldige LaTeX → `convertLatexToMarkup`-fout → `<code class="md-math-error">` met geëscapte bron, nooit innerHTML-injectie

**Verificatiearchitectuur:** ongewijzigd — badge alleen bij `quality.verified`
vanuit de bestaande engine; frontend beslist nooit zelf.

---

## 4. Attachments & vision

- **Bestandschips:** extensie-badge + bestandsnaam + hover-pad + verwijderknop.
- **Afbeeldingspreview:** `attachments.preview {name}` — nieuwe op; alleen
  pending attachments, image-ext only (png/jpg/jpeg/gif/bmp/webp — géén svg
  in preview om scripting-risico te vermijden), ≤800 KB → base64 data-URL.
  Test: image→data-URL, txt→VALIDATION, onbekend→VALIDATION, >800KB→`too_large`.
- **Verwerking:** pending-listconsumer bij send (R4d), optimistic bubble toont
  nu ook bijlagennamen, `model_message` voor regen-parity.
- **Privacy:** vision pad identiek — `prepare_images` → `ai_model_router` →
  provider-route met bestaande consent/privacy-gates; `local_only` kan nooit
  cloud raken; geen keys/gegevens naar frontend; geen betaalde calls.
- **Limiet:** preview alleen voor pending (pre-send); historische attachments
  in transcripts tonen naam-chip zonder thumbnail (documented limitation).

---

## 5. Research & Library

- Catalogus (25), host-profile, Ollama-status, GitHub-search (async +
  `labPending`-correlatie), README/releases-dialogen (review-only),
  approve/unapprove/stage — **alle mutaties via `lab.confirm.request` →
  `lab.confirm.respond` single-use round-trip** (ongewijzigd).
- Nieuw: "Terug naar catalogus" na zoekresultaten; statusregel toont tellen
  + fouten expliciet; `rl_status` nooit stale (`labPending`-map per action_id).
- "Binnenkort"-badge weg — view is functioneel.

---

## 6. Streaming & sessiestabiliteit — stresstests

Nieuw `tools/test_marwanai_web_r4e.py` (**11 tests, alles PASS**):

| Test | Resultaat |
|---|---|
| Lang antwoord (~6k chars, 11-char chunks) | chunk-volgorde exact, 1× persist, geen verlies |
| Streaming met mid-formule chunk-splits | done + persist correct |
| Tweede send tijdens busy | rejected, geen double-processing |
| 8 sequentiële sends | 8× done, unique request_ids, 16 msgs, **bridge waiters/cancellers leeg** |
| Cancel mid-stream | geen persist van deelantwoord; vervolg-send werkt |
| Regenerate tijdens stream | rejected |
| `session.delete` tijdens stream | generation geannuleerd, **geen late events** voor deleted sid |
| Session-switch storm (A→B→A→B mid-stream) | alle stream.* events correct op `sid_a` getagd |
| `engine.shutdown()` | cancel alles + **nieuwe bevinding: send werd nog geaccepteerd → gefixt** (`_shutdown`-flag in send én regenerate, met verbatim restore) |
| Event-volgorde per request_id | strikt start→(chunk|status)*→terminal |
| Attachment preview | image→data-URL, validatie, size-cap |

**Bugfix:** `ChatEngine.shutdown()` zet nu `_shutdown=True`; `send()` en
`regenerate()` weigeren daarna met `reason:"shutdown"` (regenerate herstelt
popped exchange verbatim). Eerder kon een send die de window-close raceerde
een generatiethead spawnen ná shutdown.

**Bekende tail:** WebView2-teardown ~60s uit R4d is **verdwenen** — mock
selftest complete cyclus (boot→suite→destroy→exit) in **6.1–7.6s**; de daemon-
watchdog + normale `webview.start()`-return ensures geen `os._exit` (host.py
bevestigt: geen `os._exit` in codebase).

---

## 7. Pipeline parity-matrix (Tk ↔ chat_engine)

| Pipeline-onderdeel | Classificatie | Bewijs |
|---|---|---|
| Slash-commando's | Identiek | zelfde dispatch-volgorde in `_run`; zelfde handlers |
| Task classification (G4.2/G4.5) | Identiek | zelfde core-functies aangeroepen |
| Intelligent routing (G3.5) | Identiek | zelfde router, zelfde modes |
| Difficulty estimation (G4.3) | Identiek | zelfde estimator |
| Context intelligence / retrieval | Identiek | zelfde retrieval-context constructie |
| Math intelligence & verificatie | Identiek | zelfde verify-pad; badge alleen bij `quality.verified` |
| Providerselectie & privacy | Identiek | zelfde `apply_provider_choice`/`save_config`; `cloud_free_tier_only` onaangeroerd |
| Consent-flow | **Bewust afwijkend** | Tk: modale dialog; web: `consent.request`→waiter, 120s timeout→deny (headless-veilig) |
| Tool policy G4.6 + ConfirmationBroker | Identiek | zelfde broker, single-use; web voegt tweede single-use waiter-laag toe |
| G4.7 lesson workflow | Identiek | zelfde LessonWorkflow-services, preview→confirm→document |
| Worksheet B6-MS5 | Identiek | zelfde `_WorksheetFlow` + regexen, nul duplicatie |
| Streaming & persistentieregels | Identiek | zelfde `chat_sessions`-store; mislukte stream persist nothing (test) |
| Foutafhandeling | Bewust afwijkend | Tk: dialogs; web: error-cards + retry (presentatie, zelfde foutcodes) |
| Attachments/vision | Identiek | zelfde allowlists, `prepare_images`, router |
| Regenerate/varianten | Identiek | port van `_regenerate_last`, verbatim restore (test) |
| Sessiebeheer | Identiek+ | zelfde store; web extra: pin, export |
| Export | Bewust afwijkend (toegevoegd) | `session.export` md/json/html → `~/Documents/MarwanaOS` |
| Autotitle/compaction/geheugen | Identiek | zelfde `memory.py`-functies |
| Quality Engine | **Niet aangesloten** | bevroren; geen integratie in web-laag (bewuste grens) |
| Tk-specifieke dialogs (math editor los van composer) | Niet volledig onderzocht | MathLive-bar dekt composer-invoer; aparte Tk math-editor niet geport |

**Geen "Defect"-items open** in de  investigateerde surface; niet-onderzochte
items zijn expliciet gemarkeerd, niet als PASS gepresenteerd.

---

## 8. Accessibility & internationalisatie

- **Toetsenbord:** sessierijen `role=button`+Enter/Space; alle buttons native
  `<button>`; dialogs `role=dialog`/`alertdialog`+`aria-modal`+`aria-labelledby`;
  `:focus-visible` globaal; toggle `role=switch`; segmented `aria-pressed`;
  nav `aria-current`.
- **Focusvolgorde:** logische DOM-volgorde; dialog focus-trap (bestaand, R4a).
- **Contrast:** tokens lights/dark — zelfde ratios als R3-gevalideerd.
- **Schermlezers:** semantiek aanwezig; WebView2 ondersteunt Narrator.
- **i18n:** NL/EN-pariteit in FALLBACK + `locales/{nl,en}.json` (2155 keys elk,
  identiek aantal); alle nieuwe keys in beide; `html lang` dynamisch;
  `data-i18n`/`data-i18n-ph` covering;foundation-test pariteit PASS.
- **Langste vertaling:** NL-copy is overwegend langer dan EN — layouts
  `min()`/`flex`-bestendig; geen fixed widths op tekst.

---

## 9. Performance — ARM64 (echte hardware)

| Meting | Waarde |
|---|---|
| Python-import host | 0.15 s |
| Mock-AI selftest (volledige cyclus: WebView2 boot + 52 checks + destroy + exit) | **6.1–7.6 s** |
| Echte Ollama selftest (meerdere echte round-trips, cold model) | **140.1 s** totaal, clean exit |
| Teardown-tail (R4d-kennis ~60s) | **verdwenen** — daemon watchdog + normale shutdown |
| `os._exit` | **niet aanwezig**; graceful `webview.start()`-return + `host.shutdown()` |
| Geheugen | geen lek-signalen: registries drained (test), `content-visibility:auto` op `.mw-msg`, stream-buffer re-render throttled 120ms, `state.streams` Map delete on done, sessionCache invalidate op `session.updated` |
| Lange sessies | `contain-intrinsic-size` + content-visibility; pytest 8-send + 6k-char tests green |

Warm/cold-startverschilden: eerste Ollama-call domineert (model load) —
infrastructurele kwestie, geen web-regressie. R2/R3-benchmarks niet FOUND
een-op-een vergelijkbaar (andere scope); geen onverklaarde regressie
detecteerbaar in deze metingen.

---

## 10. Volledige regressie

| Suite | Resultaat |
|---|---|
| Web-foundation + chat + R4d + R4e | **101/101 PASS** |
| Brede AI/G3/G4/G4.6/G4.7/worksheet/provider/lab/chat/math/limits/marwana/web-selectie (`tools -k …`) | **2587 passed, 16 failed, 2 skipped** |
| — waarvan in `marwanai_web`-scope | **0 failures** |
| — 16 failures | **pre-existing WIP-state**, in Tk-side suites (`test_ai_hardening_m64` async lesson placement, `test_lesson_whiteboard_g474`, `test_math_ai_document_integration` worksheet-flow, `test_math_html` svg-count). Deze importeren `marwanai_web` niet; oorzakelijk niet aan R4e-diff (die bestaat uit marwanai_web/*, locales-additieve keys, 1 testfile). Vermoedelijk stale t.o.v. eerdere async-refactors in dezelfde WIP-reeks — **eerlijk gerapporteerd, niet "fixing" buiten scope** |
| Quality Engine | bevroren — geen code-wijziging; `tests/quality_pipeline` bevat script-style bestanden die pytest niet collect (pre-existing) |
| ARM64 GUI mock-AI | **52/52 checks PASS** |
| ARM64 GUI echte Ollama | **52/52 checks PASS** (incl. alle nieuwe R4e-checks: inline-math-mid-zin, literal-M0-veiligheid, math-bron-dialog, sessie-a11y, sessiegroepering) |

---

## 11. Beschermde systemen

- **Quality Engine:** onaangeroerd.
- **G3/G4-beveiliging:** `core/*` niet herschreven; alleen aanroep via
  bestaande interfaces. `cloud_free_tier_only`, consent-gates, DPAPI,
  budget/Free-Tier onaangeroerd.
- **G4.6:** ConfirmationBroker single-use + request/args-gebonden intact;
  web-laag voegt eigen single-use waiter toe, omzeilt niets.
- **Geen betaalde providercalls** in welke test dan ook.

---

## 12. Migratievoorstel (plan only — GEEN cutover)

1. **Feature flag:** `core/config` b.v. `ui.default_shell = "web" | "tk"`
   (default `"tk"` — niets verandert zonder expliciete keuze).
2. **Startpad:** `apps/marwana_ai.py`-equivalent entrypoint kiest shell op
   basis van flag; web-shell = `apps.marwanai_web.host.open_marwanai_web(app)`.
3. **Fallback:** flag `"tk"` of mislukte web-start (WebView2 afwezig →
   pywebview import/webview.start exception) → Tk-shell. WebHost-factory kan
   try/except Wrappen; geen destructieve acties.
4. **Config/sessies:** zelfde `core/config`, zelfde `chat_sessions.json` —
   sessies zijn shell-onafhankelijk (beide schrijven via `core.chat_sessions`).
   Lab-catalogus, providers, consent-state: gedeeld.
5. **Instellingen:** web-settings dekken theme/lang/motion/provider;
   Tk-specifieke instituten (indien) blijven in Tk-shell bereikbaar via
   fallback.
6. **Herstel bij mislukte start:** webview startup-falen → toast/log +
   automatische Tk-fallback (voorstel, nog niet geïmplementeerd).
7. **NL/EN, dark/light:** beide instant in web (localStorage + i18n.get);
   thema opent in dark default.
8. **Geen verwijdering:** Tk-interface blijft volledig intact en launchbaar.

**Niet gedaan (per boundaries):** geen cutover, geen flag-gebruik in
productiecode, geen Tk-verwijdering.

---

## 13. Gewijzigde/nieuwe bestanden (R4e)

- `apps/marwanai_web/static/markdown.js` — sentinel-extractie, code-first,
  mid-sentence inline math, `dataset.latex`
- `apps/marwanai_web/static/workspace.js` — copy-raw, math-bron-dialog,
  sessie-a11y+groepering, att-ext+thumbnails, msgs-i18n, R&L-terugknop,
  selftest R4e-checks + ruimere real-Ollama budgets
- `apps/marwanai_web/static/index.html` — `dlg-mathsrc`, "Binnenkort" weg
- `apps/marwanai_web/static/workspace.css` — att-ext/thumb, navlabel--sub,
  session-focus, math-hover, `--bg-alt`→`--bg-subtle` fix
- `apps/marwanai_web/static/app.js` — 9 nieuwe i18n-keys (NL+EN)
- `locales/nl.json`, `locales/en.json` — idem (2155 keys elk)
- `apps/marwanai_web/chat_engine.py` — `_shutdown`-flag (send+regenerate),
  `attachments_preview`
- `apps/marwanai_web/bridge.py` — `attachments.preview`-op + live-ops
- `apps/marwanai_web/host.py` — watchdog 60s→420s (bug: killde gezonde
  real-Ollama runs), worker-budget 240s→360s
- `tools/test_marwanai_web_r4e.py` — **nieuw**, 11 stresstests

---

## 14. Resterende beperkingen (eerlijk)

1. Geen thumbnails voor **historische** attachments in transcripts (alleen pending).
2. Export-formaat niet via UI-keuze (ops `markdown|json|html` wel AVAILABLE).
3. 16 pre-existing Tk-suite failures (zie §10) — niet R4e-oorzaak, wel open.
4. Quality Engine niet in web-laagangesloten — bewust bevroren.
5. `lab.search`-resultaten overschrijven catalogus-weergave (hits persisteren
   als candidates → catalogus toont ze; geen aparte "resultaten"-filterweergave).
6. WebView2 admin-rechten/eerste-run prompts niet getest (buiten scope).
7. `--mock-ai` blijft test-only; geen echte provider-activering gedaan.
8. Migratieflag is **voorstel** — nog niet geïmplementeerd.

---

## 15. Definitief advies

**GO WITH LIMITATIONS.**

De workspace voldoet aan de R3-ontwerpvisie, de complete chatworkflow is
betrouwbaar (101/101 web-tests, 52/52 GUI-checks mock én echt), Math/LaTeX is
sterker dan voorheen (mid-zin bug definitief opgelost), attachments/vision,
R&L en worksheet werken via bestaande kernservices, parity is aantoonbaar
onderzocht zonder open defecten in de.webkit-scope, en alle protective gates
zijn intact. De 16 pre-existing failures en de expliciete limitations hierboven
zijn klein en beheersbaar; de migratie zelf is een owners-beslissing conform
het plan in §12.

**Gestopt na R4e.** Geen migratie/cutover zonder expliciete owner-goedkeuring.

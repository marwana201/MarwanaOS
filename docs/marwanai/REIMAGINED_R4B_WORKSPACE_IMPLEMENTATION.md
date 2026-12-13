# MarwanAI Reimagined — R4b: Workspace & Core Interface Implementation

**Status:** geïmplementeerd en getest
**Basis:** R3-ontwerp, R4a-foundation
**Oordeel:** **GO WITH LIMITATIONS** — workspace functioneert volledig read-only op echte ARM64-hardware; `chat.send` en mutaties blijven bewust gated tot R4c. Limitaties in §10.

---

## 1. Wat is er gebouwd

De R4a-componentgalerij is vervangen door een echte workspace op dezelfde foundation. De app opent nu als één samenhangende werkomgeving: sidebar-navigatie, chat-header, transcript, composer met MathLive, instellingen en een read-only Research & Library-view.

### Gewijzigde / nieuwe bestanden

| Bestand | Aard |
|---|---|
| `apps/marwanai_web/static/index.html` | **hersneden** — gallery-shell → workspace-shell (sidebar, chat view, library view, 2 dialogs) |
| `apps/marwanai_web/static/workspace.js` | **nieuw** (~680 regels) — app-logica: navigatie, sessies, transcript, composer, math-input, settings, library, selftest |
| `apps/marwanai_web/static/workspace.css` | **nieuw** (~200 regels) — layout, transcript/markdown, composer, settings, library, responsive |
| `apps/marwanai_web/static/markdown.js` | **nieuw** (~240 regels) — veilige Markdown+LaTeX renderer (DOM-only, MathLive markup als enige innerHTML-pad) |
| `apps/marwanai_web/static/app.js` | gewijzigd — exports (`t`, `getTheme`, `setTheme`, `applyI18n`, `getLang`, `setLang`), ~60 nieuwe `marwanai_f.*`-fallbacks, gallery-boot afgeschermd achter `#gallery` |
| `apps/marwanai_web/static/app.css` | ongewijzigd (componentbibliotheek hergebruikt) |
| `apps/marwanai_web/bridge.py` | +4 read-only ops: `session.get`, `lab.catalog`, `lab.host_profile`, `lab.ollama_status`; rol-filter in `session.get` |
| `apps/marwanai_web/host.py` | +3 static types; **shutdown-fix** (§7) |
| `tools/test_marwanai_web_foundation.py` | 33 → **44 tests** (+11 R4b) |
| `locales/nl.json`, `locales/en.json` | +61 keys per taal (2041 totaal, parity) |

`core/*`, bestaande Tkinter-UI, providerconfiguratie: **onaangeroerd**. Feature flag ongewijzigd (`marwanai_ui_engine: "web"`).

## 2. Workspace-architectuur

```
sidebar (248px)                main
├ brand + Nieuw gesprek        ├ chat header (titel, sub, provider-pill)
├ zoeken (server-side query)   ├ transcript (scroll, content-visibility)
├ nav: Chat | Research&Lib     ├ composer (mathbar, textarea, send/cancel)
├ Vastgemaakt / Recent         └ footer: hint + R4b badge
└ foot: Instellingen, thema, taal
```

- **Navigatie:** `data-view` switching chat ⇄ library; aria-current correct.
- **Sessies:** echte data via `session.list` (read-only); zoeken filtert via bridge-query; vastgemaakt/groep-scheiding; context menu (rechtermuisknop + ⋯) met rename/pin/export/delete — **allemaal gated**: de echte contract-op wordt aangeroepen en het eerlijke `OP_NOT_AVAILABLE`-resultaat als toast getoond.
- **Nieuw gesprek:** ephemeral draft-state (badge "Concept") — er wordt niets gepersisteerd; dat is ehrlich， `session.create` nog gated is.
- **Chat header:** sessietitel + mesajentalen; provider-pill is stil in de header, niet prominent.
- **Settings:** dialog met echte appearance (thema segmented, motion-toggle), language (NL/EN → herlaadt `i18n.get` + re-render), read-only provider-state, about. Alleen UI-voorkeuren; `config.set` bestaat nog niet — theme/motion persisteren in localStorage.
- **Responsive:** sidebar inklapbaar <640px, grid-fallbacks <900px; getest op 1280×800 en 1920×1080-equivalent.

## 3. MathLive-integratie

- `<math-field>` (vendored `mathlive.min.mjs`, offline, `math-virtual-keyboard-policy="manual"`) in de composer-mathbar.
- Segmented control **Inline `$…$` / Display `$$…$$`** → invoegen op cursorpositie in de textarea.
- Toetsenbord: Enter in composer = send, Shift+Enter = newline; math-field heeft eigen MathLive-keyboardinteractie; focus keert na invoegen terug naar textarea.
- NL/EN interface via i18n-keys; fonts via `mathlive-fonts.css` (woff2, lokaal).

## 4. Transcriptfundament

- `markdown.js`: blok-parser (headings, code fences, blockquote, ul/ol, hr, paragrafen) + inline tokenizer (bold/italic/strike/code/link + math).
- **Veiligheid:** alle tekst via `textContent`; links alleen http(s)/mailto; math via `convertLatexToMarkup` (MathLive's eigen trusted markup — enige `innerHTML`-pad); fouten → `<code class="md-math-error">`.
- Math-delimiters: `$…$`, `$$…$$`, `\(…\)`, `\[…\]` — placeholders met `\x00`-sentinels zodat LaTeX niet door markdown-parsing breekt.
- **Streaming-anchor:** `streamAnchor()`-structuur aanwezig (`.mw-stream-anchor` + caret) — R4c driver, geen fake chunks.
- `content-visibility:auto` + `contain-intrinsic-size` op `.mw-msg` (R3-richtlijn); geen virtualisatie (R3-bench: niet nodig).
- Reports: `verified`-badge uit `quality.verified`, attachments-lijst, timestamps.
- Echte sessie-data: auto-open meest recente sessie → `session.get` → transcript met echte markdown+formules.

## 5. Bridge-integratie

Nieuwe read-only ops (allemaal in `_AVAILABLE_OPS`, getest):

| Op | Bron | Mutatie? |
|---|---|---|
| `session.get` | `core.chat_sessions.get_session` | nee — gesanitizeerd (role allowlist, content ≤200k, quality gefilterd) |
| `lab.catalog` | `core.ai_lab.catalog` | nee — lokale JSON |
| `lab.host_profile` | `core.ai_lab.host_profile` | nee — RAM/storage/arch |
| `lab.ollama_status` | `core.ai_lab.ollama_status` | nee — localhost GET /api/tags |

Onveranderd gated: `chat.send`, `session.delete/rename/pin/export`, alle Lab-mutaties (`approve`, `stage`, `search`) → `OP_NOT_AVAILABLE`. UI demonstreert dit eerlijk via toast met error-code.

**Opmerking:** `session.list`/`session.get` lezen het echte `chat_sessions`-archief — de webview toont dezelfde conversaties als de Tk-UI (gezamenlijke waarheid, geen migratie).

## 6. Research & Library — migratie-ontwerp

### Inventaris `apps/marwana_ai.py` (uit `git show HEAD:`, 407 regels, deleted in working tree)

| Component | Regels | Backend (`core.ai_lab`, intact) | Status in R4b |
|---|---|---|---|
| `MarwanaAI` Lab: GitHub-zoek actiebalk | ~40 | `search_github` (persist candidate) | read-only catalog getoond; search gated |
| Catalogus-render + select | ~20 | `catalog()` | **live** via `lab.catalog` |
| README/release-beoordeling | ~20 | `github_readme`, `github_releases` | pending R4c (externe fetch) |
| Approve/intrekken | ~10 | `approve_candidate` | gated — mutatie |
| Download klaarzetten | ~10 | `stage_download` | gated — mutatie |
| Host-profiel (arch/RAM/storage) | ~15 | `host_profile()` | **live** via `lab.host_profile` |
| Ollama-modellen + status | ~20 | `ollama_models`, `ollama_status`, `unload_ollama_model` | status **live**; unload gated |
| Evaluaties/diagnostics | ~10 | `evaluation_results`, `latest_chat_diagnostics` | pending |
| `MarwanaAIChat` (legacy Ollama-chat) | ~250 | `ollama_chat_stream` e.a. | **vervallen** — vervangen door hoofdchat |

**Concreet ontwerp (R4c+):** links candidates-lijst met search (network-gated), detail-paneel met README/releases, approve/stage via ConfirmationBroker-pattern (single-use confirmations), host-profile-kaart, Ollama-status. Alles achter dezelfde bridge-gates als de rest.

## 7. WebView2 lifecycle —Shutdown-oorzaak gevonden en opgelost

**Metingen (echte ARM64, selftest):**

| Run | Resultaten klaar | Procesexit | Shutdown-tail |
|---|---|---|---|
| Voor fix | 4.7s | 61.7s | **57.0s** |
| Na fix | 4.6s | 5.2s | **0.7s** |

**Root cause:** `run_selftest` startte een `threading.Timer(60, …)` watchdog **zonder `daemon=True`** — de interpreter wachtte op deze non-daemon thread tot de 60s verstreken, ook al was `win.destroy()` allang voltrokken. WebView2 zelf sloot netjes (<1s). De "R2-anomalie" was hoogstwaarschijnlijk hetzelfde artefact in de spike-host.

**Fix:** `watchdog.daemon = True` + `watchdog.cancel()` na `webview.start`. Graceful teardown behouden; geen `os._exit` nodig. De interagerende `open_marwanai_web`-path had deze timer nooit — geen wijziging nodig.

## 8. Testresultaten

### Python/contract (`tools/test_marwanai_web_foundation.py`) — **44/44 PASS**

Nieuw in R4b: `session.get`-validatie (id vereist, onbekend → VALIDATION), read-only shape (role-allowlist, quality gefilterd), `session.list` metadata-only, lab-ops read-only + muterende lab-ops gated, workspace-assets bestaan, index is workspace, geen raw-hex in `workspace.css`, i18n-dekking over álle frontend-bestanden (≥60 keys), host serveert assets.

### Regressie — **61/61 PASS**

`test_marwana_chat`, `test_chat_ai`, `test_chat_modular_m62`, `test_chat_formatting` + foundation: geen regressie; feature-flagpad ongewijzigd.

### Echte ARM64-GUI selftest (Galaxy Book4 Edge) — **alle checks PASS, 0 errors**

- Bridge: ping, session.list (50 sessions), session.get, lab.catalog, gates op chat.send/session.delete.
- Workspace: 3 nav-items, **50 sessies gerenderd**, composer + `<math-field>` aanwezig, transcript laadt echte sessie.
- Transcript-pipeline: synthetisch paar → 2 msgs, math_RENDERED + markdown_RENDERED PASS (inline `$\frac{1}{2}$`, display `$$\int$$`, bold/code/list).
- Theme-toggle dark/light tokens PASS; settings-dialog opent; library-view rendert; composer send → gate correct afgevangen; i18n in DOM PASS.
- `__ws_errors`: **leeg** — geen JS-fouten durante volledige run.

### Boot-race verholpen

Eerste selftest toonde `sessions=0`: de boot-aanroep liep vóór `window.pywebview.api`-injectie. Opgelost met `whenBridgeReady()`-poll (8s timeout, eerlijke error-card bij failure) + directe empty-state first paint. Prefetch wordt dan pas gestart als de bridge echt beschikbaar is.

## 9. Performance & geheugen

- Selftest cycle: ~4.6s van processtart tot volledige check-suite (inclusief 50 sessies + transcript + library).
- Geen virtualisatie nodig (R3-bench); `content-visibility:auto` actief.
- Geen-provider calls: alleen read-only bridge-ops; `lab.ollama_status` doet max één localhost GET /api/tags (2s timeout, TTL-cache in `core.ai_lab`).

## 10. Bekende beperkingen

1. **`chat.send` gated** — composer toont tekst maar versturen geeft honest `OP_NOT_AVAILABLE`-toast; draft blijft behouden. Echte chat = R4c.
2. **Session-mutaties gated** — rename/pin/delete/export attempt + honest error; data blijft veilig.
3. **Lab-mutaties gated** — catalog/host/ollama read-only; approve/stage/search als desktop-acties bewaard.
4. **Math-input is composer-side** — transcript-math is render-only (MathLive markup); inline bewerken van bestaande formules komt in R4c+.
5. **Streaming-anchor is structureel** — geen chunks (bewust, geen fake data).
6. **Settings: theme/manguage/motion** in localStorage; `config.set` bestaat niet — nog niet persistente server-side prefs.
7. **Gallery-pagina verwijderd** als hoofdroute; componentcode blijft in `app.js` achter `#gallery`-guard (toekomstige dev/QA-route optioneel).
8. `apps/marwana_ai.py` blijft deleted; legacy `MarwanaAIChat` als vervallen bestempeld (§6).

## 11. Voorstel voor R4c

1. `chat.send` + streaming events (`stream.chunk/done/error`) via bestaande provider-laag, mét ConsentBroker/G3-policies —Blast radius, eerstkleinste end-to-end.
2. Session-mutaties (`create/select/rename/delete/pin`) via `core.chat_sessions` — kleinhout op wat er al is.
3. MathLive bewerken in transcript (`<math-field>` readonly→editable flow).
4. Research & Library volledige workflow (search→readme→approve→stage) met ConfirmationBroker.
5. Settings `config.set` + provider-keuzes (binnen G3-grenzen).
6. Visuele QA-screenshots dark/light @125% DPI.

## 12. Eindoordeel

**GO WITH LIMITATIONS.** De workspace is een complete, visueel samenhangende, alleen-lezen interface met echte sessie-data, MathLive en markdown+math-transcript, volledig getest op de echte ARM64-device (44 contracttests + 61 regressietests + 22 GUI-checks). De 57s-shutdown-blokkade is herleid naar een Python-timer en definitief verholpen (0.7s). Alle mutaties en provider-aanroepen blijven integer gating — geen schijnfunctionaliteit, geen datarisico.

**Stop. R4c wordt niet gestart zonder expliciete goedkeuring.**

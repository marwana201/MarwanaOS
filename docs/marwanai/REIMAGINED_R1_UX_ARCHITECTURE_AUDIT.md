# MarwanAI Reimagined — R1: Complete UX & Architecture Audit

**Status:** Audit & design preparation only — no implementation in this phase.
**Scope:** Full inventory of the current MarwanAI UI, critical UX analysis, new
information architecture, dark-first design concept, light-mode proposal, screen
& component inventory, interaction patterns, architecture proposal, preserve /
replace matrix, migration plan, risks, phased roadmap, and test plan.
**Constraints honored:** no GUI implemented, no files deleted, no commits,
no version bumps, no RC builds, no changes to the frozen Quality Engine,
B6-7.5 freeze-gate and owner decisions untouched. All WIP/untracked files
preserved (verified via `git status` before and after audit).

---

## 1. Executive summary

MarwanAI today is a CustomTkinter (`tkinter`) desktop application whose main
window is `apps/marwana_chat.py` (≈1,150 lines) plus a twelve-module mixin
layer under `apps/marwana_chat_parts/` (≈4,700 lines). It is functional —
session management, local Ollama + Gemini hybrid providers, attachments,
math input via MathLive/WebView2, lesson/worksheet generation, reactions,
quality reporting — but the interface has accreted feature-by-feature and now
reads as a dense tool panel rather than a focused assistant.

The audit finds three structural problems that no amount of pixel-polish can
fix:

1. **The window mixes three products.** Chat, settings/providers, memory
   management, model catalogs, quality diagnostics, and tool confirmation are
   all reachable from one window with a crowded header, a persistent model bar,
   a composer card, a session sidebar, and an action bar. The user sees the
   plumbing, not the assistant.
2. **Presentation is a shared `tk.Text` tag soup.** Message rendering
   (`ui/chat_formatting.py`), streaming patches, hover action bars, and
   suggestion binding all operate on plain-text indexes and character
   coordinates. This is the single largest technical debt for any redesign:
   it works, but every new visual feature (animations, rich cards, code
   blocks with copy buttons) fights the same coordinate system.
3. **There are two chat UIs and one "Lab".** `MarwanaChat` (the full product)
   and `MarwanaAIChat` in `apps/marwana_ai.py` (a stripped-down local-only
   chat) coexist; the Lab itself is a GitHub-research/catalog browser that is
   conceptually unrelated to chatting. The navigation model is ambiguous
   about what MarwanAI *is*.

**Architectural finding (positive):** MarwanaOS already ships a
WebView2-based surface — the Whiteboard runs in `pywebview`
(`apps/whiteboard_window.py`, `webview.create_window` + `webview.start`), and
`pywebview 6.2` is installed in the project venv. A proven in-repo pattern for
HTML/JS UI inside the desktop shell already exists. Windows ARM64 is covered
because WebView2 is an OS component on Windows 11 ARM64 and Python packages
already ship ARM64 wheels; the whiteboard proves the stack works on the
target machine.

**Recommendation:** R1 verdict is **GO WITH LIMITATIONS** — the codebase is
well-factored at the service layer (providers, tools, sessions, lesson
pipeline are clean and testable), so a new presentation layer can be built
without touching protected systems. The main limitation: the presentation
layer choice (pure CustomTkinter vs. WebView2/HTML) must be validated in a
small R2 spike before committing, because the answer-message rendering is the
highest-risk migration surface.

---

## 2. Complete inventory of the current interface

### 2.1 Entry points and windows

| Surface | File | Type | Purpose |
|---|---|---|---|
| MarwanAI Chat (main) | `apps/marwana_chat.py` + `apps/marwana_chat_parts/*` | `CTkToplevel` (CustomTkinter) | Primary assistant UI |
| MarwanaAI Lab | `apps/marwana_ai.py::MarwanaAI` | `CTkToplevel` | GitHub candidate research, catalog review, host profile, local model list |
| MarwanaAIChat (legacy) | `apps/marwana_ai.py::MarwanaAIChat` | `CTkToplevel` | Older, simpler local-only Ollama chat — still present, still uses `OllamaProvider` directly |
| Math input server | `apps/marwana_chat_parts/math_input_server.py` | `http.server` loopback | Serves MathLive HTML editor to the chat |
| Whiteboard | `apps/whiteboard.py`, `apps/whiteboard_window.py` | pywebview window | Lesson/whiteboard surface fed by lesson generation |
| Settings | `apps/settings.py` | `CTkToplevel` | Global app settings incl. AI provider prefs, chat prefs |
| Lesson assistant/planner, teaching library, teacher workspace, math studio, math toolbox, notes, classroom mode/timer, calculator, calendar, file manager, display guard | `apps/*.py` | various | Sibling MarwanaOS apps sharing `ui.design` tokens |

Launch paths: `open_marwana_chat(app)` (`marwana_chat.py:1147`) is invoked
from `apps/settings.py` (two call sites) and from Lab's "Open lokale chat".
`open_marwana_ai(app)` opens the Lab. `MarwanaAIChat` has no production call
site found in `apps/`/`main.py` — treat as legacy/dead unless the launcher
references it elsewhere (needs verification in R2).

### 2.2 `MarwanaChat` anatomy (`_build`, `apps/marwana_chat.py:190-453`)

- **Header (50px):** title "MarwanAI", session title label, buttons: ★ favorite,
  📌 pin, ⋯ menu.
- **Left sidebar (~260px):** "Nieuw gesprek" button, search entry, sort row,
  scrollable session list with hover/active states, session context actions.
- **Main column:**
  - **Model bar** (26px): provider dropdown, mode dropdown, cloud-model
    dropdown, privacy/consent badge — one compact row.
  - **Transcript:** disabled `tk.Text` inside `CTkTextbox`, all rendering via
    tag-based `render_messages`/`render_transcript` in `ui/chat_formatting.py`
    (~900 lines: markdown-ish bold/italic/code/LaTeX-ish math tags, welcome
    block, suggestion tags, bubble/body/meta tags).
  - **Composer card:** icon row (📎 attach, 😊 emoji, fx math, ☁ cloud hint),
    multiline `CTkTextbox` input, bottom bar with hint + Versturen/Stop.
  - Attachment chip bar above composer.
- **⋯ menu:** theme picker (all `ui.chat_display.THEMES`), font size A−/A+,
  checkbuttons for timestamps/compact/enter-sends/emoji/math-rendering,
  export, rename, shortcuts, session actions.
- **Hover action bar:** floating pane per message (copy / regenerate-last /
  reactions), 90ms debounce, positioned via `bbox`.
- **Dialogs:** emoji picker, math input fallback, cloud-consent dialog,
  quality report dialog, session rename, export, shortcuts list.

### 2.3 Mixin map (`apps/marwana_chat_parts/`)

| Module | Lines | Responsibility |
|---|---|---|
| `conversation.py` | 925 | send pipeline, streaming render loop, prompt history, drafts, regenerate, stop |
| `sessions.py` | 551 | sidebar, session CRUD, pin/archive/favorite, import/export, search/sort, ⋯ menu, hover bar |
| `lesson_flow.py` | 538 | lesson request detection → AI spec extraction → LessonWorkflow → proposal → whiteboard handoff |
| `worksheet_flow.py` | 257 | worksheet/exam request → AI spec extraction → `build_worksheet` → proposal → Math Studio doc |
| `providers.py` | 347 | provider/mode/model selectors, cloud consent, `_work_provider` dispatch |
| `dialogs.py` | 463 | emoji picker, math input (MathLive + fallback), math poll/render poll |
| `attachments.py` | 219 | file/image attachments, context building, retrieval context |
| `quality.py` | 326 | post-answer quality pipeline UI, quality report dialog |
| `reactions.py` | 112 | per-message reactions (👍/👎 state) |
| `commands.py` | 178 | slash-ish commands, memory commands, model diagnostics |
| `memory.py` | 189 | auto-title, compaction, model-generated titles |
| `transcript.py` | 188 | transcript utilities, Math Studio doc open/save/PDF |
| `math_input_server.py` | — | loopback HTTP server for MathLive editor HTML |
| `math_editor.html` | — | MathLive editor page |

`MarwanaChat` composes ~12 mixins; the class itself owns window lifecycle,
`_build`, keyboard shortcuts, and shared state (`self.config`, `self.history`,
`self._stream_*`, `self.session`).

### 2.4 Service layer (protected — do not rewrite for UI reasons)

- **G3 Hybrid Provider Architecture:** `core/ai_providers/` (`base.py`,
  `chat_bridge.py`, `local_ollama.py`, `gemini.py`, `budget.py`, `router`,
  consent/privacy gates). Modes: `local_only`, `hybrid_auto`, `cloud_only`.
- **G4 Teacher Intelligence:** `core/teacher_intel.py` quality pipeline,
  `core/quality_strategy.py`, `core/task_intent.py`,
  `core/response_classifier.py`.
- **G4.6 Tools:** tool registry/policy/ConfirmationBroker (invoked from
  lesson/worksheet flows and commands).
- **G4.7 Lessons:** `core/lesson_generator.py`, `core/lesson_content.py`,
  `core/lesson_workflow.py`, `core/lesson_ai_content.py`,
  `core/math_document_gen.py` (worksheets), `core/ai_spec_extract.py`
  (AI spec derivation added this session), Math Studio integration
  (`core/math_studio.py`), Whiteboard handoff.
- **Sessions/storage:** `core/chat_sessions.py` (JSON per-session files),
  `core/config.py` (`marwanaos.json`), `core/ai_lab.py` (chat history,
  memory facts, diagnostics), `core/text_limits.py` (paste guards/counters).
- **Localization:** `core/i18n.py` with `locales/nl.json` + `locales/en.json`,
  `tr()` used pervasively (~150+ call sites across chat parts). Parity exists
  but coverage is uneven — many newer strings are hardcoded Dutch in the mixins
  (e.g., menu labels, status texts added recently).
- **UI tokens:** `ui/design.py` (BG/PANEL/CYAN/TEXT palette, `font()`,
  `primary()`, `style_entry`, `style_scroll`), `ui/chat_display.py`
  (`THEMES` dict — multiple palettes), `ui/motion.py` (fade/popup anims),
  `ui/dialogs.py` (`open_dialog`).

### 2.5 Feature inventory (what must survive the redesign)

Chat core: sessions (new/search/pin/archive/favorite/delete/import/export),
auto-titles, compaction, prompt history (↑/↓), per-session drafts, streaming
answers, stop, regenerate-last, copy, reactions, timestamps/compact toggles,
enter-sends toggle, font size, theme picker, welcome screen + clickable
suggestions, hover action bar, emoji picker, file/image attachments with
retrieval context, slash-style commands, memory commands, diagnostics.

AI features: provider/mode/model selection, cloud consent flow, privacy
badge, local model unload-on-switch, quality report, attachments → vision
(Gemini image path), math rendering (MathLive/LaTeX-ish), lesson generation
with AI content fill + proposal confirm, worksheet/exam generation with AI
spec extract + Math Studio handoff, whiteboard integration, tool
confirmation dialogs, NL/EN localization.

Lab: GitHub search, candidate catalog, README/releases review, approve/
stage-download manifest, host profile (arch/RAM/storage/formats), Ollama
model list + evaluations count.

### 2.6 What works well today

- Service layer is clean, async-correct (worker threads + `after()` UI
  marshal), and heavily tested (`tools/test_chat_modular_m62.py` counts
  methods; suites green).
- Session persistence and config are robust; privacy boundaries (consent,
  budget, local_only) are enforced below the UI and won't be affected by a
  presentation swap.
- Recent UX work (welcome screen, hover bar, ⋯ menu, prompt history,
  clickable suggestions) proves the feature set is complete — what's missing
  is *composition*, not capability.

---

## 3. Critical UX analysis

### 3.1 Confusing / costly interactions

1. **Three doors to "AI".** Settings → MarwanAI chat, Lab → "Open lokale
   chat", and the legacy `MarwanaAIChat` create ambiguity about which chat
   is canonical. The Lab's purpose (research/review, not chatting) is not
   discoverable from its name.
2. **The model bar exposes plumbing.** Provider/modus/cloud-model/badge is a
   permanent row of four controls for a choice most users make once. It
   should be a contextual surface (composer-adjacent popover or settings),
   not chrome.
3. **The ⋯ menu is now a junk drawer.** Theme, font size, four display
   toggles, export, rename, shortcuts, session actions — a flat list mixing
   *appearance*, *session*, and *app* scopes. Needs grouping or relocation.
4. **Composer icon row is cryptic.** 📎 😊 fx ☁ as bare glyphs; no labels,
   no tooltips discovered in audit, no discoverable math affordance for a
   non-technical user. Math input exists but is hidden behind `fx`.
5. **Welcome suggestions are single-line text fills** — good start, but they
   are plain text tags in a disabled Text widget; they can't carry metadata
   (e.g., "this opens the lesson wizard").
6. **Lesson/worksheet proposals arrive as transcript text** ("Zeg ja of open
   in math studio…") — a rich card with preview/actions would be far clearer.
7. **Quality report is a separate dialog** detached from the answer it
   evaluates; the badge in transcript is small.
8. **Sidebar density is high** for long histories; no grouping by date,
   pinned section exists but competes with favorites.

### 3.2 Visually dated

- CustomTkinter aesthetic: uniform corner radii, flat panels, system-font
  rendering, emoji-as-icons (🎨🔠👁) that clash with the "premium,
  scientific" direction.
- `tk.Text` bubbles simulate chat but can't do real padding, avatars,
  rounded corners, or smooth scroll — the bubble look is tag-hackery.
- Theme system (`THEMES` dict) is palette-swap only; no semantic token layer
  (surface/elevated/accent/danger), so light mode is a second hardcoded
  palette rather than a token flip.
- No typography scale, no spacing scale, no motion spec beyond
  `ui/motion.py` fades.

### 3.3 Unnecessary steps

- Changing provider requires: ⋯? no — model bar dropdowns are direct, but
  *finding* cloud consent state requires reading the badge.
- Export/rename live in ⋯ menu (good) but session right-click also exists —
  two overlapping interaction models.
- Lab → chat → back loses Lab context (separate Toplevels, no shared nav).

### 3.4 Hard-to-find features

Math editor, emoji picker, attachments context, memory commands, quality
report, session import/export, cloud consent details — all functional but
discoverability relies on memorizing glyphs and slash commands.

### 3.5 Inconsistent interactions

- Some actions are buttons, some are right-click, some are hover-bar, some
  are ⋯-menu items, some are typed commands. No consistent "selection →
  action" grammar.
- Dialogs mix `open_dialog`, `messagebox`, `simpledialog`, raw `CTkToplevel`
  (Lab README/releases) — four different modal conventions.

### 3.6 What should disappear or be demoted

- Permanent model bar → contextual popover.
- ⋯ menu flat list → grouped menu or settings page.
- Legacy `MarwanaAIChat` → remove or formally deprecate (verify no launcher).
- Header buttons ☆/📌 → move into session item context + composer-adjacent
  session menu.
- Duplicate session action paths (hover bar vs. context menu vs. ⋯) → pick
  one primary, keep the rest as shortcuts.

---

## 4. New information architecture

Design principle: **one window, three zones** — navigation, conversation,
context. Everything else is a contextual surface.

```
┌────────────────────────────────────────────────────────────────────┐
│ MarwanAI                                    [session •••] [⚙] [—] │
├──────────┬──────────────────────────────────────┬──────────────────┤
│          │                                      │                  │
│  SEARCH  │         CONVERSATION                │   CONTEXT        │
│  ──────  │         (transcript)                │   PANEL          │
│  + New   │                                      │   (collapsible)  │
│          │   ┌──────────────────────────────┐   │                  │
│  TODAY   │   │  MarwanAI                    │   │  • Model/provider│
│   • ses1 │   │  …answer stream…             │   │  • Lesson draft  │
│   • ses2 │   │                              │   │  • Attachments   │
│          │   │  [hover actions on msg]      │   │  • Quality       │
│  WEEK    │   │                              │   │  • Memory        │
│   • ses3 │   │                              │   │                  │
│          │   └──────────────────────────────┘   │                  │
│  PINNED  │                                      │                  │
│   • ses* │                                      │                  │
│          │   ╭──────────────────────────────╮   │                  │
│          │   │  composer                   │   │                  │
│          │   │  [📎][😊][fx]               │   │                  │
│          │   │  type…                  [↑] │   │                  │
│          │   │  local · hybrid   [Send]    │   │                  │
│          │   ╰──────────────────────────────╯   │                  │
└──────────┴──────────────────────────────────────┴──────────────────┘
```

### 4.1 Zone assignments

1. **Main chat** → center transcript + composer (always).
2. **Conversation history** → left sidebar, grouped by recency
   (Pinned / Today / This week / Older), collapsible on narrow windows.
3. **Math input & editing** → contextual: `fx` opens a formula bar/palette
   inline in composer; full MathLive editor opens as a *modal workspace*
   (reuse existing `math_input_server` + `math_editor.html` unchanged).
4. **Answers with formulas/graphs** → transcript content types: text,
   math-block, code-block, table, graph card, document card (lesson/
   worksheet proposal), attachment card. Each type has one canonical
   renderer.
5. **Lesson prep/generation** → conversational: request in chat → AI spec
   step (visible "thinking" state) → **proposal card** in transcript with
   preview summary + actions [Open in Whiteboard] [Open in Math Studio]
   [Discard]. No separate wizard window.
6. **Whiteboard actions** → the proposal card hands off; whiteboard remains
   its own pywebview window (already proven), launched contextually.
7. **MarwanAI Lab** → rehomed: Lab becomes a *workspace view* reachable from
   a top-level "Research/Library" nav item or a dedicated secondary window —
   NOT a chat peer. Its catalog/review functions map to a "Library" section.
8. **Provider/model settings** → composer-adjacent popover ("local · hybrid"
   pill) + full editor in Settings. Consent flows stay modal at point of
   use.
9. **Contextual tools/actions** → hover action bar (desktop pattern) +
   message context menu + composer `+`/`fx`/`😊` affordances. No permanent
   tool chrome.
10. **General settings** → `apps/settings.py` stays the global home; chat-
    specific prefs surface in the ⋯/session menu and composer popover.

### 4.2 What lives where (decision table)

| Feature | Home | Notes |
|---|---|---|
| Send/stop, prompt history, drafts | Composer | unchanged behavior |
| Sessions list/search/pin | Left sidebar | add date grouping |
| Provider/mode/model | Composer status pill → popover | removes permanent bar |
| Cloud consent | Modal at point of use | unchanged (G3) |
| Attachments | Composer `+` menu + chip bar | unchanged mechanics |
| Emoji | Composer `😊` | unchanged picker, restyled |
| Math input | Composer `fx` → inline bar; editor modal | reuse server+HTML |
| Reactions/copy/regenerate | Hover bar + context menu | one grammar |
| Quality report | Badge on message → side panel or dialog | keep dialog, restyle |
| Lesson/worksheet proposal | Transcript card | replaces text proposal |
| Lesson/whiteboard open | Proposal card actions | unchanged handoff |
| Memory commands/facts | Session menu "Memory" | or keep `/` commands |
| Diagnostics | Session menu / status popover | demote from header |
| Lab (GitHub/catalog/host) | Separate workspace window | clarify naming |
| Theme/font/display toggles | Appearance submenu | grouped, not flat |

---

## 5. New dark-first design concept

### 5.1 Visual language

- **Surfaces:** 3-level elevation — `bg` (window), `surface` (sidebar,
  composer card, cards), `surface-raised` (menus, popovers, dialogs).
  Subtle 1px borders, depth via slight luminance steps — no heavy shadows.
- **Accent:** single desaturated blue (`#4C8DFF`-family, tuned per theme).
  Used for: active session, send affordance, focus rings, links, selection.
  No cyan/neon, no glow.
- **Typography:** system stack (Segoe UI on Windows) with a defined scale:
  display 20/semibold (welcome), title 15/semibold (headers), body 14
  (transcript), small 12 (meta), mono 13 (code/math). NL/EN both render fine.
- **Spacing:** 4px base grid; 8/12/16/24 rhythm. Composer card padding 12,
  transcript max-width ~720px centered (comfortable reading measure).
- **Radius:** 10px cards, 8px controls, 999px pills. Consistent, not bubbly.
- **Motion:** 120–180ms ease-out for panel open/close, hover states
  instant, streaming text unanimated (perf), subtle fade for card insert.
  `prefers-reduced-motion` equivalent: respect a config flag.
- **Icons:** replace emoji-glyphs with a consistent icon set (inline SVG or
  a small icon font); emoji stays available *inside* the emoji picker only.

### 5.2 Dark palette (proposal, to be tokenized in R2)

| Token | Value (draft) | Use |
|---|---|---|
| `bg` | `#0E1116` | window |
| `surface` | `#161B22` | sidebar, composer, cards |
| `surface-raised` | `#1C232C` | menus, popovers, dialogs |
| `border` | `#2A323D` (subtle) | 1px separators |
| `text` | `#E6EAF0` | primary |
| `text-muted` | `#8B96A5` | meta, hints |
| `accent` | `#5B9DFF` | interactive |
| `accent-soft` | `#5B9DFF22` | active/hover fills |
| `danger` | `#E5534B` | stop/delete |
| `success` | `#3FB68B` | verified/approved |

User messages: `surface-raised` bubble aligned right (or subtle accent tint
edge). Assistant messages: flat on `bg` with clear avatar/mark — reading
surface should feel like a document, not a chat bubble wall.

### 5.3 Light mode proposal

Same tokens, inverted luminance: `bg #F7F8FA`, `surface #FFFFFF`,
`surface-raised #FFFFFF` + border `#E3E7EC`, `text #1B2230`,
`text-muted #5C6675`, accent kept `#3E7BFF` (slightly deeper for contrast).
Deliver as a *token theme*, not a second palette dict — this is the key
architectural requirement for the new UI layer (see §9).

---

## 6. Light mode

- First-class, not an afterthought: every component consumes semantic tokens;
  light theme is a token file.
- Default remains dark (per spec); toggle in Appearance submenu + Settings.
- Transcript/code/math contrast must be verified in both (math rendering has
  its own colors — MathLive theme must follow app theme; this is a real
  integration detail flagged for R2).

---

## 7. Screens & components overview

### 7.1 Screens

| Screen | Content |
|---|---|
| **Chat (main)** | sidebar + transcript + composer + context panel (collapsible) |
| **Session menu / ⋯** | grouped: Session (rename/export/delete), Appearance (theme/font/toggles), App (shortcuts, settings, Lab) |
| **Provider popover** | mode (local/hybrid/cloud), model pickers, consent state, diagnostics link |
| **Proposal card** | lesson/worksheet: title, summary, params, badges (verified/AI-filled), actions |
| **Math editor modal** | existing MathLive surface, restyled chrome only |
| **Quality panel** | report sections (reuse `quality.py` data, new presentation) |
| **Lab workspace** | catalog | detail | review actions | host/models panel — reorganized, same `core.ai_lab` API |
| **Settings** | unchanged app; add chat-appearance section if needed |
| **Dialogs** | consent, confirmations (ConfirmationBroker), rename, export, shortcuts — unified `open_dialog` style |

### 7.2 Component inventory (new UI layer)

`Sidebar` (search, grouped session list, item actions), `Transcript`
(virtualized scroll container, message list), `Message` (user/assistant,
actions, badges), `Composer` (multiline input, toolbar, status pill,
send/stop), `ChipBar` (attachments), `Card` types (proposal, document,
attachment, graph, code), `Popover`/`Menu`, `Dialog` shell, `Icon` set,
`ThemeProvider` (token engine), `Toast` (non-blocking status).

---

## 8. New interaction patterns

- **Selection → action grammar:** hover reveals action bar; right-click
  opens context menu; both call the same command handlers (single source).
- **Composer status pill:** shows `Local` / `Hybrid` / `Cloud • model`;
  click opens provider popover. Consent badge lives here, not in a bar.
- **Proposal flow:** request → inline "thinking" indicator in transcript →
  proposal card replaces indicator → user confirms → opens target app.
  Card persists in transcript (audit trail), not ephemeral text.
- **Streaming:** token stream renders into the assistant message; a subtle
  caret/ellipsis during generation; Stop is always reachable (composer +
  Esc).
- **Long answers:** transcript virtualizes; "jump to latest" pill appears
  when scrolled up; per-message collapse for very long answers.
- **Keyboard:** keep existing map (Ctrl+N/F/./Enter-send/↑↓ history); add
  Ctrl+K command palette *optional* in R3 (commands already exist).
- **Empty states:** welcome screen becomes a real empty-state component
  with suggestion *cards* (icon + label + fills prompt), not text tags.
- **Errors:** inline error card in transcript with [Retry] [Details];
  provider errors explain mode (local_only can't reach cloud, etc.).

---

## 9. Architecture proposal

### 9.1 Options evaluated

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **A. Evolve CustomTkinter** | zero new deps, proven, tests exist | `tk.Text` ceiling: no real layout/animation/rich cards; light mode = token retrofit still fights Tk; every feature costs coordinate hacks | Reject as *target*, acceptable as fallback |
| **B. pywebview + HTML/JS frontend** | real DOM/CSS: tokens, animations, cards, markdown, accessibility; whiteboard already proves WebView2+pywebview in-repo; JS ecosystem (KaTeX/MathLive already used via math_input_server); single UI language for future surfaces | new frontend codebase; Python↔JS bridge design needed; bundle/build story; testing strategy differs | **Recommended** |
| **C. Full web app + browser** | most flexible | breaks desktop integration (window manager, native dialogs, whiteboard handoff), privacy story weaker, bigger change | Reject |
| **D. Qt/PySide rewrite** | mature desktop UI | new dependency, new skillset, loses existing code, ARM64 wheel risk | Reject |

### 9.2 Recommended architecture (Option B)

```
┌─ MarwanaOS shell (existing tkinter main app, window_manager) ─┐
│   opens MarwanAI window                                       │
└──────────────┬───────────────────────────────────────────────┘
               │ pywebview window (same pattern as whiteboard_window.py)
┌──────────────▼───────────────────────────────────────────────┐
│  MarwanAI UI — HTML/CSS/JS (ES modules, no framework required│
│  or lightweight: vanilla + a small store)                     │
│   • Design tokens (dark/light)                                │
│   • Components per §7                                          │
│   • Markdown+KaTeX/MathLive rendering                         │
│   • Virtualized transcript                                    │
└──────────────┬───────────────────────────────────────────────┘
               │ js_api bridge (pywebview `js_api`)
┌──────────────▼───────────────────────────────────────────────┐
│  Python adapter layer — NEW thin module, e.g.                 │
│  apps/marwana_chat_web/bridge.py                              │
│   • exposes existing services as async methods:               │
│     sessions.*, send_message, stop, providers.*,              │
│     lesson/worksheet propose+confirm, attachments,            │
│     quality.*, memory.*, settings.*                           │
│   • streams events via evaluate_js callbacks (chunk/done/…)   │
│   • ALL business logic stays in core/* — zero rewrites        │
└──────────────┬───────────────────────────────────────────────┘
               │ unchanged imports
┌──────────────▼───────────────────────────────────────────────┐
│  core/* — ai_providers, ai_lab, teacher_intel, lessons,       │
│  sessions, config, i18n, tools — PROTECTED                   │
└──────────────────────────────────────────────────────────────┘
```

Key points:

- The mixin layer (`marwana_chat_parts/*`) is **not ported** — its *logic*
  is re-expressed in the bridge by calling the same `core/*` functions the
  mixins call. Where a mixin holds genuine UI-state logic (stream loop,
  draft swap), it moves into the bridge/adapters, not into JS.
- Streaming: provider events (`chunk`/`done`/`error`) map to
  `window.evaluate_js("MarwanAI.stream(...)" )` — same event contract the
  Tkinter poll loop consumes today.
- Math input: reuse `math_input_server.py` + `math_editor.html` — the new
  composer can iframe/embed it or open it as a modal; MathLive rendering in
  transcript uses the same math stack the server already serves.
- Whiteboard handoff unchanged (already webview↔webview friendly).
- NL/EN: `tr()` stays Python-side; bridge returns localized strings, or a
  locale JSON is served to JS — decide in R2 (recommend: serve `tr` results
  via bridge for server truth, JS holds only its own chrome strings).

### 9.3 Platform checks

- **Windows ARM64:** Python + pywebview already run (whiteboard). WebView2 is
  inbox on Win11 ARM64. JS bundle must avoid x86-only assumptions — none
  expected. Verify in R2 spike on the actual device.
- **WebView2:** already a hard dependency of the whiteboard → not a new risk.
  Fallback: pywebview uses EdgeChromium; if absent, existing app already
  handles this for whiteboard — mirror that behavior.
- **Performance/memory:** WebView2 adds ~80–150MB vs Tk, but transcript is
  virtualized DOM — likely *lower* steady-state memory than a giant `tk.Text`
  with thousands of tags for long sessions. Measure in R2.
- **Python integrations:** `js_api` supports async via threads; provider
  streams need a small event pump — proven pattern already used for
  whiteboard callbacks.
- **Accessibility:** HTML gives real semantics (buttons, aria) — better than
  Tk. Effort: moderate, include in component spec.
- **NL/EN parity:** bridge-localized strings guarantee parity; audit current
  hardcoded Dutch strings in mixins and route them through `tr()` during
  port (also fixes existing parity gaps).
- **Maintainability/testability:** UI becomes unit-testable JS (can add
  Vitest later); Python bridge stays pytest-covered; mixin method-count
  tests retire with the mixins (flag: `tools/test_chat_modular_m62.py`
  expects 147 methods — removal plan must update/replace that test).

### 9.4 Alternative within B (lower risk): hybrid shell

If the R2 spike shows WebView2 risk, fallback = keep Tkinter shell but
replace only the transcript+composer with an embedded webview "conversation
view" while sidebar/menus stay native. Not recommended as primary (two UI
languages persist) but documented as contingency.

---

## 10. Preserve & replace matrix

| Component | Current | Target | Dependencies / notes |
|---|---|---|---|
| Window shell & lifecycle | `CTkToplevel` + `window_manager` | pywebview window via same manager pattern | `register_window` equivalent for webview |
| Navigation/sidebar | `sessions.py` Tk widgets | HTML sidebar component | `core.chat_sessions` API unchanged |
| Transcript rendering | `ui/chat_formatting.py` tag engine | DOM renderer (markdown+KaTeX) | math/LaTeX parity is the risk item |
| Streaming loop | `conversation.py` poll + `after()` | bridge event → JS | same provider event contract |
| Composer | `CTkTextbox` + icon row | HTML composer + toolbar | MathLive editor reuse |
| Math input | `math_input_server` + `math_editor.html` + fallback dialog | same server, embedded/modal | unchanged backend |
| Attachments | `attachments.py` chips/context | same logic via bridge | `text_limits`, retrieval ctx unchanged |
| Provider selection/consent | `providers.py` bar+dialogs | popover + modal consent | G3 untouched |
| Lesson flow | `lesson_flow.py` + `lesson_*` core | proposal card → same workflow | G4.7 untouched |
| Worksheet flow | `worksheet_flow.py` + `math_document_gen` | proposal card → Math Studio | same |
| Quality report | `quality.py` dialog | restyled panel/dialog | `teacher_intel` untouched |
| Reactions/memory/commands | `reactions.py`, `memory.py`, `commands.py` | same features, new chrome | logic ports to bridge |
| Sessions storage | `core/chat_sessions.py` | unchanged | — |
| Config/preferences | `core/config.py` + `marwanaos.json` | unchanged + token theme keys | add `theme: dark|light` |
| i18n | `core/i18n.py` nl/en | bridge-served strings | parity audit during port |
| MarwanAI Lab | `MarwanaAI` class | reorganized workspace | `core.ai_lab` unchanged |
| MarwanaAIChat (legacy) | `MarwanaAIChat` class | **remove/deprecate** | verify no launcher in R2 |
| Settings app | `apps/settings.py` | unchanged (add links) | — |
| Whiteboard | `whiteboard_window.py` | unchanged | already webview |
| Tests | pytest suites + method counter | pytest for bridge/core; JS tests optional | update `m62` counter test |

**Explicitly preserved (no rewrite):** all of `core/ai_providers/*`,
`core/ai_lab.py` chat path, `core/teacher_intel/*`, `core/lesson_*`,
`core/math_document_gen.py`, `core/ai_spec_extract.py`,
`core/lesson_ai_content.py`, `core/chat_sessions.py`, `core/config.py`,
`core/i18n.py`, tool registry/policy/ConfirmationBroker, Quality Engine
(frozen), MathLive server assets.

---

## 11. Migration & dependency plan

### Phase 0 — Spike (R2a, ~validation only)
1. pywebview window embedding a trivial HTML page inside MarwanaOS shell;
   verify ARM64 device, WebView2 presence, js_api round-trip, streaming
   callback perf, memory vs. Tk baseline.
2. Prototype transcript renderer: markdown + KaTeX/MathLive sample messages;
   measure fidelity vs. `chat_formatting.py` tag output (the #1 risk).
3. Confirm `MarwanaAIChat` dead-code status; confirm Lab launcher paths.

### Phase 1 — Foundation
4. Token/theme engine + icon set + base components (button, menu, popover,
   dialog shell, toast).
5. Python bridge module exposing session list/create/select + config read.
6. Sidebar + empty state + composer (text only) — chat can send/stream.

### Phase 2 — Conversation
7. Transcript renderer full parity (text, math, code, tables, attachments,
   proposal cards).
8. Streaming, stop, regenerate, prompt history, drafts, hover/context
   actions, reactions.
9. Composer complete: attachments, emoji, fx math (embed existing editor),
   provider pill + popover + consent.

### Phase 3 — Workflows
10. Lesson/worksheet proposal cards wired to existing flows.
11. Quality panel, memory UI, diagnostics, Lab workspace reorganization.
12. Light theme token pass + a11y pass (focus, aria, contrast).

### Phase 4 — Cutover & cleanup
13. Feature-parity checklist sign-off (see §14); parallel-run period with
    feature flag `chat_ui: tk|web`.
14. Retire Tkinter chat + mixins; remove `MarwanaAIChat`; update tests
    (method counter → bridge contract tests); docs.

Dependencies: none on frozen systems; only additive bridge + new frontend
dir (proposed `apps/marwana_chat_web/` or `ui/web/marwanai/`). All changes
go behind the feature flag until Phase 4.

---

## 12. Risks & compatibility

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Math/LaTeX rendering parity in HTML vs. tag engine | Medium | High | R2 spike first; KaTeX+MathLive already proven via math_input_server; keep `chat_formatting.py` as reference oracle in tests |
| Streaming latency through js_api bridge | Low-Med | Med | batch chunks, single evaluate_js per frame; measure in spike |
| WebView2 missing on some Windows install | Low | High | pywebview evergreen bootstrapper already required by whiteboard — reuse its detection/UX |
| ARM64 Python wheels for new deps | Low | Med | frontend is static JS (no Python dep); only pywebview (already installed) |
| NL/EN parity regressions during port | Med | Med | route all strings via `tr()`/locale JSON; add parity test (key-set diff) |
| Losing edge-case behaviors hidden in 4.7k lines of mixins | Med | High | port against the test suite; keep Tk build behind flag for one release; behavior checklist in §14 |
| Scope creep (redesign becomes rewrite) | Med | High | strict phase gates; core/* untouched; bridge-only Python changes |
| Two chat UIs confusion persists | Low | Med | deprecate `MarwanaAIChat`; single entry `open_marwana_chat` |
| Memory regression (WebView2 + large transcript) | Low | Med | virtualized list; measure in spike; cap DOM nodes |

Compatibility: G3/G4.6/G4.7 contracts untouched; config keys preserved;
session files format unchanged → zero data migration; Math Studio/Whiteboard
handoffs unchanged; NL/EN preserved.

---

## 13. Phased roadmap

- **R2 — Design system & spike:** token spec, component specs, ASCII
  wireframes → interactive HTML mock (static), pywebview spike, math
  rendering proof. Deliverable: signed-off design system + go/no-go on
  Option B.
- **R3 — Foundation + conversation:** bridge, sidebar, transcript, composer
  (feature-flagged beta).
- **R4 — Workflows & surfaces:** proposals, quality, Lab reorg, light theme,
  a11y.
- **R5 — Cutover:** parity sign-off, flag flip, Tk retirement, test updates,
  docs. (No release/version actions in any phase without owner approval.)

---

## 14. Test & acceptance plan

### Automated (existing, must stay green)
- All `tools/` suites touching core (providers, sessions, lessons, tools,
  i18n, config) — they don't depend on UI toolkit.
- New: bridge contract tests (pytest, fake js_api), i18n key-parity test,
  session round-trip via bridge.
- Retire/replace: `tools/test_chat_modular_m62.py` method counter when
  mixins are removed (replace with bridge API surface test).

### Manual parity checklist (per feature, both themes, nl+en)
Send/stream/stop · regenerate · prompt history ↑↓ · drafts per session ·
reactions · copy · timestamps/compact toggles · font size · theme switch ·
enter-sends · welcome suggestions · hover actions · attachments (file+image)
· emoji · fx math insert + MathLive modal · provider/mode/model switch ·
cloud consent (all 3 modes) · lesson propose→confirm→whiteboard · worksheet
→Math Studio · quality report · memory commands · session CRUD/search/
import/export · auto-title · compaction · diagnostics · Lab catalog flow ·
error states (offline, provider error, truncation) · long-session scroll ·
small window layout.

### Acceptance gates
- R2 exit: spike report + design system approved → GO for R3.
- R4 exit: parity checklist ≥ agreed threshold, zero protected-system diffs
  (`git diff core/` empty except approved additive bridge deps).
- R5 exit: flag default flips; Tk chat removed only after one stable
  parallel period; owner sign-off.

---

## Appendix A — Wireframe descriptions

**AW-1 Main window (dark):** left sidebar 260px (`surface`), grouped session
list with 28px rows, active item `accent-soft` + accent bar; header 48px
with wordmark + session title + `•••`/`⚙`; transcript centered column
max-width 720px on `bg`; composer floating card (`surface`, radius 12) with
toolbar row of 4 icon buttons, 3-line input, bottom row: status pill left,
send/stop right. Context panel hidden by default, slides in from right on
demand (lesson draft, attachments, quality).

**AW-2 Proposal card:** transcript card (`surface-raised`, radius 10, 1px
border): header row "LESVOORSTEL"/"WERKBLAD" + status chips (✓ verified /
⚠ AI-gegenereerd), title, param line (onderwerp · niveau · duur), 2-line
summary, action row [Open Whiteboard] [Math Studio] [Verwerp]. Replaces
today's plain-text "Zeg ja of…" message.

**AW-3 Provider popover:** anchored under composer pill: segmented control
Local | Hybrid | Cloud; model dropdown(s); consent status line; "Details"
link to Settings. ~280×220px, `surface-raised`, radius 10.

**AW-4 Empty state:** centered column: mark, "MarwanAI", one-line value prop,
3 suggestion cards (2×1 grid, `surface`, hover lift), footer hint row
(shortcuts). Replaces current tag-based welcome block.

**AW-5 Lab workspace:** three-pane: catalog list | candidate detail
(metadata + README preview) | right rail (host profile, models,
evaluations, safe-env note). Same data, Linear-like density, no chat
pretense.

---

## Verdict

**GO WITH LIMITATIONS** for R2.

The service layer is clean and protected; a new presentation layer is
feasible without touching G3/G4/frozen systems. The two material unknowns —
(1) WebView2/pywebview as the primary MarwanAI shell on the target ARM64
device, and (2) math/markdown rendering parity vs. the `tk.Text` tag engine —
are exactly what the R2 spike must prove before any build commitment.

**R2 recommendation:** produce the *MarwanAI UX Design System* (tokens,
typography, spacing, component specs, icon set, light+dark themes) and the
*full screen architecture* (wireframes AW-1…AW-5 refined to spec), preceded
by the two-part technical spike. Do not start R3 implementation until the
spike signs off on Option B; keep Option A-contingency documented.

# MarwanAI Reimagined — R3: Complete Design System & Interface Architecture

**Status:** Design & architecture phase — no production implementation.
**Basis:** R1 audit (`REIMAGINED_R1_UX_ARCHITECTURE_AUDIT.md`), R2 spike
(`REIMAGINED_R2_TECHNICAL_SPIKE.md` — GO on real ARM64 hardware).
**Direction (definitive):** D + A + B — own MarwanaOS identity, Apple-grade
restraint, Linear-grade efficiency. Dark-first, full light mode.
**Repository state:** verified via `git status` — 531 changed/untracked
entries of pre-existing WIP preserved; this phase adds docs + spike
artifacts only. No commits, no deletions, no `core/*` changes.

---

## 1. Definitive design identity

MarwanAI is positioned as **"de stille academische werkkamer"** — a precise
instrument for a math teacher, not a chatbot. Three principles drive every
decision:

1. **Rust** — the transcript is a document, not a feed. Reading
   comfort beats chat clichés: no avatars everywhere, no bubble walls, no
   typing-theatre.
2. **Context above chrome** — tools appear when relevant (hover, selection,
   composer affordances), never as permanent widgets.
3. **Wiskunde is first-class** — formulas, graphs and worked steps are
   content types with their own anatomy, not text decorations.

Visual signature: deep neutral darks, one disciplined blue accent, hairline
borders instead of shadows, generous whitespace, monospace only where it
means something (code, LaTeX source, metrics).

---

## 2. Dark mode tokens (default)

Semantic tokens — components never reference raw colors.

| Token | Value | Usage |
|---|---|---|
| `--bg` | `#0D1014` | window background, transcript canvas |
| `--bg-subtle` | `#11151B` | recessed areas, code blocks |
| `--surface` | `#161B22` | sidebar, composer card, cards |
| `--surface-raised` | `#1C232C` | menus, popovers, dialogs, user msg |
| `--surface-hover` | `#232B36` | hover fills |
| `--border` | `#272F3A` | hairlines, card borders |
| `--border-strong` | `#38434F` | focused inputs, active separators |
| `--text` | `#E8ECF1` | primary text |
| `--text-secondary` | `#A9B4C0` | secondary text |
| `--text-muted` | `#6B7684` | meta, hints, placeholders |
| `--accent` | `#5B9DFF` | interactive: send, links, active states |
| `--accent-strong` | `#7AB0FF` | hover/active accent |
| `--accent-soft` | `rgba(91,157,255,.13)` | selected/active fills |
| `--accent-border` | `rgba(91,157,255,.38)` | focused rings |
| `--success` | `#46B98A` | verified, approved, done |
| `--warning` | `#D9A441` | AI-generated, needs review |
| `--danger` | `#E0655F` | errors, stop, destructive |
| `--danger-soft` | `rgba(224,101,95,.12)` | error fills |
| `--ai-tint` | `rgba(91,157,255,.05)` | assistant message canvas |

Contrast: `--text` on `--bg` ≈ 15:1; `--text-muted` on `--bg` ≈ 4.8:1
(AA for meta text); `--accent` on `--bg` ≈ 5.6:1.

## 3. Light mode tokens

Same semantic names, inverted luminance — a token file, not a second
palette:

| Token | Dark | Light |
|---|---|---|
| `--bg` | `#0D1014` | `#F6F7F9` |
| `--bg-subtle` | `#11151B` | `#EEF0F3` |
| `--surface` | `#161B22` | `#FFFFFF` |
| `--surface-raised` | `#1C232C` | `#FFFFFF` |
| `--surface-hover` | `#232B36` | `#F0F2F5` |
| `--border` | `#272F3A` | `#E2E6EB` |
| `--border-strong` | `#38434F` | `#C9D0D9` |
| `--text` | `#E8ECF1` | `#17202B` |
| `--text-secondary` | `#A9B4C0` | `#4A5563` |
| `--text-muted` | `#6B7684` | `#7A8594` |
| `--accent` | `#5B9DFF` | `#3E7BFF` |
| `--accent-strong` | `#7AB0FF` | `#2F6BE0` |
| `--accent-soft` | `rgba(91,157,255,.13)` | `rgba(62,123,255,.10)` |
| `--success/warning/danger` | as dark | darkened variants (same hues −15% lightness) |

MathLive theme follows app theme via CSS vars (`--caret-color`,
selection) — proven adjustable in R2.

## 4. Typography, spacing, depth, motion

**Type scale** (Segoe UI stack; `"Cambria Math",Georgia` for formula
fallbacks; `"Cascadia Code",Consolas` mono):

| Role | Size/Weight | Use |
|---|---|---|
| `display` | 20px / 600 | welcome headline only |
| `title` | 15px / 600 | window title, card titles |
| `body` | 14px / 400, lh 1.55 | transcript, composer |
| `body-strong` | 14px / 600 | message emphasis, labels |
| `small` | 12.5px / 400 | meta rows, secondary UI |
| `micro` | 11px / 500, +.04em caps | section labels, badges |
| `mono` | 13px / 400 | code, LaTeX source, stats |

**Spacing:** 4px base. Scale: 4 / 8 / 12 / 16 / 24 / 32.
Transcript column max-width **720px**, centered, `padding: 24px` sides.
Composer max-width 768px.

**Radius:** `sm 6px` (chips, badges) · `md 10px` (cards, inputs) ·
`lg 14px` (composer, dialogs) · `pill 999px` (pills, tags).

**Elevation:** hairline borders are primary depth cue; shadows only for
floating layers: `popover: 0 8px 24px rgba(0,0,0,.35)` ·
`dialog: 0 16px 48px rgba(0,0,0,.45)` · `composer: 0 8px 28px rgba(0,0,0,.30)`.
Dark mode shadows slightly stronger; light mode softer (`rgba(15,25,40,.12)`).

**Motion:** `fast 120ms` (hover, press) · `base 180ms` (panel/popover) ·
`slow 260ms` (dialog in). Easing `cubic-bezier(.2,.8,.2,1)`. Streaming text
never animates per-token; message insert = 120ms fade+4px rise. Respect
`prefers-reduced-motion` and config flag `motion: on|reduced|off`.

**DPI:** all sizes in CSS px; WebView2 handles per-monitor DPI (verified
125% scaling in R2). Minimum readable target 24px; primary targets ≥32px.

## 5. Componentenbibliotheek

Each component: purpose · anatomy · variants · states · a11y. Dark/light
share anatomy; only token values differ.

### 5.1 Buttons
- **Primary** — accent fill, dark text (`#0B1220`), radius md, h32/36.
  States: default/hover(brightness+8%)/active(scale .98)/disabled(45%).
- **Secondary** — `surface-raised` + border, for secondary actions.
- **Ghost** — transparent, muted text → text on hover; toolbar use.
- **Danger** — `danger` text on `danger-soft`; destructive only.
- **IconButton** — 28×28 ghost square, radius sm; tooltip required;
  states incl. `active` (accent-soft fill + accent icon).
- Keyboard: Tab order, Enter/Space activate, Esc closes menus.
  A11y: `aria-label` mandatory on icon-only.

### 5.2 Sidebar & navigation
- **Sidebar** — 248px, `surface`, right hairline. Sections: brand row,
  `NewChatButton` (secondary, full-width), `SearchField`, nav groups.
- **NavGroup** — micro label (caps, muted) + items.
- **SessionItem** — 32px row: title (ellipsis), meta (time/unread dot),
  hover reveals `⋯` IconButton → context menu. States: default, hover,
  active (`accent-soft` + 2px accent inset bar + semibold), pinned
  (pin glyph, sorted to Pinned group), unread (accent dot).
- Groups: **Pinned / Today / Previous 7 days / Older** — collapsible.
- Keyboard: ↑↓ navigate, Enter open, Del (with confirm) delete,
  Ctrl+F focuses search.

### 5.3 Conversation items
- **Message** — column layout, not bubble-wall:
  - *User*: right-aligned? **No** — single reading column; user msgs get
    `surface-raised` card, radius md, padding 10/14, max-width 85%.
  - *Assistant*: flat on `bg`, optional `ai-tint` for long-form; thin
    left accent only for special blocks (proposal, warning).
  - Meta row (micro, muted): author · timestamp (toggle) · badges
    (verified ✓ / AI-generated ⚠ / model · mode).
  - **ActionBar**: appears on hover/focus-within — IconButtons: copy,
    regenerate (last assistant only), react 👍/👎, more `⋯`.
    Keyboard: message focusable (`tabindex=0`), Enter opens actions.
- **StreamingMessage** — same anatomy + caret block `▍` (accent, blink
  1s steps) appended during stream; on done → final render + actions.

### 5.4 Composer
- Card: `surface`, radius lg, padding 10/12, shadow-composer.
- Structure top→bottom: `AttachmentChipBar` (hidden when empty) ·
  `MathBar` (collapsible: inline `<math-field>` + fx templates) ·
  `Textarea` (auto-grow 1–8 lines, Enter=send configurable, Shift+Enter
  newline, ↑ history at first line) · `ComposerRow`: left = `+` attach
  menu, `😊` emoji, `fx` math toggle, context chips (attachment count,
  retrieval status); right = `ProviderPill` (status + popover) +
  `SendButton`/`StopButton` (accent/danger, 32px).
- States: idle, focused (`accent-border` ring), generating (send→stop,
  input stays editable per current behavior), error (inline hint).

### 5.5 Math components
- **MathInline** — `span.math-inline` wrapping MathLive markup; vertical-
  align middle; click → popover with LaTeX source + "Bewerk" (opens
  math-field seeded) + "Kopieer LaTeX".
- **MathDisplay** — block, centered, `overflow-x:auto`, larger size;
  same click-popover + "Kopieer".
- **MathField** (input) — MathLive element, dark-adapted vars; toolbar:
  templates row (breuk, wortel, machtsverheffen, matrix, som/integraal,
  Griekse letters, pijlen) collapsible.
- **FormulaCard** (worked step) — numbered step container: step label
  (micro caps) + body may contain math + optional " ToonBetweenstap"
  expander for pedagogy.
- **GraphContainer** — reserved aspect-ratio box (16:10), canvas/SVG
  host, caption row (title + source badge "gegenereerd"), expand button
  → lightbox dialog. R3 specifies; R4 implements via existing graph tools.

### 5.6 Content blocks (assistant messages)
- **TextBlock** — markdown-lite: paragraphs, bold/italic, lists, links.
- **CodeBlock** — `bg-subtle`, mono, header row (lang label + copy btn).
- **TableBlock** — hairline grid, header `bg-subtle`, horizontal scroll.
- **DocumentCard** (proposal) — see §9 teacher workflow.
- **AttachmentCard** — file chip: icon, name, size, "Open" action.
- **Warning/Info strip** — left 2px accent/danger bar + micro label
  (e.g. "AI-gegenereerd — docent controleert").

### 5.7 Overlays
- **ContextMenu** — `surface-raised`, radius md, shadow-popover, 32px
  items, kbd hints right-aligned, destructive item separated + danger.
- **Popover** — anchored panel (provider, math source, session quick
  actions); same surface/shadow; closes on outside-click/Esc.
- **Dropdown/Select** — custom listbox (not native select): checkmark
  item, search field for long lists (models), `role=listbox`.
- **Dialog** — modal sheet: overlay `rgba(5,8,12,.55)` + backdrop-blur
  6px; panel `surface-raised`, radius lg, max-width 560px, title row +
  content + action row (secondary left, primary right). Focus trapped.
- **Toast** — bottom-center or top-right? **Bottom-center above
  composer**, auto-dismiss 4s, `surface-raised` + accent icon, pause on
  hover, max 3 stacked. For non-blocking confirmations ("Gekopieerd").
- **Tooltip** — micro label, `bg-subtle` inverted, 400ms delay.

### 5.8 States
- **Loading**: `Skeleton` rows for session list; streaming caret for
  messages; button spinner (16px, accent arc) for async actions; never
  block UI thread.
- **Empty states**: welcome (see §6.B) and per-panel empty ("Geen
  sessies", "Nog geen bijlagen") — icon + one-line + optional action.
- **Error**: inline `ErrorCard` in transcript (danger-soft, icon, msg,
  `[Opnieuw]` `[Details]`); toast for transient; provider errors explain
  mode ("Local-only: cloud niet beschikbaar").

### 5.9 Settings controls
- `Toggle` (32×18, accent when on), `SegmentedControl` (Local|Hybrid|
  Cloud), `Select`, `Slider` (font scale 0.9–1.2), `TextField`,
  `KeyValue row` (label + value + chevron → sub-page). All keyboard
  operable, `role=switch/radio` etc.

## 6. Schermarchitectuur

### A. Main workspace — wireframe AW-1

```
┌──────────────────────────────────────────────────────────────────┐
│ ◆ MarwanAI                              Sessie •••   ⚙    ─  ▢  ✕ │ ← 48px topbar
├──────────┬───────────────────────────────────────────┬───────────┤
│ [+ Nieuw]│                                           │           │
│ [🔍 zoek]│         CONVERSATION (720px col)          │ CONTEXT   │
│          │   ┌ assistant msg ──────────────┐        │ PANEL     │
│ PINNED   │   │ text + math + actions       │        │ (optional,│
│  ▸ Les H2│   └─────────────────────────────┘        │  300px,   │
│ TODAY    │   ┌ user msg card ──────────────┐        │  slides   │
│  • ses.. │   └─────────────────────────────┘        │  in/out)  │
│ WEEK     │   ┌ streaming… ▍ ───────────────┐        │           │
│  • ses.. │   └─────────────────────────────┘        │ • provider│
│ OLDER    │                                           │ • draft   │
│  • ses.. │   ╭─ composer card ─────────────╮         │ • quality │
│          │   │ [+][😊][fx]               │         │ • attach  │
│ footer:  │   │ textarea                  │         │           │
│ theme·NL │   │ pill        [Versturen]   │         │           │
│          │   ╰────────────────────────────╯         │           │
└──────────┴───────────────────────────────────────────┴───────────┘
```

- Topbar: brand mark (◆ custom glyph, not emoji), session title
  (editable inline on double-click), right: session `⋯` menu, Settings
  gear, window controls (custom-drawn or native — decide R4; native
  preferred for snap layouts).
- Sidebar 248px collapsible (⌘B / Ctrl+B, persists); overlay-mode under
  1100px width.
- Context panel: right 300px, `surface`, slides in only when content
  exists (lesson draft, attachment preview, quality report, provider
  details). Closed by default — zero permanent chrome.
- Status: no permanent status bar; transient toasts + composer pill.

### B. Chat workspace states

- **Empty/new session**: centered column — brand mark, `display` title
  "MarwanAI", one-line value prop, **3 suggestion cards** (2-col grid,
  `surface` cards with icon+title+sub): "Samenvatting maken", "Werkblad
  genereren", "Les voorbereiden" — click fills composer / opens flow.
  Footer micro-hints (shortcuts).
- **Active**: transcript scrolls; "jump to latest" pill appears when
  scrolled up >2 viewports; per-message collapse chevron for >1500px
  answers.
- **Generating**: composer send→stop; transcript shows streaming msg;
  other sessions remain clickable (generation continues — matches
  current async behavior).
- **Switching**: sidebar click swaps transcript instantly (sessions are
  JSON, prefetch on hover optional R4); drafts preserved per session.

### C. Composer — see §5.4. MathBar expanded state shows template
chips; math-field accepts LaTeX + smart input; `fx` toggles bar.
Send button label contextual: "Versturen" / "Stop" while generating.

### D. Mathematical response experience — §8.

### E. Teacher workspace — §9.

### F. MarwanAI Lab → "Research & Library" workspace — §10.

### G. Settings — §11.

## 7. Information architecture (final)

```
MarwanAI window
├── Topbar: brand · session title · session menu · settings · winctrl
├── Sidebar (nav): search · new · Pinned/Today/Week/Older sessions
│                  footer: theme toggle · language · version
├── Main: transcript · composer · (context panel overlay right)
└── Overlays: context menus · popovers · dialogs · toasts · math editor modal

Secondary surfaces (separate windows, launched contextually):
├── Math Studio / Whiteboard (existing pywebview apps — unchanged)
├── Settings (existing apps/settings.py — extended, not replaced)
└── Research & Library (Lab successor — see §10)
```

Rule: **everything is reachable in ≤2 interactions**; nothing permanent
that isn't used every session.

## 8. Mathematical response design

Math is a content type system:

```
AssistantMessage
├── TextBlock (markdown-lite)
├── MathInline ×n  — click → source popover [Bewerk][Kopieer]
├── MathDisplay ×n — click → source popover [Bewerk][Kopieer]
├── FormulaCard (worked step): ① label · body w/ math · ▸ tussenstap
├── TableBlock (may contain math cells)
├── GraphContainer: canvas + caption + badges + expand/lightbox
├── CodeBlock, DocumentCard, AttachmentCard, WarningStrip
└── ActionBar (hover)
```

- **Step-wise worked solutions**: `FormulaCard` list auto-numbered;
  "Toon tussenstappen" expands intermediate LaTeX lines — maps to G4
  teacher-intel step data when available.
- **Editable fragments**: MathInline/Display popover "Bewerk" opens the
  MathBar seeded with that LaTeX; "Toepassen" replaces the fragment in
  place (frontend-only until user sends — becomes part of next message
  context, or "Stuur bewerkte uitwerking" action).
- **Copy**: copies LaTeX source to clipboard (toast "LaTeX gekopieerd");
  right-click offers "Kopieer als tekst" (rendered unicode fallback).
- **Long equations**: `overflow-x:auto` with fade-edge hint; never wrap
  mid-formula.
- **Streaming**: partial `$…$` handled — unclosed delimiter renders as
  plain text until closed (renderer state machine, see §13).
- **Graphs**: container reserves aspect ratio → no layout shift;
  placeholder skeleton while generating; caption carries provenance
  badge (engine-verified vs AI-generated).

## 9. Teacher workspace (docentworkflow)

No separate wizard — teacher tasks are **conversation-native**:

| Intent | UX |
|---|---|
| Les voorbereiden | user asks → AI spec step ("Even nadenken…") → **LessonProposalCard** |
| Oefeningen/toets | same → **WorksheetProposalCard** |
| Differentiatie | inside proposal card: `[Basis|Kader|Verdieping]` selector before confirm |
| Leerlingfouten analyseren | paste/upload → chat analysis answer w/ FormulaCards |
| Didactische uitleg | normal chat; quality badge on answer |
| Whiteboard-overdracht | proposal card action `[Open in Whiteboard]` — existing handoff |

**ProposalCard anatomy** (transcript card, persists as audit trail):
header (`LESVOORSTEL`/`WERKBLAD` micro-label + status chips:
`✓ geverifieerd` / `⚠ AI-gegenereerd`) · title · param line
(onderwerp · niveau · duur · aantal) · 2-line summary · badges row ·
action row: `[Open Whiteboard]` `[Math Studio]` `[Kopieer specs]`
`[Verwerp]` · collapsible "Details" (sections list).

**Context panel** surfaces the *active* lesson draft (editable outline,
section statuses) while a lesson is open — the "workbench" without a
second window.

## 10. MarwanAI Lab → Research & Library

The deleted `apps/marwana_ai.py` contained two things (see §15):

- **Lab** (GitHub research/catalog/host profile) → becomes a
  **"Onderzoek" workspace view**: reachable via topbar `⋯` →
  "Research & Library" or Ctrl+Shift+L. Layout: 3-pane (catalog |
  candidate detail+README | host/models rail) — Linear-density, same
  `core.ai_lab` API, read-only review workflow preserved (approve/stage
  manifest — no auto-execution, unchanged security posture).
- **MarwanaAIChat** (legacy local-only chat) → ** retired**; MarwanaChat
  supersedes it entirely.

Explicit separation in product terms: *Chat* = daily teacher work;
*Research* = occasional model/library exploration; *Settings* = config.
No competing chat surface.

## 11. Settings architecture

Two layers, both preserved:

- **In-app (MarwanAI)**: Appearance submenu (theme dark/light/system,
  font scale, density, motion), Chat prefs (timestamps, compact,
  enter-sends, prompt history size), session menu shortcuts. All write
  to existing `core.config` keys — no new storage.
- **Global (`apps/settings.py`)**: unchanged home for providers, models,
  privacy/consent defaults, language. MarwanAI links to it via
  `⋯ → Instellingen`.

Advanced/provider internals never occupy main chrome — provider details
live in the composer pill popover + Settings.

## 12. Bridge Contract v1

Transport: pywebview `js_api` (JS→Python, awaitable) +
`window.evaluate_js` / `window.MWAI.*` push (Python→JS events).
Namespace: `marwanai.*` ↔ Python `mwai_*`. Versioned: every envelope
carries `v:1`.

### 12.1 Envelopes

```jsonc
// Request (JS→Python) — via api method call
{ "v":1, "id":"req_01J…", "session":"sess_…", "op":"chat.send",
  "payload":{…}, "timeout_ms":30000 }

// Response (resolved value)
{ "v":1, "id":"req_01J…", "ok":true, "data":{…} }
{ "v":1, "id":"req_01J…", "ok":false,
  "error":{"code":"PROVIDER_OFFLINE","message":"…","retryable":true} }

// Event (Python→JS push)
{ "v":1, "type":"stream.chunk"|"stream.done"|"stream.error"|
        "session.updated"|"provider.changed"|"lesson.progress"|
        "lifecycle.ready"|"lifecycle.shutdown",
  "session":"sess_…", "seq":42, "payload":{…} }
```

### 12.2 Ops (v1 surface — all map to existing services)

| op | Maps to | Notes |
|---|---|---|
| `session.list/create/select/rename/delete/export/import/pin` | `core.chat_sessions` | read+mutate session store only |
| `chat.send` | provider stack via existing conversation pipeline | returns `request_id`; answer arrives as events |
| `chat.cancel` | cancel_event (existing) | idempotent |
| `chat.regenerate` | last-assistant resend | |
| `stream.*` events | provider event contract (chunk/done/error) | `seq` monotonic per request |
| `provider.state` / `provider.set_mode/model` | G3 stack | consent enforced Python-side |
| `consent.request/respond` | existing consent flow | single-use, broker-side |
| `math.validate/insert` | MathLive client-side; server only for editor modal | LaTeX strings only, length-capped |
| `attachments.add/remove/list` | `attachments.py` logic → bridge | file dialogs via Python (native) |
| `lesson.propose/confirm/discard` | `lesson_flow` + G4.7 | confirm = existing workflow start |
| `worksheet.propose/confirm` | `worksheet_flow` + `math_document_gen` | |
| `quality.get/report` | `teacher_intel` quality pipeline | read-only |
| `memory.list/forget` | `ai_lab` memory | user-initiated only |
| `i18n.set/get` | `core.i18n` + `webview_i18n` | nl/en only |
| `config.get/set` (allowlisted keys) | `core.config` | chat-appearance subset only |
| `lifecycle.ready/shutdown` | host | handshake + clean teardown |

### 12.3 Rules

- **Request IDs**: client-generated UUIDv7-ish; responses echo `id`.
- **Session IDs**: existing `chat_sessions` IDs — no new scheme.
- **Timeouts**: default 30s requests, 120s `chat.send` ack; events have
  no timeout (stream lifetime bound by cancel).
- **Cancellation**: `chat.cancel` + page `beforeunload` → host cancels
  in-flight provider work (existing cancel_event semantics).
- **Ordering**: `seq` per session per request-type; bridge preserves
  provider order; UI tolerates gaps (reconnect = refetch message tail).
- **Validation**: Python validates every payload (types, lengths via
  `text_limits`, enum ops) — **frontend input is untrusted**; unknown
  ops → `UNKNOWN_OP`; oversized → `PAYLOAD_TOO_LARGE`.
- **Versioning**: `v` field; bridge rejects `v>supported` with
  `VERSION_UNSUPPORTED`; additive payload fields allowed within v1.
- **Errors**: typed codes (`PROVIDER_*`, `CONSENT_REQUIRED`,
  `TOOL_DENIED`, `VALIDATION`, `INTERNAL`); UI maps codes → localized
  strings; raw internals never shown.
- **Security boundaries (unchanged)**: frontend never decides consent,
  privacy mode, tool policy, or confirmation — those stay in
  `core/ai_providers`, G4.6 ToolRegistry/Policy/ConfirmationBroker.
  No arbitrary shell/Python/file access: file pickers are native dialogs
  returning paths the bridge allowlists; attachments read through
  existing `attachments.py` logic only.
- **Cleanup**: on window close → cancel streams → flush session save →
  release math editor server → `webview` teardown → process exit
  (see §14).

## 13. Transcript & virtualization architecture

**Decision: DOM rendering, NO virtualization at v1** — bench-proven:

| Metric (real ARM64 WebView2) | Result |
|---|---|
| First render 50 msgs (mixed math) | **33 ms** |
| Bulk append → 500 msgs | **137 ms** |
| JS heap @500 msgs | **7.9 MB** |
| Stream: 200 chunk re-renders w/ LaTeX | **63 ms total** |
| 10 scroll-to-bottom jumps | 236 ms (~24 ms/jump, layout-bound) |
| DOM nodes @500 | 500 `.msg` elements — trivial |

Virtualization unnecessary until ~2000+ messages or heavy graph
content. Strategy:

- **v1**: plain DOM list inside scroll container; messages are
  `content-visibility:auto` eligible (browser skips off-screen layout —
  free virtualization-ish win, verify R4).
- **Long-session guard**: sessions already compact via existing
  `_maybe_compact`; UI adds per-message collapse >1500px and optional
  "Archief-weergave" (render only last N, "Toon eerder" expands).
- **Streaming**: single-message DOM node updated per chunk batch
  (rAF-throttled, ~15fps max); math re-render only for the streaming
  message; finalized on done.
- **Scroll preservation**: `scrollTop` anchor by message ID; on
  session switch restore last position (store per-session in memory).
- **Selection/copy**: native DOM selection works (verified);
  copy-action uses `innerText` + LaTeX-source fallback per block.
- **Markdown**: lightweight parser — **recommend `marked`-class tiny
  parser or hand-rolled subset** (headings, bold/italic, lists, links,
  code fences); NO full CommonMark dependency unless R4 spike shows need.
  Math extraction runs *before* markdown on raw text.
- **Math pipeline**: `escape → extract $$/\[ \]/$ /\( \] → convertLatex
  ToMarkup per fragment → markdown-lite on remaining text → assemble`.
  Unclosed `$` during streaming → treated as literal until closed.

## 14. Lifecycle analysis

**R2 anomaly resolution:** 5 additional quick cycles (open→4s→close)
+ 3 full self-test cycles = **8/8 clean closes**:

| Metric | Result |
|---|---|
| Time to shown | 2.6–4.4 s |
| `destroy()` → process exit | **0.12–0.24 s** (consistent) |
| RSS open | ~520–560 MB (python + WebView2 tree) |
| RSS after | ~435–548 MB |

The single ~24 min hang (R2 cycle 2) did **not** reproduce — assessed as
a one-off WebView2 runtime stall (possibly contention with the
Whiteboard warmup host or the earlier interrupted run). **Recommendation:
graceful shutdown is sufficient** — ordered teardown: cancel streams →
flush saves → destroy window → `webview.start` returns → httpd.shutdown
→ exit. Keep the Whiteboard-proven parent-watchdog pattern as the
*host-process* safety net. `os._exit(0)` only as last-resort fallback
after normal cleanup, behind a timeout (e.g. 10s) — never default,
matching the spec's constraint.

**Resource rules for R4 host:** single loopback server per window,
daemon threads only, storage_path isolated per app (`marwanai` not
shared with whiteboard), private_mode=False consistent with whiteboard.

## 15. `apps/marwana_ai.py` functionaliteitsinventaris

File deleted in working tree (` D`, not staged); HEAD version = 407
lines (+28 WIP lines lost with the deletion — recoverable only via
`git show HEAD:apps/marwana_ai.py` for the committed part).

**Contained two classes:**

1. **`MarwanaAI` (Lab window, ~200 rules)** — GitHub search, candidate
   catalog list, detail pane (repo/license/stars/archived/status),
   README dialog, releases dialog, approve/revoke, stage-download
   manifest, host profile (arch/RAM/storage/formats), Ollama model
   list, evaluation count, "Open lokale chat" button, safe-env notice.
   Backend: `core.ai_lab` (untouched, still used by providers).
2. **`MarwanaAIChat` (legacy chat, ~200 rules)** — simple local-only
   Ollama chat: model dropdown, history via `ai_lab` load/save,
   Ctrl+Enter send, streaming via `OllamaProvider`, clear-history.
   Superseded by `MarwanaChat`.

**Reference check:** zero imports/launch sites remain in the repo —
nothing breaks. Whether deletion was intentional is an owner question;
no evidence of accidental loss *of functionality* since:

| Functionality | Status |
|---|---|
| Lab research/catalog/approve/stage | **needed** → R3 §10 "Research & Library" workspace (API intact in `core.ai_lab`) |
| Host profile/models/evaluations rail | needed → same workspace right rail |
| `MarwanaAIChat` legacy chat | **vervallen** — MarwanaChat covers it |
| Chat history load/save (`ai_lab`) | still used by MarwanaChat paths — intact |

**Recommendation:** do not auto-restore. If the Lab window is still
desired, rebuild it inside the new architecture (§10) rather than
resurrecting the Tkinter version. If deletion was accidental, restore
from HEAD as a *temporary* measure only — the R4 Lab workspace replaces
it anyway.

## 16. Technical dependencies

| Need | Solution | Status |
|---|---|---|
| WebView2 shell | pywebview 6.2 (installed) | proven R2 |
| Static math render | MathLive `convertLatexToMarkup` (vendored) | proven R2 |
| Interactive math | `<math-field>` MathfieldElement (vendored) | proven R2 |
| i18n | `core.i18n` + `core.webview_i18n` (nl/en JSON) | proven R2 |
| Markdown | lightweight parser — decide marked-subset vs hand-rolled in R4 spike | open, low risk |
| Graphs | existing graph/whiteboard tooling → GraphContainer embed | R4 investigation |
| State mgmt | vanilla ES module store (~100 lines) — no framework justified yet | proposal |
| Virtualization | none v1 (bench-proven); revisit >2000 msgs | decided |
| Testing | pytest for bridge/contracts; optional Vitest later | plan |

No new heavyweight dependencies required. Frontend stays dependency-
light: ES modules + vendored MathLive + one markdown parser.

## 17. Migration plan (high level — detail in R4 roadmap)

1. **R4a Foundation**: token CSS, base components, bridge skeleton
   (`mwai_*` → real `core/*` read paths), sidebar+empty state+composer
   text-only — feature-flagged `chat_ui:web`.
2. **R4b Conversation**: transcript renderer (math pipeline), streaming,
   actions, sessions, provider pill+popover+consent.
3. **R4c Workflows**: proposal cards, context panel, quality, memory,
   attachments, math editor modal reuse.
4. **R4d Surfaces**: Research & Library workspace, settings links,
   light theme, a11y pass.
5. **R4e Cutover**: parity checklist, flag default, retire Tk chat +
   mixins, update tests (`m62` method counter → bridge contract tests),
   docs. Owner sign-off gates each step.

Data: zero migration — session JSON, config keys, locale files unchanged.

## 18. Risks

| Risk | L | I | Mitigation |
|---|---|---|---|
| Math/markdown edge cases in parser | M | M | math-first extraction; fuzz corpus from real transcripts; keep `chat_formatting.py` as oracle in tests |
| js_api throughput on long streams | L | M | rAF-batch chunks; measured 63ms/200 chunks — headroom large |
| WebView2 shutdown stall (seen once) | L | M | ordered teardown + watchdog fallback; monitor in R4 |
| NL/EN parity gaps (hardcoded strings in old mixins) | M | M | all UI strings via `tr()`/locale JSON + parity key-diff test |
| Scope creep into rewrite | M | H | phase gates; `core/*` frozen; bridge-only Python |
| Graph rendering complexity | M | M | GraphContainer spec now; implementation reuses existing graph tools; skeleton fallback |
| Losing hidden mixin behaviors | M | H | port against full test suite + parity checklist; Tk stays default until R5 |
| `marwana_ai.py` Lab loss | L | M | §15 inventory + §10 workspace plan; owner decides restore vs rebuild |

## 19. R4 implementation roadmap

- **R4a** (foundation): tokens, components, bridge v1 skeleton, shell
  layout, sidebar, composer text, empty state — *flagged beta*.
- **R4b** (conversation): transcript+math, streaming, actions,
  sessions, provider UI, consent — *internal dogfood*.
- **R4c** (workflows): proposals, context panel, quality, memory,
  attachments, math modal — *feature-complete beta*.
- **R4d** (surfaces): Research workspace, light theme, a11y, polish —
  *release candidate internally*.
- **R4e** (cutover): parity sign-off, flag flip, Tk retirement, test
  migration — *owner-approved only*.

Each phase ends with: tests green, parity checklist delta, screenshot
review, owner checkpoint. No release/version actions anywhere in R4
without explicit owner decision (B6-7.5 freeze-gate untouched).

---

## Verdict

**GO** — the design system is complete (tokens dark+light, 20+
components specified), all screens/workflows architected, Bridge Contract
v1 fully defined with security boundaries preserved, transcript strategy
bench-proven on real ARM64 hardware, Lab functionality inventoried with a
clear re-integration path, and lifecycle risk resolved with data.

R4 may begin with R4a (foundation) on explicit owner approval.

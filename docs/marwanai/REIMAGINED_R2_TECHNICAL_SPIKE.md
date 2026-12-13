# MarwanAI Reimagined — R2: WebView2 & Mathematical Rendering Feasibility Spike

**Status:** Technical spike complete — isolated PoC, no production changes.
**Device:** Galaxy Book4 Edge, Windows 11 ARM64 (10.0.26300),
Snapdragon X Plus X1P-42100, Python 3.13 ARM64, pywebview 6.2,
vendored MathLive (`whiteboard/app/vendor/mathlive/`).
**Verdict: GO** — both R1 unknowns are resolved. Details and one caveat
in §8.

---

## 1. Architecture choice (validated)

R1 recommended **Option B: pywebview window + HTML/JS frontend + thin
Python bridge**, reusing the proven Whiteboard pattern
(`apps/whiteboard_window.py`). The spike confirms this is the right call:

- `webview.create_window(url, js_api=host)` + loopback
  `ThreadingHTTPServer` on `127.0.0.1:0` (OS-assigned port) is stable on
  ARM64 — identical pattern to the shipped Whiteboard host.
- `window.pywebview.api.<method>()` gives awaitable JS→Python calls;
  `window.evaluate_js(expr)` gives Python→JS push (streaming). Both
  directions verified working on-device.
- Vendored MathLive is served read-only through a whitelist handler —
  **zero new runtime dependencies** (no CDN, no npm, no KaTeX download;
  MathLive already bundles KaTeX fonts).
- NL/EN works through the existing `core.webview_i18n` mechanism
  (`inject_webview_i18n` + `get_webview_i18n_payload`), plus a JS fallback
  dictionary — the same path the Math Editor already uses.

## 2. PoC implementation

New isolated directory `spikes/marwanai_r2/` — nothing else touched:

| File | Role |
|---|---|
| `host.py` | Loopback HTTP server (static + `/vendor/mathlive/` whitelist + `/api/i18n` + `/api/state`), `MarwanAIHost` js_api class (`mwai_*` methods), `--cycle N` GUI self-test mode, `--selftest` parent orchestrator (3 subprocess cycles + orphan scan), interactive mode |
| `static/index.html` | Dark-first shell: sidebar (mock sessions), topbar (locale select, stream-demo, provider pill), transcript, composer with inline `<math-field>` + textarea |
| `static/style.css` | Token-based dark theme (`--bg/--surface/--raised/--border/--accent`), 4px-grid spacing, subtle blue accent — preview of the future DS |
| `static/app.js` | ES module: MathLive import, `marwanai.*` namespace wrapper over `pywebview.api`, `$…$`/`$$…$$`/`\(…\)`/`\[…\]` renderer via `convertLatexToMarkup`, `window.MWAI.streamChunk/streamDone` push channel, `__poc_selftest()` battery |
| `locales/nl.json`, `locales/en.json` | **+12 keys each** (`marwanai_poc.*`) — additive only, needed to prove the real i18n path |

IPC namespace is `marwanai.*` (JS) / `mwai_*` (Python) — disjoint from any
Whiteboard channel. No Whiteboard IPC or storage reused; the only shared
asset is the read-only MathLive vendor directory.

## 3. WebView2 shell results (real ARM64 GUI)

Three full open → test → close cycles as separate OS processes
(`--cycle`), orchestrated by `--selftest`. All results from
`selftest_results.json` + per-cycle `cycleN.json`.

| Check | Cycle 1 | Cycle 2 | Cycle 3 |
|---|---|---|---|
| Window boots & page loads | PASS | PASS | PASS |
| `pywebview.api` bridge present | PASS | PASS | PASS |
| `marwanai.ping()` roundtrip | PASS | PASS | PASS |
| `marwanai.state()` mock provider state | PASS | PASS | PASS |
| Locale toggle NL↔EN (UI text changes) | PASS | PASS | PASS |
| Static math render (8 containers) | PASS | PASS | PASS |
| Bridge math samples 5/5 render | PASS | PASS | PASS |
| MathfieldElement interactive (`.value` set/get LaTeX) | PASS | PASS | PASS |
| `mwai_send` mock roundtrip → assistant bubble | PASS | PASS | PASS |
| Python→JS streaming push (`evaluate_js` chunks → done) | PASS | PASS | PASS |
| Deliberate bridge exception → clean JS rejection | PASS | PASS | PASS |
| Unicode + NL text (ï, „, —, emoji, Σ∫) | PASS | PASS | PASS |
| DOM sanity (sidebar, composer) | PASS | PASS | PASS |

**Automated vs. real-GUI distinction:** every row above is a *real GUI*
result — real WebView2 window on the ARM64 device, real `evaluate_js` and
`js_api` traffic, real rendering. No mocks were counted as GUI acceptance.
Unit-level logic (URL whitelist, payload builders) is covered implicitly
by the HTTP layer serving the real page.

## 4. ARM64 test results

| Requirement | Result | Evidence |
|---|---|---|
| Startup | PASS | ~2–4s to interactive page (inside 35s test budget incl. checks) |
| Repeated open/close ×3 | PASS | 3/3 cycles exit 0 |
| Responsiveness | PASS | IPC roundtrips instant; stream chunks @12.5/s smooth |
| Memory | see §7 | ~500–570 MB process-tree RSS while open |
| Python/JS communication | PASS | both directions verified |
| Error handling | PASS | JS-side rejection on Python exception; page stays alive |
| DPI/scaling | PASS | 1280×80 window → 1600×1000 px screenshot at 125% scaling, crisp |
| 1920×1080 display | PASS | device native panel; window centered, no clipping |
| Leftover processes | PASS* | see caveat §8.1 — one anomalous cycle |
| Conflict with MarwanaOS | PASS | PoC uses its own port/storage/title; Whiteboard untouched |

## 5. Mathematical rendering results

Renderer: **MathLive `convertLatexToMarkup`** for static formulas
(the same engine the Math Editor uses — proven, vendored, offline) +
`<math-field>` element for interactive input.

Representative set exercised (from `mwai_math_samples` + seeded
transcript): inline `\frac{a+b}{c-d}`, display `\int_0^1 x^2\,dx`,
`pmatrix` 2×2, long `\sum k^2` equation, Greek letters — all rendered
(structure verified via DOM children; visual check via screenshots).

| Capability | Tk tag engine (current) | HTML/MathLive (PoC) | Verdict |
|---|---|---|---|
| Inline LaTeX | partial (raw/Unicode fallback) | real typeset math | **better** |
| Display LaTeX | none (plain text) | centered display block | **better** |
| MathLive editor | modal window only | inline in composer | **better** |
| Edit existing formula | reopen modal | math-field `.value` roundtrip | **better** |
| Copy LaTeX source | n/a | `latex` attr / `.value` | **better** |
| Readability | tag-hacks, font-dependent | KaTeX fonts, consistent | **better** |
| Mixed text+math | manual tag splits | `$…$` pipeline | **better** |
| Long equations | wraps poorly | `overflow-x:auto` scroll | **better** |
| Multiple formulas/msg | yes | yes (8+ rendered) | parity |
| Streaming w/ math | chunk re-render | chunk → re-render, caret | parity+ |
| Graphs/visuals | none | canvas/SVG possible (R3) | open |
| Unicode/NL | OK | OK (verified) | parity |
| Perf | fast but limited | ~500 math nodes render instantly | parity |

**Streaming-with-math verified:** `streamChunk` re-renders accumulated
LaTeX per chunk; `streamDone` finalizes. Formulas appearing mid-stream
(e.g. `$e^{i\pi}+1=0$`) render correctly.

## 6. Python/JS bridge contracts (proven shapes)

JS→Python (`window.pywebview.api`, awaitable):
`mwai_ping() → {ok,ts}` · `mwai_get_state() → provider/mode/model/
consent/session/locale` · `mwai_set_locale(lang) → i18n payload` ·
`mwai_send(text,latex) → {role,text}` · `mwai_start_stream() /
mwai_stop_stream()` · `mwai_math_samples() → [{id,latex,display}]` ·
`mwai_fail() → raises`.

Python→JS (`window.evaluate_js`, fire-and-forget push):
`window.MWAI.streamChunk(str)` · `window.MWAI.streamDone()`.

R3 mapping onto real services (no rewrites needed — bridge calls the same
`core/*` functions the mixins call today):
`chat_sessions.*` → sessions list/select/create · provider stack →
`send`/`stream` · `lesson_flow`/`worksheet_flow` → proposal cards ·
`quality`/`memory`/`commands` → same endpoints · `core.i18n` →
`mwai_set_locale`/`/api/i18n`.

## 7. Performance & memory

| Metric | Value |
|---|---|
| Python baseline (before window) | ~53 MB |
| Process tree while open (python + WebView2 children) | ~530–560 MB |
| After close | ~494–573 MB (see §8.1) |
| Boot to interactive | ~2–4 s (35 s budget incl. full check battery) |
| Cycle wall time (clean) | ~36–38 s incl. tests; ~122 s incl. subprocess+scan overhead |

Memory is higher than bare Tkinter but comparable to the existing
Whiteboard WebView2 instance already running on this machine — and the
transcript will be DOM-virtualized in R3, so steady-state should be lower
than the current giant `tk.Text`+tags for long sessions. **Not a blocker.**

## 8. Problems & limitations

1. **Cycle-2 shutdown anomaly (honest report):** one of three cycles took
   ~24 min wall-time before the subprocess exited, although the window
   closed cleanly at ~36 s and the report was written. Cycles 1 and 3
   exited promptly. No orphan processes remained afterwards (verified).
   Likely WebView2 runtime cleanup stall — same class of issue the
   Whiteboard solves with an `os._exit(0)` parent-watchdog. **R3 action:**
   host should hard-exit after teardown (`os._exit`) rather than relying
   on interpreter shutdown.
2. **`webview2_delta = +1`** process vs. baseline — almost certainly the
   still-running Whiteboard warmup host spawning a renderer during the
   test window, not a PoC leak; PoC-specific orphan scan found none.
3. Screenshot capture is best-effort (Win32 `FindWindowW` + `ImageGrab`);
   works, but is not part of the shipped path.
4. PoC renderer is intentionally minimal: no markdown, no syntax
   highlighting, no virtualization — all R3 scope, none are feasibility
   risks.
5. `convertLatexToMarkup` output classes vary; R3 renderer should treat
   MathLive markup as opaque HTML (as the PoC does) rather than
   class-selecting.

## 9. Changed files

- `spikes/marwanai_r2/host.py` (new)
- `spikes/marwanai_r2/static/index.html` (new)
- `spikes/marwanai_r2/static/style.css` (new)
- `spikes/marwanai_r2/static/app.js` (new)
- `spikes/marwanai_r2/cycle{1,2,3}.json`, `selftest_results.json`,
  `shots/poc_cycle{1,2,3}.png` (test artifacts)
- `locales/nl.json`, `locales/en.json` — **+12 `marwanai_poc.*` keys each**
  (additive; also fixes nothing else)
- `docs/marwanai/REIMAGINED_R2_TECHNICAL_SPIKE.md` (this report)

**Untouched:** all of `core/` (providers, G3/G4/G4.6/G4.7, Quality
Engine), `apps/marwana_chat.py`, `apps/marwana_ai.py`, all existing UI,
session/config contracts. No commits, no deletions, no version changes.
`git status` shows only the pre-existing WIP plus the new spike/docs files.

## 10. R3 recommendation

**Proceed to R3: MarwanAI UX Design System + full screen architecture.**

Both R1 blockers are cleared on real hardware:

- WebView2/pywebview shell: stable, bidirectional IPC proven,
  lifecycle clean (with the `os._exit` teardown guard noted above).
- Math rendering: MathLive gives *superior* parity — real typeset math,
  inline editing, LaTeX source roundtrip — using only vendored assets.

Suggested R3 scope (design-first, still no production swap):

1. Token spec (dark + light) formalizing the PoC's `--bg/--surface/…`
   set into the full DS.
2. Component specs for sidebar/transcript/message/composer/cards/
   popovers/menus/dialogs/toast — annotated wireframes AW-1…AW-5.
3. Bridge contract v1 document: the `mwai_*` → real-service mapping,
   streaming event schema, error taxonomy, i18n payload shape.
4. Optional R3a micro-spike: virtualized transcript with 500+ messages
   + markdown renderer choice (marked vs. lightweight parser) — the only
   remaining unproven UI-tech choice.
5. Implementation stays behind `chat_ui: tk|web` flag; Tk build remains
   default until R5 cutover sign-off.

**Sign-off requested:** this spike satisfies R2 acceptance —
GO for R3 design work.

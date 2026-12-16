# MarwanAI — User Guide

MarwanAI is MarwanaOS's AI workspace for math teachers: chat with
lesson context, generation of interactive math animations, a full
presentation runtime, and a dedicated animation library that plugs
directly into Whiteboard.

---

## 1. First start

1. Open MarwanaOS and launch **MarwanAI** (Settings or launcher).
2. MarwanAI opens as its own window with chat on the left and
   context on the right.
3. The first start may take a moment while the interface loads —
   no manual configuration is required.

## 2. Setting up the AI provider

MarwanAI works with two provider types:

- **Local (Ollama)** — free, offline, requires Ollama installed and
  running. Works immediately when Ollama is up.
- **Cloud (e.g. Gemini)** — requires internet and one-time consent
  via the consent screen. Configure the provider in
  **Settings → Chat & provider**.

If no provider is available, MarwanAI shows a clear message
(`PROVIDER_OFFLINE`) — check Ollama or your internet connection
and retry. Animation and lesson generation largely works
**provider-free** (catalog designs and rule-based pipelines).

## 3. Generating a math animation

Type in the chat something like:

- `make an animation about the perpendicular bisector`
- `animation for the Pythagorean theorem`
- `linear function y=ax+b`

MarwanAI runs a deterministic flow:

1. Recognizes the topic.
2. Picks a design or AI spec (validated).
3. Shows a preview with the full runtime: scenes, parameters,
   timeline, presentation moments.

You can steer during the flow: *"slow down the animation"*,
*"change the color"*, *"yes"* for Math Studio, or
*"put it in a new lesson"* for Whiteboard.

## 4. Using the preview and interactions

The preview is the **full presentation runtime**:

- **Play/pause** — teacher-led: you control the pace.
- **Prev/Next** through scenes; **Replay** restarts.
- **Interactions** appear at the right moment:
  - `construct` — build step by step as a class.
  - `predict` — predict before the animation reveals it.
  - `choice` — multiple choice.
  - `class_question` — class question with only "Continue".
- **Parameters** can be adjusted live (sliders) to explore a
  variant.

## 5. Saving an animation

Once an animation is in the preview, type in the chat:

```
sla animatie op
```

MarwanAI validates the full spec and stores it in the animation
library (name = animation title, topic automatic). The flow stays
open — you can still preview or place afterwards.

## 6. Managing the animation library

The library is the central archive for reusable animations —
independent of lessons.

**In Whiteboard:** click the **Animatie** toolbar button.

- **Overview** — all saved animations with topic.
- **Search** — filter by name.
- **Filter** — dropdown per topic.
- **Preview** — opens the full preview (same runtime as MarwanAI)
  without inserting.
- **Insert** — places an animation object on the active page.
- **Rename** — inline rename (Enter = OK, Esc = cancel).
- **Delete** — two-step confirmation; inserted objects in documents
  are always preserved (snapshot model).

## 7. Inserting an animation into Whiteboard

1. Open or create a Whiteboard document.
2. Click **Animatie** in the toolbar.
3. Pick an animation → **Insert**.
4. The object now sits on the active page.

**Presenting:** right-click the object →
**Animatie presenteren**. The full MarwanAI preview opens as an
overlay with all playback and interactions. Close via ✕, Escape,
or clicking the backdrop. The presentation is per-slide:
switching pages closes the overlay automatically.

The same animation can be inserted on multiple pages or in
multiple documents — each instance is an independent snapshot.

## 8. Generating a lesson

Ask e.g. *"lesson about the perpendicular bisector"*. MarwanAI
generates a **topic-dependent** lesson (no fixed 5-page template)
with:

- Introduction/prior knowledge
- Visual exploration
- The full animation as the centerpiece
- Reasoning, application and conclusion

The lesson appears as a set of Whiteboard pages; the animation
sits on the animation page and can be presented there.

## 9. Saving and reopening

- Whiteboard documents are saved via the document menu; all
  animation objects (with full spec) survive a restart intact.
- Library items live in
  `%LOCALAPPDATA%\MarwanaOS\ai_lab\animation_library.json`.
- If the library file is corrupt, a `.corrupt-<date>` backup is
  created automatically — data is not lost.

## 10. Common problems

| Symptom | Fix |
|---|---|
| "No active provider" | Start Ollama, or configure a cloud provider + consent in Settings |
| Animation flow doesn't start | Check the spelling; explicitly say "animation about …" |
| Preview stays empty | Close and reopen the preview; check your connection for cloud generation |
| Library "unreachable" | Restart the Whiteboard host; make sure MarwanaOS is running |
| Animation doesn't present | Right-click → "Animatie presenteren"; Escape/✕ closes the overlay |
| Text in wrong language | Language is set in Settings/OS config; restart MarwanAI after switching |

---

*For technical details see `docs/marwanai/` (reports per work
package).*

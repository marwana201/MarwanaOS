# Increment 5.2 — Escape Binding Inventory (revalidated)

Search scope: `bind("<Escape>"`, `bind_all`, `bind_class`,
`<KeyPress-Escape>`, keysym checks, shortcut maps — across
`apps/`, `core/`, `ui/` (Python). JS/WebView assets out of
Tk scope (Whiteboard canvas handles its own keys — protected
WIP, not audited for changes).

**Current counts (this increment, exact):**

| Pattern | Sites | Files |
|---|---|---|
| `.bind("<Escape>"` | 12 | classroom_timer, marwana_chat, math_studio, settings ×2, boot_controller, command_palette, desktop, notification_center, quick_settings, recommendation_panel, start_menu ×2, window_overview |
| `.bind("<KeyPress-Escape>"` | 1 | ui/dialogs.py (contract) |
| keysym `"Escape"` checks | 2 | settings.py capture, chat_display shortcut map |
| Shortcut map `"<Escape>"` | 1 | chat_display DEFAULT_SHORTCUTS → marwana_chat |

Total ~16 binding sites (the 5.0 "36 locations" estimate
included non-binding mentions — corrected).

## Widget-type classification (verified against CTk source)

- `CTkToplevel.bind` → real toplevel → **in every descendant's
  bindtags** → Escape reaches it from any focused child.
- `CTkFrame.bind` → proxies to inner `tk.Canvas`
  (`ctk_frame.py:185`) → canvas never holds keyboard focus →
  **dead for child key events**.
- `CTkEntry.bind` → proxies to inner `tk.Entry`
  (`ctk_entry.py:290`) → works when entry focused.
- `<Escape>` ≡ `<KeyPress-Escape>` — identical Tk event
  pattern. The 5.1 "dead alias" finding was a **focus/timing
  artifact of headless testing**, corrected in 5.2.

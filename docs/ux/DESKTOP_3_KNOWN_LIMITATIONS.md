# Desktop 3.0 — Known Limitations

Date: 2026-11-27

1. **No pixel verification** — GUI not launchable; first-run checklist
   in DESKTOP_3_VISUAL_VERIFICATION.md.
2. **Simulated glass only** — CTk has no backdrop blur; surfaces are
   solid PANEL-family colors. True glass would need a different
   rendering stack (documented decision).
3. **Edit toolbar overlays** top 44px of widget layer; widgets don't
   reflow during edit (cosmetic).
4. **Small-screen overlap risk** — widget min-sizes may collide below
   ~1100px desktop width; no auto-layout yet.
5. **No multi-instance widgets shipped** — engine supports it.
6. **Widget config UI minimal** — only clock 12/24u; favorites/
   recents reuse global config (no per-widget app picker yet).
7. **Not built this pass**: Taskbar 2.0, Start Menu 5.0, Notification
   Center redesign, Quick Settings, Personalization 2.0 (multi-layout
   save/switch, live preview). Window Overview v1 shipped (cards, no
   thumbnails, no dedicated hotkey).
8. **`_activate_window` private API** used by palette window actions
   (from 4.5) — acceptable intra-project, noted.
9. Agenda widget reads `calendar.json` directly (same source as the
   Calendar app) — schema drift would need a shared reader later.

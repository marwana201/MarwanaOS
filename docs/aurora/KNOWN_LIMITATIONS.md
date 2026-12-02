# Known Limitations

1. GUI/screenshot verification impossible headless — ambient effect is
   code-reviewed PIL compositing, not seen.
2. Glow position fixed top-left; not user-configurable (could become a
   personalization key later).
3. Accent glow color fixed #58D6E8 rather than reading accent_color()
   dynamically — deliberate restraint; revisit if accent theming expands.
4. tr() migration of desktop chrome still open.
5. Per-widget bespoke redesigns (agenda rows, system bars) not done —
   shared chrome upgraded instead; deeper per-widget art direction is
   future scope.

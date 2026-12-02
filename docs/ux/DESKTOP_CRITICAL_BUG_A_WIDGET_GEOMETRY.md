# Critical Bug A — Widget geometry exception

Date: 2026-11-27 · Status: FIXED

## Exact error
`'width' and 'height' arguments must be passed to the constructor of
the widget, not the place method`

## Root cause
CustomTkinter overrides `place()` and raises ValueError when
`width=`/`height=` kwargs are passed (verified in installed CTk
source). Two call sites violated this:

1. `DesktopSurface._place_layer()` — `self.layer.place(..., height=h)`
   → raised during `DesktopSurface.__init__` → whole surface failed →
   "Desktop widgets unavailable".
2. `WidgetFrame.__init__` — `self.frame.place(x=, y=, width=w, height=h)`
   → would have failed for every widget even if the layer survived.

## Fix
- Layer: `layer.configure(height=h)` + `place(relx=0, rely=0, relwidth=1)`.
- WidgetFrame: `CTkFrame(..., width=w, height=h, ...)` in constructor,
  `place(x=x, y=y)` position-only. Dynamic resize already used
  `configure(width=, height=)` — correct API, kept.
- Per-widget isolation: `render_all()` wraps each `WidgetFrame` in
  try/except, logs `wid`+`iid`+error, keeps other widgets alive.

## Verification
compileall + imports clean; grep confirms no remaining
`.place(width=/height=)` in desktop widget code. GUI render still
requires real-run confirmation (see recovery report).

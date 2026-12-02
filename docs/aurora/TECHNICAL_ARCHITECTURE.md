# Technical Architecture

- Ambient composite: PIL only, inside _compose_greeting → cached via
  WallpaperCache keyed (token,w,h,mode); runs once per scale/resize-settle.
- No new timers, binds, threads, or dependencies.
- Widget chrome changes are constructor/configure-level — geometry rules
  (no place width/height) untouched.
- All prior lifecycle guards (winfo_exists, funcid unbind, dedup menus)
  intact.

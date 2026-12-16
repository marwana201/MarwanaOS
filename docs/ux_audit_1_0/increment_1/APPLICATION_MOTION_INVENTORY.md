# VLOEIENDHEID INCREMENT 1.0 — APPLICATION MOTION INVENTORY

F-02 deliverable: per-app motion status. Statussen:
- **SHARED** — gebruikt ui.motion helpers
- **AWARE** — eigen animatie die de globale preference respecteert
  (bv. via design.animated_hover of window_manager)
- **NONE** — geen nonessential animatie (compliant: niets om te
  disabling; spec §4 verbiedt animaties toe te voegen voor adoptie)
- Venster-niveau fade-in/out is voor élke `register_window`-app
  gecentraliseerd via `AnimationEngine` — dat is de shared
  window-motion contract.

Geverifieerd via grep op `ui.motion`-imports, `animated_hover`,
`.after(`-patronen (onderscheid polling vs animatie),
`wm_attributes -alpha`, `place_configure`-loops.

---

## Geregistreerde apps (registry)

| App | Gedeelde motion-import | Animatie-code gevonden | Status |
|---|---|---|---|
| Calculator | — | geen | **NONE** — geen animaties; window-fade via WM |
| Calendar | ✅ | animate_popup (dialog) | **SHARED** |
| Classroom Mode | — | `after(delay, snap_window)` = delayed positioning, geen tween | **NONE** — positioning is geen animatie |
| Classroom Timer | ✅ | fade_in(screen) | **SHARED** |
| Display Guard | — | `after(400/1000)` = monitor/queue polling | **NONE** — polling, geen animatie |
| File Manager | — | geen | **NONE** |
| Lesson Assistant | — | geen | **NONE** |
| Lesson Planner | — | geen | **NONE** |
| MarwanAI | ✅ | animate_popup ×2 | **SHARED** |
| MARWANA CHAT | ✅ | animate_popup ×5 | **SHARED** |
| Math Studio | ✅ | animate_popup ×2, fade_in ×2 | **SHARED** |
| Math Toolbox | — | geen | **NONE** |
| Notes | — | `animated_hover` (design.py → motion-aware) | **AWARE** — hover respecteert preference |
| Settings | ✅ | animate_popup + motion-settings UI | **SHARED** |
| System Monitor | — | `after(1000)` stats-refresh | **NONE** — polling |
| Task Manager | — | `after(5000)` auto-refresh | **NONE** — polling |
| Teacher Workspace | ✅ | animate_popup + delayed snap | **SHARED** |
| Teaching Library | ✅ | animate_popup + animated_hover | **SHARED** |
| Terminal | — | `after(60)` event-poll | **NONE** — polling |
| Whiteboard (Tk-side) | — | web/canvas pad | **NONE** — animatie in WebView2, buiten Tk-motion |
| MarwanaCraft (hidden) | — | game-loop (eigen domein) | **EXCEPTION** — game animatie is content, geen UI-motion |
| model_catalog | — | `after(0)` merge-callbacks | **NONE** + ongeregistreerd venster (F-09, apart) |
| ahk_center | — | geen | **NONE** |

## Desktop-surface panels (ui/)

| Oppervlak | Implementatie | Status |
|---|---|---|
| Window fade-in (alle registered windows) | `AnimationEngine.run("window-alpha")` in register_window | **SHARED** — respecteert effective pref |
| Window close fade | `AnimationEngine.run("window-close")` + motion-check | **SHARED** |
| Snap/maximize/restore/minimize | instant `window.geometry()` | **NONE** — geen animatie (consistent) |
| Start Menu open | `slide_rise` (defaults → speed-derived ~190ms) | **SHARED** — F-14 gefixt |
| Start Menu close | `slide_drop` (defaults) | **SHARED** — F-14 gefixt |
| Command Palette | `slide_fade_in(dy=-26)` | **SHARED** |
| Quick Settings / Notification Center / Window Overview / Widget Editor / Recommendation Panel | `glass.popup_window` — instant appear | **NONE** — geen animatie (compliant) |
| Toast appear/destroy | instant — "animated exits stutter on this hardware" | **NONE** — deliberate perf-keuze, gedocumenteerd |
| Desktop greeting entrance | custom loop + `motion_enabled()` check | **AWARE** |
| Boot sequence | `boot.enabled AND motion_enabled()` | **SHARED** — F-01 authority |
| design.animated_hover | `motion_off()` → `motion_enabled()` | **AWARE** — instant swap bij reduced |

## Conclusie F-02

De audit-aannames "12 apps omzeilen shared motion"Bleek na
secundaire verificatie **grotendeels een telling van apps zónder
animatie** — geen bypass van de preference. De echte architectuur:

1. **Window-motion is gecentraliseerd** — élke registered window
   krijgt fade-in/out via `AnimationEngine` dat de effective
   `motion.enabled` respecteert. Apps erven dit gratis.
2. **App-level animaties** bestaan alleen in 8 apps +-notes/
   teaching_library-hover — allen via shared helpers of
   motion-aware design-functions.
3. **Geen app heeft eigen tween-code** die `motion_enabled()`
   negeert — de `.after()`-calls zijn polling/positioning.
4indy Spec §4: animaties toevoegen aan apps die er geen hebben
   is **uitdrukkelijk niet gedaan**.

**Rest-_exception (gedocumenteerd):** MarwanaCraft game-loop is
content-animation (gameplay), geen UI-motion — reduced-motion
applyt niet op game-visuals. Whiteboard WebView2-canvas animaties
leven in het web-pad; die respecteren de Tk-preference niet
(platform-grens, documenteer).

## Acceptatie-status per spec §4

| Criterium | Status |
|---|---|
| Elke app heeft gedocumenteerdedd motion-status | ✅ deze tabel |
| Geen app bypassed reduced-motion silent | ✅ verified — geen bypass-code gevonden |
| Shared functionaliteit waar passend | ✅ 8 apps + panels + windows |
| Gespecialiseerde animaties respecteren preference | ✅ animated_hover/design + window fade |
| Geen animaties toegevoegd voor adoptie | ✅ geen nieuwe animaties |

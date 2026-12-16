# F-16 Finding — Revalidatie

## Oorspronkelijke bevinding (CLASSROOM_UX_AUDIT, C-04)

> "fullscreen_start op prep-apps (Teaching Library, Lesson Planner)
> feels heavy" — ernst P3.

Context: `fullscreen_start=True` opent de app-window fullscreen bij
launch. Voor prep-werk (lesvoorbereiding, bibliotheek) is fullscreen
misschien niet de gewenste modus — "feels heavy" = perceptueel,
geen gemeten startup-kosten.

## Huidige classificatie

**ACCEPTED-PRODUCT-DECISION** — de flag is een per-app UX-keuze.
Fullscreen-maximalisatie kost de app-constructor geen extra werk
(`maximize_window` via `after_idle` ná window-aanmaak); het "weight"
zit in de app-construction zelf, niet in de flag.

## Lazy-load-premisse: verworpen met bewijs

De increment spec veronderstelt "fullscreen startup initializes
unnecessary components". Werkelijk:

1. **Desktop-startup initialiseert géén apps.** `ui/desktop.py`
   constructeert widgets/taskbar/notification-center; app-windows
   ontstaan alleen na een click.
2. **App-modules importeren lazy.** `_lazy()` in app_registry lost
   `importlib.import_module` + `getattr` pas bij eerste call op.
   Vroeger importeerde de registry ~25 app/ui-modules eager bij boot
   (psutil, PIL, Connected-stack) — dat is al gefixt (docstring:
   "Defer an app module's import until the app is actually launched").
3. **fullscreen_start is geen init-pad.** Het is een boolean op
   AppDefinition → one-shot `_pending_fullscreen` → `maximize_window`
   ná `register_window`. Geen imports, geen prefetch, geen callbacks.

## Wat blijft (eerlijk)

- "Feels heavy" kan nog steeds kloppen als *perceptie*: fullscreen
  Teaching Library/Lesson Planner tonen méér chrome dan nodig voor
  prep-werk. Oplossing = flag weghalen of per-app instellen —
  **productbeslissing**, geen defect.
- App-launch latency zelf is niet gemeten in deze increment
  (spec: geen onnodige launches; de win is hypothetisch klein —
  `after_idle` maximalisatie is niet de bottleneck).

# Increment 5.10 — F-16 Fullscreen Startup & Lazy-Load Audit

**Datum:** 2026-12-04 · **Type:** audit + gerichte verificatie · **Code-wijzigingen:** geen productcode

## Kernconclusie

F-16 (oorspronkelijk C-04, P3) is **geen startup-defect**. De lazy-load
infrastructuur bestaat al: `core/app_registry.py::_lazy` defert de
import van élke app-module tot de eerste launch; de desktop opent apps
uitsluitend via `registry.launch()` in click/command-handlers. Er is
niets om te optimaliseren — de "fullscreen_start feels heavy"-bevinding
is een **productbeslissing over window-modus** (welke apps fullscreen
horen te openen), geen lazy-load-probleem.

## Evidence

- `app_registry.py`: 29/29 AppDefinitions gebruiken `A()` → `_lazy()`
  → `importlib.import_module` pas bij call; import-fout wordt als
  messagebox op launch-time gesurfaced i.p.v. startup te killen.
- `ui/desktop.py`: alle `registry.launch`-sites zitten in
  `command=`/`lambda`-handlers of helper-methoden die daaraan gebonden
  zijn; géén app-construction tijdens desktop-init.
- `core/window_manager.py`: `_pending_fullscreen` is one-shot —
  geconsumeerd door `register_window` en in `finally` gereset.
- Startup-bottleneck blijft de ~9.5s Signature Boot-animatie
  (5.6/5.7-benchmarks) — geen app-init in die fase.

## Beslissing per spec §5

> "If no safe optimization is justified, document that finding rather
> than manufacturing a code change."

→ **Geen code-wijziging.** Alle lazy-load-candidates zijn al lazy.
De enige open vraag is of `fullscreen_start=True` op prep-apps
(Teaching Library, Lesson Planner) de juiste UX is — dat is een
productkeuze (welke window-modus), geen engineering-fix.

## Deliverables

- `tools/test_fullscreen_lazyload_510.py` — 6/6 groen
- Regression: startup 5.6/5.7 + consistency 5.9 suites (zie TEST_RESULTS)
- 12-docs package + register update

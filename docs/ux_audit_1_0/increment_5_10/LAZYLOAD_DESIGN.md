# Lazy-Load Design — beslissing: GEEN IMPLEMENTATIE

Spec §5: implementeer lazy loading alleen als meting +
dependency-analyse het rechtvaardigen; anders documenteren.

## Waarom geen implementatie

1. **Geen gemeten startup-kosten te verschuiven.** App-init
   gebeurt niet tijdens desktop-startup; er is geen synchron
   pad om te deferen.
2. **Lazy-pad bestaat al.** `_lazy()` dekt alle 29 apps; een
   tweede mechanisme zou duplicatie zijn.
3. **Fullscreen_maximalisatie is al deferred** (`after_idle`
   post-`register_window`) — het enige "late"-werk aan de
   fullscreen-kant is al lazy-by-design.
4. **Risico > win.** Elk extra deferred-init introduceert
   exactly-once/race/shutdown-afhankelijkheden voor ~0 gain.

## Wat NIET is gedaan (en waarom)

- Geen app-prewarm/thread-pool: verschuift import-cost naar
  first-click, wint niets meetbaars.
- Geen registry-split (core vs deferred defs): registreren is
  al cheap (dataclass + lambda).
- Geen Signature Boot-wijziging: productbeslissing (5.7).
- Geen `fullscreen_start`-flags gewijzigd: productUX-keuze (C-04).

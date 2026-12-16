# Performance Comparison — eerlijk

## Nul delta

Geen productcode gewijzigd → geen startup- of launch-prestatie
gewijzigd. De audit is een *bevestiging* dat de bestaande lazy-load
al correct is.

## Referentie (5.6/5.7, warm frozen exe)

- Stale beta.2.1: mediaan 14.158s
- Current dirty-tree: mediaan 11.464s
- Dominant: ~9.5s Signature Boot (productbeslissing)

## Wat de audit uitsloot als "winst"

- App-prewarm bij boot: zou import-cost verplaatsen naar
  first-click zonder meetbare desktop-ready-winst.
- Registry-split: registreren is al cheap.
- Fullscreen-flag removal:  perceptie hooguit, ~0ms.

## Conclusie

Startup-prestatie wordt beheerst door Signature Boot-duur +
emulatie-architectuur (x64 onder Prism) — geen lazy-load-win
beschikbaar binnen veilige scope.

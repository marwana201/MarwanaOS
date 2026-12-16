# GUI_VERIFICATION — Increment 3.6

## Status: **NIET uitgevoerd** (eerlijk)

- De change is policy-only in `notify()`; er is geen nieuwe UI.
  Visueel risico is structureel nihil — de toast-kaart is
  byte-identieke, eerder geteste code.
- Live verificatie zou echte notificaties op de **echte** desktop
  van de gebruiker genereren + les-contextRequires een echte
  LessonController-sessie — spec §11 verbiedt disruptieve echte
  meldingen en permanente config-wijzigingen.
- `MARWANAOS_DATA_DIR`-isolatie dekt Python-state maar niet de
  marquee Tk-desktop die de toast-laag bezit.

## Wat WEL is geverifieerd

- **Policy end-to-end** in `notify()`: 14 tests met echte
  service-singleton, echte history-persistentie (temp file),
  echte toast-listener — alleen de les-context is gemockt
  (juist: die is read-only facade).
- **Floor-combinatie** met presentation/focus via gemockte
  `get_controller` — ergste-wint bewezen.
- **Opt-out pad** via config — exacte pre-3.6 terugkeer.
- **Settings-UI** is additive switch_row met bestaande
  save_notif_settings — pattern identiek aan 8 buren.
- **Locales** JSON-geldig, beide talen.

## Handmatige acceptatie-checklist

1. Settings → Meldingen → "Minder meldingen tijdens lessen" staat
   AAN (default).
2. Les starten via MarwanaAI (ACTIVE) → laat een ordinary
   notificatieLosschieten (bv. agenda) → géén toast, wél in
   meldingscentrum.
3. HIGH/CRITICAL (update/security) → toast verschijnt gewoon.
4. Les pauzeren → ordinary toast verschijnt weer direct.
5. Les beëindigen → normale notificaties, geen burst van oude.
6. Toggle in Settings uit → tijdens les ordinary toasts weer
   zichtbaar; toggle aan → weer gedempt.
7. Presentation Mode + les → alleen critical-toasts (3.3+wins).
8. Meldingscentrum toont suppressed items (history intact).

## Conclusie

**Niet GUI-verified.** Policy is exhaustief headless getest;
visuele acceptatie vereist de checklist. Geen valse claim.

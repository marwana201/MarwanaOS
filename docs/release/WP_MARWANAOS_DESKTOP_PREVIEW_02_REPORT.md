# WP-MARWANAOS-DESKTOP-PREVIEW-02 · Report

## FASE 1 — Root cause identieke EN/NL captures: **GEÏDENTIFICEERD**

**Niet** een i18n-defect. Bewijs:
- `tr()` geverifieerd in beide talen: `dl.clock` → "Time & date"/"Tijd & datum"; `greet.afternoon` → "Good afternoon"/"Goedemiddag".
- `core/i18n.py`: `get_active_language()` leest config bij elke call; catalogs per taal gecachet; geen `set_language` nodig.
- **`desktop_layout.widgets: []` in `marwanaos.json`** — de desktop bevat **nul geplaatste widgets**. De shell toont alleen wallpaper + klok + greeting.
- De greeting is account-gebonden (`display_name_for` → lege naam zonder login) en de zichtbare clock is taalneutraal → identieke pixels zijn **verwacht bij een lege widget-state**.
- Echte i18n-bewijs vereist applicatievensters (zie FASE 2).

**Fix:** geen code-fix nodig; niet-kritiek. Optioneel: preview-docs kunnen een widget-placeholder-screenshot overwegen, of de shell-toestand documenteren als "sparse by design".

## FASE 2 — Applicatievensters
- Preview-exe (`dist_preview/MarwanaOS/MarwanaOS.exe`, pid 11444) draait; Shell normal, RecommendationPanel ready.
- SendKeys-automatisering (Alt+a → "instellingen" → Enter) was **onbetrouwbaar** — geen Settings-venster bevestigd.
- Een "MarwanAI (1280×800)"-venster werd fleeting vastgelegd (`any_win00_MarwanAI.png` in `%TEMP%\mos_shots`) maar herkomst (preview-exe vs stale proces) **niet bevestigd** — niet geaccepteerd als evidence.
- Weergeven apps: alleen desktop shell. **Overige 6 shots: NOT CAPTURED.**

## FASE 3 — Functionele walkthrough
| Surface | Status |
|---|---|
| MarwanaOS.exe boot | **PASS** |
| MarwanAI / Whiteboard / Math Studio / Connected / Settings / Feedback | **NOT RUN** (vensters niet geopend) |

## FASE 4 — Taalpersistentie
- Config `language` verschijnt correct over exe-herstarts (`en`→`nl` geverifieerd via relaunch van preview-build).
- UI-level taalwissel + behoud: **NOT RUN**.

## FASE 5 — Distributie
Bestaand: `dist_preview/` map (MarwanaOS/, MarwanaOS-Updater/, MarwanaOS-Whiteboard/ + SHA256SUMS.txt, INSTALL.md, LICENSE, RELEASE_NOTES.md). Portable-ZIP / installer niet opnieuw gegenereerd deze fase. Niets gepubliceerd.

## FASE 6 — Screenshots (`docs/release/desktop_preview_screenshots/`)
- `en/desktop_shell.png` — preview-exe, EN config
- `nl/desktop_shell.png` — preview-exe, NL config (byte-identiek aan EN — zie FASE 1)
- Geen app-venster-screenshots vastgelegd.

## Beperkingen
1. Geen automáticovening van app-vensters — trustworthy screenshots vereisen handmatige opening of UI-automatisering.
2. pytest nog steeds afwezig → regressies NOT RUN.
3. `widgets: []` betekent dat de shell-screenshot een minimale staat toont; voor promotiemateriaal zijn app-shots vereist.

## Oordeel: **GO WITH LIMITATIONS**
Preview-build is echt en werkt; i18n-infrastructuur is correct (geen gap); maar de functionele walkthrough en 6/7 screenshots ontbreken — niet Suitable als definitief promotiemateriaal zonder aanvulling.

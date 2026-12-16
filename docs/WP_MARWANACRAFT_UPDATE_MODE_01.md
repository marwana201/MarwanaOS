# WP-MARWANACRAFT-UPDATE-MODE-01
## MarwanaCraft Enhanced + Update Game Mode — Implementatierapport

**Status:** GEÏMPLEMENTEER + GETEST
**Datum:** 2026-12-13
**Scope:**.game enhancement, Update Game Mode-integratie, 10–20s-regel, shutdown/herstel, tests.

---

## 1. Architectuuraudit (FASE 1)

### Bestaande staat (vóór deze fase)

| Component | Bevinding |
|---|---|
| `apps/marwanacraft/game.py` | Pygame 2D-blockgame: 5 blokken, 180×60 wereld, mine/build/hotbar, `world.json` save (v1), geen menu's, geen geluid, geen doel. |
| `apps/marwanacraft/launcher.py` | Één-proces-bescherming + `python -m apps.marwanacraft.game` (dev) of `MarwanaOS.exe --marwanacraft` (frozen). |
| `main.py` | `--marwanacraft` flag → `game.run()`; single-instance mutex wordt overgeslagen (check vóór mutex). |
| `core/app_registry.py` | MarwanaCraft registered als `hidden=True` app; launch via launcher. |
| `core/auto_update.py` | `AutoUpdateService.install_update()` → staged `MarwanaOS-Updater.exe` + args (`--parent-pid`, `--manifest-url`, `--current-version`) → caller `app.destroy()` na 800ms. |
| `updater_app.py` | Standalone updater-proces; her-verifieert manifest zelf; bouwt `UpdateEngine`. |
| `updater/orchestrator.py` | `UpdateEngine.run()`: newer_than → download → SHA-256 → extract+versie → **wacht parent-pid** → backup → dir-swap → post-verify → relaunch+boot-marker → rollback bij fout. Fully injectable (`download_fn`, `launch_fn`, `sleep_fn`). |
| Opslag | `APP_DATA_DIR/MarwanaCraft/world.json` — **buiten** de installatiemap → overleeft updates automatisch. |

### Gatevaststellingen

- De game is in frozen builds al gebundeld (`collect_submodules('apps')` in `MarwanaOS.spec`) — `MarwanaOS.exe --marwanacraft` werkt zonder extra packaging.
- De updater wacht AL revers de parent-pid exit vóór file-operaties; de download+verificatie-fase is de "veilige wachtfase" waarin gesport kan worden.
- `UpdateEngine` was al designed voor dependency injection → craft-hooks toe te voegen zonder architectuurbreuk.

---

## 2. MarwanaCraft Enhanced (FASE 2)

`apps/marwanacraft/game.py` is volledig herschreven (±950 → ±1290 regels). Bestaande mechanica (physics, collision, reach, hotbar-logica) is behouden; save-formaat upgraded naar **v2** met backward-compatible v1-load.

### Nieuwe gameplay

- **10 blokken** (was 5): Gras, Aarde, Steen, Hout, Bladeren, **Glas, Baksteen, Steenkool-erts, Lamp, Zand**. Hotbar 5→10 slots (toetsen 1–0 + muiswiel).
- **Voorgedefinieerde blok-surfaces**: elk bloktype wordt één keer gerenderd naar een TILE×TILE surface met detail (grass-strook, bark-lines, brick-mortar, ore-klontjes, glass-tint) → snellere `blit`-rendering én beter uiterlijk.
- **Grotten**: 26 willekeurige gewelven onder het oppervlak (seeded).
- **Erts-enen**: steenkool-aren in de diepte.
- **Decoratie**: bloemetjes (rood/geel) en gras-plukjes op gras — apart decor-laag, niet solid, wordt opgeslagen.
- **Edelstenen**: collectibles die op het oppervlak spawnen (max 4, respawn 9s); oprapen → teller + debris-partikels.
- **Debris-partikels** bij mijnen/builden (cap 300).
- **Dagcyclus**: 5-minuten dag, sky-lerp zonsondergang↔nacht, sterren, zon/maan-boog, wolken dimmen.
- **Nacht-verlichting**: lampen zenden additief radiaal glow uit + globale night-dim overlay.
- **Speler-animatie**: loop-been-swing, springpose, arm, haar-aan-zij.
- **Menu's**: hoofdmenu (Verder spelen / Nieuwe wereld / Afsluiten) en pauzemenu (Hervatten / Opslaan / Nieuwe wereld / Hoofdmenu / Afsluiten) — muis-klikbaar, getekend in pygame.
- **Autosave** elke 30s in play-state + save bij elke exit-route.
- **Procedurele audio**: `pygame.mixer` met gesynthetiseerde tones (jump/mine/place/gem/click) — geen externe bestanden; `_AUDIO_OK`-guard.
- **Update Game Mode hints**: `MARWANACRAFT_UPDATE_MODE=1` → HUD-toast dat de game vanzelf sluit.

### Bewaar GARANDISEEDE compatibiliteit

- `world.json` v1-bestanden laden gewoon (decor/gems defaulten leeg).
- Spawn-logica zoekt een heldere kolom (geen stam/blad-in-spawn).
- Geen internet, geen accounts, geen ads — offline, lightweight (alleen `blit` van surfaces + ≤300 partikels).

---

## 3. Update Game Mode (FASE 3)

### Communicatie

Filesystem-IPC (geen pipes/sockets —simpel, testbaar, crash-safe):

- Updater schrijft `work_root/craft-close-<stamp>.flag` met `"close"`.
- Game pollt `MARWANACRAFT_CLOSE_FLAG` elke ~20 frames → `save_world()` → `pygame.quit()` → exit 0.
- Updater-mechanismen: `_wait_craft_exit` (bounded poll) → `_terminate_process` (terminate→kill→verify) → bij onmogelijkheid `UpdateEngineError` **vóór** file-operaties.

### Sequentie

```
updater_app.py --marwanacraft (default; --no-marwanacraft opt-out)
  └─ UpdateEngine.run()
       1. newer_than-check (manifest allreeds geverifieerd door provider)
       2. _start_craft(stamp)          ← game + flag-pad + extra_seconds gerold
       3. download → SHA-256 → extract → versie-controle
       4. _finish_craft(craft)         ← "klaar voor installatie"
            a. craft leeft? → sleep(extra 10–20s)   [VEILIGE fase]
            b. craft nog steeds levend? → close-flag schrijven
            c. _wait_craft_exit(20s) → terminate/kill → doodbevestiging
            d. doodbevestiging mislukt → UpdateEngineError (abort pre-swap)
       5. _wait_for_pid_exit(parent_pid)   [ongewijzigd]
       6. backup → dir-swap → post-verify → relaunch+boot-marker → rollback
```

- **Game CLOSED vóór** parent-wacht en swap → game-exe kan het install-dir niet blokkeren; world.json ligt in APP_DATA_DIR (buiten install).
- **Craft crash/early-quit** → `_craft_alive()` false → stap 4 skipped → normale update.
- **Craft launch faalt** (pygame missing, Popen error) → `_start_craft` → None → regulier update.
- **Download/verify faalt** → except → `_abort_craft` (flag + 3s wait + terminate, best-effort) → rollback → install onaangeroerd.

### Wiring

- `updater_app.py`: `--marwanacraft` (default True) / `--no-marwanacraft` → `craft_mode` engine-kwarg.
- `core/auto_update.py` `install_update()`: leest `updates.craft_game` config (default True) → appende `--no-marwanacraft` indien disabled.

---


## 4. De 10–20 seconden-regel (FASE 4)

| Vereiste | Implementatie | Bewijs |
|---|---|---|
| 10–20s bij start Update Game Mode bepaald | `_start_craft`: `craft_rng.uniform(10, 20)` → `session.extra_seconds` | test: `test_craft_session_extra_rolled_at_start` |
| Alleen als game daadwerkelijk speelt | `_finish_craft` checked `_craft_alive()` vóór én ná de sleep | test: `test_user_quits_early_no_extra_wait` |
| Geen extra tijd als game niet draait | early-return in `_finish_craft` | test: `test_game_crash_during_download_proceeds` |
| UserQuit → niet volledig opbruiken | sleep happens, daarna alive-check → flag pas als nog levend | test: craft_close-flow |
| Alleen in veilige fase | sleep pas ná download+SHA+extract+versie, vóór parent-wacht/swap | code: `run()` stap 4 |
| Nooit checks/validatie vertragen | placement ná álle verificatie | code review |
| Nooitpercentage vervalsen | geen progress-meldingadjustment | n.v.t. |

**GEMETEN**: `test_extra_time_within_10_to_20_bounds` — geslapen waarde in [10,20]; `test_craft_plays_during_download_and_gets_extra_time` — `craft` precedes `download` in `order`.

---

## 5. Afsluiten en herstel (FASE 5)

| Scenario | Gedrag |
|---|---|
| Veilige world-opslag | `save_world()` op: close-flag, ESC/QUIT, pauze-"Opslaan"/"Hoofdmenu"/"Afsluiten", autosave 30s, `new_game` |
| Nette shutdown | flag → save → `pygame.quit()` → exit 0; updater `_wait_craft_exit` bounded 20s |
| Game reageert niet | `_terminate_process` (terminate→kill→poll-verify) |
| Kill ook mislukt | `UpdateEngineError` → abort **vóór** swap → install intact |
| Game crasht | `poll()` non-None → craft genegeerd → update loopt gewoon door |
| Update faalt | `_abort_craft` best-effort close; rollback ongewijzigd |
| Geen achterblijvende processen | craft altijd `<` swap; `_single_instance` van updater ongewijzigd |
| Update zónder craft | `craft_mode=False` / launch-fail → identiek aan oud pad |
| Bestaande werelden | v1-load compatibel; SAVE_FILE onaangeroerd door updater |

---

## 6. Testresultaten (FASE 6)

### Nieuwe tests

`tools/test_update_game_mode.py` — **10/10 PASS** (8.8s):

1. `test_craft_plays_during_download_and_gets_extra_time` — craft→download→relaunch order, 10s extra sleep, flag-file, exit, update OK.
2. `test_extra_time_within_10_to_20_bounds` — random.Random(1234) → extra ∈ [10,20].
3. `test_craft_mode_disabled_runs_normally` — geen craft, geen extra sleep.
4. `test_craft_launch_failure_falls_back` — None → regulier.
5. `test_user_quits_early_no_extra_wait` — al_dead → geen extra, geen flag.
6. `test_game_crash_during_download_proceeds` — crash mid-download → update OK.
7. `test_stubborn_game_aborts_before_file_changes` — kill-fail → abort, install v1.0.0-beta.1 intact, geen relaunch.
8. `test_download_failure_aborts_craft_cleanly` — game netjes gestopt, update gefaald.
9. `test_craft_launches_before_download` — order-assert.
10. `test_craft_session_extra_rolled_at_start` — session.extra_seconds ∈ [10,20].

`tools/test_marwanacraft.py` — uitgebreid (v2 roundtrip + decorations + v1-load + close_requested) — **PASS**.

### Bestaande regressie

- `tools/test_update_engine.py` + `test_update_foundation.py` + `test_update_status.py` + `test_auto_update_runtime.py`: **87/87 PASS**.
- `updater_app.py --help` — `--marwanacraft`/`--no-marwanacraft` correct.

### NIET geteste scenario's (eerlijk gelabeld)

- Fysieke frozen `MarwanaOS-Updater.exe` run met echte game-launch — **NIET GETEST** (vereist gebouwde distributie; `dist/` executable is voor testdoeleinden verboden).
- Echte pygame-game Closing via flag in een draaiende updater — **NIET GETEST** end-to-end; de mechaniek is unit-getest (CraftProcess simuleert flag-close realistisch).
- Preview-sleepFn is no-op → reële 10–20s wachttijd is in testsinstantané; de sleep-call is wel vastgelegd.

---

## 7. Gewijzigde/nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `apps/marwanacraft/game.py` | **Volledige rewrite** — gameplay, menus, save v2, close-flag, autosave, audio |
| `updater/orchestrator.py` | `_CraftSession`, craft-launch/finish/abort, `craft_mode` e.a. kwargs, `run()`-integratie |
| `updater_app.py` | `--marwanacraft`/`--no-marwanacraft` args → `craft_mode` |
| `core/auto_update.py` | `install_update()` leest `updates.craft_game` config → flag |
| `tools/test_update_game_mode.py` | **Nieuw** — 10 craft-tests |
| `tools/test_marwanacraft.py` | uitgebreid — v2/decor/v1/close_requested |
| `docs/_craft_shots/*.png` | 4 screenshots (menu, day, night, pause) |

Geen wijzigingen aan: `launcher.py`, `main.py`, `app_registry.py`, updater-beveiliging (integrity/manifest/rollback ongewijzigd).

---

## 8. Screenshots

`docs/_craft_shots/`: `01_menu.png`, `02_play_day.png`, `03_play_night.png`, `04_pause.png` — gerenderd via dummy-driver (echte pixels, 700–1200 kleuren per frame).

---

## 9. Rest-risico's

1. **Frozen end-to-end** niet getest — bij de eerstvolgende echte update-run valideren dat `MarwanaOS.exe --marwanacraft` in de install-dir correct launch (pygame is gebundeld; `--marwanacraft` skipping mutex is code-verified).
2. **Craft close-timeout 20s** is een afweging: gamer die niet ert wordt na 20s hard gekilld; world is_autosave'd dus Proceedings is≤30s oud. Acceptabel.
3. **`_abort_craft` wacht max ~5s** bij update-falen — bounded, niet-blokkerend voor de foutafhandeling.
4. **Day-cycle tint** is cosmetisch; lamp-glow tekent per-zichtbare-lamp `glow.copy()` — bij extreme lamp-dichtheid (speler-built) kan dat_costbar zijn; praktisch irrelevant (weinig lamps, UPDATE_MODE-sessies kort).
5. Config-sleutel `updates.craft_game` heeft (nog) geen UI-toggle — default True; opt-out via configbestand of `--no-marwanacraft`.

---

## 10. Advies t.o.v. MarwanaOS 1.0.0

**GESCHIKT**, met één voorwaarde:

- De updater-keten is backward-compatible: `craft_mode` default True in `updater_app.py`, maar elke craft-failure degradeert stilletjes naar het bewährte pad. Bestaande update-tests (87) onaangeroerd.
- **Voorwaarde**: één reale frozen-build update-run valideren (of een test met frozen exe) om de `--marwanacraft` launch in een echte distributie te bevestigen — CODE-VERIFIED maar NIET runtime-GEMETEN.
- Optioneel (niet-blocking): settings-UI toggle voor `updates.craft_game`.

**Eindoordeel**: updates voelen niet langer als wachten — de download+tijd die toch al nodig is, wordt speeltijd; de install zelf wordt met max ~20s+nette game-shutdown verlengd, estrict binnen de veilige fase.

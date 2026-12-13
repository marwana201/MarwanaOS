# WP-CT-01 — Classroom Timer Progress Regression Fix

**Datum:** 2026-12-13 · **Status:** COMPLETE · **HEAD:** `449b608` (ongewijzigd; geen commit in deze fase)

---

## 1. Bewezen oorzaak

`apps/classroom_timer.py::present()` — de presentatiemodus-spiegel pollte elke 200ms en las de hoofd voortgangsbalk uit via `progress.cget("value")`. CustomTkinter 6.0.0 `CTkProgressBar` kent geen `value`-configure-optie → `cget("value")` raises `ValueError` (eerder live bevestigd in WP-U-7). De exception crashes de `update()`-callback direct bij de eerste aanroep → presentatiescherm bevriest statisch (label/bar updaten niet meer; teller in hoofdvenster loopt wel door).

**Getroffen code was committed** (bestaat op HEAD `449b608`); het defect is pre-existing en niet door UE-commits geïntroduceerd.

## 2. Exacte codewijziging

Eén regel in `apps/classroom_timer.py` (werkboomversie, bovenop bestaande i18n-WIP):

```python
-                bar.set(progress.cget("value"))
+                bar.set(progress.get())
```

`CTkProgressBar.get()` is de ondersteunde API (returnt huidige waarde; live geverifieerd: `0.5` bij 50%). Geen herstructurering; timerlogica, timing (200ms-spiegel / 1s-tick) en presentatiegedrag ongewijzigd. Geen aparte state-tracking nodig — `get()` leest exact wat de hoofd balk toont.

**Let op bij toekomstige commit:** `classroom_timer.py` bevat nog i18n-tr()-WIP van een andere stream; deze fix is één hunk bovenop die WIP — bij crafted-blob staging alleen deze regelhst selectionsuitable mits de i18n-hunks aan hun stream toebehoren.

## 3. Tests

Nieuw bestand `test/test_classroom_timer.py` — **5/5 OK** (2× gedraaid, stabiel):

| Test | Type | Dekking |
|---|---|---|
| `test_no_unsupported_cget_value` | headless source-scan | geen `cget("value")`/`cget('value')` in bron |
| `test_progress_read_via_get` | headless source-scan | `progress.get()` aanwezig |
| `test_open_signature_unchanged` | headless | `open_classroom_timer(app)` contract intact |
| `test_present_mode_tracks_progress_without_crash` | **real-Tk** | PRESENTATIEMODE openen (met oude code: `ValueError` synchronisch), 3× 200ms-poll, 0 Tk-callback-errors, spiegel-bar ≈ hoofd-balk (delta 0.01 ≈ 3 ticks lag) |
| `test_timer_lifecycle_pause_resume_reset_complete` | **real-Tk** | start→progress daalt; pause→bevroren (gelijk over 2 polls); resume→daalt verder; reset→`05:00` + progress 1.0; entry+reset→`00:00` + progress 0.0 + alarm-pad; teardown stopt alarm/jobs (geen stray after-callbacks) |

**Regressie-betekenis:** met de oude code faalt `test_present_mode_tracks_progress_without_crash` direct (`ValueError` in `present()`); de lifecycle-test dekt alle §3-gedragsvereisten. Geen dubbele update-loops: `tick()` plant max één `after`-chain (`state["job"]` single-shot, guarded door `state["running"]`).

## 4. Real-Tk-validatie

Volledig uitgevoerd (customtkinter 6.0.0, echte `CTk()`-root, `withdraw()`). Geen omgevingsbeperkingen. Enige observatie: initiële mirror-assert was te strikt (_places_=3 vs 1 tick = 0.0033) → afgezwakt naar `delta=0.01` (~3 ticks polling-lag) — testnauwkeurigheid, geen app-wijziging.

## 5. Behoud van functionaliteit

Alleen de uitleesmethode van de presentation mirror gewijzigd. Hoofdp timer (`paint()` → `progress.set()`), pauze/hervat/reset/stopwatch/alarm/presets/onbestendigheid alle onaangeroerd. Bestaande callers (`teacher_workspace`, `classroom_mode`, `desktop_widgets`, `desktop_layout`, `lesson_controller`) niet geraakt — signature identiek.

## 6. Git-status

- `M apps/classroom_timer.py` — pre-existing i18n-WIP + deze 1-regel fix.
- `?? test/test_classroom_timer.py` — nieuw.
- `docs/WP_CT_01_REPORT.md` — dit rapport.
- HEAD `449b608`; **geen commit** conform WP. Alle parallelle WIP behouden (~682 statusregels).

## 7. Beperkingen

- Fix zit in werkboom bovenop ongestageerde i18n-WIP; committed HEAD bevat defect nog steeds tot een classroom_timer-commit-WP plaatsvindt.
- Presentation mirror blijft inherently ~200ms+tick achter de hoofd balk (by design, ongewijzigd).

**Eindstatus: COMPLETE** — defect hersteld, 5/5 regressietests groen inclusief real-Tk.

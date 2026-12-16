# MANUAL ACCEPTANCE CHECKLIST — Classroom UX
## Samsung Galaxy Book4 Edge · native ARM64 · Win11 build 26300

**Voor:** de gebruiker (Devin kan GUI-interactie niet uitvoeren —
geen screenshots, geen widget-driving, geen echte desktop).
**Duur:** ~30–45 min. **Dataveiligheid:** alleen disposable
testdocumenten; geen user-bestanden overschrijven; config-
wijzigingen restore(n).

> Gebaseerd op de huidige implementatie (3.1–3.8) en de checklists
> in `increment_3_7/` + `increment_3_8/`. Statussen:
> PASS / FAIL / BLOCKED / PENDING-USER / NOT-APPLICABLE.

---

## VOORBEREIDING (1 min)

- [ ] MarwanaOS **niet** al draaiend (geen dubbele instantie —
      mutex Protected). Task Manager → geen `python.exe` van
      MarwanaOS.
- [ ] Screenshot-tool klaar (Win+Shift+S).
- [ ] Testles-tekst klaar, bv.: *"Geef een les over breuken
      optellen voor havo 3, 45 minuten."*
- [ ] Bepaal je huidige desktop-layout (voor restore-check).

---

## TEST 1 — CLASSROOM HOME

1. MarwanaOS normaal starten → desktop laadt, widgets zichtbaar.
2. Desktop-layoutkeuze → **Classroom**-preset activeren.
3. Controleer `Lesstatus`-widget:
   - [ ] Verschijnt, tekst leesbaar, overlapt geen content
   - [ ] Toont eerlijke status ("Geen les actief" oid)
   - [ ] Geen flicker/polling-artefacten
4. Preset terug naar vorige layout → layout hersteld,
   widget weg, geen duplicaten.
5. Widget-acties (indien actief): Pauzeren/Hervatten-knoppen
   discoverable en functioneel.

**Verwacht:** compact, Calm, geen dashboard-clutter.
**Leg vast:** screenshots van widget in idle + active-les-state.

## TEST 2 — LESSON LIFECYCLE

Gebruik de testles-tekst via MarwanaAI of les-planner:

1. Les **voorbereiden** → status PREPARING (widget updatet).
2. Les **starten** → ACTIVE; widget toont lopende les.
3. **Pauzeren** (widget-knop of lifecycle) → PAUSED; widget
   updatet; Floor daalt (ordinary toastsAllowed).
4. **Hervatten** → ACTIVE; Floor weer high.
5. Les **beëindigen** via ondersteunde workflow → IDLE;
   widget terug naar "geen les"; géén stale-state.

**Verwacht:** elke transitie reflecteert direct in widget +
notification-floor. Geen tweede les-sessie forceren.
**Leg vast:** screenshot widget per state (preparing/active/
paused/idle).

## TEST 3 — FOCUS MODE

1. Open 2–3 apps (bv. Notities + Whiteboard).
2. Focus Mode betreden → widgets verborgen, windows bruikbaar.
3. Wissel tussen apps → focus werkt, geen focus-steal.
4. Genereer een **ordinary** notificatie (bv. agenda-test) →
   toast suppressed (HIGH+_floor).
5. Focus Mode verlaten → widgets terug, windows/herstel correct,
   géén burst van oude toasts.

**Verwacht:**/windows +groottes hersteld; taskbar
gebruiksbaar; HIGH+ toast komt door.
**Leg vast:** screenshot focus-mode + exit-herstel.

## TEST 4 — PRESENTATION MODE

1. Open disposable doc (bv. Whiteboard-test of PDF).
2. Presentation Mode betreden met dat window als target →
   target volledig, overig geminimaliseerd/verborgen, widgets weg.
3. Taskbar: optioneel togglebaar — controleer het?
4. Genereer ordinary + **CRITICAL** test-notificatie → alleen
   critical toast verschijnt.
5. Sluit/Verlaat Presentation → alles hersteld, desktop bruikbaar.

**Verwacht:** CRITICAL-only; geen tweede renderer; target correct.
**Leg vast:** screenshot presentation + critical-toast.

## TEST 5 — NOTIFICATIONS

| Situatie | Verwacht |
|---|---|
| Normale desktop | ordinary toast verschijnt |
| Preparing les | ordinary geminimaliseerd |
| **Active les** | ordinary suppressed; HIGH/CRITICAL door |
| Paused les | ordinary terug zichtbaar |
| Focus Mode | HIGH+ only |
| Presentation | CRITICAL only |
| `classroom_quiet` uit | pre-3.6 gedrag |
| Les beëindigd | normale meldingen, géén burst |

Extra checks:
- [ ] `app_filters` uit voor test-app → toast suppressed,
      history blijft (3.8-fix).
- [ ] Meldingscentrum toont suppressed items.
- [ ] Geen duplicaten, geen storm na mode-exit.
- [ ] Settings → "Minder meldingen tijdens lessen" toggle werkt
      + persist na herstart.

**Leg vast:** screenshot toast tijdens active les + history.

## TEST 6 — MATH STUDIO ↔ WHITEBOARD

1. Math Studio → **nieuw** testdocument (nooit user-doc).
2. Voeg content toe: breuk, machtsverheffing, wortel, vgelijking,
   Griekse symbolen, meerdere items.
3. "Verstuur naar Whiteboard" → **preview** inspecteren
   (items/titel/aantal).
4. **Annuleren** → verifieer: geen nieuw whiteboard-doc,
   geen wijziging in bron.
5. Opnieuw → **Bevestigen** → whiteboard opent **nieuw**
   document met items.
6. Controleer: wiskunde correct, bestaande whiteboard-docs
   onaangeroerd, Math Studio-bron intact.

**Verwacht:** preview duidelijk, confirm vereist, insert=nieuw.
**Leg vast:** screenshots preview + whiteboard-result.

## TEST 7 — DISPLAY & VISUAL QUALITY

Op 1920×1080 (huidige Windows-schaal — **niet** wijzigen):

- [ ] Tekst leesbaar in widget/toast/dialogen
- [ ] Toast-positie (top-right default) overlapt geen les-content
- [ ] Widget-positie overlapt geen windows
- [ ] Whiteboard-canvas + Math Studio rendering correct
- [ ] Contrast + focus-states zichtbaar
- [ ] Elegant Floating Glass: calm, geen over-the-top glow/cyan

**Leg vast:** screenshots van elke area; defecten → reproduceren
+ severity + screenshot in VISUAL_FINDINGS.

## TEST 8 — SHORT STABILITY CHECK (~10 min)

Volledige flow in één sessie:
Classroom Home → les voorbereiden → Math Studio → transfer →
Focus Mode → exit → Presentation Mode → exit → pauzeer/hervat →
les beëindigen → normale desktop.

Observeer: responsiviteit, geen window-dupes, geen orphaned
windows, geen stale-toasts, geen freezes, nette shutdown.

**Leg vast:** evt. Task Manager (geheugen stabiel?) + screenshots.

---

## NA AFLOOP

- Results invullen in `TEST_RESULTS.md` (PASS/FAIL/BLOCKED/
  PENDING-USER/NOT-APPLICABLE per test).
- Screenshots droppen in `SCREENSHOT_EVIDENCE.md` (paths).
- Defecten → `OPEN_ISSUES.md` met repro + severity.
- Eindrapport → `CLASSROOM_ACCEPTANCE_REPORT.md`.

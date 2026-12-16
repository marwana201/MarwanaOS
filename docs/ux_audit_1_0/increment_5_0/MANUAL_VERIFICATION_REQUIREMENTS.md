# MANUAL_VERIFICATION_REQUIREMENTS — Increment 5.0

## Vereist van de gebruiker (PENDING-USER)

### 1. Classroom GUI-acceptance (primair)
`docs/ux_audit_1_0/classroom_manual_acceptance/` — 8 tests,
~30–45 min, op de Book4 Edge. Ongewijzigd geldig (5.0 raakte
geen classroom-componenten).

### 2. F-03 startup-meting (indien gewenst)
Frozen exe cold/warm-start op de Book4 Edge:
- `Measure-Command { & "dist\MarwanaOS\MarwanaOS.exe" }` of
  in-app timestamp-log (proces-start → window-ready).
- 3× cold + 3× warm, mediaan — zonder desktop-gebruik.
- Let op: opent de echte desktop → kies een ruhig moment.

### 3. F-13 screen-reader (optioneel, platform-limited)
NVDA-test op een paar icon-only buttons (📎/😊/✕) —-bevestigt
dat accessible names ontbreken. Geen framework-wissel.

## Niet vereist / niet mogelijk

- **F-10 whiteboard-geheugen** — platform-cost; alleen
  her-onderzoeken als growth-over-time wordt waargenomen.
- **F-12 touch-targets** — geen touch-digitizer op de
  Book4 Edge; alleen relevant met touch-hardware.
- **Multi-monitor** — geen externe display aanwezig.

## Regels

- Geen actieve MarwanaOS forceren/herstarten.
- Config/documenten restore(n) na test.
- Elke ✅ vereist fysiek bewijs (screenshot of observatie).

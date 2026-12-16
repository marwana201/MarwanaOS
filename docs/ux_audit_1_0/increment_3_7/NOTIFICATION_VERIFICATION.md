# NOTIFICATION_VERIFICATION — Increment 3.7 Phase E

## Wat opfeitelijke ARM64-hardware is geverifieerd

`test_notification_system.py` (8) + `test_classroom_
notifications_36.py` (14) — **22 tests groen op de X1P-42100**:

Volledige gedragsmatrix uit 3.6 is op de echte device gedraaid:

| Context | Floor | Ordinary toast | Important toast | History |
|---|---|---|---|---|
| Normale desktop | low | ✅ | ✅ | ✅ |
| Preparing | normal | alleen low muted | ✅ | ✅ |
| **Active les** | high | ❌ muted | high/critical ✅ | ✅ 4/4 |
| Paused | low | ✅ | ✅ | ✅ |
| Ending/idle | low | ✅ | ✅ | ✅ |
| UNKNOWN/fout | low | ✅ (nooit aannemen) | ✅ | ✅ |
| +Presentation | critical | alleen critical | critical ✅ | ✅ |
| +Focus | high | high+ | high+ ✅ | ✅ |
| classroom_quiet=False | low | ✅ (exact pre-3.6) | ✅ | ✅ |

- **Suppressed ≠ deleted:** history-store precedeert toast-gate —
  `test_active_lesson_suppresses_ordinary_keeps_important` bewijst
  4 records bij 0 toasts.
- **Geen replay/storm:** floor is stateless; mode-exit produceert
  geen burst (getest les-einde→direct normale toast).
- **Geen duplicaten:** `NOTIFICATION_CREATED` per notify() —
  context-wisselingen dupliceren niets.
- **Settings:** `classroom_quiet` default True, reversible,
  `save_notif_settings` persist alleen de toggle.

## app_filters-bevinding (gedocumenteerd, NIET gefixt)

`app_filters` in `notify()` logt wel maar blokkeert **niet** —
pre-existing bug uit 3.6-audit. Op de echte device is dit
**code-bevestigd** (filter-pad is pure Python, arch-onafhankelijk).
Status: **bekend issue, geen nieuwe regressie** — apart gedefinieerd
in ISSUE_REGISTER.md als P3, niet gefixt (spec §11: geen silent fix).

## Wat NIET is geverifieerd (eerlijk)

- Fysieke toast-weergave op het 1920×1080-scherm (positie,
  overlap, animatie) — ToastCard is ongewijzigde code, maar de
  visuele acceptatie is **GUI-only**.
- Windows-notificatie-injectie van échte apps (Outlook etc.) —
  vereist draaiend desktop + echte events.
- `classroom_quiet` persistentie over **echte** herstart — config-
  roundtrip is getest, maar de wizard-herstart is GUI.

**Markering: policy/history/service = VERIFIED op ARM64.
Visuele toast + echte events + restart-persistentie:
NOT GUI-VERIFIED.**

## Handmatige checklist

1. Settings → "Minder meldingen tijdens lessen" = AAN.
2. Actieve les → ordinary notificatie → géén toast, wél
   meldingscentrum.
3. HIGH/CRITICAL → toast verschijnt.
4. Pauzeer les → ordinary toast direct zichtbaar.
5. Beëindig les → normale meldingen, géén burst.
6. Toggle uit → les-suppressie uit; toggle aan → terug.
7. Meldingscentrum toont suppressed items.

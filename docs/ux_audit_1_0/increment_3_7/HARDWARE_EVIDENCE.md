# HARDWARE_EVIDENCE — Increment 3.7 Phase 13

## Wat als "hardware evidence" geldt

Tests die **op de feitelijke Samsung Galaxy Book4 Edge**
draaiden (native ARM64 CPython 3.13.14) + environment-
metingen van diezelfde machine. **Geen** mock-screenshots,
**geen** "echte" GUI-claims.

## Geverifieerde hardware-context

| Item | Waarde | Verificatie-methode |
|---|---|---|
| Machine | Samsung Galaxy Book4 Edge | sessie draait erop |
| CPU | Snapdragon X1P-42100, 8-core Oryon | Get-CimInstance |
| Arch | ARM64 (`platform.machine()`) | Python |
| Python | 3.13.14 native ARM64 | sys.version + struct |
| GPU | Adreno X1-45 | Win32_VideoController |
| OS | Windows 11 Home build **26300** | Win32_OperatingSystem |
| Display | 1920×1080@60, single | Screen + VideoController |
| RAM | ~16 GB | Win32_ComputerSystem |
| WebView2 | 158.0.4370.45 + win-arm64 loader | registry + filesystem |

## Test-evidence (native ARM64)

| Suite | Tests | Resultaat | Arch |
|---|---|---|---|
| notification_system | 8 | ✅ | ARM64 |
| presentation_mode | 23 | ✅ | ARM64 |
| classroom_home_34 | 16 | ✅ | ARM64 |
| lesson_flow_32 | 21 | ✅ | ARM64 |
| lesson_controller_stability | 20 | ✅ | ARM64 |
| classroom_notifications_36 | 14 | ✅ | ARM64 |
| math_whiteboard_transfer_35 | 16 | ✅ | ARM64 |
| math_whiteboard_roundtrip | 44 | ✅ | ARM64 |
| desktop_layout + window_manager + config + i18n | 85 | 84✅/1pre-existing | ARM64 |
| desktop_widgets_phase3 + motion_unification + taskbar | 71 | ✅ | ARM64 |
| **TOTAAL** | **~274** | **273✅/1pre-existing** | **ARM64** |

## Wat GEEN hardware-evidence is

- **Geen screenshots** — GUI niet gelanceerd (spec §2.2:
  geen disturb-active-desktop; geen python/MarwanaOS-proces
  actief, maar launcher zou een echte desktop openen die de
  gebruiker niet verwacht).
- **Geen GPU-frame-timing** — geen profiler.
- **Geen multi-monitor** — single display aanwezig.
- **Geen Windows-schaalwijziging** — zou usersettings wijzigen.
- **Geen real-world notification-events** — vereist echte
  apps + draaiende desktop.

## Eerlijk verdict

**Code/policy/data-laag: HARDWARE-VERIFIED op defeitelijke
ARM64-machine** (273 tests native ARM64 groen).
**Visuele/physical-laag: NOT HARDWARE-VERIFIED** — checklists
in DESKTOP_AND_WINDOW_VERIFICATION, PRESENTATION_AND_FOCUS_
VERIFICATION, MATH_WHITEBOARD_VERIFICATION, NOTIFICATION_
VERIFICATION, DISPLAY_AND_SCALING, STABILITY_AND_RECOVERY.

## Handmatige acceptatie (vereist voor volledige claim)

1. Desktop starten → widgets + layout.
2. Les-flow end-to-end (prepare→active→pause→end).
3. Presentation + Focus modes visueel.
4. Math→Whiteboard transfer met echte whiteboard.
5. Notifications live (ordinary suppressed, HIGH/CRITICAL
   zichtbaar, history intact).
6. Scaling 100/125/150 % + eventueel externe monitor.
7. Langdurende sessie (~30+ min) resource-behaving.

# WP-MARWANAOS-DESKTOP-PREVIEW-09 — Full Owner Experience Evaluation

**Datum:** 2026-12-11 · **Build:** `1.0.0-preview.1` (exe 17:13) · **HEAD:** `eb80456` · **Branch:** main
**Werkboom:** 560 ungewijzigde paden — alle gebruikerswijzigingen behouden, geen commit/push.

## 1. Managementsamenvatting

MarwanaOS Desktop Preview is **stabiel, gelokaliseerd en samenhangend**. In 10 geautomatiseerde
sessies (EN+NL) openden alle prioriteitsvensters correct, zonder crashes, zonder errors in de logs,
met healthy resource-gebruik (~185 MB RSS per app). De i18n-infrastructuur is Excellent
(2760/2760 keys pariteit, persistentie EN+NL bewezen). De voornaamste open gaten zijn **bewust**:
Connected vereist een account (auth-gate correct), MARWANA CHAT/MarwanAI zijn in ontwikkeling,
en diepe editor-interactie is in deze evaluatie niet klik-geautomatiseerd.

## 2. Inventarisatie

| Item | Waarde |
|---|---|
| Repository | `C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS` |
| Branch / HEAD | `main` / `eb80456` (AI Math Animations) |
| Uncommitted | ~560 paden (behouden) |
| Preview-build | `dist_preview/MarwanaOS/MarwanaOS.exe` + Whiteboard/Updater, v`1.0.0-preview.1` |
| Apps | 28 registry-definities; 9 hidden/auth-gated |
| Open beperkingen uit WP-08 | MarwanAI/chat in ontwikkeling; Connected-account ongetest; geenerelease-blokkades |

## 3. Uitgevoerde controles

### Desktop Shell + UX
- Shell start stabiel; RSS 154→186 MB over ~20 s; CPU ~18–20 s cumulatief; `// MarwanaOS`-venster 1920×1080.
- Log: `[Shell] state=normal mapped=1`, Alt-a hotkey geregistreerd, hide/show werkt (`withdrawn`/`normal`).
- Volledige screenshot vastgelegd: `en_shell_full.png`, `nl_shell_full.png`.
- Visuele hiërarchie/overlap: te beoordelen door eigenaar via screenshots (evaluator kan afbeeldingen niet interpreteren — eerlijk gerapporteerd).

### Settings en i18n (echt profiel, PowerShell-view)
- Taal gezet via `setlang.ps1` (correcte file-view), exe las `language=nl`/`en` correct.
- Titels: EN `MarwanaOS // SETTINGS`, NL `MarwanaOS // INSTELLINGEN` — consistent.
- Catalogs: 2760 keys EN = 2760 NL, 0 missing, 201 identiek (eigennamen).
- Settings-inhoud (code): appearance, wallpaper, ambient light, tint, effects, motion, boot options, text scale, shortcuts, Feedback & Support.
- Eindtoestand: `language=nl` hersteld (oorspronkelijk).

### Math Studio
- Venster opent EN+NL: `// MATH STUDIO` 1920×1005, ~190 MB, geen errors.
- Code-verifieerd: Editor/Library/Bank-modes, undo/redo, autosave, formule-editor, answers-toggle, document open/save.
- Interactie (typen, generator, template): **NOT RUN** —(CustomTkinter-automatisering buiten scope).

### Whiteboard (prioriteit)
- Aparte `MarwanaOS-Whiteboard.exe`, WebView2-host op vaste poort 47832 (origin-stabiliteit voor localStorage-persistentie).
- Venster `MarwanaOS Whiteboard` 1800×1102, ~187 MB, content std=17–19 (rijk gerenderd).
- Feature-inventaris (~11k regels JS): pagina's + page-nav, history/undo, math-objecten (`math/`, `mathda.js`), templates, PDF, export, thumbnails, timer, calculator, clock, instruments, backgrounds, EN/NL-i18n, lesson-koppeling.
- Tekenen/selecteren/save-heropen: **NOT RUN** (WebView2-automatisering niet beschikbaar).

### Connected
- Auth-gate geïnstalleerd via `ui/auth_gate.py`; `requires_authentication=True` voor Connected, Chat, Workspaces, Notifications, Share, Invitations.
- Venster opent (1475×950) en toont login-card — **auth vereist, expected limitation**.
- Workspace/teams/documenten: **BLOCKED** zonder account.

### Stabiliteit
- 10/10 launches, 0 crashes, 0 errors/warnings in app-logs.
- Geen leftover-processen na elke sessie (gevalideerd).
- Graceful shutdown: **NOT RUN** (alle sessies taskkill — harness-beperking, gemeld als P1).
- Regressietests: **39/39 PASS**.

### Ontwikkelonderdelen
- **MARWANA CHAT: NOT TESTED — IN DEVELOPMENT.** Geen launch, geen debug, geen code.
- **MarwanAI: NOT TESTED — IN DEVELOPMENT.** idem.

## 4. Status per onderdeel

| Onderdeel | Status |
|---|---|
| Desktop Shell | PASS |
| Settings + i18n | PASS |
| Math Studio (launch/render) | PASS — interactie NOT RUN |
| Whiteboard (launch/render) | PASS — interactie NOT RUN |
| Connected (auth-gate) | PASS / workspace BLOCKED |
| MARWANA CHAT | NOT TESTED — IN DEVELOPMENT |
| MarwanAI | NOT TESTED — IN DEVELOPMENT |
| Regressietests | PASS (39/39) |

## 5. Eindoordelen

| Oordeel | Beoordeling |
|---|---|
| **Local Preview Readiness** | **GO** — veilig dagelijks bruikbaar; alle kerndelen werken, stabiel, tweetalig |
| **External Preview Readiness** | **GO WITH LIMITATIONS** — communiceer: Connected vereist account, chat/AI in ontwikkeling, whiteboard/mathstudio diep-test vereist |
| **Stable 1.0.0 Readiness** | **NOT YET** — blokkers: (a) MARWANA CHAT/MarwanAI voltooiing, (b) Connected met echt account, (c) handmatige interactie-pass op Math Studio/Whiteboard, (d) graceful-shutdown-verificatie |

## 6. Aanbevolen volgende stap

**WP-PREVIEW-10 (suggestie): "Owner Hands-On Pass"** — een checklist van ~20 handelingen
(15 min): whiteboard tekenen+opslaan+heropenen, mathstudio editor+template, settings-taalwissel
met herstart, connected-login met testaccount. Dit sluit de enige resterende evidence-gaten
zonder nieuwe code. Daarna: beslis over externe testerdistributie van preview.1.

## 7. Deliverables

- `docs/preview/WP_MARWANAOS_DESKTOP_PREVIEW_09_SCORECARD.md`
- `docs/preview/WP_MARWANAOS_DESKTOP_PREVIEW_09_FINDINGS.md`
- `docs/preview/screenshots/` — 10 EN/NL-captures
- Config-eindtoestand: `language=nl` (oorspronkelijk hersteld); geen testprocessen achtergelaten.

**Gestopt na rapportage. Geen release/distributie zonder afzonderlijke toestemming.**

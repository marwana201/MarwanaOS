# WP-MARWANAOS-DESKTOP-PREVIEW-09 — Scorecard

Evaluatie van MarwanaOS Desktop Preview `1.0.0-preview.1` (HEAD `eb80456`, build 2026-12-11 17:13).
Bewijs: 10 gelanceerde sessies (EN+NL × shell/settings/mathstudio/whiteboard/connected) met venstergeometrie,
geheugen/CPU-metingen en screenshots in `docs/preview/screenshots/`. MARWANA CHAT en MarwanAI:
**NOT TESTED — IN DEVELOPMENT** (buiten scope).

| Categorie | Score | Onderbouwing |
|---|---|---|
| Algemene uitstraling | 8/10 | Consistente Floating-Glass identity in alle captures; geen lege/partiële vensters; visuele eindbeoordeling vereist eigenaarsreview van de screenshots (afbeeldingen waren niet door de evaluator te interpreteren). |
| Gebruiksgemak | 7/10 | Duidelijke app-registry (28 definities), AUTOOPEN-hook bewijst directe app-toegang; navigatiepaden binnen apps zijn code- maar niet klik-geverifieerd. |
| Desktop Shell | 8/10 | Start stabiel (~15–20 s tot ready incl. warmup), RSS ~185 MB, CPU ~20 s cumulatief, Alt-a hide/show in logs, geen crashes in 10 sessies. |
| Math Studio | 7/10 | Venster 1920×1005 correct EN+NL; code-verifieerde features: Editor/Library/Bank-modes, undo/redo, autosave, formule-editor, answers-toggle. Diepe editor-interactie: NOT RUN. |
| Whiteboard | 7/10 | Aparte exe stabiel (1800×1102, ~187 MB), WebView2-host met ~11k regels JS: pagina's, history, math-objecten, templates, pdf, export, thumbnails, timer, calculator, EN/NL-i18n. Tekenen/save-heropen: NOT RUN (WebView2 niet geautomatiseerd). |
| Settings en i18n | 9/10 | 2760 keys EN = 2760 NL, 0 missing; 201 identieke waarden (eigennamen/ universele termen). Taalpersistentie EN+NL cold-start én restart PASS (WP-08). Settings heeft appearance/wallpaper/ambient/tint/effects/motion/boot/text-scale/shortcuts/feedback. |
| Connected | 5/10 | Auth-gate correct geïnstalleerd (`ui/auth_gate.py`); venster opent (1475×950) en toont login-card. Workspace/teams/chat/documenten: **BLOCKED** zonder account — expected limitation, geen defect. |
| Vloeiendheid | 7/10 | Geen haperingen meetbaar in logs; BroadcastSync poll elke 60 s (0 broadcasts); warmupWhiteboard vooraf geladen. Ervaren vloeiendheid vereist handmatige sessie. |
| Stabiliteit | 8/10 | 10/10 launches zonder crash; geen leftover-processen na afhandeling; taskkill-afsluiting alleen — **graceful close NOT RUN**. Config-integriteit PASS (herstel naar `nl` geverifieerd). |
| Samenhang als product | 7/10 | Uniforme shell, gedeelde auth-gate voor Connected-suite (6 apps), gedeelde i18n-infrastructuur, aparte maar geïntegreerde Whiteboard-exe. MarwanAI/chat nog in ontwikkeling. |

## Score-samenvatting

| Categorie | Beoordeling |
|---|---|
| Algemene uitstraling | 8/10 |
| Gebruiksgemak | 7/10 |
| Desktop Shell | 8/10 |
| Math Studio | 7/10 |
| Whiteboard | 7/10 |
| Settings en i18n | 9/10 |
| Connected | 5/10 (alleen auth-gate-oppervlak getest) |
| Vloeiendheid | 7/10 |
| Stabiliteit | 8/10 |
| Samenhang als product | 7/10 |

**Totaal (exclusief N/A-achtige beperkingen): ~7.3/10**

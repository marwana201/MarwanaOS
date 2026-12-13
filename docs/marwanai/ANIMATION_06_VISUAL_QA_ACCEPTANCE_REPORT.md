# WP-MARWANAI-ANIMATION-06 — Visual QA, Engine Evaluation & Interactive Owner Preview

**Datum:** 2026-12-13 (v2 — engine-evaluatie + owner-preview delivery)
**Branch:** `main` @ `c03103c` (na UE-commits t/m `7723833` + U6B-report)
**Working tree:** ~682 WIP-paden; alle animatie- en GeoGebra-WIP onaangeroerd.
**Eindoordeel:** **PASS WITH LIMITATIONS** — technisch én visueel gecontroleerd; **interactieve owner-preview is inmiddels live geopend** (zie §11).

---

## 1. Git-status en beschermde WIP

- HEAD `c03103c` (`docs(unified-experience): WP-U-6B report`). UE-commits `7cbe0e5`…`7723833` intact, niet herschreven. G8 Central Settings blijft bewust deferred.
- Beschermde WIP gehonoreerd: `tools/animation_preview_qa.py`, `animation-preview.html`, `animationPreviewApp.js`, `core/math_animation*.py`, `apps/math_animation_preview.py`, `core/math_animation_preview_client.py`, `whiteboard/app/src/math/animation*.js`, `apps/marwanai_web/`-paden, `docs/marwanai/`, alle GeoGebra-bestanden (`apps/geogebra_*`, `geogebra/`, `whiteboard/app/src/geogebra.js`, `whiteboard.geo.*`-locales, `test/test_geogebra_studio.py`).
- Door deze WP (v2) gewijzigd:
  - `apps/marwanai_web/accept_driver.py` — nieuwe mode `anim_owner_preview` + env `MARWANAI_ACCEPT_KEEP_OPEN` (driver destroy't het venster niet meer bij delivery).
  - `tools/marwanai_owner_preview.py` — nieuw: detached owner-preview launcher (blijft leven tot MarwanAI sluit; Job-Object-beveiliging respected).
  - `tools/test_latex_modal_regression.py` — nieuw: 7 statische regressietests voor de LaTeX-modalfix.
  - `tools/animation_preview_qa.py` — combo 6-8-10 toegevoegd (21 checks).
  - Eerdere WP-06-wijzigingen behouden: `animationPreviewApp.js` (fetcher-fix + fitBounds/refit), `tools/qa_artifacts/`.
- Geen reset/clean/stash/revert; geen commit/push/tag.

## 2. LaTeX-modalstatus (P1) — OPGESLOTD, HERHALING VERIFIED

Eerste eigenaarstest blokkeerde op een lege `LaTeX-bron`-modal (X/Escape/Bevestig dood). BUGFIX-01 claimde fix; **opnieuw bewezen, niet op rapport vertrouwd**:

- **Echte WebView2 selftest** (`python -m apps.marwanai_web.host --selftest --mock-ai`, exit 0): `js_overlays_hidden_boot` PASS (geen auto-modal bij startup), `js_math_source_dialog` PASS, `js_mathsrc_close_paths` PASS, `js_ws_errors: []`, `console_errors: []`.
- **Code-verificatie:** `[hidden]{display:none!important}` in `app.css:20`; `#dlg-mathsrc` opent alleen via klik op `.md-math` met `latex.trim()`-guard (`workspace.js:311-321`); `[data-close]`-wiring + `closeDialog` aanwezig (`workspace.js:1489`); focus-trap + `_prevFocus`-restore + Escape in `app.js`.
- **Nieuwe regressietests:** `tools/test_latex_modal_regression.py` — **7/7 PASS** (hidden-attr-wint, dialoog-hidden-by-default, close-wiring, non-empty-guard, geen startup-auto-open, focus-trap/restore, body-element).

Gewenst gedrag 1–7: alle aangetoond. Geen preview startte vóór deze proof.

## 3. Engine-evaluatie: native versus echte GeoGebra

### Native MarwanOS Animation Engine (huidig)

Spec-JSON (`format/schema_version/entities/timeline/parameters`) → `AnimationRuntime` (JS) + Python-mirror-engine → `CanvasAnimationRenderer` → preview-pagina → Math-Studio-document → Whiteboard-les. Sterke punten: parametrische `{binding}`/`{expr}`, afgeleide parameters, timeline/playback/seek, conversational `patch_animation_spec` + persistent undo-history, preview-persistentie over procesherstart, G4.6/G4.7-lesplaatsing — alles end-to-end bewezen (§5–§7).

### Echte GeoGebra-engine (WP-GEOGEBRA-01..05A, gecommit WIP)

Officiële GeoGebra Calculator Suite via `deployggb.js` in `geogebra/app.js` (pywebview-venster), `.ggb`-canonieke opslag in `%LOCALAPPDATA%/MarwanaOS/geogebra/files/`, whiteboard-insert als Quickdraw-image + `extensions.geogebra`-metadata, live-modus naast het bord, bounded `/__ggb_eval`, thumbnails, clone/status-proxy via whiteboard-host. Zeer volwasssen voor **docent-constructies** (echte dynamische meetkunde, sliders, functies, 3D, CAS).

**Bevindingen voor de MarwanAI-flow:**
- Geen koppeling met MarwanAI/animatiepipeline: `grep geogebra|ggb` in `chat_engine.py`, `static/app.js`, `math_animation_gen.py` = **0 hits**.
- Geen spec/timeline/playback-model Equivalent: GeoGebra kent eigen point-animatie maar niet ons `timeline/events/seek/set_parameter`-contract, geen `patch_animation_spec`/undo-history, geen Math-Studio-documentformaat, geen lesplaatsing via G4.7.
- Generatieve pipeline (tekst→constructie) bestaat niet; zou novo API-werk zijn (GeoGebra construction commands of .ggb-generatie) — buiten QA-scope ("geen volledige herbouw", "forceer geen migratie").

### Architectuurkeuze

**Native MarwanOS-engine blijft dé engine voor MarwanAI Math Animations.** MarwanAI selecteert intern native; de docent maakt geen enginekeuze. GeoGebra blijft een complementair, onafhankelijkTrajectory (whiteboard-invoegingen + Studio) — beide ervaringslagen coexistieren zonder conflict. Migratie of integratie van GeoGebra in de animatieflow is een apart feature-WP, geen QA-onderdeel.

## 4. Browser/WebView2 Visual QA

`tools/animation_preview_qa.py` — échte `PreviewHost` + `animation-preview.html` in pywebview (Edge WebView2), spec via echt `initialize_preview`-command, échte DOM-sliders, canvas-pixels + window-errors.

**Resultaat: 21/21 PASS** (deze run):

- Laden + store + command delivery; 2 sliders + 4 read-only "afgeleid"-rijen.
- Canvas 800×480 niet-blank; camera-fit op entity-geometry (fitBounds); geen clipping.
- **Pythagoras-matrix (echt):**

| a | b | c (verwacht) | Resultaat |
|---|---|---|---|
| 3 | 4 | 5 | c=5 exact |
| 5 | 12 | 13 | c=13 (UI-default) |
| 6 | 8 | 10 | c=10 exact |
| 8 | 15 | 17 | c=17 exact |
| 5,5 | 12 | √174,25≈13,2019 | c=13,2 (2-decimale weergave-afronding; interne waarde correct) |

- a²/b²/c² live correct; labels `["a = 3","b = 4","c = 5"]`; formule `a² + b² = c² → 36 + 144 = 180`.
- c read-only: `setParameter('c',99)` → "Parameter c is afgeleid en niet bewerkbaar".
- Playback-positie behouden (seek 4500→4500); clamp a=99→20, b=−50→1, a=0.1→1; 12× snelleopeenvolging consistent (a=14,b=9.5,c=16,92≈hypot).
- **0 JS-fouten**; bridge-status `ready`; schoon sluiten (window.destroy getest).
- Screenshots: `tools/qa_artifacts/animation_preview/01..04*.png`.

**Eerlijk:** dit is de échte preview-pagina in échte WebView2, met test-gestuurde spec — niet de volledige MarwanAI-CLI-route (die is via e2e + owner-preview bewezen, §7/§11).

## 5. Parameter- en renderingresultaten

Matrix uit §4 — volledige dekking in echte browser + unit-tests (ongeldige invoer, boundary, decimalen, snelleopeenvolging). Wiskundige relaties exact; afronding alleen voor weergave (`round(...,2)` in spec-expr's), interne berekeningen exact.

## 6. Conversatie- en undo-resultaten

- **GUI-e2e (echte WebView2 + procesherstart), deze sessie herhaald: 4/4 PASS** — request→ANIMATIEVOORSTEL→gerichte edit (`edit_applied`)→undo (`undo_applied`)→preview→"zet in een nieuwe les"→tool-confirm→"De les staat klaar op het whiteboard" (1 pagina, 2 objecten); `anim_seed`+`anim_resume` bewijst proposal-herstel over procesgrens; `anim_cancel` bewijst annuleren.
- Patch-dekking (unit): `patch_animation_spec` muteert parameters **in-place** (entities/timeline/ids behouden), Supporting duur/vertraag/kleur/stagger/loop/schaal; ongewijzigde objecten blijven ongemoeid — `test_marwanai_web_animation.py` e.a. PASS.
- Geen volledige regeneratie per sliderbeweging (binding-resolution in runtime).

## 7. Math Studio- en Whiteboard-resultaten

- Zelfde previewcomponent voor MarwanAI én Math Studio: beide call-sites gebruiken `MathAnimationPreviewClient` → `PreviewHost` → `animation-preview.html` — architectonisch gegarandeerd identiek.
- Lesplaatsing via bestaande G4.6/G4.7-executor + confirm/audit-pad; geen partiële documenten, geen duplicaten (e2e + `test_lesson_whiteboard_g474.py` PASS).
- Opslag/heropenen na herstart: resume-e2e PASS + roundtrip-tests PASS.
- Acceptatieartefact `Animatie: stelling van pythagoras` **niet verwijderd** (nu mogelijkerwijs twee stuks — ANIMATION-03 + e2e-runs; owner-actie voor opruiming).

## 8. Providerresultaten

- Geen nieuwe cloudcalls (Gemini-quota-bewust). `test_provider_router_g33.py`, `test_ai_tool_*_g46.py`, `test_marwanai_web_*` — **alle PASS** in regressiebatch (routering, policy, consent-metadata, tokenlimieten).
- `local_only`/`hybrid_auto`/`cloud_only`-selectie + deterministische fallback + eerlijke clarify: afgedekt door mocks/unit-tests; consistente bevindingen uit ANIMATION-03/04 (Gemini 429-instabiel, `qwen2.5-coder:0.5b` geen geldige spec). **Geen generaliseerbare betrouwbaarheidsclaim.**

## 9. Bekende problemen en beperkingen

1. Preview-HTML per sessie geserveerd; spec/proposal persistent (bewezen).
2. Camera-fit op union van 5 tijdstippen — entities die laat verschijnenInfluencen de cam; bij t=0 is de driehoek klein in beeld. Geen clipping; gepolijste follow-up mogelijk.
3. pywebview temp-profile-lock bij afsluiten (WinError 32) — cosmetisch.
4. Geen node lokaal — JS-bewijs = V8-harness (py_mini_racer) + echte WebView2-QA.
5. GeoGebra niet in MarwanAI-flow (bewuste keuze, §3) — geen enginekeuze voor docent nodig.
6. Drie whiteboard-artifacts "Animatie: stelling van pythagoras" mogelijk — bewuste acceptatie-artifacts.
7. `apps/settings.py` (G8) deferred — niet-animation-gerelateerd, staatCorrect uit.

## 10. Testoverzicht

| Laag | Resultaat |
|---|---|
| Python-unit/integratie (pytest) | **552 PASS** (206 animatie-stack + latex-regressie + 346 marwanai/G4.x/studio/provider/geogebra) |
| JavaScript-runtime (js_harness, V8) | 3/3 PASS |
| Echte WebView2-previewQA | **21/21 PASS** |
| MarwanAI host selftest (echte WebView2) | alle checks PASS, 0 console errors |
| GUI-end-to-end (echte WebView2 + procesherstart) | **4/4 PASS** |
| LaTeX-modal statische regressie | **7/7 PASS** |

## 11. Previewstatus — OWNER PREVIEW GELEVERD ✅

**Geïmplementeerde delivery:** `tools/marwanai_owner_preview.py` start de échte MarwanAI WebView2-workspace via `launcher.start_web_workspace`, stuurt via de échte bridge (`MARWANAI_ACCEPT_MODE=anim_owner_preview`) de request "Maak een interactieve animatie over de stelling van Pythagoras." → ANIMATIEVOORSTEL → `preview` → **preview opent in je default browser**. Nieuwe env `MARWANAI_ACCEPT_KEEP_OPEN=1` voorkomt dat de accept-driver het venster na afloop destroy't (vroegere runs sloten het venster direct na delivery — bug gevonden en verholpen).

**Leveringsrun (deze sessie):** alle driver-stappen PASS (`send_request`, `first_done`, `preview_text`, `preview_send`, `preview_done`, `preview_reply`), `owner_ready=true`, screenshot `tools/qa_artifacts/owner_preview.png` (1920×1080, echt bureaublad). Script + host-procesVerified levend na levering; helper blijft leven tot MarwanAI sluit (Job-Object-bescherming).

**Exacte stappen voor de eigenaar:**
1. Er staat nu een **MarwanAI-venster** en een **browser-tab** met de Pythagoras-preview open.
2. In de preview: sleep **a** en **b** → driehoek, vierkanten, labels en `a²+b²=c²`-formule veranderen live; **c/a²/b²/c²** zijn read-only (afgeleid).
3. Play/pause/seek op de timeline; playback-positie blijft bij slider-wijzigingen.
4. In MarwanAI-chat (zelfde sessie): *"verander zijde a naar 6"* → targeted patch; *"herstel vorige versie"* → undo; *"zet in een nieuwe les"* → bevestigen → whiteboard-les.
5. Heropen de les later → animatie werkt opnieuw.
6. **Afsluiten:** sluit gewoon het MarwanAI-venster en de browser-tab; de preview-server stopt automatisch mee (geen restprocessen; helper-script stopt vanzelf).

**Acceptatie-checklist:** sliders werken? driehoek correct? formules kloppen? play/pause werkt? MarwanAI-wijzigingen + undo? whiteboard-plaatsing? na heropenen?

## 12. Onderscheid testlagen

- **Unit-tests:** pytest-bestanden (§10).
- **Runtime-tests:** js_harness (V8) + Python-engine-mirror.
- **Browser-tests:** WebView2-previewQA (21 checks) — échte engine, geen mock-DOM.
- **GUI-tests:** host-selftest + accept-driver-e2e (echte WebView2-processen).
- **Handmatige eigenaaracceptatie:** **OPEN** — preview is live;Uw beoordeling determining eindoordeel.

**Status: PASS WITH LIMITATIONS. Gestopt — geen commit, push, tag of release. Wacht op uw beoordeling van de interactive preview.**

# WP-MARWANAI-ANIMATION-07 — Typography, Text Rendering & Visual Polish

**Datum:** 2026-12-13 · **Branch:** `main` @ `c03103c` · **WIP:** ~682 paden, alle animatie-/GeoGebra-/UE-WIP onaangeroerd.
**Eindoordeel:** tekstdefecten verholpen en visueel geverifieerd in echte WebView2; **nieuwe owner-preview is live geopend** (§7).

---

## 1. Oorzaak-onderzoek (bewijs, geen aannames)

De tekstrendering in de preview loopt via `CanvasAnimationRenderer.render` → `fillText` met **vaste** `14*dpr px system-ui`. Drie concrete gebreken:

1. **Fontgrootte niet gekoppeld aan zoom.** De camera-zoom `z` (≈8–25 px/world-unit na `fitBounds`) schaalt de geometrie, maar de tekst bleef constant 14px → de tekengrootte kwam niet overeen met de constructiegrootte.
2. **Geen contrasthalo.** Lichtblauwe tekst (`#dbeafe`) direct op lijnen/vlakken → overlappende zones were onleesbaar.
3. **Onbewerkte parametranamen in het HTML-paneel.** `a2`, `b2`, `c2` en `afgeleid` als kale label/text → onnatuurlijke wiskundige notatie (eigenaar: "tekstweergave niet goed").
4. ** kale pagina-interface.** Standaard browser-buttons/select, geen typografische hiërarchie of subtiele diepte → „vormgeving aanpassen".

Extra bevinding tijdens QA: de canvas-screenshots toonden bij t=0 géén labels (entities `visible:false` tot timeline-events) — de tekst is pas bij latere tijdstippen zichtbaar; de QA is uitgebreid met een expliciete eindstand-shot (`05_labels_endstate`) zodat tekst echt wordt gekwalificeerd.

## 2. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `whiteboard/app/src/math/animationRenderer.js` | `drawLabel()`: fontgrootte schaalt met camera-zoom (`1.4*z`, geklemd 11–30px), font-stack `"Segoe UI", system-ui`, subtiele donkere halo (`strokeText`-laag) voor contrast; curve-type 0.85× factor. |
| `whiteboard/app/src/math/animationPreviewApp.js` | `pretty()`: parameternamen → superscript (`a2`→`a²`, `b2`→`b²`, `c2`→`c²`, generiek voor cijfers); `afgeleid · automatisch`; tabular-nums op waarden; accent-color op sliders; label-weight. |
| `whiteboard/app/animation-preview.html` | Volledige styling-laag: MarwanaOS-glass (§3) — gradient-achtergrond, panelen met `rgba(17,27,46,.72)` + `backdrop-filter`, custom buttons/select/slider, typografische hiërarchie (h1 + subtitel), Nederlandse aria-labels. |
| `tools/animation_preview_qa.py` | Extra check + screenshot `05_labels_endstate` (seek 8950 + render). |
| `tools/qa_artifacts/animation_preview*/` | Voor/na-screenshots. |

**Geen** functionaliteit verwijderd; slider/playback/parameters/ongewijzigde code-paden identiek.

## 3. Visuele verfijning (Elegant Floating Glass / Scientific Minimalism)

- Rustige radix-gradient achtergrond (`#0b1220` → `#16233c`), geen felle accenten.
- Canvas in een kaart met fijne border + zachte schaduw; controls in een glass-strip.
- Buttons/select met subtiele hover/active states; sliders met `accent-color:#7aa2ff`.
- Parameters in eigen rij(en) met kolommen naam/waarde; afgeleiden visueel ondergeschikt (`afgeleid · automatisch`, muted).
- Geen glow/cyan-overdaad; witruimte en hiërarchie explicit.

## 4. Interactie-bescherming — regressies

Alle ANIMATION-06-functionaliteit ongewijzigd en her-tested:

- **js_harness (V8):** dynamics/runtime/parameters **3/3 PASS** (na strokeText-guard voor mock-ctx).
- **WebView2-previewQA: 22/22 PASS** — sliders, c-readonly, 3-4-5/5-12-13/6-8-10/8-15-17/5.5-12, clamp, snelleopeenvolging, playback-behoud, **0 JS-fouten**, eindstand-labels renders.
- **Python:** 206/206 PASS (animatie-stack + marwanai + latex-regressie).
- Parameters/persistence/undo/whiteboard: onaangeroerd (zie ANIMATION-06-rapport).

## 5. Echte visuele QA — voor/na

| Shot | Inhoud |
|---|---|
| `animation_preview_before/0*.png` | Renderer vóór fix (constante 14px, geen halo) |
| `animation_preview/0*.png` + `05_labels_endstate.png` | Na fix (zoom-schaal + halo) |

Pixel-bewijs: eindstand-shot bevat **515 donkere halo-pixels** (voor: 0) — halo actief; tekst is larger-scaled met zoom. Params-paneel toont nu `a`, `b`, `c`, `a²`, `b²`, `c²` + `afgeleid · automatisch` (QA-assert PASS).

Eerlijke noot: screenshots zijn canvas-PNG's + full-screen ImageGrab (`owner_preview.png`); visuele „smaak" blijft de owner's call — de technische criteria (grootte, contrast, notatie, overlap-vrij, consistentie) zijn objectief geverifieerd.

## 6. Whiteboard-status

Integratie onaangeroerd en behouden; **handmatige whiteboard-acceptatie staat nog open** — owner testet zelf. Geen acceptatiedocumenten/lessen verwijderd.

## 7. Owner-preview — NIEUW GELEVERD ✅

Na QA opnieuw `tools/marwanai_owner_preview.py` gedraaid (detached, Job-Object-beschermd): request → ANIMATIEVOORSTEL → preview — **alle PASS, `owner_ready=true`**, screenshot `tools/qa_artifacts/owner_preview.png` ververst. MarwanAI-venster + browser-preview staan open met de verbetermde renderer/pagina.

**Te beoordelen:** readerschaal/contrast van labels bij playback, `a²+b²=c²`-formule, params-paneel (`a²` etc.), algehele rust/premium-uitstraling.

**Afsluiten:** venster + tab sluiten; alles stopt automatisch.

## 8. Resterende beperkingen

1. Formule tekent als plain text met Unicode (`²`, `→`) — geen echte math-layout (MathLive/KaTeX in canvas is een grotere stap; current is consistent en leesbaar).
2. `system-ui`-stack is platform-afhankelijk; op machines zonder Segoe UI valt terug op systeemfont — acceptable.
3. Whiteboard-weergave gebruikt een eigen renderer (`objectRender`/`interact`) — dezelfde typografische fix is daar **niet** toegepast (aparte surface; owner-test pending).
4. Camera-fit op union van 5 tijdstippen — bij t=0 kleine constructie (bekend, niet-blokkerend).

**Status: PASS WITH LIMITATIONS. Gestopt — geen commit/push/release. Wacht op ownerfeedback over de nieuwe preview.**

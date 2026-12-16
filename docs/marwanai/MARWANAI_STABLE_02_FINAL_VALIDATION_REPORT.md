# MARWANAI_STABLE_02 — Fast Final Release Validation

**Datum:** 2026-12-15 · **Eindadvies: READY FOR 1.0.0**
**Scope:** exclusief de open releasepunten uit STABLE-01.
Geen features, geen WP-25, geen commits/pushes/tags.

---

## 1. Frozen-build verificatie — **PASS**

Echte PyInstaller-builds gedraaid (`dist_stable02/`):

| Check | Resultaat |
|---|---|
| `MarwanaOS.exe --marwanai-web` start | PASS — `MWAIPORT`, `MWAIREADY ok`, i18n resolved `nl` uit echte config |
| `/` index.html | 200 (27 KB, inject_webview_i18n actief) |
| `/static/*` (app.js/css/html/js) | 200 alle |
| `/vendor/mathlive/*` (mjs/css/fonts woff2) | 200 alle |
| 404 op onbekend pad | PASS |
| `MarwanaOS-Whiteboard.exe` start | PASS — `WBPORT 47832` |
| `/app/index.html` + `animation-embed.html` + `animationEmbedApp.js` | 200 alle |
| `/__wb_animlib` list + `?id=` spec | 200 met echte bibliotheekdata |
| `/__wb_animlib` POST rename/delete | `{ok:false}` op non-bestaande id (safe) |
| `core.animation_library` in frozen whiteboard | **werkt** — endpoint serveert data ⇒ hiddenimports gedekt |

Conculsie: de STABLE-01 packaging-fixes zijn live geverifieerd in
een echte frozen build — MarwanAI-webassets, mathlive en de
animatiebibliotheek-endpoints funktionieren.

Testprocessen zijn netjes afgebroken (shutdown-endpoint resp.
Stop-Process); er draait geen stray frozen-proces.

## 2. Whiteboard NL/EN — **gedicht**

**Bevinding:** 47 `whiteboard.*`-keys bestonden in de
JS-fallbackcatalogus (`i18n-nl.js`) maar ontbraken in
`locales/nl.json`/`en.json` → in EN-mode viel o.a.
`ctx.anim_present` ("Animatie presenteren", WP-24B) en de hele
share.*-reeks terug op Nederlands.

**Fix:**
- 46 ontbrekende keys overgenomen naar `locales/nl.json` +
  Engelstalige vertaling toegevoegd aan `locales/en.json`
  (incl. `whiteboard.ctx.anim_present`, 45× `whiteboard.share.*`).
- 21 nieuwe `whiteboard.animlib.*`-keys (NL+EN) voor de 24E-UI.
- Alle hardcoded animlib-strings in `main.js` naar `t()` omgezet
  (titel, zoekplaceholder, topic-label, 4 knoppen, rename/delete-
  flows, toasts, toolbar-title). `window.t`-bridge +
  `i18n-nl.js`-fallback intact.
- Pariteit: **3083/3083 keys** in beide talen.

**Live-verified:** popover toont "Animatiebibliotheek",
placeholder "Zoeken op naam…", knoppen Voorbeeld/Invoegen/
Hernoem/Verwijder — identiek aan NL-baseline.

**Bekende beperking (bestaand, niet aangeraakt):** de
`index.html`-chrome van Whiteboard (toolbar-labels, titels) is
statisch NL — zelfde conventie als voor deze WP; de JS-laag is nu
volledig i18n-dekkend. Volledige whiteboard-chrome-i18n is een
eigen traject (P3).

## 3. Gebruikershandleiding — **opgeleverd**

- `docs/marwanai/USER_GUIDE_NL.md`
- `docs/marwanai/USER_GUIDE_EN.md`

Bevat: eerste start, provider-instelling (Ollama/cloud+consent),
animatiegeneratie, preview+interacties, opslaan (`sla animatie
op`), bibliotheekbeheer, Whiteboard-invoeging+presentatie,
persistentie en een troubleshooting-tabel. Compact en
begrijpelijk; screenshots weggelaten omdat de UI in de
owner-preview live bekeken kan worden (documented keuze — de
handleiding is tekst-first).

## 4. Teststrategie — **564/564 PASS**

| Suite | Resultaat |
|---|---|
| `pytest tools/ -k "marwanai or math_anim or math_lesson or animation_library or lesson_workflow or math_whiteboard or math_storage"` | **564 PASS** (na alle STABLE-02-wijzigingen) |
| `pytest tests/` | 182 PASS, 1 FAIL = tkinter TclError (**omgevingsbeperking**: headless shell zonder display — geen productbug), 1 skip |
| `pytest tools/ --collect-only` | 4354 tests, 0 errors |
| MarwanAI `--selftest --mock-ai` | PASS |
| WebView2 live (whiteboard :47832) | animlib-UI + i18n PASS |

Niet gedraaid: de ~3800 niet-MarwanAI tools-tests (calculator,
file-manager, calendar etc.) — buiten scope; deMarwanAI-oppervlak
is volledig gedekt.

## 5. Releasecontrole

- **P0:** geen open.
- **P1:** geen open (STABLE-01's twee packaging-P1's live gedicht).
- **P2 open:** volledige whiteboard-chrome-i18n (NL-only statische
  HTML) — expliciete scope-keuze, documenteer als limitation.
- **P3 open:** `version.json` = `1.0.0-preview.1` (owner-besluit
  vereist), "R4b workspace"-label, ~15 identieke nl/en dev-labels,
  tkinter-headless-test.
- Packaging: spec-fixes frozen-geverifieerd (§1).
- Versieconsistentie: `version.json` ongewijzigd (geen bump).
- Opslagintegriteit: atomische writes + corrupt-backup (STABLE-01).
- Opstart/herstel: launcher markers + MWAIREADY/WBPORT-contracten
  in frozen build confirmed.
- Git: alle WIP behouden; geen commits/pushes.

## 6. Handmatige eigenaarstests nog nodig

1. **Echte install**: `build_release.ps1` draaien → installer →
   schone install → MarwanAI + Whiteboard starten (de frozen
   componenten zijn apart geverifieerd, de installer-flow niet).
2. **MarwanAI in frozen exe**: animatie genereren → preview →
   `sla animatie op` → Whiteboard bibliotheek (de UI is live
   geverifieerd; de chat-flow in frozen is code-identiek maar
   niet handmatig doorlopen).
3. **Taalwissel EN**: Instellingen → English → herstart →
   animlib-UI + contextmenu in het Engels controleren.
4. **Versiebesluit**: `version.json` al dan niet verhogen naar
   1.0.0.

## Eindadvies

**READY FOR 1.0.0** — alle STABLE-01-blockers zijn gedicht en
live in een echte frozen build geverifieerd; de MarwanAI-testdekking
is volledig groen. De resterende punten zijn afgebakende
limitations (whiteboard-chrome-i18n, versie-label) of
owner-beslissingen (versienummer, installatietest).

**Stop — wacht op owner acceptance.**

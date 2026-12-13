# BUGFIX-01 — Empty LaTeX Source Modal Blocks Entire Workspace

**Prioriteit:** P1 · **Type:** Bug investigation + targeted fix
**Bron:** Eerste handmatige gebruikerspreview (WP-MARWANAI-USER-PREVIEW-01)
**Status:** Opgelost — regressietests slagen

---

## 1. Exacte oorzaak

Twee samenwerkende defecten, beide in de web-laag (`apps/marwanai_web/static/`):

### 1a. CSS: `[hidden]` werd overschreven door author display-rules

`.mw-overlay` zet `display: flex` (app.css ~regel 240). De user-agent
regel `[hidden] { display: none }` verliest altijd van een expliciete
author `display`-declara tie — `[hidden]` is geen `!important`-regel.

**Gevolg:** *elke* overlay (`#dlg-settings`, `#dlg-confirm`,
`#dlg-consent`, `#dlg-toolconfirm`, `#dlg-rename`, `#dlg-labconfirm`,
`#dlg-rltext`, **`#dlg-mathsrc`**) plus `#attach-bar`, `#mathbar` en
`#btn-cancel` waren **permanent zichtbaar**, ook direct na boot met
`hidden` attribuut gezet.

`#dlg-mathsrc` is de **laatste** `.mw-overlay` in `index.html`
(regel ~301). Bij gelijke `z-index` wint de DOM-volgorde → de
LaTeX-bron-dialoog lag bovenop alle andere dialogs en bedekte de
volledige workspace met een lege dialoog (body nog niet gevuld).

### 1b. Ontbrekende close-wiring voor `#dlg-mathsrc`

Alle andere dialogs hebben expliciete
`querySelectorAll('[data-close]')` → `closeDialog()` handlers in
`workspace.js` (~regels 1456–1524). `#dlg-mathsrc` ontbrak hierin:

- X-knop (`data-close`) → geen onclick → **dood**
- "Sluiten"/"Bevestigen"-knop (`data-close`) → idem **dood**
- Escape → werkt alleen via de `_onKey`-listener die `openDialog()`
  installeert; de dialoog was nooit „open" geweest → **dood**
- `openDialog()` was nooit aangeroepen → geen focus-trap, geen
  Escape-listener, geen `_prevFocus`

**Samengevat:** de dialoog was niet „automatisch geopend" door
JavaScript — hij was *altijd* zichtbaar door het CSS-defect, en alle
sluitpaden waren dood door het ontbrekende wiring. Dit verklaart
precies het gerapporteerde beeld: lege modal, dimmed achtergrond,
X/Bevestigen/Escape onresponsive, alleen Taakbeheer hielp.

## 2. Reproductie

1. `.venv\Scripts\python.exe main.py`
2. Open tegel „MARWANA CHAT" (of `MARWANAOS_AUTOOPEN="MARWANA CHAT"`)
3. → Workspace start, lege „LaTeX-bron"-modal blokkeert alles.
4. X / Bevestigen / Escape → geen reactie.

**Vóór de fix** was dit 100% reproduceerbaar bij elke start, omdat de
overlay nooit verborgen was — geen gebruikersinteractie nodig.

## 3. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `apps/marwanai_web/static/app.css` | `[hidden] { display: none !important; }` guard toegevoegd (~regel 20) met explanatory comment |
| `apps/marwanai_web/static/workspace.js` | `data-close`-wiring voor `#dlg-mathsrc` toegevoegd (~regel 1463); lege-bron guard in `wireMathSource()`; selftest uitbreidingen `overlays_hidden_boot` + `mathsrc_close_paths` |
| `apps/marwanai_web/static/app.js` | `openDialog()` slaat `document.activeElement` op in `el._prevFocus`; `closeDialog()` herstelt focus (best-effort, try/catch) |

Geen Python-code, geen bridge-, launcher- of provider-wijzigingen.
Geen wijzigingen aan Quality Engine / G3 / G4 / G4.6 / G4.7.
Geen commits, pushes of tags.

## 4. Concrete oplossing

- **CSS-guard:** `[hidden] { display: none !important; }` — de
  hidden-attribuutsemantiek wint nu altijd, voor álle overlays,
  bars en buttons. Dit is de kleinste, meest algemene fix en dekt
  ook latere dialogs die dezelfde class-structuur gebruiken.
- **Close-wiring:** `#dlg-mathsrc` krijgt dezelfde
  `data-close → closeDialog`-patroon als alle andere dialogs.
- **Lege-bron guard:** `wireMathSource()` opent de dialoog alleen
  als `dataset.latex` na `trim()` niet-leeg is — een lege of
  whitespace-only bron kan nooit een lege dialoog openen.
- **Focus restore:** `openDialog`/`closeDialog` onthouden en
  herstellen het eerder actieve element (vereiste: „focus keert na
  sluiten correct terug").

Gedrag na fix:

- Geen automatische modal bij workspace-start ✓
- Geen lege LaTeX-dialoog ✓
- X sluit altijd ✓ · Escape sluit ✓ · Sluiten-knop sluit ✓
- Klikken buiten de dialoog doet niets (geen backdrop-handler
  toegevoegd — overlays hebben bewust geen click-outside-close) ✓
- Een dialoogfout kan de workspace niet blokkeren: overlays zijn
  Independent `position:fixed` lagen; sluiten herstelt `hidden` én
  focus ✓
- Geen regressie in LaTeX-rendering/MathLive: renderpad
  (`latexSourceMarkup`, MathLive-iframe) onaangeroerd ✓

## 5. Nieuwe tests

Uitbreidingen in `__foundation_selftest` (`workspace.js`):

- **`overlays_hidden_boot`** — bij boot moet *elke* `.mw-overlay`
  computed `display:none` hebben, plus `#attach-bar`, `#mathbar`,
  `#btn-cancel`. Directe regressiedekking voor defect 1a.
- **`mathsrc_close_paths`** — binnen de bestaande
  `math_source_dialog`-flow:
  - openen via klik op `.md-math` → dialoog zichtbaar met bron
  - sluiten via `data-close` (X/Sluiten) → `hidden` én computed
    `display:none`
  - heropenen → Escape (`keydown` op document) → gesloten
  - klik op `.md-math` met `dataset.latex=''` → dialoog blijft
    verborgen (lege-bron guard)
  - composer (`#composer-input`) nog enabled na alle paden

Bestaande `math_source_dialog`-check blijft ongewijzigd van
verwachting (openen + bron-inhoud) — de close-regressie zit er nu
naast.

## 6. Resultaten regressietests

| Suite | Resultaat |
|---|---|
| `test_marwanai_web_foundation/chat/r4d/r4e/r4f` | **116/116 PASS** (13s) |
| `apps.marwanai_web.host --selftest --mock-ai` (echte WebView2, echte boot) | **Alle checks PASS**, 0 console errors — incl. `js_overlays_hidden_boot=PASS`, `js_mathsrc_close_paths=PASS`, `js_math_source_dialog=PASS` |
| GUI-e2e `tools/r4g_mathstudio_e2e.py` (echte launcher → subprocess → bridge → IPC) | **8/8 runs PASS** + fallback PASS; `ipc_edge=REVIEW` = bekend cosmetisch blank-open (gedocumenteerd, niet opgelost); 0 orphan-processen van deze run |

**E2e-detail (19:40–19:44):** worksheet PASS, cancel PASS, ipc_fail
PASS („Kon Math Studio niet openen (URLError)…"), multi PASS,
double PASS, spam PASS, walkthrough PASS (`math_in_answer` =
MODEL-DEPENDENT, zelfde als R4h), fallback PASS
(NO_WEBVIEW2_RUNTIME → notify → cooldown → echte Tk-vensters).
`provider_mode` temporary `local_only` → exact hersteld.

**Harness-noise (niet-product):** na het schrijven van
`tools/r4g_e2e_result.json` gooide de Tk-`root.destroy()` een
`AttributeError` in CTk `DropdownMenu._font` — bekende
teardown-volgorde-fragiliteit van customtkinter bij het
vernietigen van een window met open optionmenu; de harness-python
bleef in mainloop hangen en is handmatig beëindigd (resultaten
waren al volledig weggeschreven). De fout zit in de
Tk-fallback-kant, niet in `marwanai_web`.

## 7. Bevestiging workspace-start + dialoogfunctioneren

- **Workspace start schoon:** de mock-ai selftest boot de volledige
  echte stack (HTTP-host → WebView2 → bridge-handshake → session
  restore → selftest) zonder enige zichtbare overlay;
  `overlays_hidden_boot=PASS` bewijst computed `display:none` op
  álle dialogs.
- **LaTeX-dialoog functioneert:** `math_source_dialog=PASS`
  (openen + bron-weergave) en `mathsrc_close_paths=PASS`
  (X, Escape, lege-bron-guard, composer bruikbaar na sluiting).
- **GUI-e2e:** [VUL IN: resultaat r4g_mathstudio_e2e — runs/fallback]

## 8. Opmerkingen / niet-doelen

- Het „automatisch openen" was geen JS-initiatiepad; er is geen
  auto-open-logica toegevoegd of verwijderd — de dialoog existed
  altijd, hij was alleen nooit echt verborgen.
- Backdrop-klik sluit bewust *niet* (consistent met alle andere
  dialogs in deze workspace; geen onbedoelde acties).
- De i18n-label „marwanai_f.confirm" toont in NL-context als
  „Bevestigen" — dit is de Sluiten-knop; wired en functioneel.
- 9× m64 + 1× math_html Tk-regressies: onaangeroerd, independent
  van deze fix (zie Release Readiness Review §10).

## 9. Herstart-instructie voor de eigenaar

```powershell
cd "C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS"
.venv\Scripts\python.exe main.py
# → open de tegel "MARWANA CHAT"
```

Of in één keer: `$env:MARWANAOS_AUTOOPEN="MARWANA CHAT"; .venv\Scripts\python.exe main.py`

Verwachting: workspace start **zonder** modal. Test optioneel:
klik op een gerenderde formule in een antwoord → „LaTeX-bron" opent
met inhoud; X, Escape en Sluiten sluiten allemaal; chat blijft
gebruikbaar. Terug naar Tkinter: Instellingen → Marwan Chat →
Interface → „Klassieke interface" (ongewijzigd).

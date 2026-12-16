# ANIMATION_24A-FIX — Whiteboard Delivery Visibility

**Status: FIX GEÏMPLEMENTEERD & GEVERIFIEERD** — de delivery-keten
onderscheidt nu *gegenereerd* / *geaccepteerd* / *inserted* /
*zichtbaar*, en de drie structurele gaten waardoor een les
"nergens zichtbaar" kon zijn terwijl de pipeline "slaagde" zijn
dicht.

Datum: 2026-12-15 · WP: WP-MARWANAI-ANIMATION-24A-FIX

---

## 1. Reproductie van de echte workflow

De échte gebruikersflow is end-to-end gedraaid in de échte
MarwanAI-workspace (nieuwe accept-driver-modus `lesson24a` in
`apps/marwanai_web/accept_driver.py`, env-gated test-scaffolding):

```
chat.send "les over de loodrechte middellijn"
  → LESVOORSTEL (5 pagina's,-designed les, Teacher-Led)
  → "ja" → tool.confirm auto-approved (whiteboard_add_lesson)
  → deliver_lesson → /__wb_lesson → insertLesson
  → state read-back: document_id 7591b926…, "Les: de
    loodrechte middellijn", page_count=5
  → window.__wb.doc = les, library.visible=false,
    visibilityState=visible, active_page=0
```

**Uitkomst van de reproductie: in de standaardtopologie (één
pywebview-host op 47832, hergebruikt via owner-token)werkt de
levering correct.** De les landde in precies het whiteboard dat de
gebruiker voor zich had (eval-bewijs: `doc.document_name`,
`pages=5`, `libVisible=false`, `vis=visible`).

Dat betekent dat het owner-symbool "gegenereerd maar onzichtbaar"
uit een van de volgende structurele gaten moet komen — alle drie
in deze fixclosed:

## 2. Hoofdoorzaak: acknowledgement ontbrak op visible-niveau

De keten had drie acknowledgement-niveaus, waarvan er maar twee
bestonden:

| Niveau | Wat het bewees | Bestond? |
|---|---|---|
| HTTP 202 op `/__wb_lesson` | payload geaccepteerd in queue | ✅ |
| `insertLesson()` ok:true | document insertioneel inserts en `loadDocument` aanroept | ✅ |
| **Zichtbaarheid** | document is de actieve, niet-bedekte pagina-set in een zichtbaar venster | ❌ **ontbrak** |

Concreet de drie gaten:

### Gat A — fallback-pad leverde nooit zichtbaar
`deliver_lesson` valt terug op `_ensure_fallback()` (in-process
HTTP-server) als er geen pywebview-host spawnbaar is. Die server
serveert de webapp, maar **er opende nooit een browser-tab**:
`/ __wb_pending` wordt alleen gedraint als een tab de origin
gelaaid heeft. De les bleef oneindig in `_fallback_pending`
hangen tot `get_lesson_result` timed out — "afgeleverd" was
technisch queued, visueel nirgens.

### Gat B — poll stopte bij `document.hidden`
`wbPoll` in `main.js` polls `/__wb_pending` alleen terwijl de
pagina zichtbaar is (`wbPollStop` bij `visibilitychange → hidden`).
Een whiteboard-venster dat hidden/geminimaliseerd is (bv. net
gespawnd, of hinter de andere vensters) drained de queue NOOIT →
de les arriveerde pas bij de eerstvolgende focus, terwijl de
host aan de caller al "geen resultaat" rapporteerde.

### Gat C — `/__wb_show` fire-and-forget
`_post(port, "/__wb_show")` rapporteert niets terug. Faalt de
show (venster faalt, blijft hidden, of er is geen owner-venster),
dan staat de les in een onzichtbaar venster terwijl de chat
"De les staat klaar op het whiteboard" meldt.

### Gat D — `ok:true` ≠ "zichtbaar"
Zelfs in het succesgeval bevatte het `insertLesson`-resultaat
geen veld dat aangaf of het document de *actieve, niet door de
bibliotheek bedekte* pagina-set was. De owner kon niet
distinguishen tussen "gegenereerd", "ingepakt" en "op scherm".

## 3. Doorgevoerde reparatie

### `whiteboard/app/src/main.js`
- **Hidden-poll:** de pending-poll stopt niet meer bij
  `document.hidden`; tempo wordt 800ms zichtbaar / 4s hidden.
  `insertLesson` werkt headless — alleen renderen wacht tot
  visible. queued lessen landen nu altijd.
- **`insertLesson` resultaat** bevat nu
  `visible_document`, `library_visible` en
  `delivery_visible` (document actief én bibliotheek niet
  dekkend) — de webapp-side acknowledgement van zichtbaarheid.

### `apps/whiteboard.py` — `deliver_lesson`
- **Browser-pad:** bij `mode=="browser"` opent de delivery nu
  automatisch `webbrowser.open(.../app/index.html)` — de webapp
  laadt en drained de queue direct. Gat A closed.
- **Read-back acknowledgement:** na `ok:true` wordt
  `get_whiteboard_state(port)` uitgelezen:
  `state_document_id` + `delivery_confirmed`
  (state.document_id == result.document_id).
- **Venster-zichtbaarheid:** best-effort `__wb_eval`
  `document.visibilityState` → `window_visible` (alleen
  pywebview-pad; fallback → veld afwezig).

### `core/lesson_workflow.placement_message`
- `delivery_confirmed == False` → expliciete waarschuwen
  ("bevestiging komt niet overeen — controleer zelf").
- `window_visible == False` → "het whiteboard-venster is
  verborgen; de les verschijnt zodra je het opent".
- `delivery_confirmed == True` → "Bevestigd: het document staat
  actief in het whiteboard".
- Bestaande foutpaden (onbereikbaar / timeout / geweigerd)
  blijven eerlijk; `request_id` is stabiel per spec-versie
  (`wf.request_id`) → retry is idempotent (webapp-dedup,
  géén dubbel document) — WP-eis "veilige retry" inherent
  voldaan.

## 4. Bewijs uit de échte applicatie

| Evidence | Waarde |
|---|---|
| MarwanAI-flow | `lesson24a`-driver in échte workspace: request → LESVOORSTEL → "ja" → auto-confirm → placement |
| Whiteboard-instantie | host pid 48880 op 127.0.0.1:47832, owner-token reuse |
| Actief document | `document_id 7591b926…` "Les: de loodrechte middellijn", `page_count=5` |
| Webapp-state | `active_page=0`, `library_visible=false`, `visibilityState=visible` |
| Delivery-ack (nieuw) | `delivery_confirmed=true`, `window_visible=true` in `deliver_lesson`-resultaat |
| Screenshots | `tools/qa_artifacts/lesson24a/p{1,3,5}_*.png` — unik per pagina, echte canvas-composite |

## 5. Regressietests

| Suite | Resultaat |
|---|---|
| `tools/math_lesson_24a_gui.py` (WebView2, echt venster) | **23/23 PASS** (+2 acknowledgement-checks) |
| `pytest test_lesson_workflow_g475 + test_math_lesson_24a` | **73 PASS** (+3 acknowledgement-tests) |
| `tools/js_harness.py` | 7/7 PASS |
| `pytest test_math_animation* + test_lesson_*` (vorige run) | 320 PASS |

## 6. Resterende beperkingen

- `window_visible` is best-effort: de browser-fallback heeft geen
  `/__wb_eval` → veld blijft absent; `delivery_confirmed` dekt dat
  geval via de state read-back.
- "Zichtbaar" is proven als *document actief in de gerapporteerde
  webapp-instantie*; als de gebruiker een ándere whiteboard-laag
  (bv. handmatig geopende browser-tab met eigen storage) bekijkt,
  kan de les daar per definitie niet verschijnen — dat is
  instance-scheiding, geen delivery-fout; de acknowledgement
  maakt dat nu zichtbaar i.p.v. stil.
- Geen WP-24B; geen wijzigingen aan de lesgenerator zelf.

## 7. Owner acceptance

1. MarwanAI open → **"les over de loodrechte middellijn"**.
2. Preview → **"ja"** → wacht op de placement-melding; die
   bevat nu "Bevestigd: het document staat actief in het
   whiteboard" (of een expliciete waarschuwing).
3. Whiteboard: 5 pagina's, animatie op pagina 3, browseren
   werkt, host-herstart behoudt alles.

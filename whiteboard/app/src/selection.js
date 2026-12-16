// SelectionCoordinator (3C.9U1-B) — app-side facade boven de
// bestaande selectie-modellen (Optie B uit de U1-A-audit).
//
// De coordinator VERVANGT niets: QuickdrawSelection (editor.selection,
// Set van shape-id's) en MathSelection (mathOverlay.selection, Set van
// object-id's) blijven de enige bron van waarheid. De coordinator
// biedt een domein-neutrale union-view plus een eigen change-event,
// zodat latere fasen (U2 mixed hit-test/marquee, U3 gemengde
// acties + compound undo) één consistent model hebben.
//
// Objectreferentie: { d: 'q'|'m', id } — bestaande ID's, geen tweede
// ID-systeem. De domeinprefix ('q:'/'m:') correspondeert met de
// snap-oid-conventie in snap.js. De actieve pagina is impliciet:
// beide native selecties zijn per pagina gescoped (QD-editor is per
// pagina instanties; mathOverlay.setMode wist bij paginawissel).
//
// Gedragsbehoud: refs() filtertallenaf zonder de native selecties te
// muteren — pruning is read-only. Events zijn advisory; native
// selectiepaden (klik, shift, marquee, vertex, drag, toetsen) zijn
// onaangeroerd.
//
// U3-contract (documentatie, nog niet geïmplementeerd):
//   - refs()                  → ObjRef[] van de actuele selectie
//   - on('change', fn)        → vuurt bij elke 
//                               selectiewijziging (refs-array)
//   - Toekomstige gemengde actiemethoden vereisen per domein een
//     transaction-primitive die de coordinator kan compositen:
//     QD: store.beginBatch/endBatch + store.update/remove
//     Math: pushMathUndo(page) + mutateMath(page, fn)
//   - Compound undo vereist een marker die beide stacks aanroept
//     als één logische stap; de atomairiteit daarvan wordt in U3
//     apart ontworpen en getest (U1-A fallback is NIET bewezen
//     crashveilig — geen aannames overnemen).

import { mathObjects } from './math/objects.js'

export const qRef = (id) => ({ d: 'q', id })
export const mRef = (id) => ({ d: 'm', id })
// conceptmap-node: mapId + nodeId in één ref; '::' is veilig omdat
// beide id's alfanumeriek zijn ('cm…'/'n…')
export const cRef = (mapId, nodeId) => ({ d: 'c', id: mapId + '::' + nodeId })
export const parseCRef = (id) => {
  const i = typeof id === 'string' ? id.indexOf('::') : -1
  return i > 0 ? { mapId: id.slice(0, i), nodeId: id.slice(i + 2) } : null
}
export const refKey = (r) => (r ? r.d + ':' + r.id : '')

export class SelectionCoordinator {
  // hooks: { getPage(), getEditor(), getOverlay() } — live reads;
  // geen listeners op editor/overlay-niveau hier vastgelegd (de
  // aanroeper decideert wanneer notify() vuurt: editor 'selection'-
  // event, mathOverlay onSelectionChange, store.listen, paginawissel).
  constructor({ getPage, getEditor, getOverlay } = {}) {
    this._getPage = getPage
    this._getEditor = getEditor
    this._getOverlay = getOverlay
    this._listeners = new Set()
    this._sig = null   // signature van de laatste gemelde selectie
    this._page = null  // pagina-object van de laatste evaluate
  }

  // Union van beide native selecties, gefilterd op bestaande objecten.
  // Read-only: mutateert editor.selection/mathOverlay.selection nooit.
  refs() {
    const page = this._getPage?.()
    const ed = this._getEditor?.()
    const mo = this._getOverlay?.()
    if (!page) return []
    const out = []
    const seen = new Set()
    const push = (d, id) => {
      const k = d + ':' + id
      if (seen.has(k)) return
      seen.add(k)
      out.push({ d, id })
    }
    // Quickdraw-kant: shape-id's; pruning via store.has (dode id's
    // kunnen na verwijdering nog even in de Set zitten)
    const qsel = ed?.selection
    if (qsel && qsel.size && ed.store?.has) {
      for (const id of qsel) {
        if (ed.store.has(id)) push('q', id)
      }
    }
    // Math-kant: object-id's; pruning via de actuele objects-array
    const msel = mo?.selection
    if (msel && msel.size) {
      const ids = new Set()
      for (const o of mathObjects(page)) ids.add(o.id)
      for (const id of msel) {
        if (ids.has(id)) push('m', id)
      }
    }
    // Conceptmap-kant (WP-TOUCH-AND-UNIVERSAL-SELECTION-01): node-id's
    // uit de cmap-runtime-selectie; pruning via de live maps zodat
    //undo/verwijderde nodes nooit stale refs opleveren
    const crefs = mo?.cmapRefs?.()
    if (crefs?.length) {
      const live = new Set()
      for (const m of page.extensions?.conceptmap?.maps || []) {
        for (const n of m.nodes || []) live.add(m.id + '::' + n.id)
      }
      for (const r of crefs) {
        const k = r.mapId + '::' + r.nodeId
        if (live.has(k)) push('c', k)
      }
    }
    return out
  }

  // is ref  de selectie? (behulp voor U2 hit-test/facade)
  has(ref) {
    if (!ref) return false
    const k = refKey(ref)
    for (const r of this.refs()) if (refKey(r) === k) return true
    return false
  }

  // Herbereken de signature envuurt 'change' bij een echte delta.
  // Idempotent: herhaalde notify() zonder selectiewijziging is stil.
  // Paginawissel wordt automatisch gedekt: refs() is live en beide
  // native selecties zijn op de nieuwe pagina leeg.
  notify() {
    const page = this._getPage?.()
    const r = this.refs()
    const sig = (page ? String(page.page_id) : '?') + '|' +
      r.map(refKey).sort().join(',')
    if (sig === this._sig && page === this._page) return
    this._sig = sig
    this._page = page
    this._emit('change', r)
  }

  //:event registration; fn(refs) vuurt met de actuele ObjRef[].
  // Retourneert een unsubscribe-functie.
  on(ev, fn) {
    if (ev !== 'change' || typeof fn !== 'function') return () => {}
    this._listeners.add(fn)
    return () => this._listeners.delete(fn)
  }

  _emit(ev, refs) {
    for (const fn of [...this._listeners]) {
      try { fn(refs) } catch (e) { console.warn('selection listener failed', e) }
    }
  }
}

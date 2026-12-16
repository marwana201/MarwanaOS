// Unified Action History (3C.9U3-B) — één runtime-only geschiedenisstack
// per pagina voor BOTH domeinen. Vervangt de native QD-undos/redos en de
// math _mathHistory als bron voor undo/redo; de native structs blijven
// bestaan maar worden niet (meer) gevuld.
//
// Entries zijn richtings-agnostisch — hetzelfde object migreert tussen
// de undo- en redo-stack:
//   { t:'q', diff }                      Quickdraw: composed netDiff
//   { t:'m', before, after }             Math: JSON-snapshots van objects[]
//   { t:'c', before, after }             Conceptmap: JSON-snapshots van maps[]
//   { t:'x', qDiff, mBefore, mAfter }    Mixed (U3-C+): beide domeinen
//
// Toepassingsvolgorde (spec §5): een entry wordt pas van stack gewisseld
// NADAT de toepassing succesvol was. Faalt de toepassing, dan blijft de
// entry op de oorspronkelijke stack staan en krijgt de gebruiker een
// console.error — nooit een stille pseudo-slag.
//
// Gekende limieten (eerlijk): history is runtime-only (verdwijnt bij
// herladen, net als voorheen); een browsercrash/OOM mid-toepassing kan
// de documentstate partieel achterlaten — compensatie is best-effort.
// Observers kunnen transient states zien (store.emit per transact);
// alle downstream-consumers (save/thumb/snap) zijn idempotent/gedebounced.

import { invertDiff, isDiffEmpty, netDiff } from '../../quickdraw/packages/core/src/store.js'
import { restoreMathObjects } from './math/objects.js'
import { restoreConceptMaps } from './conceptmap/model.js'

export const UNI_HIST_CAP = 256

const hist = (page) =>
  page._uniHist || (page._uniHist = { undo: [], redo: [] })

export function uniCanUndo(page) { return hist(page).undo.length > 0 }
export function uniCanRedo(page) { return hist(page).redo.length > 0 }

// Registreert één successfulle gebruikersactie. Retourneert false bij
// no-op entries (leeg diff, identieke snapshots) — mislukte acties
//coming nooit hierlangs.
export function uniPush(page, entry) {
  const h = hist(page)
  let e = entry
  if (e.t === 'q') {
    const d = netDiff(e.diff)
    if (isDiffEmpty(d)) return false
    e = { t: 'q', diff: d }
  } else if (e.t === 'm' || e.t === 'c') {
    if (e.before === e.after) return false
  } else if (e.t === 'x') {
    const qd = netDiff(e.qDiff || {})
    const cmapSame = e.cBefore == null || e.cBefore === e.cAfter
    if (isDiffEmpty(qd) && e.mBefore === e.mAfter && cmapSame) return false
    e = { t: 'x', qDiff: qd, mBefore: e.mBefore, mAfter: e.mAfter,
          ...(e.cBefore != null ? { cBefore: e.cBefore, cAfter: e.cAfter } : {}) }
  } else {
    console.error('uniHist: onbekend entry-type', e && e.t)
    return false
  }
  h.undo.push(e)
  if (h.undo.length > UNI_HIST_CAP) h.undo.shift()
  h.redo.length = 0
  try { page.store?._notifyHistory?.() } catch { /* listener-fouten negeren */ }
  return true
}

// QD-diff toepassen als user-edit zonder nieuwe history te pushen —
// exact het native _applyingHistory-patroon.
function qdApply(page, diff) {
  const store = page.store
  store._applyingHistory = true
  try {
    store.applyDiff(diff, 'user')
  } finally {
    store._applyingHistory = false
  }
}

// Pas een entry toe in de gevraagde richting. Gooit bij falen; de
// './x'-dispatcher compenseert domein-partieel. Retourneert true bij
// volledig succes.
function applyEntry(page, e, dir) {
  if (e.t === 'q') {
    const d = dir === 'undo' ? invertDiff(e.diff) : e.diff
    try {
      qdApply(page, d)
    } catch (err) {
      // best-effort: inverse diff draait eentoegepaste diff terug
      try { qdApply(page, invertDiff(d)) } catch (e2) {
        console.error('uniHist: qd-compensatie mislukt', e2)
      }
      throw err
    }
    return true
  }
  if (e.t === 'm') {
    restoreMathObjects(page, dir === 'undo' ? e.before : e.after)
    return true
  }
  if (e.t === 'c') {
    restoreConceptMaps(page, dir === 'undo' ? e.before : e.after)
    return true
  }
  // 'x': qd eerst, daarna math, daarna cmap (WP-UNIVERSAL-SELECTION-01);
  // bij een latere domein-falen worden eerdere gedomeinen gecompenseerd.
  const qdDiff = dir === 'undo' ? invertDiff(e.qDiff) : e.qDiff
  const mSnap = dir === 'undo' ? e.mBefore : e.mAfter
  const cSnap = e.cBefore != null ? (dir === 'undo' ? e.cBefore : e.cAfter) : null
  qdApply(page, qdDiff) // faalt → math+cmap onaangeroerd → doorlaten
  try {
    restoreMathObjects(page, mSnap)
  } catch (err) {
    try { qdApply(page, dir === 'undo' ? e.qDiff : invertDiff(e.qDiff)) } catch (e2) {
      console.error('uniHist: x-compensatie (qd) mislukt', e2)
    }
    throw err
  }
  if (cSnap != null) {
    try {
      restoreConceptMaps(page, cSnap)
    } catch (err) {
      try { restoreMathObjects(page, dir === 'undo' ? e.mAfter : e.mBefore) } catch (e3) {
        console.error('uniHist: x-compensatie (math) mislukt', e3)
      }
      try { qdApply(page, dir === 'undo' ? e.qDiff : invertDiff(e.qDiff)) } catch (e4) {
        console.error('uniHist: x-compensatie (qd) mislukt', e4)
      }
      throw err
    }
  }
  return true
}

function afterApply(page, entry) {
  try { page.store?._notifyHistory?.() } catch { /* negeren */ }
  // math-wijzigingen emitten geen store-diff → scene-refresh seperaat
  // nodig (contentV/render/save); qd-only entries doet de store.emit al.
  if (entry.t !== 'q') {
    try { page._onHistApplied?.() } catch { /* negeren */ }
  }
}

//spec §5: peek → apply → bij succes verplaatsen → listeners. Bij fout
//blijft de entry staan en komt er een diagnose in de console.
export function uniUndo(page) {
  const store = page.store
  // native-pariteit: een open batch (bv. nudge) wordt eerst geflusht —
  // dan is óók díe entryUNDO-klaar
  try { store?.endBatch?.() } catch { /* negeren */ }
  const h = hist(page)
  const e = h.undo[h.undo.length - 1]
  if (!e) return false
  try {
    applyEntry(page, e, 'undo')
  } catch (err) {
    console.error('uniHist undo mislukt — entry blijft staan:', err)
    return false
  }
  h.undo.pop()
  h.redo.push(e)
  afterApply(page, e)
  return true
}

export function uniRedo(page) {
  const h = hist(page)
  const e = h.redo[h.redo.length - 1]
  if (!e) return false
  try {
    applyEntry(page, e, 'redo')
  } catch (err) {
    console.error('uniHist redo mislukt — entry blijft staan:', err)
    return false
  }
  h.redo.pop()
  h.undo.push(e)
  afterApply(page, e)
  return true
}

// Lesmodus — geïsoleerde werkkopie van het document.
//
// Enter: het ORIGINAL-document blijft onaangeroerd in geheugen én
// backend (vooraf geflusht). De werkkopie krijgt een eigen
// document_id ('les-…'), zodat óók een per ongeluk geslaagde save
// het origineel nooit kan overschrijven — backend.save() werkt
// per document_id.
//
// Exit "weggooien": alleen referenties terugwisselen; het origineel
// was nooit gemuteerd. Exit "bewaren": replace() slaat de kopie op
// als NIEUW document in de bibliotheek — origineel blijft onaangeroerd.

import { WhiteboardDocument } from './document.js'

// Diepe kopie van een document voor de lesmodus:
// - eigen document_id en naam met ' (les)'-suffix
// - page_id's identiek (activeer dezelfde pagina na terugkeer)
// - Quickdraw undo/redo-stacks best-effort gekopieerd (diffs zijn
//   platte JSON-objecten; bij falen start de kopie met schone history)
export function cloneDocumentForLesson(doc, { suffix = ' (les)' } = {}) {
  const json = JSON.parse(JSON.stringify(doc.toJSON()))
  const copy = WhiteboardDocument.fromJSON(json)
  copy.document_id = 'les-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 7)
  copy.document_name = (doc.document_name || 'Document') + suffix
  copy.created_at = new Date().toISOString()
  copy.modified_at = copy.created_at
  // per pagina: kopieer Quickdraw history-stacks (best effort)
  for (let i = 0; i < doc.pages.length && i < copy.pages.length; i++) {
    const src = doc.pages[i].store, dst = copy.pages[i].store
    try {
      dst.undos = JSON.parse(JSON.stringify(src.undos || []))
      dst.redos = JSON.parse(JSON.stringify(src.redos || []))
    } catch { /* history niet kopieerbaar → schone start, geen ramp */ }
    // math-undo is runtime-only (page._mathHistory); evenzo mee kopiëren
    if (doc.pages[i]._mathHistory) {
      copy.pages[i]._mathHistory = JSON.parse(JSON.stringify(doc.pages[i]._mathHistory))
    }
    // unified action history is runtime-only (page._uniHist)
    if (doc.pages[i]._uniHist) {
      copy.pages[i]._uniHist = JSON.parse(JSON.stringify(doc.pages[i]._uniHist))
    }
  }
  return copy
}

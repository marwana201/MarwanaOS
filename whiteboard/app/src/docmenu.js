// ⋮-menu model (WP-WHITEBOARD-MENU-OPTIMIZATION-01).
// Pure descriptor-laag: bouwt de item-boom voor het documentmenu
// zonder DOM. _toggleDocMenu (main.js) rendert deze boom; tests
// valideren structur en gating zonder browser.
//
// Node-vormen:
//   { type:'cap',  text }                    — sectiekop
//   { type:'sep' }                           — scheidingslijn
//   { type:'item', text, hint?, run }        — actie
//   { type:'sub',  text, hint?, children }   — submenu (Delen/…)

export function docMenuModel(app, { inLesson = false, t = null, shareT = null,
    geoPickExisting = null, geoNewInStudio = null } = {}) {
  const T = t || ((k, v) => (typeof window !== 'undefined' && window.t ? window.t(k, v) : k))
  const ST = shareT || T
  const tt = T, st = ST
  const N = []
  const cap = (text) => N.push({ type: 'cap', text })
  const sep = () => N.push({ type: 'sep' })
  const item = (text, run, hint) => N.push({ type: 'item', text, run, hint })
  const sub = (text, children, hint) => N.push({ type: 'sub', text, children, hint })

  if (!inLesson) {
    cap(tt('whiteboard.menu.document'))
    item(tt('whiteboard.menu.new_doc'), () => app.newDocument())
    item(tt('whiteboard.menu.duplicate_doc'), () => app.duplicateDocument())
    item(tt('whiteboard.menu.save_now'), () => app.docStore.flush())
    sep()
    item(tt('whiteboard.menu.library'), () => app.library?.show())
    item(tt('whiteboard.menu.save_template'), () => app._saveCurrentAsTemplate())
    sep()
    item(tt('whiteboard.menu.settings'), () => app._openSettings())
    sep()
  }

  // ---- Delen: share-dialog + beheer van gedeelde lessen ----
  if (!inLesson) {
    sub(tt('whiteboard.menu.share'), [
      { type: 'item', text: st('whiteboard.share.menu_share'),
        run: () => app.shareUI?.openShareDialog() },
      { type: 'item', text: st('whiteboard.share.menu_manage'),
        run: () => app.shareUI?.openManager() },
    ])
  }

  // ---- Importeren: Bestanden / GeoGebra / MarwanaOS ----
  const importChildren = [{ type: 'cap', text: tt('whiteboard.menu.files') },
    { type: 'item', text: tt('whiteboard.menu.pdf_open'), run: () => app.openPdf() },
    { type: 'item', text: tt('whiteboard.menu.image_insert'),
      run: () => app.qd?.editor.pickImage?.() }]
  if (!inLesson) {
    importChildren.push(
      { type: 'cap', text: 'GeoGebra' },
      { type: 'item', text: tt('whiteboard.geo.menu_existing'),
        run: () => geoPickExisting?.(app) },
      { type: 'item', text: tt('whiteboard.geo.menu_new'),
        run: () => geoNewInStudio?.(app) },
      { type: 'cap', text: 'MarwanaOS' },
      { type: 'item', text: tt('whiteboard.menu.mwbd_import'),
        run: () => app.importDocument() })
  }
  sub(tt('whiteboard.menu.import'), importChildren)

  // ---- Exporteren ----
  const exportChildren = [
    { type: 'item', text: tt('whiteboard.menu.pdf_export'),
      run: () => app._openExportDialog() },
    { type: 'item', text: tt('whiteboard.menu.shot_copy'),
      run: () => app._copyRegionImage() }]
  if (!inLesson) {
    exportChildren.push(
      { type: 'item', text: tt('whiteboard.menu.mwbd_export'),
        run: () => app.exportDocument() })
  }
  sub(tt('whiteboard.menu.export'), exportChildren)

  sep()

  // ---- Les-gereedschap (ongewijzigd, lesmodus-beschikbaar) ----
  cap(tt('whiteboard.menu.lesson'))
  item(tt('whiteboard.menu.block_insert'), () => app._openBlockDialog())
  item(tt('whiteboard.menu.lesson_clock'), () => app.lessonTimer.toggle(),
       app.lessonTimer?.visible ? tt('whiteboard.menu.hide') : tt('whiteboard.menu.show'))
  item(tt('whiteboard.menu.calculator'), () => app.calculator.toggle(),
       app.calculator?.visible ? tt('whiteboard.menu.hide') : tt('whiteboard.menu.show'))
  item(tt('whiteboard.menu.spotlight'), () => app._toggleSpotlight(), 'X — dim + spotlight')
  sep()
  item(tt('whiteboard.menu.reload'), () => location.reload(), tt('whiteboard.menu.reload_hint'))
  return N
}

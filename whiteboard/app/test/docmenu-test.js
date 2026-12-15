// WP-WHITEBOARD-MENU-OPTIMIZATION-01: docmenu-modelstructuur + dispatch.
// Draait onder tools/js_harness.py (V8). Geen DOM nodig — de model is pure data.

const T = (k) => 'T:' + k
const ST = (k) => 'S:' + k
const calls = []
const app = {
  newDocument: () => calls.push('newDocument'),
  duplicateDocument: () => calls.push('duplicateDocument'),
  docStore: { flush: () => calls.push('flush') },
  library: { show: () => calls.push('library') },
  _saveCurrentAsTemplate: () => calls.push('saveTemplate'),
  _openSettings: () => calls.push('settings'),
  shareUI: {
    openShareDialog: () => calls.push('shareDialog'),
    openManager: () => calls.push('shareManager'),
  },
  openPdf: () => calls.push('openPdf'),
  qd: { editor: { pickImage: () => calls.push('pickImage') } },
  importDocument: () => calls.push('importMwbd'),
  exportDocument: () => calls.push('exportMwbd'),
  _openExportDialog: () => calls.push('exportPdf'),
  _copyRegionImage: () => calls.push('copyShot'),
  _openBlockDialog: () => calls.push('blockDialog'),
  _toggleSpotlight: () => calls.push('spotlight'),
  lessonTimer: { visible: false, toggle: () => calls.push('lessonClock') },
  calculator: { visible: true, toggle: () => calls.push('calculator') },
}
const geoPick = (a) => calls.push('geoPick:' + (a === app))
const geoNew = (a) => calls.push('geoNew:' + (a === app))

const subs = (nodes) => nodes.filter((n) => n.type === 'sub')
const items = (nodes) => nodes.filter((n) => n.type === 'item')
const findSub = (nodes, key) => subs(nodes).find((s) => s.text === 'T:' + key)

// ---------- normale modus ----------
let m = docMenuModel(app, { inLesson: false, t: T, shareT: ST, geoPickExisting: geoPick, geoNewInStudio: geoNew })
const topSubs = subs(m).map((s) => s.text)
if (JSON.stringify(topSubs) !== JSON.stringify(['T:whiteboard.menu.share', 'T:whiteboard.menu.import', 'T:whiteboard.menu.export']))
  throw new Error('top-level subs wrong: ' + JSON.stringify(topSubs))
if (!m.some((n) => n.type === 'cap' && n.text === 'T:whiteboard.menu.document'))
  throw new Error('Document cap missing')

// Delen
const share = findSub(m, 'whiteboard.menu.share')
const shareItems = items(share.children)
if (shareItems.length !== 2) throw new Error('Delen children != 2')
if (shareItems[0].text !== 'S:whiteboard.share.menu_share') throw new Error('Delen[0] != share dialog')
if (shareItems[1].text !== 'S:whiteboard.share.menu_manage') throw new Error('Delen[1] != manager')
shareItems[0].run(); shareItems[1].run()
if (calls.join(',') !== 'shareDialog,shareManager') throw new Error('Delen dispatch: ' + calls)
calls.length = 0

// Importeren
const imp = findSub(m, 'whiteboard.menu.import')
const impCaps = imp.children.filter((n) => n.type === 'cap').map((n) => n.text)
if (JSON.stringify(impCaps) !== JSON.stringify(['T:whiteboard.menu.files', 'GeoGebra', 'MarwanaOS']))
  throw new Error('Import caps wrong: ' + JSON.stringify(impCaps))
const impItems = items(imp.children)
if (impItems.length !== 5) throw new Error('Import items != 5: ' + impItems.length)
const byText = Object.fromEntries(impItems.map((i) => [i.text, i]))
byText['T:whiteboard.menu.pdf_open'].run()
byText['T:whiteboard.menu.image_insert'].run()
byText['T:whiteboard.geo.menu_existing'].run()
byText['T:whiteboard.geo.menu_new'].run()
byText['T:whiteboard.menu.mwbd_import'].run()
if (calls.join(',') !== 'openPdf,pickImage,geoPick:true,geoNew:true,importMwbd')
  throw new Error('Import dispatch: ' + calls)
calls.length = 0

// Exporteren
const exp = findSub(m, 'whiteboard.menu.export')
const expItems = items(exp.children)
if (expItems.length !== 3) throw new Error('Export items != 3')
expItems.forEach((i) => i.run())
if (calls.join(',') !== 'exportPdf,copyShot,exportMwbd')
  throw new Error('Export dispatch: ' + calls)
calls.length = 0

// geen dubbelen: share-items mogen niet nog als top-level item voorkomen
if (items(m).some((i) => i.text && i.text.startsWith('S:whiteboard.share.')))
  throw new Error('share items duplicated at top level')

// ---------- lesmodus ----------
m = docMenuModel(app, { inLesson: true, t: T, shareT: ST, geoPickExisting: geoPick, geoNewInStudio: geoNew })
if (subs(m).some((s) => s.text === 'T:whiteboard.menu.share'))
  throw new Error('Delen zichtbaar in lesmodus')
if (m.some((n) => n.type === 'cap' && n.text === 'T:whiteboard.menu.document'))
  throw new Error('Document cap zichtbaar in lesmodus')
const impL = findSub(m, 'whiteboard.menu.import')
if (items(impL.children).length !== 2 || impL.children.filter((n) => n.type === 'cap').length !== 1)
  throw new Error('lesmodus Importeren niet beperkt tot Bestanden')
const expL = findSub(m, 'whiteboard.menu.export')
if (items(expL.children).length !== 2)
  throw new Error('lesmodus Exporteren moet PDF+screenshot zijn')
if (!m.some((n) => n.type === 'cap' && n.text === 'T:whiteboard.menu.lesson'))
  throw new Error('Les cap missing in lesmodus')

// hint-dynamiek: calculator visible → 'hide'
const calcItem = items(m).find((i) => i.text === 'T:whiteboard.menu.calculator')
if (calcItem.hint !== 'T:whiteboard.menu.hide') throw new Error('calculator hint wrong: ' + calcItem.hint)
// harness print 'PASS' zodra geen throw optreedt

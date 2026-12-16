// Minimale repro: app booten → #tb-cmap klik → maps/nodes tellen.
import '../src/main.js'
import { conceptMaps } from '../src/conceptmap/model.js'

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
async function waitApp() {
  for (let i = 0; i < 200 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}
const mapsOf = (p) => conceptMaps(p)
const allNodes = (p) => mapsOf(p).flatMap((m) => m.nodes)

async function run() {
  const app = await waitApp()
  const out = { hasApp: !!app }
  if (app) {
    const page = app.active
    out.pageId = page?.page_id
    out.ovPageId = app.mathOverlay?.hooks?.getPage?.()?.page_id
    out.samePage = app.mathOverlay?.hooks?.getPage?.() === page
    out.mapsBefore = mapsOf(page).length
    out.mapDump = JSON.stringify(mapsOf(page)).slice(0, 600)
    out.docId = app.doc?.document_id
    out.docName = app.doc?.document_name
    out.lsKeys = Object.keys(localStorage).filter(k=>k.includes('wb')).slice(0,10)
    document.getElementById('tb-cmap').click()
    await sleep(50)
    out.mode = app.mathOverlay.mode
    out.mapsAfter = mapsOf(page).length
    out.nodesAfter = allNodes(page).length
    out.mapPageIds = mapsOf(page).map(m => m.id)
    // overlay-pagina ná klik (kan gewisseld zijn?)
    out.ovPageIdAfter = app.mathOverlay?.hooks?.getPage?.()?.page_id
    out.activePageIdAfter = app.active?.page_id
    out.selSize = [...(app.mathOverlay._cmap?.sel?.values()||[])].reduce((a,s)=>a+s.size,0)
    out.editor = !!document.querySelector('.cmap-editor')
  }
  window.__repro = out
  console.log('REPRO', JSON.stringify(out))
}
run().catch(e => { window.__repro = { error: String(e) }; console.error(e) })

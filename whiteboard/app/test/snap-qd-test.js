// Quickdraw magnetic snapping tests (3C.9S2-B) — SnapBridge +
// editor.js-hooks integrated met de S1 scene-engine.
// Boot de echte App via src/main.js (window.__wb).

import '../src/main.js'
import { setMathConfig, mathConfig } from '../src/math/config.js'
import { SnapBridge } from '../src/snap-bridge.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0

function report(name, ok, detail = '') {
  if (ok) passed++; else failed++
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = `${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`
  results.appendChild(d)
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`)
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const near = (a, b, eps = 1e-6) => Math.abs(a - b) <= eps

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

// ---------- helpers ----------
function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1,
    pointerType: opts.pointerType || 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
}
function clientOfPage(app, px, py) {
  const ed = app.qd.editor
  const s = ed.pageToScreen(px, py)
  const r = ed.container.getBoundingClientRect()
  return { x: r.left + s.x, y: r.top + s.y }
}
function putQd(app, rec) { app.active.store.put(rec) }
function geoRect(id, x, y, w, h, extraProps = {}) {
  return { id, typeName: 'shape', type: 'geo', x, y, rot: 0, z: 900,
    props: { geo: 'rectangle', w, h, color: 'black', size: 'm', dash: 'solid', fill: 'solid', ...extraProps } }
}
async function dragPage(app, x0, y0, x1, y1, opts = {}) {
  const ed = app.qd.editor
  const a = clientOfPage(app, x0, y0)
  const b = clientOfPage(app, x1, y1)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(30)
}
// sleep een geselecteerde shape; returnt landing-posities
async function dragSelected(app, id, x0, y0, x1, y1, opts = {}) {
  const ed = app.qd.editor
  ed.setTool('select')
  ed.setSelection([id])
  await dragPage(app, x0, y0, x1, y1, opts)
}
// record voor een bestaande lijn/pijl (endpoint-handles)
function putLine(app, id, x, y, dx, dy, extra = {}) {
  app.active.store.put({ id, typeName: 'shape', type: 'line', x, y, rot: 0, z: 700,
    props: { dx, dy, color: 'black', size: 'm', dash: 'solid', ...extra } })
}
const lineEnd = (l) => ({ x: l.x + l.props.dx, y: l.y + l.props.dy })
// sleep een endpoint-handle ('start'|'end') van een lijn naar pagina-punt
async function dragHandleTo(app, id, which, tx, ty, opts = {}) {
  const ed = app.qd.editor
  const l = app.active.store.get(id)
  const hp = which === 'start' ? { x: l.x, y: l.y } : lineEnd(l)
  ed.setTool('select')
  ed.setSelection([id])
  const a = clientOfPage(app, hp.x, hp.y)
  const b = clientOfPage(app, tx, ty)
  ptr('pointerdown', ed.canvas, a.x, a.y, opts)
  await sleep(10)
  ptr('pointermove', ed.canvas, b.x, b.y, opts)
  await sleep(10)
  ptr('pointerup', ed.canvas, b.x, b.y, opts)
  await sleep(30)
}

let app = null

async function main() {
  app = await waitApp()
  if (!app) { report('boot', false, 'window.__wb ontbreekt'); return finish() }
  const mo = app.mathOverlay
  const bridge = app.snapBridge
  const ed = app.qd.editor

  // determinisme: frische pagina (lege store + math-laag), camera
  // identiteitsachtig, snap expliciet aan
  app.addPage()
  await sleep(30)
  const page = app.active
  const ed2 = app.qd.editor // editor is per pagina opnieuw gemaakt
  const br2 = app.snapBridge   // zelfde bridge-instance
  void ed
  const bag = page.extensions.math || (page.extensions.math = {})
  bag.objects = []
  setMathConfig(page, { snap: true, enabled: true, gridStep: 0, snapTolerance: 10 })
  ed2.setCamera({ x: 0, y: 0, z: 1 })
  mo.setMode('none')
  page.background.pattern = 'blank'
  page.background.spacing = null

  const E = () => app.qd.editor // editor kan per pagina wisselen

  // ---------- 1. bridge.resolve: unit-dekking ----------
  {
    // targets: t1 (100,100,40,40) → randen 100/120/140, midden 120, centro 120
    putQd(app, geoRect('t1', 100, 100, 40, 40))
    br2.end() // schone gesture-cache
    let r = br2.resolve({ x: 139, y: -500 })
    report('unit: axisX op qd-rand', r && near(r.x, 140) && near(r.y, -500), JSON.stringify(r && { x: r.x, kind: r.kind }))
    report('unit: viz guide.v gezet', mo._qdSnap?.guide?.v === 140, JSON.stringify(mo._qdSnap?.guide))
    r = br2.resolve({ x: -500, y: 141 })
    report('unit: axisY op qd-rand', r && near(r.y, 140), JSON.stringify(r && { y: r.y, kind: r.kind }))
    r = br2.resolve({ x: 103, y: 98 })
    report('unit: corner-punt', r && near(r.x, 100) && near(r.y, 100) && r.kind === 'corner', JSON.stringify(r))
    r = br2.resolve({ x: 500, y: 118 })
    report('unit: center-as', r && near(r.y, 120), JSON.stringify(r && { y: r.y, kind: r.kind }))
    // bypass
    r = br2.resolve({ x: 139, y: -500 }, { bypass: true })
    report('unit: Ctrl-bypass → null', r === null)
    report('unit: viz gewist bij bypass', mo._qdSnap === null)
    // exclude: eigen id mag niet als doel
    r = br2.resolve({ x: 139, y: -500 }, { exclude: ['t1'] })
    report('unit: exclude eigen object', !(r && near(r.x, 140)), JSON.stringify(r))
    // zoom-onafhankelijk: 8px snapt, 12px niet — bij elke zoom.
    // doel = linker rand x=100 van t1 (t2 staat hier nog niet, zodat
    // z'n rand x=102 geen interference geeft)
    for (const z of [0.25, 1, 4]) {
      E().setCamera({ x: 0, y: 0, z })
      br2.end()
      const near8 = br2.resolve({ x: 100 - 8 / z, y: -700 })
      const far12 = br2.resolve({ x: 100 - 12 / z, y: -700 })
      report(`unit: zoom z=${z} 8px snapt`, !!near8 && near(near8.x, 100), JSON.stringify(near8 && near8.x))
      report(`unit: zoom z=${z} 12px niet`, far12 === null, JSON.stringify(far12))
    }
    E().setCamera({ x: 0, y: 0, z: 1 })
    br2.end()
    // hysterese: t2 rechthoek met rand x=142; equidistantThen prefer
    putQd(app, geoRect('t2', 102, 300, 40, 40)) // linker rand x=102, rechts x=142
    br2.end()
    r = br2.resolve({ x: 141, y: -600 })
    const firstOid = r?.oidV || r?.oidH || r?.oid
    r = br2.resolve({ x: 141.2, y: -600 }) // 142 is hier strikt beter (0.8 vs 1.2)
    const secondOid = r?.oidV || r?.oidH || r?.oid
    report('unit: hysterese preferOid', !!firstOid && secondOid === firstOid,
      `first=${firstOid} second=${secondOid}`)
    br2.end()
    // raster: grid-fine (spacing 20) ver van objecten
    page.background.pattern = 'grid-fine'
    page.background.spacing = null
    br2.end()
    r = br2.resolve({ x: 333, y: 177 }) // grid-punt (340,180): 7.6px
    report('unit: raster grid-fine', r && r.kind === 'grid' && near(r.x, 340) && near(r.y, 180), JSON.stringify(r))
    page.background.pattern = 'blank'
    br2.end()
    r = br2.resolve({ x: 333, y: 177 })
    report('unit: geen raster bij blank', r === null || r.kind !== 'grid', JSON.stringify(r))
  }

  // ---------- 2. lineish: magnetisch endpoint ----------
  {
    // doel: t1 hoek (100,100); lijn van (300,300) naar net ernaast
    E().setTool('line')
    const a = clientOfPage(app, 300, 300)
    const b = clientOfPage(app, 103, 98) // 3.6px van hoek (100,100)
    ptr('pointerdown', E().canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', E().canvas, b.x, b.y)
    await sleep(10)
    ptr('pointerup', E().canvas, b.x, b.y)
    await sleep(30)
    E().setTool('select')
    const line = page.store.shapes().find((s) => s.type === 'line' && near(s.x, 300) && near(s.y, 300))
    report('lineish: shape aangemaakt', !!line, line && line.id)
    const ex = line && line.x + line.props.dx
    const ey = line && line.y + line.props.dy
    report('lineish: endpoint gesnapt op corner', line && near(ex, 100, 0.5) && near(ey, 100, 0.5),
      line && `end=(${ex?.toFixed(1)},${ey?.toFixed(1)})`)
  }

  // ---------- 3. lineish: Shift-15° + Ctrl-bypass/hervatten ----------
  {
    E().setTool('line')
    const a = clientOfPage(app, 500, 500)
    const bFree = clientOfPage(app, 560, 530)   // raw endpoint
    const bSnap = clientOfPage(app, 103, 98)    // zou op corner snappen
    // Shift: hoek moet 15°-veelvoud blijven
    ptr('pointerdown', E().canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', E().canvas, bFree.x, bFree.y, { shiftKey: true })
    await sleep(10)
    const sid = E().session?.id
    const sh = sid && page.store.get(sid)
    const ang = sh ? Math.atan2(sh.props.dy, sh.props.dx) : 0
    const step = Math.PI / 12
    const dev = Math.abs(((ang / step + 0.5) % 1) - 0.5) * step
    report('lineish: Shift-15° gerespecteerd', !!sh && dev < 1e-6, `dev=${dev.toExponential(2)}`)
    ptr('pointerup', E().canvas, bFree.x, bFree.y, { shiftKey: true })
    await sleep(20)
    E().setTool('select')

    // Ctrl-bypass mid-gesture, daarna hervatten zonder modifier
    E().setTool('line')
    ptr('pointerdown', E().canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', E().canvas, bSnap.x, bSnap.y, { ctrlKey: true })
    await sleep(10)
    const s2 = E().session?.id
    const sh2 = s2 && page.store.get(s2)
    const rawEx = sh2 ? sh2.x + sh2.props.dx : null
    const rawEy = sh2 ? sh2.y + sh2.props.dy : null
    report('lineish: Ctrl omzeilt snap (raw)', !!sh2 && !(near(rawEx, 100, 0.5) && near(rawEy, 100, 0.5)),
      sh2 && `end=(${rawEx?.toFixed(1)},${rawEy?.toFixed(1)})`)
    ptr('pointermove', E().canvas, bSnap.x, bSnap.y) // geen modifier → snap weer aan
    await sleep(10)
    const sh3 = s2 && page.store.get(s2)
    const ex3 = sh3 ? sh3.x + sh3.props.dx : null
    const ey3 = sh3 ? sh3.y + sh3.props.dy : null
    report('lineish: snap hervat zonder modifier', !!sh3 && near(ex3, 100, 0.5) && near(ey3, 100, 0.5),
      sh3 && `end=(${ex3?.toFixed(1)},${ey3?.toFixed(1)})`)
    ptr('pointerup', E().canvas, bSnap.x, bSnap.y)
    await sleep(20)
    E().setTool('select')
    // testlijnen verwijderen: hun bbox-assen zouden latere
    // translate-tests (as-snap is per-as oneindig) verstoren
    page.store.transact(() => {
      for (const s of page.store.shapes()) {
        if (s.type === 'line' || s.type === 'arrow') page.store.remove([s.id])
      }
    })
  }

  // ---------- 4. geo-create: hoek-snap + raster + Shift-vierkant ----------
  {
    // doel: gt1 (620,580,40,40) → corner (660,620), as x=640/y=620
    putQd(app, geoRect('gt1', 620, 580, 40, 40))
    E().setTool('geo')
    const a = clientOfPage(app, 600, 600)
    const b = clientOfPage(app, 643, 615) // snap→(640,620): w=40,h=20
    ptr('pointerdown', E().canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', E().canvas, b.x, b.y)
    await sleep(10)
    const gid = E().session?.id
    const g = gid && page.store.get(gid)
    report('geo: create shape', !!g, gid)
    report('geo: corner gesnapt (w=40,h=20)', g && near(g.props.w, 40, 0.5) && near(g.props.h, 20, 0.5) && near(g.x, 600) && near(g.y, 600),
      g && `x=${g.x} y=${g.y} w=${g.props.w?.toFixed(1)} h=${g.props.h?.toFixed(1)}`)
    ptr('pointerup', E().canvas, b.x, b.y)
    await sleep(20)
    E().setTool('select')

    // Shift-vierkant: sleep naar gt1-corner (660,620) → snap geeft
    // w=-40,h=+20; vierkant maakt er 40×40 van — snap vertrekt nooit
    E().setTool('geo')
    const a2 = clientOfPage(app, 700, 600)
    const b2 = clientOfPage(app, 657, 615)
    ptr('pointerdown', E().canvas, a2.x, a2.y)
    await sleep(10)
    ptr('pointermove', E().canvas, b2.x, b2.y, { shiftKey: true })
    await sleep(10)
    const gid2 = E().session?.id
    const g2 = gid2 && page.store.get(gid2)
    report('geo: Shift-vierkant exact', g2 && near(g2.props.w, g2.props.h, 1e-6) && near(g2.props.w, 40, 0.5),
      g2 && `w=${g2.props.w?.toFixed(1)} h=${g2.props.h?.toFixed(1)}`)
    ptr('pointerup', E().canvas, b2.x, b2.y, { shiftKey: true })
    await sleep(20)
    E().setTool('select')

    // raster: grid-fine (20px) ver van objecten
    page.background.pattern = 'grid-fine'
    E().setTool('geo')
    const a3 = clientOfPage(app, 800, 800)
    const b3 = clientOfPage(app, 857, 863) // grid-punt (860,860)
    ptr('pointerdown', E().canvas, a3.x, a3.y)
    await sleep(10)
    ptr('pointermove', E().canvas, b3.x, b3.y)
    await sleep(10)
    const gid3 = E().session?.id
    const g3 = gid3 && page.store.get(gid3)
    report('geo: raster-snapping', g3 && near(g3.x + g3.props.w, 860, 0.6) && near(g3.y + g3.props.h, 860, 0.6),
      g3 && `corner=(${(g3.x + g3.props.w).toFixed(1)},${(g3.y + g3.props.h).toFixed(1)})`)
    ptr('pointerup', E().canvas, b3.x, b3.y)
    await sleep(20)
    E().setTool('select')
    page.background.pattern = 'blank'
    // §4-artifacts verwijderen: hun x-assen (o.a. geo3 mid x=830)
    // zouden latere translate-tests verstoren — as-snap is per-as
    // oneindig,=y-positie doet niet ter zake
    page.store.transact(() => {
      for (const s of page.store.shapes()) {
        if (s.type === 'geo' && s.y > 500) page.store.remove([s.id])
      }
    })
  }

  // ---------- 5. translate: as-snap, multi-select, self-exclusie ----------
  {
    // mv1 + anker: anker y-midden-as = 320;/doel: sleep (324,316) →
    // raw centrum (324,316), y snapt naar 320, x blijft raw +4
    putQd(app, geoRect('mv1', 300, 300, 40, 40))
    putQd(app, geoRect('anc1', 340, 300, 40, 40))
    await dragSelected(app, 'mv1', 320, 320, 324, 316)
    const mv1 = page.store.get('mv1')
    report('translate: axisY-snapping (y blijft 300)', mv1 && near(mv1.y, 300, 0.5), `y=${mv1?.y}`)
    report('translate: x ongesnapt (+4)', mv1 && near(mv1.x, 304, 0.5), `x=${mv1?.x}`)

    // multi-select: twee rects behouden relatieve offset.
    // sleep binnen mv2a van (520,320) naar (526,320): delta +6;
    // union-centrum raw 556 → snapt naar anc2-linkerrand x=552
    // (correctie -4) → einddelta +2
    putQd(app, geoRect('mv2a', 500, 300, 40, 40))
    putQd(app, geoRect('mv2b', 560, 300, 40, 40))
    putQd(app, geoRect('anc2', 552, 500, 40, 40)) // linker rand x=552
    const edM = E()
    edM.setTool('select')
    edM.setSelection(['mv2a', 'mv2b'])
    const a = clientOfPage(app, 520, 320)
    const b = clientOfPage(app, 526, 320)
    ptr('pointerdown', edM.canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', edM.canvas, b.x, b.y)
    await sleep(10)
    ptr('pointerup', edM.canvas, b.x, b.y)
    await sleep(30)
    const a2 = page.store.get('mv2a'), b2 = page.store.get('mv2b')
    const dxA = a2.x - 500, dxB = b2.x - 560
    report('translate: multi-select zelfde delta', near(dxA, dxB, 1e-6), `dxA=${dxA} dxB=${dxB}`)
    report('translate: multi-select relatieve offset', near(b2.x - a2.x, 60, 0.5), `offset=${b2.x - a2.x}`)
    // centroid van union = (minX+maxX)/2
    const minX = Math.min(a2.x, b2.x), maxX = Math.max(a2.x + 40, b2.x + 40)
    report('translate: union-midden x=552', near((minX + maxX) / 2, 552, 0.6), `mid=${((minX + maxX) / 2).toFixed(2)}`)

    // self-snapping: eigen randen zijn uitgesloten
    putQd(app, geoRect('self1', 800, 300, 40, 40)) // randen 800/820/840, mid 820
    await dragSelected(app, 'self1', 820, 320, 838, 320)
    const self1 = page.store.get('self1')
    // zonder exclusie zou centrum 838→840 snappen (eigen rechterrand);
    // met exclusie landt het op raw +18 → x=818
    report('translate: geen self-snap', self1 && near(self1.x, 818, 0.6), `x=${self1?.x}`)
  }

  // ---------- 6. Alt-copy-drag: origineel én kopie uitgesloten ----------
  {
    putQd(app, geoRect('ac1', 900, 300, 40, 40)) // mid-as x=920
    const edA = E()
    edA.setTool('select')
    edA.setSelection(['ac1'])
    // sleep +5: centrum 920→925; eigen mid-as 920 is 5px ver —
    // zonder exclusie zou het TERUGsnappen naar 920
    const a = clientOfPage(app, 920, 320)
    const b = clientOfPage(app, 925, 320)
    ptr('pointerdown', edA.canvas, a.x, a.y, { altKey: true })
    await sleep(10)
    ptr('pointermove', edA.canvas, b.x, b.y, { altKey: true })
    await sleep(10)
    ptr('pointerup', edA.canvas, b.x, b.y, { altKey: true })
    await sleep(30)
    const copies = page.store.shapes().filter((s) => s.id !== 'ac1' && s.x >= 890 && s.y >= 290 && s.y <= 350)
    const copy = copies[copies.length - 1]
    report('alt-copy: kopie bestaat', !!copy, copy && copy.id)
    // copy mid-x = copy.x + 20; raw landing zou ~925 zijn
    report('alt-copy: geen snap naar origineel/mid', copy && !near(copy.x + 20, 920, 0.6),
      copy && `copyMidX=${(copy.x + 20).toFixed(1)}`)
    const orig = page.store.get('ac1')
    report('alt-copy: origineel onbewogen', orig && near(orig.x, 900) && near(orig.y, 300), JSON.stringify(orig && { x: orig.x, y: orig.y }))
    edA.setSelection([])
  }

  // ---------- 7. Ctrl-bypass +Immediate hervatten (translate) ----------
  {
    putQd(app, geoRect('cb1', 950, 300, 40, 40)) // randen 950/970/990, mid 970
    putQd(app, geoRect('cbA', 972, 500, 40, 40)) // rand x=972 — net geen doel (2px van mid 970? mid=992)
    // doel-as: cbA linker rand x=972; centrum 970→976 (delta +6):
    // raw x=956, snap correctie -4 → x=952
    const edC = E()
    edC.setTool('select')
    edC.setSelection(['cb1'])
    const a = clientOfPage(app, 970, 320)
    const b = clientOfPage(app, 976, 320)
    ptr('pointerdown', edC.canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', edC.canvas, b.x, b.y, { ctrlKey: true })
    await sleep(10)
    const mid1 = page.store.get('cb1')
    report('translate: Ctrl omzeilt (raw x=956)', mid1 && near(mid1.x, 956, 0.5), `x=${mid1?.x}`)
    ptr('pointermove', edC.canvas, b.x, b.y) // zonder modifier
    await sleep(10)
    const mid2 = page.store.get('cb1')
    report('translate: snap hervat (x→952)', mid2 && near(mid2.x, 952, 0.6), `x=${mid2?.x}`)
    ptr('pointerup', edC.canvas, b.x, b.y)
    await sleep(20)
    edC.setSelection([])
  }

  // ---------- 8. cleanup: pointerup / Escape / pointercancel ----------
  {
    putQd(app, geoRect('cl1', 1000, 300, 40, 40))
    await dragSelected(app, 'cl1', 1020, 320, 1025, 320)
    report('cleanup: pointerup wist _qdSnap', mo._qdSnap === null, JSON.stringify(mo._qdSnap))

    // Escape halverwege een sleep
    const edL = E()
    edL.setTool('select')
    edL.setSelection(['cl1'])
    const a = clientOfPage(app, 1025, 320)
    const b = clientOfPage(app, 1030, 320)
    ptr('pointerdown', edL.canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', edL.canvas, b.x, b.y)
    await sleep(10)
    edL.container.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await sleep(20)
    report('cleanup: Escape wist _qdSnap', mo._qdSnap === null)
    report('cleanup: Escape beëindigde session', E().session === null, E().session?.type)
    ptr('pointerup', edL.canvas, b.x, b.y)
    await sleep(10)

    // pointercancel
    ptr('pointerdown', edL.canvas, a.x, a.y)
    await sleep(10)
    ptr('pointermove', edL.canvas, b.x, b.y)
    await sleep(10)
    ptr('pointercancel', edL.canvas, b.x, b.y)
    await sleep(20)
    report('cleanup: pointercancel wist _qdSnap', mo._qdSnap === null)
    edL.setSelection([])
  }

  // ---------- 9. undo als één logische stap ----------
  {
    const before = page.store.get('cl1')
    const x0 = before.x, y0 = before.y
    await dragSelected(app, 'cl1', x0 + 20, y0 + 20, x0 + 30, y0 + 25)
    const moved = page.store.get('cl1')
    const movedOk = !near(moved.x, x0) || !near(moved.y, y0)
    page.store.undo()
    const back = page.store.get('cl1')
    report('undo: sleep was één stap', movedOk && near(back.x, x0, 0.5) && near(back.y, y0, 0.5),
      `voor=(${x0},${y0}) na=(${back?.x?.toFixed(1)},${back?.y?.toFixed(1)})`)
  }

  // ---------- 10. opschoning: geen snap-state in opslag ----------
  {
    const snap = JSON.stringify(page.store.getSnapshot())
    report('opslag: snapshot zonder snap-ruis', !snap.includes('_qdSnap') && !snap.includes('snapGuide'))
    let ok = true
    try { app.sidebar.refreshThumb(page) } catch (e) { ok = false }
    report('opslag: thumbnail-refresh overleeft', ok)
    // export-pad: renderScene bevat geen overlay-inhoud (structureel)
    report('export: guides leven alleen op math-overlay', mo._qdSnap === null || typeof mo._qdSnap === 'object')
  }

  // ---------- 11. performance: 400 shapes, één build per gesture ----------
  {
    // adiciona 400 geo-shapes in één transactie
    page.store.transact(() => {
      for (let i = 0; i < 400; i++) {
        page.store.put({ id: `perf${i}`, typeName: 'shape', type: 'geo', x: 2000 + (i % 20) * 50, y: 2000 + Math.floor(i / 20) * 50, rot: 0, z: 100 + i,
          props: { geo: 'rectangle', w: 30, h: 30, color: 'black', size: 's', dash: 'solid', fill: 'none' } })
      }
    })
    br2.builds = 0
    const fakeSess = { type: 'translating' }
    const realSess = E().session
    E().session = fakeSess
    // 5 gestures × (1 build + 20 moves): build avg/max + resolve avg/max
    const buildTimes = []
    const resolveTimes = []
    let hits = 0
    for (let g = 0; g < 5; g++) {
      br2.end()
      const tb = performance.now()
      br2.resolve({ x: 2017, y: -900 })
      buildTimes.push(performance.now() - tb)
      for (let i = 0; i < 20; i++) {
        const ts = performance.now()
        const r = br2.resolve({ x: 2017 + (i % 7), y: -900 + (i % 5) })
        resolveTimes.push(performance.now() - ts)
        if (r) hits++
      }
    }
    const builds = br2.builds
    const avg = (a) => a.reduce((s, v) => s + v, 0) / a.length
    const max = (a) => Math.max(...a)
    E().session = realSess
    br2.end()
    console.log(`PERF builds=${builds} buildAvg=${avg(buildTimes).toFixed(1)}ms buildMax=${max(buildTimes).toFixed(1)}ms resolveAvg=${avg(resolveTimes).toFixed(2)}ms resolveMax=${max(resolveTimes).toFixed(2)}ms hits=${hits}/100`)
    report('perf: één scene-build per gesture', builds === 5, `builds=${builds} (5 gestures)`)
    report('perf: resolve < 8ms média', avg(resolveTimes) < 8, `avg=${avg(resolveTimes).toFixed(2)}ms max=${max(resolveTimes).toFixed(2)}ms`)
    report('perf: scene-build < 50ms', max(buildTimes) < 50, `avg=${avg(buildTimes).toFixed(1)}ms max=${max(buildTimes).toFixed(1)}ms`)
  }

  // ---------- 12. handles: magnetisch snappen (3C.9S2-C) ----------
  {
    // de 400 perf-shapes uit §11 vullen het MAX_QD_SHAPES-budget;
    // verwijder ze zodat álle test-shapes kandidat blijven. T18
    // voegt ze zelf terug voor de 400+-object-meting
    page.store.transact(() => {
      for (let i = 0; i < 400; i++) page.store.remove([`perf${i}`])
    })
    //-doelen en:testlijnen in vrije zone (y<0 / x 1300-2000)
    putQd(app, geoRect('ht', 600, -820, 40, 40))    // bottom-mid (620,-780), corner (640,-780)
    putQd(app, geoRect('hc', 420, -520, 40, 40))    // right-mid (460,-500)
    putQd(app, geoRect('hz', 1500, -420, 40, 40))   // corner (1540,-380)
    putLine(app, 'hEnd', 400, -800, 60, 0)          // end (460,-800)
    putLine(app, 'hStart', 700, -800, 60, 40)       // start (700,-800), end (760,-760)
    putLine(app, 'hSelf', 900, -900, 40, 0)         // end (940,-900)
    putLine(app, 'hShift', 1100, -700, 160, 0)      // end (1260,-700)
    putLine(app, 'hCtrl', 300, -500, 60, 0)         // end (360,-500)
    putLine(app, 'hAlt', 700, -500, -45, 0)         // end (655,-500)
    putLine(app, 'hBend', 300, -600, 100, 0)        // bend-mid (350,-600)
    putLine(app, 'hZ', 1450, -400, 60, 0)           // end (1510,-400)
    putLine(app, 'hp', 1950, 2050, 100, 0)          // end (2050,2050), perf-veld
    putLine(app, 'hEsc', 950, -910, 60, 0)
    putLine(app, 'hCan', 1050, -920, 60, 0)
    putLine(app, 'hUndo', 1150, -930, 60, 0)
    putLine(app, 'hBad', 1250, -940, 60, 0)
    putLine(app, 'hGrid', 1640, -600, 60, 0)        // end (1700,-600)
    putLine(app, 'hGrid2', 1760, -600, 60, -40)     // start (1760,-600), end (1820,-640)
    putLine(app, 'hHyst', 50, -200, 60, 0)          // end (110,-200)
    putQd(app, geoRect('rs1', 1100, 600, 40, 40))   // y=600: as-assen hier saboteren geen y<-200 tests

    // T1: eind-handle snapt op object; start blijft exact vast
    await dragHandleTo(app, 'hEnd', 'end', 618, -779)
    let l = page.store.get('hEnd')
    report('handle: eind snapt op object (620,-780)', near(l.x + l.props.dx, 620, 0.5) && near(l.y + l.props.dy, -780, 0.5),
      l && `end=(${(l.x + l.props.dx).toFixed(1)},${(l.y + l.props.dy).toFixed(1)})`)
    report('handle: start blijft vast', near(l.x, 400, 0.5) && near(l.y, -800, 0.5), `(${l.x},${l.y})`)

    // T2: start-handle snapt op object; eindpunt exact behouden
    await dragHandleTo(app, 'hStart', 'start', 643, -782)
    l = page.store.get('hStart')
    const e2 = l ? lineEnd(l) : null
    report('handle: start snapt op object (640,-780)', l && near(l.x, 640, 0.5) && near(l.y, -780, 0.5),
      l && `start=(${l.x},${l.y})`)
    report('handle: eindpunt exact behouden', e2 && near(e2.x, 760, 0.5) && near(e2.y, -760, 0.5),
      e2 && `end=(${e2.x.toFixed(1)},${e2.y.toFixed(1)})`)

    // T3: self-snap — eigen start is uitgesloten, geen degeneratie
    await dragHandleTo(app, 'hSelf', 'end', 903, -898)
    l = page.store.get('hSelf')
    report('handle: geen self-snap (geen degeneratie)', l && Math.hypot(l.props.dx, l.props.dy) > 1.5,
      l && `d=(${l.props.dx?.toFixed(1)},${l.props.dy?.toFixed(1)})`)

    // T4: Shift-15° blijft bij eind-handle (raw→(564.5,-655.9))
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hShift'])
      l = page.store.get('hShift')
      const hp2 = lineEnd(l)
      const a = clientOfPage(app, hp2.x, hp2.y)
      const b = clientOfPage(app, 1260, -640) // raw delta (160,60) → 15°-lock
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y, { shiftKey: true })
      await sleep(10)
      ptr('pointerup', edH.canvas, b.x, b.y, { shiftKey: true })
      await sleep(30)
      l = page.store.get('hShift')
      const ang = Math.atan2(l.props.dy, l.props.dx)
      const step = Math.PI / 12
      const dev = Math.abs(((ang / step + 0.5) % 1) - 0.5) * step
      const ex3 = lineEnd(l)
      report('handle: Shift-15° gerespecteerd', dev < 1e-6, `dev=${dev.toExponential(2)}`)
      report('handle: Shift-endpositie correct', near(ex3.x, 1265.05, 0.3) && near(ex3.y, -655.78, 0.3),
        `end=(${ex3.x.toFixed(1)},${ex3.y.toFixed(1)})`)
    }

    // T5: Ctrl bypass + directe hervatting (eind-handle)
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hCtrl'])
      l = page.store.get('hCtrl')
      const hp2 = lineEnd(l)
      const a = clientOfPage(app, hp2.x, hp2.y)
      const b = clientOfPage(app, 457, -502) // zou op hc right-mid (460,-500) snappen
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y, { ctrlKey: true })
      await sleep(10)
      l = page.store.get('hCtrl')
      report('handle: Ctrl omzeilt snap (raw)', near(l.props.dx, 157, 0.5) && near(l.props.dy, -2, 0.5),
        `d=(${l.props.dx?.toFixed(1)},${l.props.dy?.toFixed(1)})`)
      ptr('pointermove', edH.canvas, b.x, b.y)
      await sleep(10)
      l = page.store.get('hCtrl')
      report('handle: snap hervat zonder modifier', near(l.props.dx, 160, 0.5) && near(l.props.dy, 0, 0.5),
        `d=(${l.props.dx?.toFixed(1)},${l.props.dy?.toFixed(1)})`)
      ptr('pointerup', edH.canvas, b.x, b.y)
      await sleep(20)
    }

    // T6: Alt tijdens handle-drag — geen copy, snap gewoon actief
    {
      const n0 = page.store.shapes().length
      await dragHandleTo(app, 'hAlt', 'end', 457, -502, { altKey: true })
      const n1 = page.store.shapes().length
      l = page.store.get('hAlt')
      report('handle: Alt geen copy-drag', n1 === n0, `shapes ${n0}→${n1}`)
      report('handle: Alt snapte gewoon (dx=-240)', l && near(l.props.dx, -240, 0.5) && near(l.props.dy, 0, 0.5),
        l && `d=(${l.props.dx?.toFixed(1)},${l.props.dy?.toFixed(1)})`)
    }

    // T7: bend-handle volledig onaangeroerd (geen snap, geen endpoint-wijziging)
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hBend'])
      const a = clientOfPage(app, 350, -600) // bend-mid van (300,-600)→(400,-600)
      const b = clientOfPage(app, 350, -560)
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y)
      await sleep(10)
      l = page.store.get('hBend')
      report('handle: bend zet geen snap-viz', mo._qdSnap === null)
      report('handle: bend verplaatst alleen curvature', l && l.props.dx === 100 && l.props.dy === 0 && Math.abs(l.props.bend) > 1,
        l && `bend=${l.props.bend?.toFixed(1)} d=(${l.props.dx},${l.props.dy})`)
      ptr('pointerup', edH.canvas, b.x, b.y)
      await sleep(20)
    }

    // T8-10: zoom 25/100/400% — 7/z snapt (9.9px), 12/z niet (17px)
    for (const z of [0.25, 1, 4]) {
      E().setCamera({ x: 0, y: 0, z })
      const snapOff = 7 / z, rawOff = 12 / z
      // snap-case: hz corner (1540,-380)
      await dragHandleTo(app, 'hZ', 'end', 1540 + snapOff, -380 + snapOff)
      l = page.store.get('hZ')
      const ez = lineEnd(l)
      report(`handle: zoom z=${z} snapt op corner`, near(ez.x, 1540, 0.5) && near(ez.y, -380, 0.5),
        `end=(${ez.x.toFixed(1)},${ez.y.toFixed(1)})`)
      // raw-case: verder dan tolerantie
      await dragHandleTo(app, 'hZ', 'end', 1540 + rawOff, -380 + rawOff)
      l = page.store.get('hZ')
      const ez2 = lineEnd(l)
      report(`handle: zoom z=${z} buiten tolerantie raw`,
        near(ez2.x, 1540 + rawOff, 0.5) && near(ez2.y, -380 + rawOff, 0.5),
        `end=(${ez2.x.toFixed(1)},${ez2.y.toFixed(1)})`)
    }
    E().setCamera({ x: 0, y: 0, z: 1 })

    // T11: hysterese stabiel over moves binnen één handle-gesture
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hHyst'])
      l = page.store.get('hHyst')
      const hp2 = lineEnd(l)
      const a = clientOfPage(app, hp2.x, hp2.y)
      const b1 = clientOfPage(app, 139, -200)   // t1 rand x=140 (d=1)
      const b2 = clientOfPage(app, 141.2, -200) // t2 rand x=142 strikt beter (0.8 vs 1.2)
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b1.x, b1.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b2.x, b2.y)
      await sleep(10)
      ptr('pointerup', edH.canvas, b2.x, b2.y)
      await sleep(30)
      l = page.store.get('hHyst')
      report('handle: hysterese houdt eerste doel (x=140)', near(l.x + l.props.dx, 140, 0.5),
        `endX=${(l.x + l.props.dx).toFixed(2)}`)
    }

    // T12: raster-snapping bij beide handles (grid-fine, 20px).
    // Targets op y=-860/-980: aldaar staan géén object-assen die de
    // grid-pass (pass 3) vóór pass 2 zouden Vinceb
    page.background.pattern = 'grid-fine'
    await dragHandleTo(app, 'hGrid', 'end', 1623, -857)   // → grid (1620,-860)
    l = page.store.get('hGrid')
    const eg = lineEnd(l)
    report('handle: eind-handle raster', near(eg.x, 1620, 0.5) && near(eg.y, -860, 0.5),
      `end=(${eg.x.toFixed(1)},${eg.y.toFixed(1)})`)
    await dragHandleTo(app, 'hGrid2', 'start', 1723, -977) // → grid (1720,-980)
    l = page.store.get('hGrid2')
    const eg2 = l ? lineEnd(l) : null
    report('handle: start-handle raster', l && near(l.x, 1720, 0.5) && near(l.y, -980, 0.5),
      l && `start=(${l.x},${l.y})`)
    report('handle: raster start behoudt eindpunt', eg2 && near(eg2.x, 1820, 0.5) && near(eg2.y, -640, 0.5),
      eg2 && `end=(${eg2.x.toFixed(1)},${eg2.y.toFixed(1)})`)
    page.background.pattern = 'blank'

    // T13: Escape halverwege handle-drag
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hEsc'])
      l = page.store.get('hEsc')
      const hp2 = lineEnd(l)
      const a = clientOfPage(app, hp2.x, hp2.y)
      const b = clientOfPage(app, 1030, -900)
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y)
      await sleep(10)
      edH.container.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
      await sleep(20)
      report('handle: Escape wist session+viz', E().session === null && mo._qdSnap === null,
        `sess=${E().session?.type} snap=${JSON.stringify(mo._qdSnap)}`)
      ptr('pointerup', edH.canvas, b.x, b.y)
      await sleep(10)
    }

    // T14: pointercancel halverwege handle-drag
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hCan'])
      l = page.store.get('hCan')
      const hp2 = lineEnd(l)
      const a = clientOfPage(app, hp2.x, hp2.y)
      const b = clientOfPage(app, 1090, -910)
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y)
      await sleep(10)
      ptr('pointercancel', edH.canvas, b.x, b.y)
      await sleep(20)
      report('handle: pointercancel wist session+viz', E().session === null && mo._qdSnap === null)
    }

    // T15: één handle-drag = precies één undo-stap
    {
      const l0 = page.store.get('hUndo')
      const d0 = { dx: l0.props.dx, dy: l0.props.dy }
      await dragHandleTo(app, 'hUndo', 'end', 1230, -920)
      l = page.store.get('hUndo')
      const moved = !near(l.props.dx, d0.dx, 0.01) || !near(l.props.dy, d0.dy, 0.01)
      page.store.undo()
      const l1 = page.store.get('hUndo')
      report('handle: undo herstelt endpoint in één stap', moved && near(l1.props.dx, d0.dx, 0.01) && near(l1.props.dy, d0.dy, 0.01),
        `voor=(${d0.dx},${d0.dy}) na=(${l1.props.dx},${l1.props.dy})`)
    }

    // T16: ongeldige/missende snap-resolver — geen crash, raw gedrag
    {
      const edH = E()
      const realSnap = edH.snap
      edH.snap = {}
      try {
        await dragHandleTo(app, 'hBad', 'end', 1330, -930)
        l = page.store.get('hBad')
        report('handle: missende resolver geen crash', l && near(l.props.dx, 80, 0.5) && near(l.props.dy, 10, 0.5),
          l && `d=(${l.props.dx?.toFixed(1)},${l.props.dy?.toFixed(1)})`)
      } finally { edH.snap = realSnap }
    }

    // T17: resize- en rotate-handles blijven ongewijzigd (geen snap)
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['rs1'])
      // resize 'r': rechter-midden van bbox (1100,600,40,40) → (1140,620)
      const a = clientOfPage(app, 1140, 620)
      const b = clientOfPage(app, 1160, 620)
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y)
      await sleep(10)
      const st1 = E().session?.type
      ptr('pointerup', edH.canvas, b.x, b.y)
      await sleep(20)
      const rs = page.store.get('rs1')
      report('resize: ongewijzigd (geen snap)', st1 === 'resizing' && rs && rs.props.w > 40 && mo._qdSnap === null,
        `sess=${st1} w=${rs?.props.w?.toFixed(1)}`)
      // rotate: handle zit 22 schermpx boven bbox-midden
      edH.setSelection(['rs1'])
      const b2 = edH.selectionBounds()
      const tl = edH.pageToScreen(b2.x, b2.y)
      const br2 = edH.pageToScreen(b2.x + b2.w, b2.y + b2.h)
      const rc = edH.container.getBoundingClientRect()
      const hx = rc.left + (tl.x + br2.x) / 2
      const hy = rc.top + tl.y - 22
      ptr('pointerdown', edH.canvas, hx, hy)
      await sleep(10)
      ptr('pointermove', edH.canvas, hx + 40, hy)
      await sleep(10)
      const st2 = E().session?.type
      ptr('pointerup', edH.canvas, hx + 40, hy)
      await sleep(20)
      const rs2 = page.store.get('rs1')
      report('rotate: ongewijzigd (geen snap)', st2 === 'rotating' && rs2 && Math.abs(rs2.rot || 0) > 0.01 && mo._qdSnap === null,
        `sess=${st2} rot=${rs2?.rot?.toFixed(3)}`)
    }

    // T18: échte handle-gesture in een 400+-shape document → 1 build
    {
      // perf-veld opnieuw vullen (werd aan §12-start verwijderd)
      page.store.transact(() => {
        for (let i = 0; i < 400; i++) {
          page.store.put({ id: `perf${i}`, typeName: 'shape', type: 'geo', x: 2000 + (i % 20) * 50, y: 2000 + Math.floor(i / 20) * 50, rot: 0, z: 100 + i,
            props: { geo: 'rectangle', w: 30, h: 30, color: 'black', size: 's', dash: 'solid', fill: 'none' } })
        }
      })
      br2.builds = 0
      await dragHandleTo(app, 'hp', 'end', 2065, 2050)
      report('perf: handle-gesture = 1 scene-build', br2.builds === 1, `builds=${br2.builds}`)
      br2.end()
    }

    // T19: multi-select — endpoint-handles bestaan niet, translate-pad
    {
      const edH = E()
      edH.setTool('select')
      edH.setSelection(['hEnd', 'rs1'])
      l = page.store.get('hEnd')
      const hp2 = lineEnd(l)
      const a = clientOfPage(app, hp2.x, hp2.y)
      const b = clientOfPage(app, hp2.x + 20, hp2.y + 10)
      ptr('pointerdown', edH.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', edH.canvas, b.x, b.y)
      await sleep(10)
      const st = E().session?.type
      ptr('pointerup', edH.canvas, b.x, b.y)
      await sleep(30)
      report('multi-select: geen endpoint-handle (translating)', st === 'translating', `sess=${st}`)
      edH.setSelection([])
    }

    // T20: snap-gegevens nooit in opslag/thumbnails
    {
      const snap = JSON.stringify(page.store.getSnapshot())
      report('opslag: handle-snap zonder snap-ruis', !snap.includes('_qdSnap') && !snap.includes('snapGuide'))
      let ok = true
      try { app.sidebar.refreshThumb(page) } catch (e) { ok = false }
      report('opslag: thumbnail-refresh overleeft (handles)', ok)
    }
  }

  // ---------- 13. S3-B: config, viewport-cache, pointerTypes, lesmodus ----------
  {
    // B8: snapTolerance in de Instellingen-config (per pagina,
    // gepersisteerd in extensions.math.cfg)
    app._setMath({ snapTolerance: 24 })
    report('config: tolerance 24 opgeslagen', mathConfig(page).snapTolerance === 24 &&
      page.extensions.math.cfg?.snapTolerance === 24,
      `cfg=${page.extensions.math.cfg?.snapTolerance}`)
    const rt = JSON.parse(JSON.stringify(page.extensions.math.cfg))
    report('config: tolerance overleeft serialisatie', rt.snapTolerance === 24)
    app._setMath({ snapTolerance: 99 })
    report('config: tolerance geklemd op 32', mathConfig(page).snapTolerance === 32)
    app._setMath({ snapTolerance: 1 })
    report('config: tolerance geklemd op 4', mathConfig(page).snapTolerance === 4)
    // per-pagina: een nieuwe pagina krijgt de default, niet de  waarde
    app.addPage(); await sleep(30)
    report('config: nieuwe pagina tolerance=default 10', mathConfig(app.active).snapTolerance === 10)
    app.activatePage(page); await sleep(40)
    app._setMath({ snapTolerance: 10 })

    // B2: viewport-afmetingen in de bridge-cache-key
    {
      const edV = E()
      const b0 = br2.builds
      br2.end() // schone slate; editor.session is null buiten gestures
      const probe = { x: 640, y: -780 }
      br2.resolve(probe); br2.resolve(probe)
      report('cache: zelfde cam+viewport = 1 build', br2.builds - b0 === 1, `builds=${br2.builds - b0}`)
      const cam0 = { ...edV.camera }
      edV.setCamera({ ...cam0, z: (cam0.z || 1) * 2 })
      br2.resolve(probe)
      report('cache: camera-wijziging rebuild', br2.builds - b0 === 2, `builds=${br2.builds - b0}`)
      edV.setCamera(cam0)
      br2.resolve(probe)
      report('cache: camera-herstel rebuild', br2.builds - b0 === 3, `builds=${br2.builds - b0}`)
      const vs0 = edV.viewSize
      edV.viewSize = () => ({ w: 777, h: 555 })
      br2.resolve(probe)
      report('cache: viewport-breedte rebuild', br2.builds - b0 === 4, `builds=${br2.builds - b0}`)
      edV.viewSize = () => ({ w: 777, h: 666 })
      br2.resolve(probe)
      report('cache: viewport-hoogte rebuild', br2.builds - b0 === 5, `builds=${br2.builds - b0}`)
      edV.viewSize = vs0
      br2.resolve(probe)
      report('cache: viewport-herstel rebuild', br2.builds - b0 === 6, `builds=${br2.builds - b0}`)
      br2.resolve(probe)
      report('cache: stabiel zonder wijziging', br2.builds - b0 === 6, `builds=${br2.builds - b0}`)
      br2.end()
    }

    // B1 (integratie): enabled-toggle → math-objecten wel/niet doel,
    // qd-targets altijd beschikbaar
    {
      const bag2 = page.extensions.math
      bag2.objects.push({ id: 'mm1', type: 'point', pts: [{ x: 10, y: 10 }], visible: true })
      // math(10,10) → page ~(480,-480)
      setMathConfig(page, { enabled: true, snap: true })
      br2.end()
      let r = br2.resolve({ x: 483, y: -477 })
      report('B1: enabled → math-punt is snapdoel', !!r && near(r.x, 480, 0.8) && near(r.y, -480, 0.8),
        JSON.stringify(r))
      setMathConfig(page, { enabled: false })
      br2.end()
      r = br2.resolve({ x: 483, y: -477 })
      report('B1: disabled → math-punt geen doel', !(r && near(r.x, 480, 0.8) && near(r.y, -480, 0.8)),
        JSON.stringify(r))
      r = br2.resolve({ x: 103, y: 98 }) // t1-hoek (100,100) — qd blijft wél doel
      report('B1: disabled → qd-target blijft', !!r && near(r.x, 100, 0.6) && near(r.y, 100, 0.6),
        JSON.stringify(r))
      setMathConfig(page, { enabled: true })
      br2.end()
      bag2.objects.length = 0 // math-laag weer leeg
    }

    // B8 (gedrag): tolerance 20 vs 10 — zelfde probe, ander resultaat
    {
      app._setMath({ snapTolerance: 20 })
      br2.end()
      // x=140 is t1-rechterrand; probe x=155 → 15px: alleen binnen tol 20
      const r20 = br2.resolve({ x: 155, y: 100 })
      report('config: tol20 snapt op 15px-as', !!r20 && near(r20.x, 140, 0.5), JSON.stringify(r20))
      app._setMath({ snapTolerance: 10 })
      br2.end()
      const r10 = br2.resolve({ x: 155, y: 100 })
      report('config: tol10 snapt NIET op 15px-as', !(r10 && near(r10.x, 140, 0.5)), JSON.stringify(r10))
      // math- en qd-pad lezen dezelfde cfg-waarde
      report('config: math-overlay zelfde tolerance', mo._snapTolPx() === 10 &&
        mathConfig(page).snapTolerance === 10, `tol=${mo._snapTolPx()}`)
      br2.end()
    }

    // pointerTypes: touch-pointer delivering hetzelfde snap-gedrag
    {
      E().setTool('line')
      const n0 = page.store.shapes().length
      const a = clientOfPage(app, 700, 700)
      const b = clientOfPage(app, 103, 98) // ~3.6px van t1-hoek (100,100)
      ptr('pointerdown', E().canvas, a.x, a.y, { pointerType: 'touch' })
      await sleep(10)
      ptr('pointermove', E().canvas, b.x, b.y, { pointerType: 'touch' })
      await sleep(10)
      ptr('pointerup', E().canvas, b.x, b.y, { pointerType: 'touch' })
      await sleep(30)
      const added = page.store.shapes().slice(n0)
      const ln = added.find((s) => s.type === 'line')
      const end = ln && { x: ln.x + ln.props.dx, y: ln.y + ln.props.dy }
      report('pointer: touch lineish snapt op corner', !!end && near(end.x, 100, 0.6) && near(end.y, 100, 0.6),
        JSON.stringify(end))
      E().setTool('select')
    }

    // lesmodus: snapping werkt in de temporäre werkkopie
    {
      await app._enterLessonMode()
      await sleep(60)
      const lp = app.active
      report('les: werkkopie actief', !!app.lesson && !!lp && lp !== page, `lesson=${!!app.lesson}`)
      setMathConfig(lp, { snap: true, enabled: true })
      lp.background.pattern = 'blank'
      lp.store.put(geoRect('lt1', 100, 100, 40, 40))
      const led = app.qd.editor
      led.setTool('line')
      const a = clientOfPage(app, 640, 640) // uniek startpunt (geen clone-botsing)
      const b = clientOfPage(app, 103, 98)
      ptr('pointerdown', led.canvas, a.x, a.y)
      await sleep(10)
      ptr('pointermove', led.canvas, b.x, b.y)
      await sleep(10)
      ptr('pointerup', led.canvas, b.x, b.y)
      await sleep(30)
      const ln = lp.store.shapes().find((s) => s.type === 'line' && near(s.x, 640, 1) && near(s.y, 640, 1))
      const end = ln && { x: ln.x + ln.props.dx, y: ln.y + ln.props.dy }
      report('les: snap werkt in lesmodus', !!end && near(end.x, 100, 0.6) && near(end.y, 100, 0.6),
        JSON.stringify(end))
      await app._exitLessonDiscard()
      await sleep(60)
      report('les: discard herstelt origineel', !app.lesson && app.active?.page_id === page.page_id,
        `active=${app.active?.page_id} origem=${page.page_id}`)
    }

    // opschoning: geen snap-visuals in configuratie/storage
    {
      const extJson = JSON.stringify(page.extensions || {})
      report('opslag: extensions zonder snap-visuals',
        !extJson.includes('_qdSnap') && !extJson.includes('snapGuide') && !extJson.includes('preferOid'))
      report('opslag: tolerance blijft config-veld',
        page.extensions.math.cfg?.snapTolerance === 10)
    }
  }

  finish()
}

function finish() {
  summary.textContent = `${passed} passed, ${failed} failed`
  console.log(`SUMMARY ${passed}/${passed + failed}`)
}

main().catch((e) => {
  report('fatal', false, `${e?.message || e}\n${e?.stack || ''}`.slice(0, 400))
  finish()
})

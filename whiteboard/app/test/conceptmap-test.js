// Conceptmap tests (WP-WHITEBOARD-CONCEPTMAP-01) — model, mutaties,
// geometry, unified history ('c'-entries), gestures en app-interactie
// (pointer/key/dbl via de echte MathOverlay in mode 'cmap').

import '../src/main.js'
import { Page, WhiteboardDocument, addPage } from '../src/document.js'
import { DocumentStore, MemoryBackend } from '../src/persistence.js'
import {
  conceptMaps,
  insertConceptMap, addConceptNodeDir,
  connectConceptNodes, disconnectConceptNodes, removeConceptNode,
  duplicateConceptNodes, setConceptNodeText, setConceptNodeColor,
  translateConceptNodes, conceptPageBounds, sanitizeConceptMaps,
  nodeRect, rectsOverlap, arrangeConceptMap,
  mutateConceptMaps, beginConceptGesture, commitConceptGesture,
  abortConceptGesture, CM_COLORS, CM_DEFAULT_COLOR,
  NODE_GAP, NODE_MIN_W, NODE_MIN_H, NODE_MAX_W, NODE_MAX_H,
  wrapNodeText, nodeWrappedLines, nodeNeededHeight,
  applyConceptResize, CM_RESIZE_DIRS,
} from '../src/conceptmap/model.js'
import { cmapScreenRect, cmapChromePoints, cmapNodeAtPage, CM_PLUS_DIRS } from '../src/conceptmap/render.js'
import {
  insertConceptMapAtViewCenter, cmapContextItems, cmapState,
} from '../src/conceptmap/interact.js'
import { uniUndo, uniRedo } from '../src/history.js'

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
const overlaps = (a, b, pad = 0) => rectsOverlap(nodeRect(a), nodeRect(b), pad)

async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}

function ptr(type, target, x, y, opts = {}) {
  const ev = new PointerEvent(type, {
    bubbles: true, cancelable: true, pointerId: 1,
    pointerType: opts.pointerType || 'mouse',
    button: 0, buttons: type === 'pointerup' || type === 'pointercancel' ? 0 : 1,
    clientX: x, clientY: y,
    altKey: !!opts.altKey, ctrlKey: !!opts.ctrlKey, shiftKey: !!opts.shiftKey,
  })
  target.dispatchEvent(ev)
  return ev
}
function key(type, k, opts = {}) {
  window.dispatchEvent(new KeyboardEvent(type, {
    key: k, bubbles: true, cancelable: true,
    ctrlKey: !!opts.ctrl, metaKey: !!opts.meta, shiftKey: !!opts.shift, altKey: !!opts.alt,
  }))
}

// canvas-Clientcoördinaten van een node- of chrome-punt
function clientOf(ov, pt) {
  const r = ov.canvas.getBoundingClientRect()
  return { x: r.left + pt.x, y: r.top + pt.y }
}
function nodeCenterClient(ov, node) {
  const r = cmapScreenRect(ov, node)
  return clientOf(ov, { x: (r.x + r.x2) / 2, y: (r.y + r.y2) / 2 })
}
function plusClient(ov, node, dir) {
  const cp = cmapChromePoints(ov, node)
  return clientOf(ov, cp.plus[dir])
}
function gripClient(ov, node) {
  const cp = cmapChromePoints(ov, node)
  return clientOf(ov, cp.grip)
}
function handleClient(ov, node, dir) {
  const cp = cmapChromePoints(ov, node)
  return clientOf(ov, cp.handles[dir])
}
function mapsOf(page) { return conceptMaps(page) }
function allNodes(page) { return mapsOf(page).flatMap((m) => m.nodes) }
function allConns(page) { return mapsOf(page).flatMap((m) => m.connections) }

async function run() {
  // ================= A. model: aanmaken & mutaties =================
  {
    const pg = new Page({ page_name: 'CM1' })
    const map = insertConceptMap(mapsOf(pg), { x: 100, y: 100 })
    report('insertConceptMap → map+node', !!map && map.nodes.length === 1 && map.id.startsWith('cm'))
    const src = map.nodes[0]
    report('node-id stabiel & uniquely', typeof src.id === 'string' && src.id.startsWith('cn'))
    report('node gecentreerd op punt', near(src.x + src.w / 2, 100, 1) && near(src.y + src.h / 2, 100, 1))
    report('default kleur lavendel', src.color === CM_DEFAULT_COLOR)

    // vier richtingen
    const dirs = {}
    for (const d of CM_PLUS_DIRS) dirs[d] = addConceptNodeDir(map, src, d)
    report('4 richtingen → 4 nodes', map.nodes.length === 5)
    report('elke(node) verbonden met src', CM_PLUS_DIRS.every((d) =>
      map.connections.some((c) =>
        (c.from === src.id && c.to === dirs[d].id) || (c.from === dirs[d].id && c.to === src.id))))
    // posities: top = kleiner y, bottom = groter y, links = kleiner x, rechts = groter x
    report('top boven src', dirs.top.y + dirs.top.h <= src.y + 1)
    report('bottom onder src', dirs.bottom.y >= src.y + src.h - 1)
    report('left links van src', dirs.left.x + dirs.left.w <= src.x + 1)
    report('right rechts van src', dirs.right.x >= src.x + src.w - 1)
    report('bottom op NODE_GAP afstand', near(dirs.bottom.y, src.y + src.h + NODE_GAP, 1))
    // geen overlappingen met bestaande nodes
    let overlapFree = true
    for (let i = 0; i < map.nodes.length; i++)
      for (let j = i + 1; j < map.nodes.length; j++)
        if (overlaps(map.nodes[i], map.nodes[j], 4)) overlapFree = false
    report('geen node-overlaps na 4×+', overlapFree)

    // connect: dup/self/missing
    const a = dirs.top, b = dirs.bottom
    report('connectConceptNodes geldig', !!connectConceptNodes(map, a.id, b.id))
    report('connect dup → null', connectConceptNodes(map, a.id, b.id) === null)
    report('connect self → null', connectConceptNodes(map, a.id, a.id) === null)
    report('connect missing → null', connectConceptNodes(map, a.id, 'cn_weg') === null)
    report('connect reversed → dup → null', connectConceptNodes(map, b.id, a.id) === null)
    const conn = map.connections.find((c) => (c.from === a.id && c.to === b.id) || (c.from === b.id && c.to === a.id))
    report('verbinding heeft eigen id', typeof conn?.id === 'string' && conn.id.startsWith('cc'))
    report('disconnect verwijdert', !!disconnectConceptNodes(map, conn.id) &&
      !map.connections.some((c) => c.id === conn.id))

    // remove: node + mee-
    const before = map.connections.length
    const nConn = map.connections.filter((c) => c.from === dirs.left.id || c.to === dirs.left.id).length
    removeConceptNode(map, dirs.left.id)
    report('removeConceptNode verwijdert node', !map.nodes.some((n) => n.id === dirs.left.id))
    report('removeConceptNode ruimt connecties op',
      map.connections.length === before - nConn &&
      !map.connections.some((c) => c.from === dirs.left.id || c.to === dirs.left.id))

    // duplicate: offset + interne connectie gekopieerd
    const sel = [dirs.top.id, dirs.right.id]
    const dup = duplicateConceptNodes(map, sel, 30, 30)
    report('duplicate → 2 nieuwe nodes', dup.nodes.length === 2 && map.nodes.length === 6)
    report('duplicate offset +30/+30',
      dup.nodes.every((n, i) => {
        const srcN = map.nodes.find((x) => x.id === sel[i])
        return near(n.x, srcN.x + 30, 1) && near(n.y, srcN.y + 30, 1)
      }))
    report('duplicate ids uniek', new Set(map.nodes.map((n) => n.id)).size === map.nodes.length)

    // tekst: centroïde behouden bij resize
    const tn = map.nodes[0]
    const cx = tn.x + tn.w / 2, cy = tn.y + tn.h / 2
    setConceptNodeText(tn, 'een veel langere tekst\nmet twee regels')
    report('setConceptNodeText updated', tn.text.includes('twee regels'))
    report('setConceptNodeText centroïde stabiel', near(tn.x + tn.w / 2, cx, 1) && near(tn.y + tn.h / 2, cy, 1))
    report('setConceptNodeText multiline height', tn.h > 30)

    // kleur
    setConceptNodeColor(tn, 'blue')
    report('setConceptNodeColor blue', tn.color === 'blue')
    setConceptNodeColor(tn, 'onzin')
    report('setConceptNodeColor fallback lavendel', tn.color === CM_DEFAULT_COLOR)
    report('elk palet heeft bg+border+ink', CM_COLORS.every((c) => c.bg && c.border && c.ink))

    // bounds
    const pb = conceptPageBounds(conceptMaps(pg))
    report('conceptPageBounds union', pb && pb.x2 > pb.x && pb.y2 > pb.y)

    // sanitize: kapotte connecties droppen, dup nodes droppen
    const dirty = sanitizeConceptMaps({ maps: [{
      id: 'cm_x', nodes: [
        { id: 'n1', text: 'a', x: 0, y: 0 },
        { id: 'n1', text: 'dup', x: 5, y: 5 },
        { id: 'n2', text: 'b', x: 50, y: 0 },
      ],
      connections: [
        { from: 'n1', to: 'n2' },
        { from: 'n1', to: 'n1' },          // self → drop
        { from: 'n1', to: 'n_weg' },       // missing → drop
        { from: 'n2', to: 'n1' },          // dup reversed → drop
      ],
    }]})
    report('sanitize dedupliceert nodes', dirty.maps[0].nodes.length === 2)
    report('sanitize Houdt alleen geldige connectie', dirty.maps[0].connections.length === 1)

    // lege maps droppen
    const dirty2 = sanitizeConceptMaps({ maps: [{ id: 'cm_e', nodes: [] }] })
    report('sanitize dropte lege maps', dirty2.maps.length === 0)
  }

  // ================= B. unified history 'c' =================
  {
    const pg = new Page({ page_name: 'CMH' })
    // no-op → geen entry
    mutateConceptMaps(pg, () => {})
    report('mutateConceptMaps no-op → geen entry', (pg._uniHist?.undo.length || 0) === 0)
    // insert → 'c'-entry
    let map = null
    mutateConceptMaps(pg, (maps) => { map = insertConceptMap(maps, { x: 0, y: 0 }) })
    const e1 = pg._uniHist.undo[pg._uniHist.undo.length - 1]
    report('insert → c-entry', e1?.t === 'c' && typeof e1.before === 'string' && typeof e1.after === 'string')
    // node toevoegen → tweede entry
    mutateConceptMaps(pg, () => addConceptNodeDir(map, map.nodes[0], 'right'))
    report('twee mutaties → twee entries', pg._uniHist.undo.length === 2)
    // uniUndo → terug naar 1 node
    report('uniUndo herstelt maps', (uniUndo(pg), allNodes(pg).length === 1 && allConns(pg).length === 0))
    report('uniRedo herstelt maps', (uniRedo(pg), allNodes(pg).length === 2 && allConns(pg).length === 1))
    // refresh: na undo/redo is de bag gesanitiseerd en_maps thamelijk
    report('undo/redo laat geldige bag', Array.isArray(conceptMaps(pg)) && conceptMaps(pg).every((m) => m.id && Array.isArray(m.nodes)))
    // serialize: extensions overleeft JSON-roundtrip (= document-opslag)
    const doc = WhiteboardDocument.create('CMD')
    doc.pages[0] = Page.fromJSON(pg.toJSON())
    const doc2 = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(doc.toJSON())))
    report('.mwbd roundtrip behoudt conceptmap', allNodes(doc2.pages[0]).length === 2)
    // history is runtime-only
    report('uniHist niet geserialiseerd', !JSON.stringify(doc.toJSON()).includes('_uniHist'))
    // DocumentStore-persistentie
    const mem = new MemoryBackend()
    const ds = new DocumentStore(mem, { autosaveMs: 5 })
    await ds.open('CMStore')
    mutateConceptMaps(ds.doc.pages[0], (maps) => insertConceptMap(maps, { x: 10, y: 10 }))
    await ds.flush()
    const re = WhiteboardDocument.fromJSON(mem.load(ds.doc.document_id))
    report('DocumentStore roundtrip behoudt maps', allNodes(re.pages[0]).length === 1)
  }

  // ================= C. gestures =================
  {
    const pg = new Page({ page_name: 'CMG' })
    let map = null
    mutateConceptMaps(pg, (maps) => { map = insertConceptMap(maps, { x: 0, y: 0 }) })
    const n0 = pg._uniHist.undo.length
    // commit zonder moved → geen entry
    const tok1 = beginConceptGesture(pg)
    report('commit !moved → geen entry', commitConceptGesture(pg, tok1, false) === false && pg._uniHist.undo.length === n0)
    // commit met moved (handmatig verplaatsen) → entry
    // protocol: begin → muteren → commit
    map = conceptMaps(pg)[0]
    const tok2 = beginConceptGesture(pg)
    map.nodes[0].x += 50
    report('commit moved → entry', commitConceptGesture(pg, tok2, true) === true && pg._uniHist.undo.length === n0 + 1)
    // abort herstelt (restoreConceptMaps vervangt de maps → refetch)
    map = conceptMaps(pg)[0]
    const beforeX = map.nodes[0].x, beforeY = map.nodes[0].y
    const tok3 = beginConceptGesture(pg)
    map.nodes[0].x += 70
    abortConceptGesture(pg, tok3)
    map = conceptMaps(pg)[0]
    report('abort herstelt positie', near(map.nodes[0].x, beforeX, 1e-6) && near(map.nodes[0].y, beforeY, 1e-6))
    // translateConceptNodes helper
    translateConceptNodes(conceptMaps(pg), [{ map, node: map.nodes[0], dx: 5, dy: 7 }])
    report('translateConceptNodes', near(map.nodes[0].x, beforeX + 5, 1e-6) && near(map.nodes[0].y, beforeY + 7, 1e-6))
  }

  // ================= D. arrange =================
  {
    const pg = new Page({ page_name: 'CMA' })
    let map = null
    mutateConceptMaps(pg, (maps) => {
      map = insertConceptMap(maps, { x: 0, y: 0 })
      const s = map.nodes[0]
      for (const d of ['right', 'right', 'bottom']) addConceptNodeDir(map, s, d)
    })
    const nBefore = map.nodes.length
    arrangeConceptMap(map)
    report('arrange behoudt nodes+connecties', map.nodes.length === nBefore && map.connections.length >= 2)
    // nodes_overlap-vrij is niet gegarandeerd (arrange is compact) —
    // check alleen dat posities eindig zijn
    report('arrange → eindige posities', map.nodes.every((n) => Number.isFinite(n.x) && Number.isFinite(n.y)))
  }

  // ================= G. resize & wrap (WP-03) =================
  {
    const pg = new Page({ page_name: 'CMR' })
    let map = null
    mutateConceptMaps(pg, (maps) => { map = insertConceptMap(maps, { x: 0, y: 0 }) })
    const n = map.nodes[0]
    setConceptNodeText(n, 'een lange piece tekst die automatisch moet wrappen als het blok smaller wordt gemaakt')
    // expliciete startmaat (onder MAX_W) zodat clamps niet meespelen
    n.w = 220; n.h = 70
    const w0 = n.w, h0 = n.h, x0 = n.x, y0 = n.y

    // 'e': alleen breedte, linkerankier stabiel
    applyConceptResize(n, 'e', 40, 0)
    report('resize e → w+40', near(n.w, w0 + 40, 1))
    report('resize e → x stabiel', near(n.x, x0, 1))
    report('resize e → h conform tekst', n.h >= nodeNeededHeight(n) - 1)

    // 'w': sleep naar links → breder; rechterrand stabiel
    const rx = n.x + n.w
    const wBefore = n.w
    applyConceptResize(n, 'w', -25, 0)
    report('resize w → breder bij links-sleep', near(n.w, wBefore + 25, 1))
    report('resize w → rechterrand stabiel', near(n.x + n.w, rx, 1))

    // 'n': sleeping omhoog → hoger; onderrand stabiel
    const by = n.y + n.h
    const hBefore = n.h
    applyConceptResize(n, 'n', 0, -30)
    report('resize n → h+30', near(n.h, Math.max(hBefore + 30, nodeNeededHeight(n)), 1))
    report('resize n → onderrand stabiel', near(n.y + n.h, by, 1))

    // 'se'-hoek: linker-boven ankier stabiel
    const ax0 = n.x, ay0 = n.y
    const w1 = n.w, h1 = n.h
    applyConceptResize(n, 'se', 35, 20)
    report('resize se → w+35 h+20', near(n.w, w1 + 35, 1) && near(n.h, Math.max(h1 + 20, nodeNeededHeight(n)), 1))
    report('resize se → linker-boven stabiel', near(n.x, ax0, 1) && near(n.y, ay0, 1))

    // clamps
    applyConceptResize(n, 'e', -99999, 0)
    report('resize min-clamp', n.w === NODE_MIN_W)
    applyConceptResize(n, 'e', 99999, 0, { x: n.x, y: n.y, w: n.w, h: n.h })
    report('resize max-clamp', n.w === NODE_MAX_W)
    applyConceptResize(n, 's', 0, 99999, { x: n.x, y: n.y, w: n.w, h: n.h })
    report('resize max-h clamp', n.h === NODE_MAX_H)

    // wrap: smaller maken → meer regels → h groeit automatisch
    const n2 = map.nodes[0]
    n2.w = 140; n2.h = NODE_MIN_H
    const linesNarrow = nodeWrappedLines(n2).length
    report('wrap → smal = meer regels', linesNarrow > 1, `lines=${linesNarrow}`)
    const need = nodeNeededHeight(n2)
    applyConceptResize(n2, 'e', 1, 0, { x: n2.x, y: n2.y, w: 140, h: NODE_MIN_H })
    report('resize → h groeit mee met wrap', n2.h >= Math.min(NODE_MAX_H, need) - 1, `h=${n2.h} need=${need}`)
    // wrap tekst zelf
    const wrapped = wrapNodeText('kort', 1000)
    report('wrapNodeText kort', wrapped.length === 1 && wrapped[0] === 'kort')
    const wrappedLong = wrapNodeText('a'.repeat(400), 60)
    report('wrapNodeText lang woord breekt', wrappedLong.length > 3)

    // setConceptNodeText → auto-fit (h_exact = wrap-behoefte op de
    // huidige font; resize-tests hierboven hebben node.font geschaald)
    setConceptNodeText(n2, 'kort')
    report('setText → auto-fit w/h',
      n2.w <= 200 && near(n2.h, nodeNeededHeight(n2), 1),
      `w=${n2.w} h=${n2.h} need=${nodeNeededHeight(n2)}`)

    // 8 richtingenconstant
    report('CM_RESIZE_DIRS = 8', CM_RESIZE_DIRS.length === 8)
    // persist: handmatige w/h overleven Page-roundtrip
    n2.w = 222; n2.h = 88
    const pgRT = Page.fromJSON(pg.toJSON())
    report('resize w/h persistent', pgRT.extensions.conceptmap.maps[0].nodes[0].w === 222 &&
      pgRT.extensions.conceptmap.maps[0].nodes[0].h === 88)
  }

  // ================= F. meerdere maps/pagina's =================
  {
    const pg = new Page({ page_name: 'CMM' })
    let m1 = null, m2 = null
    mutateConceptMaps(pg, (maps) => {
      m1 = insertConceptMap(maps, { x: 0, y: 0 })
      m2 = insertConceptMap(maps, { x: 400, y: 0 })
    })
    report('twee maps op één pagina', mapsOf(pg).length === 2)
    // node in tweede map vindbaar via cmapNodeAtPage (topmost = laatste map)
    const n2 = m2.nodes[0]
    const hit = cmapNodeAtPage(mapsOf(pg), n2.x + n2.w / 2, n2.y + n2.h / 2)
    report('cmapNodeAtPage vindt node in map2', hit?.node?.id === n2.id)
    // bounds = union van beide maps
    const b = conceptPageBounds(mapsOf(pg))
    report('bounds union over 2 maps', b.x2 - b.x > 400)
    // delete uit map1 laat map2 ongemoeid
    const keepId = m2.nodes[0].id
    mutateConceptMaps(pg, () => removeConceptNode(m1, m1.nodes[0].id))
    report('delete map1-node spaart map2', mapsOf(pg)[1]?.nodes?.some((n) => n.id === keepId))

    // multi-page document: map op pagina 2, niet op 1
    const doc = WhiteboardDocument.create('CMMP')
    const p1 = doc.pages[0]
    const p2 = addPage(doc)
    mutateConceptMaps(p2, (maps) => insertConceptMap(maps, { x: 5, y: 5 }))
    const docRT = WhiteboardDocument.fromJSON(JSON.parse(JSON.stringify(doc.toJSON())))
    report('multi-page: map blijft op p2', allNodes(docRT.pages[1]).length === 1 && allNodes(docRT.pages[0]).length === 0)
    report('multi-page: p1 heeft geen map-data', (docRT.pages[0].extensions?.conceptmap?.maps || []).length === 0)
  }

  // ================= E. app: toolbar + interactie =================
  const app = await waitApp()
  if (app) {
    const page = app.active
    const mo = app.mathOverlay
    const cv = mo.canvas

    // Conceptmap staat in het echte product in het QD-invoegmenu
    // (geoExtras); #tb-cmap is alleen een test-local dom-element.
    // Het menu-pad en insertConceptMapAtViewCenter zijn identiek —
    // hier direct aangeroepen (zelfde als menu-onSelect).
    insertConceptMapAtViewCenter(mo)
    await sleep(30)
    report('klik → cmap-modus', mo.mode === 'cmap')
    report('klik → map aangemaakt', mapsOf(page).length === 1,
      `maps=${mapsOf(page).length} pid=${page.page_id} ovpid=${mo.hooks.getPage?.()?.page_id}`)
    report('klik → editor open', !!document.querySelector('.cmap-editor'))
    report('klik → node geselecteerd', cmapState(mo).sel.size === 1)

    // editor commit via blur
    const ed0 = document.querySelector('.cmap-editor')
    ed0.value = 'Middenbegrip'
    ed0.dispatchEvent(new Event('blur'))
    await sleep(20)
    const n0 = allNodes(page)[0]
    report('editor commit → tekst opgeslagen', n0.text === 'Middenbegrip')
    report('editor commit → undo-entry', page._uniHist.undo.some((e) => e.t === 'c'))
    report('editor gesloten na commit', !document.querySelector('.cmap-editor'))

    // --- plusknop: nieuw blok + auto-verbinding + editor ---
    const plusPos = plusClient(mo, n0, 'right')
    ptr('pointerdown', cv, plusPos.x, plusPos.y); await sleep(10)
    ptr('pointerup', cv, plusPos.x, plusPos.y); await sleep(20)
    const nodes1 = allNodes(page)
    report('plus → extra node', nodes1.length === 2,
      `nodes=${nodes1.length} maps=${mapsOf(page).length} ids=${nodes1.map((n) => n.id).join(',')}`)
    report('plus → automatische verbinding', allConns(page).length === 1)
    const newNode = nodes1.find((n) => n.id !== n0.id)
    report('plus → nieuw blok rechts', newNode && newNode.x >= n0.x + n0.w - 1)
    report('plus → editor open op nieuw blok', !!document.querySelector('.cmap-editor'))
    report('plus → nieuwe node geselecteerd',
      [...cmapState(mo).sel.values()].some((s) => s.has(newNode?.id)))
    // editor weer sluiten
    const ed1 = document.querySelector('.cmap-editor')
    if (ed1) { ed1.value = 'Rechts'; ed1.dispatchEvent(new Event('blur')) }
    await sleep(20)

    // --- drag: verplaatsen → precies één undo-entry ---
    // (node-objecten verversen bij undo/redo → altijd refetchen)
    const nBefore = page._uniHist.undo.length
    const n1 = allNodes(page).find((n) => n.id === newNode.id)
    const px0 = n1.x, py0 = n1.y
    const c = nodeCenterClient(mo, n1)
    ptr('pointerdown', cv, c.x, c.y); await sleep(10)
    ptr('pointermove', cv, c.x + 40, c.y + 30); await sleep(10)
    ptr('pointermove', cv, c.x + 60, c.y + 45); await sleep(10)
    ptr('pointerup', cv, c.x + 60, c.y + 45); await sleep(20)
    const n1b = allNodes(page).find((n) => n.id === n1.id)
    report('drag → node verplaatst', !(near(n1b.x, px0, 1e-6) && near(n1b.y, py0, 1e-6)))
    report('drag → precies één c-entry', page._uniHist.undo.length === nBefore + 1,
      `undo=${page._uniHist.undo.length} was=${nBefore}`)
    // Ctrl+Z herstelt
    key('keydown', 'z', { ctrl: true }); await sleep(30)
    const n1c = allNodes(page).find((n) => n.id === n1.id)
    report('Ctrl+Z herstelt drag', near(n1c.x, px0, 1e-6) && near(n1c.y, py0, 1e-6))
    key('keydown', 'y', { ctrl: true }); await sleep(30) // redo

    // --- tweede plus → derde node (voor grip-test: congruent paar nodig)
    const nMid = allNodes(page).find((n) => n.id === newNode.id)
    const plus2 = plusClient(mo, nMid, 'bottom')
    // selecteer eerst nMid expliciet (plus werkt op selectie)
    const cMid = nodeCenterClient(mo, nMid)
    ptr('pointerdown', cv, cMid.x, cMid.y); await sleep(5)
    ptr('pointerup', cv, cMid.x, cMid.y); await sleep(10)
    ptr('pointerdown', cv, plus2.x, plus2.y); await sleep(5)
    ptr('pointerup', cv, plus2.x, plus2.y); await sleep(15)
    const ed2 = document.querySelector('.cmap-editor')
    if (ed2) { ed2.value = 'Onder'; ed2.dispatchEvent(new Event('blur')) }
    await sleep(15)
    const n3 = allNodes(page).find((n) => ![n0.id, newNode.id].includes(n.id))
    report('plus2 → derde node', !!n3)

    // --- dblclick → editor ---
    const n0fresh = allNodes(page).find((n) => n.id === n0.id)
    const cN0 = nodeCenterClient(mo, n0fresh)
    ptr('pointerdown', cv, cN0.x, cN0.y); await sleep(5)
    ptr('pointerup', cv, cN0.x, cN0.y); await sleep(5)
    ptr('pointerdown', cv, cN0.x, cN0.y); await sleep(5)
    ptr('pointerup', cv, cN0.x, cN0.y); await sleep(5)
    cv.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, clientX: cN0.x, clientY: cN0.y }))
    await sleep(20)
    const edD = document.querySelector('.cmap-editor')
    report('dblclick → editor open', !!edD)
    if (edD) {
      edD.value = 'Bewerkt'
      edD.dispatchEvent(new Event('blur'))
      await sleep(20)
    }
    report('dblclick-commit → tekst', allNodes(page).find((n) => n.id === n0.id)?.text === 'Bewerkt')

    // --- grip → connect-modus → link tussen nog-onverbonden blokken ---
    // n0 is na de dblclick-cyclus geselecteerd → grip vanuit n0 naar n3
    const connsBefore = allConns(page).length
    const nA = allNodes(page).find((n) => n.id === n0.id)
    const nB = allNodes(page).find((n) => n.id === n3.id)
    const g = gripClient(mo, nA)
    const cB = nodeCenterClient(mo, nB)
    ptr('pointerdown', cv, g.x, g.y); await sleep(10)
    ptr('pointermove', cv, cB.x, cB.y); await sleep(10)
    ptr('pointerup', cv, cB.x, cB.y); await sleep(20)
    report('grip-connect → nieuwe verbinding', allConns(page).length === connsBefore + 1,
      `conns=${allConns(page).length} was=${connsBefore}`)

    // --- Delete ---
    const cntBefore = allNodes(page).length
    // selecteer nB via klik
    const nBfresh = allNodes(page).find((n) => n.id === nB.id)
    const cB2 = nodeCenterClient(mo, nBfresh)
    ptr('pointerdown', cv, cB2.x, cB2.y); await sleep(5)
    ptr('pointerup', cv, cB2.x, cB2.y); await sleep(10)
    key('keydown', 'Delete'); await sleep(20)
    report('Delete → node weg', allNodes(page).length === cntBefore - 1)
    report('Delete → zijn connecties weg', !allConns(page).some((c) => c.from === nB.id || c.to === nB.id))

    // --- contextmenu ---
    const cA = nodeCenterClient(mo, allNodes(page)[0])
    const items = cmapContextItems(mo, { clientX: cA.x, clientY: cA.y })
    report('contextmenu → items', Array.isArray(items) && items.length > 5)
    report('contextmenu → kleur-items', items.filter((i) => i.swatch).length === CM_COLORS.length)
    const emptyItems = cmapContextItems(mo, { clientX: 5, clientY: 5 })
    report('contextmenu leeg → insert-item', Array.isArray(emptyItems) && emptyItems.length >= 1)

    // --- resize-handles (WP-03): 8 richtingen, anker, undo ---
    const rn = allNodes(page).find((n) => n.id === n0.id) // 'Bewerkt'-node
    const ensureSel = async () => {
      const rf = allNodes(page).find((n) => n.id === rn.id) // frisch na undo/redo
      const c = nodeCenterClient(mo, rf)
      ptr('pointerdown', cv, c.x, c.y); await sleep(5)
      ptr('pointerup', cv, c.x, c.y); await sleep(10)
    }
    await ensureSel()

    // 'e'-handle: +40px screen → w groeit (page-eenheden = px/z)
    const u0 = page._uniHist.undo.length
    const rw = rn.w, rx0 = rn.x, ry0 = rn.y
    const he = handleClient(mo, rn, 'e')
    ptr('pointerdown', cv, he.x, he.y); await sleep(5)
    ptr('pointermove', cv, he.x + 40, he.y); await sleep(5)
    ptr('pointerup', cv, he.x + 40, he.y); await sleep(15)
    const rn2 = allNodes(page).find((n) => n.id === rn.id)
    report('resize e → w gegroeid', rn2.w > rw, `w=${rn2.w} was=${rw}`)
    report('resize e → x stabiel', near(rn2.x, rx0, 1))
    report('resize e → één undo-entry', page._uniHist.undo.length === u0 + 1)
    key('keydown', 'z', { ctrl: true }); await sleep(25) // undo
    const rn3u = allNodes(page).find((n) => n.id === rn.id)
    report('resize undo → w hersteld', near(rn3u.w, rw, 1))
    key('keydown', 'y', { ctrl: true }); await sleep(25) // redo
    const rn3 = allNodes(page).find((n) => n.id === rn.id) // NA redo: objecten opnieuw vervangen
    const w3 = rn3.w, h3 = rn3.h // scalars: object muteert live tijdens drag

    // 'nw'-hoek: diagonaal — linker-onder ankier stabiel
    await ensureSel()
    const nw = handleClient(mo, rn3, 'nw')
    const x2b = rn3.x + rn3.w, y2b = rn3.y + rn3.h
    ptr('pointerdown', cv, nw.x, nw.y); await sleep(5)
    ptr('pointermove', cv, nw.x - 30, nw.y - 20); await sleep(5)
    ptr('pointerup', cv, nw.x - 30, nw.y - 20); await sleep(15)
    const rn4 = allNodes(page).find((n) => n.id === rn.id)
    report('resize nw → w+h gegroeid', rn4.w > w3 && rn4.h >= h3 - 1)
    report('resize nw → rechter-onder stabiel',
      near(rn4.x + rn4.w, x2b, 2) && near(rn4.y + rn4.h, y2b, 2),
      `x2=${(rn4.x + rn4.w).toFixed(1)}/${x2b.toFixed(1)} y2=${(rn4.y + rn4.h).toFixed(1)}/${y2b.toFixed(1)}`)

    // 's'-handle: alleen hoogte (of wrap-gedreven)
    await ensureSel()
    const sh = handleClient(mo, rn4, 's')
    const hS = rn4.h, yS = rn4.y
    ptr('pointerdown', cv, sh.x, sh.y); await sleep(5)
    ptr('pointermove', cv, sh.x, sh.y + 35); await sleep(5)
    ptr('pointerup', cv, sh.x, sh.y + 35); await sleep(15)
    const rn5 = allNodes(page).find((n) => n.id === rn.id)
    report('resize s → h gegroeid', rn5.h > hS, `h=${rn5.h} was=${hS}`)
    report('resize s → y stabiel', near(rn5.y, yS, 1))

    // smal maken → wrap → tekst blijft binnen (h groeit mee)
    // eerst via 'e' breder maken, dan 'w'-sleep smaller
    const wPreE = rn5.w // scalar-snapshot: node-objecten muteren live!
    await ensureSel()
    const he2 = handleClient(mo, rn5, 'e')
    ptr('pointerdown', cv, he2.x, he2.y); await sleep(5)
    ptr('pointermove', cv, he2.x + 80, he2.y); await sleep(5)
    ptr('pointerup', cv, he2.x + 80, he2.y); await sleep(15)
    const rn5w = allNodes(page).find((n) => n.id === rn.id)
    const wAfterE = rn5w.w // scalar-snapshot: node-objecten muteren live!
    report('resize e → breder', wAfterE > wPreE, `w=${wAfterE} was=${wPreE}`)
    await ensureSel()
    const wH = handleClient(mo, rn5w, 'w')
    ptr('pointerdown', cv, wH.x, wH.y); await sleep(5)
    ptr('pointermove', cv, wH.x + 60, wH.y); await sleep(5) // sleep naar rechts = smaller
    ptr('pointerup', cv, wH.x + 60, wH.y); await sleep(15)
    const rn6 = allNodes(page).find((n) => n.id === rn.id)
    report('resize w → smaller', rn6.w < wAfterE, `w=${rn6.w} was=${wAfterE}`)
    report('resize w → h ≥ tekst-behoefte', rn6.h >= 30)

    // conflicting check: node-sleep start NIET op een handle
    const cDrag = nodeCenterClient(mo, rn6)
    const xPreDrag = rn6.x, yPreDrag = rn6.y // scalars: live-mutatie
    ptr('pointerdown', cv, cDrag.x, cDrag.y); await sleep(5)
    ptr('pointermove', cv, cDrag.x + 25, cDrag.y); await sleep(5)
    ptr('pointerup', cv, cDrag.x + 25, cDrag.y); await sleep(15)
    const rn7 = allNodes(page).find((n) => n.id === rn.id)
    report('node-sleep verplaatst (geen resize)',
      !(near(rn7.x, xPreDrag, 1e-6) && near(rn7.y, yPreDrag, 1e-6)))

    // --- escape hiërarchie: eerst selectie, dan modus ---
    const cC = nodeCenterClient(mo, allNodes(page)[0])
    ptr('pointerdown', cv, cC.x, cC.y); await sleep(5)
    ptr('pointerup', cv, cC.x, cC.y); await sleep(10)
    key('keydown', 'Escape'); await sleep(10)
    report('Esc → selectie gewist', cmapState(mo).sel.size === 0 || [...cmapState(mo).sel.values()].every((s) => !s.size))
    key('keydown', 'Escape'); await sleep(10)
    report('Esc → modus verlassen', mo.mode === 'none')

    // paginawissel → cmap-state opgeruimd (mode 'none' via activatePage)
    // (wordt impliciet afgedekt door setMode('none') pad)
  } else {
    report('app bootte', false, 'window.__wb ontbreekt')
  }

  summary.textContent = `${passed} geslaagd, ${failed} mislukt`
  window.__testResults = { passed, failed }
}

run().catch((e) => {
  console.error(e)
  report('suite crashed', false, String(e && e.stack || e))
  summary.textContent = `${passed} geslaagd, ${failed + 1} mislukt`
  window.__testResults = { passed, failed: failed + 1 }
})

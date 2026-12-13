// WP-Tools: afbeeldingstools (bijsnijden/draaien/spiegelen/vervangen).
// Boot de echte App via src/main.js; pure helpers + ImageTools-overlay
// met echte canvas/dataURL's in de browser.
import '../src/main.js'
import { clampCrop, transformAsset, imageSize, ImageTools } from '../src/images.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0
function report(name, ok, detail = '') {
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = (ok ? 'PASS ' : 'FAIL ') + name + (detail ? '  — ' + detail : '')
  results.appendChild(d)
  if (ok) passed++; else failed++
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
async function waitApp() {
  for (let i = 0; i < 100 && !window.__wb; i++) await sleep(50)
  return window.__wb || null
}
const near = (a, b, eps = 0.6) => Math.abs(a - b) <= eps

// ---- test-afbeelding: 4x2, links rood / rechts blauw ----
function makeTestImg() {
  const c = document.createElement('canvas')
  c.width = 4; c.height = 2
  const x = c.getContext('2d')
  x.fillStyle = '#ff0000'; x.fillRect(0, 0, 2, 2)
  x.fillStyle = '#0000ff'; x.fillRect(2, 0, 2, 2)
  return c.toDataURL('image/png')
}

async function main() {
  const app = await waitApp()
  report('app boot', !!app)
  if (!app) { summary.textContent = 'SUMMARY 0 pass / 1 fail'; return }

  // ---- clampCrop ----
  const c1 = clampCrop({ x: -5, y: -5, w: 50, h: 50 }, 100, 80)
  report('clampCrop negatief', c1.x === 0 && c1.y === 0 && c1.w === 50 && c1.h === 50, JSON.stringify(c1))
  const c2 = clampCrop({ x: 90, y: 70, w: 50, h: 50 }, 100, 80)
  report('clampCrop overflow', c2.x === 90 && c2.y === 70 && c2.w === 10 && c2.h === 10, JSON.stringify(c2))
  const c3 = clampCrop({ x: 10, y: 10, w: 0, h: 0 }, 100, 80)
  report('clampCrop min 1px', c3.w === 1 && c3.h === 1, JSON.stringify(c3))

  // ---- imageSize ----
  const src = makeTestImg()
  const sz = await imageSize(src)
  report('imageSize 4x2', sz.w === 4 && sz.h === 2, JSON.stringify(sz))

  // ---- transformAsset: rotate 90 ----
  const rot = await transformAsset(src, { rotate: 90 })
  report('rotate 90 → 2x4', rot.w === 2 && rot.h === 4, `${rot.w}x${rot.h}`)
  // pixel-check via canvas
  {
    const im = new Image(); im.src = rot.src
    await new Promise((r) => { im.onload = r })
    const cv = document.createElement('canvas'); cv.width = rot.w; cv.height = rot.h
    const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0)
    const d = cx.getImageData(0, 0, rot.w, rot.h).data
    const px = (x, y) => [d[(y * rot.w + x) * 4], d[(y * rot.w + x) * 4 + 1], d[(y * rot.w + x) * 4 + 2]]
    // rotate 90° CW: origineel links(0..2)=rood → na rotatie BOVEN (y=0 rij)
    const topLeft = px(0, 0), botLeft = px(0, rot.h - 1)
    const isRed = (p) => p[0] > 200 && p[1] < 80 && p[2] < 80
    const isBlue = (p) => p[2] > 200 && p[0] < 80
    report('rotate: rood boven', isRed(topLeft), JSON.stringify(topLeft))
    report('rotate: blauw onder', isBlue(botLeft), JSON.stringify(botLeft))
  }

  // ---- transformAsset: crop linkerhelft ----
  const cr = await transformAsset(src, { crop: { x: 0, y: 0, w: 2, h: 2 } })
  report('crop → 2x2', cr.w === 2 && cr.h === 2, `${cr.w}x${cr.h}`)
  {
    const im = new Image(); im.src = cr.src
    await new Promise((r) => { im.onload = r })
    const cv = document.createElement('canvas'); cv.width = cr.w; cv.height = cr.h
    const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0)
    const p = cx.getImageData(0, 0, 1, 1).data
    report('crop: pixel rood', p[0] > 200 && p[2] < 80, `rgb(${p[0]},${p[1]},${p[2]})`)
  }

  // ---- transformAsset: flipH ----
  const fh = await transformAsset(src, { flipH: true })
  {
    const im = new Image(); im.src = fh.src
    await new Promise((r) => { im.onload = r })
    const cv = document.createElement('canvas'); cv.width = fh.w; cv.height = fh.h
    const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0)
    const p = cx.getImageData(0, 0, 1, 1).data // was rood links → nu blauw links
    report('flipH: links nu blauw', p[2] > 200 && p[0] < 80, `rgb(${p[0]},${p[1]},${p[2]})`)
  }

  // ---- ImageTools.sync met echte app ----
  const page = app.active
  const store = page.store
  const ed = app.qd.editor
  const boardEl = document.getElementById('board')
  const tools = new ImageTools({ getEditor: () => ed, getBoard: () => boardEl })
  app.imageTools = tools

  const assetId = 'asset:test1'
  store.put({ id: assetId, typeName: 'asset', src, w: 4, h: 2 })
  const sid = 'shape:testimg1'
  store.put({ id: sid, type: 'image', x: 100, y: 100, rot: 0,
    props: { w: 200, h: 100, assetId } })
  ed.setSelection ? ed.setSelection([sid]) : (ed.selection = new Set([sid]))
  if (ed.emit) ed.emit('selection')
  tools.sync()
  report('sync: balk zichtbaar', tools.bar && tools.bar.style.display === 'flex')
  report('shapeId gezet', tools.shapeId === sid)

  ed.selection = new Set([sid, 'shape:other'])
  tools.sync()
  report('sync: multi-select → balk weg', tools.bar.style.display === 'none')

  ed.selection = new Set()
  tools.sync()
  report('sync: lege selectie ok', true)

  // ---- regressie: "Toepassen" in crop-overlay ----
  // De pointerdown-handler van de overlay vuurde ook voor de
  // knoppenbalk en reset de crop-rect naar 0×0 → Toepassen deed
  // stilletjes niets. Nu moet de rect behouden blijven en de apply
  // een nieuwe asset + shape-update opleveren.
  {
    ed.selection = new Set([sid])
    if (ed.emit) ed.emit('selection')
    tools.sync()
    const shape = store.get(sid)
    await tools._act('crop')
    report('crop: overlay open', !!tools.cropOv)
    const okBtn = tools.cropOv?.querySelector('[data-a=ok]')
    const rectVoor = tools._crop ? { ...tools._crop.rect } : null
    // pointerdown op de knop bubbelt naar ov.down — mag NIET resetten
    okBtn.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, clientX: 5, clientY: 5 }))
    const rectNa = tools._crop ? { ...tools._crop.rect } : null
    report('crop: knop-klik reset rect niet',
      !!rectNa && rectNa.w === rectVoor.w && rectNa.h === rectVoor.h,
      JSON.stringify({ voor: rectVoor, na: rectNa }))
    const oudeAsset = shape.props.assetId
    okBtn.click()
    await sleep(400)
    const shapeNa = store.get(sid)
    report('crop: Toepassen past toe',
      !!shapeNa && shapeNa.props.assetId !== oudeAsset,
      `asset ${oudeAsset} → ${shapeNa?.props.assetId}`)
    report('crop: overlay gesloten', !tools.cropOv)
  }

  // ---- img-bar stapelt t.o.v. de sel-bar (uitlijnen/sluiten) ----
  // Voorheen zweefden beide balken op exact dezelfde plek boven de
  // selectie → overlap. Nu moet de img-bar er direct boven/onder staan.
  {
    const sb = document.createElement('div')
    sb.className = 'sel-bar'
    sb.style.cssText = 'display:flex;left:10px;top:100px'
    sb.innerHTML = '<button>x</button>'
    boardEl.appendChild(sb)
    ed.selection = new Set([sid])
    if (ed.emit) ed.emit('selection')
    tools.sync()
    const ib = tools.bar
    const overlap = ib.offsetTop < sb.offsetTop + sb.offsetHeight - 1
      && ib.offsetTop + ib.offsetHeight > sb.offsetTop + 1
    report('img-bar overlapt sel-bar niet', !overlap,
      `img ${ib.offsetTop}..${ib.offsetTop + ib.offsetHeight} vs sel ${sb.offsetTop}..${sb.offsetTop + sb.offsetHeight}`)
    sb.remove()
  }

  summary.textContent = `SUMMARY ${passed} pass / ${failed} fail`
  console.log(`SUMMARY ${passed} pass / ${failed} fail`)
}
main().catch((e) => {
  console.log('EXC ' + (e.stack || e))
  summary.textContent = 'SUMMARY crash'
})

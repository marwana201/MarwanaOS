import { PreviewDocumentStore } from './animationPreviewApp.js'
import { AnimationInteractions } from './animationInteractions.js'

const status = document.getElementById('status')
const time = document.getElementById('time')
const range = document.getElementById('timeline')
const paramsPanel = document.getElementById('params')
const scenesPanel = document.getElementById('scenes')
const canvasEl = document.getElementById('preview')

let sceneChips = []
function buildScenes (spec) {
  if (!scenesPanel) return
  scenesPanel.innerHTML = ''; sceneChips = []
  const scenes = ((spec?.didactics?.scenes) || []).filter(s => s && Number.isFinite(s.at_ms))
  if (!scenes.length) return
  for (const sc of scenes) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'scene'
    const ph = sc.phase ? `<span class="ph">${sc.phase}</span>` : ''
    b.innerHTML = ph + String(sc.title || 'Scene')
    b.dataset.at = String(sc.at_ms)
    b.title = sc.role ? String(sc.role) : ''
    b.addEventListener('click', () => { try { store.playback?.seek(Number(sc.at_ms)); store.render(); store.onState(store.state()) } catch { /* negeer */ } })
    scenesPanel.append(b); sceneChips.push({ el: b, at_ms: Number(sc.at_ms) })
  }
  markScene(0)
}
function markScene (t) {
  if (!sceneChips.length) return
  let active = sceneChips[0]
  for (const c of sceneChips) { if (t >= c.at_ms - 1) active = c }
  for (const c of sceneChips) c.el.classList.toggle('active', c === active)
}

const SUP = { '0': '⁰', '1': '¹', '2': '²', '3': '³', '4': '⁴', '5': '⁵', '6': '⁶', '7': '⁷', '8': '⁸', '9': '⁹' }
const pretty = (n) => String(n).replace(/\d/g, ch => SUP[ch] || ch)
const fmt = (v) => { const n = Number(v); return Number.isInteger(n) ? String(n) : String(Math.round(n * 100) / 100) }
const paramRows = new Map()
function buildParams (spec) {
  if (!paramsPanel) return; paramsPanel.innerHTML = ''; paramRows.clear()
  const defs = (spec?.scene?.parameters) || {}
  const names = Object.keys(defs); if (!names.length) return
  paramsPanel.style.cssText = 'display:flex;flex-wrap:wrap;gap:14px;margin-top:12px;padding:10px 12px;background:#111b2e;border-radius:12px'
  for (const name of names) {
    const d = defs[name]; const row = document.createElement('div'); row.style.cssText = 'display:flex;flex-direction:column;gap:4px;min-width:140px;flex:1'
    const head = document.createElement('div'); head.style.cssText = 'display:flex;justify-content:space-between;font-size:12px;color:#9fb3d1'
    const label = document.createElement('span'); label.textContent = pretty(name); label.title = name; label.style.cssText = 'font-weight:600;letter-spacing:.02em'
    const value = document.createElement('span'); value.textContent = fmt(d.value); value.dataset.paramValue = name; value.style.cssText = 'font-variant-numeric:tabular-nums;font-weight:600'
    head.append(label, value); row.append(head)
    if (typeof d.expr === 'string' && d.expr.trim()) { const note = document.createElement('div'); note.style.cssText = 'font-size:11px;color:#64748b'; note.textContent = 'afgeleid · automatisch'; row.append(note) }
    else {
      const input = document.createElement('input'); input.type = 'range'; input.min = d.min; input.max = d.max; input.step = d.step && d.step > 0 ? d.step : (d.max - d.min) / 200 || 1; input.value = d.value; input.dataset.param = name; input.style.cssText = 'accent-color:#7aa2ff;width:100%;cursor:pointer'
      input.addEventListener('input', () => { try { const v = store.runtime.setParameter(name, Number(input.value)); value.textContent = fmt(v); store.refit(); syncDerived() } catch { /* negeer */ } })
      row.append(input); paramRows.set(name, input)
    }
    paramsPanel.append(row)
  }
}
function syncDerived () { if (!paramsPanel) return; for (const span of paramsPanel.querySelectorAll('[data-param-value]')) { const n = span.dataset.paramValue; const v = store.runtime?.parameters?.get?.(n); if (typeof v === 'number') span.textContent = fmt(v) } }
function syncPlaybackParams (params) {
  if (!paramsPanel || !params) return
  for (const [n, v] of Object.entries(params)) {
    if (typeof v !== 'number') continue
    const inp = paramRows.get(n)
    if (inp && document.activeElement !== inp) inp.value = v
    const span = paramsPanel.querySelector(`[data-param-value="${n}"]`)
    if (span) span.textContent = fmt(v)
  }
}

let interactions = null
function buildInteractions (spec) {
  interactions?.dispose()
  interactions = new AnimationInteractions(spec, {
    canvas: canvasEl,
    state: () => store.playback?.state?.(),
    setParameter: (n, v) => store.runtime.setParameter(n, v),
    render: () => { store.render(); store.onState(store.state()) },
    onParams: () => { const s = store.state(); syncPlaybackParams(s.parameters || {}) },
    pause: () => store.playback?.pause(),
    play: () => store.playback?.play(),
    seek: (ms) => { store.playback?.seek(ms); store.render(); store.onState(store.state()) },
    worldFromScreen: (sx, sy) => { const cam = store._camera(); return { x: sx / cam.z - cam.x, y: sy / cam.z - cam.y } },
    screenOf: (w) => { const cam = store._camera(); return { x: (w.x + cam.x) * cam.z, y: (w.y + cam.y) * cam.z } },
    bounds: () => store.bounds || null,
    syncBuilt: (m) => { store.extraEntities = m instanceof Map ? m : new Map() },
  })
}

const store = new PreviewDocumentStore(canvasEl, (s) => {
  if (time) time.textContent = `${s.time_ms} / ${s.duration_ms} ms`
  if (range) { range.max = s.duration_ms || 1; range.value = s.time_ms }
  markScene(s.time_ms || 0)
  syncPlaybackParams(s.parameters || {})
  interactions?.update?.(s.time_ms || 0, s.playing === true)
  postState(s)
}, (spec) => { buildParams(spec); buildScenes(spec); buildInteractions(spec) })
store.resetHooks.push(() => interactions?.reset?.())
store.seekHooks.push(() => interactions?.dismissPanel?.())
store.start()

const cmd = (command, payload = {}) => {
  try {
    store.command({ command, payload })
    return true
  } catch (e) {
    if (status) status.textContent = `fout: ${e.message || e}`
    return false
  }
}

const stepTimes = () => {
  const s = new Set(); const sp = store.runtime?.spec || {}
  ;(sp.timeline || []).forEach(e => { if (Number.isInteger(e?.at_ms)) s.add(e.at_ms) })
  ;(sp.interactions || []).forEach(i => { if (Number.isInteger(i?.at_ms)) s.add(i.at_ms) })
  return [...s].sort((a, b) => a - b)
}
const stepBy = (dir) => {
  const ts = stepTimes(); if (!ts.length) return
  const pos = store.playback?.position || 0; let t = null
  if (dir > 0) { t = ts.find(x => x > pos + 40) } else { for (let i = ts.length - 1; i >= 0; i--) { if (ts[i] < pos - 40) { t = ts[i]; break } } }
  if (t !== null) cmd('seek', { value: t })
}

document.getElementById('play')?.addEventListener('click', () => cmd(store.playback?.playing ? 'pause' : 'play'))
document.getElementById('stop')?.addEventListener('click', () => cmd('stop'))
range?.addEventListener('input', () => cmd('seek', { value: Number(range.value) }))
document.getElementById('speed')?.addEventListener('change', (e) => cmd('set_speed', { value: Number(e.target.value) }))
document.getElementById('prevStep')?.addEventListener('click', () => stepBy(-1))
document.getElementById('nextStep')?.addEventListener('click', () => stepBy(1))

function postState (s) {
  try {
    window.parent?.postMessage({ type: 'mwai-anim-state', playing: !!s.playing, position_ms: s.time_ms || 0, duration_ms: s.duration_ms || 0 }, '*')
  } catch { /* parent afwezig */ }
}

window.addEventListener('message', (ev) => {
  const d = ev?.data
  if (!d || d.type !== 'mwai-anim') return
  if (d.op === 'init' && d.spec) {
    const ok = cmd('initialize_preview', { spec: d.spec })
    if (ok && Number.isFinite(d.position_ms)) cmd('seek', { value: d.position_ms })
    if (status) status.textContent = ok ? 'klaar' : 'initialisatie mislukt'
    postState(store.state())
  } else if (d.op === 'command') {
    cmd(d.command, d.payload || {})
  }
})
window.__wbAnimEmbed = { store, cmd, state: () => store.state() }

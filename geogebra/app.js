// GeoGebra Studio — MarwanaOS-schil rond de OFFICIËLE GeoGebra-engine.
// Laadt deployggb.js van geogebra.org en bedient de echte
// Calculator Suite via de officiële Apps API (appletOnLoad → api).
// Opslaan loopt via de lokale host-endpoints (/__ggb_*); GeoGebra's
// eigen file-features staan uit zodat niets ongemerkt verloren gaat.

const I18N = {
  nl: {
    new: 'Nieuw', open: 'Openen', save: 'Opslaan', saveas: 'Opslaan als…',
    imp: '.ggb importeren', open_title: 'Opgeslagen constructies',
    no_files: 'Nog geen opgeslagen constructies.', offline_title: 'GeoGebra is niet bereikbaar',
    offline_body: 'GeoGebra Studio heeft internet nodig om de officiële GeoGebra-engine te laden. Controleer je verbinding en probeer opnieuw.',
    retry: 'Opnieuw proberen', loading: 'GeoGebra laden…', cancel: 'Annuleren',
    saveas_title: 'Opslaan als', untitled: 'Naamloze constructie',
    deleted: 'Constructie verwijderen?', restored: 'Er is een autosave gevonden.',
    apps: { graphing: 'Grafiek', geometry: 'Meetkunde', cas: 'CAS', '3d': '3D', probability: 'Kans', scientific: 'Wetenschappelijk' },
  },
  en: {
    new: 'New', open: 'Open', save: 'Save', saveas: 'Save as…',
    imp: 'Import .ggb', open_title: 'Saved constructions',
    no_files: 'No saved constructions yet.', offline_title: 'GeoGebra is unreachable',
    offline_body: 'GeoGebra Studio needs an internet connection to load the official GeoGebra engine. Check your connection and try again.',
    retry: 'Try again', loading: 'Loading GeoGebra…', cancel: 'Cancel',
    saveas_title: 'Save as', untitled: 'Untitled construction',
    deleted: 'Delete construction?', restored: 'An autosave was found.',
    apps: { graphing: 'Graphing', geometry: 'Geometry', cas: 'CAS', '3d': '3D', probability: 'Probability', scientific: 'Scientific' },
  },
}
const LANG = (navigator.language || 'nl').toLowerCase().startsWith('nl') ? 'nl' : 'en'
const T = I18N[LANG]
const $ = (s) => document.querySelector(s)

const SUITE_APPS = [
  ['graphing', 'ƒ'], ['geometry', '△'], ['cas', '∫'],
  ['3d', '⧉'], ['probability', '◔'], ['scientific', '√'],
]

const state = {
  api: null,          // officiële GeoGebra Apps API-object
  ready: false,
  current: null,      // {id, name} — null = nog niet opgeslagen
  dirty: false,
  appCode: 'graphing',
}

function t(k) { return T[k] ?? k }
function status(msg, ms = 4000) {
  const el = $('#ggb-status')
  el.textContent = msg
  clearTimeout(status._h)
  status._h = setTimeout(() => { el.textContent = '' }, ms)
}

// ---------- i18n + toolbar ----------

function applyI18n() {
  document.documentElement.lang = LANG
  $('#ggb-new').textContent = t('new')
  $('#ggb-open').textContent = t('open')
  $('#ggb-save').textContent = t('save')
  $('#ggb-saveas').textContent = t('saveas')
  $('#ggb-import').textContent = t('imp')
}

function buildAppSwitcher() {
  const nav = $('#ggb-apps')
  nav.innerHTML = ''
  for (const [code, icon] of SUITE_APPS) {
    const b = document.createElement('button')
    b.className = 'ggb-btn'
    b.textContent = `${icon} ${T.apps[code] || code}`
    b.dataset.app = code
    b.title = T.apps[code] || code
    b.setAttribute('aria-pressed', code === state.appCode ? 'true' : 'false')
    b.onclick = () => switchApp(code)
    nav.appendChild(b)
  }
}

function switchApp(code) {
  if (!state.ready || !state.api) return
  state.appCode = code
  try { state.api.switchCalculator(code) } catch (e) { status('switch mislukt: ' + e.message) }
  document.querySelectorAll('#ggb-apps .ggb-btn').forEach((b) =>
    b.setAttribute('aria-pressed', b.dataset.app === code ? 'true' : 'false'))
}

// ---------- GeoGebra laden ----------

function loadDeployGGB() {
  return new Promise((resolve, reject) => {
    if (window.GGBApplet) return resolve()
    const s = document.createElement('script')
    s.src = 'https://www.geogebra.org/apps/deployggb.js'
    s.async = true
    s.onload = () => resolve()
    s.onerror = () => reject(new Error('deployggb.js niet geladen'))
    document.head.appendChild(s)
    setTimeout(() => { if (!window.GGBApplet) reject(new Error('timeout')) }, 20000)
  })
}

async function boot() {
  $('#ggb-loading').hidden = false
  $('#ggb-offline').hidden = true
  try {
    await loadDeployGGB()
  } catch (_) {
    $('#ggb-loading').hidden = true
    $('#ggb-offline').hidden = false
    return
  }
  const params = {
    appName: 'suite',               // officiële Calculator Suite
    width: '100%', height: '100%',
    showMenuBar: true,
    showToolBar: true,
    showAlgebraInput: true,
    showToolBarHelp: false,
    enableFileFeatures: false,      // opslaan loopt via MarwanaOS
    enableUndoRedo: true,
    enableRightClick: true,
    enableLabelDrags: true,
    enableShiftDragZoom: true,
    scaling: 'true',
    appletOnLoad: (api) => onReady(api),
  }
  const applet = new GGBApplet(params, true)
  window.applet = applet
  applet.inject('ggb-element')
}

function onReady(api) {
  state.api = api
  state.ready = true
  $('#ggb-loading').hidden = true
  // dirty-tracking (best effort — listener bestaat sinds 3.2)
  try { api.registerUpdateListener(() => { state.dirty = true }) } catch (_) {}
  // sync-exports voor autosave/bij-sluiten
  window.__ggbSyncExport = () => { try { return api.getBase64() } catch (_) { return null } }
  window.__ggbSyncThumb = () => { try { return api.getThumbnailBase64() } catch (_) { return null } }
  // WP-04: diagnostische hook voor E2E/QA — evalCommand + objectlijst
  // via de échte API (zelfde privileges als de UI zelf; localhost-only
  // webview, geen externe callers).
  window.__ggbEvalCommand = (cmd) => {
    try { return api.evalCommand ? api.evalCommand(String(cmd)) : null }
    catch (e) { return 'ERR:' + (e && e.message || e) }
  }
  window.__ggbObjectNames = () => {
    try { return api.evalCommand('getAllObjectNames()') } catch (_) { return null }
  }
  buildAppSwitcher()
  switchApp(state.appCode)
  maybeRestoreAutosave()
  startAutosave()
}

// ---------- bestandshandling via host ----------

async function api(path, body) {
  const r = await fetch(path, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  return r.json().catch(() => ({ ok: false }))
}

function currentName() {
  return state.current?.name || `${t('untitled')} ${new Date().toLocaleDateString(LANG === 'nl' ? 'nl-NL' : 'en-GB')}`
}

function saveCurrent(nameOverride, { asNew = false } = {}) {
  return new Promise((resolve) => {
    if (!state.ready || !state.api) return resolve(false)
    const name = (nameOverride || currentName()).trim() || currentName()
    // prev_id: welke fileId er vóór deze save geladen was — de
    // whiteboard-notify gebruikt dit om Opslaan-als-koppelingen te
    // herleiden (WP-GEOGEBRA-02).
    const prevId = state.current?.id || null
    try {
      state.api.getBase64((b64) => {
        if (!b64) return resolve(false)
        const thumb = window.__ggbSyncThumb ? window.__ggbSyncThumb() : null
        api('/__ggb_save', {
          name, data_b64: b64, thumb_b64: thumb,
          id: asNew ? null : prevId, prev_id: prevId,
        }).then((res) => {
          if (res.ok) {
            state.current = { id: res.id, name: res.name || name }
            state.dirty = false
            status(`${t('save')}: ${state.current.name}`)
          } else {
            status('opslaan mislukt')
          }
          resolve(!!res.ok)
        }).catch(() => resolve(false))
      })
    } catch (e) {
      status('export mislukt: ' + e.message)
      resolve(false)
    }
  })
}

function saveAsDialog() {
  const ov = $('#ggb-saveas')
  const inp = $('#ggb-saveas-name')
  inp.value = (currentName() || '').replace(/\.ggb$/i, '')
  ov.hidden = false
  inp.focus(); inp.select()
  // Opslaan-als = NIEUW bestand (id:null); het origineel blijft
  // onaangeroerd — de whiteboard-link volgt via prev_id in de notify.
  const done = (v) => { ov.hidden = true; if (v) saveCurrent(v + '.ggb', { asNew: true }) }
  $('#ggb-saveas-ok').onclick = () => done(inp.value)
  $('#ggb-saveas-cancel').onclick = () => done(null)
  inp.onkeydown = (e) => { if (e.key === 'Enter') done(inp.value); if (e.key === 'Escape') done(null) }
}

async function openPanel() {
  const res = await api('/__ggb_files')
  const ul = $('#ggb-filelist')
  ul.innerHTML = ''
  const files = res.files || []
  $('#ggb-file-empty').hidden = files.length > 0
  for (const f of files) {
    const li = document.createElement('li')
    const d = f.mtime ? new Date(f.mtime * 1000).toLocaleString(LANG === 'nl' ? 'nl-NL' : 'en-GB') : ''
    li.innerHTML = `<div class="f-name"></div><div class="f-meta"></div>`
    li.querySelector('.f-name').textContent = f.name
    li.querySelector('.f-meta').textContent = `${d} · ${(f.size / 1024).toFixed(0)} KB`
    li.onclick = () => openFile(f.id)
    li.oncontextmenu = (e) => {
      e.preventDefault()
      if (confirm(t('deleted'))) api('/__ggb_delete', { id: f.id }).then(openPanel)
    }
    ul.appendChild(li)
  }
  $('#ggb-panel').hidden = false
}

async function openFile(id) {
  const res = await api('/__ggb_open', { id })
  if (!res.ok || !res.data_b64) { status('openen mislukt'); return false }
  return new Promise((resolve) => {
    try {
      state.api.setBase64(res.data_b64, () => {
        state.current = { id: res.id, name: res.name }
        state.dirty = false
        $('#ggb-panel').hidden = true
        status(`Geopend: ${res.name}`)
        resolve(true)
      })
    } catch (e) { status('openen mislukt: ' + e.message); resolve(false) }
  })
}

// WP-GEOGEBRA-02: hooks voor de whiteboard-host (evaluate_js).
// __ggbLoadFile(id) laadt een opgeslagen constructie;
// __ggbNewConstructie() start een schone constructie.
window.__ggbLoadFile = (id) => (state.api ? openFile(String(id)) : Promise.resolve(false))
window.__ggbNewConstructie = () => { if (state.api) newConstruction(); return true }

function newConstruction() {
  try {
    if (state.api.newConstruction) state.api.newConstruction()
    else if (state.api.reset) state.api.reset()
    state.current = null
    state.dirty = false
    $('#ggb-panel').hidden = true
    status('')
  } catch (e) { status('nieuw mislukt: ' + e.message) }
}

function importFile(file) {
  if (!file || !state.api) return
  const rd = new FileReader()
  rd.onload = () => {
    const b64 = String(rd.result).split(',')[1]
    if (!b64) return
    try {
      state.api.setBase64(b64, () => {
        state.current = { id: null, name: file.name }
        state.dirty = true
        status(`Geïmporteerd: ${file.name}`)
      })
    } catch (e) { status('import mislukt: ' + e.message) }
  }
  rd.readAsDataURL(file)
}

// ---------- autosave ----------

const AUTOSAVE_MS = 60000
function autosaveNow() {
  const b64 = window.__ggbSyncExport && window.__ggbSyncExport()
  if (!b64) return
  const thumb = window.__ggbSyncThumb ? window.__ggbSyncThumb() : null
  fetch('/__ggb_autosave', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ data_b64: b64, thumb_b64: thumb, name: currentName() }),
  }).catch(() => {})
}
function startAutosave() {
  setInterval(() => { if (state.dirty || !state.current) autosaveNow() }, AUTOSAVE_MS)
  window.addEventListener('beforeunload', autosaveNow)
}

async function maybeRestoreAutosave() {
  try {
    const res = await api('/__ggb_autosave_state')
    if (!res.ok || !res.exists) return
    const when = res.mtime ? new Date(res.mtime * 1000).toLocaleString(LANG === 'nl' ? 'nl-NL' : 'en-GB') : ''
    if (!confirm(`${t('restored')} (${when})?`)) return
    const full = await api('/__ggb_autosave_load')
    if (full.ok && full.data_b64) {
      state.api.setBase64(full.data_b64, () => {
        state.current = null
        state.dirty = true
      })
    }
  } catch (_) {}
}

// ---------- events ----------

$('#ggb-new').onclick = newConstruction
$('#ggb-open').onclick = () => {
  if (!state.ready) return
  if ($('#ggb-panel').hidden) openPanel()
  else $('#ggb-panel').hidden = true
}
$('#ggb-panel-close').onclick = () => { $('#ggb-panel').hidden = true }
$('#ggb-save').onclick = () => saveCurrent()
$('#ggb-saveas').onclick = saveAsDialog
$('#ggb-import').onclick = () => $('#ggb-file').click()
$('#ggb-file').onchange = (e) => { importFile(e.target.files[0]); e.target.value = '' }
$('#ggb-retry').onclick = boot

document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    e.shiftKey ? saveAsDialog() : saveCurrent()
  }
})

applyI18n()
buildAppSwitcher()
boot()

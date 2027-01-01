// WP-COLLAB-D — anonieme live-samenwerking in de publieke lesviewer.
//
// De share-link is de credential: POST /public/share/{token}/collab/session
// join't met een display-name (geen account). Iedereen — ook
// viewer-links — ziet presence-chips en cursors en received object-ops
// realtime; schrijven vereist link-permissie 'editor' (+ edit-mode).
//
// Protocol (backend services/collab_guest.py):
//   POST session   {name,state}            -> {session_id,permission,participants}
//   GET  state     -> {revision,state,participants}
//   GET  operations?after_seq=N            -> {ops[],revision,resync_required}
//   GET  participants                       -> {participants[]}
//   POST heartbeat {session_id,state,cursor}-> {ok}
//   POST ops       {session_id,ops,base_revision} -> {revision,accepted,rejected}
//   POST leave     ?session_id=            -> {left}
//
// Object-ops zijn record-granular: {page_id, object:{id,kind,record}}
// waarbij record het volledige Quickdraw-store-record is. Remote apply
// loopt via store.put/remove met source 'remote' (geen undo-echo);
// applyingRemote guard voorkomt dirty-marking.

const POLL_MS = 1000          // operations-poll
const PRESENCE_MS = 300       // participants-poll (cursor-vloei)
const CURSOR_MS = 120         // eigen cursor-push (~8Hz bij beweging)
const HEARTBEAT_MS = 4000     // sessie-keepalive + state
const FLUSH_MS = 350
const NAME_KEY = 'mw_collab_guest_name'

const clone = (v) => JSON.parse(JSON.stringify(v))
const KIND_SHAPE = 'wb.shape'
const KIND_ASSET = 'wb.asset'
const KIND_MATH = 'wb.math'

let _opSeq = 0
const opId = () =>
  'gop-' + Date.now().toString(36) + '-' + (++_opSeq).toString(36) +
  '-' + Math.random().toString(36).slice(2, 8)

function recordToObject(rec) {
  const record = clone(rec)
  return {
    id: String(rec.id),
    kind: rec.typeName === 'asset' ? KIND_ASSET : KIND_SHAPE,
    record,
    ...(Number.isFinite(rec.z) ? { z_index: rec.z } : {}),
  }
}

function objectToRecord(obj) {
  return obj && obj.kind !== KIND_MATH && obj?.record && obj.record.id
    ? obj.record : null
}

export class GuestCollab {
  /**
   * @param opts {
   *   apiGet(path)->Promise, apiSend(method,path,body)->Promise,
   *   token, board (HTMLElement), getEditor(), getPages(), getPageIdx(),
   *   canWrite() -> bool (editable && geen snapshot),
   *   setTitle(t), refreshChrome(), onStructureChanged(),
   *   onStatus(text)
   * }
   */
  constructor(opts) {
    this.o = opts
    this.base = `/public/share/${encodeURIComponent(opts.token)}/collab`
    this.sessionId = null
    this.permission = null
    this.connected = false
    this.lastSeq = 0
    this.revision = 0
    this._participants = new Map()
    this._overlay = new Map()   // pageId -> Map(objId -> record|null)
    this._sent = new Map()      // pageId -> Map(objId -> json)
    this._pending = []          // {pageId, diff}
    this._queue = []            // ops wachtend op POST
    this._timers = []
    this._cursor = null
    this._cursorSent = null   // json van laatst gepushte cursor
    this._selfKey = null
    this.applyingRemote = false
    this._destroyed = false
  }

  // ------------------------------------------------------------ lifecycle

  async probe() {
    try {
      const st = await this.o.apiGet(`${this.base}/state`)
      this.lastSeq = Number(st?.revision) || 0
      this.revision = this.lastSeq
      return true
    } catch {
      return false
    }
  }

  async start() {
    if (this._destroyed) return
    const name = await this._askName()
    if (!name) return
    const state = this.o.canWrite() ? 'editing' : 'viewing'
    let jr
    try {
      jr = await this.o.apiSend('POST', `${this.base}/session`,
                                { name, state })
    } catch (e) {
      this.o.onStatus?.('Live samenwerking niet beschikbaar')
      return
    }
    this.sessionId = jr.session_id
    this.permission = jr.permission || 'viewer'
    this._selfKey = this.sessionId
    this.connected = true
    for (const p of jr.participants || []) {
      const k = String(p.session_id || p.user_id || '')
      if (k) this._participants.set(k, p)
    }
    this._ensureOverlay()
    this._wireStore()
    this._wirePointer()
    // baseline voor de reeds-actieve pagina (overlay is nog leeg)
    this.afterPageActivated(this._activePageId())
    this._timers.push(setInterval(() => this._pollOps(), POLL_MS))
    this._timers.push(setInterval(() => this._pollPresence(), PRESENCE_MS))
    this._timers.push(setInterval(() => this._heartbeat(), HEARTBEAT_MS))
    this._timers.push(setInterval(() => this._pushCursor(), CURSOR_MS))
    this._timers.push(setInterval(() => this._renderCursors(), 300))
    this._timers.push(setInterval(() => this._flushQueue(), FLUSH_MS * 2))
    window.addEventListener('pagehide', this._onHide = () => {
      // beste effort — presence-TTL (45s) ruimt achterblijvers op
      this.leave().catch(() => {})
    })
    this._pollOps()
    this._pollPresence()
    this.o.onStatus?.(`Live samenwerking actief (${name})`)
    this.o.onConnected?.()
  }

  async leave() {
    this._teardown()
    if (!this.sessionId) return
    const sid = this.sessionId
    this.sessionId = null
    this.connected = false
    try {
      await this.o.apiSend('POST', `${this.base}/leave`,
                           { session_id: sid })
    } catch { /* beste effort */ }
  }

  destroy() { this._teardown() }

  _teardown() {
    this._destroyed = true
    for (const t of this._timers) clearInterval(t)
    this._timers = []
    if (this._onHide) {
      window.removeEventListener('pagehide', this._onHide)
      this._onHide = null
    }
    this._unsubStore?.()
    this._unsubStore = null
    this._overlayEl?.remove(); this._overlayEl = null
    this._chipsEl?.remove(); this._chipsEl = null
    this._badge?.remove(); this._badge = null
  }

  // ------------------------------------------------------------ naam-prompt

  _askName() {
    const saved = sessionStorage.getItem(NAME_KEY)
    if (saved) return Promise.resolve(saved)
    return new Promise((resolve) => {
      const board = this.o.board
      if (!board) return resolve(null)
      const wrap = document.createElement('div')
      wrap.style.cssText =
        'position:absolute;inset:0;z-index:90;display:flex;' +
        'align-items:center;justify-content:center;' +
        'background:rgba(2,6,23,.55);backdrop-filter:blur(3px)'
      const card = document.createElement('div')
      card.style.cssText =
        'background:#0f172a;color:#e2e8f0;border-radius:16px;' +
        'padding:22px 24px;width:300px;box-shadow:0 18px 60px rgba(0,0,0,.5);' +
        'font:14px/1.5 system-ui,sans-serif'
      card.innerHTML =
        '<div style="font-weight:700;font-size:16px;margin-bottom:4px">' +
        'Live samenwerken</div>' +
        '<div style="opacity:.7;font-size:12px;margin-bottom:12px">' +
        'Kies een weergavenaam — anderen zien die bij je cursor.</div>'
      const inp = document.createElement('input')
      inp.maxLength = 40
      inp.placeholder = 'Bijv. Mevr. Jansen'
      inp.style.cssText =
        'width:100%;box-sizing:border-box;background:rgba(255,255,255,.08);' +
        'border:1px solid rgba(255,255,255,.18);border-radius:10px;' +
        'color:#e2e8f0;padding:9px 12px;font:14px system-ui,sans-serif;' +
        'margin-bottom:12px'
      const row = document.createElement('div')
      row.style.cssText = 'display:flex;gap:8px;justify-content:flex-end'
      const ok = document.createElement('button')
      ok.textContent = 'Deelnemen'
      ok.style.cssText = btn(true)
      const cancel = document.createElement('button')
      cancel.textContent = 'Zonder naam'
      cancel.style.cssText = btn(false)
      cancel.title = 'Deelnemen als "Bezoeker" — alleen meekijken'
      const done = (v) => {
        wrap.remove()
        // 'Zonder naam'/lege invoer → anonieme presence als Bezoeker;
        // alleen null (zelden, bij ontbrekend board) breekt af.
        resolve(v || 'Bezoeker')
      }
      ok.onclick = () => {
        const v = inp.value.trim()
        if (v) { sessionStorage.setItem(NAME_KEY, v); done(v) }
        else done(null) //lege invoer → ook Bezoeker
      }
      inp.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') ok.onclick()
        if (e.key === 'Escape') done(null)
      })
      cancel.onclick = () => done(null)
      row.append(ok, cancel)
      card.append(inp, row)
      wrap.appendChild(card)
      board.appendChild(wrap)
      inp.focus()
    })
  }

  // ------------------------------------------------------------ store → ops

  _wireStore() {
    const ed = this.o.getEditor()
    if (!ed?.store) return
    this._unsubStore = ed.store.listen((diff, source) => {
      if (source !== 'user' || this.applyingRemote) return
      if (!this._canWrite()) return
      const pageId = this._activePageId()
      if (!pageId) return
      this._pending.push({ pageId, diff })
    }, { source: 'user' })
  }

  _canWrite() {
    return this.connected && this.permission === 'editor' &&
      this.o.canWrite()
  }

  _activePageId() {
    const pages = this.o.getPages()
    const i = this.o.getPageIdx()
    return pages?.[i]?.cpage?.id || null
  }

  _pageSent(pageId) {
    let m = this._sent.get(pageId)
    if (!m) { m = new Map(); this._sent.set(pageId, m) }
    return m
  }

  // Baseline: geslaagde records van de ACTIVE pagina — latere
  // user-diffs worden daartegen afgezet. Moet náÉN remote-replay.
  _baselineActive() {
    const ed = this.o.getEditor()
    const pageId = this._activePageId()
    if (!ed?.store || !pageId) return
    const m = this._pageSent(pageId)
    m.clear()
    for (const rec of ed.store.all()) {
      if (rec && rec.id) m.set(String(rec.id), JSON.stringify(rec))
    }
  }

  _flushQueue() {
    // eerst diffs → ops
    if (this._pending.length) {
      const ed = this.o.getEditor()
      const batches = new Map() // pageId -> [diffs]
      for (const p of this._pending.splice(0)) {
        if (!batches.has(p.pageId)) batches.set(p.pageId, [])
        batches.get(p.pageId).push(p.diff)
      }
      for (const [pageId, diffs] of batches) {
        this._emitPageDiffs(pageId, diffs)
      }
    }
    if (!this._queue.length || !this._canWrite()) return
    const ops = this._queue.splice(0, 50)
    this._postOps(ops)
  }

  _emitPageDiffs(pageId, diffs) {
    const ed = this.o.getEditor()
    // Alleen de aktive pagina heeft een live store; andere pageId's
    // kunnen hier niet voorkomen (listener vuurt alleen voor live store)
    // — de pageId is die van het moment van de mutatie.
    void ed
    const sent = this._pageSent(pageId)
    const cur = new Map()
    // 'added'/'updated'/'removed' samengevoegd per diff
    for (const d of diffs) {
      for (const rec of Object.values(d.added || {})) {
        cur.set(String(rec.id), rec)
      }
      for (const [, [, to]] of Object.entries(d.updated || {})) {
        cur.set(String(to.id), to)
      }
      for (const id of Object.keys(d.removed || {})) {
        cur.set(String(id), null)
      }
    }
    // removed-id's die later opnieuw added zijn: cur bevat dan rec
    for (const [id, rec] of cur) {
      const j = rec ? JSON.stringify(rec) : null
      if (j === null) {
        if (sent.has(id)) {
          sent.delete(id)
          this._enqueue({
            type: 'wb.object.delete',
            payload: { page_id: pageId, object_id: id },
          })
        }
        continue
      }
      if (sent.get(id) === j) continue
      sent.set(id, j)
      this._enqueue({
        type: 'wb.object.upsert',
        payload: { page_id: pageId, object: recordToObject(rec) },
      })
    }
  }

  _enqueue(op) {
    this._queue.push({
      client_op_id: opId(), type: op.type, payload: op.payload,
    })
  }

  async _postOps(ops) {
    try {
      const out = await this.o.apiSend('POST', `${this.base}/ops`, {
        session_id: this.sessionId, ops,
        base_revision: this.revision || null,
      })
      if (Number.isFinite(out?.revision)) this.revision = out.revision
      if (out?.snapshot) this.o.onStatus?.('Document bijgewerkt')
    } catch (e) {
      // network of 409: ops terug in de queue voor retry; 409
      // resync handled via _pollOps resync_required
      if (e?.status === 409) { /* poll-loopt resync */ }
      else this._queue.unshift(...ops)
    }
  }

  // ------------------------------------------------------------ page hooks
  // viewer.js roept deze aan bij paginawissels.

  beforePageSwitch() {
    this._flushQueue()
  }

  afterPageActivated(pageId) {
    if (!this.connected || !pageId) return
    const ov = this._overlay.get(pageId)
    const ed = this.o.getEditor()
    if (!ed?.store) return
    this.applyingRemote = true
    try {
      if (ov && ov.size) {
        const t0 = Date.now()
        for (const [id, rec] of ov) {
          if (rec) ed.store.put(rec, 'remote')
          else ed.store.remove([id], 'remote')
        }
        void t0
      }
    } finally {
      this.applyingRemote = false
    }
    this._baselineActive()
  }

  // ------------------------------------------------------------ poll: ops

  async _pollOps() {
    if (!this.connected) return
    let out
    try {
      out = await this.o.apiGet(
        `${this.base}/operations?after_seq=${this.lastSeq}`)
    } catch { return }
    if (out?.resync_required) { this._resync(); return }
    const ops = Array.isArray(out?.ops) ? out.ops : []
    for (const op of ops) {
      this.lastSeq = Math.max(this.lastSeq, Number(op.seq) || 0)
      this._applyOp(op)
    }
    if (Number.isFinite(out?.revision)) this.revision = out.revision
  }

  async _resync() {
    // Te ver achter: volledige herlading is de eerlijke weg.
    // Bij dirty-state waarschuwen — opslaan doomed Anders toch
    // conflicting te overschrijven.
    try {
      const st = await this.o.apiGet(`${this.base}/state`)
      this.lastSeq = Number(st?.revision) || this.lastSeq
    } catch { /* fall through */ }
    this.o.onStatus?.('Document is elders bijgewerkt — pagina herladen…')
    setTimeout(() => location.reload(), 1200)
  }

  _applyOp(op) {
    const p = op.payload || {}
    const t = op.op_type
    if (t === 'wb.object.upsert') {
      const pageId = String(p.page_id || '')
      const rec = objectToRecord(p.object)
      if (!pageId || !rec) {
        if (p.object?.kind === KIND_MATH) {
          // math-objecten syncen (nog) niet in de viewer — gelogd.
          console.info('[collab] math-op overgeslagen', op.seq)
        }
        return
      }
      this._noteRemote(pageId, String(rec.id), clone(rec))
      if (pageId === this._activePageId()) {
        const ed = this.o.getEditor()
        if (ed?.store) {
          this.applyingRemote = true
          try { ed.store.put(clone(rec), 'remote') }
          finally { this.applyingRemote = false }
        }
      }
      return
    }
    if (t === 'wb.object.delete') {
      const pageId = String(p.page_id || '')
      const id = String(p.object_id || '')
      if (!pageId || !id) return
      this._noteRemote(pageId, id, null)
      if (pageId === this._activePageId()) {
        const ed = this.o.getEditor()
        if (ed?.store) {
          this.applyingRemote = true
          try { ed.store.remove([id], 'remote') }
          finally { this.applyingRemote = false }
        }
      }
      return
    }
    if (t === 'wb.page.upsert') {
      this._applyPageUpsert(p.page || {})
      return
    }
    if (t === 'wb.page.delete') {
      this._applyPageDelete(String(p.page_id || ''))
      return
    }
    if (t === 'wb.page.move') {
      this._applyPageMove(String(p.page_id || ''), p.to_index)
      return
    }
    if (t === 'wb.doc.update') {
      if (typeof p.title === 'string') this.o.setTitle?.(p.title)
    }
  }

  _noteRemote(pageId, id, rec) {
    let m = this._overlay.get(pageId)
    if (!m) { m = new Map(); this._overlay.set(pageId, m) }
    m.set(id, rec)
    // sent-baseline bijwerken zodat eigen echo niet terug-post
    if (pageId === this._activePageId()) {
      const sent = this._pageSent(pageId)
      if (rec) sent.set(id, JSON.stringify(rec))
      else sent.delete(id)
    }
  }

  _findPage(pageId) {
    return (this.o.getPages() || []).find(
      (pg) => pg?.cpage?.id === pageId) || null
  }

  _applyPageUpsert(page) {
    const pid = String(page.id || '')
    if (!pid) return
    const pg = this._findPage(pid)
    if (!pg) {
      // Nieuwe pagina remote — structurele wijziging; herladen is
      // de eerlijke route (zeldzaam: viewer kan zelf geen pagina's
      // toevoegen).
      this.o.onStatus?.('Documentstructuur gewijzigd — herladen…')
      setTimeout(() => location.reload(), 1000)
      return
    }
    if (typeof page.name === 'string') pg.name = page.name.slice(0, 120)
    if (page.background && typeof page.background === 'object') {
      pg.rt.background = clone(page.background)
      pg.cpage.background = clone(page.background)
    }
    if (page.format && typeof page.format === 'object') {
      pg.rt.format = clone(page.format)
      pg.cpage.format = clone(page.format)
    }
    if (page.extensions && typeof page.extensions === 'object') {
      pg.rt.extensions = clone(page.extensions)
      pg.cpage.extensions = clone(page.extensions)
    }
    const pages = this.o.getPages()
    const activePg = pages?.[this.o.getPageIdx()] || null
    if (pid === this._activePageId()) {
      // chrome (thema/achtergrond/math/animaties) opnieuw opbouwen;
      // applyPage(pageIdx) herlaadt de store uit _liveSnap — inclusief
      // zojuist remotetoegepaste records.
      this.o.refreshChrome?.()
    } else {
      this.o.onStructureChanged?.(activePg)
    }
  }

  _applyPageDelete(pid) {
    const pages = this.o.getPages()
    const idx = pages.findIndex((pg) => pg?.cpage?.id === pid)
    if (idx < 0) return
    const activePg = pages[this.o.getPageIdx()] || null
    this._overlay.delete(pid)
    this._sent.delete(pid)
    pages.splice(idx, 1)
    this.o.onStructureChanged?.(activePg)
    this.o.refreshChrome?.()
  }

  _applyPageMove(pid, toIndex) {
    const pages = this.o.getPages()
    const from = pages.findIndex((pg) => pg?.cpage?.id === pid)
    if (from < 0 || !Number.isFinite(toIndex)) return
    const activePg = pages[this.o.getPageIdx()] || null
    const [pg] = pages.splice(from, 1)
    pages.splice(Math.max(0, Math.min(toIndex, pages.length)), 0, pg)
    // pageIdx is posities — onStructureChanged corrigeert 'm naar de
    // index van de nog-actieve pagina
    this.o.onStructureChanged?.(activePg)
    this.o.refreshChrome?.()
  }

  // ------------------------------------------------------------ presence

  async _pollPresence() {
    if (!this.connected) return
    let out
    try {
      out = await this.o.apiGet(`${this.base}/participants`)
    } catch { return }
    const list = out?.participants || []
    this._participants.clear()
    for (const pt of list) {
      const k = String(pt.session_id || pt.user_id || '')
      if (k) this._participants.set(k, pt)
    }
    this._renderPresence()
    this._renderBadge()
  }

  async _heartbeat() {
    if (!this.connected || !this.sessionId) return
    const cur = this._cursor
    const state = this._canWrite() ? 'editing' : 'viewing'
    try {
      await this.o.apiSend('POST', `${this.base}/heartbeat`, {
        session_id: this.sessionId, state,
        cursor: cur ? { page: cur.page, x: cur.x, y: cur.y } : null,
      })
      this._cursorSent = cur
        ? JSON.stringify({ page: cur.page, x: cur.x, y: cur.y }) : null
    } catch { /* volgende heartbeat */ }
  }

  // Cursor-vloei: ~8Hz zolang de muis beweegt. De backend-heartbeat
  // heart alleen cursor bij (state=null) — zelfde endpoint, eigen
  // rate-bucket per sessie.
  async _pushCursor() {
    if (!this.connected || !this.sessionId) return
    const c = this._cursor
    const j = c ? JSON.stringify({ page: c.page, x: c.x, y: c.y }) : null
    if (j === this._cursorSent) return
    try {
      await this.o.apiSend('POST', `${this.base}/heartbeat`, {
        session_id: this.sessionId, state: null,
        cursor: c ? { page: c.page, x: c.x, y: c.y } : null,
      })
      this._cursorSent = j
    } catch { /* volgende tick */ }
  }

  _wirePointer() {
    const board = this.o.board
    const ed = this.o.getEditor()
    if (!board || !ed || board._collabGuestBound) return
    board._collabGuestBound = true
    board.addEventListener('pointermove', (e) => {
      const pageId = this._activePageId()
      if (!pageId) return
      const r = board.getBoundingClientRect()
      try {
        const p = ed.screenToPage(e.clientX - r.left, e.clientY - r.top)
        this._cursor = { page: pageId, x: p.x, y: p.y }
      } catch { /* negeren */ }
    }, { passive: true })
    board.addEventListener('pointerleave', () => { this._cursor = null })
  }

  // ------------------------------------------------------------ overlay UI

  _ensureOverlay() {
    const board = this.o.board
    if (!board) return
    if (!this._overlayEl) {
      this._overlayEl = document.createElement('div')
      this._overlayEl.id = 'collab-guest-overlay'
      this._overlayEl.style.cssText =
        'position:absolute;inset:0;pointer-events:none;z-index:55;' +
        'overflow:hidden'
      board.appendChild(this._overlayEl)
    }
    if (!this._chipsEl) {
      this._chipsEl = document.createElement('div')
      this._chipsEl.id = 'collab-guest-chips'
      this._chipsEl.style.cssText =
        'position:absolute;top:10px;right:12px;display:flex;gap:6px;' +
        'flex-wrap:wrap;justify-content:flex-end;z-index:65;' +
        'pointer-events:none'
      board.appendChild(this._chipsEl)
    }
    if (!this._badge) {
      this._badge = document.createElement('div')
      this._badge.id = 'collab-guest-badge'
      this._badge.style.cssText =
        'position:absolute;top:10px;left:12px;z-index:65;' +
        'display:inline-flex;align-items:center;gap:7px;' +
        'padding:4px 12px;border-radius:999px;' +
        'background:rgba(15,23,42,.72);color:#e2e8f0;' +
        'font:600 12px/1.3 system-ui,sans-serif;' +
        'backdrop-filter:blur(4px);pointer-events:auto;cursor:pointer'
      const dot = document.createElement('span')
      dot.style.cssText =
        'width:8px;height:8px;border-radius:50%;background:#34d399'
      this._badge.appendChild(dot)
      this._badge.appendChild(document.createTextNode('Live'))
      this._badge.title = 'Live samenwerking — klik om te verlaten'
      this._badge.onclick = () => this.leave()
      board.appendChild(this._badge)
    }
  }

  _renderBadge() {
    if (!this._badge) return
    const n = this._participants.size
    this._badge.childNodes[1]?.remove()
    this._badge.appendChild(
      document.createTextNode(`Live · ${Math.max(1, n)}`))
  }

  _renderPresence() {
    const el = this._chipsEl
    if (!el) return
    el.textContent = ''
    for (const [k, pt] of this._participants) {
      const name = String(
        pt.name || pt.display_name || 'Deelnemer').slice(0, 24)
      const color = pt.color || '#64748b'
      const chip = document.createElement('div')
      chip.style.cssText =
        'display:inline-flex;align-items:center;gap:6px;padding:3px 10px;' +
        'border-radius:999px;background:rgba(15,23,42,.72);color:#e2e8f0;' +
        'font:600 12px/1.2 system-ui,sans-serif;backdrop-filter:blur(4px)'
      const dot = document.createElement('span')
      dot.style.cssText =
        `width:8px;height:8px;border-radius:50%;background:${color};flex:none`
      const lbl = document.createElement('span')
      lbl.textContent = name
      chip.append(dot, lbl)
      el.appendChild(chip)
    }
  }

  _renderCursors() {
    const ov = this._overlayEl
    const ed = this.o.getEditor()
    const board = this.o.board
    if (!ov || !ed || !board) return
    const activeId = this._activePageId()
    const wanted = new Set()
    for (const [k, pt] of this._participants) {
      if (k === this._selfKey) continue
      const cur = pt.cursor
      if (!cur || cur.page !== activeId) continue
      wanted.add(k)
      let tag = ov.querySelector(`[data-collab-user="${CSS.escape(k)}"]`)
      if (!tag) {
        tag = document.createElement('div')
        tag.dataset.collabUser = k
        tag.style.cssText =
          'position:absolute;left:0;top:0;transform:translate(-2px,-2px);' +
          'pointer-events:none;will-change:transform'
        const pointer = document.createElement('div')
        pointer.style.cssText =
          'width:0;height:0;border-left:10px solid transparent;' +
          'border-right:10px solid transparent;border-bottom:16px solid #64748b;' +
          'filter:drop-shadow(0 1px 2px rgba(0,0,0,.4))'
        const name = document.createElement('div')
        name.style.cssText =
          'margin-left:10px;margin-top:-2px;padding:1px 8px;' +
          'border-radius:999px;background:#64748b;color:#fff;' +
          'font:600 11px/1.4 system-ui,sans-serif;white-space:nowrap'
        tag.append(pointer, name)
        ov.appendChild(tag)
      }
      const color = pt.color || cur.color || '#64748b'
      const pointer = tag.firstElementChild
      if (pointer) pointer.style.borderBottomColor = color
      const nameEl = tag.lastElementChild
      if (nameEl) {
        nameEl.textContent = String(
          pt.name || pt.display_name || 'Deelnemer').slice(0, 20)
        nameEl.style.background = color
      }
      try {
        const sp = ed.pageToScreen(cur.x, cur.y)
        tag.style.transform = `translate(${sp.x}px,${sp.y}px)`
      } catch { /* negeren */ }
    }
    for (const tag of [...ov.querySelectorAll('[data-collab-user]')]) {
      if (!wanted.has(tag.dataset.collabUser)) tag.remove()
    }
  }

}

function btn(primary) {
  return 'border:0;border-radius:9px;padding:8px 14px;cursor:pointer;' +
    'font:600 13px system-ui,sans-serif;' +
    (primary ? 'background:#4f7cff;color:#fff'
             : 'background:rgba(255,255,255,.1);color:#e2e8f0')
}

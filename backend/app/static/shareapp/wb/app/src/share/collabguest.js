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

const POLL_MS = 450          // operations-poll (idle)
const POLL_BUSY_MS = 150     // operations-poll bij lopende sync
const PRESENCE_MS = 250       // participants-poll (cursor-vloei)
const CURSOR_MS = 80          // eigen cursor-push (~12.5Hz bij beweging)
const HEARTBEAT_MS = 4000     // sessie-keepalive + state
const FLUSH_MS = 90
const EDGE_MARGIN = 30        // edge-bubble afstand tot schermrand
const CURSOR_LERP = 0.36     // frame-lerp voor vloeiende remote cursors
const OPS_POSTS_PER_MIN = 115 // client-side budget < server 120/min
const OPS_POST_WINDOW_MS = 60000
const OPS_POST_COOLDOWN_MS = 8000
const OPS_NET_COOLDOWN_MS = 2500  // backoff bij network/server-fouten
const SSE_IDLE_MS = 1500        // tragere safety-polls als SSE loopt
const SSE_PRESENCE_MS = 2000
const SENT_CANON_MAX = 12     // echo-herkenning: hoe ver terugkijken
const NAME_KEY = 'mw_collab_guest_name'
const BATCH_MAX_OPS = 50      // backend MAX_OPS_PER_BATCH
// Ruim onder de server-MAX_BATCH_BYTES (1.5MB): client telt UTF-16
// code-units, server telt UTF-8 bytes — emoji/cjk kunnen ~4x tellen.
const BATCH_MAX_BYTES = 1_200_000

// UTF-8 byte-lengte van een string (encodeURIComponent-truc —
// TextEncoder is niet overal beschikbaar).
const utf8len = (s) => {
  try { return unescape(encodeURIComponent(s)).length }
  catch { return s.length }
}

const clone = (v) => JSON.parse(JSON.stringify(v))

// Laser-trail voor cursor-payloads: max ~48 punten, decimated als de
// stroke langer is, afgerond op 0.1 — houdt de cursor onder de
// 2KB payload-grens. Format [[x,y],..] (compact).
const LASER_MAX_PTS = 48
function packLaserTrail(points) {
  const pts = (points || []).filter(
    (p) => Number.isFinite(p?.x) && Number.isFinite(p?.y))
  if (pts.length < 2) return null
  const step = Math.max(1, Math.ceil(pts.length / LASER_MAX_PTS))
  const out = []
  for (let i = 0; i < pts.length; i += step) {
    out.push([Math.round(pts[i].x * 10) / 10,
              Math.round(pts[i].y * 10) / 10])
  }
  const last = pts[pts.length - 1]
  const tail = [Math.round(last.x * 10) / 10,
                Math.round(last.y * 10) / 10]
  if (out.length && (out[out.length - 1][0] !== tail[0] ||
                     out[out.length - 1][1] !== tail[1])) out.push(tail)
  return out.length >= 2 ? out : null
}

// Canonieke JSON: gesorteerde keys — immun voor JSONB-key-volgorde op
// de server. Gebruikt voor sent-baselines én echo-detectie.
function canon(v) {
  if (v === null || typeof v !== 'object') return JSON.stringify(v)
  if (Array.isArray(v)) {
    return '[' + v.map((x) => canon(x)).join(',') + ']'
  }
  const keys = Object.keys(v).filter((k) => v[k] !== undefined).sort()
  return '{' + keys.map((k) => JSON.stringify(k) + ':' + canon(v[k]))
    .join(',') + '}'
}
const eqRec = (a, b) => !!a && !!b && canon(a) === canon(b)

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

// Server limiet ops op ~300KB; grote asset/src-records degraderen
// naar ref-only (zelfde strategie als de app-side OBJECT_WARN_BYTES).
// `sent`-bookkeeping moet de canon van de *verzonden* vorm bijhouden —
// de echo is de slanke record, niet de lokale volle.
const SEND_WARN_BYTES = 200_000
function sendFormObject(rec) {
  const obj = recordToObject(rec)
  if (JSON.stringify(obj).length > SEND_WARN_BYTES &&
      typeof obj.record?.src === 'string') {
    obj.record = { ...obj.record,
                   src: String(obj.record.src).slice(0, 64) + '…[truncated]' }
    obj._truncated = true
  }
  return obj
}
const sendFormRecord = (rec) => sendFormObject(rec).record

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
    this._sent = new Map()      // pageId -> Map(objId -> canon-json)
    this._sentCanons = new Map()// pageId -> Map(objId -> Set<canon>)
    this._stage = new Map()     // pageId -> Map(objId -> record|null)
    this._opsPosts = []         // timestamps van recente ops-POSTs
    this._opsCooldownUntil = 0
    this._posting = false       // serialiseer ops-POSTs (volgorde!)
    this._opsTimer = null       // adaptieve ops-poll timeout
    this._pending = []          // {pageId, diff}
    this._queue = []            // ops wachtend op POST
    this._timers = []
    this._cursor = null
    this._laserTrail = null      // [[x,y],..] terwijl laser actief
    this._laserGhosts = new Map() // key -> {tr, at} naslag-fade
    this._laserSyncAt = 0
    this._cursorSent = null   // json van laatst gepushte cursor-delta
    this._cursorPageSent = null // pagezat al in de gesendelta
    this._cursorClearedSent = false
    this._selfKey = null
    this._sseLive = false     // events-stream actief → polls vertragen
    this._sseReader = null
    this._opsWanted = false   // SSE hinted dat er ops zijn
    this._opsPolling = false
    this._presenceTimer = null
    this._curAnim = new Map() // key -> {x,y,tx,ty,pg}screen-animatie
    this._rafId = null
    this._presenceSig = null
    this._mathDirty = new Set() // pageId's met remote math-wijziging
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
    // De server kan de naam gesuffixed hebben ("Joris 2") — dat is
    // de naam waaronder wefeitelijk in de sessie staan.
    const assigned = jr.name || name
    this._sentCanons = new Map()   // echo-set opnieuw opbouwen per sessie
    this.connected = true
    // presence keyed op user_id (consistent met de app-kant:
    // zelfde user met 2 tabs = één chip, laatste heartbeat wint)
    this._selfKey = null
    for (const p of jr.participants || []) {
      const k = String(p.user_id || p.session_id || '')
      if (!k) continue
      this._participants.set(k, p)
      if (String(p.session_id) === String(this.sessionId)) {
        this._selfKey = k
      }
    }
    if (!this._selfKey) this._selfKey = this.sessionId
    this._ensureOverlay()
    this._wireStore()
    this._wirePointer()
    // baseline voor de reeds-actieve pagina (overlay is nog leeg)
    this.afterPageActivated(this._activePageId())
    this._schedulePresence()
    this._startOpsPoll()
    this._startEvents()
    this._timers.push(setInterval(() => this._heartbeat(), HEARTBEAT_MS))
    this._timers.push(setInterval(() => this._pushCursor(), CURSOR_MS))
    this._startCursorLoop()
    this._timers.push(setInterval(() => this._flushQueue(), FLUSH_MS))
    window.addEventListener('pagehide', this._onHide = () => {
      // beste effort — presence-TTL (45s) ruimt achterblijvers op
      this.leave().catch(() => {})
    })
    this._pollOps().catch(() => {})
    this._pollPresence()
    this.o.onStatus?.(
      assigned !== name
        ? `Live samenwerking actief — je staat erin als "${assigned}" ` +
          '(die naam was al in gebruik)'
        : `Live samenwerking actief (${assigned})`)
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
    if (this._rafId != null) {
      cancelAnimationFrame(this._rafId)
      this._rafId = null
    }
    this._curAnim.clear()
    if (this._opsTimer != null) {
      clearTimeout(this._opsTimer)
      this._opsTimer = null
    }
    for (const t of this._timers) clearInterval(t)
    this._timers = []
    if (this._onHide) {
      window.removeEventListener('pagehide', this._onHide)
      this._onHide = null
    }
    this._unsubStore?.()
    this._unsubStore = null
    if (this._presenceTimer != null) {
      clearTimeout(this._presenceTimer)
      this._presenceTimer = null
    }
    this._sseLive = false
    try { this._sseReader?.cancel() } catch { /* negeren */ }
    this._sseReader = null
    this._overlayEl?.remove(); this._overlayEl = null
    this._chipsEl?.remove(); this._chipsEl = null
    this._badge?.remove(); this._badge = null
    this._presenceSig = null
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
        'color:#e2e8f0;padding:9px 12px;font:16px system-ui,sans-serif;' +
        /* 16px voorkomt dat iOS Safari de hele pagina auto-inzoomt
           bij focus — dat zou de canvas-coördinaten breken */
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
      // canon van de *send-vorm* — groot-asset records gaan slank de
      // wire op, en de baseline moet exact daarmee matchen
      if (rec && rec.id) m.set(String(rec.id), canon(sendFormRecord(rec)))
    }
  }

  // Echo-herkenning: welke canon-reeksen hebben WE recent voor dit
  // object gepost? Een terugkerende op met zo'n canon is per
  // definitie onze eigen echo — die mag de live (eventueel reeds
  // nieuwere) store-state nooit overschrijven.
  _sentCanonAdd(pageId, id, j) {
    let pm = this._sentCanons.get(pageId)
    if (!pm) { pm = new Map(); this._sentCanons.set(pageId, pm) }
    let set = pm.get(id)
    if (!set) { set = new Set(); pm.set(id, set) }
    set.add(j)
    while (set.size > SENT_CANON_MAX) {
      set.delete(set.values().next().value)
    }
  }

  _isSelfEcho(pageId, id, rec) {
    const set = this._sentCanons.get(pageId)?.get(id)
    return !!set && set.has(canon(rec))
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
    if (!this._queue.length || !this._canWrite() || this._posting) return
    // Server-budget: 120 ops-POSTs/min per sessie. Sneller flushen
    // dan ~1.7/s levert 429's op bij continu drewen — budget handmatig
    // bewaken en bij 429 even afkoelen.
    const now = Date.now()
    if (now < this._opsCooldownUntil) return
    this._opsPosts = this._opsPosts.filter((t) => now - t < OPS_POST_WINDOW_MS)
    if (this._opsPosts.length >= OPS_POSTS_PER_MIN) return
    // Byte-budget: ops worden tot ~1.2MB per POST gebundeld —
    // daarboven geeft de server 413 batch_too_large voor de HELE
    // batch (en zou onze retry-loop oneindiglopen).
    const ops = []
    let bytes = 0
    while (ops.length < BATCH_MAX_OPS && this._queue.length) {
      const op = this._queue[0]
      if (ops.length && bytes + op._bytes > BATCH_MAX_BYTES) break
      ops.push(this._queue.shift())
      bytes += op._bytes
    }
    if (!ops.length) return
    this._opsPosts.push(now)
    this._posting = true
    this._postOps(ops).finally(() => { this._posting = false })
  }

  _emitPageDiffs(pageId, diffs) {
    // Pagina intussen remote-verwijderd → de diffs zijn stale;
    // ops dafür posten zou alleen maar page_not_found-rejects
    // opleveren (en _sent opnieuw vullen voor een dode pagina).
    if (!this._findPage(pageId)) return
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
      if (!rec) {
        if (sent.has(id)) {
          sent.delete(id)
          // sentCanons bewust NIET wissen: een upsert-echo van vóór de
          // delete (lagere seq, aparte poll) moet nog steeds herkend
          // worden — id's worden nooit hergebruikt.
          this._enqueue({
            type: 'wb.object.delete',
            payload: { page_id: pageId, object_id: id },
          })
        }
        continue
      }
      const obj = sendFormObject(rec)
      const j = canon(obj.record)
      if (sent.get(id) === j) continue
      sent.set(id, j)
      this._sentCanonAdd(pageId, id, j)
      this._enqueue({
        type: 'wb.object.upsert',
        payload: { page_id: pageId, object: obj },
      })
    }
  }

  // Object-sleutel voor queue-coalescing: hetzelfde object dat
  // herhaaldelijk upsert/verwijderd wordt vóór de volgende flush
  // (freehand-strokes updaten per pointermove, elke upsert draagt
  // dan álle punten → kwadratische bandwidth). Alleen de nieuwste
  // staatÓÓK nog in de queue.
  _objKey(op) {
    const p = op.payload || {}
    if (op.type === 'wb.object.upsert') {
      const oid = p.object?.record?.id ?? p.object?.id
      if (oid == null) return null
      return { kind: 'up', page: String(p.page_id), id: String(oid) }
    }
    if (op.type === 'wb.object.delete') {
      if (p.object_id == null) return null
      return { kind: 'del', page: String(p.page_id), id: String(p.object_id) }
    }
    return null
  }
  _sameObj(q, k) {
    return q && (q.type === 'wb.object.upsert' || q.type === 'wb.object.delete') &&
      String(q.payload?.page_id) === k.page &&
      String(q.type === 'wb.object.upsert'
        ? (q.payload?.object?.record?.id ?? q.payload?.object?.id)
        : q.payload?.object_id) === k.id
  }

  _enqueue(op) {
    const k = this._objKey(op)
    if (k) {
      // upsert-of-delete van hetzelfde object die al in de queue
      // staat is per definitie verouderd — de nieuwe op wint
      // (upsert-na-delete = object bestaat; delete-na-upsert = weg).
      this._queue = this._queue.filter((q) => !this._sameObj(q, k))
    }
    const wire = {
      client_op_id: opId(), type: op.type, payload: op.payload,
    }
    const bytes = utf8len(JSON.stringify(wire))
    // Een op groter dan de batch-budget kan de server NOOIT
    // accepteren (batch_too_large = hele POST rejected) — better
    // hier droppen dan de queue ermee te verstoppen.
    if (bytes > BATCH_MAX_BYTES) {
      console.warn('[collab] op too large, dropped', op.type)
      return
    }
    wire._bytes = bytes
    this._queue.push(wire)
  }

  async _postOps(ops) {
    try {
      // _bytes is client-bookkeeping — niet naar de server sturen
      const clean = ops.map(({ _bytes, ...o }) => o)
      const out = await this.o.apiSend('POST', `${this.base}/ops`, {
        session_id: this.sessionId, ops: clean,
        base_revision: this.revision || null,
      })
      if (Number.isFinite(out?.revision)) this.revision = out.revision
      if (out?.snapshot) this.o.onStatus?.('Document bijgewerkt')
    } catch (e) {
      // network of 409: ops terug in de queue voor retry; 409
      // resync handled via _pollOps resync_required
      if (e?.status === 429) {
        // server-rate-limit — ops terug, even afkoelen i.p.v. de
        // queue elke 600ms opnieuw tegen het limiet te duwen
        this._opsCooldownUntil = Date.now() + OPS_POST_COOLDOWN_MS
        this._queue.unshift(...ops)
      } else if (e?.status === 409) { /* poll-loopt resync */ }
      else {
        // network/server-fout: ops terug én afkoelen — anders
        // hameren we elke 450ms een dode server én groeit de
        // queue ongeremd door bij een lange outage
        this._opsCooldownUntil = Date.now() + OPS_NET_COOLDOWN_MS
        this._queue.unshift(...ops)
      }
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
        // één transactie → één diff/render voor de hele replay;
        // identieke records (al in de verse snapshot) overslaan
        ed.store.transact(() => {
          for (const [id, rec] of ov) {
            if (rec) {
              const cur = ed.store.get(id)
              if (!eqRec(cur, rec)) ed.store.put(rec, 'remote')
            } else {
              ed.store.remove([id], 'remote')
            }
          }
        }, 'remote')
      }
    } finally {
      this.applyingRemote = false
    }
    this._baselineActive()
  }

  // ------------------------------------------------------------ poll: ops

  // Adaptieve poll: idle → POLL_MS, bij binnenstromende ops →
  // POLL_BUSY_MS. Dragende sessies krijgen dus een merkbaar
  // snellere stroke-flow zonder extra serverload in stille tijd.
  _startOpsPoll() {
    const tick = async () => {
      this._opsTimer = null
      if (this._destroyed || !this.connected) return
      let n = 0
      try { n = await this._pollOps() } catch { /* negeren */ }
      // SSE live → events triggeren _pollOps direct; de timer is
      // nog maar safety-net en mag dan traag.
      this._opsTimer = setTimeout(
        tick, n ? POLL_BUSY_MS
          : (this._sseLive ? SSE_IDLE_MS : POLL_MS))
    }
    this._opsTimer = setTimeout(tick, POLL_MS)
  }

  async _pollOps() {
    if (!this.connected) return 0
    let out
    try {
      out = await this.o.apiGet(
        `${this.base}/operations?after_seq=${this.lastSeq}`)
    } catch { return 0 }
    if (out?.resync_required) { this._resync(); return 0 }
    const ops = Array.isArray(out?.ops) ? out.ops : []
    this._applyRemoteOps(ops)
    if (Number.isFinite(out?.revision)) this.revision = out.revision
    return ops.length
  }

  // Ops toepassen + batched render afhandelen — gedeeld pad voor de
  // REST-poll én de SSE-collab.ops-events (die de ops al meegeven;
  // een extra GET is dan overbodig).
  _applyRemoteOps(ops) {
    for (const op of ops) {
      // lastSeq pas ná het toepassen aan — een kapotte op mag de rest
      // van de batch niet laten vallen (anders permanent seq-gat)
      try {
        this._applyOp(op)
      } catch (e) {
        console.warn('[collab] opapply failed', op?.seq, e)
      }
      this.lastSeq = Math.max(this.lastSeq, Number(op.seq) || 0)
    }
    this._flushStaged()
    // math-wijzigingen: één chrome-refresh per batch i.p.v. per op.
    // Pas ná _flushStaged zodat de store-snapshot die applyPage
    // opslaat de remote objecten al bevat.
    if (this._mathDirty.size) {
      const dirty = this._mathDirty
      this._mathDirty = new Set()
      if (dirty.has(this._activePageId())) {
        try { this.o.refreshChrome?.() } catch { /* negeren */ }
      }
    }
  }

  async _resync() {
    // Te ver achter: volledige herlading is de eerlijke weg.
    // Bij dirty-state waarschuwen — opslaan doomed Anders toch
    // conflicting te overschrijven. Eerst pending ops flushen
    // (best effort) zodat recente eigen strokes niet verloren gaan.
    try { this._flushQueue() } catch { /* negeren */ }
    try {
      const st = await this.o.apiGet(`${this.base}/state`)
      this.lastSeq = Number(st?.revision) || this.lastSeq
    } catch { /* fall through */ }
    this.o.onStatus?.('Document is elders bijgewerkt — pagina herladen…')
    setTimeout(() => location.reload(), 1500)
  }

  // Remote object-writes op de ACTIVE pagina stagen we en passen we
  // pas in één transactie toe aan het einde van de poll toe — één
  // diff/render per poll i.p.v. één per op.
  _stageRemote(pageId, id, rec) {
    let m = this._stage.get(pageId)
    if (!m) { m = new Map(); this._stage.set(pageId, m) }
    m.set(id, rec)
  }

  _flushStaged() {
    if (!this._stage.size) return
    const staged = this._stage
    this._stage = new Map()
    const ed = this.o.getEditor()
    if (!ed?.store) return
    for (const [pageId, m] of staged) {
      // alleen de actieve pagina heeft een live store; na een
      // page.delete/-upsert halverwege de poll kan de pagina ook
      // allang weg zijn
      if (pageId !== this._activePageId() || !this._findPage(pageId)) {
        continue
      }
      ed.store.transact(() => {
        for (const [id, rec] of m) {
          if (rec) {
            const cur = ed.store.get(id)
            if (!eqRec(cur, rec)) ed.store.put(rec, 'remote')
          } else {
            ed.store.remove([id], 'remote')
          }
        }
      }, 'remote')
    }
  }

  _applyOp(op) {
    const p = op.payload || {}
    const t = op.op_type
    if (t === 'wb.object.upsert') {
      const pageId = String(p.page_id || '')
      // wb.math-objecten leven in page.extensions.math.objects
      // (niet in de store) — aparte apply + batched refresh
      if (p.object?.kind === KIND_MATH) {
        this._applyMathUpsert(pageId, p.object.object)
        return
      }
      const rec = objectToRecord(p.object)
      if (!pageId || !rec) return
      const oid = String(rec.id)
      // Eigen echo: de canon komt exact overeen met wat we zelf
      // postten — de live store is dan vaak al NIEUWER (tekening
      // loopt door). Toepassen zou de stroke visibly terugzetten.
      if (this._isSelfEcho(pageId, oid, rec)) return
      this._noteRemote(pageId, oid, clone(rec))
      if (pageId === this._activePageId()) {
        this._stageRemote(pageId, oid, clone(rec))
      }
      return
    }
    if (t === 'wb.object.delete') {
      const pageId = String(p.page_id || '')
      const id = String(p.object_id || '')
      if (!pageId || !id) return
      this._noteRemote(pageId, id, null)
      if (pageId === this._activePageId()) {
        this._stageRemote(pageId, id, null)
      }
      // delete is ambigu: store-record óf math-object — beide
      // idempotent toepassen (remove van nonexistent = no-op)
      this._applyMathDelete(pageId, id)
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
      return
    }
    if (t === 'wb.doc.replace') {
      // Whole-state overwrite van een app-editor — de viewer kan de
      // state niet finer granular mergen; eerlijke reload is de
      // correcte weg (zeldzame event).
      this._resync()
      return
    }
  }

  _noteRemote(pageId, id, rec) {
    let m = this._overlay.get(pageId)
    if (!m) { m = new Map(); this._overlay.set(pageId, m) }
    m.set(id, rec)
    // sent-baseline bijwerken zodat eigen echo niet terug-post
    if (pageId === this._activePageId()) {
      const sent = this._pageSent(pageId)
      if (rec) sent.set(id, canon(rec))
      else sent.delete(id)
    }
  }

  _findPage(pageId) {
    return (this.o.getPages() || []).find(
      (pg) => pg?.cpage?.id === pageId) || null
  }

  // ------------------------------------------------------------ math-objecten
  // wb.math-ops muteren page.extensions.math.objects — die leven
  // in BEIDE representaties (rt = render-laag, cpage = canoniek).
  // Refresh van de math-laag batchen we tot na de poll zodat een
  // streak van math-ops niet per op herlaadt.

  _mathArrays(pg) {
    const out = []
    for (const holder of [pg?.rt, pg?.cpage]) {
      if (!holder || typeof holder !== 'object') continue
      const ext = holder.extensions && typeof holder.extensions === 'object'
        ? holder.extensions : (holder.extensions = {})
      const math = ext.math && typeof ext.math === 'object'
        ? ext.math : (ext.math = {})
      if (!Array.isArray(math.objects)) math.objects = []
      out.push(math.objects)
    }
    return out
  }

  _applyMathUpsert(pageId, mo) {
    const pg = this._findPage(pageId)
    if (!pg || !mo || mo.id == null) return
    const clean = clone(mo)
    // Set-dedup: rt.extensions en cpage.extensions kunnen dezelfde
    // array-referentie delen —anders dubbele push
    for (const arr of new Set(this._mathArrays(pg))) {
      const i = arr.findIndex((o) => String(o?.id) === String(mo.id))
      if (i >= 0) arr[i] = clean
      else arr.push(clean)
    }
    this._mathDirty.add(pageId)
  }

  _applyMathDelete(pageId, oid) {
    const pg = this._findPage(pageId)
    if (!pg) return
    let changed = false
    for (const arr of new Set(this._mathArrays(pg))) {
      const i = arr.findIndex((o) => String(o?.id) === String(oid))
      if (i >= 0) { arr.splice(i, 1); changed = true }
    }
    if (changed) this._mathDirty.add(pageId)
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
      // math.objects blijven authoritative tot de wb.math-ops ze
      // bijwerken — een page.upsert kan verouderde objects meebreng
      // en mag de live array niet clobberen (zelfde regel als app)
      const keepRt = pg.rt?.extensions?.math?.objects
      const keepC = pg.cpage?.extensions?.math?.objects
      pg.rt.extensions = clone(page.extensions)
      pg.cpage.extensions = clone(page.extensions)
      const restore = (holder, arr) => {
        if (!Array.isArray(arr)) return
        const ext = holder.extensions
        const math = ext.math && typeof ext.math === 'object'
          ? ext.math : (ext.math = {})
        math.objects = arr
      }
      restore(pg.rt, keepRt)
      restore(pg.cpage, keepC)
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
    this._sentCanons.delete(pid)
    this._stage.delete(pid)
    this._mathDirty.delete(pid)
    // queued ops voor de dode pagina zijn zinloos — de server
    // rejected ze toch (page_not_found); hier droppen scheelt
    //Traffic én rejected-ruis.
    this._queue = this._queue.filter(
      (op) => String(op.payload?.page_id || '') !== pid)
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
    // index van de nog-actieve pagina. Geen refreshChrome: een
    // paginavolgorde verandert de content van de actieve pagina
    // niet — applyPage zou onnodig flickeren/herladen.
    this.o.onStructureChanged?.(activePg)
  }

  // ------------------------------------------------------------ presence

  // Presence-poll als self-rescheduling timer: interval hangt af
  // van of de SSE-stream loopt (events leveren presence+cursors
  // direct — de poll is dan pure fallback).
  _schedulePresence() {
    if (this._presenceTimer != null || this._destroyed) return
    const tick = async () => {
      this._presenceTimer = null
      if (this._destroyed || !this.connected) return
      try { await this._pollPresence() } catch { /* negeren */ }
      if (!this._destroyed && this.connected) {
        this._presenceTimer = setTimeout(
          tick, this._sseLive ? SSE_PRESENCE_MS : PRESENCE_MS)
      }
    }
    this._presenceTimer = setTimeout(tick, PRESENCE_MS)
  }

  _applyPresenceList(list) {
    this._participants.clear()
    for (const pt of list) {
      // user_id-keying: consistent met de app-kant — zelfde user
      // met meerdere sessies/tabs = één chip (laatste heartbeat
      // wint de cursor).
      const k = String(pt.user_id || pt.session_id || '')
      if (k) this._participants.set(k, pt)
    }
    this._renderPresence()
    this._renderBadge()
  }

  async _pollPresence() {
    if (!this.connected) return
    let out
    try {
      out = await this.o.apiGet(`${this.base}/participants`)
    } catch { return }
    this._applyPresenceList(out?.participants || [])
  }

  // ------------------------------------------------------------ SSE events
  // Events zijn hints (de ops-log is autoriteit): collab.ops → directe
  // poll-puls, collab.presence → roster direct uit de event-payload,
  // collab.cursor → cursor mergen zonder te pollen (~12Hz vloei).
  // fetch-stream i.p.v. EventSource: SSE-header (wachtwoord) vereist.

  _startEvents() {
    const open = this.o.apiStream
    if (typeof open !== 'function') return
    const run = async () => {
      while (!this._destroyed && this.connected) {
        try {
          const resp = await open.call(this.o,
            `${this.base}/events?session_id=` +
            `${encodeURIComponent(this.sessionId)}`)
          if (!resp || !resp.ok || !resp.body) {
            throw new Error('stream_unavailable')
          }
          this._sseLive = true
          const reader = resp.body.getReader()
          this._sseReader = reader
          const dec = new TextDecoder()
          let buf = ''
          for (;;) {
            const { done, value } = await reader.read()
            if (done) break
            buf += dec.decode(value, { stream: true })
            let idx
            while ((idx = buf.indexOf('\n\n')) >= 0) {
              const chunk = buf.slice(0, idx)
              buf = buf.slice(idx + 2)
              for (const line of chunk.split('\n')) {
                if (!line.startsWith('data:')) continue
                try {
                  this._onEvent(JSON.parse(line.slice(5).trim()))
                } catch { /* negeren */ }
              }
            }
          }
        } catch { /* stream down → polling blijft lopen */ }
        this._sseLive = false
        this._sseReader = null
        await new Promise((r) => setTimeout(r, 2500))
      }
    }
    run()
  }

  _onEvent(evt) {
    const t = evt?.type
    if (t === 'collab.ops') {
      // De event-payload bevat de ops zelf — direct toepassen,
      // geen extra GET. SSE-events zijn hints: bij een lege
      // ops-lijst of pollen we toch even na (safety).
      const ops = Array.isArray(evt.ops) ? evt.ops : []
      if (ops.length) {
        try { this._applyRemoteOps(ops) } catch (e) {
          console.warn('[collab] sse opapply', e)
        }
        if (Number.isFinite(evt.revision)) this.revision = evt.revision
      } else {
        this._opsWanted = true
        this._pumpOps()
      }
      return
    }
    if (t === 'collab.presence' && Array.isArray(evt.participants)) {
      this._applyPresenceList(evt.participants)
      return
    }
    if (t === 'collab.cursor') {
      // cursor-events dragen de payload al — direct mergen in de
      // presence-map i.p.v. pollen (~12Hz i.p.v. ~4Hz).
      const sid = String(evt.session_id || '')
      for (const pt of this._participants.values()) {
        if (String(pt.session_id || '') === sid) {
          pt.cursor = evt.cursor || null
          pt.cursor_at = evt.cursor_at
          if (evt.name) pt.name = evt.name
          if (evt.color) pt.color = evt.color
          break
        }
      }
    }
  }

  _pumpOps() {
    if (this._opsPolling || this._destroyed || !this.connected) return
    this._opsPolling = true
    ;(async () => {
      try {
        while (this._opsWanted && this.connected && !this._destroyed) {
          this._opsWanted = false
          try { await this._pollOps() } catch { /* negeren */ }
        }
      } finally {
        this._opsPolling = false
      }
    })()
  }

  // Cursor alleen geldIG als 'ie nog op de actieve pagina wijst —
  // na een paginawissel blijft _cursor.page anders stale tot de
  // volgende pointermove (iemand anders ziet je dan op de foute
  // pagina).
  _liveCursor() {
    const c = this._cursor
    if (!c) return null
    return c.page === this._activePageId() ? c : null
  }

  async _heartbeat() {
    if (!this.connected || !this.sessionId) return
    const cur = this._liveCursor()
    const state = this._canWrite() ? 'editing' : 'viewing'
    try {
      await this.o.apiSend('POST', `${this.base}/heartbeat`, {
        session_id: this.sessionId, state,
        // cursor:{} = actief wissen — null wordt door de backend
        // genegeerd en zou een stale cursor bij anderen laten staan
        cursor: cur
          ? { page: cur.page, x: cur.x, y: cur.y, laser: this._laserTrail }
          : {},
      })
      this._cursorSent = cur
        ? JSON.stringify({ page: cur.page, x: cur.x, y: cur.y }) : null
      // heartbeat stuurt de volle cursor — page-state meenemen
      // zodat een volgende delta-cursor '{x,y}' de page niet verliest
      this._cursorPageSent = cur ? cur.page : null
      this._cursorClearedSent = !cur
    } catch { /* volgende heartbeat */ }
  }

  // Cursor-vloei: ~10Hz zolang de muis beweegt. De backend-heartbeat
  // heart alleen cursor bij (state=null) — zelfde endpoint, eigen
  // rate-bucket per sessie. Delta-semantiek: alleen gewijzigde
  // velden ({x,y} afgerond, {page} alleen bij wissel), {} wist —
  // de backend merged partiële cursors (collab_events.heartbeat).
  async _pushCursor() {
    if (!this.connected || !this.sessionId) return
    const c = this._liveCursor()
    let payload = null
    if (c) {
      this._cursorClearedSent = false
      payload = {
        x: Math.round(c.x * 10) / 10,
        y: Math.round(c.y * 10) / 10,
        // laser:null wis't de trail bij anderen; array = live punttrail.
        // Altijd meesturen — de backend merged partiële cursors,
        // dus een ontbrekende key zou een stale trail laten staan.
        laser: this._laserTrail,
      }
      if (this._cursorPageSent !== c.page) {
        payload.page = c.page
        this._cursorPageSent = c.page
      }
    } else if (!this._cursorClearedSent) {
      payload = {}
      this._cursorClearedSent = true
      this._cursorPageSent = null
    }
    if (!payload) return
    const j = JSON.stringify(payload)
    if (j === this._cursorSent) return
    try {
      await this.o.apiSend('POST', `${this.base}/heartbeat`, {
        session_id: this.sessionId, state: null, cursor: payload,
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
    // Geen pointerleave/pointercancel-clear: de cursor mag niet
    // verdwijnen als de pointer de board verlaat of stilstaat —
    // de heartbeat houdt 'm live. `_liveCursor` wist 'm alsnog
    // als de pagina wisselt of de sessie eindigt.
    // laser-trail: ephemeral, reist mee in de cursor-payload
    if (!ed._collabLaserBound) {
      ed._collabLaserBound = true
      ed.on?.('scribbles', () => this._onScribbles())
    }
  }

  _onScribbles() {
    const ed = this.o.getEditor?.()
    const st = ed?.session
    if (st?.type === 'lasering' && st.stroke) {
      this._laserTrail = packLaserTrail(st.stroke.points)
    } else if (this._laserTrail) {
      // sessie beeindigd: null mosturen zodat remotes uitfaden
      this._laserTrail = null
      this._pushCursor()
    }
  }

  // Remote-lasers: cursors van andere deelnemers → setRemoteScribbles.
  // Ghosts laten een beeindigde trail ~900ms uitfaden (zelfde gevoel
  // als de lokale 850ms-fade). Gedreund op ~8Hz in de raf-loop.
  _syncRemoteLasers(ed, activeId) {
    const now = performance.now()
    if (now - this._laserSyncAt < 80) return
    this._laserSyncAt = now
    const list = []
    const fresh = new Set()
    for (const [k, pt] of this._participants) {
      if (k === this._selfKey) continue
      const cur = pt?.cursor
      const tr = cur?.laser
      if (cur?.page !== activeId || !Array.isArray(tr) || tr.length < 2) {
        continue
      }
      fresh.add(k)
      this._laserGhosts.set(k, { tr, at: now })
      list.push({
        points: tr.map((p) => ({ x: p[0], y: p[1] })), opacity: 1,
      })
    }
    for (const [k, g] of this._laserGhosts) {
      if (fresh.has(k)) continue
      const age = now - g.at
      if (age > 900) { this._laserGhosts.delete(k); continue }
      list.push({
        points: g.tr.map((p) => ({ x: p[0], y: p[1] })),
        opacity: Math.max(0, 1 - age / 900),
      })
    }
    try { ed.setRemoteScribbles?.(list) } catch { /* negeren */ }
  }

  // ------------------------------------------------------------ overlay UI

  // Eenmalige style-injectie: fade/pulse-animaties en pill-styling
  // voor cursors, edge-bubbles, chips en de live-badge.
  _ensureStyles() {
    if (typeof document === 'undefined' ||
        document.getElementById('collab-guest-styles')) return
    const st = document.createElement('style')
    st.id = 'collab-guest-styles'
    st.textContent =
      '@keyframes mwcg-in{from{opacity:0}to{opacity:1}}' +
      '@keyframes mwcg-pulse{0%,100%{opacity:1}50%{opacity:.3}}' +
      '.mwcg-in{animation:mwcg-in .18s ease-out}' +
      '.mwcg-dot{animation:mwcg-pulse 1.6s ease-in-out infinite}' +
      '.mwcg-chip{transition:background .15s ease,transform .15s ease}' +
      '.mwcg-chip:hover{background:rgba(30,41,59,.88)!important;' +
      'transform:translateY(-1px)}' +
      '.mwcg-pill{backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);' +
      'border:1px solid rgba(255,255,255,.28);' +
      'box-shadow:0 2px 10px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.15)}' +
      /* telefoon: kleinere chips/badges zodat de toolbar en het bord
         niet bedekt worden; cursor-pijlen blijven 22px */
      '@media (max-width:640px){' +
      '.mwcg-chip{font-size:11px!important;padding:3px 9px 3px 3px!important}' +
      '.mwcg-chip>span:first-child{width:18px!important;height:18px!important;' +
      'font-size:10px!important}' +
      '.mwcg-badge{font-size:11px!important;padding:3px 10px!important}}'
    document.head.appendChild(st)
  }

  _ensureOverlay() {
    const board = this.o.board
    if (!board) return
    this._ensureStyles()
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
      this._badge.className = 'mwcg-badge'
      this._badge.style.cssText =
        'position:absolute;top:10px;left:12px;z-index:65;' +
        'display:inline-flex;align-items:center;gap:7px;' +
        'padding:4px 12px;border-radius:999px;' +
        'background:rgba(15,23,42,.72);color:#e2e8f0;' +
        'font:600 12px/1.3 system-ui,sans-serif;' +
        'backdrop-filter:blur(4px);pointer-events:auto;cursor:pointer'
      const dot = document.createElement('span')
      dot.className = 'mwcg-dot'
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

  // Pagina-label voor presence: cursor.page is een page_id — map
  // terug naar index + naam via de viewer's pages[].
  _pageInfo(pageId) {
    const pages = this.o.getPages() || []
    const i = pages.findIndex((p) => p?.cpage?.id === pageId)
    if (i < 0) return null
    const p = pages[i]
    return { index: i, label: p.name || `p.${i + 1}` }
  }

  _renderPresence() {
    const el = this._chipsEl
    if (!el) return
    // signature-check: chips herbouwen kost DOM-churn elke 300ms;
    // alleen refreshen als naam/kleur/pagina veranderde
    const activeId = this._activePageId()
    const sig = []
    for (const [k, pt] of this._participants) {
      const cur = pt.cursor
      const pg = cur && cur.page ? this._pageInfo(cur.page) : null
      sig.push(k, pt.name || '', pt.color || '', pt.state || '',
               cur?.page || '', pg ? String(pg.index) : '',
               pg?.label || '',
               cur?.page === activeId ? '1' : '0')
    }
    sig.push('A' + activeId)
    const s = sig.join('|')
    if (s === this._presenceSig) return
    this._presenceSig = s
    el.textContent = ''
    for (const [k, pt] of this._participants) {
      const name = String(
        pt.name || pt.display_name || 'Deelnemer').slice(0, 24)
      const color = pt.color || '#64748b'
      const cur = pt.cursor
      const pg = cur && cur.page ? this._pageInfo(cur.page) : null
      const elsewhere = pg && cur.page !== activeId
      const initials = name.trim().split(/\s+/)
        .map((w) => w[0]).join('').slice(0, 2).toUpperCase() || '?'
      const chip = document.createElement('div')
      chip.className = 'mwcg-in mwcg-chip'
      chip.style.cssText =
        'display:inline-flex;align-items:center;gap:6px;padding:3px 10px 3px 4px;' +
        'border-radius:999px;background:rgba(15,23,42,.72);color:#e2e8f0;' +
        'font:600 12px/1.2 system-ui,sans-serif;backdrop-filter:blur(4px)' +
        'border:1px solid rgba(255,255,255,.14);' +
        // chipsEl heeft pointer-events:none — zonder auto hier
        // is de klik-om-te-springen-feature onbereikbaar
        'pointer-events:auto;' + (pg ? 'cursor:pointer' : '')
      const dot = document.createElement('span')
      dot.style.cssText =
        `width:22px;height:22px;border-radius:50%;background:${color};` +
        'color:#fff;font:700 10px/22px system-ui,sans-serif;' +
        'text-align:center;flex:none;box-shadow:inset 0 -2px 4px rgba(0,0,0,.25)'
      dot.textContent = initials
      const lbl = document.createElement('span')
      lbl.textContent =
        name + (k === this._selfKey ? ' (jij)' : '') +
        (elsewhere ? ` · ${pg.label}` : '')
      chip.append(dot, lbl)
      // state-glyph: bewerkt vs. kijkt alleen mee
      if (pt.state === 'editing' && k !== this._selfKey) {
        const st = document.createElement('span')
        st.textContent = '✎'
        st.style.cssText = 'opacity:.65;font-size:11px'
        st.title = 'Bewerkt'
        chip.appendChild(st)
      }
      if (pg) {
        chip.title = elsewhere
          ? `${name} is op ${pg.label} — klik om naar diens positie te gaan`
          : `${name} — klik om naar de cursor te gaan`
        chip.onclick = () => this._jumpToParticipant(k)
      }
      el.appendChild(chip)
    }
  }

  // Chip-klik: spring naar de pagina én centreer de camera op
  // diens cursor (page-coördinaten). Zoom blijft staan — de
  // gebruiker bepaalt die zelf.
  _jumpToParticipant(k) {
    // verse cursor opzoeken: chips rebuilden niet bij
    // cursor-beweging — een closure zou een verouderde positie pakt
    const pt = this._participants.get(k)
    const cur = pt?.cursor
    if (!cur?.page) return
    // eigen chip: geen camera-spring — je bent alhier
    if (k === this._selfKey) return
    if (cur.page !== this._activePageId()) {
      this.o.goToPage?.(cur.page)
    }
    const ed = this.o.getEditor?.()
    if (!ed || cur.x == null || cur.y == null) return
    try {
      const { w, h } = ed.viewSize()
      const z = ed.camera?.z || 1
      // camera-model: pageX = sx/z - cam.x → centrum van het
      // scherm (w/2,h/2) op cur.(x,y) zetten
      ed.setCamera(
        { z, x: w / 2 / z - cur.x, y: h / 2 / z - cur.y },
        { animate: 280 })
    } catch { /* camera-optie niet beschikbaar — paginawissel volstaat */ }
  }

  // ------------------------------------------------------------ cursor-frames

  // 60fps render-loop: cursors interpoleren vloeiend naar hun
  // doel (presence-data komt ~3Hz binnen), en het canvas trackt
  // zoom/pan direct omdat pageToScreen de live camera gebruikt.
  _startCursorLoop() {
    if (this._rafId != null) return
    const loop = () => {
      this._rafId = null
      if (this._destroyed || !this.connected) return
      try { this._renderCursors() } catch (e) {
        console.warn('[collab-guest] cursor render', e)
      }
      this._rafId = requestAnimationFrame(loop)
    }
    this._rafId = requestAnimationFrame(loop)
  }

  _renderCursors() {
    const ov = this._overlayEl
    const ed = this.o.getEditor()
    const board = this.o.board
    if (!ov || !ed || !board || !ov.isConnected) return
    const activeId = this._activePageId()
    const W = ov.clientWidth || board.clientWidth || 0
    const H = ov.clientHeight || board.clientHeight || 0
    if (!W || !H) return
    this._syncRemoteLasers(ed, activeId)
    const wantedCur = new Set()
    const wantedEdge = new Set()
    const seen = new Set()

    for (const [k, pt] of this._participants) {
      if (k === this._selfKey) continue
      const cur = pt.cursor
      if (!cur || cur.page !== activeId ||
          !Number.isFinite(cur.x) || !Number.isFinite(cur.y)) {
        if (Number.isFinite(cur?.x) && cur?.page) seen.add(k)
        continue
      }
      seen.add(k)
      const name = String(
        pt.name || pt.display_name || 'Deelnemer').slice(0, 20)
      const color = pt.color || cur.color || '#64748b'

      let st = this._curAnim.get(k)
      let sp = null
      try { sp = ed.pageToScreen(cur.x, cur.y) } catch { sp = null }
      if (!sp || !Number.isFinite(sp.x) || !Number.isFinite(sp.y)) {
        this._curAnim.delete(k)
        continue
      }
      if (!st || st.pg !== cur.page) {
        // pagina-wissel of eersteSample: direct op doel zetten
        st = { x: sp.x, y: sp.y, tx: sp.x, ty: sp.y, pg: cur.page }
        this._curAnim.set(k, st)
      }
      st.tx = sp.x
      st.ty = sp.y
      st.x += (st.tx - st.x) * CURSOR_LERP
      st.y += (st.ty - st.y) * CURSOR_LERP

      // hysterese: op de grens niet flickeren tussen cursor-pijl
      // en edge-bubble — uit de edge-mode pas terug als de cursor
      // weer ruim binnen beeld is
      const inside = st.edge
        ? (st.x > EDGE_MARGIN && st.x < W - EDGE_MARGIN &&
           st.y > EDGE_MARGIN && st.y < H - EDGE_MARGIN)
        : (st.x >= 0 && st.x <= W && st.y >= 0 && st.y <= H)
      st.edge = !inside
      if (inside) {
        wantedCur.add(k)
        this._cursorTag(ov, k, name, color, st.x, st.y, W, H)
      } else {
        wantedEdge.add(k)
        this._edgeTag(ov, k, name, color, st.x, st.y, W, H)
      }
    }

    // opruimen: cursors van vertrokken/op-pagina-gewisselde deelnemers
    for (const tag of [...ov.querySelectorAll('[data-collab-user]')]) {
      if (!wantedCur.has(tag.dataset.collabUser)) tag.remove()
    }
    for (const tag of [...ov.querySelectorAll('[data-collab-edge]')]) {
      if (!wantedEdge.has(tag.dataset.collabEdge)) tag.remove()
    }
    for (const k of [...this._curAnim.keys()]) {
      if (!seen.has(k)) this._curAnim.delete(k)
    }
  }

  _cursorTag(ov, k, name, color, x, y, W, H) {
    let tag = ov.querySelector(`[data-collab-user="${CSS.escape(k)}"]`)
    if (!tag) {
      tag = document.createElement('div')
      tag.dataset.collabUser = k
      tag.className = 'mwcg-in'
      tag.style.cssText =
        'position:absolute;left:0;top:0;width:0;height:0;' +
        'pointer-events:none;will-change:transform'
      const pointer = document.createElement('div')
      pointer.style.cssText =
        'position:absolute;left:-2px;top:-2px;width:0;height:0;' +
        'border-left:10px solid transparent;' +
        'border-right:10px solid transparent;' +
        'border-bottom:16px solid #64748b;' +
        'filter:drop-shadow(0 1px 2px rgba(0,0,0,.4))'
      const nameEl = document.createElement('div')
      nameEl.className = 'mwcg-pill'
      nameEl.style.cssText =
        'position:absolute;left:13px;top:0;padding:1px 8px;' +
        'border-radius:999px;background:#64748b;color:#fff;' +
        'font:600 11px/1.4 system-ui,sans-serif;white-space:nowrap'
      tag.append(pointer, nameEl)
      ov.appendChild(tag)
    }
    tag.style.transform = `translate(${x}px,${y}px)`
    const pointer = tag.firstElementChild
    if (pointer) {
      pointer.style.borderBottomColor = color
      pointer.style.filter =
        'drop-shadow(0 1px 2px rgba(0,0,0,.4)) ' +
        `drop-shadow(0 0 6px ${color})`
    }
    const nameEl = tag.lastElementChild
    if (nameEl) {
      if (nameEl.textContent !== name) {
        nameEl.textContent = name
        nameEl._w = 0 // her-meten bij volgende flip-check
      }
      nameEl.style.background = color
      // label aan de linkerkant van de cursor wennen bij de
      // rechterrand — anders wordt 'ie half weggeschoven
      if (!nameEl._w) nameEl._w = nameEl.offsetWidth || 90
      const flip = x + 13 + nameEl._w > W - 8
      if (flip) {
        nameEl.style.left = 'auto'
        nameEl.style.right = '13px'
      } else {
        nameEl.style.left = '13px'
        nameEl.style.right = 'auto'
      }
      // idem verticaal: bij de onderrand klapt het label boven
      // de cursor om i.p.v. half weggescrold te worden
      if (y > H - 26) {
        nameEl.style.top = 'auto'
        nameEl.style.bottom = '16px'
      } else {
        nameEl.style.top = '0'
        nameEl.style.bottom = 'auto'
      }
    }
  }

  // Edge-bubble: collaborator is op deze pagina maar buiten het
  // zichtbare vlak (uitgezoomd/versout) — toon een pijltje + naam
  // op de dichtstbijzijnde schermrand, gericht naar de cursor.
  _edgeTag(ov, k, name, color, x, y, W, H) {
    let tag = ov.querySelector(`[data-collab-edge="${CSS.escape(k)}"]`)
    if (!tag) {
      tag = document.createElement('div')
      tag.dataset.collabEdge = k
      tag.className = 'mwcg-in'
      tag.style.cssText =
        'position:absolute;left:0;top:0;width:0;height:0;' +
        'pointer-events:none;will-change:transform'
      const caret = document.createElement('div')
      caret.style.cssText =
        'position:absolute;left:-5px;top:-5px;width:0;height:0;' +
        'border-left:5px solid transparent;' +
        'border-right:5px solid transparent;' +
        'border-bottom:9px solid #64748b'
      const lbl = document.createElement('div')
      lbl.className = 'mwcg-pill'
      lbl.style.cssText =
        'position:absolute;transform:translate(-50%,-50%);' +
        'padding:1px 8px;border-radius:999px;background:#64748b;' +
        'color:#fff;font:600 11px/1.4 system-ui,sans-serif;' +
        'white-space:nowrap'
      tag.append(caret, lbl)
      ov.appendChild(tag)
    }
    // punt op de rand via straal vanuit het midden door (x,y)
    const cx = W / 2, cy = H / 2
    const dx = x - cx, dy = y - cy
    let ex = cx, ey = cy
    if (dx || dy) {
      const sx = dx > 0 ? (W - EDGE_MARGIN - cx) / dx
        : dx < 0 ? (EDGE_MARGIN - cx) / dx : Infinity
      const sy = dy > 0 ? (H - EDGE_MARGIN - cy) / dy
        : dy < 0 ? (EDGE_MARGIN - cy) / dy : Infinity
      const t = Math.min(sx, sy)
      ex = cx + dx * t
      ey = cy + dy * t
    }
    tag.style.transform = `translate(${ex}px,${ey}px)`
    const caret = tag.firstElementChild
    const lbl = tag.lastElementChild
    if (caret) {
      const deg = Math.atan2(dy, dx) * 180 / Math.PI
      caret.style.transform = `rotate(${deg + 90}deg)`
      caret.style.borderBottomColor = color
      caret.style.filter = `drop-shadow(0 0 5px ${color})`
    }
    if (lbl) {
      if (lbl.textContent !== name) lbl.textContent = name
      lbl.style.background = color
      // label iets naar binnen schuiven, van de rand af
      const il = Math.hypot(cx - ex, cy - ey) || 1
      lbl.style.left = `${((cx - ex) / il) * 24}px`
      lbl.style.top = `${((cy - ey) / il) * 24}px`
    }
  }

}

function btn(primary) {
  return 'border:0;border-radius:9px;padding:8px 14px;cursor:pointer;' +
    'font:600 13px system-ui,sans-serif;' +
    (primary ? 'background:#4f7cff;color:#fff'
             : 'background:rgba(255,255,255,.1);color:#e2e8f0')
}

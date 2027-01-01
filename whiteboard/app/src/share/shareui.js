// WP-SHARE-02D — Delen-dialoog, "Gedeelde lessen"-beheer en live-sync.
//
// De webapp praat met de host via POST /__wb_share (apps/whiteboard_window.py
// → core.connected.share.ShareService → FastAPI share-backend). De host is
// de enige die de account-JWT ziet; de webapp krijgt alleen JSON-resultaten.
//
// Publicatie-flow:
//   1) doc → documentInstanceToCanonical() (pure, testbaar)
//   2) validateCanonical() — client-side voortecheck, server valideert opnieuw
//   3) POST {action:'publish', title, mode, content_b64}
//   4) server: create_document(publish_mode) + create_link → {url, token}
//   5) token wordt nú lokaal bewaard — de server kan hem later niet meer
//      teruggeven (alleen hash wordt opgeslagen).
//
// Live-sync: na elke succesvolle docStore.flush() synchroniseert
// syncAfterSave() de live-publicaties van dít document via action
// 'save_live' (optimistische concurrency: base_version van de server).

import { t } from './i18n.js'
import {
  documentInstanceToCanonical, validateCanonical,
} from './canonical.js'
import { ensureFormulaImage } from '../math/formula.js'
import { publishLesson } from './publishflow.js'

const LS_KEY = 'wb_share_pubs_v1'

// ---------- localStorage-mapping ---------------------------------------------
// { [localDocumentId]: [pub, ...] }  pub = {
//   share_doc_id, link_id, token, url, mode ('snapshot'|'live'),
//   title, version (server current_version), created_at, updated_at,
//   last_sync_at, last_sync_error, syncing, pending
// }

function loadMap() {
  try {
    const raw = JSON.parse(localStorage.getItem(LS_KEY) || '{}')
    return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {}
  } catch { return {} }
}
function saveMap(map) {
  try { localStorage.setItem(LS_KEY, JSON.stringify(map)) } catch { /* quota */ }
}
function pubsFor(localDocId) {
  return (loadMap()[localDocId] || []).slice()
}
function storePub(localDocId, pub) {
  const map = loadMap()
  const list = (map[localDocId] || []).filter((p) => p.share_doc_id !== pub.share_doc_id)
  list.push(pub)
  map[localDocId] = list
  saveMap(map)
}
function updatePub(localDocId, shareDocId, patch) {
  const map = loadMap()
  const list = map[localDocId] || []
  const i = list.findIndex((p) => p.share_doc_id === shareDocId)
  if (i >= 0) { list[i] = { ...list[i], ...patch }; saveMap(map) }
}
function removePub(localDocId, shareDocId) {
  const map = loadMap()
  map[localDocId] = (map[localDocId] || []).filter((p) => p.share_doc_id !== shareDocId)
  saveMap(map)
}

// ---------- host-API -----------------------------------------------------------

async function shareApi(payload) {
  const r = await fetch('/__wb_share', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  let data = null
  try { data = await r.json() } catch { /* fall through */ }
  if (!r.ok || !data || typeof data !== 'object') {
    return { ok: false, code: 'http_' + r.status, message: 'Server niet bereikbaar', data: null, offline: false }
  }
  return data
}

function b64encode(str) {
  const bytes = new TextEncoder().encode(str)
  let bin = ''
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
  }
  return btoa(bin)
}

// Formule-rasters zijn async fire-and-forget (main._ensureFormulaCaches);
// een net-gemaakte of net-geopende formule kan dus nog geen imgRef hebben
// op het moment van exporteren. Zonder deze await belandt de wb.math in de
// snapshot zónder wb.image — de viewer kan dan alleen de 'fx'-placeholder
// tonen, want die heeft geen MathLive-rasterpad. ensureFormulaImage dedupet
// lopende renders en cache-hitt op een geldige imgRef, dus dit is goedkoop.
// Fouten sneuvelen hier bewust: publicatie mag nooit falen op één raster.
async function ensureFormulaCaches(doc) {
  const jobs = []
  for (const p of doc?.pages || []) {
    const objs = p?.extensions?.math?.objects
    if (!Array.isArray(objs)) continue
    for (const o of objs) {
      if (o?.type === 'formule' && (o.props?.mathjson || o.props?.latex)) {
        jobs.push(o)
      }
    }
  }
  await Promise.all(jobs.map((o) => ensureFormulaImage(o).catch(() => null)))
}

async function canonicalFor(docStore) {
  const doc = docStore?.doc
  if (!doc) throw new Error(t('whiteboard.share.err_no_doc'))
  await ensureFormulaCaches(doc)
  const canonical = await documentInstanceToCanonical(doc)
  validateCanonical(canonical)
  return { canonical, json: JSON.stringify(canonical) }
}

// ---------- UI helpers ---------------------------------------------------------

function el(tag, cls, text) {
  const e = document.createElement(tag)
  if (cls) e.className = cls
  if (text != null) e.textContent = text
  return e
}

function modalShell(titleText, onClose) {
  const wrap = el('div', 'modal-backdrop share-backdrop')
  const dlg = el('div', 'modal share-modal')
  const head = el('div', 'set-head')
  head.appendChild(el('span', 'modal-title', titleText))
  const x = el('button', 'set-close', '✕')
  x.title = t('whiteboard.main.close')
  head.appendChild(x)
  dlg.appendChild(head)
  wrap.appendChild(dlg)
  const close = () => { try { onClose?.() } catch { /* noop */ } wrap.remove() }
  x.addEventListener('click', close)
  wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) close() })
  document.body.appendChild(wrap)
  return { wrap, dlg, close }
}

function fmtDate(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? String(iso).slice(0, 10) : d.toLocaleDateString()
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true }
  catch {
    try {
      const ta = document.createElement('textarea')
      ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0'
      document.body.appendChild(ta); ta.select()
      const ok = document.execCommand('copy')
      ta.remove(); return ok
    } catch { return false }
  }
}

// ---------- ShareUI ------------------------------------------------------------

export class ShareUI {
  constructor({ docStore, onChanged } = {}) {
    this.docStore = docStore
    this.onChanged = onChanged || (() => {})
    this._syncing = new Set()   // share_doc_id's met lopende save_live
    this._pendingSync = new Set()
  }

  get localDocId() { return this.docStore?.doc?.document_id || null }

  // "Deel je les" — publicatie-dialoog
  async openShareDialog() {
    // Lopende publicatie wordt bij sluiten geannuleerd (WP-SHARE-07) —
    // voorkomt onduidelijke half-geregistreerde publicaties.
    let pubAbort = null
    const { wrap, dlg, close } = modalShell(
      t('whiteboard.share.dialog_title'),
      () => { try { pubAbort?.abort() } catch { /* noop */ } })
    const body = el('div', 'share-body')
    dlg.appendChild(body)

    // statusregel: account/login
    const status = el('div', 'share-status')
    body.appendChild(status)
    status.textContent = t('whiteboard.share.checking')
    const st = await shareApi({ action: 'status' })
    const signedIn = !!(st.ok && st.data && st.data.signed_in)
    status.textContent = signedIn
      ? t('whiteboard.share.signed_in')
      : t('whiteboard.share.signed_out')
    status.classList.add(signedIn ? 'ok' : 'warn')

    // modu-keuze
    const modes = el('div', 'share-modes')
    body.appendChild(modes)
    let mode = 'snapshot'
    const mkMode = (value, title, desc) => {
      const lab = el('label', 'share-mode')
      const rb = document.createElement('input')
      rb.type = 'radio'; rb.name = 'share-mode'; rb.value = value
      rb.checked = value === mode
      const txt = el('span', 'share-mode-text')
      txt.appendChild(el('strong', '', title))
      txt.appendChild(el('small', '', desc))
      lab.append(rb, txt)
      rb.addEventListener('change', () => { mode = value; syncBtns() })
      modes.appendChild(lab)
      return lab
    }
    mkMode('snapshot',
      t('whiteboard.share.mode_snapshot'),
      t('whiteboard.share.mode_snapshot_desc'))
    mkMode('live',
      t('whiteboard.share.mode_live'),
      t('whiteboard.share.mode_live_desc'))

    // titel
    const titleRow = el('label', 'share-title-row')
    titleRow.appendChild(el('span', '', t('whiteboard.share.title_label')))
    const titleInp = document.createElement('input')
    titleInp.type = 'text'
    titleInp.maxLength = 200
    titleInp.value = this.docStore?.doc?.document_name || ''
    titleRow.appendChild(titleInp)
    body.appendChild(titleRow)

    const err = el('div', 'share-error')
    body.appendChild(err)

    // WP-SHARE-07 — voortgang + early link (verborgen tot publicatie start)
    const progress = el('div', 'share-progress')
    progress.hidden = true
    body.appendChild(progress)

    const foot = el('div', 'modal-actions share-foot')
    const cancel = el('button', 'btn ghost', t('whiteboard.share.cancel'))
    const publish = el('button', 'btn primary', t('whiteboard.share.publish'))
    foot.append(cancel, publish)
    dlg.appendChild(foot)
    cancel.addEventListener('click', close)

    const syncBtns = () => { publish.disabled = !signedIn }
    syncBtns()

    const STATE_KEY = {
      preparing: 'whiteboard.share.flow_preparing',
      starting_backend: 'whiteboard.share.flow_starting_backend',
      publishing: 'whiteboard.share.flow_publishing',
      checking_availability: 'whiteboard.share.flow_checking',
      online: 'whiteboard.share.flow_online',
      retrying: 'whiteboard.share.flow_retrying',
      failed: 'whiteboard.share.flow_failed',
      cancelled: 'whiteboard.share.flow_cancelled',
    }

    publish.addEventListener('click', async () => {
      err.textContent = ''
      publish.disabled = true
      publish.textContent = t('whiteboard.share.publishing')
      modes.querySelectorAll('input').forEach((r) => { r.disabled = true })
      titleInp.disabled = true

      // --- progress-pane opbouwen -------------------------------------
      progress.hidden = false
      progress.innerHTML = ''
      const stateLine = el('p', 'share-state')
      const badge = el('span', 'share-state-badge share-pending',
        t('whiteboard.share.flow_pending'))
      stateLine.appendChild(badge)
      const stateTxt = el('span', 'share-state-text',
        t('whiteboard.share.flow_preparing'))
      stateLine.appendChild(stateTxt)
      progress.appendChild(stateLine)
      const hint = el('p', 'share-note', t('whiteboard.share.keep_open_hint'))
      progress.appendChild(hint)

      // early link: verschijnt zodra public_base_url bekend is
      const linkRow = el('div', 'share-link-row')
      linkRow.hidden = true
      const linkInp = document.createElement('input')
      linkInp.type = 'text'; linkInp.readOnly = true
      linkInp.className = 'share-link-input'
      const linkCopy = el('button', 'btn', t('whiteboard.share.copy_link'))
      let shownUrl = ''
      linkCopy.addEventListener('click', async () => {
        const ok = await copyText(shownUrl)
        linkCopy.textContent = ok
          ? t('whiteboard.share.copied') : t('whiteboard.share.copy_failed')
        setTimeout(() => { linkCopy.textContent = t('whiteboard.share.copy_link') }, 1600)
      })
      linkRow.append(linkInp, linkCopy)
      progress.appendChild(linkRow)

      const ac = new AbortController()
      pubAbort = ac
      const abortBtn = el('button', 'btn ghost share-cancel-pub',
        t('whiteboard.share.cancel'))
      abortBtn.addEventListener('click', () => ac.abort())
      progress.appendChild(abortBtn)

      const renderEvent = (ev) => {
        const key = STATE_KEY[ev.state]
        if (key) stateTxt.textContent = t(key)
        if (ev.attempt > 1 && ev.state === 'retrying') {
          stateTxt.textContent =
            t('whiteboard.share.flow_retrying') + ' — ' +
            t('whiteboard.share.flow_attempt', { n: ev.attempt })
        }
        if (ev.url && ev.url !== shownUrl) {
          shownUrl = ev.url
          linkInp.value = shownUrl
          linkRow.hidden = false
        }
        if (ev.state === 'online') {
          badge.textContent = t('whiteboard.share.flow_online')
          badge.classList.remove('share-pending')
          badge.classList.add('ok')
        }
      }

      try {
        await this.docStore?.flush?.().catch(() => {})
        const { json } = await canonicalFor(this.docStore)
        const res = await publishLesson({
          ipc: shareApi,
          contentB64: b64encode(json),
          title: titleInp.value.trim() || undefined,
          mode,
          signal: ac.signal,
          onEvent: renderEvent,
        })

        if (res.state === 'cancelled') {
          stateTxt.textContent = t('whiteboard.share.cancelled_hint')
          abortBtn.disabled = true
          setTimeout(close, 1200)
          return
        }
        if (!res.ok || res.state !== 'online') {
          throw new Error(res.error?.message || t('whiteboard.share.publish_failed'))
        }

        const d = res.data || {}
        const docOut = d.document || {}
        const link = d.link || {}
        const pub = {
          share_doc_id: String(docOut.id || ''),
          link_id: String(link.id || ''),
          token: String(d.token || ''),
          url: String(res.url || d.url || ''),
          mode,
          title: String(docOut.display_name || titleInp.value || ''),
          version: Number(docOut.current_version) || 1,
          created_at: docOut.created_at || null,
          updated_at: docOut.updated_at || null,
          last_sync_at: mode === 'live' ? new Date().toISOString() : null,
          last_sync_error: null,
          syncing: false, pending: false,
        }
        if (pub.share_doc_id && this.localDocId) storePub(this.localDocId, pub)
        this._showPublished({ wrap, dlg, close, pub, out: { data: d } })
      } catch (e) {
        err.textContent = e?.message || String(e)
        progress.hidden = true
        publish.disabled = false
        publish.textContent = t('whiteboard.share.publish')
        modes.querySelectorAll('input').forEach((r) => { r.disabled = false })
        titleInp.disabled = false
        syncBtns()
      }
    })
  }

  _showPublished({ dlg, close, pub, out }) {
    dlg.innerHTML = ''
    dlg.classList.add('share-result')
    const head = el('div', 'set-head')
    head.appendChild(el('span', 'modal-title', t('whiteboard.share.published_title')))
    const x = el('button', 'set-close', '✕')
    x.addEventListener('click', close)
    head.appendChild(x)
    dlg.appendChild(head)

    const body = el('div', 'share-body')
    const modeLabel = pub.mode === 'live'
      ? t('whiteboard.share.mode_live') : t('whiteboard.share.mode_snapshot')
    body.appendChild(el('p', 'share-note',
      t('whiteboard.share.published_note', { mode: modeLabel })))

    const linkRow = el('div', 'share-link-row')
    const inp = document.createElement('input')
    inp.type = 'text'; inp.readOnly = true; inp.value = pub.url
    inp.className = 'share-link-input'
    const copy = el('button', 'btn', t('whiteboard.share.copy_link'))
    copy.addEventListener('click', async () => {
      const ok = await copyText(pub.url)
      copy.textContent = ok ? t('whiteboard.share.copied') : t('whiteboard.share.copy_failed')
      setTimeout(() => { copy.textContent = t('whiteboard.share.copy_link') }, 1600)
    })
    linkRow.append(inp, copy)
    body.appendChild(linkRow)

    const meta = el('div', 'share-meta')
    meta.appendChild(el('span', '', t('whiteboard.share.status_label') + ': '))
    meta.appendChild(el('strong', '', t('whiteboard.share.status_active')))
    body.appendChild(meta)
    dlg.appendChild(body)

    const foot = el('div', 'modal-actions share-foot')
    const manage = el('button', 'btn ghost', t('whiteboard.share.manage'))
    manage.addEventListener('click', () => { close(); this.openManager() })
    const done = el('button', 'btn primary', t('whiteboard.share.done'))
    done.addEventListener('click', close)
    foot.append(manage, done)
    dlg.appendChild(foot)
  }

  // "Gedeelde lessen" — beheer-overzicht
  async openManager() {
    const { wrap, dlg, close } = modalShell(t('whiteboard.share.manager_title'))
    const body = el('div', 'share-manager')
    dlg.appendChild(body)
    body.appendChild(el('p', 'share-note', t('whiteboard.share.manager_note')))

    const listEl = el('div', 'share-list')
    body.appendChild(listEl)
    const foot = el('div', 'modal-actions share-foot')
    const refresh = el('button', 'btn ghost', t('whiteboard.share.refresh'))
    const done = el('button', 'btn primary', t('whiteboard.share.done'))
    foot.append(refresh, done)
    dlg.appendChild(foot)
    done.addEventListener('click', close)

    const render = async () => {
      listEl.innerHTML = ''
      listEl.appendChild(el('p', 'share-note', t('whiteboard.share.loading')))
      const out = await shareApi({ action: 'list' })
      listEl.innerHTML = ''
      if (!out.ok) {
        listEl.appendChild(el('p', 'share-error',
          out.message || out.code || t('whiteboard.share.load_failed')))
        return
      }
      const pubs = out.data || []
      if (!pubs.length) {
        listEl.appendChild(el('p', 'share-note', t('whiteboard.share.none')))
        return
      }
      // tokens zijn alleen bij aanmaak zichtbaar — merge met lokale map
      const localByDoc = loadMap()
      const localByLink = {}
      for (const [docId, arr] of Object.entries(localByDoc)) {
        for (const p of arr) if (p.link_id) localByLink[p.link_id] = p
      }
      for (const entry of pubs) {
        const doc = entry.document || {}
        const docId = String(doc.id || '')
        const links = Array.isArray(entry.links) ? entry.links : []
        for (const link of links) {
          listEl.appendChild(this._pubRow({
            doc, link, local: localByLink[String(link.id || '')] || null,
            localDocId: Object.keys(localByDoc).find((k) =>
              (localByDoc[k] || []).some((p) => p.share_doc_id === docId)) || null,
          }))
        }
        if (!links.length) {
          // publicatie zonder (actieve) link — toch tonen als verwijderd?
          ///backend archived-docs zijn al gefilterd; doc zonder links
          // krijgt een informatieve rij.
          listEl.appendChild(this._pubRow({ doc, link: null, local: null, localDocId: null }))
        }
      }
    }
    refresh.addEventListener('click', render)
    // revoke/delete vanuit een rij ververst de open lijst
    const onChanged = () => { if (wrap.isConnected) render() }
    window.addEventListener('wb-share-changed', onChanged)
    await render()
    // listener opruimen zodra de dialoog sluit
    const obs = new MutationObserver(() => {
      if (!wrap.isConnected) {
        window.removeEventListener('wb-share-changed', onChanged)
        obs.disconnect()
      }
    })
    obs.observe(document.body, { childList: true, subtree: true })
  }

  _pubRow({ doc, link, local, localDocId }) {
    const row = el('div', 'share-pub')
    const head = el('div', 'share-pub-head')
    const title = el('strong', '', String(doc.display_name || doc.filename || doc.id))
    const mode = doc.publish_mode === 'live' ? 'live' : 'snapshot'
    head.appendChild(title)
    head.appendChild(el('span', `share-badge ${mode}`,
      mode === 'live' ? t('whiteboard.share.mode_live_short') : t('whiteboard.share.mode_snapshot_short')))
    row.appendChild(head)

    const meta = el('div', 'share-pub-meta')
    const statusTxt = link
      ? (link.revoked ? t('whiteboard.share.status_revoked')
        : link.expired ? t('whiteboard.share.status_expired')
        : t('whiteboard.share.status_active'))
      : t('whiteboard.share.status_nolink')
    meta.textContent = [
      t('whiteboard.share.col_created') + ' ' + fmtDate(doc.created_at),
      t('whiteboard.share.col_updated') + ' ' + fmtDate(doc.updated_at),
      t('whiteboard.share.col_version') + ' ' + (doc.current_version ?? '—'),
      statusTxt,
    ].join(' · ')
    row.appendChild(meta)

    if (local && local.last_sync_error) {
      row.appendChild(el('div', 'share-sync-error',
        t('whiteboard.share.sync_error', { msg: local.last_sync_error })))
    } else if (local && local.last_sync_at && mode === 'live') {
      row.appendChild(el('div', 'share-sync-ok',
        t('whiteboard.share.last_sync', { when: fmtDate(local.last_sync_at) })))
    }

    const actions = el('div', 'share-pub-actions')
    const url = local?.url || ''
    if (url) {
      const cp = el('button', 'btn ghost small', t('whiteboard.share.copy_link'))
      cp.addEventListener('click', async () => {
        const ok = await copyText(url)
        cp.textContent = ok ? t('whiteboard.share.copied') : t('whiteboard.share.copy_failed')
        setTimeout(() => { cp.textContent = t('whiteboard.share.copy_link') }, 1500)
      })
      actions.appendChild(cp)
      const op = el('button', 'btn ghost small', t('whiteboard.share.open'))
      op.addEventListener('click', () => shareApi({ action: 'open', url }))
      actions.appendChild(op)
    }
    if (link && !link.revoked) {
      const rv = el('button', 'btn ghost small danger', t('whiteboard.share.revoke'))
      rv.title = t('whiteboard.share.revoke_hint')
      rv.addEventListener('click', async () => {
        rv.disabled = true
        const out = await shareApi({
          action: 'revoke_link', doc_id: String(doc.id), link_id: String(link.id),
        })
        if (out.ok && localDocId && local) {
          updatePub(localDocId, String(doc.id), { link_revoked: true })
        }
        window.dispatchEvent(new CustomEvent('wb-share-changed'))
        rv.disabled = false
      })
      actions.appendChild(rv)
    }
    const del = el('button', 'btn ghost small danger', t('whiteboard.share.delete'))
    del.title = t('whiteboard.share.delete_hint')
    del.addEventListener('click', async () => {
      if (!confirm(t('whiteboard.share.delete_confirm'))) return
      del.disabled = true
      const out = await shareApi({ action: 'archive', doc_id: String(doc.id) })
      if (out.ok && localDocId && local) removePub(localDocId, String(doc.id))
      window.dispatchEvent(new CustomEvent('wb-share-changed'))
      del.disabled = false
    })
    actions.appendChild(del)
    row.appendChild(actions)
    return row
  }

  // ---------- live-sync ---------------------------------------------------------

  // Aanroepen na elke succesvolle docStore.flush(). Synchroniseert alle
  // live-publicaties van het huidige document. Geen upload per muisbeweging:
  // flush is de enige trigger en alleen als er daadwerkelijk opgeslagen is.
  async syncAfterSave() {
    const docId = this.localDocId
    if (!docId) return
    const pubs = pubsFor(docId).filter((p) => p.mode === 'live')
    for (const pub of pubs) {
      if (pub.syncing) { pub.pending = true; continue }
      await this._syncOne(docId, pub)
    }
  }

  async _syncOne(localDocId, pub) {
    const shareDocId = pub.share_doc_id
    if (this._syncing.has(shareDocId)) return
    this._syncing.add(shareDocId)
    updatePub(localDocId, shareDocId, { syncing: true, last_sync_error: null })
    try {
      const { json } = await canonicalFor(this.docStore)
      let out = await shareApi({
        action: 'save_live',
        doc_id: shareDocId,
        content_b64: b64encode(json),
        base_version: Number(pub.version) || 1,
      })
      // conflic-versie (409/versie-mismatch):VERSie ophalen via list en
      // één keer opnieuw proberen — parallelle publish zelden.
      if (!out.ok && /version|conflict|409/i.test(String(out.code) + ' ' + String(out.message))) {
        const lst = await shareApi({ action: 'list' })
        const fresh = (lst.data || []).find((e) => String(e?.document?.id) === shareDocId)
        const v = Number(fresh?.document?.current_version)
        if (v) {
          updatePub(localDocId, shareDocId, { version: v })
          out = await shareApi({
            action: 'save_live', doc_id: shareDocId,
            content_b64: b64encode(json), base_version: v,
          })
        }
      }
      if (out.ok) {
        const v = Number(out.data?.current_version ?? out.data?.document?.current_version)
        updatePub(localDocId, shareDocId, {
          version: v || (Number(pub.version) || 1) + 1,
          last_sync_at: new Date().toISOString(),
          last_sync_error: null,
          syncing: false, pending: false,
        })
      } else {
        updatePub(localDocId, shareDocId, {
          last_sync_at: new Date().toISOString(),
          last_sync_error: out.message || out.code || 'sync mislukt',
          syncing: false,
          pending: !!pub.pending,
        })
      }
    } catch (e) {
      updatePub(localDocId, shareDocId, {
        last_sync_at: new Date().toISOString(),
        last_sync_error: e?.message || String(e),
        syncing: false, pending: !!pub.pending,
      })
    } finally {
      this._syncing.delete(shareDocId)
      const after = pubsFor(localDocId).find((p) => p.share_doc_id === shareDocId)
      if (after?.pending) {
        updatePub(localDocId, shareDocId, { pending: false })
        this._syncOne(localDocId, { ...after, pending: false })
      }
    }
  }

  // Opstart-/reconnect-hervat: pending synchronisaties opnieuw proberen.
  async resumeSync() {
    const docId = this.localDocId
    if (!docId) return
    for (const pub of pubsFor(docId)) {
      if (pub.mode === 'live' && !pub.syncing) {
        updatePub(docId, pub.share_doc_id, { pending: false })
        await this._syncOne(docId, { ...pub, pending: false })
      }
    }
  }
}

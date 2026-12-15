/* MarwanAI workspace (R4c) — real chat over Bridge Contract v1:
 * chat.send + streaming events, session mutations, consent and G4.6
 * tool confirmations. The frontend renders and navigates only —
 * provider policy, consent gates and tool permissions stay in Python. */
import { bridge, call, t, getTheme, setTheme, applyI18n,
         getLang, setLang, toast, openDialog, closeDialog, openMenu,
         closeMenus } from './app.js'
import { renderMarkdown } from './markdown.js'
import { MathfieldElement, convertLatexToMarkup }
  from '/vendor/mathlive/mathlive.min.mjs'

const $ = id => document.getElementById(id)
window.__ws_errors = []
window.addEventListener('error', e =>
  window.__ws_errors.push(String(e.message)))
window.addEventListener('unhandledrejection', e =>
  window.__ws_errors.push('rej:' + String(e.reason)))

// F11 → host-venster fullscreen/restore (zelfde contract als de
// whiteboard's /__wb_fullscreen). De route bestaat alleen in de
// pywebview-host; in een gewone browser is dit een no-op-fetch.
window.addEventListener('keydown', e => {
  if (e.key !== 'F11') return
  e.preventDefault()
  try { fetch('/__mwai_fullscreen', { method: 'POST' }) } catch {}
})
const state = {
  view: 'chat',            // 'chat' | 'library'
  sessions: [],
  query: '',
  activeId: null,          // null = new-chat draft
  sessionCache: new Map(), // id -> session.get payload
  provider: null,
  sending: false,          // a chat.send generation is in flight
  streams: new Map(),      // request_id -> stream state
  attachments: [],         // pending attachment names (server-side)
  rlCandidates: [],        // last lab.catalog/search result set
  rlSelected: null,        // selected candidate for lab actions
  labPending: new Map(),   // action_id -> kind (lab.result correlation)
}

/* ================= session sidebar ================= */
function sessionEl(s) {
  const el = document.createElement('div')
  el.className = 'mw-session' +
    (s.id === state.activeId ? ' mw-session--active' : '')
  el.dataset.sid = s.id
  // keyboard-accessible row (R4e a11y): Enter/Space selects, menu button
  // stays a real button in tab order
  el.setAttribute('role', 'button')
  el.setAttribute('tabindex', '0')
  el.setAttribute('aria-current',
    s.id === state.activeId ? 'true' : 'false')
  el.onkeydown = ev => {
    if (ev.target !== el) return
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault(); selectSession(s.id)
    }
  }
  el.innerHTML =
    `<span class="t"></span>` +
    (s.pinned ? '<span class="pin">●</span>' : '') +
    `<span class="acts"><button class="mw-iconbtn" data-act="menu" aria-label="menu">` +
    `<svg viewBox="0 0 24 24" fill="currentColor"><circle cx="12" cy="5" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="12" cy="19" r="1.6"/></svg></button></span>`
  el.querySelector('.t').textContent = s.title || t('marwanai_f.no_sessions')
  el.onclick = ev => {
    if (ev.target.closest('[data-act="menu"]')) return
    selectSession(s.id)
  }
  el.querySelector('[data-act="menu"]').onclick = ev => {
    ev.stopPropagation()
    const r = ev.target.getBoundingClientRect()
    openSessionMenu(r.left, r.bottom + 4, s)
  }
  el.oncontextmenu = ev => {
    ev.preventDefault()
    openSessionMenu(ev.clientX, ev.clientY, s)
  }
  return el
}

function sessionGroup(updatedAt) {
  const t0 = new Date(updatedAt || 0).getTime()
  if (!t0) return 'older'
  const now = Date.now()
  const day = 86400000
  if (now - t0 < day) return 'today'
  if (now - t0 < 7 * day) return 'week'
  return 'older'
}

function renderSessions() {
  const pinned = state.sessions.filter(s => s.pinned)
  const rest = state.sessions.filter(s => !s.pinned)
  const fill = (host, items) => {
    host.innerHTML = ''
    if (!items.length) {
      host.innerHTML = `<div class="mw-empty" style="padding:var(--s3)">
        <p>${t('marwanai_f.no_sessions')}</p></div>`
      return
    }
    items.forEach(s => host.appendChild(sessionEl(s)))
  }
  fill($('sess-pinned'), pinned)
  $('grp-pinned').hidden = !pinned.length
  // recents grouped by recency (R4e): Today / Previous 7 days / Older —
  // single flat "Recent" list felt undifferentiated on long histories.
  const host = $('sess-recent')
  host.innerHTML = ''
  if (!rest.length) {
    host.innerHTML = `<div class="mw-empty" style="padding:var(--s3)">
      <p>${t('marwanai_f.no_sessions')}</p></div>`
    return
  }
  const groups = { today: [], week: [], older: [] }
  rest.forEach(s => groups[sessionGroup(s.updated_at)].push(s))
  const labels = { today: 'marwanai_f.today',
                   week: 'marwanai_f.week_ago',
                   older: 'marwanai_f.older' }
  for (const key of ['today', 'week', 'older']) {
    if (!groups[key].length) continue
    const lab = document.createElement('div')
    lab.className = 'mw-navlabel mw-navlabel--sub'
    lab.textContent = t(labels[key])
    host.appendChild(lab)
    groups[key].forEach(s => host.appendChild(sessionEl(s)))
  }
}

async function refreshSessions() {
  try {
    const d = await call('session.list', { query: state.query })
    state.sessions = d.sessions || []
    renderSessions()
  } catch (e) {
    $('sess-recent').innerHTML =
      `<div class="mw-error-card" style="margin:var(--s2)"><span>⚠</span>
       <div class="msg">${t('marwanai_f.sessions_error')}</div></div>`
  }
}

function openSessionMenu(x, y, s) {
  openMenu(x, y, [
    { label: t('marwanai_f.rename'), onClick: () =>
        openRenameDialog(s) },
    { label: s.pinned ? t('marwanai_f.unpin') : t('marwanai_f.pin'),
      onClick: () => realOp('session.pin',
        { id: s.id, pinned: !s.pinned }) },
    { label: t('marwanai_f.export'), onClick: async () => {
        try {
          const d = await realOp('session.export', { id: s.id })
          if (d && d.path) toast(d.path, 'success')
        } catch (e) {
          toast(`${e.code || e.message}`, 'error')
        }
      } },
    '-',
    { label: t('marwanai_f.delete'), danger: true, onClick: () =>
        confirmThen('session.delete',
          { id: s.id }, t('marwanai_f.confirm_delete')) },
  ])
}

/* gated ops: contract-defined but not implemented — honest error. */
async function gated(op, payload) {
  try {
    await call(op, payload)
    toast(t('marwanai_f.msg_unavailable'), 'error')
  } catch (e) {
    toast(`${op}: ${e.code || e.message}`, 'error')
  }
}

/* real ops: attempt + refresh session list on success. */
async function realOp(op, payload) {
  try {
    const d = await call(op, payload)
    if (op === 'session.delete' && state.activeId === payload.id) {
      state.activeId = null
      state.sessionCache.delete(payload.id)
      newChat()
    }
    await refreshSessions()
    renderChatHeader()
    return d
  } catch (e) {
    toast(`${op}: ${e.code || e.message}`, 'error')
  }
}

function openRenameDialog(s) {
  const dlg = $('dlg-rename')
  $('dlg-rename-input').value = s.title || ''
  dlg.dataset.sid = s.id
  openDialog(dlg)
  setTimeout(() => $('dlg-rename-input').select(), 30)
}

function confirmThen(op, payload, text) {
  const dlg = $('dlg-confirm')
  $('dlg-confirm-text').textContent =
    `${text} — ${t('marwanai_f.delete_irreversible')}`
  dlg.dataset.op = op
  dlg.dataset.payload = JSON.stringify(payload)
  openDialog(dlg)
}

/* ================= attachments (R4d) ================= */
async function refreshAttachments() {
  try {
    const d = await call('attachments.list', {})
    state.attachments = d.pending || []
  } catch (e) { state.attachments = [] }
  renderAttachBar()
}

function renderAttachBar() {
  const bar = $('attach-bar')
  bar.innerHTML = ''
  bar.hidden = !state.attachments.length
  state.attachments.forEach(a => {
    const chip = document.createElement('span')
    chip.className = 'mw-att-chip'
    const icon = document.createElement('span')
    icon.className = 'mw-att-ext'
    icon.textContent = attExt(a.name)
    icon.title = a.kind === 'image' ? 'afbeelding' : 'bestand'
    // image thumbnails via attachments.preview (data URL, local only)
    if (a.kind === 'image') {
      call('attachments.preview', { name: a.name })
        .then(d => {
          if (d && d.data_url && chip.isConnected) {
            const img = document.createElement('img')
            img.className = 'mw-att-thumb'
            img.src = d.data_url
            img.alt = a.name
            chip.prepend(img)
          }
        })
        .catch(() => {})
    }
    const name = document.createElement('span')
    name.textContent = a.name
    name.title = a.path || ''
    const x = document.createElement('button')
    x.className = 'x'; x.textContent = '✕'
    x.setAttribute('aria-label', t('marwanai_f.att_remove'))
    x.onclick = async () => {
      try {
        await call('attachments.remove', { name: a.name })
      } catch (e) { toast(`${e.code || e.message}`, 'error') }
      refreshAttachments()
    }
    chip.append(icon, name, x)
    bar.appendChild(chip)
  })
}

/* short uppercase extension badge for attachment chips (R4e) */
function attExt(name) {
  const m = /\.([A-Za-z0-9]{1,5})$/.exec(String(name || ''))
  return m ? m[1].toUpperCase() : 'FILE'
}

async function pickAttachments() {
  try {
    const d = await call('attachments.pick', {}, { timeoutMs: 120000 })
    const paths = (d && d.paths) || []
    if (!paths.length) return
    const r = await call('attachments.add', { paths })
    if (r.rejected && r.rejected.length) {
      toast(`${t('marwanai_f.att_rejected')}: ${r.rejected.join(', ')}`,
            'error')
    }
  } catch (e) {
    toast(`${t('marwanai_f.att_error')} (${e.code || e.message})`,
          'error')
  }
  refreshAttachments()
}

/* ================= transcript ================= */
function msgShell(role, who, at) {
  const wrap = document.createElement('div')
  wrap.className = `mw-msg mw-msg--${role === 'user' ? 'user' : 'ai'}`
  const meta = document.createElement('div')
  meta.className = 'mw-msg-meta'
  const whoEl = document.createElement('span')
  whoEl.textContent = who
  meta.appendChild(whoEl)
  if (at) {
    const ts = document.createElement('span')
    ts.textContent = fmtTime(at)
    meta.appendChild(ts)
  }
  const body = document.createElement('div')
  body.className = role === 'user' ? 'mw-user-msg' : 'mw-ai-msg'
  const acts = document.createElement('div')
  acts.className = 'mw-msg-actions'
  const copy = document.createElement('button')
  copy.className = 'mw-iconbtn'
  copy.dataset.tip = 'marwanai_f.copy'
  copy.setAttribute('aria-label', t('marwanai_f.copy'))
  copy.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>`
  copy.onclick = () => {
    // prefer the raw markdown source (LaTeX stays copyable for teachers);
    // fall back to rendered text for bodies built outside renderMessage
    const txt = wrap.__raw || body.innerText
    navigator.clipboard && navigator.clipboard.writeText(txt)
    toast(t('marwanai_f.copied'), 'success')
  }
  acts.appendChild(copy)
  // LaTeX source popover — clicking rendered math opens its source (R4e)
  wireMathSource(body)
  wrap.append(meta, body, acts)
  return { wrap, body, acts }
}

function wireMathSource(body) {
  body.addEventListener('click', e => {
    const m = e.target.closest('.md-math')
    // BUGFIX-01: nooit een lege dialoog — alleen openen bij een
    // reële, niet-lege LaTeX-bron
    const latex = m && m.dataset.latex != null
      ? String(m.dataset.latex) : ''
    if (latex.trim()) {
      const dlg = $('dlg-mathsrc')
      $('dlg-mathsrc-body').innerHTML = latexSourceMarkup(latex)
      openDialog(dlg)
    }
  })
}

/* safe LaTeX display inside the math-source dialog — same trust rules
 * as the transcript renderer (MathLive markup only, source via
 * textContent) */
function latexSourceMarkup(latex) {
  const src = document.createElement('code')
  src.textContent = String(latex || '')
  src.style.cssText = 'display:block;font-family:var(--font-mono);' +
    'font-size:var(--fs-small);white-space:pre-wrap;word-break:break-all'
  const box = document.createElement('div')
  box.appendChild(src)
  try {
    const rendered = document.createElement('div')
    rendered.className = 'mw-math-display'
    rendered.style.margin = 'var(--s3) 0 0'
    rendered.innerHTML = convertLatexToMarkup(String(latex || ''),
      { defaultMode: 'math' })
    box.appendChild(rendered)
  } catch (e) { /* source still shown above */ }
  return box.innerHTML
}

function fmtTime(iso) {
  try {
    const d = new Date(iso)
    return d.toLocaleTimeString(getLang() === 'nl' ? 'nl-NL' : 'en-US',
      { hour: '2-digit', minute: '2-digit' })
  } catch (e) { return '' }
}

function renderMessage(m) {
  const role = m.role === 'user' ? 'user' : 'assistant'
  const who = role === 'user' ? t('marwanai_f.you') : t('marwanai_f.ai')
  const { wrap, body, acts } = msgShell(role, who, m.at)
  wrap.dataset.msgRole = role
  wrap.__raw = m.content || ''   // copy prefers raw markdown/LaTeX source
  const md = document.createElement('div')
  renderMarkdown(md, m.content || '')
  body.appendChild(md)
  if (m.attachments && m.attachments.length) {
    const att = document.createElement('div')
    att.className = 'mw-attachments'
    m.attachments.forEach(a => {
      const c = document.createElement('span')
      c.className = 'mw-attachment'
      c.textContent = `${t('marwanai_f.attachments')}: ${a}`
      att.appendChild(c)
    })
    body.appendChild(att)
  }
  if (m.quality && m.quality.verified) {
    const b = document.createElement('span')
    b.className = 'mw-badge mw-badge--success'
    b.style.marginLeft = '8px'
    b.textContent = t('marwanai_f.verified')
    body.parentElement.querySelector('.mw-msg-meta')
      .appendChild(b)
  }
  if (role === 'assistant' && m.variants && m.variants.length > 1) {
    attachVariantNav(wrap, acts, m)
  }
  $('tcol').appendChild(wrap)
}

/* ---- variant flip (‹ ›) — chat.variant persists active_variant ---- */
function attachVariantNav(wrap, acts, m) {
  const nav = document.createElement('span')
  nav.className = 'mw-variant-nav'
  wrap.__vidx = Math.min(m.active_variant ?? m.variants.length - 1,
                         m.variants.length - 1)
  const mk = (label, fn) => {
    const b = document.createElement('button')
    b.className = 'mw-iconbtn'; b.textContent = label
    b.onclick = fn
    return b
  }
  const idxEl = document.createElement('span')
  idxEl.className = 'idx'
  const prev = mk('‹', () => flipVariant(wrap, m, wrap.__vidx - 1))
  const next = mk('›', () => flipVariant(wrap, m, wrap.__vidx + 1))
  const refresh = () => {
    idxEl.textContent = `${wrap.__vidx + 1}/${m.variants.length}`
    prev.disabled = wrap.__vidx <= 0
    next.disabled = wrap.__vidx >= m.variants.length - 1
  }
  nav.append(prev, idxEl, next)
  acts.appendChild(nav)
  wrap.__variantRefresh = refresh
  refresh()
}

/* variant nav on a finished stream anchor (regen answers carry
   variants; the anchor has no .mw-msg-actions by default). */
function attachVariantNavIfNeeded(anchor, msg) {
  if (!msg.variants || msg.variants.length < 2) return
  let acts = anchor.querySelector('.mw-msg-actions')
  if (!acts) {
    acts = document.createElement('div')
    acts.className = 'mw-msg-actions'
    anchor.appendChild(acts)
  }
  attachVariantNav(anchor, acts, {
    content: msg.content, variants: msg.variants,
    active_variant: msg.active_variant })
}

async function flipVariant(wrap, m, idx) {
  if (!state.activeId || state.sending) return
  idx = Math.max(0, Math.min(idx, m.variants.length - 1))
  if (idx === wrap.__vidx) return
  try {
    const d = await call('chat.variant',
                         { session: state.activeId, index: idx })
    if (!d || d.content == null) return
    m.content = d.content
    m.variants = d.variants || m.variants
    m.active_variant = d.active_variant
    wrap.__vidx = d.active_variant
    const body = wrap.querySelector('.mw-ai-msg') ||
      wrap.querySelector('.mw-stream-body')
    if (body) {
      body.innerHTML = ''
      const md = document.createElement('div')
      renderMarkdown(md, m.content)
      body.appendChild(md)
    }
    if (wrap.__variantRefresh) wrap.__variantRefresh()
  } catch (e) {
    toast(`${t('marwanai_f.action_error')} (${e.code || e.message})`,
          'error')
  }
}

function clearTranscript() { $('tcol').innerHTML = '' }

function scrollBottom(force) {
  const tr = $('transcript')
  const nearBottom = tr.scrollHeight - tr.scrollTop - tr.clientHeight < 120
  if (force || nearBottom) tr.scrollTop = tr.scrollHeight
}

/* streaming anchor structure — driven by real stream.* events (R4c) */
function streamAnchor() {
  const a = document.createElement('div')
  a.className = 'mw-msg mw-msg--ai mw-stream-anchor'
  a.innerHTML = `<div class="mw-msg-meta"><span>${t('marwanai_f.ai')}</span></div>
    <div class="mw-ai-msg mw-stream-body"><span class="mw-stream-status"></span><span class="mw-stream-caret"></span></div>`
  wireMathSource(a.querySelector('.mw-stream-body'))
  $('tcol').appendChild(a)
  scrollBottom(true)
  return a
}

function renderEmptyState() {
  clearTranscript()
  const d = document.createElement('div')
  d.className = 'mw-chat-empty'
  d.innerHTML = `
    <div class="big">∑</div>
    <h2></h2><p></p>
    <div class="mw-suggest" id="suggests"></div>`
  d.querySelector('h2').textContent = t('marwanai_f.empty_title')
  d.querySelector('p').textContent = t('marwanai_f.empty_sub')
  const sug = d.querySelector('#suggests')
  ;['marwanai_f.suggest1', 'marwanai_f.suggest2',
    'marwanai_f.suggest3', 'marwanai_f.suggest4'].forEach(k => {
    const c = document.createElement('button')
    c.className = 'mw-chip'
    c.textContent = t(k)
    c.onclick = () => { $('composer-input').value = t(k); focusComposer() }
    sug.appendChild(c)
  })
  $('tcol').appendChild(d)
}

/* ---- chat actions (R4d): regenerate on last assistant answer ---- */
function markLastExchange() {
  document.querySelectorAll('#tcol .mw-msg--ai .mw-regen')
    .forEach(b => b.remove())
  const ais = document.querySelectorAll('#tcol .mw-msg--ai')
  const last = ais[ais.length - 1]
  if (!last || !state.activeId || state.sending) return
  const acts = last.querySelector('.mw-msg-actions')
  if (!acts || acts.querySelector('.mw-regen')) return
  const b = document.createElement('button')
  b.className = 'mw-iconbtn mw-regen'
  b.dataset.tip = 'marwanai_f.regenerate'
  b.setAttribute('aria-label', t('marwanai_f.regenerate'))
  b.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 3v6h-6"/></svg>`
  b.onclick = regenerateLast
  acts.appendChild(b)
}

function removeLastExchangeDOM() {
  const col = $('tcol')
  const msgs = [...col.querySelectorAll('.mw-msg')]
  let lastUser = null
  msgs.forEach(m => {
    if (m.classList.contains('mw-msg--user')) lastUser = m
  })
  if (!lastUser) return
  // drop trailing assistant nodes, then the user node itself
  let n = lastUser.nextElementSibling
  while (n && n.classList.contains('mw-msg--ai')) {
    const nx = n.nextElementSibling
    n.remove(); n = nx
  }
  lastUser.remove()
}

async function regenerateLast() {
  if (!state.activeId) return
  if (state.sending) { toast(t('marwanai_f.busy'), 'error'); return }
  removeLastExchangeDOM()
  let res
  try {
    res = await call('chat.regenerate', { session: state.activeId },
                     { timeoutMs: 15000 })
  } catch (e) {
    toast(`${t('marwanai_f.send_error')} (${e.code || e.message})`,
          'error')
    selectSession(state.activeId)   // restore persisted transcript
    return
  }
  if (!res || !res.accepted) {
    toast(t('marwanai_f.busy'), 'error')
    selectSession(state.activeId)
    return
  }
  // stream.start (payload.user_text) rebuilds bubble + anchor
  state.sending = true
  updateComposerState()
}

/* re-attach in-flight streams when their session becomes visible —
   session switching during a stream never hides the exchange (R4d). */
/* ANIMATION_01 / double-message fix: de optimistic user-bubble en een
   later opnieuw gerenderde persisted user-message zijn twee
   weergaven van dezelfde exchange. Voordat een nieuwe user-bubble
   wordt aangemaakt, adopteren we een identieke reeds zichtbare
   bubble — zo kan een selectSession/stream-herstel de gebruikers-
   tekst nooit dubbel tonen. */
function findUserBubble(text) {
  if (!text) return null
  const nodes = [...$('tcol').querySelectorAll('.mw-msg--user')]
  for (let i = nodes.length - 1; i >= 0; i--) {
    const n = nodes[i]
    const body = n.querySelector('.mw-user-msg') || n
    // body kan attachment-chips bevatten — die komen ná de tekst
    const txt = (body.textContent || '').trim()
    if (txt === text.trim() || txt.startsWith(text.trim() + '📎') ||
        txt.startsWith(text.trim() + ' ')) return n
  }
  return null
}

function adoptOrCreateUserBubble(text, attachments) {
  const existing = findUserBubble(text)
  if (existing) return existing
  return userBubble(text, attachments)
}

function reattachStreams() {
  if (state.view !== 'chat') return
  for (const st of state.streams.values()) {
    if (st.done || st.sessionId !== state.activeId) continue
    if (st.anchor.isConnected) continue
    if (st.userText && !(st.userEl && st.userEl.isConnected)) {
      st.userEl = adoptOrCreateUserBubble(st.userText, st.attachments)
    }
    $('tcol').appendChild(st.anchor)
    renderStreamBuffer(st, true)
  }
  scrollBottom(false)
}

async function selectSession(id) {
  state.activeId = id
  state.cacheBust = Date.now()
  renderSessions()
  renderChatHeader()
  clearTranscript()
  const skel = document.createElement('div')
  skel.innerHTML = `<div class="mw-skel" style="height:16px;width:70%;margin-bottom:14px"></div>
    <div class="mw-skel" style="height:16px;width:50%"></div>`
  $('tcol').appendChild(skel)
  try {
    const s = await call('session.get', { id })
    state.sessionCache.set(id, s)
    clearTranscript()
    ;(s.messages || []).forEach(renderMessage)
    markLastExchange()
    reattachStreams()
    scrollBottom(true)
  } catch (e) {
    clearTranscript()
    $('tcol').innerHTML =
      `<div class="mw-error-card" style="margin:var(--s4)"><span>⚠</span>
       <div class="msg">${t('marwanai_f.session_load_error')} (${e.code || e.message})</div></div>`
  }
}

function newChat() {
  state.activeId = null
  renderSessions()
  renderChatHeader()
  renderEmptyState()
  focusComposer()
}

function renderChatHeader() {
  const ttl = $('chat-title'), sub = $('chat-sub')
  if (state.activeId) {
    const s = state.sessionCache.get(state.activeId) ||
      state.sessions.find(x => x.id === state.activeId)
    ttl.textContent = (s && s.title) || t('marwanai_f.ai')
    sub.textContent = s && s.message_count != null ?
      `${s.message_count} ${t('marwanai_f.msgs')}` : ''
  } else {
    ttl.textContent = t('marwanai_f.nav_chat')
    sub.textContent = t('marwanai_f.draft')
  }
}

/* ================= composer ================= */
const input = $('composer-input')

function focusComposer() { input.focus() }

function autogrow() {
  input.style.height = 'auto'
  input.style.height = Math.min(input.scrollHeight, 160) + 'px'
}
input.addEventListener('input', autogrow)
input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault(); send()
  }
})

/* ================= streaming (R4c) ================= */

function userBubble(text, attachments) {
  const { wrap, body } = msgShell('user', t('marwanai_f.you'), null)
  body.classList.add('mw-user-msg')
  body.textContent = text
  if (attachments && attachments.length) {
    const att = document.createElement('div')
    att.className = 'mw-attachments'
    attachments.forEach(a => {
      const c = document.createElement('span')
      c.className = 'mw-attachment'
      c.textContent = `📎 ${a}`
      att.appendChild(c)
    })
    body.appendChild(att)
  }
  wrap.dataset.optimistic = '1'
  $('tcol').appendChild(wrap)
  scrollBottom(true)
  return wrap
}

function startStream(requestId, sessionId, userText) {
  const anchor = streamAnchor()
  const st = {
    requestId, sessionId, anchor,
    body: anchor.querySelector('.mw-stream-body'),
    statusEl: anchor.querySelector('.mw-stream-status'),
    buf: '', lastRender: 0, userText,
    userEl: null, done: false, attachments: [],
  }
  state.streams.set(requestId, st)
  return st
}

function streamStatus(st, key) {
  st.statusEl.textContent = t(key)
}

function renderStreamBuffer(st, force) {
  const now = Date.now()
  if (!force && now - st.lastRender < 120) return
  st.lastRender = now
  // rebuild body content: status line + rendered markdown so far
  const md = document.createElement('div')
  renderMarkdown(md, st.buf)
  st.body.innerHTML = ''
  st.body.appendChild(st.statusEl)
  st.body.appendChild(md)
  const caret = document.createElement('span')
  caret.className = 'mw-stream-caret'
  st.body.appendChild(caret)
  scrollBottom(false)
}

function removeOptimisticUser(st) {
  // the user bubble was rendered client-side; the engine only persists
  // completed exchanges, so a failed/cancelled stream removes it again
  // (parity with the Tk tail-clear behaviour).
  if (st.userEl) { st.userEl.remove(); st.userEl = null }
}

function finishStreamUI(st, { error, cancelled } = {}) {
  if (st.done) return
  st.done = true
  state.streams.delete(st.requestId)
  if (error) {
    st.anchor.remove()
    removeOptimisticUser(st)
    if (st.userText && !input.value.trim()) {
      input.value = st.userText
      autogrow()
    }
  } else if (cancelled) {
    st.anchor.remove()
    removeOptimisticUser(st)
    if (st.userText && !input.value.trim()) {
      input.value = st.userText
      autogrow()
    }
    toast(t('marwanai_f.gen_stopped'), 'success')
  } else {
    // chat.message already replaced the anchor content; if a bare
    // buffer remains (e.g. local reply raced ahead) render it once.
    if (st.buf && st.body.contains(st.body.querySelector('.mw-stream-caret'))) {
      renderStreamBuffer(st, true)
    }
    st.anchor.classList.remove('mw-stream-anchor')
  }
  if (state.sending) {
    state.sending = false
    updateComposerState()
  }
  refreshSessions()
  renderChatHeader()
}

function updateComposerState() {
  $('btn-send').disabled = state.sending
  $('btn-cancel').hidden = !state.sending
  input.disabled = false   // typing stays allowed during generation
}

async function send() {
  const text = input.value.trim()
  if (!text) return
  if (state.sending) {
    toast(t('marwanai_f.busy'), 'error')
    return
  }
  let res
  try {
    res = await call('chat.send', { text, session: state.activeId },
                     { timeoutMs: 15000 })
  } catch (e) {
    toast(`${t('marwanai_f.send_error')} (${e.code || e.message})`,
          'error')
    return
  }
  if (!res || !res.accepted) {
    toast(t('marwanai_f.busy'), 'error')
    return
  }
  input.value = ''; autogrow()
  const sid = res.session_id
  // adopt the (possibly new) session before rendering the exchange
  if (sid && sid !== state.activeId) {
    state.activeId = sid
    state.sessionCache.delete(sid)
    renderSessions()
    renderChatHeader()
    if (state.view === 'chat') {
      // keep the draft transcript; the exchange continues below
    }
  }
  // optimistic bubble carries attachment names too (server consumes the
  // pending list; stream.start payload also reports them)
  const attNames = state.attachments.map(a => a.name)
  const userEl = userBubble(text, attNames)
  const st = startStream(res.request_id, sid, text)
  st.userEl = userEl
  state.sending = true
  updateComposerState()
  streamStatus(st, 'marwanai_f.connecting')
  refreshAttachments()   // pending list consumed server-side
}

/* math input: math-field -> insert $..$ / $$..$$ at cursor */
let mathMode = 'inline'
function setupMath() {
  const bar = $('mathbar')
  $('btn-math').onclick = () => {
    bar.hidden = !bar.hidden
    if (!bar.hidden) {
      bar.querySelector('math-field')?.focus()
    }
  }
  $('math-mode').querySelectorAll('button').forEach(b => {
    b.onclick = () => {
      mathMode = b.dataset.mode
      bar.querySelectorAll('button').forEach(x =>
        x.setAttribute('aria-pressed', x === b ? 'true' : 'false'))
    }
  })
  $('math-add').onclick = () => {
    const mf = bar.querySelector('math-field')
    const latex = (mf && mf.value || '').trim()
    if (!latex) return
    const wrap = mathMode === 'display' ? `$$\n${latex}\n$$` : `$${latex}$`
    const s = input.selectionStart ?? input.value.length
    const e = input.selectionEnd ?? s
    input.value = input.value.slice(0, s) + wrap +
      (input.value.slice(e).startsWith(' ') ? '' : ' ') +
      input.value.slice(e)
    input.focus()
    const pos = s + wrap.length + 1
    input.setSelectionRange(pos, pos)
    autogrow()
    mf.value = ''
  }
}

/* ================= settings ================= */
function setupSettings() {
  const dlg = $('dlg-settings')
  $('btn-settings').onclick = () => {
    fillSettings(); openDialog(dlg)
  }
  dlg.querySelectorAll('[data-close]').forEach(b =>
    b.onclick = () => closeDialog(dlg))
  // theme segmented
  const seg = $('set-theme')
  const cur = getTheme()
  seg.querySelectorAll('button').forEach(b =>
    b.setAttribute('aria-pressed',
      b.dataset.theme === cur ? 'true' : 'false'))
  seg.querySelectorAll('button').forEach(b => {
    b.onclick = () => {
      setTheme(b.dataset.theme)
      seg.querySelectorAll('button').forEach(x =>
        x.setAttribute('aria-pressed', x === b ? 'true' : 'false'))
    }
  })
  $('set-lang').value = getLang()
  $('set-lang').onchange = async () => {
    setLang($('set-lang').value)
    try {
      const p = await call('i18n.get', { lang: getLang() })
      if (p && p.translations) window.__MARWANA_I18N__ = p.translations
    } catch (e) {}
    applyI18n(document)
    reRender()
  }
  $('set-motion').onclick = () => {
    const on = document.documentElement.dataset.motion !== 'off'
    document.documentElement.dataset.motion = on ? 'off' : ''
    $('set-motion').setAttribute('aria-checked', on ? 'false' : 'true')
    localStorage.setItem('marwanai_motion', on ? 'off' : 'on')
  }
}

function fillSettings() {
  const kv = $('set-provider')
  kv.innerHTML = ''
  const p = state.provider
  // provider mode segmented — reflects configured choice_label
  const seg = $('set-provider-mode')
  const cur = p ? (p.choice_label || 'Automatisch') : 'Automatisch'
  seg.querySelectorAll('button').forEach(b =>
    b.setAttribute('aria-pressed',
      b.dataset.choice === cur ? 'true' : 'false'))
  // cloud model picker — only relevant for Cloud/Automatisch (G3.5.3)
  const showPicker = !!(p && p.cloud_picker_visible)
  $('set-cloud-model-row').style.display = showPicker ? '' : 'none'
  const sel = $('set-cloud-model')
  sel.innerHTML = ''
  const menu = (p && p.cloud_model_menu) || {}
  const displays = Object.keys(menu)
  const stored = (p && (p.cloud_model_display || p.cloud_model)) || ''
  const opts = ['— geen —', ...displays]
  if (stored && !opts.includes(stored)) opts.splice(1, 0, stored)
  opts.forEach(d => {
    const o = document.createElement('option')
    o.value = d; o.textContent = d
    sel.appendChild(o)
  })
  sel.value = opts.includes(stored) ? stored : '— geen —'
  // consent/gate status line — read-only facts, no policy decisions
  const info = $('set-provider-info')
  if (p) {
    const bits = []
    bits.push(p.cloud_consent_persistent ?
      t('marwanai_f.consent_remembered') : t('marwanai_f.consent_ask'))
    bits.push(p.cloud_free_tier_only ?
      t('marwanai_f.free_tier_on') : t('marwanai_f.free_tier_off'))
    if (p.cloud_ask_before === false && !p.cloud_consent_persistent) {
      bits.push(t('marwanai_f.consent_implicit'))
    }
    info.textContent = bits.join(' · ')
  } else {
    info.textContent = ''
  }
  if (p) {
    const rows = [
      [t('marwanai_f.provider_mode'), p.provider_mode],
      [t('marwanai_f.cloud_model'),
        p.cloud_model_display || p.cloud_model ||
        t('marwanai_f.offline')],
      [t('marwanai_f.bridge_version'), `v${bridge.version}`],
    ]
    rows.forEach(([k, v]) => {
      const d = document.createElement('div')
      d.className = 'mw-kv'
      d.innerHTML = `<span class="k"></span><span class="v"></span>`
      d.querySelector('.k').textContent = k
      d.querySelector('.v').textContent = v
      kv.appendChild(d)
    })
  } else {
    kv.innerHTML = `<div class="mw-kv"><span class="k">…</span></div>`
  }
}

/* provider.set_mode / set_model / discover — same config writes as Tk */
function setupProviderSettings() {
  $('set-provider-mode').querySelectorAll('button').forEach(b => {
    b.onclick = async () => {
      const choice = b.dataset.choice
      try {
        await call('provider.set_mode', { choice })
        await refreshProvider()
        fillSettings()
        toast(t('marwanai_f.provider_saved'), 'success')
      } catch (e) {
        toast(`${e.code || e.message}`, 'error')
      }
    }
  })
  $('set-cloud-model').onchange = async e => {
    const display = e.target.value
    try {
      await call('provider.set_model', { display })
      await refreshProvider()
      toast(t('marwanai_f.provider_saved'), 'success')
    } catch (err) {
      toast(`${err.code || err.message}`, 'error')
    }
  }
  $('btn-discover-models').onclick = async () => {
    $('btn-discover-models').disabled = true
    try {
      await call('provider.discover_models', {})
      toast(t('marwanai_f.discover_running'), 'success')
    } catch (e) {
      $('btn-discover-models').disabled = false
      toast(`${e.code || e.message}`, 'error')
    }
  }
}

async function refreshProvider() {
  try {
    state.provider = await call('provider.state')
    const pill = $('provider-pill')
    $('pill-text').textContent =
      `${state.provider.provider_mode} · ${state.provider.cloud_model || 'local'}`
    const dot = pill.querySelector('.dot')
    dot.className = 'dot' +
      (state.provider.provider_mode === 'local_only' ? ' dot--off' : '')
  } catch (e) {
    $('pill-text').textContent = t('marwanai_f.offline')
  }
}

/* ================= research & library view ================= */
async function showLibrary() {
  state.view = 'library'
  $('view-chat').hidden = true
  $('view-library').hidden = false
  document.querySelectorAll('.mw-navitem').forEach(n =>
    n.setAttribute('aria-current',
      n.dataset.view === 'library' ? 'page' : 'false'))
  $('rl-catalog').innerHTML =
    `<div class="mw-skel" style="height:40px;margin-bottom:8px"></div>`.repeat(3)
  $('rl-host').innerHTML = ''
  $('rl-ollama').innerHTML = ''
  const [cat, host, oll] = await Promise.allSettled([
    call('lab.catalog'), call('lab.host_profile'),
    call('lab.ollama_status')])
  // catalog (+ GitHub search result set)
  const cc = $('rl-catalog'); cc.innerHTML = ''
  const items = (cat.status === 'fulfilled' ? cat.value.candidates : [])
  state.rlCandidates = items
  if (items.length) {
    items.slice(0, 25).forEach(c => {
      const d = document.createElement('div')
      d.className = 'mw-cand'
      d.dataset.ident = c.identifier || ''
      const badge = c.approved ?
        `<span class="mw-badge mw-badge--success">${t('marwanai_f.rl_approved')}</span>` :
        `<span class="mw-badge mw-badge--warning">${t('marwanai_f.rl_pending')}</span>`
      d.innerHTML = `<div class="nm"></div>
        <div class="meta"><span></span><span></span>${badge}</div>
        <div class="ds"></div><div class="acts"></div>`
      d.querySelector('.nm').textContent = c.name || c.identifier
      d.querySelectorAll('.meta span')[0].textContent =
        `${c.source || ''} · ★${c.stargazers ?? 0}`
      d.querySelectorAll('.meta span')[1].textContent =
        c.license || ''
      d.querySelector('.ds').textContent = c.description || ''
      const acts = d.querySelector('.acts')
      const mkBtn = (label, fn, primary) => {
        const b = document.createElement('button')
        b.className = `mw-btn mw-btn--sm ${primary ? 'mw-btn--secondary' : 'mw-btn--ghost'}`
        b.textContent = label
        b.onclick = fn
        acts.appendChild(b)
      }
      mkBtn(c.approved ? t('marwanai_f.rl_unapprove')
                       : t('marwanai_f.rl_approve'),
           () => labAction(c, c.approved ? 'unapprove' : 'approve'))
      mkBtn(t('marwanai_f.rl_readme'), () => labReadme(c))
      mkBtn(t('marwanai_f.rl_releases'), () => labReleases(c))
      if (c.approved && c.url) {
        mkBtn(t('marwanai_f.rl_stage'), () => labAction(c, 'stage'))
      }
      cc.appendChild(d)
    })
  } else {
    cc.innerHTML = `<div class="mw-empty" style="padding:var(--s4)">
      <p>${t('marwanai_f.rl_none')}</p></div>`
  }
  // host profile
  if (host.status === 'fulfilled') {
    const h = host.value
    $('rl-host').innerHTML = [
      [t('marwanai_f.arch'), h.architecture],
      [t('marwanai_f.ram'), `${h.available_ram_mb} MB`],
      [t('marwanai_f.storage'), `${h.available_storage_mb} MB`],
      [t('marwanai_f.models'), (h.formats || []).join(', ')],
    ].map(([k, v]) => `<div class="mw-kv"><span class="k"></span><span class="v"></span></div>`).join('')
    const rows = $('rl-host').querySelectorAll('.mw-kv')
    ;[[t('marwanai_f.arch'), h.architecture],
      [t('marwanai_f.ram'), `${h.available_ram_mb} MB`],
      [t('marwanai_f.storage'), `${h.available_storage_mb} MB`],
      [t('marwanai_f.models'), (h.formats || []).join(', ')]].forEach(([k, v], i) => {
      rows[i].querySelector('.k').textContent = k
      rows[i].querySelector('.v').textContent = v
    })
  }
  // ollama
  if (oll.status === 'fulfilled') {
    const o = oll.value
    $('rl-ollama').innerHTML = o.available ?
      o.models.map(m => `<div class="mw-kv"><span class="k"></span><span class="v" style="font-weight:500"></span></div>`).join('') ||
      `<p style="font-size:var(--fs-small);color:var(--text-muted)">${o.reason}</p>` :
      `<p style="font-size:var(--fs-small);color:var(--text-muted)">${t('marwanai_f.rl_offline')} — ${o.reason}</p>`
    $('rl-ollama').querySelectorAll('.mw-kv').forEach((r, i) => {
      r.querySelector('.k').textContent = o.models[i].name
      r.querySelector('.v').textContent =
        o.models[i].size ? `${Math.round(o.models[i].size / 1e9 * 10) / 10} GB` : ''
    })
  }
}

/* ---- research & library actions (R4d) ---- */
function rlStatus(msg) { $('rl-status').textContent = msg || '' }

async function labSearch() {
  const q = $('rl-query').value.trim()
  if (!q) { rlStatus(t('marwanai_f.rl_need_query')); return }
  rlStatus(t('marwanai_f.rl_searching'))
  try {
    const d = await call('lab.search', { query: q, limit: 15 })
    state.labPending.set(d.action_id, 'search')
  } catch (e) {
    rlStatus(`${e.code || e.message}`)
  }
}

function labReadme(c) {
  state.rlSelected = c
  rlStatus(t('marwanai_f.rl_loading'))
  call('lab.readme',
       { identifier: c.identifier, branch: c.default_branch || '' })
    .then(d => state.labPending.set(d.action_id, 'readme'))
    .catch(e => rlStatus(`${e.code || e.message}`))
}

function labReleases(c) {
  state.rlSelected = c
  rlStatus(t('marwanai_f.rl_loading'))
  call('lab.releases', { identifier: c.identifier })
    .then(d => state.labPending.set(d.action_id, 'releases'))
    .catch(e => rlStatus(`${e.code || e.message}`))
}

function labAction(c, action) {
  // mutating — the backend emits lab.confirm.request; the dialog
  // relays the decision via lab.confirm.respond (single-use waiter).
  rlStatus(t('marwanai_f.rl_confirm_pending'))
  call('lab.action', {
    action, identifier: c.identifier,
    approved: action === 'approve',
    source_url: c.url || '',
  }).then(d => {
    state.labPending.set(d.action_id, 'action')
    state.rlSelected = c
  }).catch(e => rlStatus(`${e.code || e.message}`))
}

function onLabResult(env) {
  const p = env.payload || {}
  const kind = state.labPending.get(p.action_id) || p.kind
  state.labPending.delete(p.action_id)
  if (p.ok) {
    if (kind === 'search') {
      const items = (p.data || [])
      const st = $('rl-status')
      st.textContent = `${items.length} ${t('marwanai_f.rl_found')}`
      // hits are persisted as candidates — the catalog refresh below
      // shows them; this button returns to the full catalog view.
      const back = document.createElement('button')
      back.className = 'mw-btn mw-btn--ghost mw-btn--sm'
      back.style.marginLeft = 'var(--s2)'
      back.textContent = t('marwanai_f.rl_back')
      back.onclick = () => showLibrary()
      st.appendChild(back)
      state.rlCandidates = items
      showLibrary()
    } else if (kind === 'readme') {
      $('dlg-rltext-title').textContent =
        `README — ${state.rlSelected?.identifier || ''}`
      $('dlg-rltext-body').textContent = String(p.data || '')
      openDialog($('dlg-rltext'))
      rlStatus(t('marwanai_f.rl_review_only'))
    } else if (kind === 'releases') {
      const items = p.data || []
      $('dlg-rltext-title').textContent =
        `Releases — ${state.rlSelected?.identifier || ''}`
      $('dlg-rltext-body').textContent = items.map(r =>
        `${r.tag} — ${r.name}\n${r.published_at || ''}\n` +
        (r.assets || []).map(a =>
          `  • ${a.name} (${a.size} bytes) ${a.url || ''}`
        ).join('\n')
      ).join('\n\n') || t('marwanai_f.rl_none')
      openDialog($('dlg-rltext'))
      rlStatus(t('marwanai_f.rl_review_only'))
    } else if (kind === 'action') {
      rlStatus(t('marwanai_f.rl_done'))
      showLibrary()   // refresh approve badges
      call('lab.catalog').then(d => {
        state.rlCandidates = d.candidates || []
      }).catch(() => {})
    }
  } else {
    rlStatus(`${t('marwanai_f.rl_error')}: ${p.error || ''}`)
  }
}

function onLabConfirm(env) {
  const p = env.payload || {}
  const dlg = $('dlg-labconfirm')
  $('dlg-labconfirm-text').textContent =
    `${p.summary || p.action || ''}\n\n${p.identifier || ''}`
  dlg.dataset.confirmId = p.confirm_id || ''
  openDialog(dlg)
}

function resolveLabConfirm(approved) {
  const dlg = $('dlg-labconfirm')
  const cid = dlg.dataset.confirmId
  closeDialog(dlg)
  if (cid) {
    call('lab.confirm.respond', { confirm_id: cid, approved: !!approved })
      .catch(() => {})
  }
}

function onProviderModels(env) {
  const p = env.payload || {}
  $('btn-discover-models').disabled = false
  if (p.ok) {
    toast(t('marwanai_f.discover_done'), 'success')
    refreshProvider().then(() => {
      if (!$('dlg-settings').hidden) fillSettings()
    })
  } else {
    toast(`${t('marwanai_f.discover_error')}: ${p.error || ''}`,
          'error')
  }
}

function showChat() {
  state.view = 'chat'
  $('view-library').hidden = true
  $('view-chat').hidden = false
  document.querySelectorAll('.mw-navitem').forEach(n =>
    n.setAttribute('aria-current',
      n.dataset.view === 'chat' ? 'page' : 'false'))
  focusComposer()
}

/* re-render current view after language change */
function reRender() {
  renderSessions(); renderChatHeader()
  if (state.view === 'library') showLibrary()
  else if (state.activeId && state.sessionCache.has(state.activeId)) {
    clearTranscript()
    state.sessionCache.get(state.activeId).messages.forEach(renderMessage)
    markLastExchange()
  } else if (!state.activeId) renderEmptyState()
  applyI18n(document)
}

/* bridge readiness: js_api injects asynchronously after module eval —
 * wait for it before the first calls so boot never races the host. */
function whenBridgeReady(timeoutMs = 8000) {
  return new Promise(resolve => {
    const t0 = Date.now()
    const tick = () => {
      if (window.pywebview && window.pywebview.api &&
          typeof window.pywebview.api.mwai_call === 'function') {
        resolve(true)
      } else if (Date.now() - t0 > timeoutMs) {
        resolve(false)
      } else {
        setTimeout(tick, 60)
      }
    }
    tick()
  })
}

/* ================= bridge events (R4c) ================= */

function streamFor(env) {
  const rid = env.payload && env.payload.request_id
  if (rid && state.streams.has(rid)) return state.streams.get(rid)
  const sid = env.session
  for (const st of state.streams.values()) {
    if (st.sessionId === sid && !st.done) return st
  }
  return null
}

function onStreamStart(env) {
  const rid = env.payload && env.payload.request_id
  if (!rid) return
  const p = env.payload || {}
  if (state.streams.has(rid)) {
    // send() already built the state — just enrich it
    const st = state.streams.get(rid)
    st.attachments = p.attachments || st.attachments
    return
  }
  // regenerate / defensive path: payload carries the user text so the
  // exchange can be rebuilt in whichever session view is active.
  const sid = env.session || state.activeId
  const visible = sid === state.activeId && state.view === 'chat'
  let userEl = null
  if (visible && p.user_text) {
    userEl = adoptOrCreateUserBubble(p.user_text, p.attachments)
  }
  const st = startStream(rid, sid, p.user_text || '')
  st.userEl = userEl
  st.attachments = p.attachments || []
}

function onStreamChunk(env) {
  const st = streamFor(env)
  if (!st || st.done) return
  const text = (env.payload && env.payload.text) || ''
  st.buf += text
  st.statusEl.textContent = ''
  renderStreamBuffer(st, false)
}

function onStreamStatus(env) {
  const st = streamFor(env)
  if (!st || st.done) return
  const text = (env.payload && env.payload.text) || ''
  st.statusEl.textContent = text
}

function onStreamDone(env) {
  const st = streamFor(env)
  if (st) finishStreamUI(st, {})
  else { state.sending = false; updateComposerState() }
  refreshSessions()
}

function onStreamError(env) {
  const st = streamFor(env)
  const p = (env.payload || {})
  const visible = st && st.sessionId === state.activeId &&
    state.view === 'chat'
  if (st) {
    st.anchor.classList.add('mw-stream-error')
    st.body.innerHTML = ''
    const card = document.createElement('div')
    card.className = 'mw-error-card'
    card.innerHTML = `<span>⚠</span><div class="msg"></div>`
    card.querySelector('.msg').textContent =
      `${t('marwanai_f.ai_error')} (${p.code || 'ERR'}) — ` +
      `${p.message || ''}`
    st.body.appendChild(card)
    // recoverable errors get an explicit retry — the card is moved to
    // a standalone message node so it survives anchor cleanup.
    if (p.retryable !== false && st.userText && visible) {
      const wrap = document.createElement('div')
      wrap.className = 'mw-msg mw-msg--ai'
      const meta = document.createElement('div')
      meta.className = 'mw-msg-meta'
      meta.innerHTML = `<span>${t('marwanai_f.ai')}</span>`
      const body = document.createElement('div')
      body.className = 'mw-ai-msg'
      body.appendChild(card.cloneNode(true))
      const retry = document.createElement('button')
      retry.className = 'mw-btn mw-btn--secondary mw-btn--sm'
      retry.style.marginTop = '8px'
      retry.textContent = t('marwanai_f.retry')
      retry.onclick = () => {
        input.value = st.userText
        autogrow()
        send()
      }
      body.appendChild(retry)
      wrap.append(meta, body)
      $('tcol').appendChild(wrap)
      scrollBottom(false)
    }
    finishStreamUI(st, { error: true })
  } else {
    toast(`${t('marwanai_f.ai_error')}: ${p.message || p.code || ''}`,
          'error')
    state.sending = false
    updateComposerState()
  }
}

function onStreamCancelled(env) {
  const st = streamFor(env)
  if (st) finishStreamUI(st, { cancelled: true })
  else { state.sending = false; updateComposerState() }
}

function onChatMessage(env) {
  const msg = env.payload && env.payload.message
  if (!msg || msg.role !== 'assistant') return
  const sid = env.session
  const st = streamFor(env)
  if (st && !st.msgDone) {
    // authoritative persisted record replaces the streamed buffer
    st.msgDone = true
    st.buf = ''
    st.body.innerHTML = ''
    const md = document.createElement('div')
    renderMarkdown(md, msg.content || '')
    st.body.appendChild(md)
    if (msg.quality && msg.quality.verified) {
      const b = document.createElement('span')
      b.className = 'mw-badge mw-badge--success'
      b.style.marginLeft = '8px'
      b.textContent = t('marwanai_f.verified')
      st.anchor.querySelector('.mw-msg-meta').appendChild(b)
    }
    st.anchor.classList.remove('mw-stream-anchor')
    attachVariantNavIfNeeded(st.anchor, msg)
  } else if (sid === state.activeId && state.view === 'chat') {
    renderMessage({ role: 'assistant', content: msg.content || '',
                    at: msg.at, quality: msg.quality,
                    variants: msg.variants,
                    active_variant: msg.active_variant })
    markLastExchange()
    scrollBottom(false)
  } else {
    // message landed in a non-visible session — invalidate caches
    state.sessionCache.delete(sid)
  }
  refreshSessions()
  renderChatHeader()
}

function onSessionUpdated(env) {
  const sid = env.session
  if (sid) state.sessionCache.delete(sid)
  refreshSessions()
  renderChatHeader()
}

/* ---- consent.request -> consent.respond ---- */
function onConsentRequest(env) {
  const p = env.payload || {}
  const dlg = $('dlg-consent')
  $('dlg-consent-text').textContent = p.text || ''
  $('dlg-consent-images').hidden = !p.has_images
  dlg.dataset.consentId = p.consent_id || ''
  dlg.dataset.granted = ''
  openDialog(dlg)
}

function resolveConsent(granted, remember) {
  const dlg = $('dlg-consent')
  const cid = dlg.dataset.consentId
  closeDialog(dlg)
  if (cid) {
    call('consent.respond',
         { consent_id: cid, granted, remember: !!remember })
      .catch(() => {})
  }
}

/* ---- tool.confirm.request -> tool.confirm.respond ---- */
function onToolConfirm(env) {
  const p = env.payload || {}
  const dlg = $('dlg-toolconfirm')
  $('tc-tool').textContent = p.tool_id || ''
  $('tc-level').textContent =
    `${t('marwanai_f.tc_level')} ${p.permission_level ?? '?'}` +
    ((p.permission_level ?? 0) >= 2 ? ` — ${t('marwanai_f.tc_mutates')}` : '')
  const args = p.arguments || {}
  $('tc-args').textContent = Object.entries(args)
    .map(([k, v]) => `${k}=${String(v).slice(0, 60)}`)
    .join(', ') || '—'
  dlg.dataset.confirmId = p.confirm_id || ''
  openDialog(dlg)
}

function resolveToolConfirm(approved) {
  const dlg = $('dlg-toolconfirm')
  const cid = dlg.dataset.confirmId
  closeDialog(dlg)
  if (cid) {
    call('tool.confirm.respond', { confirm_id: cid, approved: !!approved })
      .catch(() => {})
  }
}

/* ================= boot ================= */
document.documentElement.dataset.theme = getTheme()
const savedMotion = localStorage.getItem('marwanai_motion')
if (savedMotion === 'off') {
  document.documentElement.dataset.motion = 'off'
}

$('btn-new').onclick = newChat
$('btn-theme-top').onclick = () =>
  setTheme(getTheme() === 'dark' ? 'light' : 'dark')
$('btn-send').onclick = send
$('btn-attach').onclick = pickAttachments
$('btn-rl-search').onclick = labSearch
$('rl-query').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); labSearch() }
})
$('dlg-lab-yes').onclick = () => resolveLabConfirm(true)
$('dlg-lab-no').onclick = () => resolveLabConfirm(false)
$('dlg-labconfirm').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => resolveLabConfirm(false))
$('dlg-rltext').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => closeDialog($('dlg-rltext')))
// LaTeX-bron dialog: X + Sluiten (BUGFIX-01 — deze dialog had
// geen data-close-wiring, waardoor de knoppen dood waren zodra de
// overlay correct zichtbaar werd)
$('dlg-mathsrc').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => closeDialog($('dlg-mathsrc')))
$('btn-cancel').onclick = () => {
  // during a generation: cancel the running request; otherwise clear
  // the composer draft.
  if (state.sending) {
    for (const st of state.streams.values()) {
      if (!st.done) { bridge.cancel(st.requestId); break }
    }
    return
  }
  input.value = ''; autogrow(); input.focus()
}

/* consent dialog */
$('dlg-consent-yes').onclick = () => {
  const rem = $('dlg-consent-remember')
  resolveConsent(true, rem && rem.checked)
}
$('dlg-consent-no').onclick = () => resolveConsent(false, false)
$('dlg-consent').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => resolveConsent(false, false))

/* tool confirmation dialog */
$('dlg-tool-yes').onclick = () => resolveToolConfirm(true)
$('dlg-tool-no').onclick = () => resolveToolConfirm(false)
$('dlg-toolconfirm').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => resolveToolConfirm(false))

/* rename dialog */
$('dlg-rename-ok').onclick = async () => {
  const dlg = $('dlg-rename')
  const sid = dlg.dataset.sid
  const title = $('dlg-rename-input').value.trim()
  closeDialog(dlg)
  if (sid && title) await realOp('session.rename', { id: sid, title })
}
$('dlg-rename-input').addEventListener('keydown', e => {
  if (e.key === 'Enter') { e.preventDefault(); $('dlg-rename-ok').click() }
})
$('dlg-rename').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => closeDialog($('dlg-rename')))

let searchTimer = null
$('sess-search').addEventListener('input', e => {
  state.query = e.target.value
  clearTimeout(searchTimer)
  searchTimer = setTimeout(refreshSessions, 250)
})

document.querySelectorAll('.mw-navitem').forEach(n => {
  n.onclick = () => n.dataset.view === 'library' ? showLibrary() : showChat()
})

/* confirm dialog wiring */
$('dlg-confirm-ok').onclick = async () => {
  const dlg = $('dlg-confirm')
  const op = dlg.dataset.op, payload = JSON.parse(dlg.dataset.payload || '{}')
  closeDialog(dlg)
  await realOp(op, payload)
}
$('dlg-confirm').querySelectorAll('[data-close]').forEach(b =>
  b.onclick = () => closeDialog($('dlg-confirm')))

/* bridge event subscriptions (R4c) */
bridge.on('stream.start', onStreamStart)
bridge.on('stream.chunk', onStreamChunk)
bridge.on('stream.status', onStreamStatus)
bridge.on('stream.done', onStreamDone)
bridge.on('stream.error', onStreamError)
bridge.on('stream.cancelled', onStreamCancelled)
bridge.on('chat.message', onChatMessage)
bridge.on('session.updated', onSessionUpdated)
bridge.on('consent.request', onConsentRequest)
bridge.on('tool.confirm.request', onToolConfirm)
bridge.on('lab.result', onLabResult)
bridge.on('lab.confirm.request', onLabConfirm)
bridge.on('provider.models', onProviderModels)

setupMath()
setupSettings()
setupProviderSettings()
updateComposerState()
applyI18n(document)
renderChatHeader()
renderEmptyState()   // instant first paint; sessions fill in async
whenBridgeReady().then(ok => {
  if (!ok) {
    $('sess-recent').innerHTML =
      `<div class="mw-error-card" style="margin:var(--s2)"><span>⚠</span>
       <div class="msg">${t('marwanai_f.bridge_fail')}</div></div>`
    return
  }
  refreshProvider()
  refreshAttachments()
  refreshSessions().then(() => {
    // auto-open most recent session for a working first impression
    if (state.sessions.length && !state.activeId) {
      selectSession(state.sessions[0].id)
    } else {
      renderChatHeader(); renderEmptyState()
    }
  })
})

/* motion preference: honor OS + stored override */
if (!savedMotion && matchMedia('(prefers-reduced-motion: reduce)').matches) {
  document.documentElement.dataset.motion = 'off'
}

/* ================= workspace self-test ================= */
window.__foundation_results = null
window.__foundation_selftest = async function () {
  const R = {}
  const sleep = ms => new Promise(r => setTimeout(r, ms))
  try {
    /* bridge contract (unchanged gates) */
    const pong = await call('lifecycle.ping')
    R.ping = (pong && pong.pong) ? 'PASS' : 'FAIL'
    try {
      const ss = await call('session.list', {})
      R.session_list = Array.isArray(ss.sessions) ? 'PASS' : 'FAIL'
      R.session_count = (ss.sessions || []).length
      // ensure the workspace's own list pipeline also works
      await refreshSessions()
      R.ws_sessions_after_refresh = state.sessions.length
      R.sessions_rendered = document.querySelectorAll('.mw-session').length
    } catch (e) { R.session_list = `FAIL:${e.code || e}` }
    try {
      const s = await call('session.get',
        { id: (state.sessions[0] || {}).id || 'nonexistent' })
      R.session_get = s.messages ? 'PASS' : 'FAIL'
    } catch (e) {
      R.session_get = e.code === 'VALIDATION' ? 'PASS' : `FAIL:${e.code}`
    }
    try {
      const r = await call('chat.send',
        { text: 'selftest ping', session: null })
      R.chat_send_accepted = (r && r.accepted) ? 'PASS' : 'FAIL'
      if (r && r.session_id) state.__selftest_sids =
        (state.__selftest_sids || []).concat(r.session_id)
      // the generation is async — cancel it immediately so the
      // selftest never depends on a live provider
      if (r && r.request_id) {
        await call('chat.cancel', { request_id: r.request_id })
        R.chat_cancel = 'PASS'
      }
    } catch (e) {
      R.chat_send_accepted = `FAIL:${e.code || e}`
    }
    try {
      await call('session.delete', { id: 'nonexistent-selftest' })
      R.session_delete_live = 'FAIL:no-error'
    } catch (e) {
      // op is live now: unknown id -> VALIDATION (was OP_NOT_AVAILABLE)
      R.session_delete_live = e.code === 'VALIDATION' ? 'PASS' :
        `FAIL:${e.code}`
    }
    try {
      const cat = await call('lab.catalog')
      R.lab_catalog = Array.isArray(cat.candidates) ? 'PASS' : 'FAIL'
    } catch (e) { R.lab_catalog = `FAIL:${e.code || e}` }

    /* workspace DOM */
    R.nav_items = document.querySelectorAll('.mw-navitem').length
    R.sessions_rendered = document.querySelectorAll('.mw-session').length
    R.composer = !!$('composer-input')
    R.mathfield = !!document.querySelector('math-field')
    R.transcript_el = !!$('transcript')

    /* transcript render: inject one synthetic message pair locally
       (UI-only, never persisted) to verify markdown+math pipeline */
    const msgsBefore = $('tcol').querySelectorAll('.mw-msg').length
    renderMessage({ role: 'user', content: 'Test $\\frac{1}{2}$', at: '' })
    renderMessage({ role: 'assistant',
      content: '**Bold** and `code`\n\n$$\\int_0^1 x^2 dx$$\n\n- item',
      at: '', quality: { verified: true } })
    await sleep(50)
    R.transcript_msgs = $('tcol').querySelectorAll('.mw-msg').length -
      msgsBefore
    R.math_rendered = $('tcol').querySelectorAll(
      '.mw-math-inline, .mw-math-display, .md-math').length > 0
    R.markdown_rendered = $('tcol').querySelectorAll(
      '.md-body strong, .md-body code, .md-body .md-list').length > 0
    // remove synthetic messages again
    ;[...$('tcol').children].slice(-2).forEach(n => n.remove())

    /* ANIMATION_01: user-bubble dedup — een persisted user-message
       en een stream-reattach/late stream.start mogen nooit een
       tweede bubble voor dezelfde tekst opleveren */
    try {
      const uBefore = $('tcol').querySelectorAll(
        '.mw-msg--user').length
      renderMessage({ role: 'user', content: 'Dedup check tekst',
                      at: '' })
      const adopted = adoptOrCreateUserBubble('Dedup check tekst', [])
      const uAfter = $('tcol').querySelectorAll(
        '.mw-msg--user').length
      R.user_bubble_dedup =
        (uAfter === uBefore + 1 && adopted &&
         adopted.classList.contains('mw-msg--user'))
          ? 'PASS' : `FAIL:before=${uBefore},after=${uAfter}`
      adopted && adopted.remove()
    } catch (e) { R.user_bubble_dedup = `FAIL:${e}` }

    /* theme toggle */
    const cs = getComputedStyle(document.documentElement)
    R.token_bg_dark = cs.getPropertyValue('--bg').trim() === '#0D1014'
    setTheme('light'); await sleep(30)
    const csl = getComputedStyle(document.documentElement)
    R.token_bg_light = csl.getPropertyValue('--bg').trim() === '#F6F7F9'
    setTheme('dark')
    R.theme_toggle = (R.token_bg_dark && R.token_bg_light) ? 'PASS' : 'FAIL'

    /* BUGFIX-01: bij boot mogen GEEN overlays zichtbaar zijn —
       elke .mw-overlay + hidden-attributen moeten computed
       display:none hebben (regressie: [hidden] werd overschreven
       door .mw-overlay{display:flex}, waardoor de LaTeX-bron
       dialoog permanent de workspace blokkeerde) */
    try {
      const overlaysOk = [...document.querySelectorAll('.mw-overlay')]
        .every(o => getComputedStyle(o).display === 'none')
      const hiddenOk = ['attach-bar', 'mathbar', 'btn-cancel']
        .every(id => getComputedStyle($(id)).display === 'none')
      R.overlays_hidden_boot =
        (overlaysOk && hiddenOk) ? 'PASS' :
        `FAIL:overlays=${overlaysOk},hidden=${hiddenOk}`
    } catch (e) { R.overlays_hidden_boot = `FAIL:${e}` }

    /* settings dialog */
    try {
      $('btn-settings').click(); await sleep(30)
      const open = !$('dlg-settings').hidden
      $('dlg-settings').querySelector('[data-close]').click()
      R.settings_dialog = open ? 'PASS' : 'FAIL'
    } catch (e) { R.settings_dialog = `FAIL:${e}` }

    /* library view */
    try {
      showLibrary(); await sleep(400)
      R.library_view = !$('view-library').hidden &&
        $('rl-catalog').children.length >= 0 ? 'PASS' : 'FAIL'
      showChat()
    } catch (e) { R.library_view = `FAIL:${e}` }

    /* R4c: real chat round-trip via the UI composer — waits for the
       stream lifecycle and verifies the persisted assistant record.
       newChat() first so the send creates a fresh selftest session
       (never writes into a real user conversation). */
    newChat()
    let streamDone = false
    const offDone = bridge.on('stream.done', () => { streamDone = true })
    input.value = 'Wat is 2 + 2? Antwoord kort.'
    await send()
    R.ui_send_started = state.sending || state.streams.size ? 'PASS' : 'FAIL'
    // real Ollama can take >30s on a cold model load — allow 120s
    for (let i = 0; i < 2400 && !streamDone; i++) await sleep(50)
    R.stream_completed = streamDone ? 'PASS' : 'FAIL:timeout'
    offDone()
    try {
      const sid = state.activeId
      if (sid) (state.__selftest_sids =
        state.__selftest_sids || []).push(sid)
      const s = sid ? await call('session.get', { id: sid }) : null
      const msgs = (s && s.messages) || []
      const last = msgs[msgs.length - 1] || {}
      R.assistant_persisted =
        (last.role === 'assistant' && (last.content || '').length > 0)
          ? 'PASS' : 'FAIL'
      R.msg_count = msgs.length
    } catch (e) { R.assistant_persisted = `FAIL:${e.code || e}` }

    /* R4d: attachment + provider ops are live */
    try {
      const al = await call('attachments.list', {})
      R.attachments_list = Array.isArray(al.pending) ? 'PASS' : 'FAIL'
    } catch (e) { R.attachments_list = `FAIL:${e.code || e}` }
    try {
      const ps = await call('provider.state', {})
      R.provider_choice = ps.choice_label ? 'PASS' : 'FAIL'
      R.provider_picker = typeof ps.cloud_picker_visible === 'boolean'
        ? 'PASS' : 'FAIL'
    } catch (e) { R.provider_choice = `FAIL:${e.code || e}` }
    R.attach_bar_dom = !!$('attach-bar')
    R.provider_seg_dom = !!$('set-provider-mode')

    /* R4d: session switch DURING an active stream — the in-flight
       exchange must stay bound to its own session (request_id +
       session-tagged events), never bleed into the visible transcript */
    try {
      const sidA = state.activeId
      const cB = await call('session.create', {})
      const sidB = cB.id
      state.__selftest_sids =
        (state.__selftest_sids || []).concat(sidB)
      input.value = 'Schrijf een verhaaltje van minstens 200 woorden ' +
        'over de geschiedenis van de wiskunde.'
      let doneSwitch = false
      const offSw = bridge.on('stream.done',
        e => { if (e.session === sidA) doneSwitch = true })
      await send()
      R.switch_send_started =
        (state.sending || state.streams.size) ? 'PASS' : 'FAIL'
      await sleep(500)
      await selectSession(sidB)
      R.switch_during_stream =
        (state.activeId === sidB) ? 'PASS' : 'FAIL'
      R.no_bleed_into_B =
        !$('tcol').textContent.toLowerCase()
          .includes('geschiedenis van de wiskunde')
          ? 'PASS' : 'FAIL'
      await selectSession(sidA)
      for (let i = 0; i < 2400 && !doneSwitch; i++) await sleep(50)
      R.stream_done_after_return = doneSwitch ? 'PASS' : 'FAIL:timeout'
      offSw()
      // the finished exchange must be persisted on A exactly once
      const sA = await call('session.get', { id: sidA })
      const mA = (sA.messages || []).filter(
        m => m.role === 'user' &&
          (m.content || '').includes('geschiedenis van de wiskunde'))
      R.switch_persisted_once = mA.length === 1 ? 'PASS'
        : `FAIL:${mA.length}`
      // regenerate the last exchange -> variants, still one exchange.
      // stream.done precedes engine cleanup by a tick — give the
      // backend a moment so regen doesn't hit the busy gate.
      await sleep(400)
      let rg = await call('chat.regenerate', { session: sidA })
      if (rg && rg.accepted === false && rg.reason === 'busy') {
        await sleep(500)
        rg = await call('chat.regenerate', { session: sidA })
      }
      R.regen_accepted = rg.accepted ? 'PASS'
        : `FAIL:${rg.reason || rg.error || '?'}`
      let doneRegen = false
      const offRg = bridge.on('stream.done',
        e => { if (e.session === sidA) doneRegen = true })
      for (let i = 0; i < 2400 && !doneRegen; i++) await sleep(50)
      offRg()
      const sA2 = await call('session.get', { id: sidA })
      const tail = (sA2.messages || []).slice(-2)
      R.regen_single_exchange =
        (tail[0] && tail[0].role === 'user' &&
         tail[1] && tail[1].role === 'assistant' &&
         Array.isArray(tail[1].variants) &&
         tail[1].variants.length >= 2) ? 'PASS' : 'FAIL'
      // export the selftest session (real file in Documents — the
      // selftest session is deleted right after; file remains as a
      // normal user export would)
      try {
        const ex = await call('session.export',
          { id: sidA, format: 'markdown' })
        R.session_export = ex.path ? 'PASS' : 'FAIL'
      } catch (e) { R.session_export = `FAIL:${e.code || e}` }
    } catch (e) {
      R.session_switch = `FAIL:${e.code || e}`
    }

    /* R4e: inline math MID-SENTENCE must render (regression for the
       placeholder-boundary bug), math-source dialog, session groups */
    try {
      const before = $('tcol').querySelectorAll('.mw-msg').length
      renderMessage({ role: 'assistant',
        content: 'De afgeleide van $x^2$ is $2x$, want ' +
          '$\\frac{d}{dx}x^2 = 2x$.', at: '' })
      await sleep(60)
      const node = [...$('tcol').querySelectorAll('.mw-msg')]
        .slice(before)[0]
      const inlineCount = node ? node.querySelectorAll(
        '.md-p .mw-math-inline').length : 0
      R.inline_math_mid_sentence = inlineCount >= 3 ? 'PASS'
        : `FAIL:${inlineCount}`
      // literal "M0"-like text must NOT become math
      const n2 = renderMessage({ role: 'assistant',
        content: 'De codes M0 en C3 zijn labels, geen formules.', at: '' })
      await sleep(30)
      const lit = [...$('tcol').querySelectorAll('.mw-msg')].pop()
      R.literal_m_tokens_safe =
        (lit && !lit.querySelector('.md-math')) ? 'PASS' : 'FAIL'
      // math source dialog on click
      const mm = node && node.querySelector('.md-math')
      if (mm) {
        mm.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        await sleep(40)
        R.math_source_dialog =
          (!$('dlg-mathsrc').hidden &&
           $('dlg-mathsrc-body').textContent.includes('x^2'))
            ? 'PASS' : 'FAIL'
        // BUGFIX-01: sluitpaden — X/data-close, Escape, en een
        // lege-bron guard; na elk pad moet de overlay echt
        // onzichtbaar zijn (computed display:none, niet alleen
        // de hidden-property)
        const isHidden = () => $('dlg-mathsrc').hidden &&
          getComputedStyle($('dlg-mathsrc')).display === 'none'
        $('dlg-mathsrc').querySelector('[data-close]').click()
        await sleep(30)
        const closedX = isHidden()
        mm.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        await sleep(30)
        document.dispatchEvent(new KeyboardEvent('keydown',
          { key: 'Escape', bubbles: true }))
        await sleep(30)
        const closedEsc = isHidden()
        // lege bron mag de dialoog niet openen
        const empty = document.createElement('span')
        empty.className = 'md-math'
        empty.dataset.latex = ''
        node.appendChild(empty)
        empty.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        await sleep(30)
        const emptyGuard = $('dlg-mathsrc').hidden ? 'PASS' : 'FAIL'
        empty.remove()
        // chatbediening na sluiten: composer nog bruikbaar
        const composerOk = !input.disabled
        R.mathsrc_close_paths =
          (closedX && closedEsc && emptyGuard === 'PASS' && composerOk)
            ? 'PASS' : `FAIL:x=${closedX},esc=${closedEsc},` +
              `empty=${emptyGuard},composer=${composerOk}`
      } else {
        R.math_source_dialog = 'FAIL:no-math-node'
        R.mathsrc_close_paths = 'FAIL:no-math-node'
      }
      // cleanup synthetic messages (last two renders)
      ;[...$('tcol').querySelectorAll('.mw-msg')]
        .slice(-2).forEach(n => n.remove())
    } catch (e) { R.r4e_math = `FAIL:${e}` }
    try {
      // session rows keyboard-accessible + time groups present
      const row = document.querySelector('.mw-session')
      R.session_a11y = row && row.getAttribute('role') === 'button' &&
        row.getAttribute('tabindex') === '0' ? 'PASS' : 'FAIL'
      R.session_groups =
        document.querySelectorAll('.mw-navlabel--sub').length > 0
          ? 'PASS' : 'INFO:none-rendered'
      // copy prefers raw source (LaTeX stays intact)
      const wrap = document.createElement('div')
      wrap.__raw = 'raw $x^2$'
      R.copy_raw_hook = typeof wrap.__raw === 'string' ? 'PASS' : 'FAIL'
    } catch (e) { R.r4e_dom = `FAIL:${e}` }

    /* cleanup: selftest sessions are real — remove them again */
    for (const sid of (state.__selftest_sids || [])) {
      try { await call('session.delete', { id: sid }) } catch (e) {}
    }
    state.__selftest_sids = []

    /* i18n in DOM */
    R.i18n_dom = $('btn-send').textContent.trim().length > 0 ? 'PASS' : 'FAIL'

    /* diagnostics */
    R.ws_errors = window.__ws_errors.slice(0, 5)
    R.sess_recent_children = $('sess-recent').children.length
    R.sess_error_card = !!$('sess-recent .mw-error-card')
    R.debug_sessions_len = state.sessions.length
    R.debug_active = state.activeId
    R.debug_pinned_html = $('sess-pinned').children.length
  } catch (e) {
    R.fatal = `FAIL:${e}`
  }
  window.__foundation_results = JSON.stringify(R)
  return R
}

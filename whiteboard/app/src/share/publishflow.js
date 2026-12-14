// WP-SHARE-07 — asynchrone publicatieflow met 'early link'.
//
// Gebruiker flow:
//   1. Docent klikt Publiceren → SharePublisher genereert direct twee
//      Willekeurige sleutels: doc_token (idempotency, uuid) en
//      link_token (≥256 bit, base64url). Zodra de publieke basis-URL
//      bekend is (GET /share/config), is de deel-URL direct zichtbaar
//      — nog voordat de backend (Render cold start) klaar is.
//   2. De publicatieaanroep is idempotent: client_token + link_token
//      gaan mee; retries na onzekere foutendupliceren niets.
//   3. Statusmachine: preparing → starting_backend → publishing →
//      checking_availability → online | retrying | failed | cancelled.
//      `online` wordt ALLEEN gezet na een echte GET op de publieke URL
//      (http_status 200) — nooit op een backend-healthcheck.
//
// Beveiliging: tokens/URLs komen nooit in fouten of logs; de
// beschikbaarheidscheck loopt via de host ('check_public'-actie) en
// retourneert alleen een http-status.
//
// De module is dependency-injected (ipc, sleep, random) zodat hij
// headless testbaar is zonder DOM of netwerkecht.

export const PUB_STATES = Object.freeze([
  'preparing', 'starting_backend', 'publishing',
  'checking_availability', 'online', 'retrying',
  'failed', 'cancelled',
])

// Fasen-configuratie: backoff is exponential met jitter, afgekapt.
const RETRY = {
  maxAttempts: 14,          // publicatie-fasen samen
  baseDelayMs: 1500,
  maxDelayMs: 30000,
  jitterMs: 750,
  availAttempts: 8,         // aparte budget voor URL-beschikbaarheid
  availBaseDelayMs: 2000,
  availMaxDelayMs: 45000,
}

function b64url(bytes) {
  let bin = ''
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i])
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

/** 256-bit token in base64url (43 tekens) — backend eist ≥43. */
export function newLinkToken(rand = (n) => crypto.getRandomValues(new Uint8Array(n))) {
  return b64url(rand(32))
}

/** Idempotency-sleutel voor het document (uuid-v4 compatibel). */
export function newDocToken(rand) {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID()
  }
  const b = rand ? rand(16) : crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 0x0f) | 0x40
  b[8] = (b[8] & 0x3f) | 0x80
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

/** Fout-classificatie: only clearly-temporary errors are retried. */
export function isRetryable(res) {
  if (!res || res.ok) return false
  const code = String(res.code || '')
  if (res.offline) return true
  if (code === 'offline' || code === 'network' || code === 'timeout') return true
  if (code.startsWith('http_')) {
    const n = parseInt(code.slice(5), 10)
    return !(n >= 400 && n < 500)   // 5xx/0 = temporary
  }
  if (code === 'error' || code === 'unavailable' || code === '') return true
  return false   // auth/validatie/final fouten → failed
}

/**
 * Publiceert een les met retries + early link.
 *
 * @param {object} opts
 * @param {(payload:object)=>Promise<object>} opts.ipc  POST /__wb_share
 * @param {string} opts.contentB64   canonieke JSON, base64
 * @param {string} [opts.title]
 * @param {'snapshot'|'live'} opts.mode
 * @param {(ev:object)=>void} [opts.onEvent]  status-events
 * @param {()=>object} [opts.rand]   injectable RNG voor tests
 * @param {(ms:number)=>Promise<void>} [opts.sleepFn]
 * @param {number} [opts.maxAttempts]
 * @returns {Promise<{ok:boolean, state:string, url?:string, data?:object}>}
 */
export async function publishLesson(opts) {
  const {
    ipc, contentB64, title, mode,
    onEvent = () => {}, rand, sleepFn = sleep,
    maxAttempts = RETRY.maxAttempts, signal,
  } = opts

  let cancelled = false
  let registered = null     // {doc_id, link_id} zodra publish slaagde
  let resultData = null     // ruwe publish-response voor UI (versie etc.)

  // Annulering via AbortSignal (UI sluit venster / annuleert).
  const onAbort = () => { cancelled = true }
  if (signal) {
    if (signal.aborted) cancelled = true
    else signal.addEventListener('abort', onAbort, { once: true })
  }
  const isCancelled = () => cancelled || (signal && signal.aborted)

  const docToken = newDocToken(rand)
  const linkToken = newLinkToken(rand || ((n) => crypto.getRandomValues(new Uint8Array(n))))
  let url = null
  let attempt = 0

  const emit = (state, extra = {}) => {
    onEvent({ state, url, attempt, ...extra })
  }
  const jitter = () => Math.floor(Math.random() * RETRY.jitterMs)
  const backoff = (n, base, max) =>
    Math.min(max, base * Math.pow(2, Math.max(0, n - 1))) + jitter()

  emit('preparing')

  // ---------- fase 1+2: config → publicatie (combined retry-loop) -------
  let lastErr = null
  while (attempt < maxAttempts && !isCancelled()) {
    attempt++
    try {
      // public_base_url ophalen (backend config) — cold-start kan hier
      // al falen; dat isprecies het render-slaapt-geval.
      if (!url) {
        emit(attempt > 1 ? 'retrying' : 'starting_backend')
        const cfg = await ipc({ action: 'config' })
        if (!cfg || !cfg.ok) {
          lastErr = cfg
          if (!isRetryable(cfg)) return finish('failed', cfg)
          await sleepFn(backoff(attempt, RETRY.baseDelayMs, RETRY.maxDelayMs))
          continue
        }
        const base = String(cfg.data?.public_base_url || '').replace(/\/+$/, '')
        if (!base) {
          lastErr = { ok: false, code: 'no_base_url' }
          await sleepFn(backoff(attempt, RETRY.baseDelayMs, RETRY.maxDelayMs))
          continue
        }
        url = `${base}/les/${linkToken}`
        emit('starting_backend', { url_ready: true })
      }

      // publicatie zelf — idempotent via doc_token + link_token
      emit('publishing')
      const out = await ipc({
        action: 'publish',
        title: title || undefined,
        mode,
        content_b64: contentB64,
        doc_token: docToken,
        link_token: linkToken,
      })
      if (!out || !out.ok) {
        lastErr = out
        if (isCancelled()) break
        if (!isRetryable(out)) return finish('failed', out)
        await sleepFn(backoff(attempt, RETRY.baseDelayMs, RETRY.maxDelayMs))
        continue
      }
      const d = out.data || {}
      const docOut = d.document || {}
      const link = d.link || {}
      registered = {
        share_doc_id: String(docOut.id || ''),
        link_id: String(link.id || ''),
      }
      resultData = out.data
      break   // → beschikbaarheidsfase
    } catch (e) {
      lastErr = { ok: false, code: 'error', message: String(e?.message || e) }
      if (!isRetryable(lastErr)) return finish('failed', lastErr)
      await sleepFn(backoff(attempt, RETRY.baseDelayMs, RETRY.maxDelayMs))
    }
  }

  if (isCancelled()) return await cancelFlow()
  if (!registered) {
    return finish('failed', lastErr || { code: 'max_attempts' })
  }

  // ---------- fase 3: public url beschikbaarheid ------------------------
  emit('checking_availability')
  let availOk = false
  for (let i = 0; i < RETRY.availAttempts && !isCancelled(); i++) {
    const chk = await ipc({ action: 'check_public', url })
    const d = chk && chk.data ? chk.data : {}
    if (chk && chk.ok && d.reachable && d.http_status === 200) {
      availOk = true
      break
    }
    if (i < RETRY.availAttempts - 1) {
      emit('retrying', { phase: 'availability' })
      await sleepFn(backoff(i + 1, RETRY.availBaseDelayMs, RETRY.availMaxDelayMs))
    }
  }
  if (isCancelled()) return await cancelFlow()
  if (!availOk) {
    // Publicatie bestaat server-side — eerlijk falen, niet 'online'.
    return finish('failed', {
      ok: false, code: 'not_reachable',
      message: 'publicatie gelukt maar link nog niet bereikbaar',
    }, { registered })
  }
  emit('online')
  return {
    ok: true, state: 'online', url,
    data: resultData || { document: {}, link: {} },
  }

  // ---------- helpers ----------------------------------------------------
  async function cancelFlow() {
    // Al geregistreerde publicatie veilig intrekken (best-effort).
    if (registered && registered.share_doc_id && registered.link_id) {
      try {
        await ipc({
          action: 'revoke_link',
          doc_id: registered.share_doc_id,
          link_id: registered.link_id,
        })
      } catch { /* best-effort — server-side revoke kan later */ }
    }
    emit('cancelled')
    return { ok: false, state: 'cancelled', url }
  }

  function finish(state, err, extra = {}) {
    emit(state, { error: sanitize(err) })
    return { ok: false, state, url, error: sanitize(err), ...extra }
  }
}

/** Fout zonder token/URL-lekkage. */
function sanitize(err) {
  if (!err) return null
  const code = String(err.code || 'error')
  const msg = String(err.message || '')
    .replace(/https?:\/\/\S+/g, '<url>')
    .slice(0, 200)
  return { code, message: msg }
}

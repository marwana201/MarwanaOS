// WP-SHARE-07 tests: share/publishflow.js — asynchrone publicatie met
// early link, idempotency, statusmachine, retries en annulering.
// Alles injectable (ipc/sleepFn/rand/signal) — geen net_of DOM nodig.
import {
  publishLesson, isRetryable, newLinkToken, newDocToken, PUB_STATES,
} from '../src/share/publishflow.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0
const pending = []
function report(name, ok, detail = '') {
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = (ok ? 'PASS ' : 'FAIL ') + name + (detail ? '  — ' + detail : '')
  results.appendChild(d)
  if (ok) passed++; else failed++
}
function track(promise) { pending.push(promise); return promise }

// --- helpers ---------------------------------------------------------------
const BASE = 'https://les.example.com'
const PUB_OK = {
  ok: true, code: '', message: '', offline: false,
  data: {
    document: { id: 'doc-1', display_name: 'Les', current_version: 1 },
    link: { id: 'link-1' }, url: `${BASE}/les/x`, token: 'tok',
  },
}
const CFG_OK = { ok: true, code: '', message: '', offline: false,
                 data: { public_base_url: BASE } }
const CHK_OK = { ok: true, code: '', message: '', offline: false,
                 data: { reachable: true, http_status: 200 } }

function fakeIpc(script) {
  // script: {action: [responses...]} — laatste response herhaalt
  const calls = []
  const queues = {}
  for (const [k, v] of Object.entries(script)) queues[k] = v.slice()
  const fn = async (payload) => {
    calls.push(payload)
    const q = queues[payload.action] || []
    if (q.length > 1) return q.shift()
    return q[0]
  }
  fn.calls = calls
  return fn
}
const noSleep = () => Promise.resolve()
// macrotask-sleep zodat abort() tussen retries kan landen
const tickSleep = () => new Promise((r) => setTimeout(r, 0))
const detRand = (n) => new Uint8Array(n).fill(7)

// --- tests -----------------------------------------------------------------
track((async () => {
  // 1) Happy path: config → publish → check 200 → online
  {
    const events = []
    const ipc = fakeIpc({
      config: [CFG_OK], publish: [PUB_OK], check_public: [CHK_OK],
    })
    const res = await publishLesson({
      ipc, contentB64: 'e30=', title: 'T', mode: 'snapshot',
      onEvent: (e) => events.push(e), sleepFn: noSleep, rand: detRand,
    })
    report('happy: state online', res.ok && res.state === 'online')
    report('happy: url = base + /les/ + token',
      /^https:\/\/les\.example\.com\/les\/[A-Za-z0-9_-]{43}$/.test(res.url || ''),
      res.url)
    report('happy: deeplink in events', events.some((e) => e.url === res.url))
    report('happy: tokens ≥256bit/uuid meegegeven',
      ipc.calls.some((c) => c.action === 'publish' &&
        /^[A-Za-z0-9_-]{43}$/.test(c.link_token || '') &&
        /^[0-9a-f-]{36}$/.test(c.doc_token || '')))
    const seq = events.map((e) => e.state)
    report('happy: statusvolgorde',
      seq[0] === 'preparing' && seq.includes('publishing') &&
      seq.includes('checking_availability') && seq[seq.length - 1] === 'online',
      seq.join('>'))
  }

  // 2) Render cold start: config+p publish falen offline, dan ok
  {
    const ipc = fakeIpc({
      config: [
        { ok: false, code: 'offline', offline: true, data: null },
        { ok: false, code: 'http_503', offline: false, data: null },
        CFG_OK,
      ],
      publish: [PUB_OK], check_public: [CHK_OK],
    })
    const res = await publishLesson({
      ipc, contentB64: 'e30=', mode: 'live', sleepFn: noSleep, rand: detRand,
    })
    report('cold start: eventual online', res.state === 'online')
    report('cold start: ≥3 config-pogingen',
      ipc.calls.filter((c) => c.action === 'config').length === 3)
  }

  // 3) Early link: url-event VÓÓR publish-succes
  {
    let publishDone = false
    const events = []
    const ipc = async (p) => {
      if (p.action === 'config') return CFG_OK
      if (p.action === 'publish') {
        await new Promise((r) => setTimeout(r, 5))
        publishDone = true
        return PUB_OK
      }
      return CHK_OK
    }
    await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      onEvent: (e) => { events.push({ ...e, publishDone }); },
      sleepFn: noSleep, rand: detRand,
    })
    const urlEv = events.find((e) => e.url)
    report('early link: url-event vóór publish-ok',
      !!urlEv && urlEv.publishDone === false)
  }

  // 4) Idempotency: zelfde tokens bij retry
  {
    const ipc = fakeIpc({
      config: [CFG_OK],
      publish: [
        { ok: false, code: 'http_502', offline: false, data: null },
        PUB_OK,
      ],
      check_public: [CHK_OK],
    })
    await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: noSleep, rand: detRand,
    })
    const pubs = ipc.calls.filter((c) => c.action === 'publish')
    report('idempotent: 2 publish-calls', pubs.length === 2)
    report('idempotent: identieke tokens',
      pubs.length === 2 && pubs[0].doc_token === pubs[1].doc_token &&
      pubs[0].link_token === pubs[1].link_token)
  }

  // 5) Auth-fout → direct failed, geen retries
  {
    const ipc = fakeIpc({
      config: [CFG_OK],
      publish: [{ ok: false, code: 'no_session', data: null }],
    })
    const res = await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: noSleep, rand: detRand,
    })
    report('auth: failed zonder retry',
      res.state === 'failed' &&
      ipc.calls.filter((c) => c.action === 'publish').length === 1)
  }

  // 6) Backend 4xx → failed
  {
    const ipc = fakeIpc({
      config: [CFG_OK],
      publish: [{ ok: false, code: 'http_422', data: null }],
    })
    const res = await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: noSleep, rand: detRand,
    })
    report('4xx: failed', res.state === 'failed')
  }

  // 7) Backend ok maar viewer nog niet beschikbaar → retry → online
  {
    const ipc = fakeIpc({
      config: [CFG_OK], publish: [PUB_OK],
      check_public: [
        { ok: true, data: { reachable: true, http_status: 502 } },
        { ok: true, data: { reachable: true, http_status: 503 } },
        CHK_OK,
      ],
    })
    const events = []
    const res = await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      onEvent: (e) => events.push(e), sleepFn: noSleep, rand: detRand,
    })
    report('beschikbaarheid: retry→online', res.state === 'online')
    report('beschikbaarheid: nooit online op 5xx',
      !events.some((e) => e.state === 'online' &&
        ipc.calls.filter((c) => c.action === 'check_public').length < 3))
  }

  // 8) Beschikbaarheid blijft falen → failed, registered aanwezig
  {
    const ipc = fakeIpc({
      config: [CFG_OK], publish: [PUB_OK],
      check_public: [{ ok: true, data: { reachable: false, http_status: 0 } }],
    })
    const res = await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: noSleep, rand: detRand, maxAttempts: 14,
    })
    report('onbereikbaar: failed (niet online)', res.state === 'failed')
    report('onbereikbaar: registered meegegeven',
      !!(res.registered && res.registered.share_doc_id === 'doc-1'))
  }

  // 9) Annuleren vóór registratie → geen revoke, state cancelled
  {
    const ac = new AbortController()
    const ipc = fakeIpc({
      config: [
        { ok: false, code: 'offline', offline: true, data: null },
      ],
    })
    const p = publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: tickSleep, rand: detRand, signal: ac.signal,
    })
    setTimeout(() => ac.abort(), 0)
    const res = await p
    report('annuleer pre-reg: cancelled', res.state === 'cancelled')
    report('annuleer pre-reg: geen publish/revoke',
      !ipc.calls.some((c) => c.action === 'publish' || c.action === 'revoke_link'))
  }

  // 10) Annuleren ná registratie (tijdens availability) → revoke
  {
    const ac = new AbortController()
    const ipc = fakeIpc({
      config: [CFG_OK], publish: [PUB_OK],
      check_public: [{ ok: true, data: { reachable: false, http_status: 0 } }],
    })
    // abort na de 2e availability-sleep → revoke-pad aangetoond
    let sleeps = 0
    const p = publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: () => { sleeps++; if (sleeps >= 2) ac.abort(); return tickSleep() },
      rand: detRand, signal: ac.signal,
    })
    const res = await p
    const rev = ipc.calls.find((c) => c.action === 'revoke_link')
    report('annuleer post-reg: cancelled', res.state === 'cancelled')
    report('annuleer post-reg: revoke met ids',
      !!rev && rev.doc_id === 'doc-1' && rev.link_id === 'link-1')
  }

  // 11) Token-lekkage: URL wordt gesanitized in errors
  {
    const ipc = fakeIpc({
      config: [CFG_OK],
      publish: [{ ok: false, code: 'error',
                  message: 'fail https://les.example.com/les/SECRET123' }],
    })
    const res = await publishLesson({
      ipc, contentB64: 'e30=', mode: 'snapshot',
      sleepFn: noSleep, rand: detRand, maxAttempts: 2,
    })
    report('geen token-lek in error',
      !/SECRET123|les\/|https?:/.test(JSON.stringify(res.error || {})))
  }

  // 12) Token-formaat + uniciteit
  {
    const t1 = newLinkToken(detRand), t2 = newLinkToken(detRand)
    report('linkToken: 43-char base64url',
      /^[A-Za-z0-9_-]{43}$/.test(t1) && t1 === t2)
    const d = newDocToken(detRand)
    report('docToken: uuid-v4 vorm',
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(d))
    report('PUB_STATES compleet',
      ['preparing','starting_backend','publishing','checking_availability',
       'online','retrying','failed','cancelled']
        .every((s) => PUB_STATES.includes(s)))
  }

  // 13) isRetryable-classificatie
  {
    report('isRetryable: offline→ja', isRetryable({ ok: false, offline: true }))
    report('isRetryable: http_503→ja', isRetryable({ ok: false, code: 'http_503' }))
    report('isRetryable: http_422→nee', !isRetryable({ ok: false, code: 'http_422' }))
    report('isRetryable: no_session→nee', !isRetryable({ ok: false, code: 'no_session' }))
    report('isRetryable: ok→nee', !isRetryable({ ok: true }))
  }
})())

Promise.all(pending).then(() => {
  summary.textContent = `${passed} passed, ${failed} failed`
  summary.className = failed ? 'fail' : 'pass'
  document.title = failed ? 'FAIL' : 'PASS'
  console.log(`SUMMARY ${passed}/${passed + failed}`)
})

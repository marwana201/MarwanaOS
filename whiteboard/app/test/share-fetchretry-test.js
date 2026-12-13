// WP-SHARE-20 tests: share/fetchretry.js — begrensde retry bij
// Render cold start. Transiente fouten (netwerk, 500/502/503/504)
// worden herhaald; permanente fouten falen direct; budget is
// begrensd; annulering werkt tussen pogingen.
import { withRetry, isTransientError, TRANSIENT_STATUSES, RETRY }
  from '../src/share/fetchretry.js'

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
function track(p) { pending.push(p); return p }

const noSleep = () => Promise.resolve()
const tickSleep = () => new Promise((r) => setTimeout(r, 0))
const netErr = () => { const e = new Error('fetch failed'); return e }
const httpErr = (status) => { const e = new Error('http_' + status); e.status = status; return e }

// scenario-helper: fetcher die script:[uitkomsten] afloopt
function scripted(outcomes) {
  let i = 0
  const calls = () => i
  const fn = async () => {
    const o = outcomes[Math.min(i++, outcomes.length - 1)]
    if (o instanceof Error) throw o
    return o
  }
  fn.calls = calls
  return fn
}

track((async () => {
  // 1) Backend direct beschikbaar → 1 poging
  {
    const f = scripted([{ ok: true }])
    const res = await withRetry(f, { sleep: noSleep })
    report('direct: eerste poging slaagt', res.ok === true && f.calls() === 1)
  }

  // 2) Backend slaapt → slaat overInitieel, dan OK (cold start)
  {
    const f = scripted([netErr(), httpErr(503), { ok: true }])
    const res = await withRetry(f, { sleep: noSleep })
    report('cold start: transient→success', res.ok === true && f.calls() === 3)
  }

  // 3) Tijdelijke 503-reeks → eventual success
  {
    const f = scripted([httpErr(503), httpErr(503), httpErr(502), { v: 1 }])
    const res = await withRetry(f, { sleep: noSleep })
    report('503-reeks: retry→success', res.v === 1 && f.calls() === 4)
  }

  // 4) Backend blijft onbereikbaar → begrensd, gooit na budget
  {
    const f = scripted([netErr()])
    let threw = null
    try {
      await withRetry(f, { sleep: noSleep, attempts: 4 })
    } catch (e) { threw = e }
    report('onbereikbaar: bounded + throw',
      !!threw && f.calls() === 4, `calls=${f.calls()}`)
  }

  // 5) Permanente 404 → direct falen, geen retries
  {
    const f = scripted([httpErr(404)])
    let threw = null
    try { await withRetry(f, { sleep: noSleep }) } catch (e) { threw = e }
    report('404: permanent → 1 call', threw && f.calls() === 1)
  }

  // 6) 401/403 → permanent
  {
    for (const s of [401, 403, 422]) {
      const f = scripted([httpErr(s)])
      let threw = null
      try { await withRetry(f, { sleep: noSleep }) } catch (e) { threw = e }
      report(`http_${s}: permanent`, threw && f.calls() === 1)
    }
  }

  // 7) Password-fouten worden NOOIT gereed (needsPassword/wrongPassword)
  {
    const pw = new Error('password'); pw.needsPassword = true
    const f = scripted([pw])
    let threw = null
    try { await withRetry(f, { sleep: noSleep }) } catch (e) { threw = e }
    report('password: geen retry', threw && f.calls() === 1)
    report('isTransientError: password→false',
      !isTransientError({ needsPassword: true }) &&
      !isTransientError({ wrongPassword: true }))
  }

  // 8) Annuleren tijdens retry-sleep → AbortError, geen verdere calls
  {
    const ac = new AbortController()
    const f = scripted([netErr()])
    let threw = null
    const p = withRetry(f, {
      sleep: () => { ac.abort(); return tickSleep() },
      signal: ac.signal, attempts: 10,
    }).catch((e) => { threw = e })
    await p
    report('annuleer: AbortError', threw && threw.name === 'AbortError')
    report('annuleer: stops na 1 call', f.calls() === 1)
  }

  // 9) onRetry-callbacks + backoff groots
  {
    const events = []
    const f = scripted([netErr(), netErr(), { ok: 1 }])
    await withRetry(f, {
      sleep: noSleep, jitterMs: 0, baseDelayMs: 100,
      onRetry: (a, e, d) => events.push({ a, d }),
    })
    report('onRetry: 2 events', events.length === 2)
    report('onRetry: backoff stijgt',
      events.length === 2 && events[0].d === 100 && events[1].d === 200,
      JSON.stringify(events))
  }

  // 10) Classificatie-matrix
  {
    report('transient: 500/502/503/504',
      TRANSIENT_STATUSES.every((s) => isTransientError(httpErr(s))))
    report('transient: network (geen status)', isTransientError(netErr()))
    report('transient: status 0', isTransientError({ status: 0 }))
    report('permanent: 400/401/403/404/409/422',
      [400, 401, 403, 404, 409, 422].every((s) => !isTransientError(httpErr(s))))
    report('permanent: null/falsy', !isTransientError(null) && !isTransientError(undefined))
    report('RETRY: attempts begrensd', RETRY.attempts > 0 && RETRY.attempts <= 20)
  }
})())

Promise.all(pending).then(() => {
  summary.textContent = `${passed} passed, ${failed} failed`
  summary.className = failed ? 'fail' : 'pass'
  document.title = failed ? 'FAIL' : 'PASS'
  console.log(`SUMMARY ${passed}/${passed + failed}`)
})

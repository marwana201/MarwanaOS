// WP-SHARE-20 (cold start) — begrensde retry voor transiente fouten.
//
// Render Free slaapt na inactiviteit; de eerste requests krijgen dan
// time-outs, 502/503/504 of een falende fetch. Deze helper herhaalt
// UITSLUITEND die gevallen met backoff + jitter en geeft permanente
// fouten (4xx, auth, invalidatie) direct door — nooit oneindig.
//
// Dependency-injected (sleep/onRetry) zodat hij headless testbaar is
// zonder DOM of echt netwerken.

// HTTP-statussen die "backend waking / tijdelijk" betekenen.
export const TRANSIENT_STATUSES = Object.freeze([500, 502, 503, 504])

export const RETRY = Object.freeze({
  attempts: 7,            // totale pogingen (1 initieel + 6 retries)
  baseDelayMs: 2000,
  maxDelayMs: 30000,
  jitterMs: 1000,
})

/**
 * Is deze fout transient (cold start / tijdelijk) of permanent?
 * - err.status absent (fetch TypeError / timeout) → transient
 * - err.status in TRANSIENT_STATUSES → transient
 * - password-gate (needsPassword/wrongPassword) → NOOIT retry
 * - alle andere HTTP-statussen (401/403/404/422/…) → permanent
 */
export function isTransientError(err) {
  if (!err) return false
  if (err.needsPassword || err.wrongPassword) return false
  if (err.status == null || err.status === 0) return true  // netwerk/timeout
  return TRANSIENT_STATUSES.includes(err.status)
}

const defaultSleep = (ms) => new Promise((r) => setTimeout(r, ms))

/**
 * Roep `fetcher()` herhaaldelijk aan tot succes of permanente fout.
 * `fetcher` mag een waarde teruggeven of een Error throwing met
 * optionele `.status`. Alle attempts delen dezelfde caller-context;
 * er is GEEN staat tussenpogingen (puur transport-niveau).
 *
 * @param {() => Promise<any>} fetcher
 * @param {object} [opts]
 * @param {number} [opts.attempts]   max pogingen in totaal
 * @param {number} [opts.baseDelayMs]
 * @param {number} [opts.maxDelayMs]
 * @param {number} [opts.jitterMs]
 * @param {(ms:number)=>Promise<void>} [opts.sleep]
 * @param {(attempt:number, err:any, delayMs:number)=>void} [opts.onRetry]
 * @param {AbortSignal} [opts.signal]  annuleert tussen pogingen
 * @returns {Promise<any>} resultaat van fetcher() bij eerste succes
 * @throws de laatste fout na het opbruiken van het budget
 */
export async function withRetry(fetcher, opts = {}) {
  const {
    attempts = RETRY.attempts,
    baseDelayMs = RETRY.baseDelayMs,
    maxDelayMs = RETRY.maxDelayMs,
    jitterMs = RETRY.jitterMs,
    sleep = defaultSleep,
    onRetry = () => {},
    signal,
  } = opts
  const aborted = () => {
    if (signal?.aborted) {
      const e = new Error('Annuleren')
      e.name = 'AbortError'
      throw e
    }
  }

  let lastErr = null
  for (let attempt = 1; attempt <= attempts; attempt++) {
    aborted()
    try {
      return await fetcher()
    } catch (err) {
      lastErr = err
      if (!isTransientError(err) || attempt >= attempts) throw err
      const delay = Math.min(
        maxDelayMs,
        baseDelayMs * Math.pow(2, attempt - 1)) +
        Math.floor(Math.random() * jitterMs)
      onRetry(attempt, err, delay)
      await sleep(delay)
      aborted()
    }
  }
  throw lastErr
}

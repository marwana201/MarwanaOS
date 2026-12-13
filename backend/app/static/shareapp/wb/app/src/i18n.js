/**
 * Shared Whiteboard i18n helper wrapping the injected `window.t` bridge.
 * Without the bridge (tests, plain browser) it falls back to the bundled
 * Dutch catalog so UI text never degrades to raw keys.
 */
import { NL } from './i18n-nl.js'

export function t(key, vars) {
  let text
  const fallback = () => Object.prototype.hasOwnProperty.call(NL, key) ? NL[key] : key
  if (typeof window !== 'undefined' && typeof window.t === 'function') {
    text = window.t(key, vars)
    // host-bridge kan een verouderde catalogus hebben (app older dan de
    // locales op schijf): key ongewijzigd terug → NL-fallback per key
    if (text === key) text = fallback()
  } else {
    text = fallback()
  }
  if (vars && typeof vars === 'object' && text !== key) {
    text = String(text).replace(/\{([a-zA-Z0-9_]+)\}/g, (m, k) =>
      Object.prototype.hasOwnProperty.call(vars, k) ? String(vars[k]) : m)
  }
  return text
}

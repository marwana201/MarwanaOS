// WP-SHARE-06 tests: share-eigen i18n-module (src/share/i18n.js).
// Bewijst dat Share vertalingen zelf meebrengt — zonder de algemene
// whiteboard-i18n-infrastructuur (src/i18n.js) — en dat de
// window.t/window.__MARWANA_LANG__ host-injectie correct honoured wordt.
import { t, shareLang, SHARE_NL, SHARE_EN } from '../src/share/i18n.js'
import { ShareUI } from '../src/share/shareui.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0
function report(name, ok, detail = '') {
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = (ok ? 'PASS ' : 'FAIL ') + name + (detail ? '  — ' + detail : '')
  results.appendChild(d)
  if (ok) passed++; else failed++
}

const hadT = typeof window.t === 'function'
const hadLang = '__MARWANA_LANG__' in window
const origT = window.t
const origLang = window.__MARWANA_LANG__
function setEnv({ t: tv, lang } = {}) {
  if (tv === undefined) { if (hadT) window.t = origT; else delete window.t }
  else window.t = tv
  if (lang === undefined) { if (hadLang) window.__MARWANA_LANG__ = origLang; else delete window.__MARWANA_LANG__ }
  else window.__MARWANA_LANG__ = lang
}

try {
  // --- eigen catalogi: parity NL/EN -------------------------------------
  const nlKeys = Object.keys(SHARE_NL)
  const enKeys = Object.keys(SHARE_EN)
  report('catalogus: NL en EN hebben identieke keys',
    JSON.stringify(nlKeys.slice().sort()) === JSON.stringify(enKeys.slice().sort()),
    `${nlKeys.length} NL / ${enKeys.length} EN`)
  report('catalogus: bevat alle share-keys + main.close',
    nlKeys.filter(k => k.startsWith('whiteboard.share.')).length === 59 &&
    nlKeys.includes('whiteboard.main.close'))

  // --- Nederlands --------------------------------------------------------
  setEnv({ t: undefined, lang: 'nl' })
  report('NL: dialog-titel', t('whiteboard.share.dialog_title') === 'Deel je les',
    t('whiteboard.share.dialog_title'))
  report('NL: publish-knop', t('whiteboard.share.publish') === 'Publiceren',
    t('whiteboard.share.publish'))
  report('NL: main.close', t('whiteboard.main.close') === 'Sluiten')

  // --- Engels ------------------------------------------------------------
  setEnv({ lang: 'en' })
  report('EN: dialog-titel', t('whiteboard.share.dialog_title') === 'Share your lesson',
    t('whiteboard.share.dialog_title'))
  report('EN: publish-knop', t('whiteboard.share.publish') === 'Publish',
    t('whiteboard.share.publish'))
  report('EN: main.close', t('whiteboard.main.close') === 'Close')
  report('shareLang() reflecteert injectie', shareLang() === 'en')

  // --- fallback ----------------------------------------------------------
  setEnv({ lang: 'fr' })
  report('fallback: ongeldige taal → NL', t('whiteboard.share.dialog_title') === 'Deel je les')
  report('fallback: ongeldige taal → shareLang nl', shareLang() === 'nl')
  setEnv({ lang: 'en-GB' })
  report('taal: en-GB herkent Engels', t('whiteboard.share.dialog_title') === 'Share your lesson')

  // --- ontbrekende keys --------------------------------------------------
  setEnv({ lang: 'en' })
  report('ontbrekend key → key zelf', t('whiteboard.share.does_not_exist') === 'whiteboard.share.does_not_exist')
  // Kunstmatige EN-leegte simuleren is niet mogelijk zonder mutatie;
  // de NL-fallback-regel is afgedekt door de 'fr'-test hierboven.

  // --- vars-substitutie ----------------------------------------------------
  setEnv({ lang: 'nl' })
  report('vars: {when} substitueert',
    t('whiteboard.share.last_sync', { when: 'zojuist' }) === 'Laatst gesynchroniseerd: zojuist',
    t('whiteboard.share.last_sync', { when: 'zojuist' }))

  // --- navigator-fallback (geen injectie) ----------------------------------
  setEnv({ t: undefined, lang: undefined })
  const navTxt = t('whiteboard.share.dialog_title')
  report('zonder injectie: navigator-taal levert catalogus-tekst',
    navTxt === 'Deel je les' || navTxt === 'Share your lesson', navTxt)

  // --- window.t host-compat -------------------------------------------------
  setEnv({ lang: 'nl', t: (k, v) => k === 'whiteboard.share.dialog_title' ? 'HOST-TEST' : k })
  report('window.t wint als die het key kent', t('whiteboard.share.dialog_title') === 'HOST-TEST')
  report('window.t met onbekend key → eigen catalogus',
    t('whiteboard.share.publish') === 'Publiceren')
  // window.t die het keyRetourneert (ontbreekt in host-catalogus):
  setEnv({ lang: 'en', t: (k) => k })
  report('window.t key-return → eigen EN-catalogus',
    t('whiteboard.share.dialog_title') === 'Share your lesson')

  // --- shareui laadt zonder algemene i18n-module ----------------------------
  report('shareui.js importeert zonder ../i18n.js', typeof ShareUI === 'function')
  const inst = new ShareUI({})
  report('ShareUI instantiateert (geen doc nodig voor constructie)', inst !== null && typeof inst.openShareDialog === 'function')
} finally {
  setEnv()
}

summary.textContent = `${passed} passed, ${failed} failed`

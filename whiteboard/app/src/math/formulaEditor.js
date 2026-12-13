import { t } from '../i18n.js'

// WYSIWYG-formule-editor (MathLive 0.111.4, MIT — vendored offline).
//
// Één dialog die voor BOTH creatie en bewerking dient:
//   openFormulaEditor({ latex?, mathjson? }) → Promise<{latex, mathjson}|null>
//
// Het math-field is de ENIGE invoer; LaTeX is voor de gebruiker onzichtbaar.
// Virtueel toetsenbord is handmatig schakelbaar (digibord-vriendelijk);
// fysiek toetsenbord werkt native (smartMode: x^2, sqrt(x), …).
// Tab/Shift+Tab/pijltjes navigeren structureel — MathLive-native.

let mlReady = null
function mathlive() {
  if (!mlReady) mlReady = import('../../vendor/mathlive/mathlive.min.mjs')
  return mlReady
}

// hangsende "sluit de editor" van een eerder geopende dialog — voorkomt
// dat een dubbele open de eerste Promise eeuwig pending laat
let pendingClose = null

export async function openFormulaEditor({ latex = null, mathjson = null } = {}) {
  await mathlive() // registreert <math-field>

  pendingClose?.(null)
  const old = document.getElementById('formula-editor')
  if (old) old.remove()
  const wrap = document.createElement('div')
  wrap.id = 'formula-editor'
  wrap.className = 'modal-backdrop'
  const dlg = document.createElement('div')
  dlg.className = 'modal export-modal formula-modal'

  const head = document.createElement('div')
  head.className = 'modal-title'
  head.textContent = t('whiteboard.formula_editor.title')
  dlg.appendChild(head)

  const fieldWrap = document.createElement('div')
  fieldWrap.className = 'formula-field'
  const mf = document.createElement('math-field')
  mf.setAttribute('math-virtual-keyboard-policy', 'manual')
  mf.style.cssText = 'width:100%;font-size:22px;min-height:56px;'
  if (mathjson) mf.setValue(mathjson, 'math-json')
  else if (latex) mf.value = latex
  fieldWrap.appendChild(mf)
  dlg.appendChild(fieldWrap)

  // virtual keyboard-toggle (alleen zichtbaar als het paneel bestaat)
  const vkBtn = document.createElement('button')
  vkBtn.className = 'btn ghost formula-vk'
  vkBtn.textContent = t('whiteboard.formula_editor.vk_initial')
  vkBtn.style.display = 'none'
  const syncVk = () => {
    const vis = !!window.mathVirtualKeyboard?.visible
    vkBtn.textContent = vis ? t('whiteboard.formula_editor.vk_hide') : t('whiteboard.formula_editor.vk_show')
    vkBtn.classList.toggle('on', vis)
  }
  vkBtn.onclick = () => {
    const vk = window.mathVirtualKeyboard
    if (!vk) return
    if (vk.visible) vk.hide(); else vk.show()
    setTimeout(syncVk, 60)
  }
  window.mathVirtualKeyboard?.addEventListener?.('virtual-keyboard-toggle', syncVk)
  dlg.appendChild(vkBtn)
  // paneel kan async laden; toggle tonen zodra het bestaat
  const vkWatch = setInterval(() => {
    if (window.mathVirtualKeyboard) { vkBtn.style.display = ''; clearInterval(vkWatch) }
  }, 200)
  setTimeout(() => clearInterval(vkWatch), 8000)

  const btns = document.createElement('div')
  btns.className = 'modal-actions'
  const cancel = document.createElement('button'); cancel.className = 'btn ghost'; cancel.textContent = t('whiteboard.formula_editor.cancel')
  const ok = document.createElement('button'); ok.className = 'btn'; ok.textContent = t('whiteboard.formula_editor.ok')
  btns.append(cancel, ok)
  dlg.appendChild(btns)
  wrap.appendChild(dlg)
  document.body.appendChild(wrap)

  return new Promise((resolve) => {
    let settled = false
    const done = (val) => {
      if (settled) return
      settled = true
      if (pendingClose === done) pendingClose = null
      clearInterval(vkWatch)
      window.mathVirtualKeyboard?.removeEventListener?.('virtual-keyboard-toggle', syncVk)
      window.mathVirtualKeyboard?.hide?.()
      wrap.remove()
      resolve(val)
    }
    pendingClose = done
    ok.onclick = () => {
      const latexOut = (mf.getValue('latex') || '').trim()
      if (!latexOut) { done(null); return }
      // MathJSON is de voorkeur-canonieke representatie, maar
      // MathLive 0.111 heeft getValue('math-json') verwijderd; het
      // vereist de CortexJS Compute Engine (nog niet meegevenderd).
      // LaTeX is de vereiste basisrepresentatie — structured en
      // round-trip-safe. Probeer CE als die toch geladen is.
      let mj = null
      try {
        const raw = mf.getValue('math-json')
        mj = typeof raw === 'string' ? JSON.parse(raw) : raw
      } catch { mj = null }
      if (!mj) {
        try {
          const ce = window.MathfieldElement?.computeEngine
          if (ce?.parse) mj = ce.parse(latexOut).json
        } catch { mj = null }
      }
      done({ latex: latexOut, mathjson: mj })
    }
    cancel.onclick = () => done(null)
    wrap.addEventListener('pointerdown', (e) => { if (e.target === wrap) done(null) })
    dlg.addEventListener('keydown', (e) => {
      e.stopPropagation()
      if (e.key === 'Escape') done(null)
      // Enter binnen math-field is content-enter; alleen outside-elementen OK'en
      if (e.key === 'Enter' && e.target === dlg) ok.click()
    })
    setTimeout(() => mf.focus(), 60)
  })
}

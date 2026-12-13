// Rich Text run-model (3C.9R1-B) — runs-gebaseerde tekstsegmenten voor
// QD-tekstobjecten (`text`/`note`). Zelfstandig, dependency-vrij, pure
// functies: geen mutatie van input, geen editor-/render-koppeling.
//
// Datamodel (props van een shape):
//   props.text  — canonical PLAINTEXT-mirror: concat van alle runs.
//   props.runs  — optionele array [{ text, style? }]; style is een
//                 compacte delta { b?, i?, u?, font?, size?, color? }.
//                 Ontbrekende style-velden erven de object-defaults
//                 (props.font/size/color). Ontbreekt `runs` helemaal
//                 (legacy), dan geldt één impliciete run met de
//                 objectbrede style.
//
// Opslag-invarianten:
//   - props.text === runsToPlainText(props.runs) altijd.
//   - runs-arrays worden genormaliseerd opgeslagen: lege runs weg,
//     identieke aangrenzende stijlen gemerged.
//   - De runs-prop wordt weggelaten wanneer GEEN run een niet-lege
//     style heeft — dan is plain text canoniek en DUPliceert runs
//     niets (compat met legacy-documenten).
//
// Indexconventie: offsets zijn UTF-16 code-units (String.length /
// slice-semantiek) — identiek aan textarea.selectionStart/End en
// DOM-selectie. Een emoji/surrogaatpaar telt als 2 units. De
// DOM↔runs-mapping in R1-D sluit op deze conventie aan.
//
// scope: alleen `text`/`note`-content. Math-`expressie`.props.text en
// geo-`label` zijn aparte domeinen en vallen hier buiten.

export const RUN_STYLE_KEYS = ['b', 'i', 'u', 'font', 'size', 'color']

// ---------- style helpers ---------------------------------------------------

// stripMeaningless: onbeduidende waarden (undefined/null/false/'')
// horen niet in een genormaliseerde style — ze erven toch al.
// b/i/u zijn flags: canoniek boolean, zodat 1 en true never mismatched
// in styleEq/merge. font/size/color behouden hun waarde.
const RUN_FLAG_KEYS = new Set(['b', 'i', 'u'])
function cleanStyle(style) {
  const out = {}
  if (!style || typeof style !== 'object') return out
  for (const k of RUN_STYLE_KEYS) {
    const v = style[k]
    if (v === undefined || v === null || v === false || v === '') continue
    out[k] = RUN_FLAG_KEYS.has(k) ? true : v
  }
  return out
}

function styleEq(a, b) {
  const ka = Object.keys(a), kb = Object.keys(b)
  if (ka.length !== kb.length) return false
  for (const k of ka) if (a[k] !== b[k]) return false
  return true
}

function sameRunStyle(r, style) {
  const rs = r.style || {}
  return styleEq(rs, style)
}

// canonieke run-vorm: style alleen meegeven als hij niet-leeg is
function canonRun(text, style) {
  const r = { text }
  if (style && Object.keys(style).length) r.style = { ...style }
  return r
}

// ---------- core operaties ---------------------------------------------------

// Genormaliseerde kopie van een runs-array: lege runs weg, identieke
// aangrenzende stijlen gemerged, input nooit gemuteerd.
export function normalizeRuns(runs) {
  if (!Array.isArray(runs)) return []
  const out = []
  for (const r of runs) {
    const text = String(r?.text ?? '')
    if (!text) continue
    const style = cleanStyle(r?.style)
    const last = out[out.length - 1]
    if (last && sameRunStyle(last, style)) last.text += text
    else out.push(canonRun(text, style))
  }
  return out
}

// expliciete merge-helper (zelfde invariants als normalizeRuns)
export function mergeAdjacentRuns(runs) {
  return normalizeRuns(runs)
}

export function runsToPlainText(runs) {
  if (!Array.isArray(runs)) return ''
  let s = ''
  for (const r of runs) s += r?.text ?? ''
  return s
}

///plaintext → runs: lege tekst = geen runs; style optioneel.
export function plainTextToRuns(text, style) {
  const t = String(text ?? '')
  if (!t) return []
  const st = cleanStyle(style)
  return [canonRun(t, st)]
}

// Splits de run die `offset` (UTF-16 units, gecumuleerd over runs)
// bevat in tweeën. Retourneert { before, after } — genormaliseerde
// arrays; offset op een run-grens splitst niet onnodig.
export function splitRunAt(runs, offset) {
  const rs = normalizeRuns(runs)
  const total = runsToPlainText(rs).length
  const off = Math.max(0, Math.min(offset | 0, total))
  if (off <= 0) return { before: [], after: rs }
  if (off >= total) return { before: rs, after: [] }
  let acc = 0
  for (let i = 0; i < rs.length; i++) {
    const len = rs[i].text.length
    if (off < acc + len) {
      const cut = off - acc
      const left = canonRun(rs[i].text.slice(0, cut), rs[i].style)
      const right = canonRun(rs[i].text.slice(cut), rs[i].style)
      return {
        before: normalizeRuns([...rs.slice(0, i), left]),
        after: normalizeRuns([right, ...rs.slice(i + 1)]),
      }
    }
    acc += len
  }
  return { before: rs, after: [] }
}

// Past `patch` toe op het range [start,end) over de runs. Patch-wardes:
//,false/''` =-verwijder de style-sleutel; overig = zet. Genormaliseerde
// output; start>=end of clamps buiten de tekst = ongewijzigde kopie.
export function applyStyleToRange(runs, start, end, patch) {
  const rs = normalizeRuns(runs)
  const total = runsToPlainText(rs).length
  const a = Math.max(0, Math.min(start | 0, total))
  const b = Math.max(0, Math.min(end | 0, total))
  if (!(b > a) || !patch || typeof patch !== 'object') return rs
  // head/mid/tail: splits op a, dan de rest op b-a
  const { before: head, after: rest } = splitRunAt(rs, a)
  const { before: mid, after: tail } = splitRunAt(rest, b - a)
  const styled = mid.map((r) => {
    const style = { ...(r.style || {}) }
    for (const k of RUN_STYLE_KEYS) {
      if (!(k in patch)) continue
      const v = patch[k]
      if (v === undefined || v === null || v === false || v === '') delete style[k]
      else style[k] = v
    }
    return canonRun(r.text, style)
  })
  return normalizeRuns([...head, ...styled, ...tail])
}

// ---------- props-laag: de centrale invariant -------------------------------

// Effectieve runs van een props-object: echte runs of de impliciete
// single-run voor legacy-objecten (zonder runs).
export function effectiveRuns(props) {
  if (Array.isArray(props?.runs)) return normalizeRuns(props.runs)
  return plainTextToRuns(props?.text, null)
}

// Canonieke plaintext van een props-object (mirror heeft voorrang;
// valt terug op runs-concat voor robustness).
export function plainTextOf(props) {
  if (props && typeof props.text === 'string') return props.text
  return runsToPlainText(effectiveRuns(props))
}

// Runs zoals ze in props opgeslagen horen te worden: genormaliseerd,
// of `null` als geen run een niet-lege style heeft (dan is plain text
// canoniek en opslaan van runs zou alleen dupliceren).
export function runsForStorage(runs) {
  const nr = normalizeRuns(runs)
  return nr.some((r) => r.style && Object.keys(r.style).length) ? nr : null
}

// Zet runs op een props-object → NIEUWE props met correcte mirror.
// runs=null/[] maakt het object plaintext-only (runs-prop verdwijnt).
export function propsWithRuns(props, runs) {
  const base = { ...(props || {}) }
  const nr = normalizeRuns(runs)
  base.text = runsToPlainText(nr)
  const st = runsForStorage(nr)
  if (st) base.runs = st
  else delete base.runs
  return base
}

// Plaintext-only schrijfpad: zet props.text en verwijdert runs
// (bewuste plaintext-herziening — verliest run-styling per definitie;
// callers die styling willen behouden gebruiken propsWithRuns).
export function propsWithPlainText(props, text) {
  const base = { ...(props || {}) }
  base.text = String(text ?? '')
  delete base.runs
  return base
}

// De centrale invariant-functie:.Sync een bestaand props-object naar
// de canonieke vorm — mirror herberekenen, runs normaliseren of
// weglaten als ze nothing-style toevoegen. Gebruikt door tests en
// latere editor-paden; gooit nooit, mutateert niet.
export function syncRichText(props) {
  const p = props || {}
  if (Array.isArray(p.runs)) return propsWithRuns(p, p.runs)
  return { ...p, text: typeof p.text === 'string' ? p.text : '' }
}

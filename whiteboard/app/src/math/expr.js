// Veilige wiskundige expressie-parser — GEEN eval/new Function.
// Tokenizer + recursive-descent parser met expliciete whitelist.
// Voor.beeld: "2x^2 + sin(pi/2) - sqrt(4)" → fn(x)

const FUNCS = {
  sin: Math.sin, cos: Math.cos, tan: Math.tan,
  asin: Math.asin, acos: Math.acos, atan: Math.atan,
  sinh: Math.sinh, cosh: Math.cosh, tanh: Math.tanh,
  sqrt: Math.sqrt, cbrt: Math.cbrt, abs: Math.abs,
  ln: Math.log, log: Math.log10, exp: Math.exp,
  floor: Math.floor, ceil: Math.ceil, round: Math.round,
  pow: Math.pow, min: Math.min, max: Math.max,
}
const CONSTS = { pi: Math.PI, e: Math.E, tau: Math.PI * 2 }

// tokenize: getal, identifier, operator, haakjes, komma
function tokenize(src) {
  const tokens = []
  let i = 0
  while (i < src.length) {
    const c = src[i]
    if (/\s/.test(c)) { i++; continue }
    if (/[0-9.]/.test(c)) {
      let j = i
      while (j < src.length && /[0-9.]/.test(src[j])) j++
      if (j < src.length && /[eE]/.test(src[j]) && /[+\-0-9]/.test(src[j + 1] || '')) {
        j++
        if (src[j] === '+' || src[j] === '-') j++
        while (j < src.length && /[0-9]/.test(src[j])) j++
      }
      const n = Number(src.slice(i, j))
      if (!Number.isFinite(n)) throw new Error('Ongeldig getal')
      tokens.push({ t: 'num', v: n }); i = j; continue
    }
    if (/[a-zA-Z_]/.test(c)) {
      let j = i
      while (j < src.length && /[a-zA-Z0-9_]/.test(src[j])) j++
      tokens.push({ t: 'id', v: src.slice(i, j).toLowerCase() }); i = j; continue
    }
    if ('+-*/^(),'.includes(c)) { tokens.push({ t: 'op', v: c }); i++; continue }
    throw new Error(`Onverwacht teken: ${c}`)
  }
  tokens.push({ t: 'end' })
  return tokens
}

// AST-parser: expr → term → factor → unary → power → primary
export function parseExpr(src) {
  if (typeof src !== 'string' || !src.trim() || src.length > 500) throw new Error('Lege uitdrukking vast')
  const toks = tokenize(src)
  let pos = 0
  const peek = () => toks[pos]
  const next = () => toks[pos++]
  const expect = (v) => { const t = next(); if (t.v !== v) throw new Error(`Verwacht '${v}'`) }

  function parseExpr() {
    let n = parseTerm()
    while (peek().v === '+' || peek().v === '-') {
      const op = next().v
      n = op === '+' ? ['+', n, parseTerm()] : ['-', n, parseTerm()]
    }
    return n
  }
  function parseTerm() {
    let n = parseUnary()
    while (peek().v === '*' || peek().v === '/') {
      const op = next().v
      n = [op, n, parseUnary()]
    }
    return n
  }
  function parseUnary() {
    if (peek().v === '-') { next(); return ['neg', parseUnary()] }
    if (peek().v === '+') { next(); return parseUnary() }
    return parsePower()
  }
  function parsePower() {
    const base = parsePrimary()
    if (peek().v === '^') { next(); return ['^', base, parseUnary()] } // rechtsassoc
    return base
  }
  function parsePrimary() {
    const t = next()
    if (t.t === 'num') return ['num', t.v]
    if (t.t === 'id') {
      const name = t.v
      if (peek().v === '(') {
        if (!(name in FUNCS)) throw new Error(`Onbekende functie: ${name}`)
        next()
        const args = [parseExpr()]
        while (peek().v === ',') { next(); args.push(parseExpr()) }
        expect(')')
        const binary = ['pow', 'min', 'max'].includes(name)
        if (binary ? args.length !== 2 : args.length !== 1) throw new Error(`Verkeerd aantal argumenten: ${name}`)
        return ['call', name, args]
      }
      if (name === 'x') return ['var']
      if (name in CONSTS) return ['num', CONSTS[name]]
      throw new Error(`Onbekende identifier: ${name}`)
    }
    if (t.v === '(') { const n = parseExpr(); expect(')'); return n }
    throw new Error('Ongeldige expressie')
  }

  const ast = parseExpr()
  if (peek().t !== 'end') throw new Error('Onverwachte tekst na expressie')

  // recursiediepte-limiet: legitimie expressies zijn ondiep, maar een
  // geperst document of synthetische AST kan dieper nestelen — zonder
  // guard loopt ev() in stack overflow (parser-input is ≤500 tekens,
  // dus ~250 geneste haakjes is de theoretische max; 512 dekt dat ruim
  // en breekt oneindige/cyclische AST's af)
  const MAX_EV_DEPTH = 512
  function ev(node, x, depth = 0) {
    if (depth > MAX_EV_DEPTH) return NaN
    switch (node[0]) {
      case 'num': return node[1]
      case 'var': return x
      case 'neg': return -ev(node[1], x, depth + 1)
      case '+': return ev(node[1], x, depth + 1) + ev(node[2], x, depth + 1)
      case '-': return ev(node[1], x, depth + 1) - ev(node[2], x, depth + 1)
      case '*': return ev(node[1], x, depth + 1) * ev(node[2], x, depth + 1)
      case '/': { const d = ev(node[2], x, depth + 1); return d === 0 ? NaN : ev(node[1], x, depth + 1) / d }
      case '^': return Math.pow(ev(node[1], x, depth + 1), ev(node[2], x, depth + 1))
      case 'call': {
        const f = FUNCS[node[1]]
        if (!f) return NaN
        if (['pow', 'min', 'max'].includes(node[1])) {
          return f(ev(node[2][0], x, depth + 1), ev(node[2][1], x, depth + 1))
        }
        return f(ev(node[2][0], x, depth + 1))
      }
    }
    return NaN
  }

  return {
    ast,
    src: src.trim(),
    f(x) { return ev(ast, x) },
    // genormaliseerde weergave (voorkomt injectie in UI)
    label: src.trim().slice(0, 120),
  }
}

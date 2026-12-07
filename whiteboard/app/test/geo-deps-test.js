// GeometryDependencyGraph & GeometrySolver foundation tests (G0-B)
// — pure unit-tests: deps.js/solve.js hebben geen app-boot nodig.
// Pattern: #results/#summary zoals de andere app/test-suites.

import {
  buildGraph, resolveAnchors, getDependents, wouldCycle, topoOrder,
  findCycles, findBlocked,
} from '../src/math/deps.js'
import {
  GEO_EPS, GEO_LINE_LEN, GEO_STATUS,
  distanceBetween, dotProduct, normalizeVector, directionOf,
  midpointOf, perpendicularDirection, parallelThrough,
  perpendicularThrough, perpendicularBisectorOf, angleBetween,
} from '../src/math/solve.js'

const results = document.getElementById('results')
const summary = document.getElementById('summary')
let passed = 0, failed = 0

function report(name, ok, detail = '') {
  if (ok) passed++; else failed++
  const d = document.createElement('div')
  d.className = ok ? 'pass' : 'fail'
  d.textContent = `${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`
  results.appendChild(d)
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  — ' + detail : ''}`)
}

const near = (a, b, eps = 1e-9) => a != null && b != null && Math.abs(a - b) <= eps
const nearPt = (p, x, y, eps = 1e-9) =>
  p && near(p.x, x, eps) && near(p.y, y, eps)
const isObj = (v) => v && typeof v === 'object' && !Array.isArray(v)
const j = (x) => JSON.stringify(x)
const kinds = (issues) => issues.map((i) => i.kind)

// object-fabriek: {id, anchors?}
const O = (id, anchors) => (anchors === undefined ? { id } : { id, anchors })

// =====================================================================
// GRAPH-TESTS
// =====================================================================

// 1. lege graph
{
  const g = buildGraph([])
  report('graph: lege array', g.parents.size === 0 && g.children.size === 0 && g.issues.length === 0)
  const t = topoOrder(g)
  report('graph: topoOrder leeg', t.ok && t.order.length === 0)
}

// 2. één onafhankelijk object
{
  const g = buildGraph([O('a'), O('b'), O('c')])
  report('graph: onafhankelijke objecten', g.parents.size === 0 && g.children.size === 0 && g.issues.length === 0)
  report('graph: topoOrder zonder dependents', topoOrder(g).order.length === 0)
}

// 3. één parent één child
{
  const g = buildGraph([O('p'), O('c', ['p'])])
  report('graph: parent-edge', g.parents.get('c')?.has('p') && g.children.get('p')?.has('c'))
  const deps = getDependents(g, ['p'])
  report('graph: getDependents', deps.size === 1 && deps.has('c'))
  const t = topoOrder(g)
  report('graph: topoOrder 1-1', t.ok && t.order.length === 1 && t.order[0] === 'c')
}

// 4. meerdere parents
{
  const g = buildGraph([O('a'), O('b'), O('c'), O('m', ['a', 'b'])])
  report('graph: meerdere parents', g.parents.get('m')?.size === 2)
  // changedIds=[a] → subtree bevat m; b is parent buiten S → blokkeert niet
  const t = topoOrder(g, ['a'])
  report('graph: subtree topoOrder', t.ok && t.order.length === 1 && t.order[0] === 'm')
}

// 5. meerdere children
{
  const g = buildGraph([O('p'), O('c1', ['p']), O('c2', ['p']), O('c3', ['p'])])
  report('graph: meerdere children', g.children.get('p')?.size === 3)
  report('graph: getDependents breed', getDependents(g, ['p']).size === 3)
}

// 6. meerdere dependency-niveaus (keten)
{
  // a → b → c → d (b hangt van a, c van b, d van c)
  const g = buildGraph([O('a'), O('b', ['a']), O('c', ['b']), O('d', ['c'])])
  const t = topoOrder(g, ['a'])
  const pos = (id) => t.order.indexOf(id)
  report('graph: keten topo-volgorde',
    t.ok && t.order.length === 3 && pos('b') < pos('c') && pos('c') < pos('d'),
    t.order.join(','))
}

// 7. deterministische topologische volgorde
{
  const mk = () => [
    O('a'), O('b'), O('c'), O('d'), O('e'),
    O('x1', ['a', 'b']), O('x2', ['b', 'c']), O('x3', ['c', 'd']),
    O('y1', ['x1', 'x2']), O('y2', ['x2', 'x3']), O('z', ['y1', 'y2']),
  ]
  const t1 = topoOrder(buildGraph(mk()))
  const t2 = topoOrder(buildGraph(mk()))
  report('graph: determinisme', t1.ok && j(t1.order) === j(t2.order), t1.order.join(','))
}

// 8. alleen relevante subtree
{
  const g = buildGraph([
    O('a'), O('b'), O('la', ['a']), O('lb', ['b']),
    O('deep', ['la']), O('lonely', ['b']),
  ])
  const deps = getDependents(g, ['a'])
  report('graph: subtree isolatie', deps.size === 2 && deps.has('la') && deps.has('deep') && !deps.has('lb') && !deps.has('lonely'))
  const t = topoOrder(g, ['a'])
  report('graph: topoOrder subtree', t.ok && t.order.length === 2 && t.order.includes('la') && t.order.includes('deep') && !t.order.includes('lb'))
}

// 9. zelfreferentie afgewezen
{
  const g = buildGraph([O('a', ['a'])])
  report('graph: zelfreferentie', kinds(g.issues).includes('self-anchor') && g.parents.size === 0 && g.children.size === 0)
  const r = resolveAnchors([O('a', ['a'])])
  report('graph: resolveAnchors zelfref', !r.ok && r.missing.length === 0)
}

// 10. circulaire afhankelijkheid
{
  const g = buildGraph([O('a', ['b']), O('b', ['a'])])
  // edges: children[b]={a}, children[a]={b} — beide in cyclus
  const t = topoOrder(g)
  report('graph: cyclus gedetecteerd', !t.ok && t.cyclic.length === 2, `cyclic=${t.cyclic}`)
  report('graph: cyclus findCycles', findCycles(g).length >= 1)
  // keten a→b→c: 'a' laten afhangen van 'c' sluit de lus
  const g2 = buildGraph([O('a'), O('b', ['a']), O('c', ['b'])])
  report('graph: wouldCycle detecteert', wouldCycle(g2, 'c', ['a']) === false && wouldCycle(g2, 'a', ['c']) === true)
}

// 11. ontbrekende parent gerapporteerd
{
  const objs = [O('c', ['ghost', 'p']), O('p')]
  const g = buildGraph(objs)
  const miss = g.issues.filter((i) => i.kind === 'missing-anchor')
  report('graph: missing-anchor issue', miss.length === 1 && miss[0].anchor === 'ghost' && miss[0].id === 'c')
  report('graph: missing parent géén edge', !g.children.has('ghost'))
  report('graph: parents bevat wél declaratie', g.parents.get('c')?.has('ghost'))
  const r = resolveAnchors(objs)
  report('graph: resolveAnchors missing', r.ok && r.missing.length === 1) // missing ≠ structureel ongeldig
  // topoOrder: c's in-degree in S… c is only child; ghost niet in S → c ready
  const t = topoOrder(g)
  report('graph: topoOrder met missing parent', t.ok && t.order[0] === 'c')
}

// 12. dubbele object-ID's afgewezen
{
  const g = buildGraph([O('a'), O('a'), O('b', ['a'])])
  report('graph: duplicate-id', kinds(g.issues).includes('duplicate-id'))
  const r = resolveAnchors([O('a'), O('a')])
  report('graph: resolveAnchors dup !ok', !r.ok)
}

// 13. pagina-isolatie (twee "pagina's" = twee calls, geen shared state)
{
  const g1 = buildGraph([O('p'), O('c', ['p'])])
  const g2 = buildGraph([O('p'), O('c')]) // zelfde id's, andere pagina
  report('graph: pagina-isolatie', g1.children.size === 1 && g2.children.size === 0)
}

// 14. inputobjecten ongemuteerd
{
  const objs = [O('a'), O('b', ['a'])]
  const before = JSON.stringify(objs)
  buildGraph(objs); resolveAnchors(objs)
  topoOrder(buildGraph(objs), ['a']); getDependents(buildGraph(objs), ['a'])
  report('graph: input ongemuteerd', JSON.stringify(objs) === before)
}

// 15. grote graph zonder stack overflow (iteratief)
{
  // 5000-keten: elk object hangt af van het vorige
  const N = 5000
  const objs = [O('n0')]
  for (let i = 1; i < N; i++) objs.push(O('n' + i, ['n' + (i - 1)]))
  const t0 = performance.now()
  const g = buildGraph(objs)
  const t1 = performance.now()
  const t = topoOrder(g)
  const t2 = performance.now()
  report('graph: 5000-keten geen stack overflow', t.ok && t.order.length === N - 1)
  console.log(`PERF deep-chain-5000 build=${(t1 - t0).toFixed(1)}ms topo=${(t2 - t1).toFixed(1)}ms`)
}

// 16. wouldCycle — pre-check varianten
{
  const g = buildGraph([O('a'), O('b', ['a']), O('c', ['b'])])
  report('graph: wouldCycle false (nieuw kind)', !wouldCycle(g, 'n', ['a']))
  report('graph: wouldCycle true (sluit keten)', wouldCycle(g, 'a', ['c']))
  report('graph: wouldCycle self', wouldCycle(g, 'a', ['a']))
  report('graph: wouldCycle leeg', !wouldCycle(g, 'n', []))
}

// =====================================================================
// HARDENING — cyclus-SCC-correctheid (findCycles/findBlocked)
// =====================================================================

// H1. eenvoudige cyclus A↔B
{
  const g = buildGraph([O('a', ['b']), O('b', ['a'])])
  const c = findCycles(g)
  report('hardening: 2-cyclus SCC', c.length === 1 && c[0].length === 2 && c[0].includes('a') && c[0].includes('b'))
  report('hardening: 2-cyclus geen blocked', findBlocked(g).length === 0)
}

// H2. meerdere onafhankelijke cycli
{
  // a↔b en c↔d als aparte componenten
  const g = buildGraph([
    O('a', ['b']), O('b', ['a']),
    O('c', ['d']), O('d', ['c']),
    O('free'),
  ])
  const c = findCycles(g)
  report('hardening: twee cycli', c.length === 2, `cycles=${JSON.stringify(c)}`)
  const flat = c.flat().sort()
  report('hardening: twee cycli leden', j(flat) === j(['a', 'b', 'c', 'd']))
}

// H3. cyclus + één downstream-dependent
// a→b→c→a cyclus, d hangt af van a ⇒ d is blocked, géén cyclus-lid
{
  const g = buildGraph([
    O('a', ['c']), O('b', ['a']), O('c', ['b']), // a←c←b←a cyclus
    O('d', ['a']),
    O('ok', ['d']), // tweedegraadse blocked
  ])
  const c = findCycles(g)
  report('hardening: cyclus+d: cyclusCorrect', c.length === 1 && j([...c[0]].sort()) === j(['a', 'b', 'c']), JSON.stringify(c))
  const bl = findBlocked(g)
  report('hardening: cyclus+d: blocked', j(bl.sort()) === j(['d', 'ok']), `blocked=${bl}`)
  const t = topoOrder(g)
  report('hardening: topoOrder cyclic/blocked', !t.ok && t.cyclic.length === 3 && t.blocked.length === 2, `cyc=${t.cyclic} blk=${t.blocked}`)
}

// H4. cyclus met meerdere downstream-niveaus + gemengde afhaak
{
  const g = buildGraph([
    O('x', ['y']), O('y', ['x']),          // cyclus x↔y
    O('l1', ['x']),                        // level-1 blocked
    O('l2', ['l1']),                       // level-2 blocked
    O('mix', ['l2', 'x']),                 // hangt aan blocked én cyclus
    O('fine', ['l2']),                     //    blocked
  ])
  const c = findCycles(g)
  report('hardening: multi-level cyclus', c.length === 1 && c[0].length === 2)
  const bl = findBlocked(g).sort()
  report('hardening: multi-level blocked', j(bl) === j(['fine', 'l1', 'l2', 'mix']), `blocked=${bl}`)
}

// H5. gedeelde afhankelijke node (hangt aan cyclus én gewone parent)
{
  const g = buildGraph([
    O('p'), O('a', ['b']), O('b', ['a']),  // cyclus a↔b
    O('shared', ['a', 'p']),               // shared parent p is fine, a is cyclus
  ])
  const bl = findBlocked(g)
  report('hardening: shared node blocked', bl.includes('shared'))
  const c = findCycles(g)
  report('hardening: shared node niet cyclus', !c.flat().includes('shared') && !c.flat().includes('p'))
}

// H6. self-loop (self-anchor is structureel ongeldig, geen SCC-cyclus)
{
  const objs = [O('a', ['a'])]
  const g = buildGraph(objs)
  const r = resolveAnchors(objs)
  report('hardening: self-loop structureel', !r.ok && kinds(r.issues).includes('self-anchor'))
  report('hardening: self-loop geen SCC', findCycles(g).length === 0)
  const t = topoOrder(g)
  report('hardening: self-loop hard block', !t.ok && t.invalid === true)
}

// H7. acyclische graph → geen cycli, geen blocked
{
  const g = buildGraph([O('a'), O('b', ['a']), O('c', ['b']), O('d', ['a', 'b'])])
  report('hardening: acyclisch geen cyclus', findCycles(g).length === 0 && findBlocked(g).length === 0)
  report('hardening: acyclisch topoOrder ok', topoOrder(g).ok)
}

// H8. grote graph met meerdere cycli + blocked-takken
{
  const objs = []
  // 3 cycli van elk 4 nodes + 2 blocked niveaus eronder + 100 vrije ketens
  for (let k = 0; k < 3; k++) {
    const base = 'k' + k
    for (let i = 0; i < 4; i++) objs.push(O(`${base}n${i}`, [`${base}n${(i + 3) % 4}`]))
    objs.push(O(`${base}b1`, [`${base}n0`]))
    objs.push(O(`${base}b2`, [`${base}b1`]))
  }
  for (let i = 0; i < 100; i++) objs.push(O('f' + i, i ? ['f' + (i - 1)] : undefined))
  const g = buildGraph(objs)
  const c = findCycles(g)
  const bl = findBlocked(g)
  report('hardening: grote graph 3 cycli', c.length === 3 && c.every((x) => x.length === 4), `cycles=${c.length}`)
  report('hardening: grote graph blocked', bl.length === 6, `blocked=${bl.length}`)
  // determinisme
  const c2 = findCycles(buildGraph(objs))
  report('hardening: cyclus determinisme', j(c) === j(c2))
}

// H9. deterministische output (zelfde input ⇒ zelfde output)
{
  const objs = [O('a', ['c']), O('b', ['a']), O('c', ['b']), O('d', ['a']), O('e', ['d'])]
  const r1 = resolveAnchors(objs)
  const r2 = resolveAnchors(objs)
  report('hardening: resolveAnchors deterministisch', j(r1.cycles) === j(r2.cycles) && j(r1.blocked) === j(r2.blocked))
}

// H10. geen stack overflow bij diepe graph met cyclus onderin
{
  const N = 3000
  const objs = [O('n0', ['n1'])] // cyclus n0↔n1 onderin keten
  objs.push(O('n1', ['n0']))
  for (let i = 2; i < N; i++) objs.push(O('n' + i, ['n' + (i - 1)]))
  const g = buildGraph(objs)
  const c = findCycles(g)
  const bl = findBlocked(g)
  report('hardening: deep+cyclus geen overflow', c.length === 1 && bl.length === N - 2, `cyc=${c.length} blk=${bl.length}`)
}

// =====================================================================
// HARDENING — duplicate-ID contract
// =====================================================================

// D1. dubbele ID's zonder anchors
{
  const objs = [O('a'), O('a'), O('b')]
  const g = buildGraph(objs)
  const r = resolveAnchors(objs)
  report('dup: zonder anchors issue', kinds(g.issues).includes('duplicate-id'))
  report('dup: resolveAnchors !ok', !r.ok)
  report('dup: graph.ok false', g.ok === false)
  const t = topoOrder(g)
  report('dup: topoOrder hard block', !t.ok && t.invalid === true && t.order.length === 0)
}

// D2. dubbele ID's mét anchors
{
  const objs = [O('a'), O('a', ['p']), O('p'), O('c', ['a'])]
  const g = buildGraph(objs)
  const r = resolveAnchors(objs)
  report('dup: met anchors issue', kinds(g.issues).includes('duplicate-id'))
  report('dup: met anchors !ok', !r.ok && g.ok === false)
  // child 'c' verwijst naar dup-id 'a' — ambigu, moet geblokkeerd zijn
  report('dup: child-ambig blocker', !topoOrder(g).ok)
}

// D3. child naar dubbele ID: dup-object wordt volledig overgeslagen
// (first-wins) — zíjn anchors worden niet verwerkt; de ambiguïteit
// zelf is de structurele fout die alles blokkeert.
{
  const objs = [O('a'), O('a', ['ghost']), O('c', ['a'])]
  const r = resolveAnchors(objs)
  report('dup+missing: !ok', !r.ok)
  report('dup+missing: dup-anchors overgeslagen', r.missing.length === 0)
  report('dup+missing: issues deterministisch', j(r.issues.map((i) => i.kind).sort()) === j(['duplicate-id']))
}

// D4. geen mutatie bij dup-diagnostiek
{
  const objs = [O('a'), O('a', ['p']), O('p'), O('c', ['a'])]
  const before = JSON.stringify(objs)
  buildGraph(objs); resolveAnchors(objs); topoOrder(buildGraph(objs))
  report('dup: input ongemuteerd', JSON.stringify(objs) === before)
}

// =====================================================================
// HARDENING — invaliditeitscontract (5 categorieën)
// =====================================================================

// C1. structureel ongeldig vs missing vs cyclus vs blocked vs degeneratie
{
  const objs = [
    O('ok1'), O('ok2', ['ok1']),                     // valide keten
    O('m1', ['ghost']),                               // missing-parent
    O('x', ['y']), O('y', ['x']),                     // cyclus
    O('b1', ['x']),                                   // blocked
    O('s', ['s']),                                    // self → structureel
  ]
  const r = resolveAnchors(objs)
  report('contract: structureel !ok', !r.ok)
  report('contract: missing categorisatie', r.missing.length === 1 && r.missing[0].id === 'm1') // s is self-anchor, geen missing
  report('contract: cycles', r.cycles.length === 1 && r.cycles[0].length === 2)
  report('contract: blocked', r.blocked.includes('b1') && !r.blocked.includes('ok2'))
}

// C2. valide graph: ok=true, cycles/blocked leeg
{
  const r = resolveAnchors([O('a'), O('b', ['a']), O('c', ['b'])])
  report('contract: valide ok', r.ok && r.cycles.length === 0 && r.blocked.length === 0 && r.missing.length === 0)
}

// C3. missing-anchor alone: ok blijft true (geen structurele fout)
{
  const r = resolveAnchors([O('a', ['ghost'])])
  report('contract: missing alleen ok', r.ok === true && r.missing.length === 1)
}

// C4. GEO_STATUS.BLOCKED aanwezig
{
  report('contract: GEO_STATUS.BLOCKED', GEO_STATUS.BLOCKED === 'blocked' && GEO_STATUS.CYCLIC === 'cyclic')
}

// =====================================================================
// SOLVER-TESTS
// =====================================================================

// basispunten
const A = { x: 0, y: 0 }, B = { x: 4, y: 0 }, C = { x: 4, y: 3 } // 3-4-5-driehoek

// 1. midpoint
{
  report('solve: midpointOf', nearPt(midpointOf(A, B), 2, 0))
  report('solve: midpoint negatief', nearPt(midpointOf({ x: -2, y: -4 }, { x: 2, y: 4 }), 0, 0))
  report('solve: midpoint coincident', nearPt(midpointOf(A, { x: 0, y: 0 }), 0, 0))
  report('solve: midpoint ongeldig', midpointOf(null, B) === null && midpointOf({ x: NaN, y: 0 }, B) === null)
}

// 2. afstand
{
  report('solve: distanceBetween', near(distanceBetween(A, C), 5))
  report('solve: distanceBetween identiek', distanceBetween(A, A) === 0)
  report('solve: distanceBetween ongeldig', distanceBetween(A, { x: Infinity, y: 0 }) === null)
}

// 3. dotproduct
{
  report('solve: dotProduct', dotProduct({ x: 1, y: 2 }, { x: 3, y: 4 }) === 11)
  report('solve: dotProductloodrecht', dotProduct({ x: 1, y: 0 }, { x: 0, y: 1 }) === 0)
  report('solve: dotProduct ongeldig', dotProduct(null, A) === null)
}

// 4. vectornormalisatie
{
  const u = normalizeVector({ x: 3, y: 4 })
  report('solve: normalizeVector', u && near(u.x, 0.6) && near(u.y, 0.8))
  report('solve: normalizeVector nul', normalizeVector({ x: 0, y: 0 }) === null)
  report('solve: normalizeVector sub-EPS', normalizeVector({ x: GEO_EPS / 10, y: 0 }) === null)
}

// 5. perpendiculaire richting
{
  const d = perpendicularDirection(A, B) // a→b = +x ⇒ perp = +y of -y (beide ok)
  report('solve: perpDirection', d && (near(d.x, 0) && (near(d.y, 1) || near(d.y, -1))))
  report('solve: perpDirection diagonaal', (() => {
    const p = perpendicularDirection({ x: 0, y: 0 }, { x: 1, y: 1 })
    return p && near(Math.hypot(p.x, p.y), 1) && near(p.x * 1 + p.y * 1, 0) // dot met orig = 0
  })())
  report('solve: perpDirection coincident', perpendicularDirection(A, { x: 0, y: 0 }) === null)
}

// 6. parallelle lijn door punt
{
  const L = parallelThrough(A, B, { x: 1, y: 2 }) // evenwijdig aan x-as door (1,2)
  report('solve: parallelThrough', L && nearPt(L.a, 1 - GEO_LINE_LEN / 2, 2) && nearPt(L.b, 1 + GEO_LINE_LEN / 2, 2))
  report('solve: parallelThrough custom len', (() => {
    const l = parallelThrough(A, B, { x: 0, y: 5 }, 10)
    return l && near(l.b.y - l.a.y, 0) && near(l.b.x - l.a.x, 10)
  })())
  report('solve: parallelThrough coincident bron', parallelThrough(A, { x: 0, y: 0 }, C) === null)
}

// 7. loodlijn door punt
{
  const L = perpendicularThrough(A, B, { x: 1, y: 2 }) // loodrecht op x-as ⇒ verticaal
  report('solve: perpendicularThrough', L && near(L.a.x, 1) && near(L.b.x, 1) && near(L.b.y - L.a.y, GEO_LINE_LEN))
  report('solve: perpendicularThrough coincident', perpendicularThrough(A, A, C) === null)
}

// 8. middelloodlijn
{
  const L = perpendicularBisectorOf(A, B) // midden (2,0), loot op x-as ⇒ verticaal
  report('solve: perpBisector', L && near(L.a.x, 2) && near(L.b.x, 2) && near((L.a.y + L.b.y) / 2, 0))
  report('solve: perpBisector diagonaal', (() => {
    const l = perpendicularBisectorOf({ x: 0, y: 0 }, { x: 2, y: 2 })
    return l && near((l.a.x + l.b.x) / 2, 1) && near((l.a.y + l.b.y) / 2, 1) // door midden (1,1)
  })())
  report('solve: perpBisector coincident', perpendicularBisectorOf(A, A) === null)
}

// 9. hoekberekening
{
  report('solve: angleBetween 90°', near(angleBetween({ x: 0, y: 1 }, { x: 0, y: 0 }, { x: 1, y: 0 }), 90))
  report('solve: angleBetween 45°', near(angleBetween({ x: 1, y: 1 }, { x: 0, y: 0 }, { x: 1, y: 0 }), 45))
  report('solve: angleBetween 180°', near(angleBetween({ x: -1, y: 0 }, { x: 0, y: 0 }, { x: 1, y: 0 }), 180))
  report('solve: angleBetween 0°', near(angleBetween({ x: 2, y: 0 }, { x: 0, y: 0 }, { x: 1, y: 0 }), 0))
  report('solve: angleBetween nulvector', angleBetween(A, A, C) === null)
}

// 10-11. samenvallende punten / nulvector
{
  report('solve: coincident directionOf', directionOf(A, { x: 0, y: 0 }) === null)
  report('solve: coincident distanceBetween ok', distanceBetween(A, A) === 0)
}

// 12. negatieve coördinaten
{
  report('solve: negatief midpoint', nearPt(midpointOf({ x: -3, y: -6 }, { x: 1, y: 2 }), -1, -2))
  report('solve: negatief angle', near(angleBetween({ x: -1, y: -1 }, { x: 0, y: 0 }, { x: -1, y: 0 }), 45))
}

// 13. niet-eindige invoer
{
  const inf = { x: Infinity, y: 0 }, nan = { x: NaN, y: 0 }
  report('solve: Infinity guards',
    midpointOf(inf, B) === null && distanceBetween(inf, B) === null &&
    parallelThrough(inf, B, C) === null && angleBetween(inf, A, C) === null)
  report('solve: NaN guards',
    normalizeVector(nan) === null && perpendicularDirection(nan, B) === null &&
    perpendicularBisectorOf(A, nan) === null)
  report('solve: non-object guards',
    midpointOf('x', B) === null && dotProduct(5, A) === null && angleBetween(null, A, C) === null)
}

// 14. numerieke grensgevallen
{
  // sub-EPS vector ⇒ directionOf null, maar distanceBetween microniveau ok
  const tiny = { x: GEO_EPS / 100, y: 0 }
  report('solve: sub-EPS direction', directionOf(A, tiny) === null)
  report('solve: sub-EPS distance', near(distanceBetween(A, tiny), GEO_EPS / 100))
  // grote coördinaten: hypot stabiel (2e150 blijft eindig)
  report('solve: grote coördinaten', near(distanceBetween({ x: 1e150, y: 0 }, { x: -1e150, y: 0 }), 2e150))
  // parallelThrough met oneindige len ⇒ null
  report('solve: oneindige len', parallelThrough(A, B, C, Infinity) === null && parallelThrough(A, B, C, 0) === null)
}

// 15. invoerobjecten ongemuteerd
{
  const pts = [
    [{ x: 0, y: 0 }, { x: 4, y: 0 }],
    [{ x: 1, y: 1 }, { x: 5, y: 5 }],
  ]
  const before = JSON.stringify(pts)
  midpointOf(...pts[0]); parallelThrough(...pts[0], { x: 9, y: 9 })
  perpendicularThrough(...pts[0], { x: 9, y: 9 }); perpendicularBisectorOf(...pts[0])
  angleBetween(...pts[0], { x: 2, y: 2 })
  normalizeVector({ x: 3, y: 4 }); directionOf(...pts[0])
  report('solve: invoer ongemuteerd', JSON.stringify(pts) === before)
}

// 16. determinisme
{
  const r1 = parallelThrough({ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 1, y: 2 })
  const r2 = parallelThrough({ x: 0, y: 0 }, { x: 4, y: 0 }, { x: 1, y: 2 })
  report('solve: determinisme', j(r1) === j(r2))
}

// =====================================================================
// INTEGRALE FOUNDATION-TESTS
// =====================================================================

// graph-output bruikbaar als solver-volgorde
{
  // midpoint-achtig scenario: basispunten a,b → midpoint m (2pt-anker)
  const objs = [O('a'), O('b'), O('m', ['a', 'b']), O('n', ['m'])]
  const g = buildGraph(objs)
  const t = topoOrder(g, ['a'])
  const ok = t.ok && t.order.length === 2 && t.order[0] === 'm' && t.order[1] === 'n'
  report('integraal: topoOrder→solver-volgorde', ok, t.order.join(','))
  // solver-output van m is valide invoer voor n's evaluator (concept)
  const mp = midpointOf({ x: 0, y: 0 }, { x: 4, y: 0 })
  report('integraal: solver-out is pt', nearPt(mp, 2, 0))
}

// ongeldige graph ≠ stilzwijgend geldig
{
  const g = buildGraph([O('a', ['b']), O('b', ['a'])])
  const t = topoOrder(g)
  const wouldSolve = t.ok // cyclus → GEEN evaluatie
  report('integraal: cyclus blokkeert evaluatie', !wouldSolve && t.cyclic.length === 2)
}

// ongeldige geometrie ⇒ null, geen numerieke rommel
{
  const bad = perpendicularBisectorOf({ x: NaN, y: 0 }, { x: 1, y: 1 })
  report('integraal: ongeldige geometrie → null', bad === null && !isObj(bad))
  report('integraal: GEO_STATUS consistent', GEO_STATUS.DEGENERATE === 'degenerate' && GEO_STATUS.VALID === 'valid')
}

// deps+solve compositie:_changedIds→dependents→volgorde→eval-flag
{
  const objs = [
    O('p1'), O('p2'), O('p3'),
    O('mid', ['p1', 'p2']),
    O('pb', ['mid']),           // bijv. midpoint-afhankelijke constructie
    O('other', ['p3']),
  ]
  const g = buildGraph(objs)
  const deps = getDependents(g, ['p1'])
  const t = topoOrder(g, ['p1'])
  report('integraal: propagatie mid→pb', deps.has('mid') && deps.has('pb') && !deps.has('other'))
  report('integraal: volgorde mid<pb', t.ok && t.order.indexOf('mid') < t.order.indexOf('pb'))
}

// =====================================================================
// PERFORMANCE-FOUNDATION
// =====================================================================

function bench(label, fn) {
  const t0 = performance.now()
  const r = fn()
  const dt = performance.now() - t0
  console.log(`PERF ${label} ${dt.toFixed(2)}ms`)
  return { dt, r }
}

// deterministische pseudo-random voor reproduceerbare graphs
function mulberry(seed) {
  return () => {
    seed |= 0; seed = (seed + 0x6D2B79F5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function makeWideGraph(n, seed) {
  // n basispunten + n dependents, elk dependent hangt af van 2 willekeurige basispunten
  const rnd = mulberry(seed)
  const objs = []
  for (let i = 0; i < n; i++) objs.push(O('b' + i))
  for (let i = 0; i < n; i++) {
    const p1 = 'b' + Math.floor(rnd() * n)
    let p2 = 'b' + Math.floor(rnd() * n)
    if (p2 === p1) p2 = 'b' + ((Math.floor(rnd() * n) + 1) % n)
    objs.push(O('d' + i, [p1, p2]))
  }
  return objs
}

function makeDeepChain(n) {
  const objs = [O('n0')]
  for (let i = 1; i < n; i++) objs.push(O('n' + i, ['n' + (i - 1)]))
  return objs
}

// 100 objecten
{
  const objs = makeWideGraph(50, 1) // 50 basis + 50 dependents = 100
  const b = bench('build-100', () => buildGraph(objs))
  const t = bench('topo-100', () => topoOrder(b.r, ['b0']))
  report('perf: 100 objecten', b.dt < 50 && t.dt < 50, `build=${b.dt.toFixed(2)}ms topo=${t.dt.toFixed(2)}ms`)
}

// 500 objecten
{
  const objs = makeWideGraph(250, 2)
  const b = bench('build-500', () => buildGraph(objs))
  const t = bench('topo-500', () => topoOrder(b.r, ['b0']))
  report('perf: 500 objecten', b.dt < 100 && t.dt < 100, `build=${b.dt.toFixed(2)}ms topo=${t.dt.toFixed(2)}ms`)
}

// 1000 objecten
{
  const objs = makeWideGraph(500, 3)
  const b = bench('build-1000', () => buildGraph(objs))
  const t = bench('topo-1000', () => topoOrder(b.r, ['b0']))
  report('perf: 1000 objecten', b.dt < 250 && t.dt < 250, `build=${b.dt.toFixed(2)}ms topo=${t.dt.toFixed(2)}ms`)
}

// diepe keten (1000)
{
  const objs = makeDeepChain(1000)
  const b = bench('build-deep-1000', () => buildGraph(objs))
  const t = bench('topo-deep-1000', () => topoOrder(b.r, ['n0']))
  report('perf: diepte 1000', b.dt < 250 && t.dt < 250, `build=${b.dt.toFixed(2)}ms topo=${t.dt.toFixed(2)}ms order=${t.r.order.length}`)
}

// brede graph: 1 basis → 900 dependents
{
  const objs = [O('root')]
  for (let i = 0; i < 900; i++) objs.push(O('w' + i, ['root']))
  const b = bench('build-wide-900', () => buildGraph(objs))
  const t = bench('topo-wide-900', () => topoOrder(b.r, ['root']))
  report('perf: breed 900', b.dt < 250 && t.dt < 250, `build=${b.dt.toFixed(2)}ms topo=${t.dt.toFixed(2)}ms`)
}

// solver-primitieven sanity-bench (micro)
{
  const t0 = performance.now()
  let acc = 0
  for (let i = 0; i < 10000; i++) {
    acc += midpointOf({ x: i, y: i }, { x: i + 1, y: i + 1 }).x
  }
  const dt = performance.now() - t0
  console.log(`PERF midpoint-10k ${dt.toFixed(2)}ms acc=${acc.toFixed(0)}`)
  report('perf: solver micro', dt < 500)
}

// =====================================================================
// SUMMARY
// =====================================================================

console.log(`SUMMARY ${passed}/${passed + failed}`)
summary.textContent = `DONE ${passed}/${passed + failed}`
document.title = `DONE ${passed}/${passed + failed}`

// GeometryDependencyGraph (G0-B) — afgeleide, niet-persistente index
// boven math-objecten met een `anchors`-veld. Dependency-vrij:
// geen DOM/canvas/UI/store/history — pure functions, input wordt
// nooit gemuteerd.
//
// Datamodel:
//   objects[] = math-objecten ({id, type, pts, props, anchors?}).
//   anchors   = optionele array van object-id's waaruit het object
//               (toekomstig: constructie) zijn geometrie afleidt.
//               Afwezig/leeg = geen dependency (gewoon object).
//
// Graph (uitkomst van buildGraph):
//   parents: Map<childId, Set<parentId>>  — child hangt af van parents
//   children:Map<parentId, Set<childId>>  — wie moet mee herberekenen
//   issues:  [...]                        — gestructureerde problemen
//   byId:    Map<id, object>              — dedup-lookups
//
// Contract:
//   - parents-id's die niet in objects voorkomen worden NIET als
//     children-edge geregistreerd (er valt niets te propageren), maar
//     wél als 'missing-anchor'-issue gerapporteerd en bewaard in
//     parents (resolveAnchors dekt de rapportage).
//   - Ongeldige anchors (niet-array, non-string, zelfreferentie) worden
//     overgeslagen in de edges maar als issue vastgelegd.
//   - Dubbele object-id's: eerste krijgt voorrang; dup = issue.
//   - De graph is page-lokaal per aanroep — pagina-isolatie is
//     impliciet omdat callers per pagina hun eigen objects[] geven.
//   - ok=false bij structurele issues (duplicate-id, invalid-object,
//     invalid-anchor, self-anchor). missing-anchor telt NIET mee —
//     dat is een dangling-referentie (categorie 2), geen structurele
//     graph-fout. Consumers MOETEN ok===false behandelen als harde
//     blokkade voor geometrische evaluatie.
//
// Evaluatievolgorde: topoOrder() is deterministisch (Kahn met
// invoer-volgorde als tiebreak) — parents altijd vóór children.
//
// Statusonderscheid (zie GEO_STATUS in solve.js): een structureel
// geldige graph kan alsnog geometrisch ongeldige constructies
// bevatten — dat is een solver-oordeel, geen graph-oordeel.

// ---------- helpers ----------------------------------------------------------

const isStr = (v) => typeof v === 'string' && v.length > 0

// ---------- buildGraph ---------------------------------------------------------

// Bouwt de dependency-index uit een objects-array.
// Retourneert { parents, children, issues, byId }.
// parents bevat álle gedeclareerde anchor-id's (ook ontbrekende);
// children bevat alleen edges naar bestaandse parent-objecten.
export function buildGraph(objects) {
  const parents = new Map()
  const children = new Map()
  const issues = []
  const byId = new Map()
  const seen = new Map() // id -> eerste index

  const list = Array.isArray(objects) ? objects : []
  for (let i = 0; i < list.length; i++) {
    const o = list[i]
    const id = o && o.id
    if (!isStr(id)) {
      issues.push({ kind: 'invalid-object', index: i, detail: 'ontbrekend of ongeldig id-veld' })
      continue
    }
    if (seen.has(id)) {
      issues.push({ kind: 'duplicate-id', id, firstIndex: seen.get(id), index: i })
      continue // eerste declaratie wint; latere dup overslaan
    }
    seen.set(id, i)
    byId.set(id, o)
  }

  for (const [id, o] of byId) {
    const a = o.anchors
    if (a == null) continue
    if (!Array.isArray(a)) {
      issues.push({ kind: 'invalid-anchor', id, detail: 'anchors is geen array' })
      continue
    }
    const pset = new Set()
    for (const p of a) {
      if (!isStr(p)) {
        issues.push({ kind: 'invalid-anchor', id, detail: 'anchor is geen niet-lege string', anchor: p })
        continue
      }
      if (p === id) {
        issues.push({ kind: 'self-anchor', id, anchor: p })
        continue
      }
      pset.add(p)
    }
    if (!pset.size) continue
    parents.set(id, pset)
    for (const p of pset) {
      if (!byId.has(p)) {
        issues.push({ kind: 'missing-anchor', id, anchor: p })
        continue // geen children-edge: er valt niets te propageren
      }
      if (!children.has(p)) children.set(p, new Set())
      children.get(p).add(id)
    }
  }
  // ok = structureel geldige graph (missing-anchor is categorie-2,
  // niet structureel — zie resolveAnchors voor het volledige
  // invaliditeitscontract)
  const structural = issues.filter((i) => i.kind !== 'missing-anchor')
  return { parents, children, issues, byId, ok: structural.length === 0 }
}

// ---------- resolveAnchors ------------------------------------------------------

// Onafhankelijke validatie van de anchor-referenties in objects[].
// Retourneert het volledige invaliditeitscontract:
//   { ok, issues, missing, cycles, blocked, byId }
//   ok      = géén structurele issues (duplicate-id, invalid-object,
//             invalid-anchor, self-anchor). HARD BLOCK voor evaluatie.
//   issues  = alle gevonden issues (zelfde vorm als buildGraph.issues)
//   missing = subset: alleen missing-anchor issues — dangling
//             referenties; het betreffende object krijgt later
//             GEO_STATUS.MISSING_PARENT, de rest van de graph is
//             theoretisch nog evalueerbaar.
//   cycles  = array van cyclus-componenten (echte SCC-cycli, geen
//             downstream-geblokkeerde nodes) — HARD BLOCK voor de
//             betrokken subgraph.
//   blocked = nodes die transitief van een cyclus afhangen —
//             GEO_STATUS.BLOCKED, nooit als gewone degeneratie.
// Muteren noch herschrijven objecten.
export function resolveAnchors(objects) {
  const g = buildGraph(objects)
  const structural = g.issues.filter((i) => i.kind !== 'missing-anchor')
  const missing = g.issues.filter((i) => i.kind === 'missing-anchor')
  return {
    ok: structural.length === 0,
    issues: g.issues,
    missing,
    cycles: findCycles(g),
    blocked: findBlocked(g),
    byId: g.byId,
    graph: g, // voor callers die direct willen propageren (G0-C)
  }
}

// ---------- graph queries -------------------------------------------------------

// Alle (in)directe afhankelijken van changedIds — de invalidatie-set
// voor propagation. Bevat geen changedIds zélf (tenzij die via een
// cyclus ook als child voorkomen — cyclus is al een foutgeval).
// Deterministisch: BFS in children-invocatievolgorde.
export function getDependents(graph, changedIds) {
  const out = new Set()
  const seeds = Array.isArray(changedIds) ? changedIds : []
  const queue = [...seeds]
  const seen = new Set(seeds)
  for (let qi = 0; qi < queue.length; qi++) {
    const id = queue[qi]
    const kids = graph.children.get(id)
    if (!kids) continue
    for (const c of kids) {
      if (seen.has(c)) continue
      seen.add(c)
      out.add(c)
      queue.push(c)
    }
  }
  return out
}

// Zou het registreren van childId → parentIds een cyclus vormen?
// true als een van de parents al (transitief) van childId afhangt —
// dan sluit de nieuwe edge childId→parent de lus. Detectie: parent
// zit in de descendants van childId (children-richting). Werkt ook
// als childId nog geen parent-edge heeft (pre-check vóór mutatie).
export function wouldCycle(graph, childId, parentIds) {
  if (!isStr(childId)) return true
  const ps = Array.isArray(parentIds) ? parentIds : [parentIds]
  if (!ps.length) return false
  const desc = getDependents(graph, [childId])
  for (const p of ps) {
    if (!isStr(p) || p === childId || desc.has(p)) return true
  }
  return false
}

// ---------- topoOrder ------------------------------------------------------------

// Deterministische topologische volgorde van de te-herberekenen
// objecten. Kahn's algoritme; parents altijd vóór children.
//
// changedIds === undefined/null → alle afhankelijke objecten
//   (alle nodes die in parents voorkomen).
// changedIds = [ids] → alleen de dependency-subtree reachable via
//   children (onafhankelijke objecten worden niet meegenomen).
//
// Retourneert:
//   { ok: true,  order: [childIds…] }            — volledige volgorde
//   { ok: false, order: [verwerkte prefix], cyclic: [ids…], blocked: [ids…] }
//     — cyclus in de subgraph; GEEN stilzwijgenderesultaten:
//       caller mag order niet als geldig behandelen.
//       cyclic  = echte cyclus-leden (SCC), blocked = downstream-
//                 afhankelijken van die cycli die zelf geen cyclus
//                 vormen — diversos te behandelen (GEO_STATUS).
//   { ok: false, order: [], cyclic: [], blocked: [], invalid: true }
//     — graph.ok===false: structureel ongeldige graph (duplicate-id,
//       invalid-anchor, self-anchor, …). HARD BLOCK: er wordt geen
//       enkele volgorde berekend — evaluatie is illegaal.
// Deterministisch: seeds en ready-queue in graph-volgorde
// (Set-invocatieorde = object-volgorde bij buildGraph).
export function topoOrder(graph, changedIds) {
  const parents = graph.parents
  const children = graph.children

  // harde blokkade: structureel ongeldige graph ⇒ geen evaluatie
  if (graph.ok === false) {
    return { ok: false, order: [], cyclic: [], blocked: [], invalid: true }
  }

  // subgraph-bepaling: welke child-nodes moeten meedoen?
  let seeds
  if (changedIds == null) {
    seeds = [...parents.keys()]
  } else {
    seeds = [...getDependents(graph, changedIds)]
    // seeds die zelf geen parents hebben (raar, maar consistent)
    // tellen niet mee — zij zijn niet-afhankelijk.
    seeds = seeds.filter((id) => parents.has(id))
  }
  const S = new Set(seeds)
  if (!S.size) return { ok: true, order: [] }

  // in-degree binnen S: alleen parents die zélf in S zitten tellen;
  // parents buiten S zijn ofwel onveranderd (reeds opgelost) ofwel
  // niet-afhankelijk — die blokkeren deze evaluatie niet.
  const indeg = new Map()
  for (const id of S) {
    let d = 0
    for (const p of parents.get(id) || []) {
      if (S.has(p)) d++
    }
    indeg.set(id, d)
  }

  // Kahn: ready = in-degree 0, FIFO in S-ontdekkingsvolgorde
  const ready = [...S].filter((id) => indeg.get(id) === 0)
  const order = []
  const done = new Set()
  for (let qi = 0; qi < ready.length; qi++) {
    const id = ready[qi]
    order.push(id)
    done.add(id)
    const kids = children.get(id)
    if (!kids) continue
    for (const c of kids) {
      if (!S.has(c)) continue
      const d = indeg.get(c) - 1
      indeg.set(c, d)
      if (d === 0) ready.push(c)
    }
  }

  if (order.length === S.size) return { ok: true, order }

  // leftovers: echte cyclus-leden (SCC) vs downstream-geblokkeerd
  const leftover = [...S].filter((id) => !done.has(id))
  const cycSet = new Set()
  for (const comp of findCycles(graph)) for (const id of comp) cycSet.add(id)
  const cyclic = leftover.filter((id) => cycSet.has(id))
  const blocked = leftover.filter((id) => !cycSet.has(id))
  return { ok: false, order, cyclic, blocked }
}

// ---------- SCC / cyclusdetectie ---------------------------------------------------

// Iteratieve Kosaraju-SCC over de dependency-randjes. Gebruikt
// children (parent→child) voor pass 1 en parents (child→parent,
// gefilterd op bestaande nodes) als transpose voor pass 2.
// Iteratief — geen recursion-depth limiet. Deterministisch:
// node-volgorde = byId-invocatievolgorde (= object-volgorde).
// Retourneert array van componenten; elke component = array van id's.
function stronglyConnected(graph) {
  const parents = graph.parents
  const children = graph.children
  const nodes = graph.byId
    ? [...graph.byId.keys()]
    : [...new Set([...parents.keys(), ...children.keys()])]
  const nodeSet = new Set(nodes)

  // adjacency-lijsten (Set→Array voor index-toegang)
  const adj = new Map()
  for (const n of nodes) adj.set(n, [...(children.get(n) || [])])
  const radj = new Map()
  for (const n of nodes) {
    const ps = [...(parents.get(n) || [])].filter((p) => nodeSet.has(p))
    if (ps.length) radj.set(n, ps)
  }

  // pass 1: finish-order op children-randjes
  const visited = new Set()
  const order = []
  for (const s of nodes) {
    if (visited.has(s)) continue
    visited.add(s)
    const stack = [[s, 0]]
    while (stack.length) {
      const top = stack[stack.length - 1]
      const list = adj.get(top[0])
      if (top[1] < list.length) {
        const w = list[top[1]++]
        if (!visited.has(w)) {
          visited.add(w)
          stack.push([w, 0])
        }
      } else {
        order.push(top[0])
        stack.pop()
      }
    }
  }

  // pass 2: componenten op transpose in omgekeerde finish-order
  const compId = new Map()
  const comps = []
  for (let i = order.length - 1; i >= 0; i--) {
    const s = order[i]
    if (compId.has(s)) continue
    const cid = comps.length
    const members = []
    compId.set(s, cid)
    const stack = [s]
    while (stack.length) {
      const v = stack.pop()
      members.push(v)
      for (const w of radj.get(v) || []) {
        if (!compId.has(w)) {
          compId.set(w, cid)
          stack.push(w)
        }
      }
    }
    comps.push(members)
  }
  return comps
}

// Is node `id` cyclus-lid? size>1 SCC, of size-1 met zelf-loop.
function isCyclicComponent(members, graph) {
  if (members.length > 1) return true
  const id = members[0]
  const ps = graph.parents.get(id)
  return !!(ps && ps.has(id))
}

// Sortering van cyclus-leden: object-volgorde (byId-index) voor
// deterministische, leesbare output.
function byObjectOrder(graph) {
  const idx = new Map()
  let i = 0
  if (graph.byId) for (const id of graph.byId.keys()) idx.set(id, i++)
  return (a, b) => (idx.get(a) ?? 1e9) - (idx.get(b) ?? 1e9) || String(a).localeCompare(String(b))
}

// Detecteert échte cyclus-componenten (SCC's met cyclus) over de
// volledige graph. Retourneert array van arrays — élke array is één
// cyclus-component, members in object-volgorde, componenten
// gesorteerd op kleinste member-index. Nodes die merely van een
// cyclus afhangen (downstream-geblokkeerd) worden NIET geretourneerd
// — daarvoor is findBlocked().
export function findCycles(graph) {
  const cmp = byObjectOrder(graph)
  const cycles = []
  for (const members of stronglyConnected(graph)) {
    if (!isCyclicComponent(members, graph)) continue
    const sorted = [...members].sort(cmp)
    cycles.push(sorted)
  }
  cycles.sort((a, b) => cmp(a[0], b[0]))
  return cycles
}

// Nodes die niet bereken kunnen worden omdat ze (transitief) van een
// cyclus afhangen — downstream van cyclus, zelf géén cyclus-lid.
// = alle descendants van cyclus-leden minus de cyclus-leden zélf.
export function findBlocked(graph) {
  const cycles = findCycles(graph)
  if (!cycles.length) return []
  const cycSet = new Set()
  for (const c of cycles) for (const id of c) cycSet.add(id)
  const out = new Set()
  const queue = [...cycSet]
  const seen = new Set(cycSet)
  for (let qi = 0; qi < queue.length; qi++) {
    const id = queue[qi]
    for (const c of graph.children.get(id) || []) {
      if (seen.has(c)) continue
      seen.add(c)
      if (!cycSet.has(c)) out.add(c)
      queue.push(c)
    }
  }
  const cmp = byObjectOrder(graph)
  return [...out].sort(cmp)
}

// GeometrySolver (G0-B) — pure, deterministische geometrische
// rekenprimitieven voor math-objecten. Dependency-vrij: geen
// DOM/canvas/UI/store/history. Input wordt nooit gemuteerd;
// identieke invoer levert identieke uitvoer.
//
// Coördinatenconventie: math-coördinaten zoals objects.js gebruikt
// (y-as wijst OMGEKEERD t.o.v. scherm — pageToMath/mathToPage in
// transform.js). Alle primitieven werken in die wiskundige
// conventie; schermcoördinaten zijn hier nooit geldig.
//
// Resultaatmodel (toekomstig, voor objectevaluatie):
//   GEO_STATUS.VALID              — berekening gelukt
//   GEO_STATUS.DEGENERATE         — structureel geldige graph, maar
//                                   geometrisch niet oplosbaar
//                                   (samengevallen ankers e.d.)
//   GEO_STATUS.MISSING_PARENT     — anchor-id zonder object
//   GEO_STATUS.INVALID_DEPENDENCY — anchor-structuur ongeldig
//   GEO_STATUS.CYCLIC             — dependency-cyclus (SCC-lid)
//   GEO_STATUS.BLOCKED            — hangt transitief af van een cyclus
//                                   of onoplosbare dependency
// In G0-B worden alleen de primitieven geleverd; objectevaluatie
// (solveObject-dispatch) hoort bij G0-C.
//
// Foutenmodel: elke primitieve retourneert `null` bij ongeldige of
// numeriek onstabiele invoer (ontbrekend/niet-eindig/NaN, nulvector).
// Nooit throwen in een rekenpad — de aanroeper (~solver/evaluatielaag)
// markeert de constructie als DEGENERATE.

export const GEO_EPS = 1e-9

// Toekomstig resultaatmodel voor objectevaluatie (G0-C+).
export const GEO_STATUS = {
  VALID: 'valid',
  DEGENERATE: 'degenerate',
  MISSING_PARENT: 'missing-parent',
  INVALID_DEPENDENCY: 'invalid-dependency',
  CYCLIC: 'cyclic',
  // blocked = object hangt (transitief) af van een cyclus of anderszins
  // onoplosbare dependency — geen cyclus-lid zelf, wel niet berekenbaar
  BLOCKED: 'blocked',
}

// Representatieve lengte voor oneindige-lijn-constructies: de
// eindpunten definiëren de lijn; de renderer clipt oneindige
// objecten zelf (clipInfinite). Deterministisch, geen willekeur
// in de berekening — alleen een weergave-afmeting.
export const GEO_LINE_LEN = 20

// ---------- guards --------------------------------------------------------------

const fin = (v) => Number.isFinite(v)
const okPt = (p) => !!p && typeof p === 'object' && fin(p.x) && fin(p.y)
const len2 = (x, y) => x * x + y * y

// ---------- primitives ------------------------------------------------------------

// Afstand tussen twee punten; null bij ongeldige invoer.
export function distanceBetween(a, b) {
  if (!okPt(a) || !okPt(b)) return null
  return Math.hypot(a.x - b.x, a.y - b.y)
}

// Inproduct van twee vectoren {x,y}; null bij ongeldige invoer.
// Werkt ook voor posities — dan is het het inproduct t.o.v. origin.
export function dotProduct(a, b) {
  if (!okPt(a) || !okPt(b)) return null
  return a.x * b.x + a.y * b.y
}

// Genormaliseerde vector; null bij nulvector of ongeldige invoer.
export function normalizeVector(v) {
  if (!okPt(v)) return null
  const l = Math.hypot(v.x, v.y)
  if (!fin(l) || l < GEO_EPS) return null
  return { x: v.x / l, y: v.y / l }
}

// Richtingsvector a→b (NIET genormaliseerd); null bij ongeldige
// invoer of samenvallende punten (lengte < EPS).
export function directionOf(a, b) {
  if (!okPt(a) || !okPt(b)) return null
  const dx = b.x - a.x
  const dy = b.y - a.y
  if (len2(dx, dy) < GEO_EPS * GEO_EPS) return null
  return { x: dx, y: dy }
}

// Middenpunt van twee punten; coincidente punten leveren het punt
// zelf op (midpoint is dan géén degeneratie — wel een valide uitkomst).
export function midpointOf(a, b) {
  if (!okPt(a) || !okPt(b)) return null
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }
}

// Loodrechte richting op vector a→b, genormaliseerd. null bij
// samenvallende punten of ongeldige invoer.
export function perpendicularDirection(a, b) {
  const d = directionOf(a, b)
  if (!d) return null
  return normalizeVector({ x: -d.y, y: d.x })
}

// Richtingsvector a→b genormaliseerd; null bij degeneratie.
// Gebruikt door parallelThrough.
function unitDirection(a, b) {
  const d = directionOf(a, b)
  return d ? normalizeVector(d) : null
}

// Lijn door `point` evenwijdig aan a→b. Retourneert
// {a: {x,y}, b: {x,y}} met een representatieve lengte `len`
// (default GEO_LINE_LEN), gecentreerd op `point`. null bij
// ongeldige invoer of samenvallende bronpunten.
export function parallelThrough(a, b, point, len = GEO_LINE_LEN) {
  if (!okPt(point) || !fin(len) || len <= 0) return null
  const dir = unitDirection(a, b)
  if (!dir) return null
  const h = len / 2
  return {
    a: { x: point.x - dir.x * h, y: point.y - dir.y * h },
    b: { x: point.x + dir.x * h, y: point.y + dir.y * h },
  }
}

// Lijn door `point` loodrecht op a→b. Zelfde contract als
// parallelThrough; null bij ongeldige invoer of degeneratie.
export function perpendicularThrough(a, b, point, len = GEO_LINE_LEN) {
  if (!okPt(point) || !fin(len) || len <= 0) return null
  const dir = perpendicularDirection(a, b)
  if (!dir) return null
  const h = len / 2
  return {
    a: { x: point.x - dir.x * h, y: point.y - dir.y * h },
    b: { x: point.x + dir.x * h, y: point.y + dir.y * h },
  }
}

// Middelloodlijn van a→b: door het midden, loodrecht op a→b.
// null bij samenvallende punten of ongeldige invoer.
export function perpendicularBisectorOf(a, b, len = GEO_LINE_LEN) {
  if (!okPt(a) || !okPt(b) || !fin(len) || len <= 0) return null
  const m = midpointOf(a, b)
  const dir = perpendicularDirection(a, b)
  if (!m || !dir) return null
  const h = len / 2
  return {
    a: { x: m.x - dir.x * h, y: m.y - dir.y * h },
    b: { x: m.x + dir.x * h, y: m.y + dir.y * h },
  }
}

// Snijpunt van twee oneindige lijnen a1→a2 en b1→b2.
// Retourneert {x,y} of null bij (bijna-)parallelle of
// samenvallende lijnen en bij gedegenereerde invoer. De
// parallel-check is relatief — |cross(d1,d2)| < EPS·|d1|·|d2|
// ⇔ sin(θ) < EPS — zodat kort/lange richtingen consistent
// worden behandeld zonder absolute lengtedrempel op de
// coordinaten. Een snijpunt is uniek: geen branch-keuze.
export function lineIntersectionPoint(a1, a2, b1, b2) {
  const d1 = directionOf(a1, a2)
  const d2 = directionOf(b1, b2)
  if (!d1 || !d2) return null
  const den = d1.x * d2.y - d1.y * d2.x
  const l1 = Math.hypot(d1.x, d1.y)
  const l2 = Math.hypot(d2.x, d2.y)
  if (Math.abs(den) < GEO_EPS * l1 * l2) return null
  const t = ((b1.x - a1.x) * d2.y - (b1.y - a1.y) * d2.x) / den
  return { x: a1.x + t * d1.x, y: a1.y + t * d1.y }
}

// Voetpunt van de loodrechte uit `p` op de oneindige lijn a→b
// (orthogonale projectie). Liggen p en de projectie samen —
// punt op de lijn → foot = p. null bij gedegenereerde lijn
// of ongeldige invoer.
export function perpendicularFootPoint(p, a, b) {
  if (!okPt(p) || !okPt(a) || !okPt(b)) return null
  const d = directionOf(a, b)
  if (!d) return null
  const dd = d.x * d.x + d.y * d.y
  const t = ((p.x - a.x) * d.x + (p.y - a.y) * d.y) / dd
  return { x: a.x + t * d.x, y: a.y + t * d.y }
}

// Hoekbissectrice van ∠AVB (G0-D3). Retourneert {a,b} — twee
// representatieve eindpunten van de oneindige bissectrice-lijn,
// gecentreerd op V met lengte `len` — of null bij ongeldige
// invoer of collineaire/gedegenereerde armen.
//
// Wiskundige conventie (G0-D3.0-audit):
//   u = normalize(A−V), v = normalize(B−V)  (arm-eenheidsvectoren)
//   intern:  d = u + v    — som van de eenheidsvectoren
//   extern:  d = u − v    — verschil van de eenheidsvectoren
// De twee richtingen zijn reciproque loco; intern ⊥ extern.
// A↔B verwisselen laat de resulterende LIJN invariant (intern:
// identiek; extern: tegengestelde oriëntatie — als lijn gelijk).
//
// Productbesluit (G0-D3): collineaire armen (θ≈0° of θ≈180°)
// maken BEIDE takken DEGENERATE — een "hoek" van 0° of 180° is
// didactisch geen hoek, ook al is de externe bissectrice van een
// gestrekte hoek wiskundig bepaalbaar. Dit is een bewuste
// didactische beperking, geen mathematische noodzaak.
// Detectie: |cross(u,v)| < GEO_EPS ⇔ |sin θ| < EPS ⇔ θ binnen
// ~6e-8° van 0°/180°. Geblokkeerde borderline: bij θ→180° is
// |u+v|→0 (intern zwak geconditioneerd) en bij θ→0 is |u−v|→0;
// de cross-check dekt beide zoneringsgrenzen in één regel.
export function angleBisectorOf(a, vertex, c, branch = 'internal', len = GEO_LINE_LEN) {
  if (!okPt(a) || !okPt(vertex) || !okPt(c) || !fin(len) || len <= 0) return null
  if (branch !== 'external') branch = 'internal'
  const u = normalizeVector(directionOf(vertex, a))
  const v = normalizeVector(directionOf(vertex, c))
  if (!u || !v) return null
  // collineaire/antiparallelle armen → geen hoek → beide takken dood
  const cross = u.x * v.y - u.y * v.x
  if (Math.abs(cross) < GEO_EPS) return null
  const d = branch === 'external'
    ? { x: u.x - v.x, y: u.y - v.y }
    : { x: u.x + v.x, y: u.y + v.y }
  const dl = Math.hypot(d.x, d.y)
  if (!fin(dl) || dl < GEO_EPS) return null
  const dir = { x: d.x / dl, y: d.y / dl }
  const h = len / 2
  return {
    a: { x: vertex.x - dir.x * h, y: vertex.y - dir.y * h },
    b: { x: vertex.x + dir.x * h, y: vertex.y + dir.y * h },
  }
}

// Snijpunten van een oneindige lijn a→b met een cirkel (centrum c,
// straal r). G0-D4: parameterisatie P(t) = a + t·û met û de
// genormaliseerde lijndefinitie-richting; de discriminant krijgt de
// nette vorm Δ = r² − dist²(C, lijn), zodat û genormaliseerd is en
// de CONDITIONING onafhankelyk van lijnlengte/coordinaatgrootte.
//
// Retour: {p1, p2} — p1 = kleinste parameter t, p2 = grootste —
// of null bij ongeldige invoer of géén reële snijpunten
// (dist(C,lijn) > r). Bij exacte tangentie (Δ≈0) zijn p1 en p2
// geometrisch samenvallend — beide constructie-branches blijven
// VALID (G0-D4 productbesluit).
//
// Tolerantie: discr < −GEO_EPS·max(r²,|w|²,1) → geen snijpunt
// (relatieve 1e-9 op de discriminant-schaal — geen absolute
// coordinaat-drempel, schaalt met cirkel en afstand). |Δ| ≤ tol →
// s=0 → p1=p2. Numerieke aanname: alle coordinaten eindig;
// r > 0 en |a−b| ≥ EPS zijn vereist (anders null).
export function lineCircleIntersectionPoints(a, b, c, r) {
  if (!okPt(a) || !okPt(b) || !okPt(c) || !fin(r) || r <= 0) return null
  const dir = directionOf(a, b)
  if (!dir) return null
  const dl = Math.hypot(dir.x, dir.y)
  const u = { x: dir.x / dl, y: dir.y / dl }
  const wx = a.x - c.x, wy = a.y - c.y
  const w2 = wx * wx + wy * wy
  const uw = u.x * wx + u.y * wy          // û·w
  const dist2 = w2 - uw * uw              // dist²(C, lijn) ≥ 0
  const disc = r * r - dist2
  const tol = GEO_EPS * Math.max(r * r, w2, 1)
  if (disc < -tol) return null
  const s = disc > 0 ? Math.sqrt(disc) : 0
  const tf = -uw                            // parameter van het voety
  const p1 = { x: a.x + (tf - s) * u.x, y: a.y + (tf - s) * u.y }
  const p2 = { x: a.x + (tf + s) * u.x, y: a.y + (tf + s) * u.y }
  return { p1, p2 }
}

// Lijn door twee punten a→b (G0-D5). Retourneert {a,b}
// gecentreerd op het midden van a,b met representatieve lengte
// `len` (default GEO_LINE_LEN) — zelfde contract als
// parallelThrough/perpendicularThrough. De oriëntatie a→b is
// deterministisch (input-volgorde) en blijft bij consumers
// betekenisloos: linedefs zijn oneindige, ongeoriënteerde lijnen.
// null bij samenvallende of ongeldige punten.
export function lineThroughOf(a, b, len = GEO_LINE_LEN) {
  if (!okPt(a) || !okPt(b) || !fin(len) || len <= 0) return null
  const u = unitDirection(a, b)
  const m = midpointOf(a, b)
  if (!u || !m) return null
  const h = len / 2
  return {
    a: { x: m.x - u.x * h, y: m.y - u.y * h },
    b: { x: m.x + u.x * h, y: m.y + u.y * h },
  }
}

// (bijna-)collineaire drempel voor circumcircleOf: de sinus van
// de hoek bij A tussen AB en AC. 1e-7 ⇔ driehoek flatter dan
// ~6e-6 ° — daaronder is het circumcentrum numeriek onbetrouwbaar
// (R ≳ 5e6×zijkant, center-fout ≈ machinenprecisie×R²/side).
// Bewust scherper dan GEO_EPS: dit is een geometrische
// condicioneringsdrempel, geen machine-epsilon.
const CIRCLE_COLLINEAR_SIN = 1e-7

// Omcirkel door drie punten (G0-D5 circumcircle). Retourneert
// {center, edge} in de canonieke cirkelrepresentatie
// pts=[centrum, randpunt] — straal is uitsluitend
// dist(center,edge); hier edge=a zodat de cirkel door A, B én C
// gaat. null bij samenvallende punten, (bijna-)collineaire
// configuraties of een onoplosbaar snijpunt van de twee
// middelloodlijnen. De collineariteitscheck gaat VOORAF op
// puntschaal-vrije |sin θ| — een flauwe driehoek levert een
// circumcentrum op oneindige afstand op; die wordt hier
//(DEGENERATE) afgewezen i.p.v. een onbetrouwbare cirkel te
// renderen. Herstel is automatisch zodra de configuratie weer
// geldig is (statusmodel G0-D1).
export function circumcircleOf(a, b, c) {
  if (!okPt(a) || !okPt(b) || !okPt(c)) return null
  const ux = b.x - a.x, uy = b.y - a.y
  const vx = c.x - a.x, vy = c.y - a.y
  const lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy)
  // samenvallende punten → geen cirkel (A==B of A==C hier;
  // B==C faalt in perpendicularBisectorOf hieronder)
  if (!fin(lu) || !fin(lv) || lu < GEO_EPS || lv < GEO_EPS) return null
  // |cross|/(lu·lv) = |sin θ| — schaalvrij; bij collineaire
  // punten zijn beide middelloodlijnen (bijna-)parallel en is
  // het snijpunt numeriek zinloos
  const cr = ux * vy - uy * vx
  if (Math.abs(cr) < CIRCLE_COLLINEAR_SIN * lu * lv) return null
  const d1 = perpendicularBisectorOf(a, b)
  const d2 = perpendicularBisectorOf(b, c)
  if (!d1 || !d2) return null
  const ctr = lineIntersectionPoint(d1.a, d1.b, d2.a, d2.b)
  if (!ctr) return null
  return { center: ctr, edge: { x: a.x, y: a.y } }
}

// Zwaartepunt van driehoek ABC — G0-D7. G=(A+B+C)/3.
// Productkeuze (G0-D7.1): collineaire driehoek → null
// (DEGENERATE), ook al is het gemiddelde dan wiskundig nog
//_defined — de constructie is een DRIEHOEKcentrum en vereist
// een echte driehoek. De collineariteitsdrempel is identiek
// aan circumcircleOf: |sin θ| < CIRCLE_COLLINEAR_SIN (schaalvrij).
// Samenvallende punten dekken via lu/lv < GEO_EPS of cr≈0.
export function centroidOf(a, b, c) {
  if (!okPt(a) || !okPt(b) || !okPt(c)) return null
  const ux = b.x - a.x, uy = b.y - a.y
  const vx = c.x - a.x, vy = c.y - a.y
  const lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy)
  if (!fin(lu) || !fin(lv) || lu < GEO_EPS || lv < GEO_EPS) return null
  const cr = ux * vy - uy * vx
  if (Math.abs(cr) < CIRCLE_COLLINEAR_SIN * lu * lv) return null
  const x = (a.x + b.x + c.x) / 3
  const y = (a.y + b.y + c.y) / 3
  return fin(x) && fin(y) ? { x, y } : null
}

// Incentrum van driehoek ABC — G0-D7. Zijdengewogen formule
// (voorkeur boven twee-gefundeerde bissectrice-snijdingen):
//   a = |BC| (over Rib A), b = |CA|, c = |AB|
//   I = (a·A + b·B + c·C) / (a+b+c)
// Liegt altijd binnen de driehoek (of op de zijden bij
// rechthoekige/extreme configs — nooit erbuiten voor een echte
// driehoek). Collineariteit → null met dezelfde drempel als
// centroidOf/circumcircleOf. Zijde-lengtes via Math.hypot
// (overflow-vrij); teller/nemer fin-gecontroleerd.
export function incenterOf(a, b, c) {
  if (!okPt(a) || !okPt(b) || !okPt(c)) return null
  const ux = b.x - a.x, uy = b.y - a.y
  const vx = c.x - a.x, vy = c.y - a.y
  const lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy)
  if (!fin(lu) || !fin(lv) || lu < GEO_EPS || lv < GEO_EPS) return null
  const cr = ux * vy - uy * vx
  if (Math.abs(cr) < CIRCLE_COLLINEAR_SIN * lu * lv) return null
  const la = Math.hypot(c.x - b.x, c.y - b.y) // a = |BC|
  const lb = Math.hypot(a.x - c.x, a.y - c.y) // b = |CA|
  const lc = Math.hypot(b.x - a.x, b.y - a.y) // c = |AB|
  const s = la + lb + lc
  if (!fin(la) || !fin(lb) || !fin(lc) || !fin(s) || s < GEO_EPS) return null
  const x = (la * a.x + lb * b.x + lc * c.x) / s
  const y = (la * a.y + lb * b.y + lc * c.y) / s
  return fin(x) && fin(y) ? { x, y } : null
}

// Raaklijnen uit extern punt p aan cirkel (centrum c, straal r)
// — G0-D6. Retourneert {l1, l2} met.oneindige-lijn-definities
// {a,b} of null als er geen reële raaklijnen zijn (p binnen de
// cirkel), de invoer ongeldig is of r≈0. p ≡ c → null.
//
// Wiskunde: voor d=|p−c| is cos∠PCD = r/d (rechthoekige driehoek
// CPT met C=centrum, T=raakpunt, P=extern punt). Met
// û=(p−c)/d en û⊥=û+90°:
//   T± = c + (r²/d)·û ± (r·√(d²−r²)/d)·û⊥
// Branch-conventie (deterministisch t.o.v. de GEORIËNTEERDE
// richting c→p, niet t.o.v. anchor-volgorde):
//   l1 = s=+1 — raaklijn via het raakpunt aan de LINKERzijde
//        (+90°) van c→p
//   l2 = s=−1 — raidsde (-90°)
// Continue beweging van p/c/r behoudt d>r en de oriëntatie c→p
// (die kan alleen diskontinueren als p door c passeert → d≈0 →
// DEGENERATE), dus branches wisselen nooit van plek. Bij exacte
// tangentie (d≈r) is sinθ≈0 → T+≡T−≡p → beide takken leveren
// dezelfde lijn (VALID, samenvallend — conform G0-D4).
// Discriminant-tolerantie is schaalbewust: d²−r² <
// −GEO_EPS·max(d²,r²,1) → null; |d²−r²| klein → sinθ=0.
// Numeriek: alle formules in genormaliseerde grootheden; de
// tangentie-grens p≈T wordt opgevangen door de
// perpendicularThrough(c,p,p)-fallback (raaks t.p.v.
// CP ≡ straal CP).
export function tangentFromPointLines(p, c, r) {
  if (!okPt(p) || !okPt(c) || !fin(r) || r <= 0) return null
  const wx = p.x - c.x, wy = p.y - c.y
  const d = Math.hypot(wx, wy)
  if (!fin(d) || d < GEO_EPS) return null // p ≡ c
  const u = { x: wx / d, y: wy / d }        // genormaliseerd c→p
  const up = { x: -u.y, y: u.x }            // +90° (links van c→p)
  const dd = d * d, rr = r * r
  const tol = GEO_EPS * Math.max(rr, dd, 1)
  if (dd - rr < -tol) return null           // p (net) binnen cirkel
  // |d²−r²| ≤ tol → tangentclassificatie: sinθ=0 → beide takken
  // EXACT samenvallend (G0-D6.4). Zonder clamp zou dd−rr>0 klein
  // een minieme s>0 geven → T± ≈ p met ruisrichting → twee
  // bijna-identieke, onstabiele kandidaten i.p.v. één tangent.
  const s = (dd - rr) > tol ? Math.sqrt(dd - rr) / d : 0 // sinθ ≥ 0
  const k = rr / d                          // r·cosθ
  const h = r * s                           // r·sinθ
  const mk = (sgn) => {
    const t = {
      x: c.x + k * u.x + sgn * h * up.x,
      y: c.y + k * u.y + sgn * h * up.y,
    }
    // tangentlijn door p en raakpunt t; bij (bijna-)tangentie
    // valt t samen met p → perpendicularThrough(c,p,p) is dan
    // de exactie fallback (⊥ CP = ⊥ CT).
    return lineThroughOf(p, t) || perpendicularThrough(c, p, p)
  }
  const l1 = mk(+1), l2 = mk(-1)
  return l1 && l2 ? { l1, l2 } : null
}

// Kleinste hoek (in graden, [0,180]) tussen a→vertex en c→vertex.
// null bij ongeldige invoer of nulvectoren. acos-argument wordt
// geclampt om afrondfouten buiten [-1,1] op te vangen.
export function angleBetween(a, vertex, c) {
  const u = directionOf(vertex, a)
  const v = directionOf(vertex, c)
  if (!u || !v) return null
  const lu = Math.hypot(u.x, u.y)
  const lv = Math.hypot(v.x, v.y)
  let cos = (u.x * v.x + u.y * v.y) / (lu * lv)
  cos = Math.max(-1, Math.min(1, cos))
  return (Math.acos(cos) * 180) / Math.PI
}

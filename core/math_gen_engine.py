"""Opgavengenerator 3.0 — engine: onderwerpencatalogus + variatiepatronen.

Uitbreiding van ``core.math_generator`` (v2). Deze module bevat:

- een catalogus van voortgezet-onderwijs-onderwerpen met subonderwerpen
- een variatie-engine: per subonderwerp meerdere *onafhankelijke*
  generatiepatronen (verschillende STRUCTUUR, niet alleen andere
  getallen) — elke pattern is een functie ``(rng, level) -> dict``
- ``generate_item_v3`` / ``generate_set_v3``: deterministisch (seed),
  gedifferentieerd over ``basis/gemiddeld/gevorderd/uitdagend`` en
  numbering-niveaus ``vmbo-basis … vwo``

Alle patronen berekenen hun antwoord deterministisch; de status is
``computed``. Onbekende patronen vallen terug op de v2-engine.
"""

from __future__ import annotations

import random
import re
from fractions import Fraction

from core import math_generator as g2
from core import math_studio as ms

GENERATOR_VERSION = "3.0"

# ── Onderwijsniveaus ─────────────────────────────────────────────────
EDU_LEVELS = (
    ("vmbo-basis", "Vmbo basis"),
    ("vmbo-kader", "Vmbo kader"),
    ("vmbo-gl", "Vmbo gemengd/theoretisch"),
    ("havo", "Havo"),
    ("vwo", "Vwo"),
)
EDU_LEVEL_KEYS = tuple(k for k, _ in EDU_LEVELS)
EDU_LABELS = dict(EDU_LEVELS)

# Moeilijkheidsgraad (ongewijzigd uit v2) — patterns gebruiken 1..4.
LEVELS = g2.LEVELS  # basis, gemiddeld, gevorderd, uitdagend
_LEVEL_INDEX = {lv: i + 1 for i, lv in enumerate(LEVELS)}

# Parameterschaal per combinaison (onderwijsniveau × moeilijkheid).
# Kleiner = eenvoudigere getallen. Vmbo-basis basis => erg kleine
# bereiken; vwo uitdagend => grote/oneerlijke parameters.
def _scale(edu, level):
    edu_i = EDU_LEVEL_KEYS.index(edu) if edu in EDU_LEVEL_KEYS else 2
    lv_i = _LEVEL_INDEX.get(level, 2)
    return max(2, int(round(3 + edu_i * 1.6 + lv_i * 1.2)))


# ── Hulpmiddelen voor patronen ───────────────────────────────────────

def _num(rng, lo, hi):
    return rng.randint(int(lo), int(hi))


def _nz(rng, lo, hi):
    """Willekeurig getal in [lo,hi] zonder 0."""
    v = 0
    while v == 0:
        v = rng.randint(int(lo), int(hi))
    return v


def _frac(rng, s):
    """Willekeurige fraction met teller/noemer in [-s, s]."""
    return Fraction(_nz(rng, -s, s), _nz(rng, 2, s))


def _item(prompt, answer, explanation="", steps=(), accepted=(),
          figure=None, unit="", pattern="", extra=None):
    """Pattern-resultaat -> QuestionItem-dict (wordt later block)."""
    return {
        "prompt": prompt, "answer": answer,
        "explanation": explanation, "steps": list(steps),
        "accepted": list(accepted), "figure": figure, "unit": unit,
        "pattern": pattern, "extra": dict(extra or {}),
    }


def _pct_change(rng, s):
    """Percentage-verandering helpers."""
    return _nz(rng, 5, 40), _nz(rng, 5, 60)


# ════════════════════════════════════════════════════════════════════
# PATRONEN — elke functie is een independete opgave-vorm
# ════════════════════════════════════════════════════════════════════

def _p_chain_ops(rng, s, edu, lv):
    """Rekenvolgorde: a + b × c − d ÷ e (delers ≠ 0)."""
    a, b, c = _num(rng, 1, s * 4), _num(rng, 1, s * 3), _num(rng, 1, s * 2)
    e = _nz(rng, 2, max(2, s))
    d = e * _num(rng, 1, s)
    ans = a + b * c - d // e if d % e == 0 else None
    if ans is None:
        d = e * _num(rng, 1, s)
        ans = a + b * c - d // e
    expl = (f"Eerst vermenigvuldigen en delen: {b} × {c} = {b*c}, "
            f"{d} ÷ {e} = {d//e}. Daarna optellen/aftrekken: "
            f"{a} + {b*c} − {d//e} = {ans}.")
    return _item(f"Bereken: {a} + {b} × {c} − {d} ÷ {e}", str(ans),
                 expl, pattern="chain_ops")


def _p_signed(rng, s, edu, lv):
    """Positief/negatief: optellen/aftrekken van_signed getallen."""
    a, b = _nz(rng, -s * 3, s * 3), _nz(rng, -s * 3, s * 3)
    op = rng.choice(("+", "−"))
    ans = a + b if op == "+" else a - b
    return _item(f"Bereken: ({a}) {op} ({b})", str(ans),
                 f"{a} {op} ({b}) = {ans}.", pattern="signed")


def _p_fraction_add(rng, s, edu, lv):
    """Breuken optellen met gelijke of ongelijkke noemer."""
    if rng.random() < 0.5:
        d = _nz(rng, 2, s)
        a, c = _nz(rng, 1, s), _nz(rng, 1, s)
        res = Fraction(a, d) + Fraction(c, d)
        prompt = f"Bereken: {a}/{d} + {c}/{d}"
        expl = f"Gelijke noemer: ({a} + {c})/{d} = {g2._format_num(res)}."
    else:
        a, b = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
        c, d = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
        res = Fraction(a, b) + Fraction(c, d)
        prompt = f"Bereken: {a}/{b} + {c}/{d}"
        expl = (f"Vereenvoudig eerst en gebruik een gemeenschappelijke "
                f"noemer: {g2._format_num(res)}.")
    return _item(prompt, g2._format_num(res), expl,
                 accepted=[str(res), f"{res.numerator}/{res.denominator}"],
                 pattern="fraction_add")


def _p_fraction_mul(rng, s, edu, lv):
    """Breuken vermenigvuldigen (eventueel vereenvoudigen)."""
    a, b = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
    c, d = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
    res = Fraction(a, b) * Fraction(c, d)
    return _item(f"Bereken: {a}/{b} × {c}/{d}", g2._format_num(res),
                 f"{a}/{b} × {c}/{d} = {g2._format_num(res)} "
                 f"(vereenvoudigd waar mogelijk).",
                 pattern="fraction_mul")


def _p_fraction_compare(rng, s, edu, lv):
    """Breuken vergelijken: welke is groter?"""
    f1, f2 = _frac(rng, s), _frac(rng, s)
    while f1 == f2:
        f2 = _frac(rng, s)
    bigger = "eerste" if f1 > f2 else "tweede"
    return _item(f"Welke breuk is groter: {f1} of {f2}?",
                 bigger,
                 f"{f1} = {float(f1):.3f} en {f2} = {float(f2):.3f}; "
                 f"de {bigger} is groter.",
                 pattern="fraction_compare")


def _p_mixed(rng, s, edu, lv):
    """Gemengde getallen:.cmd + fraction."""
    w = _nz(rng, 1, s)
    n = _nz(rng, 1, max(2, s // 2))
    d = _nz(rng, 2, max(2, s))
    total = w + Fraction(n, d)
    return _item(f"Bereken: {w} + {n}/{d}",
                 g2._format_num(total),
                 f"{n}/{d} ≈ {float(Fraction(n, d)):.3f}; "
                 f"{w} + {n}/{d} = {g2._format_num(total)}.",
                 accepted=[str(total), f"{total.numerator}/{total.denominator}"],
                 pattern="mixed")


def _p_decimal(rng, s, edu, lv):
    """Decimale getallen: optellen met 1-2 decimalen."""
    a = rng.randint(10, s * 100) / 10
    b = rng.randint(10, s * 100) / 10
    op = rng.choice(("+", "−"))
    ans = round(a + b, 1) if op == "+" else round(a - b, 1)
    return _item(f"Bereken: {a:g} {op} {b:g}", f"{ans:g}",
                 f"{a:g} {op} {b:g} = {ans:g}.", pattern="decimal")


def _p_rounding(rng, s, edu, lv):
    """Afronden op decimalen of tientallen."""
    v = rng.randint(100, s * 999) / (10 ** rng.choice((1, 2)))
    places = rng.choice(("tientallen", "honderdtallen", "één decimaal"))
    if places == "één decimaal":
        ans = round(v, 1); unit = ""
    elif places == "tientallen":
        ans = round(v, -1); unit = ""
    else:
        ans = round(v, -2); unit = ""
    return _item(f"Rond {v:g} af op {places}.", f"{ans:g}",
                 f"{v:g} ≈ {ans:g}.", pattern="rounding")


def _p_unit_convert(rng, s, edu, lv):
    """Eenheden omrekenen (m↔cm, kg↔g, L↔mL)."""
    conv = rng.choice((("m→cm", 100), ("cm→m", 0.01),
                       ("kg→g", 1000), ("L→mL", 1000)))
    name, f = conv
    v = _nz(rng, 1, s * 10)
    ans = v * f
    frm, to = name.split("→")
    return _item(f"Reken {v} {frm} om naar {to}.", f"{ans:g}",
                 f"{v} {frm} = {ans:g} {to} (× {f:g}).", pattern="unit")


def _p_scientific(rng, s, edu, lv):
    """Wetenschappelijke notatie: groot getal ↔ 1,x·10^n."""
    mant = rng.randint(11, 99) / 10
    expo = _nz(rng, 3, 8)
    val = mant * (10 ** expo)
    return _item(f"Schrijf {val:g} in wetenschappelijke notatie.",
                 f"{mant:g} × 10^{expo}",
                 f"{val:g} = {mant:g} × 10^{expo}.", pattern="sci")


def _p_power(rng, s, edu, lv):
    """Machten: a^n en inverse (wortel als machtsverheffing)."""
    if rng.random() < 0.6:
        base, pw = _nz(rng, 2, 9), _nz(rng, 2, 4)
        ans = base ** pw
        return _item(f"Bereken: {base}^{pw}", str(ans),
                     f"{base}^{pw} = {ans}.", pattern="power")
    base, pw = _nz(rng, 2, 9), 2
    root = int(base ** pw) ** (1 / pw) if False else None
    # wortel-opgave: wortel van een kwadraat
    n = _nz(rng, 3, 12)
    return _item(f"Bereken: √{n * n}", str(n),
                 f"√{n*n} = {n} want {n}² = {n*n}.", pattern="root")


# ── Procenten ────────────────────────────────────────────────────────

def _p_pct_of(rng, s, edu, lv):
    """Percentage van een bedrag."""
    pct = _nz(rng, 5, 60)
    base = _nz(rng, 2, max(2, s)) * 10
    res = pct * base / 100
    return _item(f"Bereken {pct}% van {base}.", f"{res:g}",
                 f"{pct}/100 × {base} = {res:g}.", pattern="pct_of")


def _p_pct_whole(rng, s, edu, lv):
    """Het geheel: p% komt overeen met deel D."""
    pct = rng.choice((20, 25, 40, 50, 60, 75))
    whole = rng.randint(2, max(2, s)) * (100 // pct if 100 % pct == 0 else 1)
    part = pct * whole / 100
    return _item(f"{pct}% van een getal is {part:g}. Hoe groot is het "
                 f"geheel?", f"{whole:g}",
                 f"{part:g} = {pct}% van x => x = {part:g} × 100/{pct} "
                 f"= {whole:g}.", pattern="pct_whole")


def _p_pct_change(rng, s, edu, lv):
    """Procentuele toename/afname."""
    old = _nz(rng, 20, max(20, s * 10))
    pct = _nz(rng, 5, 40)
    up = rng.random() < 0.5
    new = round(old * (1 + pct / 100 if up else 1 - pct / 100), 2)
    return _item(f"Een bedrag van {old} verandert met {pct}% "
                 f"{'meer' if up else 'minder'}. Bereken het nieuwe "
                 f"bedrag.", f"{new:g}",
                 f"{old} × (1 {'+' if up else '−'} {pct}/100) = {new:g}.",
                 pattern="pct_change")


def _p_discount(rng, s, edu, lv):
    """Korting: prijs − x%."""
    price = _nz(rng, 5, max(5, s)) * 10
    pct = rng.choice((10, 20, 25, 30, 40, 50))
    discount = price * pct / 100
    final = price - discount
    return _item(f"Een product kost {price} en krijgt {pct}% korting. "
                 f"Hoeveel betaal je?", f"{final:g}",
                 f"Korting = {price} × {pct}/100 = {discount:g}; "
                 f"{price} − {discount:g} = {final:g}.",
                 steps=[(f"{price} × {pct}/100", f"= {discount:g}"),
                        (f"{price} − {discount:g}", f"= {final:g}")],
                 pattern="discount")


def _p_vat(rng, s, edu, lv):
    """BTW: prijs incl. of excl. 21%."""
    net = _nz(rng, 10, max(10, s * 5))
    vat = round(net * 0.21, 2)
    gross = net + vat
    return _item(f"Een artikel kost exclusief BTW {net}. "
                 f"BTW is 21%. Hoeveel betaal je inclusief BTW?",
                 f"{gross:g}",
                 f"BTW = {net} × 0,21 = {vat:g}; totaal = {gross:g}.",
                 pattern="vat")


def _p_profit(rng, s, edu, lv):
    """Winst en verlies: inkoop vs verkoopprijs."""
    cost = _nz(rng, 10, max(10, s * 5))
    sell = cost + _nz(rng, 1, max(1, s)) * 5
    profit = sell - cost
    pct = round(profit / cost * 100, 1)
    return _item(f"Inkoopprijs {cost}, verkoopprijs {sell}. "
                 f"Bereken winst in € en als percentage.",
                 f"{profit:g} (€); {pct:g}%",
                 f"Winst = {sell} − {cost} = {profit:g}; "
                 f"{profit:g}/{cost} × 100 = {pct:g}%.",
                 pattern="profit")


def _p_compound_pct(rng, s, edu, lv):
    """Twee opeenvolgende procentuele veranderingen."""
    base = _nz(rng, 50, max(50, s * 10))
    p1, p2 = _nz(rng, 5, 25), _nz(rng, 5, 25)
    mid = base * (1 + p1 / 100)
    final = round(mid * (1 - p2 / 100), 2)
    return _item(f"Een bedrag van {base} stijgt eerst met {p1}% en "
                 f"daalt daarna met {p2}%. Bereken het eindbedrag.",
                 f"{final:g}",
                 f"{base} × 1,{str(p1).replace('.', ',')} = {mid:g}; "
                 f"× (1 − {p2}/100) = {final:g}.",
                 pattern="compound_pct")


# ── Algebra ──────────────────────────────────────────────────────────

def _p_linear_eq(rng, s, edu, lv):
    """Eenvoudige lineaire vergelijking ax + b = c."""
    a = _nz(rng, 2, 9)
    x = _nz(rng, -s, s)
    b = _nz(rng, -s * 2, s * 2)
    c = a * x + b
    return _item(f"Los op: {a}x {'+' if b >= 0 else '−'} "
                 f"{abs(b)} = {c}", f"x = {x}",
                 f"{a}x = {c - b}; x = {x}.",
                 steps=[(f"{a}x = {c - b}", ""),
                        (f"x = {x}", "")],
                 pattern="linear_eq")


def _p_linear_eq_paren(rng, s, edu, lv):
    """Vergelijking met haakjes: a(x + b) = c."""
    a = _nz(rng, 2, 6)
    inner = _nz(rng, -s, s)
    x = _nz(rng, -s, s)
    c = a * (x + inner)
    return _item(f"Los op: {a}(x {'+' if inner >= 0 else '−'} "
                 f"{abs(inner)}) = {c}", f"x = {x}",
                 f"x {'+' if inner >= 0 else '−'} {abs(inner)} = "
                 f"{c // a}; x = {x}.", pattern="linear_eq_paren")


def _p_linear_eq_both(rng, s, edu, lv):
    """Variabelen aan beide kanten: ax + b = cx + d."""
    x = _nz(rng, -s, s)
    a, c = _nz(rng, 2, 9), _nz(rng, 2, 9)
    while a == c:
        c = _nz(rng, 2, 9)
    b, d = _nz(rng, -s, s), _nz(rng, -s, s)
    lhs, rhs = a * x + b, c * x + d
    return _item(f"Los op: {a}x {'+' if b >= 0 else '−'} {abs(b)} = "
                 f"{c}x {'+' if d >= 0 else '−'} {abs(d)}",
                 f"x = {x}",
                 f"({a - c})x = {d - b}; x = {x}.",
                 pattern="linear_eq_both")


def _p_inequality(rng, s, edu, lv):
    """Ongelijkheid: ax + b < c."""
    a = _nz(rng, 2, 9)
    x = _nz(rng, -s, s)
    b = _nz(rng, -s, s)
    c = a * x + b
    return _item(f"Los op: {a}x {'+' if b >= 0 else '−'} {abs(b)} < {c}",
                 f"x < {x}",
                 f"{a}x < {c - b}; x < {x}.", pattern="inequality")


def _p_system(rng, s, edu, lv):
    """Stelsel van twee vergelijkingen (eenvoudig)."""
    x, y = _nz(rng, -s, s), _nz(rng, -s, s)
    a, b, c, d, e, f = (_nz(rng, 1, 5) for _ in range(6))
    r1, r2 = a * x + b * y, c * x + d * y
    return _item(f"Los het stelsel op:\n{a}x + {b}y = {r1}\n"
                 f"{c}x + {d}y = {r2}",
                 f"x = {x}, y = {y}",
                 f"Substitutie of eliminatie geeft x = {x}, y = {y}.",
                 pattern="system")


def _p_expand(rng, s, edu, lv):
    """Haakjes uitwerken: (ax + b)(cx + d)."""
    a, c = _nz(rng, 1, 4), _nz(rng, 1, 4)
    b, d = _nz(rng, -s, s), _nz(rng, -s, s)
    # (ax+b)(cx+d) = ac x² + (ad+bc) x + bd
    return _item(f"Werk uit: ({a}x {'+' if b >= 0 else '−'} {abs(b)})"
                 f"({c}x {'+' if d >= 0 else '−'} {abs(d)})",
                 f"{a*c}x² {'+' if a*d + b*c >= 0 else '−'} "
                 f"{abs(a*d + b*c)}x {'+' if b*d >= 0 else '−'} "
                 f"{abs(b*d)}",
                 f"Distributeer: {a*c}x² + ({a*d}+{b*c})x + {b*d}.",
                 pattern="expand")


def _p_factor(rng, s, edu, lv):
    """Ontbinden in factoren: x² + bx + c met nice wortels."""
    r1, r2 = _nz(rng, -s, s), _nz(rng, -s, s)
    b, c = -(r1 + r2), r1 * r2
    sign = lambda v: "+" if v >= 0 else "−"
    return _item(f"Ontbind in factoren: x² {'+' if b >= 0 else '−'} "
                 f"{abs(b)}x {'+' if c >= 0 else '−'} {abs(c)}",
                 f"(x {'−' if r1 < 0 else '+'} {abs(r1)})(x "
                 f"{'−' if r2 < 0 else '+'} {abs(r2)})",
                 f"Zoek twee getallen met product {c} en som {-b}: "
                 f"{r1} en {r2}.", pattern="factor")


def _p_quad_eq(rng, s, edu, lv):
    """Kwadratische vergelijking met flotte wortels x² = p of (x-r)²=p."""
    if rng.random() < 0.5:
        r = _nz(rng, 2, 12)
        return _item(f"Los op: x² = {r*r}",
                     f"x = {r} of x = {-r}",
                     f"x = ±√{r*r} = ±{r}.", pattern="quad_eq")
    r = _nz(rng, 2, s)
    k = _nz(rng, 1, 9)
    return _item(f"Los op: (x {'−' if r < 0 else '+'} {abs(r)})² = {k*k}",
                 f"x = {r + k} of x = {r - k}",
                 f"x {'−' if r < 0 else '+'} {abs(r)} = ±{k}.",
                 pattern="quad_eq")


# ── Verbanden en functies ────────────────────────────────────────────

def _p_linear_fn(rng, s, edu, lv):
    """y=ax+b invullen / rico+bepalen."""
    a, b = _nz(rng, -5, 7), _nz(rng, -10, 10)
    x = _nz(rng, -s, s)
    y = a * x + b
    return _item(f"Voor y = {a}x {'+' if b >= 0 else '−'} {abs(b)}: "
                 f"bereken y bij x = {x}.", str(y),
                 f"y = {a}×{x} {'+' if b >= 0 else '−'} {abs(b)} = {y}.",
                 pattern="linear_fn")


def _p_rico(rng, s, edu, lv):
    """Richtingscoëfficiënt uit twee punten."""
    x1, x2 = _nz(rng, -s, s), _nz(rng, -s, s)
    while x2 == x1:
        x2 = _nz(rng, -s, s)
    a = _nz(rng, -4, 6)
    b = _nz(rng, -10, 10)
    y1, y2 = a * x1 + b, a * x2 + b
    return _item(f"Een lineair verband gaat door ({x1}, {y1}) en "
                 f"({x2}, {y2}). Bepaal de rico.",
                 f"a = {a}",
                 f"a = ({y2} − {y1})/({x2} − {x1}) = {a}.",
                 pattern="rico")


def _p_proportional(rng, s, edu, lv):
    """Evenredig verband: y = ax."""
    a = _nz(rng, 2, 9)
    x = _nz(rng, 2, max(2, s))
    y = a * x
    return _item(f"Een evenredig verband heeft y = {a}x. "
                 f"Bereken y bij x = {x}.", str(y),
                 f"y = {a} × {x} = {y}.", pattern="proportional")


def _p_inverse_prop(rng, s, edu, lv):
    """Omgekeerd evenredig: xy = c."""
    x = _nz(rng, 2, 9)
    y = _nz(rng, 2, max(2, s))
    c = x * y
    return _item(f"Twee grootheden zijn omgekeerd evenredig met "
                 f"{x} × y = {c}. Bereken y bij x = {x}.",
                 str(y), f"y = {c} ÷ {x} = {y}.", pattern="inverse")


def _p_intercept(rng, s, edu, lv):
    """Snijpunt van y=ax+b met y-as (x=0) of met horizontale lijn."""
    a, b = _nz(rng, -5, 7), _nz(rng, -10, 10)
    if rng.random() < 0.5:
        return _item(f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)} snijdt "
                     f"de y-as. Bereken het snijpunt.",
                     f"(0, {b})", f"Bij x=0 is y = {b}.",
                     pattern="intercept")
    y0 = _nz(rng, -10, 10)
    while (y0 - b) % a if a else True:
        y0 = _nz(rng, -10, 10)
        if a and (y0 - b) % a == 0:
            break
        if not a:
            break
    x0 = (y0 - b) // a if a else 0
    return _item(f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)} snijdt "
                 f"de lijn y = {y0}. Bereken het snijpunt.",
                 f"({x0}, {y0})",
                 f"{a}x {'+' if b >= 0 else '−'} {abs(b)} = {y0} "
                 f"=> x = {x0}.", pattern="intercept")


def _p_quad_fn(rng, s, edu, lv):
    """Kwadratische functie: top of snijpunten met x-as."""
    a = rng.choice((-2, -1, 1, 2))
    x0 = _nz(rng, -4, 4)
    y0 = _nz(rng, -6, 6)
    # y = a(x-x0)^2 + y0 ; vraag y bij x=x0+d
    d = _nz(rng, 1, 3)
    y = a * d * d + y0
    return _item(f"Voor y = {a}(x {'−' if x0 < 0 else '+'} {abs(x0)})² "
                 f"{'+' if y0 >= 0 else '−'} {abs(y0)}: bereken y bij "
                 f"x = {x0 + d}.", str(y),
                 f"y = {a}×{d}² {'+' if y0 >= 0 else '−'} {abs(y0)} = {y}.",
                 pattern="quad_fn")


def _p_exp_growth(rng, s, edu, lv):
    """Exponentiële groei: y = b · g^x of-groei."""
    b = _nz(rng, 10, 500)
    pct = rng.choice((5, 10, 20, 25, 50))
    years = _nz(rng, 1, 4)
    factor = 1 + pct / 100
    val = round(b * factor ** years, 2)
    return _item(f"Een bedrag van {b} groeit elk jaar met {pct}%. "
                 f"Hoeveel is het na {years} jaar?", f"{val:g}",
                 f"{b} × {factor:g}^{years} = {val:g}.",
                 pattern="exp_growth")


def _p_exp_decay(rng, s, edu, lv):
    """Exponentiële afname (krimp)."""
    b = _nz(rng, 200, 2000)
    pct = rng.choice((5, 10, 20, 25))
    years = _nz(rng, 1, 4)
    val = round(b * (1 - pct / 100) ** years, 2)
    return _item(f"Een voorraad van {b} krimpt elk jaar met {pct}%. "
                 f"Hoeveel is er na {years} jaar?", f"{val:g}",
                 f"{b} × {1 - pct/100:g}^{years} = {val:g}.",
                 pattern="exp_decay")


# ── Meetkunde ────────────────────────────────────────────────────────

def _p_angle(rng, s, edu, lv):
    """Hoekberekeningen: supplementair/complementair/gelijknamig."""
    kind = rng.choice(("supplementair", "complementair"))
    if kind == "supplementair":
        a = _nz(rng, 20, 160)
        ans = 180 - a
        return _item(f"Een hoek is {a}°. Hoe groot is de supplementaire "
                     f"hoek?", f"{ans}°", f"180° − {a}° = {ans}°.",
                     pattern="angle")
    a = _nz(rng, 20, 70)
    ans = 90 - a
    return _item(f"Een hoek is {a}°. Hoe groot is de complementaire "
                 f"hoek?", f"{ans}°", f"90° − {a}° = {ans}°.",
                 pattern="angle")


def _p_triangle(rng, s, edu, lv):
    """Driehoek: ontbrekende hoek of omtrek."""
    if rng.random() < 0.5:
        a, b = _nz(rng, 40, 80), _nz(rng, 40, 80)
        while a + b >= 170:
            a, b = _nz(rng, 40, 80), _nz(rng, 40, 80)
        c = 180 - a - b
        return _item(f"In een driehoek zijn twee hoeken {a}° en {b}°. "
                     f"Bereken de derde hoek.", f"{c}°",
                     f"180° − {a}° − {b}° = {c}°.", pattern="triangle")
    a, b, c = (_nz(rng, 3, s) for _ in range(3))
    return _item(f"Een driehoek heeft zijden {a}, {b} en {c} cm. "
                 f"Bereken de omtrek.", f"{a+b+c} cm",
                 f"{a} + {b} + {c} = {a+b+c} cm.", pattern="triangle")


def _p_pythagoras(rng, s, edu, lv):
    """Pythagoras: a² + b² = c² met pitagorese drietallen."""
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (9, 12, 15),
               (8, 15, 17), (7, 24, 25), (12, 16, 20), (10, 24, 26)]
    a, b, c = triples[rng.randrange(len(triples))]
    k = rng.choice((1, 1, 1, 2)) if lv != "basis" else 1
    a, b, c = a * k, b * k, c * k
    miss = rng.choice(("a", "b", "c"))
    if miss == "c":
        return _item(f"Een rechthoekige driehoek heeft rechthoekszijden "
                     f"{a} en {b}. Bereken de hypotenusa.", str(c),
                     f"c² = {a}² + {b}² = {a*a + b*b}; c = {c}.",
                     pattern="pythagoras")
    if miss == "a":
        return _item(f"Een rechthoekige driehoek heeft hypotenusa {c} "
                     f"en een rechthoekszijde {b}. Bereken de andere "
                     f"rechthoekszijde.", str(a),
                     f"a² = {c}² − {b}² = {c*c - b*b}; a = {a}.",
                     pattern="pythagoras")
    return _item(f"Een rechthoekige driehoek heeft hypotenusa {c} "
                 f"en een rechthoekszijde {a}. Bereken de andere "
                 f"rechthoekszijde.", str(b),
                 f"b² = {c}² − {a}² = {c*c - a*a}; b = {b}.",
                 pattern="pythagoras")


def _p_area(rng, s, edu, lv):
    """Oppervlakte: rechthoek, driehoek of cirkel."""
    shape = rng.choice(("rect", "triangle", "circle"))
    if shape == "rect":
        w, h = _nz(rng, 2, s), _nz(rng, 2, s)
        return _item(f"Een rechthoek is {w} cm bij {h} cm. "
                     f"Bereken de oppervlakte.", f"{w*h} cm²",
                     f"{w} × {h} = {w*h} cm².", figure="rectangle",
                     pattern="area")
    if shape == "triangle":
        b_, h_ = _nz(rng, 2, s), _nz(rng, 2, s)
        a2 = b_ * h_
        return _item(f"Een driehoek heeft basis {b_} cm en hoogte "
                     f"{h_} cm. Bereken de oppervlakte.",
                     f"{a2/2:g} cm²" if a2 % 2 else f"{a2//2} cm²",
                     f"½ × {b_} × {h_} = {a2/2:g} cm².",
                     figure="triangle", pattern="area")
    r = _nz(rng, 1, max(1, s // 2))
    return _item(f"Een cirkel heeft straal {r} cm. Bereken de "
                 f"oppervlakte (π ≈ 3,14).",
                 f"{round(3.14 * r * r, 2):g} cm²",
                 f"πr² = 3,14 × {r}² = {round(3.14*r*r,2):g} cm².",
                 figure="circle", pattern="area")


def _p_volume(rng, s, edu, lv):
    """Inhoud: balk of cylinder."""
    if rng.random() < 0.6:
        l, w, h = (_nz(rng, 2, s) for _ in range(3))
        return _item(f"Een balk is {l} × {w} × {h} cm. Bereken de "
                     f"inhoud.", f"{l*w*h} cm³",
                     f"{l} × {w} × {h} = {l*w*h} cm³.",
                     figure="cuboid", pattern="volume")
    r, h = _nz(rng, 1, max(1, s // 3)), _nz(rng, 2, s)
    v = round(3.14 * r * r * h, 2)
    return _item(f"Een cylinder heeft straal {r} cm en hoogte {h} cm. "
                 f"Bereken de inhoud (π ≈ 3,14).", f"{v:g} cm³",
                 f"πr²h = 3,14 × {r}² × {h} = {v:g} cm³.",
                 pattern="volume")


def _p_perimeter(rng, s, edu, lv):
    """Omtrek: rechthoek of vierkant."""
    if rng.random() < 0.5:
        w, h = _nz(rng, 2, s), _nz(rng, 2, s)
        return _item(f"Een rechthoek is {w} cm bij {h} cm. Bereken de "
                     f"omtrek.", f"{2*(w+h)} cm",
                     f"2 × ({w} + {h}) = {2*(w+h)} cm.",
                     figure="rectangle", pattern="perimeter")
    z = _nz(rng, 2, s)
    return _item(f"Een vierkant heeft zijden van {z} cm. Bereken de "
                 f"omtrek.", f"{4*z} cm", f"4 × {z} = {4*z} cm.",
                 pattern="perimeter")


def _p_scale(rng, s, edu, lv):
    """Schaal: vergroot/verklein afmetingen."""
    factor = rng.choice((2, 3, 4, 5, 0.5))
    base = _nz(rng, 2, max(2, s))
    res = base * factor
    direction = "vergroten" if factor > 1 else "verkleinen"
    return _item(f"Een figuur wordt {direction} met factor {factor:g}. "
                 f"Een zijdep is {base} cm. Hoe lang wordt die zijdep?",
                 f"{res:g} cm",
                 f"{base} × {factor:g} = {res:g} cm.",
                 pattern="scale")


def _p_coordinates(rng, s, edu, lv):
    """Coördinaten: afstand of midden."""
    x1, y1 = _nz(rng, -s, s), _nz(rng, -s, s)
    x2, y2 = _nz(rng, -s, s), _nz(rng, -s, s)
    gspec = {"gen": "axes",
             "points": [[x1, y1, "A"], [x2, y2, "B"]],
             "segments": [[[x1, y1], [x2, y2]]]}
    if rng.random() < 0.5:
        mx = Fraction(x1 + x2, 2); my = Fraction(y1 + y2, 2)
        return _item(f"Bepaal het midden van ({x1}, {y1}) en "
                     f"({x2}, {y2}).",
                     f"({g2._format_num(mx)}, {g2._format_num(my)})",
                     f"(({x1}+{x2})/2, ({y1}+{y2})/2) = "
                     f"({g2._format_num(mx)}, {g2._format_num(my)}).",
                     extra={"gen_spec": gspec},
                     pattern="coordinates")
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    if dx == dy:
        return _item(f"Bepaal de afstand tussen ({x1}, {y1}) en "
                     f"({x2}, {y2}).",
                     f"√({dx}² + {dy}²) = √{dx*dx + dy*dy}",
                     f"√({dx*dx} + {dy*dy}) = √{dx*dx + dy*dy}.",
                     extra={"gen_spec": gspec},
                     pattern="coordinates")
    return _item(f"Bepaal de afstand tussen ({x1}, {y1}) en "
                 f"({x2}, {y2}) (axiale afstand).",
                 f"{dx + dy}",
                 f"|{x2}−{x1}| + |{y2}−{y1}| = {dx} + {dy} = {dx+dy}.",
                 extra={"gen_spec": gspec},
                 pattern="coordinates")


# ── Statistiek ───────────────────────────────────────────────────────

def _p_mean(rng, s, edu, lv):
    """Gemiddelde van een dataset."""
    n = rng.choice((4, 5, 5, 6))
    vals = [_nz(rng, 1, max(2, s * 2)) for _ in range(n)]
    total = sum(vals)
    mean = total / n
    return _item(f"Bereken het gemiddelde van: "
                 f"{', '.join(map(str, vals))}.",
                 f"{g2._format_num(Fraction(total, n))}",
                 f"Som = {total}; deel door {n}: "
                 f"{g2._format_num(Fraction(total, n))}.",
                 pattern="mean")


def _p_median_mode(rng, s, edu, lv):
    """Mediaan of modus."""
    vals = sorted(_nz(rng, 1, max(2, s * 2)) for _ in range(5))
    if rng.random() < 0.5:
        med = vals[2]
        return _item(f"Bepaal de mediaan van: "
                     f"{', '.join(map(str, vals))}.", str(med),
                     f"Gesorteerd: {vals}; het middelste getal is {med}.",
                     pattern="median")
    # modus: dupliceer één waarde
    vals[2] = vals[1]
    mode = vals[1]
    return _item(f"Bepaal de modus van: "
                 f"{', '.join(map(str, vals))}.", str(mode),
                 f"{mode} komt het vaakst voor.", pattern="mode")


def _p_range(rng, s, edu, lv):
    """Spreidingsbreedte."""
    vals = [_nz(rng, 1, max(2, s * 2)) for _ in range(5)]
    r = max(vals) - min(vals)
    return _item(f"Bepaal de spreidingsbreedte van: "
                 f"{', '.join(map(str, vals))}.", str(r),
                 f"Grootste − kleinste = {max(vals)} − {min(vals)} = {r}.",
                 pattern="range")


def _p_frequency(rng, s, edu, lv):
    """Relatieve frequentie uit absolute."""
    counts = [_nz(rng, 1, 8) for _ in range(3)]
    total = sum(counts)
    i = rng.randrange(3)
    rel = Fraction(counts[i], total)
    return _item(f"Frequenties: A={counts[0]}, B={counts[1]}, "
                 f"C={counts[2]}. Bereken de relatieve frequentie van "
                 f"{'ABC'[i]} als breuk en percentage.",
                 f"{counts[i]}/{total} = {g2._format_num(rel)}",
                 f"{counts[i]}/{total} = "
                 f"{round(float(rel)*100, 1):g}%.",
                 pattern="frequency")


# ── Kansrekening ─────────────────────────────────────────────────────

def _p_probability(rng, s, edu, lv):
    """Eenvoudige kans: munten, dobbelsteen,URN."""
    kind = rng.choice(("coin", "dice", "urn"))
    if kind == "coin":
        flips = _nz(rng, 2, 4)
        return _item(f"Je gooit {flips} munten. Hoe groot is de kans dat "
                     f"allemaal kop zijn? (als breuk)",
                     f"1/{2 ** flips}",
                     f"Elke worp heeft kans 1/2; "
                     f"(1/2)^{flips} = 1/{2 ** flips}.",
                     pattern="probability")
    if kind == "dice":
        d = _nz(rng, 1, 6)
        face = _nz(rng, 1, 6)
        return _item(f"Je gooit een dobbelsteen. Hoe groot is de kans op "
                     f"{face}? (als breuk)", f"1/6",
                     f"Eén gunstige uitkomst van 6: 1/6.",
                     pattern="probability")
    total = _nz(rng, 5, 10)
    fav = _nz(rng, 1, total - 1)
    return _item(f"In een vaas zitten {total} ballen waarvan {fav} rood "
                 f"zijn. Hoe groot is de kans op rood? (als breuk)",
                 f"{fav}/{total}",
                 f"{fav} gunstige van {total}: {fav}/{total}.",
                 pattern="probability")


def _p_probability_pct(rng, s, edu, lv):
    """Kans als percentage."""
    fav, total = _nz(rng, 1, 9), _nz(rng, 10, 20)
    pct = round(fav / total * 100, 1)
    return _item(f"Er zijn {fav} gunstige uitkomsten in {total} "
                 f"pogingen. Hoe groot is de kans in percentage?",
                 f"{pct:g}%", f"{fav}/{total} × 100 = {pct:g}%.",
                 pattern="probability_pct")


# ── Redeneren / foutanalyse ──────────────────────────────────────────

def _p_error_analysis(rng, s, edu, lv):
    """Foutieve berekening herkennen: wat ging fout?"""
    a, b = _nz(rng, 3, 9), _nz(rng, 3, 9)
    wrong = a + b * 2  # veelgemaakte fout: a+b×2 vs (a+b)×2 of a×b+a
    correct = a * b + a
    return _item(f"Een leerling berekent {a} × {b} + {a} en krijgt "
                 f"{wrong} als antwoord. Welke fout is gemaakt?",
                 f"{a} × {b} + {a} = {correct}, niet {wrong}",
                 f"De vermenigvuldiging moet eerst: {a}×{b} = {a*b}; "
                 f"{a*b} + {a} = {correct}.",
                 pattern="error_analysis")


def _p_missing_step(rng, s, edu, lv):
    """Ontbrekende tussenstap aanvullen."""
    a, b = _nz(rng, 3, 9), _nz(rng, 3, 9)
    prod = a * b
    return _item(f"Vul de ontbrekende stap aan:\n{a} × {b} = ____\n"
                 f"____ + {a} = {prod + a}",
                 f"{prod}; {prod}",
                 f"{a} × {b} = {prod}; {prod} + {a} = {prod + a}.",
                 pattern="missing_step")


# ════════════════════════════════════════════════════════════════════
# PATRONEN 2.0 — structureel opgavevormen (MS13)
# ════════════════════════════════════════════════════════════════════

def _p_linear_eq_frac(rng, s, edu, lv):
    """Vergelijking met breukcoëfficiënt: (a/b)x + c = d."""
    b = _nz(rng, 2, 5)
    x = _nz(rng, -s, s)
    a = _nz(rng, 2, 6)
    c = _nz(rng, -s, s)
    # (a/b)x + c = d  =>  x = (d-c)*b/a ; kies d zodat x nice is
    d = c + Fraction(a * x, b)
    if d.denominator != 1:
        return _p_linear_eq(rng, s, edu, lv)
    d = int(d)
    return _item(f"Los op: {a}/{b}x {'+' if c >= 0 else '−'} "
                 f"{abs(c)} = {d}", f"x = {x}",
                 f"{a}/{b}x = {d - c}; x = ({d - c}) × {b}/{a} = {x}.",
                 pattern="linear_eq_frac")


def _p_linear_eq_simplify(rng, s, edu, lv):
    """Eerst vereenvoudigen: ax + bx + c = d."""
    a, b = _nz(rng, 2, 7), _nz(rng, 2, 7)
    x = _nz(rng, -s, s)
    c = _nz(rng, -s, s)
    d = (a + b) * x + c
    return _item(f"Los op: {a}x + {b}x {'+' if c >= 0 else '−'} "
                 f"{abs(c)} = {d}", f"x = {x}",
                 f"Vereenvoudig: {a + b}x = {d - c}; x = {x}.",
                 pattern="linear_eq_simplify")


def _p_linear_eq_context(rng, s, edu, lv):
    """Contextvergelijking: leaft op(linear)."""
    price = _nz(rng, 3, max(3, s // 2))
    n = _nz(rng, 2, 6)
    total = _nz(rng, 20, max(20, s * 4))
    fixed = total - price * n
    if fixed <= 0:
        fixed = _nz(rng, 1, 10)
        total = fixed + price * n
    return _item(f"Bij de SPORTSCHOOL betaal je {fixed} euro "
                 f"instaptarief EN {price} euro per les. Je hebt in "
                 f"totaal {total} euro betaald. Hoeveel lessen heb je "
                 f"gehad?",
                 str(n),
                 f"{fixed} + {price}x = {total} => {price}x = "
                 f"{total - fixed}; x = {n}.",
                 pattern="linear_eq_context")


def _p_ineq_frac(rng, s, edu, lv):
    """Ongelijkheid met breuk: x/a < b."""
    a = _nz(rng, 2, 6)
    x = _nz(rng, -s, s)
    k = _nz(rng, 1, 5)
    # x/a < k  =>  x < a*k  (a>0)
    bound = a * k
    return _item(f"Los op: x/{a} < {k}", f"x < {bound}",
                 f"x < {k} × {a} = {bound}.", pattern="ineq_frac")


def _p_system_subst(rng, s, edu, lv):
    """Stelsel met substitutie: y = ax + b in tweede vg."""
    a, b = _nz(rng, 2, 5), _nz(rng, -s, s)
    x = _nz(rng, -s, s)
    y = a * x + b
    c = _nz(rng, 2, 5)
    d = c * x + a * y + b  # c*x + a*y + b = d
    return _item(f"Los het stelsel op:\ny = {a}x {'+' if b >= 0 else '−'} "
                 f"{abs(b)}\n{c}x + {a}y {'+' if b >= 0 else '−'} "
                 f"{abs(b)} = {d}",
                 f"x = {x}, y = {y}",
                 f"Substitueer y: {c}x + {a}({a}x {'+' if b >= 0 else '−'} "
                 f"{abs(b)}) {'+' if b >= 0 else '−'} {abs(b)} = {d} "
                 f"=> x = {x}, y = {y}.",
                 pattern="system_subst")


def _p_quad_general(rng, s, edu, lv):
    """Kwadratische vg ax²+bx+c=0 met rationale wortels."""
    r1, r2 = _nz(rng, -s, s), _nz(rng, -s, s)
    if r1 == r2:
        r2 += 1
    # (x-r1)(x-r2)=x²-(r1+r2)x+r1r2 ; evt met factor a
    a = rng.choice((1, 1, 2)) if edu in ("havo", "vwo") else 1
    B = -(r1 + r2) * a
    C = r1 * r2 * a
    if a == 1:
        prompt = (f"Los op: x² {'+' if B >= 0 else '−'} {abs(B)}x "
                  f"{'+' if C >= 0 else '−'} {abs(C)} = 0")
    else:
        prompt = (f"Los op: {a}x² {'+' if B >= 0 else '−'} {abs(B)}x "
                  f"{'+' if C >= 0 else '−'} {abs(C)} = 0")
    return _item(prompt, f"x = {r1} of x = {r2}",
                 f"Factoriseer of abc-formule: wortels {r1} en {r2}.",
                 pattern="quad_general")


def _p_expand_context(rng, s, edu, lv):
    """Haakjes uitwerken in context (oppervlakte)."""
    a = _nz(rng, 2, 6)
    b = _nz(rng, 1, s)
    c = _nz(rng, 2, 5)
    d = _nz(rng, 1, s)
    area = a * c + a * d + b * c + b * d
    return _item(f"Een rechthoek van {a + b} bij {c + d} wordt "
                 f"opgedeeld in vierdelen. Bereken de totale "
                 f"oppervlakte door eerst ({a} + {b}) × ({c} + {d}) "
                 f"uit te werken.",
                 f"{area}",
                 f"({a}+{b})({c}+{d}) = {a*c} + {a*d} + {b*c} + {b*d} "
                 f"= {area}.",
                 pattern="expand_context")


def _p_algebraic_fraction(rng, s, edu, lv):
    """Algebraïsche breuk vereenvoudigen: (ax+ay)/(bx+by)=a/b."""
    a, b = _nz(rng, 2, 9), _nz(rng, 2, 9)
    x = _nz(rng, -s, s)
    k = _nz(rng, 2, 5)
    # (a*x + a*k)/(b*x + b*k) = a/b
    num = f"{a}x + {a*k}" if a * k >= 0 else f"{a}x − {abs(a*k)}"
    den = f"{b}x + {b*k}" if b * k >= 0 else f"{b}x − {abs(b*k)}"
    return _item(f"Vereenvoudig de breuk ({num}) / ({den}) voor "
                 f"x ≠ −{k}.",
                 f"{a}/{b}",
                 f"Factor {a} uit teller en {b} uit noemer: "
                 f"{a}(x+{k}) / {b}(x+{k}) = {a}/{b}.",
                 pattern="algebraic_fraction")


def _p_substitution(rng, s, edu, lv):
    """Formule invullen/herleiden: LOS a + b·x = c naar x."""
    a, b = _nz(rng, -s, s), _nz(rng, 2, 6)
    x = _nz(rng, -s, s)
    c = a + b * x
    return _item(f"Herleid {a} + {b}x = {c} naar x.", f"x = {x}",
                 f"{b}x = {c - a}; x = {x}.", pattern="substitution")


def _p_formula_eval(rng, s, edu, lv):
    """Formule invullen met context (natuurkunde-achtig)."""
    # s = v·t ; v=tijd
    v = _nz(rng, 2, 9)
    t = _nz(rng, 1, 6)
    dist = v * t
    return _item(f"Een auto rijdt met {v} km/u gedurende {t} uur. "
                 f"Bereken de afstand met s = v × t.", f"{dist} km",
                 f"s = {v} × {t} = {dist} km.", pattern="formula_eval")


def _p_rekenvolgorde_paren(rng, s, edu, lv):
    """Rekenvolgorde met haakjes: (a + b) × c − d."""
    a, b = _nz(rng, 1, s), _nz(rng, 1, s)
    c = _nz(rng, 2, 6)
    d = _nz(rng, 1, s * c)
    ans = (a + b) * c - d
    return _item(f"Bereken: ({a} + {b}) × {c} − {d}", str(ans),
                 f"Eerst haakjes: {a + b}; dan {a + b} × {c} = "
                 f"{(a + b) * c}; min {d} = {ans}.",
                 pattern="chain_ops_paren")


def _p_divisibility(rng, s, edu, lv):
    """Deelbaarheid en priemfactoren."""
    primes = [2, 3, 5, 7, 11, 13]
    p = primes[rng.randrange(len(primes))]
    q = primes[rng.randrange(len(primes))]
    k = _nz(rng, 2, max(2, s // 2))
    n = p * q * k
    return _item(f"Schrijf {n} als product van priemfactoren.",
                 " × ".join([str(p), str(q), str(k)] if k > 1
                            else [str(p), str(q)]),
                 f"{n} = {p} × {q}" + (f" × {k}" if k > 1 else "")
                 + ".",
                 pattern="divisibility")


def _p_ggd(rng, s, edu, lv):
    """Grootste gemene deler."""
    import math as _m
    a, b = _nz(rng, 6, max(6, s * 3)), _nz(rng, 6, max(6, s * 3))
    g = _m.gcd(abs(a), abs(b))
    return _item(f"Bepaal de ggD van {abs(a)} en {abs(b)}.", str(g),
                 f"ggD({abs(a)}, {abs(b)}) = {g}.", pattern="ggd")


def _p_fraction_div(rng, s, edu, lv):
    """Breuken delen."""
    a, b = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
    c, d = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
    res = Fraction(a, b) / Fraction(c, d)
    return _item(f"Bereken: {a}/{b} ÷ {c}/{d}", g2._format_num(res),
                 f"{a}/{b} × {d}/{c} = {g2._format_num(res)}.",
                 pattern="fraction_div")


def _p_ratio_table(rng, s, edu, lv):
    """Verhoudingstabel: tabel met missing waarde."""
    a, b = _nz(rng, 1, 6), _nz(rng, 1, 6)
    k = _nz(rng, 2, max(2, s // 3))
    miss = rng.choice(("a", "b", "k"))
    if miss == "a":
        va, vb, vk = a * k, b * k, k
        return _item(f"Vul de tabel aan: {va} : {vb} = {a} : {b} "
                     f"= ? : {b}", str(a),
                     f"Schaal {vb}/{b} = {k}; {a} × {k} = {a*k}... "
                     f"de eerste waarde is {a}.",
                     pattern="ratio_table")
    if miss == "b":
        return _item(f"Vul aan: {a*k} : ? = {a} : {b}", str(b * k),
                     f"Schaal {k}: {b} × {k} = {b * k}.",
                     pattern="ratio_table")
    return _item(f"Vul aan: ? : {b*k} = {a} : {b}", str(a * k),
                 f"Schaal {k}: {a} × {k} = {a * k}.",
                 pattern="ratio_table")


def _p_pct_increase_chain(rng, s, edu, lv):
    """Percentage toenemen， (keten)."""
    base = _nz(rng, 40, max(40, s * 8))
    p1 = _nz(rng, 10, 30)
    p2 = _nz(rng, 10, 30)
    v = round(base * (1 + p1 / 100) * (1 - p2 / 100), 2)
    return _item(f"Een prijs van {base} stijgt met {p1}% en daalt "
                 f"vervolgens met {p2}%. Bereken de eindprijs.",
                 f"{v:g}",
                 f"{base} × 1,{str(p1).replace('.', ',')} × "
                 f"(1 − {p2}/100) = {v:g}.",
                 pattern="compound_pct")


def _p_interest(rng, s, edu, lv):
    """Eenvoudige rente: spaarsom."""
    principal = _nz(rng, 100, max(100, s * 50))
    rate = rng.choice((2, 3, 4, 5))
    years = _nz(rng, 1, 5)
    interest = round(principal * rate / 100 * years, 2)
    total = principal + interest
    return _item(f"Je spaart {principal} euro tegen {rate}% rente "
                 f"per jaar, {years} jaar lang. Bereken de rente en "
                 f"het eindbedrag.",
                 f"Rente {interest:g}; eindbedrag {total:g}",
                 f"Rente = {principal} × {rate}/100 × {years} = "
                 f"{interest:g}; {principal} + {interest:g} = {total:g}.",
                 pattern="interest")


def _p_depreciation(rng, s, edu, lv):
    """Afschrijving: lineair."""
    price = _nz(rng, 1000, max(1000, s * 500))
    years = _nz(rng, 2, 8)
    annual = price / years
    after = round(price - annual * rng.choice((1, 2)), 2)
    y = rng.choice((1, 2))
    after = round(price - annual * y, 2)
    return _item(f"Een laptop van {price} euro wordt lineair over "
                 f"{years} jaar afgeschreven. Wat is de waarde na "
                 f"{y} jaar?", f"{after:g}",
                 f"Per jaar {annual:g} afschrijven: {price} − "
                 f"{annual:g} × {y} = {after:g}.",
                 pattern="depreciation")


def _p_mean_weighted(rng, s, edu, lv):
    """Gewogen gemiddelde."""
    n1, n2 = _nz(rng, 2, 6), _nz(rng, 2, 6)
    mA, mB = _nz(rng, 4, 9), _nz(rng, 4, 9)
    tot_n, tot_g = n1 + n2, n1 * mA + n2 * mB
    mean = Fraction(tot_g, tot_n)
    return _item(f"In klas A ({n1} leerlingen) is het gemiddelde {mA}; "
                 f"in klas B ({n2} leerlingen) is het {mB}. "
                 f"Bereken het gewogen gemiddelde.",
                 g2._format_num(mean),
                 f"({n1}×{mA} + {n2}×{mB})/{tot_n} = "
                 f"{tot_g}/{tot_n} = {g2._format_num(mean)}.",
                 pattern="mean_weighted")


def _p_boxplot_read(rng, s, edu, lv):
    """Boxplot interpreteren: welke uitslag is gunstiger."""
    med1, med2 = _nz(rng, 4, 9), _nz(rng, 4, 9)
    while med1 == med2:
        med2 = _nz(rng, 4, 9)
    return _item(f"Twee boxplots worden vergeleken. Boxplot A heeft "
                 f"mediaan {med1}, boxplot B mediaan {med2}. "
                 f"Welke heeft de hogere mediaan?",
                 "A" if med1 > med2 else "B",
                 f"Mediaan A = {med1}, B = {med2}.",
                 pattern="boxplot_read")


def _p_probability_tree(rng, s, edu, lv):
    """Kansboom: twee opeenvolgende keuzen."""
    # zak met R rode, B blauwe; trekking zonder teruglegging
    R, B = _nz(rng, 2, 5), _nz(rng, 2, 5)
    tot = R + B
    p_rr = Fraction(R, tot) * Fraction(R - 1, tot - 1)
    return _item(f"Een zak bevat {R} rode en {B} blauwe ballen. Je "
                 f"trekt er twee uit zonder teruglegging. Bereken de "
                 f"kans op twee keer rood (als breuk).",
                 g2._format_num(p_rr),
                 f"{R}/{tot} × {R-1}/{tot-1} = "
                 f"{g2._format_num(p_rr)}.",
                 pattern="probability_tree")


def _p_probability_complement(rng, s, edu, lv):
    """Complementaire kans: P(geen) = 1 - P(wel)."""
    fav, tot = _nz(rng, 1, 9), _nz(rng, 10, 20)
    comp = Fraction(tot - fav, tot)
    return _item(f"De kans opregen is {fav}/{tot}. Hoe groot is de "
                 f"kans op GEEN regen? (als breuk)",
                 g2._format_num(comp),
                 f"1 − {fav}/{tot} = {g2._format_num(comp)}.",
                 pattern="probability_complement")


def _p_expected_value(rng, s, edu, lv):
    """Verwachtingswaarde:-simple spel."""
    w = _nz(rng, 2, 20)
    lose = _nz(rng, 1, 5)
    prob_win = Fraction(1, rng.choice((4, 6, 8)))
    ev = prob_win * w - (1 - prob_win) * lose
    return _item(f"Een spel kost {lose} euro. Je wint {w} euro met "
                 f"kans {prob_win} (anders niets). Bereken de "
                 f"verwachtingswaarde.",
                 g2._format_num(ev),
                 f"{prob_win} × {w} − {1 - prob_win} × {lose} = "
                 f"{g2._format_num(ev)}.",
                 pattern="expected_value")


def _p_sin_cos(rng, s, edu, lv):
    """Goniometrie: rechthoekige driehoek sin/cos/tan."""
    # 3-4-5 driehoek
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (8, 15, 17)]
    a, b, c = triples[rng.randrange(len(triples))]
    k = rng.choice((1, 1, 2))
    a, b, c = a * k, b * k, c * k
    fn = rng.choice(("sin", "cos", "tan"))
    if fn == "sin":
        return _item(f"In een rechthoekige driehoek is de "
                     f"overstaande rechthoekszijde {a} en de "
                     f"hypotenusa {c}. Bereken sin(α).",
                     f"{a}/{c}", f"sin α = overstaand/hypotenusa = "
                     f"{a}/{c}.", pattern="sin_cos")
    if fn == "cos":
        return _item(f"In een rechthoekige driehoek is de "
                     f"aanliggende rechthoekszijde {b} en de "
                     f"hypotenusa {c}. Bereken cos(α).",
                     f"{b}/{c}",
                     f"cos α = aanliggend/hypotenusa = {b}/{c}.",
                     pattern="sin_cos")
    return _item(f"In een rechthoekige driehoek zijn de "
                 f"rechthoekszijden {a} en {b}. Bereken tan(α) "
                 f"ten opzichte van de eerste rechthoekszijde.",
                 f"{a}/{b}", f"tan α = overstaand/aanliggend = "
                 f"{a}/{b}.", pattern="sin_cos")


def _p_vector_add(rng, s, edu, lv):
    """Vectoren optellen."""
    x1, y1 = _nz(rng, -9, 9), _nz(rng, -9, 9)
    x2, y2 = _nz(rng, -9, 9), _nz(rng, -9, 9)
    return _item(f"Gegeven de vectoren a = ({x1}, {y1}) en "
                 f"b = ({x2}, {y2}). Bereken a + b.",
                 f"({x1 + x2}, {y1 + y2})",
                 f"({x1}+{x2}, {y1}+{y2}) = ({x1+x2}, {y1+y2}).",
                 pattern="vector_add")


def _p_vector_length(rng, s, edu, lv):
    """Vectorlengte via Pythagoras."""
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13)]
    x, y, r = triples[rng.randrange(len(triples))]
    return _item(f"Bereken de lengte van de vector ({x}, {y}).",
                 str(r), f"√({x}² + {y}²) = √{x*x + y*y} = {r}.",
                 pattern="vector_length")


def _p_similarity(rng, s, edu, lv):
    """Gelijkvormigheid: schaalfactor →Missing side."""
    k = rng.choice((2, 3, 4))
    small = _nz(rng, 3, max(3, s))
    big = small * k
    return _item(f"Twee gelijkvormige driehoeken hebben "
                 f"schaalfactor {k}. Een zijdep van de kleine "
                 f"driehoek is {small} cm. Hoe lang is de "
                 f"overeenkomstige zijdep van de grote driehoek?",
                 f"{big} cm", f"{small} × {k} = {big} cm.",
                 pattern="similarity")


def _p_error_spot(rng, s, edu, lv):
    """Foutanalyse: welke bewering is onjuist."""
    a, b = _nz(rng, 3, 9), _nz(rng, 3, 9)
    wrong = a * (b + 1)
    correct = a * b + a
    return _item(f"Een leerling schrijft: {a} × ({b} + 1) = "
                 f"{wrong} omdat {a} × {b} = {a*b} en dan +1. "
                 f"Welk antwoord is correct en welke stap "
                 f"miste hij?",
                 f"Juist: {a} × ({b} + 1) = {correct} "
                 f"({a} × {b+1} = {a*(b+1)})",
                 f"{a} × ({b} + 1) = {a}×{b} + {a}×1 = "
                 f"{a*b} + {a} = {correct}.",
                 pattern="error_spot")


def _p_graph_read(rng, s, edu, lv):
    """Grafiek aflezen: lineair verband uit tabel."""
    a = _nz(rng, 2, 6)
    b = _nz(rng, -10, 10)
    x = _nz(rng, 1, 5)
    y = a * x + b
    return _item(f"Een lineair verband is gegeven door de tabel:\n"
                 f"x: 0  1  2\ny: {b}  {a+b}  {2*a+b}\n"
                 f"Bepaal de formule y = ax + b en bereken y bij "
                 f"x = {x}.",
                 f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)}; "
                 f"y({x}) = {y}",
                 f"Rico = ({a+b} − {b})/1 = {a}; startgetal {b}. "
                 f"y({x}) = {a}×{x} {'+' if b >= 0 else '−'} "
                 f"{abs(b)} = {y}.",
                 pattern="graph_read")


def _p_root_fn(rng, s, edu, lv):
    """Wortelfunctie: y = √x invullen."""
    x = rng.choice((1, 4, 9, 16, 25))
    r = int(x ** 0.5)
    k = _nz(rng, 1, 5)
    return _item(f"Voor y = √x + {k}: bereken y bij x = {x}.",
                 str(r + k), f"y = √{x} + {k} = {r} + {k} = {r + k}.",
                 pattern="root_fn")


def _p_transformation(rng, s, edu, lv):
    """Transformatie: horizontale verschuiving → vertexvorm."""
    a = _nz(rng, 2, 6)
    b = _nz(rng, -8, 8)
    h = _nz(rng, -6, 6)
    # y = a·x + b verschoven h naar rechts: y = a(x − h) + b
    new_b = b - a * h
    sign = "+" if h <= 0 else "−"
    return _item(f"De grafiek van y = {a}x {'+' if b >= 0 else '−'} "
                 f"{abs(b)} wordt {abs(h)} eenheden naar "
                 f"{'rechts' if h > 0 else 'links'} verschoven. "
                 f"Geef de nieuwe formule in de vorm y = ax + b.",
                 f"y = {a}x {'+' if new_b >= 0 else '−'} "
                 f"{abs(new_b)}",
                 f"y = {a}(x − ({h})) {'+' if b >= 0 else '−'} "
                 f"{abs(b)} = {a}x {'+' if new_b >= 0 else '−'} "
                 f"{abs(new_b)}.",
                 pattern="transformation")


# ════════════════════════════════════════════════════════════════════
# CATALOGUS — onderwerp → subonderwerpen → patronen
# ════════════════════════════════════════════════════════════════════

# ── Patronen 3.0 — combinaties en verbreding (MS14) ─────────────────

def _p_inverse_vat(rng, s, edu, lv):
    """BTW terugrekenen: inclusief → exclusief."""
    net = _nz(rng, 5, max(5, s * 4))
    vat = rng.choice((9, 21))
    gross = round(net * (1 + vat / 100), 2)
    return _item(f"Een prijs inclusief {vat}% BTW is {gross:g} euro. "
                 f"Bereken de prijs exclusief BTW.",
                 f"{net:g}",
                 f"{gross:g} / {1 + vat / 100} = {net:g}.",
                 pattern="inverse_vat")


def _p_borg_pct(rng, s, edu, lv):
    """Combinatie procenten+lineair: borg + percentage."""
    borg = _nz(rng, 20, 80)
    pct = rng.choice((10, 15, 20, 25))
    base = _nz(rng, 100, max(100, s * 40))
    total = borg + base * pct / 100
    return _item(f"Bij DEALERPLUS betaal je {borg} euro borg PLUS "
                 f"{pct}% van de catalogusprijs. De catalogusprijs "
                 f"is {base} euro. Wat betaal je in totaal?",
                 f"{total:g}",
                 f"{borg} + {base} × {pct}/100 = {total:g}.",
                 pattern="borg_pct")


def _p_two_points_line(rng, s, edu, lv):
    """Combinatie coördinaten+lineair: formule door 2 punten."""
    x1, x2 = _nz(rng, -6, 6), _nz(rng, -6, 6)
    while x2 == x1:
        x2 = _nz(rng, -6, 6)
    a = _nz(rng, 2, 6)
    b = _nz(rng, -8, 8)
    y1, y2 = a * x1 + b, a * x2 + b
    return _item(f"De lijn door ({x1}, {y1}) en ({x2}, {y2}): "
                 f"geef de formule y = ax + b.",
                 f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)}",
                 f"Rico = ({y2} − {y1})/({x2} − {x1}) = {a}; "
                 f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)}.",
                 extra={"gen_spec": {"gen": "axes",
                                     "points": [[x1, y1, "A"],
                                                [x2, y2, "B"]],
                                     "segments": [[[x1, y1],
                                                   [x2, y2]]]}},
                 pattern="two_points_line")


def _p_pythagoras_coords(rng, s, edu, lv):
    """Combinatie Pythagoras+coördinaten: afstand tot oorsprong."""
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (8, 15, 17)]
    x, y, r = triples[rng.randrange(len(triples))]
    sx, sy = rng.choice((1, -1)), rng.choice((1, -1))
    return _item(f"Bereken de afstand van het punt ({sx*x}, {sy*y}) "
                 f"tot de oorsprong.", str(r),
                 f"√(({sx*x})² + ({sy*y})²) = √{x*x + y*y} = {r}.",
                 extra={"gen_spec": {"gen": "axes",
                                     "points": [[0, 0, "O"],
                                                [sx * x, sy * y, "P"]],
                                     "segments": [[[0, 0],
                                                   [sx * x, sy * y]]]}},
                 pattern="pythagoras_coords")


def _p_exp_two_years(rng, s, edu, lv):
    """Exponentieel: groeifactor over 2 jaar."""
    p = rng.choice((2, 3, 4, 5))
    f2 = (1 + p / 100) ** 2
    return _item(f"Een hoeveelheid groeit met {p}% per jaar. "
                 f"Met welke factor is de hoeveelheid na 2 jaar "
                 f"toegenomen ten opzichte van nu? (decimal, 4 "
                 f"cijfers)",
                 f"{f2:.4f}".rstrip("0").rstrip("."),
                 f"(1 + {p}/100)² = {f2:.4f}.",
                 pattern="exp_two_years")


def _p_mean_frequency(rng, s, edu, lv):
    """Combinatie frequentie+gemiddelde."""
    vals = [_nz(rng, 1, 6) for _ in range(3)]
    fr = [_nz(rng, 1, 5) for _ in range(3)]
    tot_n = sum(fr)
    mean = Fraction(sum(v * f for v, f in zip(vals, fr)), tot_n)
    tbl = "  ".join(f"{v}×{f}" for v, f in zip(vals, fr))
    return _item(f"De frequentietabel is: {tbl} (waarde×frequentie). "
                 f"Bereken het gemiddelde.",
                 g2._format_num(mean),
                 f"Som = {sum(v*f for v,f in zip(vals,fr))}; "
                 f"n = {tot_n}; gemiddelde = "
                 f"{g2._format_num(mean)}.",
                 pattern="mean_frequency")


def _p_dice_sum7(rng, s, edu, lv):
    """Kansrekening: som 7 met twee dobbelstenen."""
    return _item("Je gooit twee eerlijke dobbelstenen. Bereken de "
                 "kans dat de som EXACT 7 is (als breuk, vereenvoudigd).",
                 "1/6",
                 "Er zijn 6 gunstige uitkomsten (1+6 t/m 6+1) van "
                 "totaal 36: 6/36 = 1/6.",
                 pattern="dice_sum7")


def _p_triangle_angles(rng, s, edu, lv):
    """Meetkunde-redeneren: hoekensom driehoek."""
    a = _nz(rng, 30, 90)
    b = _nz(rng, 30, 90 - a % 30)
    while a + b >= 170:
        a = _nz(rng, 30, 90)
        b = _nz(rng, 30, 90)
    c = 180 - a - b
    return _item(f"In driehoek ABC is ∠A = {a}° en ∠B = {b}°. "
                 f"Bereken ∠C.", f"{c}°",
                 f"∠C = 180° − {a}° − {b}° = {c}°.",
                 pattern="triangle_angles")


def _p_budget_ineq(rng, s, edu, lv):
    """Combinatie lineair+ongelijkheid in context."""
    fixed = _nz(rng, 5, 15)
    per = _nz(rng, 2, 6)
    budget = _nz(rng, 20, max(20, s * 6))
    maxn = (budget - fixed) // per
    if maxn < 1:
        maxn = 1
    return _item(f"Je hebt {budget} euro. Een lidmaatschap kost "
                 f"{fixed} euro plus {per} euro per-les. Wat is het "
                 f"MAXIMUM aantal lessen dat je kunt betalen?",
                 str(int(maxn)),
                 f"{fixed} + {per}x ≤ {budget} => x ≤ "
                 f"{(budget - fixed) / per:.2f} => max {int(maxn)}.",
                 pattern="budget_ineq")


def _p_scale_map(rng, s, edu, lv):
    """Schaal in kaartcontext: cm → km."""
    scale = rng.choice((10000, 25000, 50000, 75000))
    cm = _nz(rng, 2, 9)
    real_m = cm * scale / 100
    real_km = real_m / 1000
    return _item(f"Op een kaart met schaal 1 : {scale} is een "
                 f"route {cm} cm lang. Hoeveel km is dat in "
                 f"werkelijkheid?",
                 f"{real_km:g} km",
                 f"{cm} cm = {cm * scale / 100:g} m = "
                 f"{real_km:g} km.",
                 pattern="scale_map")


# ── Patronen 4.0 — inverse, judgement en VWO (MS15) ─────────────────

def _p_missing_operand(rng, s, edu, lv):
    """Omgekeerd rekenen: ontbrekendeOperand."""
    a = _nz(rng, 2, 9)
    x = _nz(rng, -s, s)
    b = _nz(rng, -s, s)
    c = a * x + b
    return _item(f"Welk getal moet op de stip: {a} × ? {'+' if b >= 0 else '−'} "
                 f"{abs(b)} = {c}?", str(x),
                 f"{a}x = {c - b}; x = {x}.", pattern="missing_operand")


def _p_frac_missing(rng, s, edu, lv):
    """Breuk omgekeerd: ? + a/b = c/d."""
    a, b = _nz(rng, 1, s), _nz(rng, 2, s)
    c, d = _nz(rng, 1, s), _nz(rng, 2, s)
    missing = Fraction(c, d) - Fraction(a, b)
    return _item(f"Welk breukdeel ontbreekt: ? + {a}/{b} = {c}/{d}?",
                 g2._format_num(missing),
                 f"? = {c}/{d} − {a}/{b} = {g2._format_num(missing)}.",
                 pattern="frac_missing")


def _p_unit_speed(rng, s, edu, lv):
    """Eenheden: km/u → m/s (samengestelde grootheid)."""
    kmh = _nz(rng, 18, 144)
    ms = Fraction(kmh * 1000, 3600)
    return _item(f"Reken {kmh} km/u om naar m/s.",
                 g2._format_num(ms),
                 f"{kmh} km/u = {kmh * 1000}/3600 m/s = "
                 f"{g2._format_num(ms)} m/s.", pattern="unit_speed")


def _p_power_root_mix(rng, s, edu, lv):
    """Macht + wortel gecombineerd."""
    base = rng.choice((2, 3))
    n = rng.choice((2, 3))
    root = rng.choice((4, 9, 16, 25, 36, 49))
    r = int(root ** 0.5)
    ans = base ** n + r
    return _item(f"Bereken: {base}^{n} + √{root}", str(ans),
                 f"{base}^{n} = {base**n}; √{root} = {r}; "
                 f"som = {ans}.", pattern="power_root_mix")


def _p_sqrt_equation(rng, s, edu, lv):
    """x² = a → x (positieve wortel)."""
    r = _nz(rng, 2, max(3, s))
    return _item(f"Los op: x² = {r * r} (neem de positieve wortel).",
                 str(r), f"x = √{r*r} = {r}.", pattern="sqrt_equation")


def _p_lin_missing_coeff(rng, s, edu, lv):
    """Omgekeerd algebra: a onbekend, x gegeben."""
    a = _nz(rng, 2, 9)
    x = _nz(rng, -s, s)
    b = _nz(rng, -s, s)
    rhs = a * x + b
    return _item(f"Vul de ontbrekende coefficient in: "
                 f"?x {'+' if b >= 0 else '−'} {abs(b)} = {rhs} "
                 f"geldt bij x = {x}.",
                 str(a),
                 f"ax = {rhs - b}; a = ({rhs - b})/{x} = {a}.",
                 pattern="lin_missing_coeff")


def _p_quad_vertex(rng, s, edu, lv):
    """Kwadratische functie: top/x-snijpunt."""
    a = rng.choice((1, 2))
    x0 = _nz(rng, -4, 4)
    y0 = _nz(rng, -6, 6)
    # y = a(x - x0)² + y0 ; vraag top
    return _item(f"Gegeven y = {a}(x {'−' if x0 < 0 else '+'} "
                 f"{abs(x0)})² {'+' if y0 >= 0 else '−'} {abs(y0)}. "
                 f"Geef de top van de parabool.",
                 f"({x0}, {y0})",
                 f"Top = ({x0}, {y0}).", pattern="quad_vertex")


def _p_zero_crossing(rng, s, edu, lv):
    """Nulpunt van y = ax + b."""
    a = _nz(rng, -6, 6)
    b = _nz(rng, -10, 10)
    # x = -b/a ; kies x en a, afleid b = -a*x
    x = _nz(rng, -5, 5)
    a = _nz(rng, -6, 6)
    b = -a * x
    return _item(f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)} snijdt "
                 f"de x-as. Bereken het snijpunt.",
                 f"({x}, 0)",
                 f"0 = {a}x {'+' if b >= 0 else '−'} {abs(b)} => "
                 f"x = {x}.", pattern="zero_crossing")


def _p_vector_diff(rng, s, edu, lv):
    """Vectorverschil a − b."""
    x1, y1 = _nz(rng, -9, 9), _nz(rng, -9, 9)
    x2, y2 = _nz(rng, -9, 9), _nz(rng, -9, 9)
    return _item(f"Gegeven a = ({x1}, {y1}) en b = ({x2}, {y2}). "
                 f"Bereken a − b.",
                 f"({x1 - x2}, {y1 - y2})",
                 f"({x1}−{x2}, {y1}−{y2}) = ({x1-x2}, {y1-y2}).",
                 pattern="vector_diff")


def _p_vector_dot(rng, s, edu, lv):
    """Inproduct a·b = x1x2 + y1y2 (vwo)."""
    x1, y1 = _nz(rng, -6, 6), _nz(rng, -6, 6)
    x2, y2 = _nz(rng, -6, 6), _nz(rng, -6, 6)
    dot = x1 * x2 + y1 * y2
    return _item(f"Gegeven a = ({x1}, {y1}) en b = ({x2}, {y2}). "
                 f"Bereken het inproduct a·b.", str(dot),
                 f"{x1}×{x2} + {y1}×{y2} = {dot}.",
                 pattern="vector_dot")


def _p_dice_same(rng, s, edu, lv):
    """Kans op gelijke ogen met twee dobbelstenen."""
    return _item("Je gooit twee eerlijke dobbelstenen. Bereken de "
                 "kans dat beide dobbelstenen HETZELFDE aantal ogen "
                 "tonen (als breuk, vereenvoudigd).",
                 "1/6",
                 "6 gunstige paren (1-1 t/m 6-6) van 36: 1/6.",
                 pattern="dice_same")


def _p_mode_table(rng, s, edu, lv):
    """Modus uit frequentietabel."""
    vals = [_nz(rng, 1, 9) for _ in range(4)]
    fr = [_nz(rng, 1, 6) for _ in range(4)]
    mi = fr.index(max(fr))
    tbl = "  ".join(f"{v}:{f}" for v, f in zip(vals, fr))
    return _item(f"Gegeven de frequentietabel (waarde:frequentie): "
                 f"{tbl}. Wat is de modus?",
                 str(vals[mi]),
                 f"Waarde {vals[mi]} komt het vaakst voor ({fr[mi]}×).",
                 pattern="mode_table")


def _p_median_even(rng, s, edu, lv):
    """Mediaan van een even aantal datapunten."""
    a, b = sorted((_nz(rng, 1, 9), _nz(rng, 1, 9)))
    c, d = sorted((_nz(rng, 1, 9), _nz(rng, 1, 9)))
    data = sorted([a, c, b, d])
    med = Fraction(data[1] + data[2], 2)
    return _item(f"Bepaal de mediaan van: {data[0]}, {data[1]}, "
                 f"{data[2]}, {data[3]}.", g2._format_num(med),
                 f"Gesorteerd; mediaan = ({data[1]} + {data[2]})/2 "
                 f"= {g2._format_num(med)}.", pattern="median_even")


def _p_interest_compound(rng, s, edu, lv):
    """Samengestelde rente over 2 jaar."""
    p = rng.choice((2, 3, 4))
    principal = _nz(rng, 100, 500)
    f = (1 + p / 100) ** 2
    total = round(principal * f, 2)
    return _item(f"Je spaart {principal} euro tegen {p}% "
                 f"samengestelde rente per jaar, 2 jaar lang. "
                 f"Wat is het eindbedrag?",
                 f"{total:g}",
                 f"{principal} × (1 + {p}/100)² = {total:g}.",
                 pattern="interest_compound")


def _p_diag_rect(rng, s, edu, lv):
    """Combinatie Pythagoras+rechthoek: diagonaal."""
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (8, 15, 17)]
    a, b, c = triples[rng.randrange(len(triples))]
    return _item(f"Een rechthoek is {a} cm bij {b} cm. Bereken de "
                 f"diagonaal.", f"{c} cm",
                 f"d = √({a}² + {b}²) = √{a*a + b*b} = {c} cm.",
                 pattern="diag_rect")


def _p_true_false(rng, s, edu, lv):
    """Redeneren: bewering beoordelen (waar/onwaar)."""
    a, b = _nz(rng, 2, 9), _nz(rng, 2, 9)
    wrong = a * (b + 1)
    correct = a * b + a
    truth = rng.random() < 0.5
    claim = wrong if truth else correct
    verdict = "Onwaar" if truth else "Waar"
    return _item(f"Beoordeel de bewering: '{a} × ({b} + 1) = {claim}'. "
                 f"Antwoord: Waar of Onwaar?",
                 verdict,
                 f"Juist is {correct}; de bewering zegt {claim} "
                 f"=> {verdict}.", pattern="true_false")


# ── Patronen 5.0 — bibliotheekvoltooiing (MS16) ──────────────────────

def _p_signed_missing(rng, s, edu, lv):
    """Positief/negatief omgekeerd: ontbrekende term in som."""
    a = _nz(rng, -s, s)
    x = _nz(rng, -s, s)
    b = _nz(rng, -s, s)
    total = a + x + b
    return _item(f"Welk getal ontbreekt: {a} + ? + ({b}) = {total}?",
                 str(x), f"? = {total} − {a} − {b} = {x}.",
                 pattern="signed_missing")


def _p_frac_vs_decimal(rng, s, edu, lv):
    """Breuk vergelijken met decimaal."""
    fr = Fraction(_nz(rng, 1, s), _nz(rng, 2, s))
    dec = round(float(fr) + rng.choice((-0.1, 0.1, 0.2)), 2)
    while abs(dec - float(fr)) < 0.01:
        dec = round(float(fr) + rng.choice((-0.2, 0.2)), 2)
    bigger = "breuk" if fr > Fraction(str(dec)) else "decimaal"
    return _item(f"Welke is groter: {g2._format_num(fr)} of {dec}?",
                 bigger,
                 f"{g2._format_num(fr)} ≈ {float(fr):.3f}; "
                 f"decimaal = {dec} => {bigger}.",
                 pattern="frac_vs_decimal")


def _p_mixed_to_improper(rng, s, edu, lv):
    """Gemengd getal → oneigenlijke breuk."""
    w = _nz(rng, 1, 5)
    n, d = _nz(rng, 1, s), _nz(rng, 2, max(2, s))
    improper = w * d + n
    return _item(f"Schrijf {w} {n}/{d} als oneigenlijke breuk.",
                 f"{improper}/{d}",
                 f"{w}×{d} + {n} = {improper}; "
                 f"dus {improper}/{d}.", pattern="mixed_improper")


def _p_decimal_mult(rng, s, edu, lv):
    """Decimale vermenigvuldiging."""
    a = round(rng.uniform(0.5, 9.9), 1)
    b = round(rng.uniform(0.5, 9.9), 1)
    ans = round(a * b, 2)
    return _item(f"Bereken: {a} × {b}", f"{ans:g}",
                 f"{a} × {b} = {ans:g}.", pattern="decimal_mult")


def _p_round_estimate(rng, s, edu, lv):
    """Schatting door afronden op tienden/honderdsten."""
    a = round(rng.uniform(10, 999), 2)
    target = rng.choice(("tiende", "honderdste", "hele"))
    if target == "tiende":
        ans = round(a, 1)
    elif target == "honderdste":
        ans = round(a, 2)
    else:
        ans = round(a)
    return _item(f"Rond {a} af op de {target}.", f"{ans:g}",
                 f"Afgerond = {ans:g}.", pattern="round_estimate")


def _p_ratio_unitprice(rng, s, edu, lv):
    """Verhouding: stukprijs uit totaal."""
    n = _nz(rng, 2, 9)
    price = _nz(rng, 2, 9)
    total = n * price
    return _item(f"{n} paprika's kosten samen {total} euro. "
                 f"Hoeveel kost één paprika?",
                 f"{price} euro", f"{total} ÷ {n} = {price}.",
                 pattern="ratio_unitprice")


def _p_sci_convert(rng, s, edu, lv):
    """Wetenschappelijke notatie → gewoon getal."""
    coeff = rng.choice((1.5, 2.5, 3.2, 4.8, 6.1))
    exp = _nz(rng, 2, 6)
    val = coeff * (10 ** exp)
    return _item(f"Schrijf {coeff}×10^{exp} uit als gewoon getal.",
                 f"{val:g}",
                 f"{coeff}×10^{exp} = {val:g}.",
                 pattern="sci_convert")


def _p_pct_inverse(rng, s, edu, lv):
    """Omgekeerd procent: deel → geheel."""
    pct = rng.choice((10, 20, 25, 40, 50))
    whole = _nz(rng, 10, max(10, s * 10))
    part = whole * pct // 100
    if part == 0 or part == whole:
        return _p_pct_of(rng, s, edu, lv)
    return _item(f"{pct}% van een getal is {part}. Bereken dat "
                 f"getal.", str(whole),
                 f"{part} ÷ {pct}/100 = {whole}.",
                 pattern="pct_inverse")


def _p_discount_compare(rng, s, edu, lv):
    """Twee aanbiedingen vergelijken."""
    price = _nz(rng, 40, 200)
    d1 = rng.choice((10, 20, 25))
    d2 = rng.choice((10, 20, 30))
    while d1 == d2:
        d2 = rng.choice((10, 20, 30))
    v1 = round(price * (1 - d1 / 100), 2)
    v2 = round(price * (1 - d2 / 100), 2)
    best = "A" if v1 < v2 else "B"
    return _item(f"Aanbieding A: {price} met {d1}% korting. "
                 f"Aanbieding B: {price} met {d2}% korting. "
                 f"Welke is goedkoper?",
                 best,
                 f"A = {v1:g}, B = {v2:g} => {best}.",
                 pattern="discount_compare")


def _p_vat_error(rng, s, edu, lv):
    """Foutanalyse BTW: dubbele optel-fout."""
    net = _nz(rng, 20, 100)
    vat = rng.choice((9, 21))
    wrong = net + vat  # fout: % als euro opgeteld
    correct = round(net * (1 + vat / 100), 2)
    return _item(f"Een leerling berekent de brutoprijs van {net} "
                 f"euro met {vat}% BTW als {net} + {vat} = {wrong}. "
                 f"Wat is de JUISTE brutoprijs?",
                 f"{correct:g}",
                 f"{net} × (1 + {vat}/100) = {correct:g}.",
                 pattern="vat_error")


def _p_profit_margin(rng, s, edu, lv):
    """Winstpercentage (marge)."""
    cost = _nz(rng, 20, 100)
    pct = rng.choice((10, 15, 20, 25, 30))
    profit = round(cost * pct / 100, 2)
    price = cost + profit
    return _item(f"Inkoopprijs {cost} euro; verkoop je met "
                 f"{pct}% winstopslag. Wat is de verkoopprijs?",
                 f"{price:g}",
                 f"{cost} × (1 + {pct}/100) = {price:g}.",
                 pattern="profit_margin")


def _p_pct_chain3(rng, s, edu, lv):
    """Drie opeenvolgende procentuele veranderingen."""
    base = _nz(rng, 50, 150)
    pcts = [_nz(rng, 5, 20) for _ in range(3)]
    signs = [rng.choice((1, -1)) for _ in range(3)]
    v = float(base)
    for p, sg in zip(pcts, signs):
        v = v * (1 + sg * p / 100)
    return _item(f"Een waarde van {base} verandert achtereenvolgens "
                 f"met {'+'.join(f'{p}%' if sg > 0 else f'-{p}%' for p, sg in zip(pcts, signs))}. "
                 f"Bereken de eindwaarde (2 decimalen).",
                 f"{v:.2f}",
                 f"{base} → {v:.2f} na drie stappen.",
                 pattern="pct_chain3")


def _p_lin_check(rng, s, edu, lv):
    """Controleer of x=.. een oplossing is."""
    a = _nz(rng, 2, 9)
    b = _nz(rng, -s, s)
    x = _nz(rng, -s, s)
    c = a * x + b
    return _item(f"Controleer of x = {x} een oplossing is van "
                 f"{a}x {'+' if b >= 0 else '−'} {abs(b)} = {c}. "
                 f"Antwoord: Klopt of Klopt niet?",
                 "Klopt",
                 f"Invullen: {a}×{x} {'+' if b >= 0 else '−'} "
                 f"{abs(b)} = {c} => Klopt.", pattern="lin_check")


def _p_double_paren(rng, s, edu, lv):
    """Vergelijking met haakjes aan beide kanten."""
    a, c = _nz(rng, 2, 5), _nz(rng, 2, 5)
    x = _nz(rng, -s, s)
    b1, b2 = _nz(rng, -s, s), _nz(rng, -s, s)
    # a(x+b1) = c(x+b2)  =>  (a-c)x = c*b2 - a*b1
    rhs = c * b2 - a * b1
    if (a - c) == 0 or rhs % (a - c):
        return _p_linear_eq_paren(rng, s, edu, lv)
    return _item(f"Los op: {a}(x {'+' if b1 >= 0 else '−'} "
                 f"{abs(b1)}) = {c}(x {'+' if b2 >= 0 else '−'} "
                 f"{abs(b2)})",
                 f"x = {rhs // (a - c)}",
                 f"{a}x {'+' if a*b1>=0 else '−'} {abs(a*b1)} = "
                 f"{c}x {'+' if c*b2>=0 else '−'} {abs(c*b2)} => "
                 f"x = {rhs // (a - c)}.", pattern="double_paren")


def _p_alg_frac_add(rng, s, edu, lv):
    """Algebraïsche breuken optellen met gelijke noemer."""
    d = _nz(rng, 2, 6)
    a, b = _nz(rng, -s, s), _nz(rng, -s, s)
    num = a + b
    return _item(f"Vereenvoudig de algebraïsche breuk: "
                 f"({a}x)/{d} + ({b}x)/{d} en schrijf als één breuk.",
                 f"({num}x)/{d}",
                 f"Gelijke noemer: ({a}x + {b}x)/{d} = {num}x/{d}.",
                 pattern="alg_frac_add")


def _p_factor_quad(rng, s, edu, lv):
    """Ontbinden — verschil van twee kwadraten: x² − a² = (x−a)(x+a)."""
    a = _nz(rng, 2, max(3, s))
    return _item(f"Ontbind in factoren: x² − {a * a}",
                 f"(x − {a})(x + {a})",
                 f"Verschil van kwadraten: (x−{a})(x+{a}) = "
                 f"x² − {a*a}.", pattern="factor_quad")


# ── Patronen 5.1 — tweede bibliotheekronde (MS16) ────────────────────

def _p_prop_table(rng, s, edu, lv):
    """Evenredig: tabel → k → ontbrekende y."""
    k = _nz(rng, 2, 9)
    x1, x2 = _nz(rng, 1, 5), _nz(rng, 2, max(2, s))
    y2 = k * x2
    return _item(f"y is evenredig met x: y = {k}x. Vul de tabel aan: "
                 f"x = {x1} → y = ? en x = {x2} → y = {y2}.",
                 f"y({x1}) = {k * x1}",
                 f"y = {k} × {x1} = {k * x1}.", pattern="prop_table")


def _p_inverse_table(rng, s, edu, lv):
    """Omgekeerd evenredig: tabel → c = xy."""
    x1, x2 = _nz(rng, 2, 6), _nz(rng, 2, 6)
    y1 = _nz(rng, 2, 6)
    c = x1 * y1
    y2 = c // x2 if c % x2 == 0 else None
    if y2 is None:
        x2 = c // y1 if y1 else 2
        y2 = c // x2
        x2 = c // y2
    return _item(f"x en y zijn omgekeerd evenredig. De tabel: "
                 f"x={x1}→y={y1}, x={x2}→y=?. Bepaal y.",
                 str(y2),
                 f"c = {x1}×{y1} = {c}; y = {c}/{x2} = {y2}.",
                 pattern="inverse_table")


def _p_rico_points(rng, s, edu, lv):
    """Richtingscoëfficiënt uit twee punten (coördinaten×lineair)."""
    x1, x2 = _nz(rng, -6, 6), _nz(rng, -6, 6)
    while x2 == x1:
        x2 = _nz(rng, -6, 6)
    a = _nz(rng, -5, 7)
    b = _nz(rng, -8, 8)
    y1, y2 = a * x1 + b, a * x2 + b
    return _item(f"Bepaal de rico van de lijn door ({x1}, {y1}) "
                 f"en ({x2}, {y2}).",
                 str(a),
                 f"({y2} − {y1})/({x2} − {x1}) = {a}.",
                 pattern="rico_points")


def _p_parallel_slope(rng, s, edu, lv):
    """Redeneren: rico van een evenwichtige lijn."""
    a = _nz(rng, -5, 7)
    b = _nz(rng, -8, 8)
    return _item(f"Gegeven y = {a}x {'+' if b >= 0 else '−'} "
                 f"{abs(b)}. Wat is de rico van een lijn die "
                 f"evenwijdig loopt aan deze grafiek?",
                 str(a),
                 f"Evenwijdige lijnen hebben gelijke rico: {a}.",
                 pattern="parallel_slope")


def _p_quad_eval(rng, s, edu, lv):
    """Kwadratische functie evalueren: y = ax² + c bij x."""
    a, c = _nz(rng, -3, 4), _nz(rng, -10, 10)
    x = _nz(rng, -3, 3)
    y = a * x * x + c
    return _item(f"Voor y = {a}x² {'+' if c >= 0 else '−'} "
                 f"{abs(c)}: bereken y bij x = {x}.",
                 str(y), f"y = {a}×{x}² {'+' if c >= 0 else '−'} "
                 f"{abs(c)} = {y}.", pattern="quad_eval")


def _p_root_inverse(rng, s, edu, lv):
    """Wortelfunctie omgekeerd: √x + k = y → x."""
    x = rng.choice((1, 4, 9, 16, 25))
    r = int(x ** 0.5)
    k = _nz(rng, 1, 5)
    y = r + k
    return _item(f"Los op: √x + {k} = {y}.", str(x),
                 f"√x = {y - k}; x = ({y - k})² = {x}.",
                 pattern="root_inverse")


def _p_trans_vertical(rng, s, edu, lv):
    """Transformatie: verticale verschuiving."""
    a = _nz(rng, 2, 6)
    b = _nz(rng, -8, 8)
    k = _nz(rng, -8, 8)
    new_b = b + k
    return _item(f"De grafiek y = {a}x {'+' if b >= 0 else '−'} "
                 f"{abs(b)} wordt {abs(k)} eenheden naar "
                 f"{'boven' if k > 0 else 'onder'} verschoven. "
                 f"Geef de nieuwe formule y = ax + b.",
                 f"y = {a}x {'+' if new_b >= 0 else '−'} "
                 f"{abs(new_b)}",
                 f"y = {a}x {'+' if b >= 0 else '−'} {abs(b)} "
                 f"{'+' if k >= 0 else '−'} {abs(k)} = "
                 f"{a}x {'+' if new_b >= 0 else '−'} {abs(new_b)}.",
                 pattern="trans_vertical")


def _p_angle_complement(rng, s, edu, lv):
    """Complementaire en overstaande hoeken."""
    a = _nz(rng, 20, 70)
    mode = rng.choice(("complement", "overstaand"))
    if mode == "complement":
        ans = 90 - a
        return _item(f"Een hoek is {a}°. Hoe groot is de "
                     f"complementaire hoek?", f"{ans}°",
                     f"90° − {a}° = {ans}°.", pattern="angle_complement")
    b = _nz(rng, 20, 70)
    ans = 180 - a - b
    return _item(f"Twee overstaande hoeken zijn {a}° en {b}°. "
                 f"Bereken de derde overstaande hoek.", f"{ans}°",
                 f"180° − {a}° − {b}° = {ans}°.",
                 pattern="angle_vertical")


def _p_tri_area(rng, s, edu, lv):
    """Oppervlakte driehoek: ½·b·h."""
    b, h = _nz(rng, 3, 12), _nz(rng, 2, 10)
    area = Fraction(b * h, 2)
    return _item(f"Een driehoek heeft basis {b} cm en hoogte "
                 f"{h} cm. Bereken de oppervlakte.",
                 g2._format_num(area) + " cm²",
                 f"½ × {b} × {h} = {g2._format_num(area)} cm².",
                 pattern="tri_area")


def _p_vol_cylinder(rng, s, edu, lv):
    """Inhoud cilinder: πr²h (π≈3,14)."""
    r, h = _nz(rng, 2, 8), _nz(rng, 3, 15)
    vol = round(3.14 * r * r * h, 1)
    return _item(f"Een cilinder heeft straal {r} cm en hoogte "
                 f"{h} cm (π ≈ 3,14). Bereken de inhoud.",
                 f"{vol:g} cm³",
                 f"V = πr²h = 3,14 × {r}² × {h} = {vol:g} cm³.",
                 pattern="vol_cylinder")


def _p_perim_rect(rng, s, edu, lv):
    """Omtrek rechthoek → ontbrekende zijdep."""
    l = _nz(rng, 4, 15)
    w = _nz(rng, 2, 10)
    per = 2 * (l + w)
    return _item(f"Een rechthoek heeft omtrek {per} cm en breedte "
                 f"{w} cm. Hoe lang is de lengte?",
                 f"{l} cm",
                 f"2(l + {w}) = {per} => l = {l} cm.",
                 pattern="perim_rect")


def _p_area_rect_missing(rng, s, edu, lv):
    """Oppervlakte rechthoek → ontbrekende zijdep."""
    l = _nz(rng, 4, 15)
    w = _nz(rng, 2, 10)
    area = l * w
    return _item(f"Een rechthoek heeft oppervlakte {area} cm² en "
                 f"breedte {w} cm. Hoe lang is de lengte?",
                 f"{l} cm",
                 f"{area} ÷ {w} = {l} cm.", pattern="area_rect_missing")


def _p_simil_area(rng, s, edu, lv):
    """Gelijkvormigheid: oppervlakte schaalt met k²."""
    k = rng.choice((2, 3))
    small_area = _nz(rng, 4, 20)
    big_area = small_area * k * k
    return _item(f"Twee gelijkvormige figuren hebben schaalfactor "
                 f"{k}. De kleine heeft oppervlakte {small_area} "
                 f"cm². Bereken de oppervlakte van de grote.",
                 f"{big_area} cm²",
                 f"Oppervlakte schaalt met {k}² = {k*k}: "
                 f"{small_area} × {k*k} = {big_area} cm².",
                 pattern="simil_area")


def _p_range_compare(rng, s, edu, lv):
    """Spreiding vergelijken: welke dataset is diffuser."""
    a = sorted((_nz(rng, 1, 9) for _ in range(4)))
    b = sorted((_nz(rng, 1, 9) for _ in range(4)))
    ra, rb = a[-1] - a[0], b[-1] - b[0]
    winner = "A" if ra > rb else ("B" if rb > ra else "gelijk")
    return _item(f"Dataset A: {a}. Dataset B: {b}. Welke heeft "
                 f"de grootste spreidingsbreedte?",
                 winner,
                 f"breedte A = {ra}, B = {rb} => {winner}.",
                 pattern="range_compare")


def _p_freq_relative(rng, s, edu, lv):
    """Relatieve frequentie als percentage."""
    n1 = _nz(rng, 5, 20)
    n2 = _nz(rng, 5, 20)
    pct = round(n1 / (n1 + n2) * 100, 1)
    return _item(f"In een klas van {n1 + n2} leerlingen komen er "
                 f"{n1} per fiets. Welk percentage komt per "
                 f"fiets?",
                 f"{pct:g}%",
                 f"{n1}/{n1 + n2} × 100 = {pct:g}%.",
                 pattern="freq_relative")


def _p_data_conclusion(rng, s, edu, lv):
    """Redeneren: dataconclusie beoordelen."""
    m1, m2 = _nz(rng, 4, 9), _nz(rng, 4, 9)
    while m1 == m2:
        m2 = _nz(rng, 4, 9)
    winner = "A" if m1 > m2 else "B"
    return _item(f"Klas A heeft gemiddelde {m1}, klas B gemiddelde "
                 f"{m2}. Welke conclusie is JUSTIFIED?\n"
                 f"A) Klas {'A' if winner == 'A' else 'B'} scoort "
                 f"gemiddeld hoger\nB) Alle leerlingen in klas "
                 f"{'A' if winner == 'A' else 'B'} zijn beter",
                 "A",
                 f"Alleen het gemiddelde is bekend; 'alle "
                 f"leerlingen' is niet aangetoond => A.",
                 pattern="data_conclusion")


def _p_prob_to_fraction(rng, s, edu, lv):
    """Kans-percent → breuk."""
    pairs = [(25, "1/4"), (50, "1/2"), (75, "3/4"), (20, "1/5"),
             (40, "2/5"), (60, "3/5"), (80, "4/5")]
    pct, frac = pairs[rng.randrange(len(pairs))]
    return _item(f"Schrijf de kans van {pct}% als een "
                 f"vereenvoudigde breuk.", frac,
                 f"{pct}% = {pct}/100 = {frac}.",
                 pattern="prob_to_fraction")


def _p_prob_with_replacement(rng, s, edu, lv):
    """Kansboom met teruggave: twee keer same."""
    R, B = _nz(rng, 2, 5), _nz(rng, 2, 5)
    tot = R + B
    p = Fraction(R, tot) * Fraction(R, tot)
    return _item(f"Een zak heeft {R} rode en {B} blauwe ballen. "
                 f"Je trekt er twee met TERUGLEGGEN. Bereken de "
                 f"kans op twee keer rood (als breuk).",
                 g2._format_num(p),
                 f"{R}/{tot} × {R}/{tot} = "
                 f"{g2._format_num(p)}.", pattern="prob_replacement")


def _p_exp_find_percent(rng, s, edu, lv):
    """Omgekeerd exponentieel: factor → percentage."""
    p = rng.choice((3, 4, 5, 8))
    f = 1 + p / 100
    return _item(f"Een hoeveelheid is na 1 jaar {f}× zo groot. "
                 f"Met welk percentage per jaar groeit hij?",
                 f"{p}%",
                 f"Groeifactor = 1 + p/100 = {f} => p = {p}%.",
                 pattern="exp_find_percent")


def _p_exp_decay_factor(rng, s, edu, lv):
    """Exponentiële afname → groeifactor."""
    p = rng.choice((5, 10, 15, 20, 25))
    return _item(f"Een auto verliest {p}% van zijn waarde per "
                 f"jaar. Met welke factor vermenigvuldig je de "
                 f"waarde na 1 jaar? (decimal)",
                 f"{1 - p / 100:g}",
                 f"Factor = 1 − {p}/100 = {1 - p/100:g}.",
                 pattern="exp_decay_factor")


def _p_appreciation(rng, s, edu, lv):
    """Lineaire waardestijging (appreciatie)."""
    start = _nz(rng, 1000, 5000)
    yearly = _nz(rng, 50, 300)
    years = _nz(rng, 2, 6)
    val = start + yearly * years
    return _item(f"Een kunstwerk kost {start} euro en stijgt "
                 f"lineair met {yearly} euro per jaar. Wat is de "
                 f"waarde na {years} jaar?",
                 f"{val} euro",
                 f"{start} + {yearly}×{years} = {val} euro.",
                 pattern="appreciation")


def _p_trig_side(rng, s, edu, lv):
    """Trigonometrie: ontbrekende rechthoekszijde via ratio."""
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (8, 15, 17)]
    a, b, c = triples[rng.randrange(len(triples))]
    k = rng.choice((1, 1, 2))
    a, b, c = a * k, b * k, c * k
    fn = rng.choice(("sin", "cos"))
    if fn == "sin":
        # sin = a/c ; gegee hyp c, sin-ratio a/c -> overstaande a
        return _item(f"In een rechthoekige driehoek is sin(α) = "
                     f"{a}/{c} en de hypotenusa is {c} cm. "
                     f"Bereken de overstaande rechthoekszijde.",
                     f"{a} cm",
                     f"sin α = overstaand/hyp = {a}/{c} => "
                     f"overstaand = {a} cm.", pattern="trig_side")
    return _item(f"In een rechthoekige driehoek is cos(α) = "
                 f"{b}/{c} en de hypotenusa is {c} cm. "
                 f"Bereken de aanliggende rechthoekszijde.",
                 f"{b} cm",
                 f"cos α = aanliggend/hyp = {b}/{c} => "
                 f"aanliggend = {b} cm.", pattern="trig_side")


def _p_pct_part_of(rng, s, edu, lv):
    """Deel→percentage: 'X is welk % van Y'."""
    pct = rng.choice((10, 20, 25, 40, 50, 60, 75))
    whole = _nz(rng, 10, max(10, s * 8))
    part = whole * pct // 100
    if part == 0 or part == whole:
        return _p_pct_whole(rng, s, edu, lv)
    return _item(f"{part} is welk percentage van {whole}?",
                 f"{pct}%",
                 f"{part}/{whole} × 100 = {pct}%.",
                 pattern="pct_part_of")


def _p_pct_change_abs(rng, s, edu, lv):
    """Absolute percentuele verandering (niet-relatief)."""
    old = _nz(rng, 20, max(20, s * 10))
    pct = _nz(rng, 5, 40)
    new = round(old * (1 + pct / 100), 2)
    return _item(f"Een waarde stijgt van {old} naar {new}. "
                 f"Bereken de procentuele toename t.o.v. de "
                 f"oorspronkelijke waarde.",
                 f"{pct}%",
                 f"Toename = {new - old}; "
                 f"{new - old}/{old} × 100 = {pct}%.",
                 pattern="pct_change_abs")


def _p_ev_fair(rng, s, edu, lv):
    """Verwachtingswaarde: is het spel rechtvaardig?"""
    prize = _nz(rng, 10, 60)
    cost = _nz(rng, 5, 30)
    p = Fraction(1, rng.choice((4, 5, 6)))
    ev = p * prize - (1 - p) * cost
    verdict = "Rechtvaardig" if ev >= 0 else "Niet rechtvaardig"
    return _item(f"Een spel kost {cost} euro. Je wint {prize} euro "
                 f"met kans {g2._format_num(p)} (anders niets). "
                 f"Is het spel op de lange termijn rechtvaardig?",
                 verdict,
                 f"EV = {g2._format_num(p)}×{prize} − "
                 f"{g2._format_num(1 - p)}×{cost} = "
                 f"{g2._format_num(ev)} => {verdict}.",
                 pattern="ev_fair")


def _p_ev_two_outcomes(rng, s, edu, lv):
    """Verwachtingswaarde met twee niet-nul uitkomsten."""
    w1, w2 = _nz(rng, 5, 30), _nz(rng, 2, 15)
    cost = _nz(rng, 5, 20)
    p = Fraction(1, rng.choice((3, 4, 6)))
    ev = p * w1 + (1 - p) * (-w2) - cost * 0  # w2 = verlies
    ev = p * w1 - (1 - p) * w2
    return _item(f"Een weddenschap: je wint {w1} met kans "
                 f"{g2._format_num(p)} of verliest {w2} (kans "
                 f"{g2._format_num(1 - p)}). Bereken de "
                 f"verwachtingswaarde.",
                 g2._format_num(ev),
                 f"{g2._format_num(p)}×{w1} − "
                 f"{g2._format_num(1 - p)}×{w2} = "
                 f"{g2._format_num(ev)}.", pattern="ev_two")


# ── MS17: onderbouw-curriculum ─────────────────────────────────────

def _p_smart_mult(rng, s, edu, lv):
    """Handig vermenigvuldigen via 25-truc of splitsen."""
    if rng.random() < 0.5:
        k = _num(rng, 3, max(4, (s // 3) + 3))
        b, ans = 4 * k, 100 * k
        return _item(f"Bereken: 25 × {b}", str(ans),
                     f"25 × {b} = 100 × {k} = {ans}.",
                     [f"25 × {b} = 100 × {k}", f"100 × {k} = {ans}"],
                     pattern="smart_mult")
    a, b = _num(rng, 11, 19), _num(rng, 15, 19)
    t = a - 10
    return _item(f"Bereken: {a} × {b}", str(a * b),
                 f"Splitsen: {a} × {b} = 10 × {b} + {t} × {b} "
                 f"= {10 * b} + {t * b} = {a * b}.",
                 [f"10 × {b} = {10 * b}", f"{t} × {b} = {t * b}",
                  f"{10 * b} + {t * b} = {a * b}"],
                 pattern="smart_mult")


def _p_decimal_to_frac(rng, s, edu, lv):
    """Decimaal getal naar breuk in laagste termen."""
    q = rng.choice((2, 4, 5, 8, 10, 16, 20, 25, 40, 50))
    p = _nz(rng, 1, q - 1)
    from math import gcd
    g = gcd(p, q)
    pn, qn = p // g, q // g
    v = p / q
    ds = f"{v:.6f}".rstrip("0").rstrip(".")
    return _item(f"Schrijf {ds} als breuk in laagste termen",
                 f"{pn}/{qn}",
                 f"{ds} = {p}/{q} = {pn}/{qn} (gedeeld door {g}).",
                 [f"{ds} = {p}/{q}", f"{p}/{q} = {pn}/{qn}"],
                 accepted=[f"{pn} / {qn}", str(round(v, 6))],
                 pattern="decimal_to_frac")


def _p_place_scale(rng, s, edu, lv):
    """Plaatswaarde: 10× of 100× kleiner/groter."""
    if rng.random() < 0.5:
        v = _num(rng, 2, 90) * 10
        return _item(f"Welk getal is 10× kleiner dan {v}?",
                     str(v // 10),
                     f"{v} ÷ 10 = {v // 10} (één rang naar links).",
                     [f"{v} ÷ 10 = {v // 10}"],
                     pattern="place_scale")
    n = _num(rng, 1, 9)
    return _item(f"Welk getal is 100× groter dan 0,0{n}?",
                 str(n),
                 f"0,0{n} × 100 = {n} (twee rangen naar links).",
                 [f"0,0{n} × 100 = {n}"],
                 pattern="place_scale")


def _p_speed_calc(rng, s, edu, lv):
    """Snelheid = afstand ÷ tijd."""
    v, t = _nz(rng, 40, 110), _num(rng, 2, 6)
    d = v * t
    return _item(f"Een auto legt {d} km af in {t} uur. "
                 f"Met welke snelheid reed hij (in km/u)?",
                 str(v),
                 f"v = s ÷ t = {d} ÷ {t} = {v} km/u.",
                 [f"s = {d} km, t = {t} u", f"v = {d} ÷ {t} = {v}"],
                 unit="km/u", pattern="speed_calc")


def _p_time_calc(rng, s, edu, lv):
    """Tijd = afstand ÷ snelheid."""
    v, t = _nz(rng, 40, 100), _num(rng, 1, 5)
    d = v * t
    return _item(f"Een trein legt {d} km af met een constante "
                 f"snelheid van {v} km/u. Hoeveel uur is de trein onderweg?",
                 str(t),
                 f"t = s ÷ v = {d} ÷ {v} = {t} uur.",
                 [f"s = {d} km, v = {v} km/u", f"t = {d} ÷ {v} = {t}"],
                 unit="u", pattern="time_calc")


def _p_dist_calc(rng, s, edu, lv):
    """Afstand = snelheid × tijd."""
    v, t = _nz(rng, 30, 100), _num(rng, 1, 5)
    d = v * t
    return _item(f"Een fietser rijdt {t} uur met een constante "
                 f"snelheid van {v} km/u. Hoeveel kilometer legt hij af?",
                 str(d),
                 f"s = v × t = {v} × {t} = {d} km.",
                 [f"v = {v} km/u, t = {t} u", f"s = {v} × {t} = {d}"],
                 unit="km", pattern="dist_calc")


def _p_mirror_point(rng, s, edu, lv):
    """Spiegel een punt in een as of lijn (exacte coördinaten)."""
    x, y = _nz(rng, -6, 6), _nz(rng, -6, 6)
    kind = rng.choice(("x-as", "y-as", "lijn x=c", "lijn y=c"))
    if kind == "x-as":
        nx, ny, gk, gp = x, -y, "mirror_x", {}
        beschrijving = "de x-as"
    elif kind == "y-as":
        nx, ny, gk, gp = -x, y, "mirror_y", {}
        beschrijving = "de y-as"
    elif kind == "lijn x=c":
        c = _nz(rng, -4, 4)
        while x == c:  # punt mag niet op de spiegelas liggen
            c = _nz(rng, -4, 4)
        nx, ny = 2 * c - x, y
        gk, gp = "mirror_v", {"c": c}
        beschrijving = f"de lijn x = {c}"
    else:
        c = _nz(rng, -4, 4)
        while y == c:
            c = _nz(rng, -4, 4)
        nx, ny = x, 2 * c - y
        gk, gp = "mirror_h", {"c": c}
        beschrijving = f"de lijn y = {c}"
    return _item(f"Spiegel het punt ({x}; {y}) in {beschrijving}. "
                 f"Geef de coördinaten van het beeldpunt.",
                 f"({nx}; {ny})",
                 f"Spiegelen in {beschrijving}: "
                 f"({x}; {y}) → ({nx}; {ny}).",
                 extra={"gen_spec": {"gen": "transform", "kind": gk,
                                     "points": [[x, y]],
                                     "params": gp,
                                     "title": "Spiegeling"}},
                 pattern="mirror_point",
                 accepted=[f"({nx}, {ny})", f"({nx},{ny})"])


def _p_mirror_triangle(rng, s, edu, lv):
    """Spiegel een driehoek in de x-as of y-as."""
    kind = rng.choice(("x-as", "y-as"))
    # driehoek met 3 verschillende hoekpunten
    x1, y1 = _nz(rng, -5, 5), _nz(rng, -5, 5)
    x2, y2 = _nz(rng, -5, 5), _nz(rng, -5, 5)
    x3, y3 = _nz(rng, -5, 5), _nz(rng, -5, 5)
    # ensure niet collineair
    while abs((x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)) == 0:
        x3, y3 = _nz(rng, -5, 5), _nz(rng, -5, 5)
    pts = [[x1, y1], [x2, y2], [x3, y3]]
    if kind == "x-as":
        img = [[x, -y] for x, y in pts]
        gk, gp = "mirror_x", {}
        beschrijving = "de x-as"
    else:
        img = [[-x, y] for x, y in pts]
        gk, gp = "mirror_y", {}
        beschrijving = "de y-as"
    return _item(f"Spiegel de driehoek met hoekpunten "
                 f"({x1}; {y1}), ({x2}; {y2}), ({x3}; {y3}) "
                 f"in {beschrijving}. Geef de coördinaten van de "
                 f"hoekpunten van het beeld.",
                 f"({img[0][0]}; {img[0][1]}), ({img[1][0]}; {img[1][1]}), "
                 f"({img[2][0]}; {img[2][1]})",
                 f"Spiegelen in {beschrijving}: alle y-coördinaten "
                 f"tekenveranderen ({kind}).",
                 extra={"gen_spec": {"gen": "transform", "kind": gk,
                                     "points": pts, "params": gp,
                                     "title": "Spiegeling driehoek"}},
                 pattern="mirror_triangle",
                 accepted=[])


def _p_rotate_point(rng, s, edu, lv):
    """Roteer een punt 90/180/270° tegen de klok in rond O."""
    x, y = _nz(rng, -6, 6), _nz(rng, -6, 6)
    deg = rng.choice((90, 180, 270))
    if deg == 90:
        nx, ny = -y, x
    elif deg == 180:
        nx, ny = -x, -y
    else:
        nx, ny = y, -x
    return _item(f"Roteer het punt ({x}; {y}) over {deg}° tegen de "
                 f"klok in rond de oorsprong. "
                 f"Geef de coördinaten van het beeldpunt.",
                 f"({nx}; {ny})",
                 f"Rotatie {deg}° ccw: ({x}; {y}) → ({nx}; {ny}).",
                 extra={"gen_spec": {"gen": "transform", "kind": "rotate",
                                     "points": [[x, y]],
                                     "params": {"deg": deg, "cx": 0,
                                                "cy": 0},
                                     "title": f"Rotatie {deg}°"}},
                 pattern="rotate_point",
                 accepted=[f"({nx}, {ny})", f"({nx},{ny})"])


def _p_rotate_rectangle(rng, s, edu, lv):
    """Roteer een rechthoek 90° rond de oorsprong."""
    # rechthoek met 4 hoekpunten (assen-parallel)
    w, h = _nz(rng, 2, 5), _nz(rng, 2, 5)
    x0, y0 = _nz(rng, -4, 4), _nz(rng, -4, 4)
    pts = [[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h]]
    img = [[-y, x] for x, y in pts]
    return _item(f"Roteer de rechthoek met hoekpunten "
                 f"({pts[0][0]}; {pts[0][1]}), ({pts[1][0]}; {pts[1][1]}), "
                 f"({pts[2][0]}; {pts[2][1]}), ({pts[3][0]}; {pts[3][1]}) "
                 f"over 90° tegen de klok in rond de oorsprong. "
                 f"Geef de coördinaten van de hoekpunten van het beeld.",
                 f"({img[0][0]}; {img[0][1]}), ({img[1][0]}; {img[1][1]}), "
                 f"({img[2][0]}; {img[2][1]}), ({img[3][0]}; {img[3][1]})",
                 f"Rotatie 90° ccw: (x; y) → (−y; x).",
                 extra={"gen_spec": {"gen": "transform", "kind": "rotate",
                                     "points": pts,
                                     "params": {"deg": 90, "cx": 0, "cy": 0},
                                     "title": "Rotatie rechthoek"}},
                 pattern="rotate_rectangle",
                 accepted=[])


def _p_translate_polygon(rng, s, edu, lv):
    """Verschuif een eenvoudige polygoon (driehoek of vierhoek)."""
    is_tri = rng.choice((True, False))
    if is_tri:
        pts = [[_nz(rng, -5, 5), _nz(rng, -5, 5)] for _ in range(3)]
        shape = "driehoek"
    else:
        pts = [[_nz(rng, -5, 5), _nz(rng, -5, 5)] for _ in range(4)]
        shape = "vierhoek"
    dx, dy = _nz(rng, -4, 4), _nz(rng, -4, 4)
    while dx == 0 and dy == 0:
        dx, dy = _nz(rng, -4, 4), _nz(rng, -4, 4)
    img = [[x + dx, y + dy] for x, y in pts]
    ptxt = ", ".join(f"({x}; {y})" for x, y in pts)
    return _item(f"Verschuif de {shape} met hoekpunten {ptxt} "
                 f"met vector ({dx}; {dy}). "
                 f"Geef de coördinaten van de hoekpunten van het beeld.",
                 ", ".join(f"({x}; {y})" for x, y in img),
                 f"Translatie: (x; y) → (x + {dx}; y + {dy}).",
                 extra={"gen_spec": {"gen": "transform", "kind": "translate",
                                     "points": pts,
                                     "params": {"dx": dx, "dy": dy},
                                     "title": f"Translatie {shape}"}},
                 pattern="translate_polygon",
                 accepted=[])


def _p_net_cube_mc(rng, s, edu, lv):
    """Visuele meerkeuze: welke uitslag is een geldige kubusuitslag?"""
    # exact 1 geldig + 3 ongeldig, dan deterministisch schudden
    valid = rng.choice([(i, False) for i in range(3)])
    invalids = [(i, True) for i in rng.sample(range(3), 3)]
    opts = [valid] + invalids
    rng.shuffle(opts)
    letters = "ABCD"
    correct_idx = next(i for i, (_n, inv) in enumerate(opts)
                       if not inv)
    lines = ["Welke uitslag is een geldige kubusuitslag?"]
    vopts = []
    for letter, (n, inv) in zip(letters, opts):
        lines.append(f"{letter}) …")
        vopts.append({"gen": "cube_net", "variant": n,
                      "invalid": inv})
    correct = letters[correct_idx]
    return _item("\n".join(lines), correct,
                 "De correcte uitslag is een rand-aaneengesloten "
                 "net van zes gelijke vierkanten dat sluit tot een "
                 f"kubus (optie {correct}).",
                 extra={"gen_spec": None,
                        "visual_options": vopts},
                 pattern="net_cube_mc", accepted=[correct.lower()])


def _p_mirror_axes(rng, s, edu, lv):
    """Aantal spiegelassen van een hoofdletter of cijfer."""
    opts = [("A", 1), ("H", 2), ("I", 2), ("O", 2), ("T", 1),
            ("U", 1), ("V", 1), ("W", 1), ("X", 2), ("Y", 1),
            ("Z", 0), ("F", 0), ("S", 0), ("0", 2), ("1", 1),
            ("2", 0), ("8", 2), ("B", 1), ("C", 1), ("D", 1)]
    ch, ans = rng.choice(opts)
    return _item(f"Hoeveel spiegelassen heeft de letter {ch}?",
                 str(ans),
                 f"De letter {ch} heeft {ans} spiegelas"
                 f"{'sen' if ans != 1 else ''}.",
                 pattern="mirror_axes",
                 accepted=[f"{ans} spiegelas{'sen' if ans != 1 else ''}"])


def _p_rotation_deg(rng, s, edu, lv):
    """Rotatiehoek van de lange wijzer van een klok."""
    pairs = [(12, 3, 90), (3, 6, 90), (6, 9, 90), (9, 12, 90),
             (12, 9, 90), (3, 12, 90), (6, 3, 90), (9, 6, 90),
             (3, 9, 180), (12, 6, 180), (4, 10, 180), (1, 7, 180),
             (2, 8, 180), (5, 11, 180)]
    a, b, ans = rng.choice(pairs)
    return _item(f"De lange wijzer van een klok wijst eerst op {a} "
                 f"en later op {b}. Over hoeveel graden is hij gedraaid?",
                 str(ans),
                 f"Elke uurstap is 30°. Van {a} naar {b} is "
                 f"{abs(ans) // 30} uurstap(pen) → {ans}°.",
                 [f"1 uur = 30°", f"{abs(ans) // 30} × 30° = {ans}°"],
                 unit="°",
                 extra={"gen_spec": {"gen": "clock", "hour": b,
                                     "minute": 0}},
                 pattern="rotation_deg")


def _p_translate_point(rng, s, edu, lv):
    """Verschuiving van een punt in het assenstelsel."""
    a, b = _num(rng, -6, 6), _num(rng, -6, 6)
    dx, dy = _nz(rng, -4, 4), _nz(rng, -4, 4)
    nx, ny = a + dx, b + dy
    h = "rechts" if dx > 0 else "links"
    v = "omhoog" if dy > 0 else "omlaag"
    return _item(f"Het punt ({a}; {b}) wordt {abs(dx)} eenheid(en) {h} "
                 f"en {abs(dy)} eenheid(en) {v} verschoven. "
                 f"Wat zijn de nieuwe coördinaten?",
                 f"({nx}; {ny})",
                 f"({a} {'+' if dx > 0 else '−'} {abs(dx)}; "
                 f"{b} {'+' if dy > 0 else '−'} {abs(dy)}) = "
                 f"({nx}; {ny}).",
                 extra={"gen_spec": {"gen": "transform", "kind": "translate",
                                     "points": [[a, b]],
                                     "params": {"dx": dx, "dy": dy},
                                     "title": "Translatie"}},
                 pattern="translate_point",
                 accepted=[f"({nx},{ny})", f"({nx};{ny})"])


def _p_cube_elements(rng, s, edu, lv):
    """Elementen van een kubus: ribben, hoekpunten of vlakken."""
    what = rng.choice(("ribben", "hoekpunten", "vlakken"))
    ans = {"ribben": 12, "hoekpunten": 8, "vlakken": 6}[what]
    return _item(f"Hoeveel {what} heeft een kubus?",
                 str(ans),
                 f"Een kubus heeft 12 ribben, 8 hoekpunten en 6 vlakken.",
                 figure="cuboid",
                 pattern="cube_elements",
                 accepted=[f"{ans} {what}"])


def _p_net_cube(rng, s, edu, lv):
    """Herken het ruimtelijk figuur van een kubusuitslag (visueel)."""
    variant = rng.randrange(3)
    return _item(
        "De figuur toont een uitslag van zes gelijke vierkanten. "
        "Welk ruimtelijk figuur ontstaat als je deze uitslag "
        "dichtvouwt?",
        "een kubus",
        "Alle zes vlakken zijn gelijke vierkanten die in een "
        "rand-aaneengesloten net liggen — dat vouwt tot een kubus.",
        extra={"gen_spec": {"gen": "cube_net", "variant": variant}},
        pattern="net_cube",
        accepted=["kubus", "de kubus", "een kubus."])


def _p_cuboid_surface(rng, s, edu, lv):
    """Oppervlakte van een rechthoekige balk."""
    l, w, h = _num(rng, 2, 9), _num(rng, 2, 9), _num(rng, 2, 9)
    ans = 2 * (l * w + l * h + w * h)
    return _item(f"Een balk is {l} dm lang, {w} dm breed en {h} dm "
                 f"hoog. Wat is de totale oppervlakte (in dm²)?",
                 str(ans),
                 f"O = 2(l·w + l·h + w·h) = 2({l*w} + {l*h} + {w*h}) "
                 f"= 2 × {ans // 2} = {ans} dm².",
                 [f"{l*w} + {l*h} + {w*h} = {ans // 2}",
                  f"2 × {ans // 2} = {ans}"],
                 unit="dm²", figure="cuboid",
                 extra={"gen_spec": {"gen": "cuboid", "length": l,
                                     "width": w, "height": h,
                                     "unit": "dm"}},
                 pattern="cuboid_surface")


def _p_pie_to_count(rng, s, edu, lv):
    """Cirkeldiagram: percentage omrekenen naar een aantal."""
    total = _num(rng, 2, 5) * 100
    pct = rng.choice((10, 15, 20, 25, 30, 40, 50, 60, 75))
    n = total * pct // 100
    return _item(f"In een cirkeldiagram over {total} ondervraagden "
                 f"is {pct}% een categorie. Hoeveel ondervraagden "
                 f"behoren tot die categorie?",
                 str(n),
                 f"{pct}% van {total} = {pct}/100 × {total} = {n}.",
                 [f"{pct}% = {pct}/100", f"{pct}/100 × {total} = {n}"],
                 pattern="pie_to_count")


def _p_pie_diff_count(rng, s, edu, lv):
    """Verschil tussen twee cirkeldiagram-categorieën in aantal."""
    total = _num(rng, 2, 4) * 100
    a = rng.choice((10, 15, 20, 25, 30))
    b = a + rng.choice((10, 15, 20, 25))
    diff = total * (b - a) // 100
    return _item(f"Categorie A is {a}% en categorie B is {b}% van "
                 f"{total} ondervraagden. Hoeveel ondervraagden meer "
                 f"behoren tot B dan tot A?",
                 str(diff),
                 f"Verschil is {b - a}%-punt = {b - a}/100 × {total} "
                 f"= {diff}.",
                 pattern="pie_diff_count")


def _p_pie_fraction(rng, s, edu, lv):
    """Percentage als deel van een cirkeldiagram uitdrukken."""
    pct, frac = rng.choice(((25, "1/4"), (50, "1/2"), (20, "1/5"),
                            (10, "1/10"), (75, "3/4"), (60, "3/5")))
    return _item(f"Welk deel van een cirkeldiagram is {pct}%?",
                 frac,
                 f"{pct}% = {pct}/100 = {frac}.",
                 [f"{pct}% = {pct}/100", f"{pct}/100 = {frac}"],
                 accepted=[f"{frac} deel", frac.replace("/", " van ")],
                 pattern="pie_fraction")


def _p_number_pattern(rng, s, edu, lv):
    """Volgende getal in een rekenkundig of meetkundig patroon."""
    if rng.random() < 0.65:
        start, diff = _num(rng, 1, 20), _nz(rng, 1, 9)
        seq = [start + i * diff for i in range(4)]
        ans = seq[-1] + diff
        expl = (f"Verschil is steeds {diff}: "
                f"{seq[-2]} + {diff} = {ans}.")
    else:
        start, ratio = _num(rng, 1, 5), rng.choice((2, 3))
        seq = [start * ratio ** i for i in range(4)]
        ans = seq[-1] * ratio
        expl = (f"Telkens vermenigvuldigen met {ratio}: "
                f"{seq[-1]} × {ratio} = {ans}.")
    return _item("Welk getal komt hierna: " + ", ".join(map(str, seq))
                 + ", ?",
                 str(ans), expl,
                 [f"Reeks: {', '.join(map(str, seq))}", expl],
                 pattern="number_pattern")


def _p_estimate_check(rng, s, edu, lv):
    """Een schatting op juistheid beoordelen."""
    a, b = _num(rng, 8, 15), _num(rng, 8, 15)
    true = a * b
    if rng.random() < 0.5:
        claimed = int(round(true, -1))
        ok = abs(claimed - true) <= 10
        ans = "Ja" if ok else "Nee"
        expl = (f"{a} × {b} = {true}; de schatting {claimed} ligt "
                f"binnen ±10 → schatting is {'redelijk' if ok else 'niet redelijk'}.")
    else:
        claimed = int(round(true, -2)) or int(round(true, -1)) + 100
        ans = "Nee"
        expl = (f"{a} × {b} = {true}; de schatting {claimed} wijkt "
                f"te ver af → geen goede schatting.")
    return _item(f"Iemand schat {a} × {b} ≈ {claimed}. "
                 f"Is dit een redelijke schatting? (ja/nee)",
                 ans, expl,
                 accepted=[ans.lower()], pattern="estimate_check")


PATTERNS = {
    # Getallen en rekenvaardigheden
    "chain_ops": _p_chain_ops, "chain_ops_paren": _p_rekenvolgorde_paren,
    "signed": _p_signed,
    "fraction_add": _p_fraction_add, "fraction_mul": _p_fraction_mul,
    "fraction_div": _p_fraction_div,
    "fraction_compare": _p_fraction_compare, "mixed": _p_mixed,
    "decimal": _p_decimal, "rounding": _p_rounding,
    "unit": _p_unit_convert, "sci": _p_scientific,
    "power": _p_power, "divisibility": _p_divisibility, "ggd": _p_ggd,
    "ratio_table": _p_ratio_table, "smart_mult": _p_smart_mult,
    "decimal_to_frac": _p_decimal_to_frac, "place_scale": _p_place_scale,
    "speed_calc": _p_speed_calc, "time_calc": _p_time_calc,
    "dist_calc": _p_dist_calc,
    # Procenten
    "pct_of": _p_pct_of, "pct_whole": _p_pct_whole,
    "pct_change": _p_pct_change, "discount": _p_discount,
    "vat": _p_vat, "profit": _p_profit,
    "compound_pct": _p_compound_pct, "compound_pct2": _p_pct_increase_chain,
    # Algebra
    "linear_eq": _p_linear_eq, "linear_eq_paren": _p_linear_eq_paren,
    "linear_eq_both": _p_linear_eq_both, "linear_eq_frac": _p_linear_eq_frac,
    "linear_eq_simplify": _p_linear_eq_simplify,
    "linear_eq_context": _p_linear_eq_context,
    "inequality": _p_inequality, "ineq_frac": _p_ineq_frac,
    "system": _p_system, "system_subst": _p_system_subst,
    "expand": _p_expand, "expand_context": _p_expand_context,
    "factor": _p_factor, "quad_eq": _p_quad_eq, "quad_general": _p_quad_general,
    "algebraic_fraction": _p_algebraic_fraction,
    "substitution": _p_substitution, "formula_eval": _p_formula_eval,
    "inverse_vat": _p_inverse_vat, "borg_pct": _p_borg_pct,
    "two_points_line": _p_two_points_line,
    "pythagoras_coords": _p_pythagoras_coords,
    "exp_two_years": _p_exp_two_years, "mean_frequency": _p_mean_frequency,
    "dice_sum7": _p_dice_sum7, "triangle_angles": _p_triangle_angles,
    "budget_ineq": _p_budget_ineq, "scale_map": _p_scale_map,
    "missing_operand": _p_missing_operand, "frac_missing": _p_frac_missing,
    "unit_speed": _p_unit_speed, "power_root_mix": _p_power_root_mix,
    "sqrt_equation": _p_sqrt_equation,
    "lin_missing_coeff": _p_lin_missing_coeff,
    "quad_vertex": _p_quad_vertex, "zero_crossing": _p_zero_crossing,
    "vector_diff": _p_vector_diff, "vector_dot": _p_vector_dot,
    "dice_same": _p_dice_same, "mode_table": _p_mode_table,
    "median_even": _p_median_even,
    "interest_compound": _p_interest_compound,
    "diag_rect": _p_diag_rect, "true_false": _p_true_false,
    "signed_missing": _p_signed_missing,
    "frac_vs_decimal": _p_frac_vs_decimal,
    "mixed_improper": _p_mixed_to_improper,
    "decimal_mult": _p_decimal_mult,
    "round_estimate": _p_round_estimate,
    "ratio_unitprice": _p_ratio_unitprice,
    "sci_convert": _p_sci_convert, "pct_inverse": _p_pct_inverse,
    "discount_compare": _p_discount_compare,
    "vat_error": _p_vat_error, "profit_margin": _p_profit_margin,
    "pct_chain3": _p_pct_chain3, "lin_check": _p_lin_check,
    "double_paren": _p_double_paren, "alg_frac_add": _p_alg_frac_add,
    "factor_quad": _p_factor_quad, "prop_table": _p_prop_table,
    "inverse_table": _p_inverse_table, "rico_points": _p_rico_points,
    "parallel_slope": _p_parallel_slope,
    "quad_eval": _p_quad_eval, "root_inverse": _p_root_inverse,
    "trans_vertical": _p_trans_vertical,
    "angle_complement": _p_angle_complement,
    "tri_area": _p_tri_area, "vol_cylinder": _p_vol_cylinder,
    "perim_rect": _p_perim_rect,
    "mirror_axes": _p_mirror_axes, "rotation_deg": _p_rotation_deg,
    "translate_point": _p_translate_point, "cube_elements": _p_cube_elements,
    "net_cube": _p_net_cube, "cuboid_surface": _p_cuboid_surface,
    "mirror_point": _p_mirror_point, "rotate_point": _p_rotate_point,
    "net_cube_mc": _p_net_cube_mc, "mirror_triangle": _p_mirror_triangle,
    "rotate_rectangle": _p_rotate_rectangle,
    "translate_polygon": _p_translate_polygon,
    "area_rect_missing": _p_area_rect_missing,
    "simil_area": _p_simil_area, "range_compare": _p_range_compare,
    "freq_relative": _p_freq_relative,
    "pie_to_count": _p_pie_to_count, "pie_diff_count": _p_pie_diff_count,
    "pie_fraction": _p_pie_fraction,
    "data_conclusion": _p_data_conclusion,
    "prob_to_fraction": _p_prob_to_fraction,
    "prob_replacement": _p_prob_with_replacement,
    "exp_find_percent": _p_exp_find_percent,
    "exp_decay_factor": _p_exp_decay_factor,
    "appreciation": _p_appreciation, "trig_side": _p_trig_side,
    "pct_part_of": _p_pct_part_of,
    "pct_change_abs": _p_pct_change_abs,
    "ev_fair": _p_ev_fair, "ev_two": _p_ev_two_outcomes,
    # Verbanden
    "linear_fn": _p_linear_fn, "rico": _p_rico,
    "proportional": _p_proportional, "inverse": _p_inverse_prop,
    "intercept": _p_intercept, "quad_fn": _p_quad_fn,
    "exp_growth": _p_exp_growth, "exp_decay": _p_exp_decay,
    "graph_read": _p_graph_read, "root_fn": _p_root_fn,
    "transformation": _p_transformation,
    # Meetkunde
    "angle": _p_angle, "triangle": _p_triangle,
    "pythagoras": _p_pythagoras, "area": _p_area,
    "volume": _p_volume, "perimeter": _p_perimeter,
    "scale": _p_scale, "coordinates": _p_coordinates,
    "similarity": _p_similarity,
    # Statistiek
    "mean": _p_mean, "mean_weighted": _p_mean_weighted,
    "median": _p_median_mode, "mode": _p_median_mode, "range": _p_range,
    "frequency": _p_frequency, "boxplot_read": _p_boxplot_read,
    "probability": _p_probability,
    "probability_pct": _p_probability_pct,
    "probability_tree": _p_probability_tree,
    "probability_complement": _p_probability_complement,
    "expected_value": _p_expected_value,
    # Groei en financiën
    "interest": _p_interest, "depreciation": _p_depreciation,
    # Goniometrie en vectoren
    "sin_cos": _p_sin_cos, "vector_add": _p_vector_add,
    "vector_length": _p_vector_length,
    # Redeneren
    "error_analysis": _p_error_analysis, "error_spot": _p_error_spot,
    "missing_step": _p_missing_step, "number_pattern": _p_number_pattern,
    "estimate_check": _p_estimate_check,
}
CATALOG = {
    "Rekenvaardigheden": {
        "Rekenvolgorde": ["chain_ops", "chain_ops_paren", "missing_operand"],
        "Positief en negatief": ["signed", "signed_missing"],
        "Breuken optellen/aftrekken": ["fraction_add", "frac_missing"],
        "Breuken vermenigvuldigen/delen": ["fraction_mul", "fraction_div"],
        "Breuken vergelijken": ["fraction_compare", "frac_vs_decimal"],
        "Decimale getallen": ["decimal", "decimal_mult"],
        "Gemengde getallen": ["mixed", "mixed_improper"],
        "Afronden en schatten": ["rounding", "round_estimate"],
        "Eenheden omrekenen": ["unit", "unit_speed"],
        "Machten en wortels": ["power", "power_root_mix", "sqrt_equation"],
        "Wetenschappelijke notatie": ["sci", "sci_convert"],
        "Deelbaarheid en priemfactoren": ["divisibility", "ggd"],
        "Verhoudingen en tabellen": ["ratio_table", "ratio_unitprice"],
        "Handig en hoofdrekenen": ["smart_mult", "decimal_to_frac",
                                   "place_scale"],
        "Snelheid, afstand en tijd": ["speed_calc", "time_calc",
                                      "dist_calc"],
    },
    "Procenten": {
        "Percentage van een bedrag": ["pct_of", "pct_inverse"],
        "Deel, geheel, percentage": ["pct_whole", "pct_part_of"],
        "Toename en afname": ["pct_change", "pct_change_abs"],
        "Korting": ["discount", "discount_compare"],
        "BTW": ["vat", "vat_error"],
        "Winst en verlies": ["profit", "profit_margin"],
        "Samengestelde procentuele": ["compound_pct", "compound_pct2",
                                    "pct_chain3"],
        "Combinaties procenten": ["inverse_vat", "borg_pct"],
    },
    "Algebra": {
        "Lineaire vergelijkingen": ["linear_eq", "linear_eq_frac",
                                    "linear_eq_simplify",
                                    "linear_eq_context",
                                    "lin_missing_coeff"],
        "Vergelijkingen met haakjes": ["linear_eq_paren", "double_paren"],
        "Variabelen aan beide kanten": ["linear_eq_both", "lin_check"],
        "Ongelijkheden": ["inequality", "ineq_frac", "budget_ineq"],
        "Stelsels van vergelijkingen": ["system", "system_subst"],
        "Haakjes uitwerken": ["expand", "expand_context"],
        "Ontbinden in factoren": ["factor", "factor_quad"],
        "Kwadratische vergelijkingen": ["quad_eq", "quad_general",
                                    "quad_vertex"],
        "Algebraïsche breuken": ["algebraic_fraction", "alg_frac_add"],
        "Formules invullen en herleiden": ["substitution", "formula_eval"],
    },
    "Verbanden en functies": {
        "Lineaire verbanden": ["linear_fn", "graph_read"],
        "Richtingscoëfficiënt": ["rico", "rico_points", "parallel_slope"],
        "Evenredige verbanden": ["proportional", "prop_table"],
        "Omgekeerd evenredig": ["inverse", "inverse_table"],
        "Snijpunten": ["intercept", "zero_crossing"],
        "Kwadratische functies": ["quad_fn", "quad_eval"],
        "Exponentiële verbanden": ["exp_growth", "exp_decay", "exp_two_years"],
        "Grafiek-transformaties": ["transformation", "trans_vertical"],
        "Wortelfuncties": ["root_fn", "root_inverse"],
    },
    "Meetkunde": {
        "Hoeken": ["angle", "angle_complement"],
        "Driehoeken": ["triangle", "triangle_angles", "tri_area"],
        "Pythagoras": ["pythagoras", "diag_rect"],
        "Gelijkvormigheid": ["similarity", "simil_area"],
        "Oppervlakte": ["area", "area_rect_missing"],
        "Inhoud": ["volume", "vol_cylinder"],
        "Omtrek": ["perimeter", "perim_rect"],
        "Schaal": ["scale", "scale_map"],
        "Coördinatenmeetkunde": ["coordinates", "two_points_line",
                            "pythagoras_coords"],
        "Symmetrie en transformaties": ["mirror_axes", "rotation_deg",
                                        "translate_point", "mirror_point",
                                        "rotate_point", "mirror_triangle",
                                        "rotate_rectangle",
                                        "translate_polygon"],
        "Ruimtelijke figuren en uitslagen": ["cube_elements", "net_cube",
                                             "net_cube_mc", "cuboid_surface"],
    },
    "Statistiek": {
        "Gemiddelde": ["mean", "mean_weighted", "mean_frequency"],
        "Mediaan en modus": ["median", "mode", "median_even",
                            "mode_table"],
        "Spreidingsbreedte": ["range", "range_compare"],
        "Frequenties": ["frequency", "freq_relative"],
        "Boxplots en grafieken": ["boxplot_read", "data_conclusion"],
        "Diagrammen en tabellen": ["pie_to_count", "pie_diff_count",
                                   "pie_fraction"],
    },
    "Kansrekening": {
        "Eenvoudige kansen": ["probability", "dice_sum7", "dice_same"],
        "Kans als percentage": ["probability_pct", "prob_to_fraction"],
        "Kansbomen en events": ["probability_tree",
                                 "probability_complement",
                                 "prob_replacement"],
        "Verwachtingswaarde": ["expected_value", "ev_fair", "ev_two"],
    },
    "Groei en financiën": {
        "Exponentiële groei": ["exp_growth", "exp_find_percent"],
        "Exponentiële afname": ["exp_decay", "exp_decay_factor"],
        "Rente en spaargeld": ["interest", "interest_compound"],
        "Afschrijving": ["depreciation", "appreciation"],
    },
    "Goniometrie en vectoren": {
        "Sinus, cosinus, tangens": ["sin_cos", "trig_side"],
        "Vectoren": ["vector_add", "vector_length", "vector_diff",
                            "vector_dot"],
    },
    "Redeneren en probleemoplossen": {
        "Foutenanalyse": ["error_analysis", "error_spot"],
        "Ontbrekende stappen": ["missing_step", "true_false"],
        "Getalpatronen en schatten": ["number_pattern", "estimate_check"],
    },
}

# ── MS17: curriculumkoppeling ──────────────────────────────────────
# Kerndoelen (onderbouw VO, zelfde set voor vmbo/havo/vwo conform SLO):
# 10=getallen/grootheden/vergelijkingen, 11=data en kansen,
# 12=patronen en verbanden, 13=meetkunde, 14=denk-werkwijzen,
# 15=wiskundetaal en gereedschap, 16=attitude, 17=werkelijkheid.
# Leerjaar: "1","2","1-2","3" (havo/vwo verlengde onderbouw),
# "bb" = bovenbouw/verdiepingsstof. Dit is een didactische
# inschatting op basis van gangbare leerlijnen; SLO legt geen
# wettelijk verplichte volgorde per leerjaar vast.
CURRICULUM = {
    "Rekenvaardigheden": {
        "Rekenvolgorde": ("10", "1-2"),
        "Positief en negatief": ("10", "1"),
        "Breuken optellen/aftrekken": ("10", "1-2"),
        "Breuken vermenigvuldigen/delen": ("10", "2"),
        "Breuken vergelijken": ("10", "1-2"),
        "Decimale getallen": ("10", "1"),
        "Gemengde getallen": ("10", "1-2"),
        "Afronden en schatten": ("10", "1"),
        "Eenheden omrekenen": ("10", "1-2"),
        "Machten en wortels": ("10", "2-3"),
        "Wetenschappelijke notatie": ("10", "3"),
        "Deelbaarheid en priemfactoren": ("10", "2"),
        "Verhoudingen en tabellen": ("12", "1-2"),
        "Handig en hoofdrekenen": ("10", "1"),
        "Snelheid, afstand en tijd": ("10", "2"),
    },
    "Procenten": {
        "Percentage van een bedrag": ("10", "2"),
        "Deel, geheel, percentage": ("10", "2"),
        "Toename en afname": ("10", "2"),
        "Korting": ("17", "2"),
        "BTW": ("17", "2"),
        "Winst en verlies": ("17", "2"),
        "Samengestelde procentuele": ("10", "3"),
        "Combinaties procenten": ("10", "bb"),
    },
    "Algebra": {
        "Lineaire vergelijkingen": ("10", "2-3"),
        "Vergelijkingen met haakjes": ("10", "3"),
        "Variabelen aan beide kanten": ("10", "3"),
        "Ongelijkheden": ("10", "3"),
        "Stelsels van vergelijkingen": ("10", "bb"),
        "Haakjes uitwerken": ("10", "2-3"),
        "Ontbinden in factoren": ("10", "3"),
        "Kwadratische vergelijkingen": ("10", "bb"),
        "Algebraïsche breuken": ("10", "bb"),
        "Formules invullen en herleiden": ("15", "2-3"),
    },
    "Verbanden en functies": {
        "Lineaire verbanden": ("12", "2-3"),
        "Richtingscoëfficiënt": ("12", "2-3"),
        "Evenredige verbanden": ("12", "2"),
        "Omgekeerd evenredig": ("12", "3"),
        "Snijpunten": ("12", "3"),
        "Kwadratische functies": ("12", "bb"),
        "Exponentiële verbanden": ("12", "3"),
        "Grafiek-transformaties": ("15", "bb"),
        "Wortelfuncties": ("12", "bb"),
    },
    "Meetkunde": {
        "Hoeken": ("13", "1-2"),
        "Driehoeken": ("13", "2"),
        "Pythagoras": ("13", "2-3"),
        "Gelijkvormigheid": ("13", "3"),
        "Oppervlakte": ("13", "1-2"),
        "Inhoud": ("13", "1-2"),
        "Omtrek": ("13", "1"),
        "Schaal": ("13", "2"),
        "Coördinatenmeetkunde": ("13", "2-3"),
        "Symmetrie en transformaties": ("13", "1-2"),
        "Ruimtelijke figuren en uitslagen": ("13", "1-2"),
    },
    "Statistiek": {
        "Gemiddelde": ("11", "1-2"),
        "Mediaan en modus": ("11", "1-2"),
        "Spreidingsbreedte": ("11", "2-3"),
        "Frequenties": ("11", "1-2"),
        "Boxplots en grafieken": ("15", "2"),
        "Diagrammen en tabellen": ("11", "1-2"),
    },
    "Kansrekening": {
        "Eenvoudige kansen": ("11", "2"),
        "Kans als percentage": ("11", "2"),
        "Kansbomen en events": ("11", "3"),
        "Verwachtingswaarde": ("11", "3"),
    },
    "Groei en financiën": {
        "Exponentiële groei": ("12", "3"),
        "Exponentiële afname": ("12", "3"),
        "Rente en spaargeld": ("10", "2-3"),
        "Afschrijving": ("17", "3"),
    },
    "Goniometrie en vectoren": {
        "Sinus, cosinus, tangens": ("13", "bb"),
        "Vectoren": ("13", "bb"),
    },
    "Redeneren en probleemoplossen": {
        "Foutenanalyse": ("14", "2-3"),
        "Ontbrekende stappen": ("14", "2"),
        "Getalpatronen en schatten": ("14", "1-2"),
    },
}

KERDOEL_LABELS = {
    "10": "Getallen, grootheden en vergelijkingen",
    "11": "Data en kansen",
    "12": "Patronen en verbanden",
    "13": "Meetkunde",
    "14": "Wiskundige denk-werkwijzen",
    "15": "Wiskundetaal en gereedschap",
    "16": "Wiskundige attitude",
    "17": "Wiskunde en de werkelijkheid",
}


def curriculum_for(topic, subtopic=None):
    """Kerndoel- en leerjaarinfo voor een topic/subonderwerp.

    Retourneert {"kerndoel": nr, "kerndoel_label": ..., "leerjaar": ...}
    of None als het subonderwerp niet in de curriculum-matrix staat.
    """
    subs = CURRICULUM.get(topic)
    if not subs:
        return None
    if subtopic is None:
        # eerste subonderwerp van het topic
        first = next(iter(subs), None)
        subtopic = first
    info = subs.get(subtopic)
    if not info:
        return None
    k, jr = info
    out = {"kerndoel": k, "kerndoel_label": KERDOEL_LABELS.get(k, ""),
           "leerjaar": jr}
    vk = VOORKENNIS.get((topic, subtopic))
    if vk:
        out["voorkennis"] = list(vk)
    return out


# ── MS18: leerjaarfilter en aliases ────────────────────────────────
# Officiële kerndoelnummering: de huidige SLO-publicatie
# "Kerndoelen voortgezet onderwijs" (2026) hanteert 10 t/m 17
# (8 kerndoelen in 3 domeinen). De oudere nummering 19 t/m 27
# (9 kerndoelen, Besluit 2006) is historische Administratie;
# beide beschrijven dezelfde-doelstelling. MS18 behoudt 10-17.
LEERJAAR_KEUZES = ("alle", "1", "2", "3")

# Canonieke subonderwerpsleutels; oude (typefout) sleutels blijven
# als alias bruikbaar zodat opgeslagen documenten en specs die de
# oude spelling bevatten blijven werken. Geen migratie van
# bestaande documenten: block["subtopic"] wordt alleen bij nieuwe
# generatie met de canonieke naam gevuld.
SUBTOPIC_ALIASES = {
    "Kansbomen en(events)": "Kansbomen en events",
}


def canonical_subtopic(subtopic):
    return SUBTOPIC_ALIASES.get(subtopic, subtopic)


def _leerjaar_years(v):
    """'1-2' -> {'1','2'}; 'bb' -> {'bb'}; '' -> None."""
    v = str(v or "").strip()
    if v in ("", "alle", "alle leerjaren"):
        return None
    years = set()
    for part in v.split("-"):
        part = part.strip()
        if part.isdigit():
            years.add(part)
        elif part == "bb":
            years.add("bb")
    return years or None


def leerjaar_matches(cur_leerjaar, selected):
    """Past een curriculum-leerjaarwaarde bij de docente-keuze?

    Overlap-semantiek: '2-3' matcht jd2 én jd3; 'bb' matcht alleen
    expliciete bovenbouw (niet kiesbaar => nooit voor jd1-3).
    """
    if selected in (None, "", "alle", "alle leerjaren"):
        return True
    want = _leerjaar_years(selected)
    if want is None:
        return True
    have = _leerjaar_years(cur_leerjaar)
    if have is None:
        return False
    return bool(want & have)


def grade_allowed(edu, leerjaar):
    """Centrale schoolsoort×leerjaar-validatie (MS19).

    Leerjaar 3 is alleen zinvol voor havo/vwo (verlengde
    onderbouw); vmbo kent formeel alleen leerjaar 1 en 2.
    """
    if leerjaar in (None, "", "alle", "alle leerjaren"):
        return True
    if str(leerjaar) == "3" and str(edu).startswith("vmbo"):
        return False
    return True


def subtopics_for(topic, leerjaar=None):
    """{subonderwerp: [patronen]} gefilterd op curriculum-leerjaar.

    ``leerjaar`` is None/'alle'/'1'/'2'/'3'. Bij een legacy/v2-topic
    of een subonderwerp zonder curriculuminfo wordt niets gefilterd.
    """
    subs = subtopics(topic)
    if not subs or leerjaar in (None, "", "alle", "alle leerjaren"):
        return subs
    out = {}
    for s in subs:
        cur = curriculum_for(topic, s)
        jr = cur.get("leerjaar") if cur else None
        if jr is None or leerjaar_matches(jr, leerjaar):
            out[s] = subs[s]
    return out


# Voorkennis-relaties (sparse, didactisch): subonderwerp vereist
# eerst beheersing van andere ("Topic", "Subonderwerp")-paren.
# Sleutel is canonieke subonderwerpsnaam.
VOORKENNIS = {
    ("Algebra", "Algebraïsche breuken"): [
        ("Rekenvaardigheden", "Breuken optellen/aftrekken"),
        ("Rekenvaardigheden", "Breuken vermenigvuldigen/delen"),
        ("Algebra", "Haakjes uitwerken")],
    ("Algebra", "Stelsels van vergelijkingen"): [
        ("Algebra", "Lineaire vergelijkingen")],
    ("Algebra", "Kwadratische vergelijkingen"): [
        ("Algebra", "Ontbinden in factoren")],
    ("Verbanden en functies", "Omgekeerd evenredig"): [
        ("Verbanden en functies", "Evenredige verbanden")],
    ("Verbanden en functies", "Richtingscoëfficiënt"): [
        ("Verbanden en functies", "Lineaire verbanden")],
    ("Verbanden en functies", "Snijpunten"): [
        ("Verbanden en functies", "Lineaire verbanden")],
    ("Meetkunde", "Pythagoras"): [
        ("Meetkunde", "Driehoeken")],
    ("Meetkunde", "Gelijkvormigheid"): [
        ("Meetkunde", "Driehoeken"), ("Meetkunde", "Hoeken")],
    ("Meetkunde", "Coördinatenmeetkunde"): [
        ("Verbanden en functies", "Lineaire verbanden")],
    ("Statistiek", "Mediaan en modus"): [
        ("Statistiek", "Gemiddelde")],
    ("Statistiek", "Boxplots en grafieken"): [
        ("Statistiek", "Frequenties")],
    ("Kansrekening", "Kansbomen en events"): [
        ("Kansrekening", "Eenvoudige kansen")],
    ("Kansrekening", "Verwachtingswaarde"): [
        ("Kansrekening", "Eenvoudige kansen")],
    ("Procenten", "BTW"): [
        ("Procenten", "Percentage van een bedrag")],
    ("Procenten", "Samengestelde procentuele"): [
        ("Procenten", "Toename en afname")],
    ("Rekenvaardigheden", "Snelheid, afstand en tijd"): [
        ("Rekenvaardigheden", "Verhoudingen en tabellen"),
        ("Rekenvaardigheden", "Eenheden omrekenen")],
    ("Groei en financiën", "Afschrijving"): [
        ("Groei en financiën", "Rente en spaargeld")],
    ("Goniometrie en vectoren", "Vectoren"): [
        ("Meetkunde", "Coördinatenmeetkunde")],
}


# Topics uit v2 die niet in de nieuwe catalogus staan maar nog wel
# bruikbaar zijn via de v2-engine (breuken-suite, verhoudingen e.d.).
LEGACY_TOPICS = {
    t: {"legacy": True} for t in g2.TOPICS
}

_CATALOG_KEYS = tuple(CATALOG.keys())
TOPICS_V3 = _CATALOG_KEYS + tuple(
    t for t in g2.TOPICS if t not in _CATALOG_KEYS)


def subtopics(topic):
    """Return {subonderwerp: [patroon-ids]} voor een topic."""
    return CATALOG.get(topic, {})


def all_subtopics(topic):
    return tuple(subtopics(topic).keys())


def patterns_for(topic, subtopic=None):
    """Patroon-ids voor topic (optioneel gefilterd op subonderwerp)."""
    subs = subtopics(topic)
    if subtopic:
        return list(subs.get(subtopic, []))
    out = []
    for pats in subs.values():
        out.extend(pats)
    return out


# ── Vraagtypen als echte structureren (MS14) ─────────────────────────

# Patronen die een realistische contextagnet Past bij
# "toepassing" — andere patronen krijgen een contextwrapper.
CONTEXT_PATTERNS = frozenset({
    "linear_eq_context", "expand_context", "formula_eval",
    "interest", "depreciation", "compound_pct2",
    "probability_tree", "error_spot", "pct_whole",
})

# Patronen die redeneren/begrip vereisen (geen kale berekening).
REASONING_PATTERNS = frozenset({
    "error_analysis", "error_spot", "missing_step",
    "boxplot_read", "probability_complement", "similarity",
    "transformation", "graph_read", "fraction_compare",
    "mean_weighted", "expected_value",
})


def _meerkeuze_v3(block, rng):
    """Meerkeuze voor v3: ook 'x = N'-antwoorden (opties als
    'x = ...'), plus numerieke antwoorden met eenheid."""
    if g2._make_meerkeuze(block, rng) is not None:
        return block
    try:
        from core import math_content as mcontent
        answer = mcontent.block_answer_text(block) or ""
    except Exception:
        return None
    m = re.match(r"^\s*([a-zA-Z])\s*=\s*(.+?)\s*$", answer.strip())
    if not m:
        return None
    var, core = m.group(1), m.group(2).strip()
    unit = ""
    for suffix in (" cm²", " cm³", " cm", " m²", " km", "°"):
        if core.endswith(suffix):
            unit = suffix.strip(); core = core[:-len(suffix)].strip()
            break
    try:
        num = g2._parse_numeric(core)
    except Exception:
        num = None
    if num is None:
        return None
    distract = g2._distractors(num, rng, 3)
    options = [num] + distract
    rng.shuffle(options)
    letters = "ABCD"
    prompt = mcontent.block_prompt_text(block).rstrip()
    lines = [prompt, ""]
    for letter, opt in zip(letters, options):
        lines.append(f"{letter}) {var} = {g2._format_num(opt)}"
                     f"{(' ' + unit) if unit else ''}")
    correct = letters[options.index(num)]
    block["content"] = {"format": "inline", "segments": [
        {"t": "text", "v": "\n".join(lines)}]}
    g2._set_answer(block, final=correct,
                   explanation=f"Het juiste antwoord is {correct}: "
                               f"{var} = {g2._format_num(num)}"
                               f"{(' ' + unit) if unit else ''}.",
                   verified_by="computed")
    return block


def _numeric_answer(block):
    """Poging tot numeriek antwoord uit een block; None indien
    niet reliably parseerbaar."""
    try:
        txt = g2._answer_text(block) or ""
        m = re.match(r"^\s*[a-zA-Z]\s*=\s*(.+?)\s*$", txt.strip())
        if m:
            txt = m.group(1)
        return g2._parse_numeric(txt)
    except Exception:
        return None


def _vergelijking_block(block_a, block_b, topic, level, edu, seed,
                        method):
    """Bouw een 'welke uitkomst is groter'-vraag uit twee blokken."""
    a = _numeric_answer(block_a)
    b = _numeric_answer(block_b)
    if a is None or b is None or a == b:
        return None
    pa = g2._prompt_text(block_a).strip().rstrip(".")
    pb = g2._prompt_text(block_b).strip().rstrip(".")
    bigger = "1" if a > b else "2"
    prompt = (f"Twee berekeningen:\n1. {pa}\n2. {pb}\n"
              f"Welke uitkomst is groter?")
    expl = (f"Uitkomst 1 = {g2._format_num(a)}, "
            f"uitkomst 2 = {g2._format_num(b)}. "
            f"De grootste is uitkomst {bigger}.")
    item = {"prompt": prompt, "answer": bigger,
            "explanation": expl, "pattern": "vergelijking"}
    return _item_to_block(item, topic, None, edu, level, seed,
                          points=g2._LEVEL_POINTS.get(level, 2),
                          method=method, qtype="vergelijking")


def _apply_qtype(block, qtype, rng, topic):
    """Pas een vraagtype-transformatie op een v3-block toe.

    Retourneert (block, effectief_type).Als een type niet reliably
    kan worden toegepast, valt de opgave terug op 'open' en wordt dit
    in de provenance vastgelegd — nooit stilzwijgend een verkeerd
    label.
    """
    qtype = qtype or "open"
    if qtype == "meerkeuze":
        if _meerkeuze_v3(block, rng) is not None:
            return block, "meerkeuze"
        return block, "open"
    if qtype == "kort":
        g2._make_kort(block)
        return block, "kort"
    if qtype == "toepassing":
        pat = ((block.get("provenance") or {}).get("variation_pattern")
               or "")
        if pat in CONTEXT_PATTERNS:
            return block, "toepassing"  # heeft al een context
        g2._make_toepassing(block, topic)
        return block, "toepassing"
    # open / redeneren / vergelijking: structuurin de patroonkeuze
    return block, qtype if qtype in (
        "open", "redeneren", "vergelijking") else "open"


# ── Generatie ────────────────────────────────────────────────────────

def _item_to_block(item, topic, subtopic, edu, level, seed, points,
                   method="template", qtype="open"):
    """QuestionItem -> MathDocument-v2 question-block."""
    steps = tuple(
        (str(s[0] if isinstance(s, (list, tuple)) else s),
         str(s[1] if isinstance(s, (list, tuple)) and len(s) > 1
             else ""),
         "computed")
        for s in (item.get("steps") or ()))
    block = ms.new_block(
        "question", item["prompt"], item.get("answer", ""),
        item.get("explanation", ""), points=points,
        topic=topic, level=level,
        figure=item.get("figure"))
    g2._set_answer(block,
                   final=item.get("answer", ""),
                   explanation=item.get("explanation", ""),
                   steps=steps,
                   accepted=item.get("accepted") or (),
                   verified_by="computed")
    prov = block.setdefault("provenance", {})
    prov.update({
        "origin": "generator",
        "generator": "core.math_gen_engine",
        "generator_version": GENERATOR_VERSION,
        "question_type": qtype or "open",
        "variation_pattern": item.get("pattern"),
        "difficulty": level,
        "education_level": edu,
        "topic": topic,
        "subtopic": subtopic or "",
        "seed": seed,
        "method": method,
    })
    cur = curriculum_for(topic, subtopic) if subtopic else None
    if cur:
        prov["kerndoel"] = cur["kerndoel"]
        prov["leerjaar"] = cur["leerjaar"]
    block["education_level"] = edu
    block["subtopic"] = subtopic or ""
    gs = (item.get("extra") or {}).get("gen_spec")
    if isinstance(gs, dict) and gs.get("gen"):
        block["gen_spec"] = gs
    vo = (item.get("extra") or {}).get("visual_options")
    if isinstance(vo, list) and vo and all(
            isinstance(o, dict) and o.get("gen") for o in vo):
        block["visual_options"] = vo
    if item.get("unit"):
        block["unit"] = item["unit"]
    return block


def _run_pattern(pid, rng, edu, level):
    fn = PATTERNS.get(pid)
    if fn is None:
        return None
    try:
        return fn(rng, _scale(edu, level), edu, level)
    except Exception:
        return None


def generate_item_v3(topic, level="gemiddeld", edu="havo",
                     subtopic=None, pattern=None, seed=None,
                     method="template", qtype=None, leerjaar=None):
    """Genereer één opgave uit de v3-catalogus.

    ``pattern`` mag een specifieke pattern-id zijn; ``subtopic`` filtert
    de.keuze. ``qtype`` (open/meerkeuze/kort/toepassing/vergelijking/
    redeneren) stuurt patronenkeuze en/of bloktransformatie.
    ``leerjaar`` ('1'/'2'/'3'/None) filtert subonderwerpen via de
    curriculum-matrix; een niet-passend subonderwerp geeft een
    ValueError in plaats van een willekeurige opgave.
    """
    if edu not in EDU_LEVEL_KEYS:
        edu = "havo"
    if topic not in TOPICS_V3 and topic not in g2.TOPICS:
        raise ValueError(f"Onbekend onderwerp '{topic}'.")
    subtopic = canonical_subtopic(subtopic) if subtopic else subtopic
    if not grade_allowed(edu, leerjaar):
        raise ValueError(
            f"Combinatie '{edu}' × leerjaar '{leerjaar}' wordt "
            f"niet ondersteund: leerjaar 3 is alleen voor havo/vwo.")
    level = level if level in LEVELS else "gemiddeld"
    qtype = qtype or "open"
    rng = random.Random(seed) if seed is not None else random.Random()

    # Dit topic in de catalogus?
    subs = subtopics(topic)
    avail = None
    if subs:
        avail = subtopics_for(topic, leerjaar)
        if not avail:
            raise ValueError(
                f"Geen subonderwerpen voor '{topic}' bij "
                f"leerjaar '{leerjaar}'.")
        if subtopic and subtopic not in avail:
            raise ValueError(
                f"Subonderwerp '{subtopic}' past niet bij "
                f"leerjaar '{leerjaar}'.")
        pats = list(avail.get(subtopic) or
                    [p for s in avail for p in avail[s]])
        if pattern:
            pats = [p for p in pats if p == pattern] or [pattern]
        if not pats:
            raise ValueError(f"Geen patronen voor '{topic}'"
                             + (f"/{subtopic}" if subtopic else ""))
        # Vraagtype-beperking: redeneren => alleen denkpatronen
        if qtype == "redeneren":
            reasoning = [p for p in pats if p in REASONING_PATTERNS]
            if reasoning:
                pats = reasoning
        # Voorkeur voor contextpatronen bij "toepassing" — shuffle
        # per groep zodat de voorkeur niet door de shuffle verdwijnt.
        if qtype == "toepassing":
            ctx = [p for p in pats if p in CONTEXT_PATTERNS]
            rest = [p for p in pats if p not in CONTEXT_PATTERNS]
            rng.shuffle(ctx); rng.shuffle(rest)
            pats = ctx + rest
        # Variatie: patieen willekeurig, max 3 pogingen per patieen
        order = list(pats)
        if qtype != "toepassing":
            rng.shuffle(order)
        item = None
        for pid in order[:4]:
            item = _run_pattern(pid, rng, edu, level)
            if item is not None:
                break
        if item is None:
            # fallback: eerste subtopic-basispatroon
            for pid in patterns_for(topic):
                item = _run_pattern(pid, rng, edu, level)
                if item is not None:
                    break
        if item is None:
            raise ValueError(f"Patronen voor '{topic}' produceerden "
                             f"geen geldige opgave.")
        item["pattern"] = item.get("pattern") or order[0]
        if not subtopic and avail:
            for s_name, plist in avail.items():
                if item["pattern"] in plist:
                    subtopic = s_name
                    break
    else:
        # Legacy/v2-topic: gebruik de bestaande engine + v2 types
        if qtype == "vergelijking":
            return g2.generate_item(topic, "vergelijking", level,
                                    seed=seed)
        block = g2.generate_item(topic, qtype if qtype in
                                 ("meerkeuze", "kort", "toepassing",
                                  "open") else "open",
                                 level, seed=seed)
        # herschrijf provenance naar v3
        prov = block.setdefault("provenance", {})
        prov.update({
            "generator": "core.math_gen_engine",
            "generator_version": GENERATOR_VERSION,
            "education_level": edu,
            "topic": topic,
            "question_type": qtype,
            "method": method,
        })
        block["education_level"] = edu
        return block

    block = _item_to_block(item, topic, subtopic, edu, level, seed,
                           points=g2._LEVEL_POINTS.get(level, 2),
                           method=method, qtype=qtype)
    if leerjaar not in (None, "", "alle", "alle leerjaren"):
        block.setdefault("provenance", {})["grade"] = str(leerjaar)

    # "vergelijking": twee onafhankelijke opgaven vergelijken
    if qtype == "vergelijking":
        seed2 = (int(seed) * 2654435761 + 97) if seed is not None \
            else None
        try:
            block_b = generate_item_v3(
                topic, level, edu, subtopic=subtopic, seed=seed2,
                method=method, qtype="open", leerjaar=leerjaar)
            cmp_block = _vergelijking_block(
                block, block_b, topic, level, edu, seed, method)
            if cmp_block is not None:
                return cmp_block
        except Exception:
            pass
        # fallback: open
        block["provenance"]["qtype_fallback"] = "vergelijking"
        block["provenance"]["question_type"] = "open"
        return block

    block, eff = _apply_qtype(block, qtype, rng, topic)
    prov = block.setdefault("provenance", {})
    if eff != qtype:
        prov["qtype_fallback"] = qtype
    prov["question_type"] = eff
    prov["verification"] = "computed"
    return block


def generate_set_v3(spec):
    """Genereer een set opgaven (template-pad).

    spec: {topic, subtopic?, level|levels, amount, edu, seed,
           question_type?, include_answers, method}
    Retourneert (blocks, meta).
    """
    spec = dict(spec or {})
    topic = spec.get("topic") or "Rekenvaardigheden"
    if topic not in TOPICS_V3 and topic not in g2.TOPICS:
        raise ValueError(f"Onbekend onderwerp '{topic}'.")
    edu = spec.get("edu") or "havo"
    if edu not in EDU_LEVEL_KEYS:
        edu = "havo"
    level = spec.get("level") or "gemiddeld"
    subtopic = spec.get("subtopic")
    seed = spec.get("seed")
    include_answers = spec.get("include_answers", True)
    method = spec.get("method") or "template"
    qtype = spec.get("question_type") or "open"
    leerjaar = spec.get("leerjaar")
    if leerjaar in ("Alle leerjaren", "alle"):
        leerjaar = None
    if qtype in ("Automatisch", "automatisch", ""):
        qtype = "open"

    counts = spec.get("levels") or {}
    if isinstance(counts, dict) and counts:
        plan = [(lv, int(counts.get(lv, 0))) for lv in LEVELS]
        plan = [(lv, max(0, min(n, 30))) for lv, n in plan]
    else:
        lvl = level if level in LEVELS else "gemiddeld"
        amount = max(1, min(int(spec.get("amount", 5)), 30))
        plan = [(lvl, amount)]
    total = sum(n for _, n in plan)
    if total == 0:
        raise ValueError("Genereer ten minste één opgave.")
    if total > 60:
        raise ValueError("Maximaal 60 opgaven per set.")

    blocks, warnings = [], []
    idx = 0
    seen = set()
    for lvl, count in plan:
        for _ in range(count):
            s = None if seed is None else int(seed) + idx
            try:
                block = generate_item_v3(
                    topic, lvl, edu, subtopic=subtopic, seed=s,
                    method=method, qtype=qtype, leerjaar=leerjaar)
            except Exception as exc:
                warnings.append(f"Opgave overgeslagen: {exc}")
                continue
            # duplicaatcontrole: identieke prompt niet 2× in een set
            key = (block.get("content", {}).get("segments") or [{}])[0] \
                .get("v", "")
            if key and key in seen:
                # probeer nieuwe seed
                block = generate_item_v3(
                    topic, lvl, edu, subtopic=subtopic,
                    seed=(s or 0) + 1000 + idx, method=method,
                    qtype=qtype, leerjaar=leerjaar)
                key = (block.get("content", {}).get("segments")
                       or [{}])[0].get("v", "")
            seen.add(key)
            if not include_answers:
                g2._set_answer(block, final="", explanation="")
                block.pop("answer", None)
            blocks.append(block)
            idx += 1
    meta = {
        "generator": "core.math_gen_engine",
        "generator_version": GENERATOR_VERSION,
        "topic": topic, "subtopic": subtopic, "edu": edu,
        "levels": {lv: n for lv, n in plan if n},
        "seed": seed, "method": method, "leerjaar": leerjaar,
        "include_answers": include_answers, "count": len(blocks),
        "warnings": warnings,
    }
    return blocks, meta


def make_document_v3(title, blocks, meta):
    """MathDocument-v2 wrapper voor v3-generatie."""
    doc = ms.blank_document()
    doc["title"] = title or f"Opgaven — {meta.get('topic', '')}"
    doc["blocks"] = list(blocks)
    doc.setdefault("meta", {})["generator"] = {
        "name": "core.math_gen_engine",
        "version": GENERATOR_VERSION,
        "spec": {k: v for k, v in (meta or {}).items()
                 if k != "count" and k != "warnings"},
    }
    doc.setdefault("provenance", {})["origin"] = "generator"
    return doc


def regenerate_variant_v3(block, seed=None):
    """Variant van een v3-opgave: zelfde topic/subtopic/niveau, nieuwe
    parameters via seed."""
    prov = (block or {}).get("provenance") or {}
    topic = (block or {}).get("topic") or prov.get("topic") \
        or "Rekenvaardigheden"
    subtopic = (block or {}).get("subtopic") or prov.get("subtopic")
    edu = (block or {}).get("education_level") \
        or prov.get("education_level") or "havo"
    level = (block or {}).get("level") or prov.get("difficulty") \
        or "gemiddeld"
    old = prov.get("seed")
    new_seed = seed if seed is not None else (
        int(old) + 1 if str(old).lstrip("-").isdigit() else None)
    return generate_item_v3(topic, level, edu, subtopic=subtopic,
                            seed=new_seed,
                            method=prov.get("method") or "template")

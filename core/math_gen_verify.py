"""Onafhankelijke verificatie van gegenereerde opgaven-antwoorden.

B6-MS14 / Deel C: answers van AI-items (en theoretisch ook template-
items) kunnen hier opnieuw worden nagerekend zonder de generator-
self te vertrouwen.

Retourwaarden van :func:`verify_answer`:

- ``True``  — antwoord independant nagerekend en correct
              (=> ``verified``).
- ``False`` — nagerekend en ONJUIST (=> ``incorrect``).
- ``None``  — nietndersteund (=> ``unverifiable``).

Ondersteunde vraagvormen (conservatief — alles wat nietmatched
blijft unverifiable):

- ``Bereken: <rekenexpr>`` met +, -, *, /, ^, haakjes, breuken
  (``a/b``) en decimalen.
- ``Los op: <lineaire vg> = <getal>`` in de vormen ``ax + b = c``,
  ``ax - b = c``, ``(a/b)x + c = d`` en ``ax + bx + c = d`` —
  alleen wanneer de geclaimde antwoord ``x = <getal>`` is.
- ``<p>% van <heel>`` / omgekeerde percentages in de prompt
  ``Bereken: p% van n``.
"""
from __future__ import annotations

import ast
import re
from fractions import Fraction


# ── Veilige rekenevaluatie ────────────────────────────────────────────

_ALLOWED_NODES = (
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow,
    ast.UAdd, ast.USub, ast.Mod,
)


def _to_fraction(node_val):
    if isinstance(node_val, Fraction):
        return node_val
    if isinstance(node_val, bool):
        return None
    if isinstance(node_val, int):
        return Fraction(node_val)
    if isinstance(node_val, float):
        return Fraction(str(node_val))
    return None


def _eval_node(node):
    if not isinstance(node, _ALLOWED_NODES):
        raise ValueError("onveilige expressie")
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)) and not isinstance(
                node.value, bool):
            return _to_fraction(node.value)
        raise ValueError("geen getal")
    if isinstance(node, ast.UnaryOp):
        v = _eval_node(node.operand)
        if isinstance(node.op, ast.UAdd):
            return v
        if isinstance(node.op, ast.USub):
            return -v
        raise ValueError("operator")
    if isinstance(node, ast.BinOp):
        l, r = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Add):
            return l + r
        if isinstance(node.op, ast.Sub):
            return l - r
        if isinstance(node.op, ast.Mult):
            return l * r
        if isinstance(node.op, ast.Div):
            if r == 0:
                raise ZeroDivisionError
            return l / r
        if isinstance(node.op, ast.Pow):
            if abs(r) > 12 or r.denominator != 1:
                raise ValueError("macht te groot")
            return l ** int(r)
        if isinstance(node.op, ast.Mod):
            if r == 0:
                raise ZeroDivisionError
            return l % r
        raise ValueError("operator")
    raise ValueError("onbekende node")


def eval_arithmetic(expr: str):
    """Evalueer een rekenexpressie als Fraction; None bij onzin.

    Accepteert ``+ - * / ^ ( )``, integers, decimalen en ``a/b``
    (wordt als deling geparseerd). Geen namen of calls.
    """
    if not expr:
        return None
    expr = expr.strip().replace(",", ".")
    # unicode operatoren + caret + wortel (alleen volkomme
    # vierkanten — anders is exacte Fraction-evaluatie onmogelijk)
    expr = (expr.replace("×", "*").replace("⋅", "*")
            .replace("÷", "/").replace("−", "-")
            .replace("^", "**"))
    import math as _m

    def _sqrt_sub(mm):
        n = int(mm.group(1))
        r = _m.isqrt(n)
        return str(r) if r * r == n else mm.group(0)
    expr = re.sub(r"√\s*(\d+)", _sqrt_sub, expr)
    if not re.fullmatch(r"[0-9+\-*/().\s%]+", expr):
        return None
    try:
        tree = ast.parse(expr, mode="eval")
        val = _eval_node(tree)
        return val if isinstance(val, Fraction) else None
    except Exception:
        return None


# ── Antwoord-parsing ──────────────────────────────────────────────────

def parse_answer_number(answer: str):
    """Parseer een kort antwoord naar Fraction; None indienrecords
    niet numeriek is (bv. 'x = 4', '1/6', '0,75', '5 km')."""
    if not answer:
        return None
    a = answer.strip()
    # 'x = 4' of 'y = ...' of '(0, 3)'
    m = re.match(r"^[a-zA-Z]\s*=\s*(.+)$", a)
    if m:
        a = m.group(1).strip()
    # '(0, 3)' coordinaat -> niet ondersteund
    if a.startswith("("):
        return None
    # eenheid strippen
    a = re.sub(r"\s*(km|cm|mm|m²|cm²|m³|cm³|euro|%)\s*$", "",
               a).strip()
    # breuk a/b
    if re.fullmatch(r"-?\d+\s*/\s*\d+", a):
        n, d = a.split("/")
        try:
            return Fraction(int(n), int(d))
        except Exception:
            return None
    # decimaal of integer
    a = a.replace(",", ".")
    try:
        f = float(a)
    except Exception:
        return None
    if a.endswith(".") or not re.fullmatch(r"-?\d+(\.\d+)?", a):
        return None
    return Fraction(str(f))


# ── Lineaire vergelijking ──────────────────────────────────────────────

_LIN_RE = re.compile(
    r"^\s*(?:\(?\s*(\d+)\s*/\s*(\d+)\s*\)?\s*)?([+-]?\s*\d*)\s*"
    r"([a-zA-Z])\s*([+-]\s*\d+)\s*=\s*(-?\d+)\s*$")


def _solve_linear(prompt: str):
    """Los 'ax + b = c' op (met optionele breukcoëfficiënt a/b).

    Retourneert de x-waarde als Fraction of None.
    """
    m = re.search(r"los\s+op\s*:\s*(.+?)\s*=\s*(-?\d+)\s*$",
                  prompt, re.I)
    if not m:
        return None
    expr, rhs = m.group(1).strip(), int(m.group(2))
    # patronen: '3x + 4', '-2x - 5', '3/2x - 5', 'x - 3', '5'
    # ontleed handmatig: splits op x
    mm = re.match(r"^(.+?)\s*([+-])\s*(\d+(?:[.,]\d+)?)\s*$", expr)
    if mm:
        head, sign, tail = mm.group(1).strip(), mm.group(2), mm.group(3)
        const = Fraction(sign + tail.replace(",", "."))
    else:
        head, const = expr, Fraction(0)
    head = head.strip()
    hm = re.match(r"^(-?\d+(?:[.,]\d+)?)\s*/\s*(-?\d+(?:[.,]\d+)?)\s*"
                  r"x$|^(-?\d+(?:[.,]\d+)?)\s*x$|^x$|^(-?\d+)\s*$",
                  head)
    if not hm:
        return None
    if hm.group(3) is not None:      # '5x'
        a = Fraction(hm.group(3).replace(",", "."))
    elif hm.group(1) is not None:    # 'a/b x' of 'a x'
        num = Fraction(hm.group(1).replace(",", "."))
        den = Fraction(hm.group(2).replace(",", ".")) if hm.group(2) \
            else Fraction(1)
        a = num / den if den else None
    elif hm.group(4) is not None:    # constante linker ('5 = ...')
        return None
    else:                            # kale 'x'
        a = Fraction(1)
    if a is None or a == 0:
        return None
    return (Fraction(rhs) - const) / a


# ── Kwadratische vergelijking (ax² + bx + c = 0) ─────────────────────

def _solve_quad(prompt: str):
    """Parseer '<a>x² <±b>x <±c> = 0' (optioneel zonder coef.
    x²) en retourneer de wortels als tuple van Fractionen."""
    m = re.search(r"los\s+op\s*:\s*(.+?)\s*=\s*0\s*$", prompt, re.I)
    if not m:
        return None
    expr = m.group(1)
    expr = (expr.replace("−", "-").replace("×", "*")
            .replace(" ", ""))
    # patronen: x²+Bx+C, ax²+Bx+C, ax²+Bx, ax²+C
    mm = re.match(r"^([+-]?\d*)x\^?2([+-]\d*)x([+-]\d*)$", expr)
    if not mm:
        mm = re.match(r"^([+-]?\d*)x\^?2([+-]\d*)x$", expr)
        if mm:
            expr2 = expr + "+0"
            mm = re.match(r"^([+-]?\d*)x\^?2([+-]\d*)x([+-]\d*)$",
                          expr2)
    if not mm:
        return None
    try:
        a_s, b_s, c_s = mm.groups()
        a = Fraction(a_s) if a_s not in ("", "+", "-") else \
            Fraction(-1 if a_s == "-" else 1)
        b = Fraction(b_s) if b_s else Fraction(0)
        c = Fraction(c_s) if c_s else Fraction(0)
    except Exception:
        return None
    if a == 0:
        return None
    disc = b * b - 4 * a * c
    if disc < 0:
        return ()
    # disc moet een volkomen vierkant zijn voor nette Fraction-wortels
    import math as _m
    dn = int(disc) if disc.denominator == 1 else None
    if dn is None:
        return None
    r = _m.isqrt(dn)
    if r * r != dn:
        return None
    return ((-b - Fraction(r)) / (2 * a), (-b + Fraction(r)) / (2 * a))


def _claimed_roots(answer: str):
    """Parseer 'x = 2 of x = 3' of 'x = -1' naar set van Fractionen."""
    out = set()
    for part in re.split(r"\s+of\s+|,|;", answer, flags=re.I):
        m = re.match(r"^\s*x\s*=\s*(.+?)\s*$", part.strip(), re.I)
        if m:
            v = parse_answer_number(m.group(1))
            if v is not None:
                out.add(v)
    return out


# ── Vectoren / coördinaten ────────────────────────────────────────────

_COORD_RE = re.compile(r"\(?\s*(-?\d+(?:[.,]\d+)?)\s*,\s*"
                       r"(-?\d+(?:[.,]\d+)?)\s*\)?")


def _frac_num(s):
    return Fraction(s.replace(",", "."))


def _verify_vector(prompt: str, answer: str):
    """'a = (x,y) en b = (x,y). Bereken a + b / a − b'."""
    coords = _COORD_RE.findall(prompt)
    if len(coords) < 2:
        return None
    try:
        v1 = (_frac_num(coords[0][0]), _frac_num(coords[0][1]))
        v2 = (_frac_num(coords[1][0]), _frac_num(coords[1][1]))
    except Exception:
        return None
    # verwachte uitkomst
    if re.search(r"a\s*\+\s*b", prompt):
        want = (v1[0] + v2[0], v1[1] + v2[1])
    elif re.search(r"a\s*−\s*b|a\s*-\s*b", prompt):
        want = (v1[0] - v2[0], v1[1] - v2[1])
    else:
        return None
    m = _COORD_RE.search(answer)
    if not m:
        return None
    got = (_frac_num(m.group(1)), _frac_num(m.group(2)))
    return got == want


def _verify_distance(prompt: str, answer: str):
    """'afstand van (x,y) tot de oorsprong' of 'lengte van de vector'."""
    if "oorsprong" not in prompt.lower() and "lengte van de vector" \
            not in prompt.lower():
        return None
    coords = _COORD_RE.findall(prompt)
    if not coords:
        return None
    try:
        x, y = _frac_num(coords[0][0]), _frac_num(coords[0][1])
    except Exception:
        return None
    r2 = x * x + y * y
    import math as _m
    r = _m.isqrt(int(r2)) if r2.denominator == 1 else None
    if r is None:
        return None
    claimed = parse_answer_number(answer)
    if claimed is None:
        return None
    return claimed == Fraction(r)


# ── Statistiek / goniometrie / schaal ─────────────────────────────────

def _verify_mean(prompt: str, answer: str):
    """'gemiddelde/mediaan van: 4, 5, 6, 7'-patronen."""
    low = prompt.lower()
    is_mean = "gemiddelde" in low
    is_med = "mediaan" in low
    if not (is_mean or is_med):
        return None
    m = re.search(r"(?:gemiddelde|mediaan)(?:\s+van)?(?:\s+de\s+reeks)?"
                  r"(?:\s+van)?\s*:?\s*([\d\s,\.\-]+)", prompt, re.I)
    if not m:
        return None
    nums = []
    for tok in re.split(r"[\s,;]+", m.group(1).strip()):
        if not tok:
            continue
        try:
            nums.append(Fraction(tok.replace(",", ".")))
        except Exception:
            return None
    if len(nums) < 2:
        return None
    claimed = parse_answer_number(answer)
    if claimed is None:
        return None
    if is_med:
        nums.sort()
        n = len(nums)
        med = nums[n // 2] if n % 2 else (nums[n // 2 - 1]
                                          + nums[n // 2]) / 2
        return claimed == med
    return claimed == sum(nums) / len(nums)


def _verify_diag(prompt: str, answer: str):
    """'rechthoek a bij b ... diagonaal' -> Pythagoras."""
    if "diagonaal" not in prompt.lower() or "rechthoek" \
            not in prompt.lower():
        return None
    nums = re.findall(r"(\d+(?:[.,]\d+)?)", prompt)
    if len(nums) < 2:
        return None
    try:
        a, b = _frac_num(nums[0]), _frac_num(nums[1])
    except Exception:
        return None
    import math as _m
    r2 = a * a + b * b
    if r2.denominator != 1:
        return None
    r = _m.isqrt(int(r2))
    if r * r != int(r2):
        return None
    claimed = parse_answer_number(answer)
    if claimed is None:
        return None
    return claimed == Fraction(r)


def _verify_trig(prompt: str, answer: str):
    """sin/cos/tan uit 'overstaande/aanliggende rechthoekszijde a
    en hypotenusa c'-formuleringen (ratio, geen graad)."""
    if "rechthoek" not in prompt.lower():
        return None
    nums = re.findall(r"(\d+(?:[.,]\d+)?)", prompt)
    if len(nums) < 2:
        return None
    try:
        vals = [_frac_num(n) for n in nums[:3]]
    except Exception:
        return None
    claimed = parse_answer_number(answer)
    if claimed is None:
        return None
    if re.search(r"sin\s*\(", prompt):
        # overstaand/hypotenusa — eerste twee getallen in prompt
        return claimed == vals[0] / vals[1]
    if re.search(r"cos\s*\(", prompt):
        return claimed == vals[0] / vals[1]
    if re.search(r"tan\s*\(", prompt):
        return claimed == vals[0] / vals[1]
    return None


def _verify_scale(prompt: str, answer: str):
    """'schaal 1 : N' + 'L cm' -> werkelijke afstand."""
    m = re.search(r"schaal\s*1?\s*:\s*(\d+)", prompt, re.I)
    cm = re.search(r"(\d+(?:[.,]\d+)?)\s*cm", prompt)
    if not m or not cm:
        return None
    scale = int(m.group(1))
    length_cm = _frac_num(cm.group(1))
    real_m = length_cm * scale / 100
    real_km = real_m / 1000
    claimed = parse_answer_number(answer)
    if claimed is None:
        return None
    # antwoord kan in km of m zijn
    return claimed in (real_km, real_m)


def _verify_pct_change(prompt: str, answer: str):
    """'verandert met p% meer/minder'- en 'van a naar b'-patronen."""
    claimed = parse_answer_number(answer)
    if claimed is None:
        return None
    # 'Een bedrag van O verandert met P% meer/minder'
    m = re.search(r"bedrag van\s+(-?[\d.,]+)\s+verandert met\s+"
                  r"(\d+(?:[.,]\d+)?)\s*%\s*(meer|minder)",
                  prompt, re.I)
    if m:
        try:
            old = _frac_num(m.group(1))
            pct = _frac_num(m.group(2)) / 100
        except Exception:
            return None
        sign = 1 if m.group(3).lower() == "meer" else -1
        return claimed == old * (1 + sign * pct)
    m = re.search(r"(?:toename|afname|verandering|toeneemt|"
                  r"daalt|stijgt)\s+van\s+"
                  r"(-?[\d.,]+)\s+naar\s+(-?[\d.,]+)", prompt, re.I)
    if not m:
        return None
    try:
        old, new = _frac_num(m.group(1)), _frac_num(m.group(2))
    except Exception:
        return None
    if old == 0:
        return None
    change = (new - old) / abs(old) * 100
    # 'afname' mag als −25 of als magnitude 25 beantwoord worden
    return (abs(claimed - change) <= Fraction(1, 20)
            or abs(abs(claimed) - abs(change)) <= Fraction(1, 20))


# ── Grafische transformaties (MS20) ───────────────────────────────────

def _claimed_point(answer: str):
    """Parseer '(x; y)' of '(x, y)' uit een antwoord → (Fraction,
    Fraction) of None."""
    m = re.match(r"^\s*\(\s*(-?\d+(?:[.,]\d+)?)\s*[;,]\s*"
                 r"(-?\d+(?:[.,]\d+)?)\s*\)\s*$", answer.strip())
    if not m:
        return None
    try:
        return (Fraction(m.group(1).replace(",", ".")),
                Fraction(m.group(2).replace(",", ".")))
    except Exception:
        return None


def _claimed_points(answer: str):
    """Parseer meerdere '(x; y)' punten uit een antwoord →
    [(Fraction, Fraction), ...] of None."""
    if not answer:
        return None
    pts = []
    rest = answer.strip()
    while rest:
        m = re.match(r"^\s*\(\s*(-?\d+(?:[.,]\d+)?)\s*[;,]\s*"
                     r"(-?\d+(?:[.,]\d+)?)\s*\)\s*(?:[,;]?\s*)", rest)
        if not m:
            break
        try:
            pts.append((Fraction(m.group(1).replace(",", ".")),
                        Fraction(m.group(2).replace(",", "."))))
        except Exception:
            return None
        rest = rest[m.end():]
    return pts if pts else None


def _verify_transform(p: str, answer: str):
    """Spiegel/rotatie/translatie van een punt met exacte
    coördinaten. Retour True/False of None (niet-this-vorm)."""
    src = re.search(r"\(\s*(-?\d+)\s*;\s*(-?\d+)\s*\)", p)
    if not src:
        return None
    x, y = int(src.group(1)), int(src.group(2))
    claimed = _claimed_point(answer)
    if claimed is None:
        return None

    if re.search(r"spiegel\s+het\s+punt", p, re.I):
        if re.search(r"in\s+de\s+x-as", p, re.I):
            want = (Fraction(x), Fraction(-y))
        elif re.search(r"in\s+de\s+y-as", p, re.I):
            want = (Fraction(-x), Fraction(y))
        elif re.search(r"lijn\s+x\s*=\s*(-?\d+)", p, re.I):
            c = int(re.search(r"lijn\s+x\s*=\s*(-?\d+)", p,
                              re.I).group(1))
            want = (Fraction(2 * c - x), Fraction(y))
        elif re.search(r"lijn\s+y\s*=\s*(-?\d+)", p, re.I):
            c = int(re.search(r"lijn\s+y\s*=\s*(-?\d+)", p,
                              re.I).group(1))
            want = (Fraction(x), Fraction(2 * c - y))
        else:
            return None
        return claimed == want

    if re.search(r"roteer\s+het\s+punt", p, re.I):
        m = re.search(r"over\s+(\d+)\s*°", p, re.I)
        if not m:
            return None
        deg = int(m.group(1))
        if deg == 90:
            want = (Fraction(-y), Fraction(x))
        elif deg == 180:
            want = (Fraction(-x), Fraction(-y))
        elif deg == 270:
            want = (Fraction(y), Fraction(-x))
        else:
            return None
        return claimed == want

    if re.search(r"wordt\s+\d+\s+eenheid", p, re.I):
        # '<a> eenheid(en) rechts/links en <b> eenheid(en)
        # omhoog/omlaag verschoven'
        m = re.search(
            r"(\d+)\s+eenheid\(en\)\s*(rechts|links)\s+en\s*"
            r"(\d+)\s+eenheid\(en\)\s*(omhoog|omlaag)", p, re.I)
        if not m:
            return None
        dx = int(m.group(1)) * (1 if m.group(2).lower() == "rechts"
                                else -1)
        dy = int(m.group(3)) * (1 if m.group(4).lower() == "omhoog"
                                else -1)
        want = (Fraction(x + dx), Fraction(y + dy))
        return claimed == want
    return None


def _verify_polygon_transform(p: str, answer: str):
    """Polygonen-transformatie (meerdere hoekpunten)."""
    # haal bronpunten uit prompt (driehoek/vierhoek) — maar NIET uit vector
    pts_src = []
    # extract "hoekpunten (x; y), (x; y)..." pattern
    m_hp = re.search(r"hoekpunt(?:en)?\s*((?:\(\s*-?\d+\s*;\s*-?\d+\s*\)\s*,?\s*)+)", p, re.I)
    if m_hp:
        pts_src = re.findall(r"\(\s*(-?\d+)\s*;\s*(-?\d+)\s*\)", m_hp.group(1))
    else:
        # fallback: alle parenthetical paren pairs, max 4
        # filter vector-coördinaten uit die binnen een "vector (x; y)" staan
        all_paren = re.findall(r"\(\s*(-?\d+)\s*;\s*(-?\d+)\s*\)", p)
        # verwijder paren die deel uitmaken van een vector definitie
        vec_match = re.search(r"vector\s*\(\s*-?\d+\s*;\s*-?\d+\s*\)", p, re.I)
        if vec_match:
            vec_str = vec_match.group(0)
            # verwijder vector paren van de lijst
            vec_paren = re.findall(r"\(\s*-?\d+\s*;\s*-?\d+\s*\)", vec_str)
            vec_set = set(tuple(x) for x in vec_paren)
            pts_src = [x for x in all_paren if tuple(x) not in vec_set]
        else:
            pts_src = all_paren
        if len(pts_src) >= 3:
            pts_src = pts_src[:4]
    if len(pts_src) < 3:
        return None
    src = [(int(x), int(y)) for x, y in pts_src[:4]]  # max 4 punten
    claimed = _claimed_points(answer)
    if claimed is None or len(claimed) != len(src):
        return None

    if re.search(r"spiegel\s+de\s+driehoek", p, re.I) or \
       re.search(r"spiegel\s+de\s+rechthoek", p, re.I):
        if re.search(r"in\s+de\s+x-as", p, re.I):
            want = [(Fraction(x), Fraction(-y)) for x, y in src]
        elif re.search(r"in\s+de\s+y-as", p, re.I):
            want = [(Fraction(-x), Fraction(y)) for x, y in src]
        else:
            return None
        return claimed == want

    if re.search(r"roteer\s+de\s+rechthoek", p, re.I):
        m = re.search(r"over\s+(\d+)\s*°", p, re.I)
        if not m:
            return None
        deg = int(m.group(1))
        if deg == 90:
            want = [(Fraction(-y), Fraction(x)) for x, y in src]
        elif deg == 180:
            want = [(Fraction(-x), Fraction(-y)) for x, y in src]
        elif deg == 270:
            want = [(Fraction(y), Fraction(-x)) for x, y in src]
        else:
            return None
        return claimed == want

    if re.search(r"verschuif\s+de\s+driehoek", p, re.I) or \
       re.search(r"verschuif\s+de\s+vierhoek", p, re.I) or \
       re.search(r"verschuif\s+de\s+polygoon", p, re.I) or \
       re.search(r"verschuif\s+de\s+figuur", p, re.I):
        m = re.search(r"vector\s*\(\s*(-?\d+)\s*;\s*(-?\d+)\s*\)", p, re.I)
        if not m:
            return None
        dx, dy = int(m.group(1)), int(m.group(2))
        want = [(Fraction(x + dx), Fraction(y + dy)) for x, y in src]
        return claimed == want
    return None


# ── Hoofdinterface ────────────────────────────────────────────────────

def verify_answer(prompt: str, answer: str):
    """Controleer ``answer`` onafhankelijk tegen ``prompt``.

    True = verified, False = incorrect, None = unverifiable.
    """
    if not prompt or not answer:
        return None
    p = prompt.strip()
    claimed = parse_answer_number(answer)

    # 0) Specifieke domeinverifiers (vectoren, afstand, gemiddelde,
    # trig, schaal, procentuele verandering)
    for fn in (_verify_vector, _verify_distance, _verify_mean,
               _verify_trig, _verify_scale, _verify_pct_change,
               _verify_diag, _verify_transform,
               _verify_polygon_transform):
        r = fn(p, answer)
        if r is not None:
            return r

    # 1) 'Los op: <vg> = <n>' met geclaimd 'x = <n>'
    if re.search(r"los\s+op", p, re.I):
        sol = _solve_linear(p)
        if sol is None:
            roots = _solve_quad(p)
            if roots is not None:
                got = _claimed_roots(answer)
                if not got:
                    return None
                return got == set(roots)
            return None
        # geclaimd antwoord moet 'x = getal' zijn
        m = re.match(r"^\s*x\s*=\s*(.+?)\s*$", answer.strip(), re.I)
        if not m:
            return None
        got = parse_answer_number(m.group(1))
        if got is None:
            return None
        return got == sol

    # 2) percentage-patronen: '<p>% van <n>' (specifiek — vóór de
    # generieke 'Bereken:'-tak, want '25% van 80' is geen
    # rekenexpressie).
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*van\s*(\d+(?:[.,]\d+)?)",
                  p)
    if m and claimed is not None:
        pct = Fraction(m.group(1).replace(",", ".")) / 100
        whole = Fraction(m.group(2).replace(",", "."))
        return claimed == pct * whole

    # 3) 'Bereken: <expr>'
    m = re.search(r"bereken\s*:?\s*(.+)$", p, re.I | re.S)
    if m:
        expr = m.group(1).strip().rstrip(".")
        # Meerdere '?';:'-gescheiden pieces -> alleen eerste
        expr = expr.split(";")[0].strip()
        val = eval_arithmetic(expr)
        if val is None:
            return None
        if claimed is None:
            return None
        return claimed == val

    return None

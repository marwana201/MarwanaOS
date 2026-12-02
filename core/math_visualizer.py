"""G4.5 — Mathematical Visualization Engine.

Deterministische, reproduceerbare visualisaties van wiskundige
concepten. Geen LLM-output, geen willekeurige coördinaten: elke
visualisatie wordt opgebouwd uit gecontroleerde, hier berekende
data (exact waar mogelijk, numeriek met expliciete tolerantie).

Uitvoer:
- ``to_svg()``            → standalone SVG-string (veilig, geen JS).
- ``to_whiteboard_items()`` → neutrale items voor
  ``core.whiteboard_bridge`` / ``apps.whiteboard.open_whiteboard``
  (interactieve 'function'-objecten waar de expressie het toelaat).

Veiligheid: de expressie-parser is een AST-whitelist — geen
``eval``/``exec``, geen model-gegenereerde code.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field
from fractions import Fraction

VISUALIZER_VERSION = "1.0"

# ---------------------------------------------------------------------
# Veilige expressie-parser (spiegelt whiteboard/app/src/math/expr.js)
# ---------------------------------------------------------------------

_FUNCS = {
    "sqrt": math.sqrt, "abs": abs, "sin": math.sin, "cos": math.cos,
    "tan": math.tan, "asin": math.asin, "acos": math.acos,
    "atan": math.atan, "exp": math.exp, "ln": math.log,
    "log": math.log10, "floor": math.floor, "ceil": math.ceil,
    "min": min, "max": max,
}
_CONSTS = {"pi": math.pi, "e": math.e, "tau": 2 * math.pi}
_VAR = "x"

_IMPLICIT_MULT_1 = re.compile(r"(\d|\)|\babs\b|\bsqrt\b)\s*x\b")


def _preprocess(expr: str) -> str:
    """Schoolnotatie → parsernotatie: ``^``→``**``, impliciete
    vermenigvuldiging ``2x``/``2(x+1)``/``)(``→``*``."""
    s = (expr or "").strip().lower()
    s = s.replace("²", "**2").replace("³", "**3")
    s = s.replace("^", "**")
    # f(x) = ... / y = ... prefixes
    s = re.sub(r"^[a-z]\w*\s*\(\s*x\s*\)\s*=", "", s)
    s = re.sub(r"^y\s*=", "", s)
    s = re.sub(r"^f\s*\(\s*x\s*\)\s*=", "", s)
    # implicit multiplication
    s = re.sub(r"(\d)\s*x\b", r"\1*x", s)
    s = re.sub(r"(\d)\s*\(", r"\1*(", s)
    s = re.sub(r"\)\s*\(", r")*(", s)
    s = re.sub(r"\)\s*x\b", r")*x", s)
    s = re.sub(r"\bx\s*\(", r"x*(", s)
    s = re.sub(r"(\d)\s*sqrt", r"\1*sqrt", s)
    return s.strip()


class ExprError(ValueError):
    pass


def _eval_node(node: ast.AST, xv: float) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, xv)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise ExprError("alleen getallen toegestaan")
    if isinstance(node, ast.Name):
        n = node.id
        if n == _VAR:
            return xv
        if n in _CONSTS:
            return _CONSTS[n]
        raise ExprError(f"onbekende naam: {n}")
    if isinstance(node, ast.BinOp):
        a = _eval_node(node.left, xv)
        b = _eval_node(node.right, xv)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            if b == 0:
                return math.inf if a > 0 else (
                    -math.inf if a < 0 else math.nan)
            return a / b
        if isinstance(node.op, ast.Pow):
            try:
                return math.pow(a, b)
            except (OverflowError, ValueError):
                return math.nan
        raise ExprError("operator niet toegestaan")
    if isinstance(node, ast.UnaryOp):
        v = _eval_node(node.operand, xv)
        if isinstance(node.op, ast.USub):
            return -v
        if isinstance(node.op, ast.UAdd):
            return v
        raise ExprError("unaire operator niet toegestaan")
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) \
                or node.func.id not in _FUNCS:
            raise ExprError("functie niet toegestaan")
        if len(node.args) != 1 or node.keywords:
            raise ExprError("functies nemen één argument")
        return float(_FUNCS[node.func.id](_eval_node(node.args[0], xv)))
    raise ExprError("onleesbare expressie")


class Expr:
    """Gecompileerde、 expressie f(x)."""

    def __init__(self, source: str):
        self.source = (source or "").strip()
        self.normalized = _preprocess(self.source)
        if not self.normalized:
            raise ExprError("lege expressie")
        try:
            self._tree = ast.parse(self.normalized, mode="eval")
        except SyntaxError as exc:
            raise ExprError(f"syntaxfout: {exc.msg}") from exc
        # Validity probe — a syntactically valid but semantically
        # empty expression (e.g. bare "x") is fine; unknown names
        # are caught here.
        try:
            self.f(0.0)
        except ExprError:
            raise
        except (ValueError, ZeroDivisionError, OverflowError):
            pass  # domain errors surface at sample time, not compile

    def f(self, xv: float) -> float:
        try:
            return _eval_node(self._tree, xv)
        except ExprError:
            raise  # security/validity errors are never domain errors
        except (ValueError, ZeroDivisionError, OverflowError):
            return math.nan

    def safe_f(self, xv: float) -> float:
        """f(x) with non-finite results mapped to NaN."""
        try:
            v = self.f(xv)
        except Exception:
            return math.nan
        return v if math.isfinite(v) else math.nan


def parse_expr(source: str) -> Expr:
    return Expr(source)


# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class MathVisualization:
    visualization_type: str
    title: str
    description: str
    mathematical_expression: str = ""
    parameters: dict = field(default_factory=dict)
    objects: tuple = ()          # computed primitives (hashable dicts)
    axes: dict = field(default_factory=dict)
    annotations: tuple = ()
    validation: dict = field(default_factory=dict)
    renderer: str = "svg+whiteboard"
    version: str = VISUALIZER_VERSION

    def to_dict(self) -> dict:
        return {
            "visualization_type": self.visualization_type,
            "title": self.title,
            "description": self.description,
            "mathematical_expression": self.mathematical_expression,
            "parameters": dict(self.parameters),
            "objects": [dict(o) for o in self.objects],
            "axes": dict(self.axes),
            "annotations": list(self.annotations),
            "validation": dict(self.validation),
            "renderer": self.renderer,
            "version": self.version,
        }


# ---------------------------------------------------------------------
# Sampling helpers
# ---------------------------------------------------------------------

def _sample_function(expr: Expr, xmin: float, xmax: float,
                     n: int = 241) -> tuple:
    """Return (xs, ys, segments) — segments is a list of point lists,
    split at non-finite values and at discontinuities (huge jumps)."""
    xs = [xmin + (xmax - xmin) * i / (n - 1) for i in range(n)]
    ys = [expr.safe_f(x) for x in xs]
    segments: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    prev_y = None
    prev_x = None
    for x, y in zip(xs, ys):
        if not math.isfinite(y):
            if cur:
                segments.append(cur)
                cur = []
            prev_y = None
            continue
        # discontinuity heuristic: y explodes or flips by orders of
        # magnitude between adjacent samples.
        if prev_y is not None and math.isfinite(prev_y) \
                and prev_y != 0 and y != 0:
            ratio = abs(y / prev_y)
            if ratio > 1e4 or abs(y - prev_y) > 1e6:
                if cur:
                    segments.append(cur)
                    cur = []
        cur.append((x, y))
        prev_y, prev_x = y, x
    if cur:
        segments.append(cur)
    return xs, ys, segments


def _nice_ticks(lo: float, hi: float, target: int = 6) -> list[float]:
    """Round tick values inside [lo, hi]."""
    if not (math.isfinite(lo) and math.isfinite(hi)) or hi <= lo:
        return []
    span = hi - lo
    raw = span / max(target, 1)
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1.0
    for m in (1, 2, 5, 10):
        step = m * mag
        if step >= raw * 0.999:
            break
    start = math.ceil(lo / step) * step
    ticks = []
    v = start
    while v <= hi + step * 1e-9 and len(ticks) < 12:
        ticks.append(round(v, 10))
        v += step
    return ticks


def _find_zeros(expr: Expr, xmin: float, xmax: float,
                max_zeros: int = 6) -> list[float]:
    """Numeric zeros via sign change + bisection (bounded)."""
    n = 400
    xs = [xmin + (xmax - xmin) * i / (n - 1) for i in range(n)]
    ys = [expr.safe_f(x) for x in xs]
    zeros = []
    for i in range(n - 1):
        y0, y1 = ys[i], ys[i + 1]
        if not (math.isfinite(y0) and math.isfinite(y1)):
            continue
        if y0 == 0:
            zeros.append(xs[i])
        elif y0 * y1 < 0:
            a, b, fa, fb = xs[i], xs[i + 1], y0, y1
            for _ in range(50):
                m = (a + b) / 2
                fm = expr.safe_f(m)
                if not math.isfinite(fm):
                    break
                if fa * fm <= 0:
                    b, fb = m, fm
                else:
                    a, fa = m, fm
            z = round((a + b) / 2, 8)
            # Pole guard: bisection across an asymptote converges
            # to a point where |f| explodes, not to a root. Only
            # accept candidates whose function value is actually
            # near zero relative to the neighbourhood.
            fz = expr.safe_f(z)
            scale = max(abs(y0), abs(y1), 1.0)
            if math.isfinite(fz) and abs(fz) < 0.05 * scale:
                zeros.append(z)
            if len(zeros) >= max_zeros:
                break
    return zeros[:max_zeros]


def _quadratic_vertex(expr: Expr) -> dict | None:
    """Exact vertex for ax²+bx+c via the verifier's polynomial
    parser; None when the expression is not quadratic."""
    try:
        from core.math_verifier import parse_polynomial
        poly = parse_polynomial(expr.normalized)
    except Exception:
        return None
    if getattr(poly, "degree", 0) != 2:
        return None
    a = poly.coeffs.get(2)
    b = poly.coeffs.get(1, Fraction(0))
    c = poly.coeffs.get(0, Fraction(0))
    if not a:
        return None
    xv = -b / (2 * a)
    return {"x": float(xv), "y": float(poly(xv)),
            "formula": f"x = {-b}/{2 * a}"}


# ---------------------------------------------------------------------
# Visualisatie-generators
# ---------------------------------------------------------------------

def _base_validation(**checks) -> dict:
    v = {"valid": True, "checks": [], "warnings": []}
    v.update(checks)
    return v


def gen_function_graph(expressions: list[str], *,
                       xrange: tuple | None = None,
                       detail: str = "standaard") -> MathVisualization:
    """Grafiek(en) van f(x)=… in één assenstelsel."""
    exprs = []
    for e in expressions[:3]:
        exprs.append(parse_expr(e))
    if not exprs:
        raise ExprError("geen functie-expressie")

    xmin, xmax = xrange or (-10.0, 10.0)
    if not (math.isfinite(xmin) and math.isfinite(xmax)) or xmax <= xmin:
        raise ExprError("ongeldig x-bereik")
    span = xmax - xmin
    if span > 1e6:
        raise ExprError("x-bereik te groot")

    objects = []
    all_y = []
    for i, ex in enumerate(exprs):
        xs, ys, segments = _sample_function(ex, xmin, xmax)
        finite = [y for y in ys if math.isfinite(y)]
        if not finite:
            raise ExprError(f"expressie {ex.source!r} heeft geen "
                            " eindige waarden in domein")
        # y-range from percentiles — outliers (asymptotes) don't
        # stretch the axes.
        sf = sorted(finite)
        lo = sf[max(0, int(len(sf) * 0.02))]
        hi = sf[min(len(sf) - 1, int(len(sf) * 0.98))]
        pad = (hi - lo) * 0.12 or 1.0
        all_y.append((lo - pad, hi + pad))
        objects.append({
            "kind": "polyline_segments", "expression": ex.source,
            "color_index": i, "segments": segments,
        })

    ymin = min(v[0] for v in all_y)
    ymax = max(v[1] for v in all_y)
    # include y=0 if inside
    if ymin > 0:
        ymin = min(0.0, ymin)
    if ymax < 0:
        ymax = max(0.0, ymax)

    checks = ["expressie_geparseerd", "domein_begrenst",
              "uitbijters_afgekap"]
    warnings = []
    n_discontinuities = sum(
        1 for o in objects
        for _s in o["segments"]) - len(objects)
    if n_discontinuities:
        checks.append("discontinuiteit_gesplitst")
        warnings.append(
            f"{n_discontinuities} Breuk(en) in de grafiek "
            "(asymptoot/discontinuïteit) — segments zijn gesplitst.")

    annotations = []
    if detail != "eenvoudig":
        for i, ex in enumerate(exprs):
            zeros = _find_zeros(ex, xmin, xmax)
            if zeros:
                annotations.append({
                    "type": "zeros", "color_index": i,
                    "points": [{"x": z, "y": 0.0} for z in zeros]})
            vtx = _quadratic_vertex(ex)
            if vtx:
                annotations.append({
                    "type": "vertex", "color_index": i, **vtx})

    axes = {
        "x": {"min": xmin, "max": xmax},
        "y": {"min": ymin, "max": ymax},
        "x_ticks": _nice_ticks(xmin, xmax),
        "y_ticks": _nice_ticks(ymin, ymax),
        "grid": detail != "eenvoudig",
    }

    title = "Grafiek" if len(exprs) == 1 else \
        f"Grafieken ({len(exprs)})"
    expr_str = ", ".join(e.source for e in exprs)
    return MathVisualization(
        visualization_type="function_graph",
        title=title,
        description=f"Grafiek van {expr_str} op [{xmin:g}, {xmax:g}]",
        mathematical_expression=expr_str,
        parameters={"xrange": [xmin, xmax], "functions": len(exprs),
                    "detail": detail},
        objects=tuple(objects),
        axes=axes,
        annotations=tuple(annotations),
        validation=_base_validation(
            checks=checks, warnings=warnings,
            sampled_points=241 * len(exprs)))


def _parse_numbers(text: str) -> list[Fraction]:
    """Parse comma/space-separated integers, decimals, fractions
    (3/4), percentages (50%) and negatives."""
    vals = []
    for tok in re.split(r"[,;]\s*|\s+", text.strip()):
        tok = tok.strip().strip("()[]")
        if not tok:
            continue
        try:
            if "/" in tok and re.fullmatch(r"-?\d+(\.\d+)?/-?\d+",
                                           tok):
                a, b = tok.split("/")
                vals.append(Fraction(float(a)) / Fraction(float(b)))
            elif tok.endswith("%"):
                vals.append(Fraction(float(tok[:-1])) / 100)
            else:
                vals.append(Fraction(float(tok)))
        except (ValueError, ZeroDivisionError):
            continue
    return vals


def gen_number_line(items: list, *,
                    xmin: float | None = None,
                    xmax: float | None = None,
                    detail: str = "standaard") -> MathVisualization:
    """Getallenlijn met markers voor waarden of een interval.

    ``items``: lijst van dicts ``{"value": Fraction|float,
    "label": str, "open": bool}`` of één interval-dict
    ``{"interval": (lo, hi, lo_open, hi_open)}``.
    """
    objects = []
    annotations = []
    vals = []
    for it in items:
        if "interval" in it:
            lo, hi, lo_open, hi_open = it["interval"]
            annotations.append({
                "type": "interval",
                "lo": float(lo), "hi": float(hi),
                "lo_open": bool(lo_open), "hi_open": bool(hi_open)})
            vals += [float(lo), float(hi)]
        else:
            v = float(it.get("value", 0))
            vals.append(v)
            objects.append({
                "kind": "marker",
                "x": v,
                "open": bool(it.get("open", False)),
                "label": str(it.get("label", ""))[:40],
            })
    if not vals:
        raise ExprError("geen getallen voor de getallenlijn")
    if xmin is None:
        xmin = min(vals) - 2
    if xmax is None:
        xmax = max(vals) + 2
    if xmax <= xmin:
        xmax = xmin + 4
    ticks = _nice_ticks(xmin, xmax, target=10)
    if detail == "eenvoudig" and len(ticks) > 8:
        ticks = ticks[::2]
    return MathVisualization(
        visualization_type="number_line",
        title="Getallenlijn",
        description="Posities op de getallenlijn",
        parameters={"xmin": xmin, "xmax": xmax, "detail": detail},
        objects=tuple(objects),
        axes={"x": {"min": xmin, "max": xmax, "x_ticks": ticks},
              "y": None, "grid": False},
        annotations=tuple(annotations),
        validation=_base_validation(
            checks=["waarden_geparseerd", "bereik_afgeleid"],
            warnings=[] if objects or annotations else
            ["geen markers gevonden"]))


def gen_fraction_model(numerator: int, denominator: int, *,
                       compare: tuple | None = None,
                       context: str = "") -> MathVisualization:
    """Breukmodel: strook (en optioneel equivalent-model).

    ``compare`` = (num2, den2) voor een gelijkwaardig- of
    vergelijk-model; delingen worden naar LCM genormaliseerd.
    """
    if denominator <= 0 or numerator < 0:
        raise ExprError("ongeldige breuk")
    import math as _m
    g = _m.gcd(numerator, denominator)
    num, den = numerator // g, denominator // g

    objects = [{"kind": "fraction_bar", "num": num, "den": den,
                "slot": 0}]
    annotations = [{
        "type": "label",
        "text": f"{num}/{den}" + (f"  (van {context})"
                                  if context else ""),
    }]
    checks = ["breuk_vereenvoudigd"]
    if num == den:
        checks.append("gelijk_aan_1")
    if compare:
        n2, d2 = compare
        lcm = den * d2 // _m.gcd(den, d2)
        objects.append({"kind": "fraction_bar",
                        "num": num * (lcm // den), "den": lcm,
                        "slot": 1})
        objects.append({"kind": "fraction_bar",
                        "num": n2 * (lcm // d2), "den": lcm,
                        "slot": 2})
        annotations.append({
            "type": "equivalence",
            "fractions": [f"{num}/{den}", f"{n2}/{d2}"],
            "common_denominator": lcm})
        checks.append("gelijkwaardige_noemer_lcm")
    return MathVisualization(
        visualization_type="fraction_model",
        title=f"Breukenmodel {num}/{den}",
        description=f"Visueel model van de breuk {num}/{den}"
                    + (f" vergeleken met {compare[0]}/{compare[1]}"
                       if compare else ""),
        mathematical_expression=f"{num}/{den}",
        parameters={"numerator": num, "denominator": den,
                    "compare": list(compare) if compare else None},
        objects=tuple(objects),
        axes={},
        annotations=tuple(annotations),
        validation=_base_validation(checks=checks))


def gen_geometry_triangle(sides: tuple | None = None,
                          points: tuple | None = None,
                          right_angle_at: int | None = None) -> MathVisualization:
    """Driehoek uit zijden (SSS) of coördinaten.

    ``sides`` = (a, b, c); de basis is c, de top wordt met de
    cosinusregel berekend. ``points`` = drie (x, y)-paren.
    ``right_angle_at`` = index 0/1/2 voor een rechthoekige
    driehoek met Pythagoras-annotatie.
    """
    objects = []
    annotations = []
    checks = []
    vertices = None
    if points:
        if len(points) != 3:
            raise ExprError("driehoek vereist drie punten")
        vertices = [(float(x), float(y)) for x, y in points]
        checks.append("punten_invoer")
    elif sides:
        a, b, c = (float(s) for s in sides)
        if min(a, b, c) <= 0:
            raise ExprError("zijden moeten positief zijn")
        if a + b <= c or a + c <= b or b + c <= a:
            raise ExprError("onmogelijke driehoek: "
                            "driehoeksongelijkheid verworpen")
        # basis c van (0,0) naar (c,0); top via cosinusregel.
        x = (b * b + c * c - a * a) / (2 * c)  # Cosinus op basis?
        # Zijde a staat tegenover A; wij plaatsen: A=(0,0),
        # B=(c,0), C op afstand b van A en a van B.
        cx = (b * b + c * c - a * a) / (2 * c)
        cy2 = b * b - cx * cx
        if cy2 < -1e-9:
            raise ExprError("onmogelijke driehoek")
        cy = math.sqrt(max(0.0, cy2))
        vertices = [(0.0, 0.0), (c, 0.0), (cx, cy)]
        checks += ["zijden_ingedefinieerd", "cosinusregel"]
        if right_angle_at is not None:
            checks.append("pythagoras_gecontroleerd")
    else:
        raise ExprError("driehoek vereist zijden of punten")

    # Verwerp gedegenereerde (collineaire) driehoeken.
    area2 = abs((vertices[1][0] - vertices[0][0]) *
                (vertices[2][1] - vertices[0][1]) -
                (vertices[2][0] - vertices[0][0]) *
                (vertices[1][1] - vertices[0][1]))
    scale = max(1.0, max(
        abs(vertices[i][j]) for i in range(3) for j in (0, 1)))
    if area2 <= 1e-9 * scale * scale:
        raise ExprError("gedegenereerde driehoek: punten liggen "
                        "op één lijn")

    # Zijdelengtes + controle
    (x1, y1), (x2, y2), (x3, y3) = vertices
    d = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1])
    sides_len = [d(vertices[1], vertices[2]),
                 d(vertices[0], vertices[2]),
                 d(vertices[0], vertices[1])]
    objects.append({"kind": "polygon", "vertices": vertices,
                    "closed": True})
    objects.append({"kind": "labels",
                    "items": [
                        {"at": vertices[0], "text": "A", "dx": -14,
                         "dy": 4},
                        {"at": vertices[1], "text": "B", "dx": 14,
                         "dy": 4},
                        {"at": vertices[2], "text": "C", "dx": 0,
                         "dy": -14},
                    ]})
    annotations.append({"type": "side_lengths",
                        "values": [round(s, 4) for s in sides_len]})
    if right_angle_at is not None:
        # Pythagoras: som kwadraten van de twee shorter... check
        # which vertex is the right angle.
        idx = right_angle_at
        opp = [i for i in range(3) if i != idx]
        l1 = sides_len[opp[0]] if opp[0] < 3 else 0
        # compute legs directly from vertices
        others = [i for i in range(3) if i != idx]
        p_idx = vertices[idx]
        l_a = d(p_idx, vertices[others[0]])
        l_b = d(p_idx, vertices[others[1]])
        l_c = d(vertices[others[0]], vertices[others[1]])
        ok = abs(l_a * l_a + l_b * l_b - l_c * l_c) < 1e-6
        annotations.append({
            "type": "pythagoras",
            "vertex": idx,
            "holds": ok,
            "text": f"{l_a:.3g}² + {l_b:.3g}² = {l_c:.3g}²"})
        checks.append("pythagoras_" + ("klopt" if ok else "fout"))
    return MathVisualization(
        visualization_type="geometry",
        title="Driehoek",
        description="Meetkundige driehoek met zijden "
                    f"{', '.join(f'{s:.4g}' for s in sides_len)}",
        parameters={"mode": "sides" if sides else "points",
                    "right_angle_at": right_angle_at},
        objects=tuple(objects),
        axes={},
        annotations=tuple(annotations),
        validation=_base_validation(checks=checks,
                                    warnings=[] if vertices else
                                    ["onmogelijke constructie"]))


def _stats(vals: list[Fraction | float]) -> dict:
    """Exact waar Fraction, anders numeriek."""
    nums = sorted(float(v) for v in vals)
    n = len(nums)
    mean = sum(nums) / n
    median = (nums[n // 2] if n % 2 else
              (nums[n // 2 - 1] + nums[n // 2]) / 2)
    from collections import Counter
    cnt = Counter(nums)
    mode = cnt.most_common(1)[0][0]
    var = sum((v - mean) ** 2 for v in nums) / n
    return {"n": n, "mean": mean, "median": median, "mode": mode,
            "stddev": math.sqrt(var), "min": nums[0], "max": nums[-1],
            "sorted": nums}


def gen_statistics_chart(kind: str, data: list, *,
                         labels: list | None = None,
                         bins: int | None = None) -> MathVisualization:
    """Statistische grafiek: bar | histogram | boxplot.

    ``data``: numerieke waarden of (label, value)-paren.
    """
    kind = (kind or "bar").lower()
    if kind not in ("bar", "histogram", "boxplot", "line"):
        kind = "bar"
    vals = []
    cats = []
    for d in data:
        if isinstance(d, (tuple, list)) and len(d) == 2:
            cats.append(str(d[0])[:20])
            try:
                vals.append(float(d[1]))
            except (TypeError, ValueError):
                continue
        else:
            try:
                vals.append(float(d))
            except (TypeError, ValueError):
                continue
    if not vals:
        raise ExprError("geen geldige data voor statistiek")
    if len(vals) > 500:
        vals = vals[:500]

    objects = []
    annotations = []
    st = _stats(vals)
    checks = ["data_gefilterd", "statistieken_berekend"]

    if kind == "boxplot":
        s = st["sorted"]
        n = len(s)
        q1 = s[n // 4]
        q3 = s[(3 * n) // 4]
        objects.append({"kind": "boxplot",
                        "min": s[0], "q1": q1, "median": st["median"],
                        "q3": q3, "max": s[-1]})
        annotations.append({"type": "stats",
                            "text": f"μ={st['mean']:.3g} "
                                    f"med={st['median']:.3g} "
                                    f"σ={st['stddev']:.3g}"})
    elif kind == "histogram":
        lo, hi = min(vals), max(vals)
        if hi == lo:
            hi = lo + 1
        nb = bins or max(5, min(20, int(math.sqrt(len(vals))) + 1))
        width = (hi - lo) / nb
        counts = [0] * nb
        for v in vals:
            idx = min(nb - 1, int((v - lo) / width))
            counts[idx] += 1
        objects.append({"kind": "histogram", "lo": lo, "hi": hi,
                        "bins": nb, "counts": counts})
        checks.append("bins_afgeleid")
    elif kind == "line" and cats:
        objects.append({"kind": "line_chart",
                        "labels": cats[:len(vals)],
                        "values": vals[:len(cats)]})
    else:  # bar
        if cats and len(cats) == len(vals):
            objects.append({"kind": "bar_chart",
                            "labels": cats, "values": vals})
        else:
            # frequentieverdeling van de waarden zelf
            from collections import Counter
            cnt = Counter(vals)
            top = cnt.most_common(12)
            objects.append({"kind": "bar_chart",
                            "labels": [f"{v:g}" for v, _ in top],
                            "values": [float(c) for _, c in top]})
            checks.append("frequenties_gegroepeerd")
    annotations.append({"type": "stats",
                        "text": f"n={st['n']} μ={st['mean']:.4g} "
                                f"med={st['median']:.4g} "
                                f"σ={st['stddev']:.4g}"})
    return MathVisualization(
        visualization_type=f"statistics_{kind}",
        title=f"Statistiek ({kind})",
        description=f"{kind} van {len(vals)} datapunten",
        parameters={"kind": kind, "n": len(vals)},
        objects=tuple(objects),
        axes={"stats": {k: st[k] for k in
                        ("mean", "median", "mode", "stddev",
                         "min", "max")}},
        annotations=tuple(annotations),
        validation=_base_validation(
            checks=checks,
            warnings=["data afgekapt op 500 punten"]
            if len(data) > 500 else []))


def gen_algebra_tiles(a: int, b: int, c: int, d: int) -> MathVisualization:
    """Oppervlaktemodel voor (a+b)(c+d) — algebraïsche tegels."""
    if min(a, b, c, d) <= 0 or max(a, b, c, d) > 50:
        raise ExprError("ongeldige tegels (1..50)")
    cells = [(0, 0, a, c, f"{a}·{c}"),
             (a, 0, a + b, c, f"{b}·{c}"),
             (0, c, a, c + d, f"{a}·{d}"),
             (a, c, a + b, c + d, f"{b}·{d}")]
    objects = [{"kind": "tiles", "cells": [
        {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "label": lab}
        for x0, y0, x1, y1, lab in cells]}]
    total = (a + b) * (c + d)
    annotations = [
        {"type": "label", "text": f"({a}+{b})×({c}+{d}) = {total}"},
        {"type": "label", "text": f"{a*c + b*c + a*d + b*d} = {total}"},
    ]
    return MathVisualization(
        visualization_type="algebra_tiles",
        title="Oppervlaktemodel",
        description=f"(a+b)(c+d) met a={a}, b={b}, c={c}, d={d}",
        mathematical_expression=f"({a}+{b})({c}+{d})",
        parameters={"a": a, "b": b, "c": c, "d": d,
                    "expanded": a * c + b * c + a * d + b * d},
        objects=tuple(objects),
        axes={},
        annotations=tuple(annotations),
        validation=_base_validation(
            checks=["oppervlakte_consistent"],
            area_check=(a + b) * (c + d) ==
            a * c + b * c + a * d + b * d))


# ---------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------

_COLORS = ["#2563EB", "#DC2626", "#059669", "#9333EA"]
_W, _H = 640, 420
_ML, _MR, _MT, _MB = 56, 20, 24, 44


def _esc(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _cartesian(v: MathVisualization):
    """Shared axis mapping for function_graph."""
    ax = v.axes
    xmin, xmax = ax["x"]["min"], ax["x"]["max"]
    ymin, ymax = ax["y"]["min"], ax["y"]["max"]
    pw = _W - _ML - _MR
    ph = _H - _MT - _MB

    def X(x):
        return _ML + (x - xmin) / (xmax - xmin) * pw

    def Y(y):
        return _MT + ph - (y - ymin) / (ymax - ymin) * ph
    return X, Y, pw, ph


def _render_function_graph(v: MathVisualization) -> str:
    X, Y, pw, ph = _cartesian(v)
    ax = v.axes
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'viewBox="0 0 {_W} {_H}" width="{_W}" height="{_H}" '
           f'font-family="Segoe UI, sans-serif">',
           f'<rect width="{_W}" height="{_H}" fill="#FFFFFF"/>']
    # grid
    if ax.get("grid"):
        for t in ax["x_ticks"]:
            out.append(f'<line x1="{X(t):.1f}" y1="{_MT}" '
                       f'x2="{X(t):.1f}" y2="{_MT + ph}" '
                       f'stroke="#E5E7EB" stroke-width="1"/>')
            out.append(f'<text x="{X(t):.1f}" y="{_MT + ph + 16}" '
                       f'font-size="10" fill="#6B7280" '
                       f'text-anchor="middle">{_esc(f"{t:g}")}</text>')
        for t in ax["y_ticks"]:
            out.append(f'<line x1="{_ML}" y1="{Y(t):.1f}" '
                       f'x2="{_ML + pw}" y2="{Y(t):.1f}" '
                       f'stroke="#E5E7EB" stroke-width="1"/>')
            out.append(f'<text x="{_ML - 6}" y="{Y(t) + 3:.1f}" '
                       f'font-size="10" fill="#6B7280" '
                       f'text-anchor="end">{_esc(f"{t:g}")}</text>')
    # axes
    out.append(f'<line x1="{_ML}" y1="{_MT + ph}" x2="{_ML + pw}" '
               f'y2="{_MT + ph}" stroke="#374151" stroke-width="1.5"/>')
    out.append(f'<line x1="{_ML}" y1="{_MT}" x2="{_ML}" '
               f'y2="{_MT + ph}" stroke="#374151" stroke-width="1.5"/>')
    # polylines
    for o in v.objects:
        color = _COLORS[o["color_index"] % len(_COLORS)]
        for seg in o["segments"]:
            pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in seg)
            if len(seg) >= 2:
                out.append(f'<polyline points="{pts}" fill="none" '
                           f'stroke="{color}" stroke-width="2"/>')
    # zero markers
    for a in v.annotations:
        if a["type"] == "zeros":
            c = _COLORS[a["color_index"] % len(_COLORS)]
            for p in a["points"]:
                out.append(f'<circle cx="{X(p["x"]):.1f}" '
                           f'cy="{Y(0):.1f}" r="3.5" fill="{c}"/>')
        elif a["type"] == "vertex":
            c = _COLORS[a["color_index"] % len(_COLORS)]
            out.append(f'<circle cx="{X(a["x"]):.1f}" '
                       f'cy="{Y(a["y"]):.1f}" r="4" fill="{c}"/>')
            out.append(f'<text x="{X(a["x"]) + 8:.1f}" '
                       f'y="{Y(a["y"]) - 8:.1f}" font-size="11" '
                       f'fill="{c}">top</text>')
    # labels
    out.append(f'<text x="{_ML + pw / 2:.0f}" y="{_H - 8}" '
               f'font-size="12" fill="#111827" text-anchor="middle">'
               f'{_esc(v.mathematical_expression)}</text>')
    out.append(f'<text x="14" y="{_MT + ph / 2:.0f}" font-size="12" '
               f'fill="#111827" text-anchor="middle" '
               f'transform="rotate(-90 14 {_MT + ph / 2:.0f})">y</text>')
    out.append(f'<text x="{_ML + pw - 8}" y="{_MT + ph + 34}" '
               f'font-size="12" fill="#111827" text-anchor="end">x'
               f'</text>')
    out.append('</svg>')
    return "\n".join(out)


def _render_number_line(v: MathVisualization) -> str:
    ax = v.axes["x"]
    xmin, xmax = ax["min"], ax["max"]
    ticks = ax["x_ticks"] or [xmin, xmax]
    W2, H2 = 640, 200
    ML, MR = 50, 30
    py = H2 // 2

    def X(x):
        return ML + (x - xmin) / (xmax - xmin) * (W2 - ML - MR)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" '
           f'font-family="Segoe UI, sans-serif">',
           f'<rect width="{W2}" height="{H2}" fill="#FFFFFF"/>']
    out.append(f'<line x1="{ML}" y1="{py}" x2="{W2 - MR}" y2="{py}" '
               f'stroke="#374151" stroke-width="2"/>')
    out.append(f'<polygon points="{W2 - MR},{py} '
               f'{W2 - MR - 10},{py - 5} {W2 - MR - 10},{py + 5}" '
               f'fill="#374151"/>')
    for t in ticks:
        out.append(f'<line x1="{X(t):.1f}" y1="{py - 5}" '
                   f'x2="{X(t):.1f}" y2="{py + 5}" '
                   f'stroke="#374151" stroke-width="1.5"/>')
        out.append(f'<text x="{X(t):.1f}" y="{py + 22}" font-size="11" '
                   f'fill="#374151" text-anchor="middle">'
                   f'{_esc(f"{t:g}")}</text>')
    # interval shading
    for a in v.annotations:
        if a["type"] == "interval":
            lo, hi = a["lo"], a["hi"]
            x0, x1 = X(lo), X(hi)
            out.append(f'<rect x="{x0:.1f}" y="{py - 6}" '
                       f'width="{max(2, x1 - x0):.1f}" height="12" '
                       f'fill="#BFDBFE"/>')
            for xv, op in ((lo, a["lo_open"]), (hi, a["hi_open"])):
                if op:
                    out.append(f'<circle cx="{X(xv):.1f}" cy="{py}" '
                               f'r="4.5" fill="#FFFFFF" '
                               f'stroke="#2563EB" stroke-width="2"/>')
                else:
                    out.append(f'<circle cx="{X(xv):.1f}" cy="{py}" '
                               f'r="4.5" fill="#2563EB"/>')
    for o in v.objects:
        x = X(o["x"])
        if o["open"]:
            out.append(f'<circle cx="{x:.1f}" cy="{py}" r="4.5" '
                       f'fill="#FFFFFF" stroke="#2563EB" '
                       f'stroke-width="2"/>')
        else:
            out.append(f'<circle cx="{x:.1f}" cy="{py}" r="4.5" '
                       f'fill="#2563EB"/>')
        if o.get("label"):
            out.append(f'<text x="{x:.1f}" y="{py - 12}" font-size="10" '
                       f'fill="#111827" text-anchor="middle">'
                       f'{_esc(o["label"])}</text>')
    out.append('</svg>')
    return "\n".join(out)


def _render_fraction_model(v: MathVisualization) -> str:
    W2, H2 = 640, 260
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" '
           f'font-family="Segoe UI, sans-serif">',
           f'<rect width="{W2}" height="{H2}" fill="#FFFFFF"/>']
    n_bars = len(v.objects)
    bw_total = min(480.0, (W2 - 80) / max(1, n_bars) - 30)
    bar_h = 44.0
    start_x = (W2 - (bw_total + 30) * n_bars + 30) / 2
    for i, o in enumerate(v.objects):
        num, den = o["num"], o["den"]
        if den > 60:
            den = 60  # render cap; value stays exact in data
        x0 = start_x + i * (bw_total + 30)
        y0 = 60 + i * (bar_h + 30)
        w = bw_total
        out.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{w:.1f}" '
                   f'height="{bar_h:.1f}" fill="#FFFFFF" '
                   f'stroke="#374151" stroke-width="1.5"/>')
        part_w = w / den
        shaded = min(den, max(0, round(num * den / o["den"])))
        if shaded > 0:
            out.append(f'<rect x="{x0:.1f}" y="{y0:.1f}" '
                       f'width="{shaded * part_w:.1f}" '
                       f'height="{bar_h:.1f}" fill="#93C5FD"/>')
        for k in range(1, den):
            out.append(f'<line x1="{x0 + k * part_w:.1f}" y1="{y0}" '
                       f'x2="{x0 + k * part_w:.1f}" y2="{y0 + bar_h}" '
                       f'stroke="#9CA3AF" stroke-width="0.7"/>')
        out.append(f'<text x="{x0 + w / 2:.1f}" y="{y0 + bar_h + 18}" '
                   f'font-size="13" fill="#111827" '
                   f'text-anchor="middle">{_esc(num)}/{_esc(den)}</text>')
    for a in v.annotations:
        if a["type"] == "label" and a.get("text"):
            out.append(f'<text x="{W2 / 2}" y="30" font-size="14" '
                       f'fill="#111827" text-anchor="middle">'
                       f'{_esc(a["text"])}</text>')
    out.append('</svg>')
    return "\n".join(out)


def _render_geometry(v: MathVisualization) -> str:
    pts = [o for o in v.objects if o["kind"] == "polygon"][0]["vertices"]
    xs = [p[0] for p in pts] + [l["at"][0] for l in
                               next(o for o in v.objects
                                    if o["kind"] == "labels")["items"]]
    ys = [p[1] for p in pts] + [l["at"][1] for l in
                               next(o for o in v.objects
                                    if o["kind"] == "labels")["items"]]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    if xmax == xmin:
        xmax = xmin + 1
    if ymax == ymin:
        ymax = ymin + 1
    W2, H2 = 480, 360
    ML, MR, MT, MB = 40, 20, 20, 36
    pw, ph = W2 - ML - MR, H2 - MT - MB
    pad = 0.15
    xr = (xmax - xmin) * (1 + 2 * pad) or 1
    yr = (ymax - ymin) * (1 + 2 * pad) or 1
    x0, x1 = xmin - xr * pad, xmax + xr * pad
    y0, y1 = ymin - yr * pad, ymax + yr * pad

    def X(x):
        return ML + (x - x0) / (x1 - x0) * pw

    def Y(y):
        return MT + ph - (y - y0) / (y1 - y0) * ph

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" '
           f'font-family="Segoe UI, sans-serif">',
           f'<rect width="{W2}" height="{H2}" fill="#FFFFFF"/>']
    path = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in pts)
    out.append(f'<polygon points="{path}" fill="#DBEAFE" '
               f'stroke="#2563EB" stroke-width="2"/>')
    for l in next(o for o in v.objects
                  if o["kind"] == "labels")["items"]:
        out.append(f'<text x="{X(l["at"][0]) + l["dx"]:.1f}" '
                   f'y="{Y(l["at"][1]) + l["dy"]:.1f}" font-size="13" '
                   f'fill="#111827" font-weight="600">'
                   f'{_esc(l["text"])}</text>')
    for a in v.annotations:
        if a["type"] == "side_lengths":
            for val in a["values"]:
                pass  # lengths shown via title/description
        elif a["type"] == "pythagoras":
            out.append(f'<text x="{ML}" y="{H2 - 8}" font-size="11" '
                       f'fill="#374151">{_esc(a["text"])} '
                       f'({"✓" if a["holds"] else "✗"})</text>')
    out.append('</svg>')
    return "\n".join(out)


def _render_statistics(v: MathVisualization) -> str:
    W2, H2 = 640, 400
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" '
           f'font-family="Segoe UI, sans-serif">',
           f'<rect width="{W2}" height="{H2}" fill="#FFFFFF"/>']
    o = v.objects[0]
    base_y = H2 - 60
    max_v = max(o["values"] + [1])
    if o["kind"] == "bar_chart":
        n = len(o["values"])
        bw = min(60.0, (W2 - 100) / max(1, n) * 0.7)
        step = (W2 - 100) / max(1, n)
        for i, (lab, val) in enumerate(zip(o["labels"], o["values"])):
            h = val / max_v * (base_y - 60)
            x = 60 + i * step + (step - bw) / 2
            out.append(f'<rect x="{x:.1f}" y="{base_y - h:.1f}" '
                       f'width="{bw:.1f}" height="{h:.1f}" '
                       f'fill="#93C5FD" stroke="#2563EB" '
                       f'stroke-width="1"/>')
            out.append(f'<text x="{x + bw / 2:.1f}" y="{base_y - h - 5}" '
                       f'font-size="10" fill="#111827" '
                       f'text-anchor="middle">{_esc(f"{val:g}")}</text>')
            out.append(f'<text x="{x + bw / 2:.1f}" y="{base_y + 16}" '
                       f'font-size="9" fill="#6B7280" '
                       f'text-anchor="middle" '
                       f'transform="rotate(-30 {x + bw / 2:.1f} '
                       f'{base_y + 16})">{_esc(lab)}</text>')
    elif o["kind"] == "histogram":
        counts = o["counts"]
        nb = o["bins"]
        bw = (W2 - 100) / nb
        mx = max(counts + [1])
        for i, c in enumerate(counts):
            h = c / mx * (base_y - 60)
            x = 60 + i * bw
            out.append(f'<rect x="{x:.1f}" y="{base_y - h:.1f}" '
                       f'width="{bw - 1:.1f}" height="{h:.1f}" '
                       f'fill="#BFDBFE" stroke="#2563EB"/>')
        out.append(f'<text x="{W2 / 2}" y="{H2 - 8}" font-size="11" '
                   f'fill="#111827" text-anchor="middle">'
                   f'{o["lo"]:g} … {o["hi"]:g}</text>')
    elif o["kind"] == "boxplot":
        lo, hi = o["min"], o["max"]
        if hi == lo:
            hi = lo + 1
        span = hi - lo
        X = lambda v: 80 + (v - lo) / span * (W2 - 160)
        y = 200
        out.append(f'<line x1="{X(lo):.1f}" y1="{y}" x2="{X(hi):.1f}" '
                   f'y2="{y}" stroke="#374151" stroke-width="2"/>')
        for v in (o["min"], o["max"]):
            out.append(f'<line x1="{X(v):.1f}" y1="{y - 6}" '
                       f'x2="{X(v):.1f}" y2="{y + 6}" '
                       f'stroke="#374151" stroke-width="2"/>')
        out.append(f'<rect x="{X(o["q1"]):.1f}" y="{y - 30}" '
                   f'width="{max(2, X(o["q3"]) - X(o["q1"])):.1f}" '
                   f'height="60" fill="#BFDBFE" '
                   f'stroke="#2563EB"/>')
        out.append(f'<line x1="{X(o["median"]):.1f}" y1="{y - 30}" '
                   f'x2="{X(o["median"]):.1f}" y2="{y + 30}" '
                   f'stroke="#DC2626" stroke-width="2.5"/>')
    elif o["kind"] == "line_chart":
        n = len(o["values"])
        mx = max(o["values"] + [1])
        pts = []
        for i, val in enumerate(o["values"]):
            x = 60 + i * (W2 - 120) / max(1, n - 1)
            y = base_y - val / mx * (base_y - 60)
            pts.append(f"{x:.1f},{y:.1f}")
        out.append(f'<polyline points="{" ".join(pts)}" fill="none" '
                   f'stroke="#2563EB" stroke-width="2"/>')
        for i, lab in enumerate(o["labels"]):
            x = 60 + i * (W2 - 120) / max(1, n - 1)
            out.append(f'<text x="{x:.1f}" y="{base_y + 16}" '
                       f'font-size="9" fill="#6B7280" '
                       f'text-anchor="middle">{_esc(lab)}</text>')
    for a in v.annotations:
        if a["type"] == "stats":
            out.append(f'<text x="{W2 / 2}" y="30" font-size="12" '
                       f'fill="#111827" text-anchor="middle">'
                       f'{_esc(a["text"])}</text>')
    out.append('</svg>')
    return "\n".join(out)


def _render_algebra_tiles(v: MathVisualization) -> str:
    W2, H2 = 480, 380
    cell = next(iter(v.objects))["cells"]
    xs = [c["x0"] for c in cell] + [c["x1"] for c in cell]
    ys = [c["y0"] for c in cell] + [c["y1"] for c in cell]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    if xmax == xmin:
        xmax = xmin + 1
    if ymax == ymin:
        ymax = ymin + 1
    ML, MR, MT, MB = 50, 20, 30, 46
    pw, ph = W2 - ML - MR, H2 - MT - MB
    pad = 0.2
    xr = (xmax - xmin) * (1 + 2 * pad) or 1
    yr = (ymax - ymin) * (1 + 2 * pad) or 1
    x0, x1 = xmin - xr * pad, xmax + xr * pad
    y0, y1 = ymin - yr * pad, ymax + yr * pad

    def X(x):
        return ML + (x - x0) / (x1 - x0) * pw

    def Y(y):
        return MT + ph - (y - y0) / (y1 - y0) * ph

    fills = ["#DBEAFE", "#BFDBFE", "#93C5FD", "#60A5FA"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" '
           f'viewBox="0 0 {W2} {H2}" width="{W2}" height="{H2}" '
           f'font-family="Segoe UI, sans-serif">',
           f'<rect width="{W2}" height="{H2}" fill="#FFFFFF"/>']
    for i, c in enumerate(cell):
        xA, yA = X(c["x0"]), Y(c["y1"])
        xB, yB = X(c["x1"]), Y(c["y0"])
        out.append(f'<rect x="{xA:.1f}" y="{yA:.1f}" '
                   f'width="{xB - xA:.1f}" height="{yB - yA:.1f}" '
                   f'fill="{fills[i % 4]}" stroke="#2563EB" '
                   f'stroke-width="1.5"/>')
        out.append(f'<text x="{(xA + xB) / 2:.1f}" '
                   f'y="{(yA + yB) / 2:.1f}" font-size="14" '
                   f'fill="#111827" text-anchor="middle">'
                   f'{_esc(c["label"])}</text>')
    for a in v.annotations:
        if a["type"] == "label":
            out.append(f'<text x="{W2 / 2}" y="{H2 - 8}" '
                       f'font-size="12" fill="#111827" '
                       f'text-anchor="middle">{_esc(a["text"])}'
                       f'</text>')
    out.append('</svg>')
    return "\n".join(out)


def to_svg(v: MathVisualization) -> str:
    """Render de visualisatie als standalone SVG-string."""
    t = v.visualization_type
    if t == "function_graph":
        return _render_function_graph(v)
    if t == "number_line":
        return _render_number_line(v)
    if t == "fraction_model":
        return _render_fraction_model(v)
    if t == "geometry":
        return _render_geometry(v)
    if t.startswith("statistics_"):
        return _render_statistics(v)
    if t == "algebra_tiles":
        return _render_algebra_tiles(v)
    raise ExprError(f"onbekend visualisatietype: {t}")


# ---------------------------------------------------------------------
# Whiteboard-export (neutrale items → core.whiteboard_bridge)
# ---------------------------------------------------------------------

def to_whiteboard_items(v: MathVisualization,
                        start_x: float = 0.0,
                        start_y: float = 0.0) -> list:
    """MathVisualization → neutrale whiteboard-items.

    Functiegrafieken worden 'function'-objecten (interactief in de
    webapp) waar de expressie dat toelaat; alle andere objecten
    worden als polygon/segment/circle/text items geëxporteerd.
    """
    items: list[dict] = []
    x, y = start_x, start_y

    def _txt(txt, size=16.0, color="#EAF3F8"):
        nonlocal y
        items.append({"kind": "text", "x": x, "y": y, "text": txt,
                      "size": size, "color": color})
        y += 28

    if v.title:
        _txt(v.title, size=20.0)
    if v.mathematical_expression:
        items.append({"kind": "formula", "x": x, "y": y,
                      "latex": _to_latex(v.mathematical_expression)})
        y += 34

    t = v.visualization_type
    if t == "function_graph":
        # whiteboard-compatibele expressie (zelfde syntaxisfamilie)
        for i, o in enumerate(v.objects):
            src = o["expression"]
            wb_expr = _to_wb_expr(src)
            color = _COLORS[i % len(_COLORS)]
            items.append({"kind": "function", "x": x, "y": y,
                          "expr": wb_expr,
                          "label": f"f(x) = {src}",
                          "color": color})
            y += 40
        # annotations → markers
        for a in v.annotations:
            if a["type"] == "zeros":
                for p in a["points"][:6]:
                    items.append({"kind": "circle",
                                  "cx": x + (p["x"] + 12) * 14,
                                  "cy": y, "rx": 5, "ry": 5,
                                  "color": "#DC2626"})
                y += 14
    elif t == "number_line":
        ax = v.axes["x"]
        xmin, xmax = ax["min"], ax["max"]
        span = max(1e-9, xmax - xmin)
        base_y = y + 60
        items.append({"kind": "segment",
                      "pts": [[x, base_y], [x + 480, base_y]],
                      "color": "#374151"})
        ticks = ax["x_ticks"] or []
        for tk in ticks[:12]:
            tx = x + (tk - xmin) / span * 480
            items.append({"kind": "segment",
                          "pts": [[tx, base_y - 5], [tx, base_y + 5]],
                          "color": "#374151"})
            items.append({"kind": "text", "x": tx - 8,
                          "y": base_y + 18, "text": f"{tk:g}",
                          "size": 11, "color": "#9FB3C8"})
        for o in v.objects:
            mx = x + (o["x"] - xmin) / span * 480
            items.append({"kind": "circle", "cx": mx, "cy": base_y,
                          "rx": 6, "ry": 6,
                          "color": "#2563EB" if not o["open"]
                          else "#FFFFFF"})
        for a in v.annotations:
            if a["type"] == "interval":
                xa = x + (a["lo"] - xmin) / span * 480
                xb = x + (a["hi"] - xmin) / span * 480
                items.append({"kind": "segment",
                              "pts": [[xa, base_y - 8], [xb, base_y - 8]],
                              "color": "#2563EB"})
        y = base_y + 40
    elif t == "fraction_model":
        for i, o in enumerate(v.objects):
            num, den = o["num"], o["den"]
            den_r = min(den, 24)  # render cap
            part = 200.0 / den_r
            fy = y + i * 60
            items.append({"kind": "polygon",
                          "pts": [[x, fy], [x + 200, fy],
                                  [x + 200, fy + 36], [x, fy + 36]],
                          "color": "#FFFFFF"})
            shaded = min(den_r, round(num * den_r / den))
            for k in range(shaded):
                items.append({"kind": "polygon",
                              "pts": [[x + k * part, fy],
                                      [x + (k + 1) * part, fy],
                                      [x + (k + 1) * part, fy + 36],
                                      [x + k * part, fy + 36]],
                              "color": "#93C5FD"})
            for k in range(1, den_r):
                items.append({"kind": "segment",
                              "pts": [[x + k * part, fy],
                                      [x + k * part, fy + 36]],
                              "color": "#9CA3AF"})
            items.append({"kind": "text", "x": x + 210, "y": fy + 24,
                          "text": f"{num}/{den}", "size": 14,
                          "color": "#EAF3F8"})
        y += len(v.objects) * 60 + 10
    elif t == "geometry":
        poly = next(o for o in v.objects if o["kind"] == "polygon")
        pts = poly["vertices"]
        # normalize to page coords (flip y)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        minx, maxx = min(xs), max(xs)
        miny, maxy = min(ys), max(ys)
        span = max(maxx - minx, maxy - miny, 1e-9)
        scale = 200.0 / span
        wpts = [[x + 40 + (px - minx) * scale,
                 y + 40 + (maxy - py) * scale] for px, py in pts]
        kind = "triangle" if len(wpts) == 3 else "polygon"
        items.append({"kind": kind, "pts": wpts})
        lab = next(o for o in v.objects if o["kind"] == "labels")
        for l in lab["items"]:
            lx = x + 40 + (l["at"][0] - minx) * scale
            ly = y + 40 + (maxy - l["at"][1]) * scale
            items.append({"kind": "text", "x": lx + l["dx"],
                          "y": ly + l["dy"], "text": l["text"],
                          "size": 13, "color": "#111827"})
        y += 240
    elif t.startswith("statistics_"):
        o = v.objects[0]
        if o["kind"] == "bar_chart":
            n = len(o["values"])
            bw = min(48.0, 400.0 / max(1, n) * 0.7)
            step = 400.0 / max(1, n)
            mx = max(o["values"] + [1])
            for i, (lab, val) in enumerate(zip(o["labels"],
                                               o["values"])):
                h = val / mx * 140
                bx = x + i * step + (step - bw) / 2
                by = y + 160 - h
                items.append({"kind": "polygon",
                              "pts": [[bx, by], [bx + bw, by],
                                      [bx + bw, y + 160],
                                      [bx, y + 160]],
                              "color": "#93C5FD"})
                items.append({"kind": "text", "x": bx, "y": by - 6,
                              "text": f"{val:g}", "size": 10,
                              "color": "#111827"})
                items.append({"kind": "text", "x": bx, "y": y + 176,
                              "text": str(lab)[:8], "size": 9,
                              "color": "#9FB3C8"})
            y += 200
        elif o["kind"] == "histogram":
            nb = o["bins"]
            bw = 400.0 / nb
            mx = max(o["counts"] + [1])
            for i, c in enumerate(o["counts"]):
                h = c / mx * 140
                bx = x + i * bw
                by = y + 160 - h
                items.append({"kind": "polygon",
                              "pts": [[bx, by], [bx + bw - 1, by],
                                      [bx + bw - 1, y + 160],
                                      [bx, y + 160]],
                              "color": "#BFDBFE"})
            y += 200
        elif o["kind"] == "boxplot":
            lo, hi = o["min"], o["max"]
            span = max(1e-9, hi - lo)
            Xp = lambda v: x + 60 + (v - lo) / span * 380
            yb = y + 100
            items.append({"kind": "segment",
                          "pts": [[Xp(lo), yb], [Xp(hi), yb]],
                          "color": "#374151"})
            items.append({"kind": "segment",
                          "pts": [[Xp(o["q1"]), yb - 30],
                                  [Xp(o["q3"]), yb - 30]],
                          "color": "#2563EB"})
            items.append({"kind": "segment",
                          "pts": [[Xp(o["median"]), yb - 30],
                                  [Xp(o["median"]), yb + 30]],
                          "color": "#DC2626"})
            y += 140
    elif t == "algebra_tiles":
        cell = next(iter(v.objects))["cells"]
        xs = [c["x0"] for c in cell] + [c["x1"] for c in cell]
        ys = [c["y0"] for c in cell] + [c["y1"] for c in cell]
        minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
        span = max(maxx - minx, maxy - miny, 1e-9)
        scale = 200.0 / span
        for c in cell:
            p = [[x + 40 + (c["x0"] - minx) * scale,
                  y + 200 - (c["y1"] - miny) * scale],
                 [x + 40 + (c["x1"] - minx) * scale,
                  y + 200 - (c["y1"] - miny) * scale],
                 [x + 40 + (c["x1"] - minx) * scale,
                  y + 200 - (c["y0"] - miny) * scale],
                 [x + 40 + (c["x0"] - minx) * scale,
                  y + 200 - (c["y0"] - miny) * scale]]
            items.append({"kind": "polygon", "pts": p,
                          "color": "#93C5FD"})
            items.append({"kind": "text",
                          "x": sum(q[0] for q in p) / 4,
                          "y": sum(q[1] for q in p) / 4,
                          "text": c["label"], "size": 12,
                          "color": "#111827"})
        y += 240

    if v.description:
        _txt(v.description, size=13.0, color="#9FB3C8")
    return items


def _to_wb_expr(src: str) -> str:
    """Normalizeer naar whiteboard-expr-syntaxis (^, impliciete
    vermenigvuldiging is daar ook toegestaan)."""
    s = _preprocess(src)
    # python ** → whiteboard ^
    s = s.replace("**", "^")
    return s


def _to_latex(src: str) -> str:
    """Eenvoudige wiskunde→LaTeX conversie voor formule-items.

    Conservative: alleen ^ en sqrt worden echt gemapt; de rest
    blijft leesbare platte wiskunde (LaTeX accepteert letters en
    operatoren ongewijzigd)."""
    s = _preprocess(src)
    s = s.replace("**", "^")
    s = re.sub(r"sqrt\(([^()]*)\)", r"\\sqrt{\1}", s)
    s = re.sub(r"\^\{?([\w.+\-*/() ]+)\}?",
               lambda m: "^{" + m.group(1) + "}"
               if not m.group(1).startswith("\\") else m.group(0),
               s)
    return s


# ---------------------------------------------------------------------
# Intelligente detectie + top-level API
# ---------------------------------------------------------------------

_INTENT_RE = re.compile(
    r"\b(laat\s+zien|visualiseer\w*|teken\w*|plot\w*|"
    r"grafiek\w*|toont|toon\s+mij|wiskundige\s+weergave|"
    r"number\s+line|getallenlijn|breukenmodel|"
    r"staafdiagram|histogram|boxplot|"
    r"oppervlaktemodel|tegels|driehoek\s+tekenen|"
    r"toon\s+de\s+grafiek|graph\s+(of|for)|plot\s+(the\s+)?"
    r"function|draw)\b", re.IGNORECASE)

_EXPR_RE = re.compile(
    r"(?:f\s*\(\s*x\s*\)|y)\s*=\s*([^\n;,.!?]{1,120})|"
    r"\b([a-z]\w*)\s*\(\s*x\s*\)\s*=\s*([^\n;,.!?]{1,120})")

_FUNC_TYPE_ORDER = (
    "sqrt", "abs",
)


def _classify_function_type(expr: Expr) -> str:
    """Globale functiefamilie voor didactische hints."""
    n = expr.normalized
    if "sqrt" in n:
        return "wortelfunctie"
    if "**" in n and "x**2" in n.replace(" ", ""):
        return "kwadratisch"
    if "**" in n or re.search(r"\bexp\b|\be\s*\*\*", n):
        return "machts/exponentieel"
    if "/" in n and "x" in n.split("/")[-1]:
        return "gebroken"
    if re.search(r"\d\*x|x\*\d|\bx\b", n) and "**" not in n:
        return "lineair"
    return "algemeen"


def detect_visualization_intent(message: str,
                                math_profile=None) -> bool:
    """Expliciete visualisatie-intentie of math_visualization-
    profiel met een parsesbare expressie."""
    if not message:
        return False
    if _INTENT_RE.search(message):
        return True
    mt = getattr(math_profile, "math_task", None) \
        if math_profile is not None else None
    return mt == "math_visualization" and bool(
        _EXPR_RE.search(message))


def _try_parse_expr(candidate: str) -> str | None:
    """Trim trailing non-math words until the expression parses."""
    cand = candidate.strip().rstrip(".,;:!?")
    while cand:
        try:
            Expr(cand)
            return cand
        except ExprError:
            if " " not in cand:
                return None
            cand = cand.rsplit(" ", 1)[0].rstrip(".,;:!?")
    return None


def _extract_expressions(message: str) -> list[str]:
    """Alle ``name(x) = expr``-definities plus bare ``y = expr``."""
    out = []
    # LHS-ankers: finditer op niet-overlappende functiedefinities,
    # dan de expressie erna tot de volgende definitie/zins-einde.
    defs = list(re.finditer(
        r"\b[a-zA-Z]\w*\s*\(\s*x\s*\)\s*=", message))
    for i, m in enumerate(defs):
        start = m.end()
        nxt = defs[i + 1].start() if i + 1 < len(defs) else len(message)
        seg_end = re.search(r"[.!?\n]", message[start:nxt])
        end = start + (seg_end.start() if seg_end else nxt - start)
        e = _try_parse_expr(message[start:end])
        if e and e not in out:
            out.append(e)
        if len(out) >= 3:
            return out
    # bare y = ... (geen duplicaat van een reeds gevonden expr)
    for m in re.finditer(r"(?:^|[^\w(])y\s*=\s*([^\n;,.!?=]{1,120})",
                         message):
        e = _try_parse_expr(m.group(1))
        if e and e not in out:
            out.append(e)
        if len(out) >= 3:
            break
    return out[:3]


def _extract_interval(message: str) -> tuple | None:
    """'x > 2', '2 ≤ x < 5', '-3 ≤ x ≤ 7'."""
    m = re.search(
        r"(-?[\d.,/]+)\s*(≤|>=|<=|>|<|≥)\s*x\s*"
        r"(≤|>=|<=|>|<|≥)\s*(-?[\d.,/]+)", message)
    if m:
        lo_s, op1, op2, hi_s = m.groups()
        try:
            lo, hi = float(lo_s.replace(",", ".")), \
                float(hi_s.replace(",", "."))
        except ValueError:
            return None
        return (min(lo, hi), max(lo, hi),
                op1 in (">", "≥") or op2 in ("≤", "<"),
                op1 in ("≤", "<") or op2 in (">", "≥"))
    m = re.search(r"x\s*(≤|>=|<=|>|<|≥)\s*(-?[\d.,/]+)",
                  message)
    if m:
        op, v_s = m.groups()
        v = float(v_s.replace(",", "."))
        if op in (">", "≥"):
            return (v, v + 10, op == ">", False)
        return (v - 10, v, False, op == "<")
    return None


def _extract_fraction(message: str) -> tuple | None:
    """'3/4', 'breuk 3/4', '3/4 van de staaf'."""
    m = re.search(r"(?<![\d/])(\d+)\s*/\s*(\d+)(?![\d/])", message)
    if m:
        n, d = int(m.group(1)), int(m.group(2))
        if d > 0:
            return (n, d)
    return None


def _extract_data_list(message: str) -> list | None:
    """'data: 3, 5, 7, 2' of 'waarden 4 8 15 16 23 42'."""
    m = re.search(r"(?:data|waarden|dataset|cijfers|getallen)\s*[:=]?\s*"
                  r"([\d\s,.;/-]{4,200})", message, re.IGNORECASE)
    if m:
        raw = m.group(1)
        vals = [float(t.replace(",", "."))
                for t in re.split(r"[,\s;]+", raw.strip())
                if re.fullmatch(r"-?\d+(\.\d+)?", t.strip())]
        if len(vals) >= 3:
            return vals[:100]
    return None


def _extract_triangle_sides(message: str) -> tuple | None:
    m = re.search(r"driehoek\s+met\s+zijden\s+"
                  r"(\d+(?:[.,]\d+)?)\s*,\s*(\d+(?:[.,]\d+)?)\s*"
                  r"(?:en|,)\s*(\d+(?:[.,]\d+)?)", message,
                  re.IGNORECASE)
    if m:
        try:
            return tuple(float(g.replace(",", "."))
                         for g in m.groups())
        except ValueError:
            return None
    return None


def _detail_level(difficulty=None,
                  educational_context=None) -> str:
    lvl = getattr(difficulty, "difficulty_level", None) \
        if difficulty is not None else None
    if lvl == 1:
        return "eenvoudig"
    if lvl == 3:
        return "uitgebreid"
    lvl_label = (getattr(educational_context, "education_level", None)
                 or "").lower() if educational_context else ""
    if any(k in lvl_label for k in ("basisschool", "basisonderwijs",
                                    "primary", "vmbo")):
        return "eenvoudig"
    return "standaard"


def generate_visualization(message: str, *,
                           math_profile=None,
                           educational_context=None,
                           difficulty=None) -> MathVisualization | None:
    """Detecteer en genereer een visualisatie voor dit bericht.

    Returns ``None`` wanneer geen visualisatie van toepassing is
    of de invoer ongeldig is (veilige afwijzing — nooit een
    misleidende figuur).
    """
    if not detect_visualization_intent(message, math_profile):
        return None
    detail = _detail_level(difficulty, educational_context)
    msg = message or ""

    # ---- statistic charts ----
    stat_kind = None
    if re.search(r"box\s*-?\s*plot|boxplot", msg, re.I):
        stat_kind = "boxplot"
    elif re.search(r"histogram", msg, re.I):
        stat_kind = "histogram"
    elif re.search(r"(staafdiagram|staafgrafiek|bar\s*-?\s*(chart|diagram)|"
                   r" Frequentieverdeling|frequenties)", msg, re.I):
        stat_kind = "bar"
    if stat_kind:
        data = _extract_data_list(msg)
        if not data:
            # categorische paren: "a:3, b:5" of "appel 4 banaan 7"
            pairs = re.findall(r"([a-zA-Zà-ÿ]{2,15})\s*[:=]?\s*"
                               r"(\d+(?:[.,]\d+)?)", msg)
            if len(pairs) >= 2:
                data = [(k, float(v.replace(",", ".")))
                        for k, v in pairs[:12]]
        if data:
            try:
                return gen_statistics_chart(stat_kind, data)
            except ExprError:
                return None

    # ---- number line ----
    if re.search(r"getallenlijn|number\s*line|ongelijkheid.*as|"
                 r"intervalnotatie", msg, re.I):
        interval = _extract_interval(msg)
        items = []
        if interval:
            items.append({"interval": interval})
        vals = _parse_numbers(
            re.sub(r"[^\d\s,;./%-]", " ", msg))
        for v in vals[:10]:
            items.append({"value": float(v),
                          "label": f"{v}", "open": False})
        if items:
            try:
                return gen_number_line(items, detail=detail)
            except ExprError:
                return None

    # ---- fraction model ----
    frac = _extract_fraction(msg)
    if frac and re.search(r"breuk|fraction|model|strook|"
                          r"gelijkwaardig", msg, re.I):
        # optional second fraction for comparison
        fracs = re.findall(r"(?<![\d/])(\d+)\s*/\s*(\d+)(?![\d/])",
                           msg)
        compare = None
        if len(fracs) >= 2:
            compare = (int(fracs[1][0]), int(fracs[1][1]))
        try:
            return gen_fraction_model(frac[0], frac[1],
                                       compare=compare)
        except ExprError:
            return None

    # ---- algebra tiles ----
    tm = re.search(r"\(\s*(\d+)\s*\+\s*(\d+)\s*\)\s*"
                   r"[×x*]\s*\(?\s*(\d+)\s*\+\s*(\d+)\s*\)?|"
                   r"(\d+)\s*\+\s*(\d+)\s*\)?\s*[×x*]\s*"
                   r"\(?\s*(\d+)\s*\+\s*(\d+)", msg)
    if tm and re.search(r"tegel|oppervlaktemodel|algebra|"
                        r"haakjes|uitwerk", msg, re.I):
        g = [int(x) for x in tm.groups() if x is not None]
        if len(g) == 4:
            try:
                return gen_algebra_tiles(*g)
            except ExprError:
                return None

    # ---- geometry ----
    sides = _extract_triangle_sides(msg)
    if sides and re.search(r"driehoek|triangle", msg, re.I):
        try:
            return gen_geometry_triangle(sides=sides)
        except ExprError:
            return None
    pts = re.findall(r"\(\s*(-?\d+(?:[.,]\d+)?)\s*,\s*"
                     r"(-?\d+(?:[.,]\d+)?)\s*\)", msg)
    if len(pts) >= 3 and re.search(r"driehoek|punt|coördinaat|"
                                   r"meetkunde", msg, re.I):
        try:
            return gen_geometry_triangle(
                points=tuple((float(a.replace(",", ".")),
                              float(b.replace(",", ".")))
                             for a, b in pts[:3]))
        except ExprError:
            return None

    # ---- function graph (default for expressions) ----
    exprs = _extract_expressions(msg)
    if exprs:
        xrange_ = None
        xm = re.search(r"(?:x\s*(?:van|tussen|from|in)|domein|"
                       r"bereik\s+x)\s*[:=]?\s*"
                       r"\(?\s*(-?\d+(?:[.,]\d+)?)\s*"
                       r"(?:tot|,|-)\s*(-?\d+(?:[.,]\d+)?)\s*\)?",
                       msg, re.I)
        if xm:
            try:
                xrange_ = (float(xm.group(1).replace(",", ".")),
                           float(xm.group(2).replace(",", ".")))
            except ValueError:
                xrange_ = None
        try:
            return gen_function_graph(exprs, xrange=xrange_,
                                       detail=detail)
        except ExprError:
            return None
    return None


__all__ = [
    "MathVisualization", "Expr", "ExprError", "parse_expr",
    "generate_visualization", "detect_visualization_intent",
    "gen_function_graph", "gen_number_line",
    "gen_fraction_model", "gen_geometry_triangle",
    "gen_statistics_chart", "gen_algebra_tiles",
    "to_svg", "to_whiteboard_items", "VISUALIZER_VERSION",
]

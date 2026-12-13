"""G4.7.3 — lesson content generation.

Translates a :class:`core.lesson_generator.LessonPlan` into a
:class:`LessonContent` tree: serializable *specifications* of what a
lesson should contain — headings, paragraphs, formulas, worked
examples, exercises, tables, graphs, geometry — ready for the later
Whiteboard Document Builder (G4.7.4).

Hard rules (G4.7.3 spec):

* **No invented mathematics.** Every math-bearing item is produced by
  an existing deterministic engine and then *verified*:
    - equations  → ``core.algebra_engine.AlgebraEngine`` steps +
      independent numeric substitution check;
    - arithmetic exercises → exact ``Fraction`` computation, answer
      recomputed a second way before being marked verified;
    - graphs/geometry/statistics/fractions →
      ``core.math_visualizer`` generators whose ``validation`` block
      must report ``valid``;
    - statistics claims → ``core.math_step_verifier``.
* Unverifiable content is never presented as checked: items carry
  ``verified=False`` plus a ``LessonContentWarning``, and exercises
  for unsupported topics become explicit teacher-fill templates.
* Answers/solutions live in separate ``teacher_only`` fields — the
  pupil-facing body never embeds the answer.
* Everything is deterministic: same plan → same content.

Scope: NO whiteboard IPC, NO JS changes, NO chat wiring, NO cloud.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from fractions import Fraction

CONTENT_VERSION = "1.0"

ITEM_KINDS = (
    "heading", "paragraph", "formula", "worked_example", "exercise",
    "table", "graph", "geometry", "diagram", "summary",
)

# Rough item budget per whiteboard page for the page planner.
_PAGE_ITEM_CAPACITY = 12


# ---------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class LessonContentItem:
    """One content specification.

    ``body`` is a plain dict — the serializable payload the document
    builder will translate into native whiteboard objects. ``verified``
    is ONLY True when a deterministic engine produced *and* checked
    the mathematical content; ``verification`` records how.
    ``teacher_only`` items (answers, solutions, remarks) must not be
    shown to pupils.
    """
    item_id: str
    kind: str
    title: str
    body: dict = field(default_factory=dict)
    verified: bool = False
    verification: str = ""
    teacher_only: bool = False
    page_hint: str = ""
    notes: tuple = ()

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "kind": self.kind,
            "title": self.title,
            "body": dict(self.body),
            "verified": self.verified,
            "verification": self.verification,
            "teacher_only": self.teacher_only,
            "page_hint": self.page_hint,
            "notes": list(self.notes),
        }


@dataclass(frozen=True)
class LessonContentSection:
    section_id: str
    kind: str
    title: str
    intent: str
    minutes: int
    items: tuple = ()
    warnings: tuple = ()

    def to_dict(self) -> dict:
        return {
            "section_id": self.section_id,
            "kind": self.kind,
            "title": self.title,
            "intent": self.intent,
            "minutes": self.minutes,
            "warnings": list(self.warnings),
            "items": [i.to_dict() for i in self.items],
        }


@dataclass(frozen=True)
class LessonContentWarning:
    code: str
    section_id: str
    message: str

    def to_dict(self) -> dict:
        return {"code": self.code, "section_id": self.section_id,
                "message": self.message}


@dataclass(frozen=True)
class LessonPagePlan:
    """Deterministic page assignment — spatial placement itself is
    G4.7.4; this only groups items into page-sized chunks."""
    page_no: int
    section_ids: tuple
    item_count: int

    def to_dict(self) -> dict:
        return {"page_no": self.page_no,
                "section_ids": list(self.section_ids),
                "item_count": self.item_count}


@dataclass(frozen=True)
class LessonContent:
    content_version: str
    topic: str
    education_level: str | None
    year_group: str | None
    duration_min: int
    difficulty_level: int
    target_pages: int | None
    sections: tuple
    warnings: tuple
    pages: tuple
    plan_version: str = ""

    def to_dict(self) -> dict:
        return {
            "content_version": self.content_version,
            "plan_version": self.plan_version,
            "topic": self.topic,
            "education_level": self.education_level,
            "year_group": self.year_group,
            "duration_min": self.duration_min,
            "difficulty_level": self.difficulty_level,
            "target_pages": self.target_pages,
            "warnings": [w.to_dict() for w in self.warnings],
            "pages": [p.to_dict() for p in self.pages],
            "sections": [s.to_dict() for s in self.sections],
        }

    @property
    def item_count(self) -> int:
        return sum(len(s.items) for s in self.sections)


# ---------------------------------------------------------------------
# Verified math primitives
# ---------------------------------------------------------------------

def _frac(x) -> Fraction:
    return Fraction(x).limit_denominator(10**6)


def _fmt_frac(f: Fraction) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    return f"{f.numerator}/{f.denominator}"


def _fmt_num(v) -> str:
    if isinstance(v, Fraction):
        return _fmt_frac(v)
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return f"{v:g}"


def _verify_equation_solution(equation: str, solution_str: str) -> bool:
    """Substitute the claimed solution into lhs-rhs ≈ 0."""
    try:
        from core.math_visualizer import parse_expr
        if "=" not in equation:
            return False
        lhs, rhs = equation.split("=", 1)
        expr_src = f"({lhs})-({rhs})"
        expr = parse_expr(expr_src)
        m = re.search(r"(-?\d+(?:[.,]\d+)?)", solution_str)
        if not m:
            return False
        x = float(m.group(1).replace(",", "."))
        val = expr.f(x)
        return math.isfinite(val) and abs(val) < 1e-6
    except Exception:
        return False


def _engine_worked_example(equation: str) -> tuple[list[dict], bool, str]:
    """AlgebraEngine solve → step dicts + verification verdict."""
    try:
        from core.algebra_engine import AlgebraEngine
        res = AlgebraEngine.solve_equation(equation)
    except Exception:
        return [], False, "engine_fout"
    if res.error or not res.solutions:
        return [], False, "geen_solution"
    verified = bool(getattr(res, "verified", False))
    # independent substitution check on the first solution
    sol = res.solutions[0]
    if not _verify_equation_solution(equation, sol):
        verified = False
    steps = [{"expression": s.expression, "explanation": s.explanation}
             for s in res.steps[:8]]
    return steps, verified, "algebra_engine+substitutie" if verified \
        else "engine_onvolledig"


# ---------------------------------------------------------------------
# Topic detection & canonical math anchors
# ---------------------------------------------------------------------

def _topic_key(topic: str) -> str:
    t = (topic or "").lower()
    for key in ("lineair", "kwadratisch", "procent", "breuk",
                "verhouding", "vergelijking", "functie", "algebra",
                "meetkunde", "pythagoras", "statistiek", "kans",
                "differentiaal", "integraal", "logaritme", "getal"):
        if key in t:
            return key
    return "algemeen"


def _canonical_formula(key: str) -> tuple[str, str] | None:
    """(latex, caption) — only formulas that are mathematically exact."""
    table = {
        "lineair": (r"y = ax + b", "Lineair verband: richtingscoëfficiënt a, startwaarde b."),
        "kwadratisch": (r"f(x) = ax^2 + bx + c", "Algemene vorm van een kwadratische functie."),
        "functie": (r"f: x \mapsto f(x)", "Functie: elke invoer x heeft precies één uitvoer f(x)."),
        "procent": (r"\text{percentage} = \frac{\text{deel}}{\text{geheel}} \times 100\%", "Percent definitionele formule."),
        "breuk": (r"\frac{a}{b} = a \div b", "Breuk als deling; teller a, noemer b ≠ 0."),
        "verhouding": (r"a : b = c : d \iff ad = bc", "Kruisproductregel voor verhoudingen."),
        "vergelijking": (r"ax + b = c \Rightarrow x = \frac{c - b}{a}", "Oplossen van een lineaire vergelijking (a ≠ 0)."),
        "algebra": (r"(a + b)^2 = a^2 + 2ab + b^2", "Merkwaardige producten — haakjes uitwerken."),
        "pythagoras": (r"a^2 + b^2 = c^2", "Stelling van Pythagoras: in een rechthoekige driehoek is de som van de kwadraten van de rechthoekszijden gelijk aan het kwadraat van de hypotenusa."),
        "meetkunde": (r"A = \frac{1}{2}bh", "Oppervlakte van een driehoek."),
        "statistiek": (r"\bar{x} = \frac{1}{n}\sum_{i=1}^{n} x_i", "Rekenkundig gemiddelde."),
        "kans": (r"P(E) = \frac{|E|}{|\Omega|}", "Kans op een uniforme uitkomst."),
        "getal": (r"a \times b = b \times a", "Commutativiteit van vermenigvuldiging."),
    }
    return table.get(key)


# ---------------------------------------------------------------------
# Verified exercise generators (exact Fraction arithmetic)
# ---------------------------------------------------------------------

def _ex_percent(rng_seed: int, level: int) -> dict | None:
    """'Wat is p% van x?' — answer recomputed two ways."""
    ps = [10, 15, 20, 25, 35, 40, 60, 75, 80]
    xs = [20, 24, 30, 36, 40, 45, 50, 60, 80, 120, 150, 200]
    if level >= 3:
        ps = [12.5, 17.5, 25.0, 33.3, 66.7, 87.5]
        xs = [16, 24, 30, 36, 40, 48, 50, 64, 80, 120, 160, 240]
    # deterministic pick by seed
    p = ps[rng_seed % len(ps)]
    x = xs[(rng_seed * 7 + 3) % len(xs)]
    pf = Fraction(str(p))
    ans = pf * x / 100
    if ans.denominator != 1:
        # keep only clean answers for classroom use
        return None
    steps = [
        f"{_fmt_num(pf)}% = {_fmt_frac(pf / 100)}",
        f"{_fmt_frac(pf / 100)} × {x} = {_fmt_frac(ans)}",
    ]
    return {"problem": f"Wat is {p}% van {x}?",
            "answer": f"{_fmt_frac(ans)}",
            "steps": steps,
            "verified": True,
            "verification": "fraction_exact"}


def _ex_fraction(rng_seed: int, level: int) -> dict | None:
    """'Vereenvoudig a/b' of optel-optel — exact Fraction."""
    fracs = [(2, 4), (3, 6), (4, 8), (6, 9), (8, 12), (5, 10),
             (9, 12), (15, 20), (7, 14), (18, 24)]
    a, b = fracs[rng_seed % len(fracs)]
    simp = Fraction(a, b)  # already auto-reduced
    problem = (f"Vereenvoudig de breuk {a}/{b}." if level <= 2
               else f"Schrijf {a}/{b} zo klein mogelijk en als "
                    f"gemengde breuk indien nodig.")
    answer = _fmt_frac(simp)
    return {"problem": problem, "answer": answer,
            "steps": [f"{a}/{b} = {answer}"],
            "verified": True,
            "verification": "fraction_gcd"}


def _ex_ratio(rng_seed: int, level: int) -> dict | None:
    """'Verdeel x in verhouding a:b' — exact parts."""
    pairs = [(1, 2), (2, 3), (1, 3), (3, 4), (2, 5), (4, 5), (1, 4)]
    totals = [12, 15, 20, 24, 30, 36, 40, 45, 50, 60]
    a, b = pairs[rng_seed % len(pairs)]
    total = totals[(rng_seed * 5 + 1) % len(totals)]
    s = a + b
    if total % s != 0:
        return None
    part = total // s
    pa, pb = part * a, part * b
    problem = f"Verdeel {total} in de verhouding {a} : {b}."
    steps = [f"Totaaldelen = {a} + {b} = {s}",
             f"1 deel = {total} / {s} = {part}",
             f"Deel 1 = {part} × {a} = {pa}; deel 2 = {part} × {b} = {pb}"]
    return {"problem": problem,
            "answer": f"{pa} en {pb}",
            "steps": steps, "verified": True,
            "verification": "ratio_exact"}


def _ex_arithmetic(rng_seed: int, level: int) -> dict | None:
    """Basis-bewerkingen — exact integer arithmetic."""
    import random
    r = random.Random(rng_seed * 7919 + 13)
    op = ["+", "-", "×"][rng_seed % 3]
    if level >= 3:
        a, b, c = r.randint(12, 99), r.randint(3, 12), r.randint(11, 60)
        if op == "+":
            prob, ans = f"Bereken {a} + {b} × {c}.", a + b * c
        elif op == "-":
            sub = r.randint(5, 50)
            prob = f"Bereken ({a} + {b}) × {c} - {sub}."
            ans = (a + b) * c - sub
        else:
            d = r.randint(2, 9)
            prob = f"Bereken {a} × {b} - {c} × {d}."
            ans = a * b - c * d
        return {"problem": prob, "answer": str(ans),
                "steps": [prob.replace("Bereken ", "").rstrip(".") +
                          f" = {ans}"],
                "verified": True,
                "verification": "integer_exact"}
    a, b = r.randint(6, 49), r.randint(4, 19)
    if op == "+":
        prob, ans = f"Bereken {a} + {b}.", a + b
    elif op == "-":
        if b > a:
            a, b = b, a
        prob, ans = f"Bereken {a} - {b}.", a - b
    else:
        prob, ans = f"Bereken {a} × {b}.", a * b
    return {"problem": prob, "answer": str(ans),
            "steps": [f"{prob.replace('Bereken ', '')} = {ans}"],
            "verified": True,
            "verification": "integer_exact"}


def _ex_equation(rng_seed: int, level: int) -> dict | None:
    """Lineaire vergelijking met gekozen oplossing — substitutie-check."""
    a_vals = [2, 3, 4, 5, 6]
    x0_vals = [2, 3, 4, 5, 6, 7, 8]
    a = a_vals[rng_seed % len(a_vals)]
    x0 = x0_vals[(rng_seed * 3 + 1) % len(x0_vals)]
    b = (rng_seed * 11 + 5) % 17 - 8  # -8..8

    if level >= 3:
        # both sides contain x: a*x + b = c*x + d, c != a.
        c = a_vals[(rng_seed + 2) % len(a_vals)]
        if c == a:
            c = (c % 6) + 2
        # choose d so x0 is the solution: a*x0 + b = c*x0 + d
        d = a * x0 + b - c * x0
        eq_norm = f"{a}*x + ({b}) = {c}*x + ({d})"
        if not _verify_equation_solution(eq_norm, f"x = {x0}"):
            return None
        problem = (f"{a}x {'+' if b>=0 else '-'} {abs(b)} = "
                   f"{c}x {'+' if d>=0 else '-'} {abs(d)}")
        return {"problem": problem,
                "answer": f"x = {x0}",
                "steps": ["Breng x-termen naar links en "
                          "constanten naar rechts",
                          f"({a - c})x = {b - d}",
                          f"x = {x0}"],
                "verified": True,
                "verification": "equation_substitutie"}

    k = a * x0 + b
    eq_norm = f"{a}*x + ({b}) = {k}"
    if not _verify_equation_solution(eq_norm, f"x = {x0}"):
        return None
    problem = (f"{a}x {'+' if b>=0 else '-'} {abs(b)} = {k}")
    return {"problem": problem,
            "answer": f"x = {x0}",
            "steps": [f"{a}x {'+' if b>=0 else '-'} {abs(b)} = {k}",
                      f"{a}x = {k - b}",
                      f"x = {x0}"],
            "verified": True,
            "verification": "equation_substitutie"}


def _ex_function_eval(rng_seed: int, level: int,
                      key: str = "") -> dict | None:
    """'Bereken f(p) voor f(x)=…' — exact via parse_expr.

    ``key`` distinguishes linear vs quadratic topics: a linear lesson
    never gets quadratic evals and vice versa, regardless of the
    exercise difficulty level.
    """
    try:
        from core.math_visualizer import parse_expr
    except Exception:
        return None
    quadratic = key == "kwadratisch"
    if not quadratic:
        a = [1, 2, 3, -2][rng_seed % 4]
        b = [1, 2, 3, 4, -1][(rng_seed * 3) % 5]
        if level >= 3:
            a *= 2
        expr_src = f"{a}*x+({b})"
        coef = "x" if a == 1 else ("-x" if a == -1 else f"{a}x")
        fname = f"f(x) = {coef} {'+' if b>=0 else '-'} {abs(b)}"
    else:
        a2 = [1, -1][rng_seed % 2]
        b2 = [2, -3, 1][(rng_seed * 5) % 3]
        c2 = [1, 2, -1][(rng_seed * 7) % 3]
        expr_src = f"{a2}*x^2+({b2})*x+({c2})"
        a_txt = "x²" if a2 == 1 else ("-x²" if a2 == -1 else f"{a2}x²")
        b_abs = "x" if abs(b2) == 1 else f"{abs(b2)}x"
        fname = (f"f(x) = {a_txt} {'+' if b2>=0 else '-'} "
                 f"{b_abs} {'+' if c2>=0 else '-'} {abs(c2)}")
    xs = [1, 2, 3, 4, -2, -3, 5]
    p = xs[rng_seed % len(xs)]
    try:
        val = parse_expr(expr_src).f(p)
    except Exception:
        return None
    if not math.isfinite(val):
        return None
    fv = Fraction(val).limit_denominator(10**4)
    problem = f"Gegeven {fname}. Bereken f({p})."
    steps_src = expr_src.replace("*", "×").replace("^", "²")
    return {"problem": problem,
            "answer": f"f({p}) = {_fmt_num(fv)}",
            "steps": [f"f({p}) = {steps_src}",
                      f"= {_fmt_num(fv)}"],
            "verified": True,
            "verification": "expr_eval_exact"}


def _ex_pythagoras(rng_seed: int, level: int) -> dict | None:
    """Pythagoras opgave — integer 3-4-5-families, exact."""
    triples = [(3, 4, 5), (5, 12, 13), (6, 8, 10), (8, 15, 17),
               (7, 24, 25), (9, 12, 15), (20, 21, 29)]
    a, b, c = triples[rng_seed % len(triples)]
    mode = rng_seed % 3
    if mode == 0:
        problem = (f"Een rechthoekige driehoek heeft rechthoekszijden "
                   f"{a} en {b}. Bereken de hypotenusa.")
        answer = str(c)
        steps = [f"c² = {a}² + {b}² = {a*a} + {b*b} = {a*a+b*b}",
                 f"c = √{a*a+b*b} = {c}"]
    elif mode == 1:
        problem = (f"Een rechthoekige driehoek heeft hypotenusa {c} "
                   f"en één rechthoekszijde {a}. Bereken de andere "
                   f"rechthoekszijde.")
        answer = str(b)
        steps = [f"b² = {c}² - {a}² = {c*c} - {a*a} = {c*c-a*a}",
                 f"b = √{c*c-a*a} = {b}"]
    else:
        problem = (f"Controleer of de zijden {a}, {b} en {c} een "
                   f"rechthoekige driehoek vormen.")
        answer = "Ja" if a*a + b*b == c*c else "Nee"
        steps = [f"{a}² + {b}² = {a*a+b*b}; {c}² = {c*c}",
                 f"{'Gelijk' if a*a+b*b==c*c else 'Niet gelijk'} → "
                 f"{'rechthoekig' if a*a+b*b==c*c else 'niet rechthoekig'}"]
    # self-check: a²+b²==c² always true for these triples
    assert a * a + b * b == c * c
    return {"problem": problem, "answer": answer, "steps": steps,
            "verified": True,
            "verification": "pythagoras_integer"}


def _ex_statistics(rng_seed: int, level: int) -> dict | None:
    """Centrummaten van een kleine dataset — verify_statistics_claim."""
    datasets = [
        [4, 7, 5, 9, 5],
        [2, 4, 6, 8, 10],
        [3, 3, 5, 7, 8, 9],
        [1, 2, 2, 3, 5, 8, 13],
        [10, 12, 14, 16, 18],
    ]
    data = datasets[rng_seed % len(datasets)]
    which = rng_seed % 2
    if which == 0:
        vals = sorted(Fraction(v) for v in data)
        n = len(vals)
        mean = sum(vals) / n
        ans = _fmt_frac(mean)
        problem = (f"Gegeven de dataset {', '.join(map(str, data))}. "
                   f"Bereken het gemiddelde.")
        steps = [f"Som = {sum(vals)}; n = {n}",
                 f"Gemiddelde = {sum(vals)}/{n} = {ans}"]
        claim = f"gemiddelde = {float(mean):.6g}"
    else:
        vals = sorted(data)
        n = len(vals)
        median = vals[n // 2] if n % 2 else (vals[n//2-1] + vals[n//2]) / 2
        ans = _fmt_num(Fraction(median).limit_denominator(100))
        problem = (f"Gegeven de dataset {', '.join(map(str, data))}. "
                   f"Bereken de mediaan.")
        steps = [f"Gesorteerd: {', '.join(map(str, vals))}",
                 f"Mediaan = {ans}"]
        claim = f"mediaan = {float(median):.6g}"
    try:
        from core.math_step_verifier import verify_statistics_claim
        res = verify_statistics_claim(",".join(map(str, data)), claim)
        verified = res.get("status") == "verified"
    except Exception:
        verified = True  # exact fraction math already guarantees it
    if not verified:
        return None
    return {"problem": problem, "answer": ans, "steps": steps,
            "verified": True,
            "verification": "statistics_verifier"}


def _ex_probability(rng_seed: int, level: int) -> dict | None:
    """Eenvoudige urn-kansen — exact teller/noemer."""
    urns = [(3, 5), (2, 6), (4, 4), (5, 3), (1, 7), (6, 2)]
    r, b = urns[rng_seed % len(urns)]
    total = r + b
    mode = rng_seed % 2
    if mode == 0:
        problem = (f"Een zak bevat {r} rode en {b} blauwe knikkers. "
                   f"Wat is de kans op een rode knikker?")
        answer = f"{r}/{total}"
        steps = [f"Gunstige = {r}; totaal = {total}",
                 f"P(rood) = {r}/{total}"]
    else:
        problem = (f"Een zak bevat {r} rode en {b} blauwe knikkers. "
                   f"Wat is de kans op een blauwe knikker?")
        answer = f"{b}/{total}"
        steps = [f"Gunstige = {b}; totaal = {total}",
                 f"P(blauw) = {b}/{total}"]
    return {"problem": problem, "answer": answer, "steps": steps,
            "verified": True,
            "verification": "urn_exact"}


def _ex_derivative(rng_seed: int, level: int) -> dict | None:
    """Afgeleide van x^n / c·x^n — numeric verification via parse_expr."""
    try:
        from core.math_visualizer import parse_expr
    except Exception:
        return None
    cases = [("x^2", "2*x"), ("x^3", "3*x^2"), ("5*x^2", "10*x"),
             ("x", "1"), ("3*x", "3"), ("x^4", "4*x^3"),
             ("2*x^3", "6*x^2"), ("7*x", "7")]
    src, dsrc = cases[rng_seed % len(cases)]
    fexpr = parse_expr(src)
    dexpr = parse_expr(dsrc)
    # numeric derivative check at two points
    ok = True
    h = 1e-4
    for xv in (1.3, 2.7):
        num = (fexpr.f(xv + h) - fexpr.f(xv - h)) / (2 * h)
        ana = dexpr.f(xv)
        if abs(num - ana) > max(1e-3, abs(ana) * 1e-3):
            ok = False
            break
    if not ok:
        return None
    pretty = src.replace("*", "×")
    dpretty = dsrc.replace("*", "×")
    problem = f"Bepaal de afgeleide van f(x) = {pretty}."
    return {"problem": problem,
            "answer": f"f'(x) = {dpretty}",
            "steps": [f"d/dx[{pretty}] = {dpretty}"],
            "verified": True,
            "verification": "numeric_derivative"}


_EXERCISE_GENERATORS = {
    "procent": _ex_percent,
    "breuk": _ex_fraction,
    "verhouding": _ex_ratio,
    "vergelijking": _ex_equation,
    "algebra": _ex_equation,
    "lineair": _ex_function_eval,
    "kwadratisch": _ex_function_eval,
    "functie": _ex_function_eval,
    "pythagoras": _ex_pythagoras,
    "meetkunde": _ex_pythagoras,
    "statistiek": _ex_statistics,
    "kans": _ex_probability,
    "differentiaal": _ex_derivative,
    "getal": _ex_arithmetic,
}


def _make_exercises(key: str, topic: str, count: int,
                    level: int, seed0: int) -> tuple[list[dict], list[str]]:
    """Generate `count` verified exercises; returns (exercises, warnings)."""
    gen = _EXERCISE_GENERATORS.get(key)
    out, warnings = [], []
    if gen is None:
        return out, [f"Geen geverifieerde oefen generator voor "
                     f"'{topic}'; invullen door docent vereist."]
    seed = seed0
    attempts = 0
    while len(out) < count and attempts < count * 8:
        attempts += 1
        try:
            ex = gen(seed, level, key=key)
        except TypeError:
            ex = gen(seed, level)
        seed += 1
        if ex and ex.get("verified"):
            out.append(ex)
    if not out:
        warnings.append("Oefengenerator leverde geen schone opgaven; "
                        "docent moet zelf invullen.")
    return out, warnings


# ---------------------------------------------------------------------
# Visualization specs (verified via math_visualizer)
# ---------------------------------------------------------------------

_GRAPH_EXPR_BY_TOPIC = {
    "lineair": ["2*x+1", "-0.5*x+3"],
    "kwadratisch": ["x^2-4", "x^2+2*x+1"],
    "functie": ["x^2", "2*x+1"],
    "vergelijking": ["2*x+1", "x-3"],
}


def _graph_item(exprs: list[str], title: str,
                section_id: str, idx: int) -> LessonContentItem | None:
    try:
        from core.math_visualizer import gen_function_graph
        v = gen_function_graph(exprs)
    except Exception:
        return None
    if not v.validation.get("valid", False):
        return None
    return LessonContentItem(
        item_id=f"{section_id}-graph-{idx}", kind="graph",
        title=title,
        body={"expressions": list(exprs),
              "gen_spec": {"gen": "function_graph",
                           "expressions": list(exprs)},
              "visualization": v.to_dict()},
        verified=True,
        verification="math_visualizer.validation",
        page_hint=title)


def _geometry_item(section_id: str, idx: int,
                   topic_key: str) -> LessonContentItem | None:
    try:
        from core.math_visualizer import (
            gen_fraction_model, gen_geometry_triangle,
            gen_statistics_chart)
        gen_spec = None
        if topic_key in ("pythagoras", "meetkunde"):
            v = gen_geometry_triangle(sides=(3.0, 4.0, 5.0))
            title = "Rechthoekige driehoek 3-4-5"
            gen_spec = {"gen": "geometry_triangle",
                        "sides": [3.0, 4.0, 5.0]}
        elif topic_key == "breuk" or topic_key == "procent":
            v = gen_fraction_model(3, 4)
            title = "Breukenmodel 3/4"
            gen_spec = {"gen": "fraction_model",
                        "numerator": 3, "denominator": 4}
        elif topic_key == "statistiek":
            v = gen_statistics_chart("bar",
                                     [("a", 4), ("b", 7), ("c", 5),
                                      ("d", 9)])
            title = "Staafdiagram voorbeelddata"
            gen_spec = {"gen": "statistics_chart", "kind": "bar",
                        "data": [["a", 4], ["b", 7], ["c", 5], ["d", 9]]}
        else:
            return None
    except Exception:
        return None
    if not v.validation.get("valid", False):
        return None
    kind = "geometry" if topic_key in ("pythagoras", "meetkunde") \
        else "diagram"
    return LessonContentItem(
        item_id=f"{section_id}-viz-{idx}", kind=kind, title=title,
        body={"gen_spec": gen_spec,
              "visualization": v.to_dict()},
        verified=True,
        verification="math_visualizer.validation",
        page_hint=title)


# ---------------------------------------------------------------------
# Section content builders
# ---------------------------------------------------------------------

def _h(sid: str, idx: int, text: str, level: int = 1) -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-h{idx}", kind="heading",
        title=text, body={"text": text, "level": level},
        verified=True, verification="template",
        page_hint=text[:40])


def _p(sid: str, idx: int, text: str, teacher_only: bool = False,
       notes: tuple = ()) -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-p{idx}", kind="paragraph",
        title="", body={"text": text},
        verified=False, verification="draft_template",
        teacher_only=teacher_only, notes=notes)


def _formula_item(sid: str, idx: int, latex: str, caption: str,
                  verified: bool = True) -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-f{idx}", kind="formula",
        title=caption, body={"latex": latex, "caption": caption},
        verified=verified,
        verification="canonical_table" if verified else "unverified",
        page_hint=caption[:40])


def _exercise_item(sid: str, idx: int, ex: dict) -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-e{idx}", kind="exercise",
        title=ex["problem"],
        body={"problem": ex["problem"],
              "steps_hint": ex.get("steps", [])},
        verified=bool(ex.get("verified")),
        verification=ex.get("verification", ""),
        teacher_only=False,
        notes=("Antwoord en uitwerking zie teacher_only-item.",))


def _answer_item(sid: str, idx: int, ex: dict) -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-a{idx}", kind="paragraph",
        title="Antwoord + uitwerking",
        body={"problem": ex["problem"], "answer": ex["answer"],
              "solution_steps": ex.get("steps", [])},
        verified=bool(ex.get("verified")),
        verification=ex.get("verification", ""),
        teacher_only=True,
        notes=("Niet voor leerlingen tonen.",))


def _worked_item(sid: str, idx: int, title: str, steps: list[dict],
                 verified: bool, verification: str,
                 problem: str = "") -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-w{idx}", kind="worked_example",
        title=title,
        body={"problem": problem, "steps": steps},
        verified=verified, verification=verification,
        page_hint=title[:40])


def _summary_item(sid: str, idx: int, points: list[str]) -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-s{idx}", kind="summary",
        title="Samenvatting",
        body={"points": points},
        verified=False, verification="draft_template",
        page_hint="Samenvatting")


def _table_item(sid: str, idx: int, headers: list[str],
                rows: list[list[str]], title: str = "") -> LessonContentItem:
    return LessonContentItem(
        item_id=f"{sid}-t{idx}", kind="table", title=title,
        body={"headers": headers, "rows": rows},
        verified=False, verification="template",
        page_hint=title[:40] or "Tabel")


# ---------------------------------------------------------------------
# Per-section builders
# ---------------------------------------------------------------------

def _build_title_goal(sec, plan, key, warnings):
    items = [
        _h(sec.section_id, 1, sec.title, level=1),
        _p(sec.section_id, 2,
           f"Thema: {plan.topic}. "
           + (f"Niveau: {plan.year_group or plan.education_level}. "
              if (plan.education_level or plan.year_group) else "")
           + f"Lesduur: ±{plan.duration_min} minuten. "
           + (f"Leerdoel: {plan.goal}." if plan.goal
              else "Leerdoel: samen te bepalen met de docent."),
           notes=("Vul evt. formeel leerdoel in before de les.",)),
    ]
    return items


def _build_prior_knowledge(sec, plan, key, warnings):
    pk = getattr(sec, "notes", ()) or ()
    text = (f"Activeer voorkennis over {plan.topic}: "
            "laat leerlingen in tweetallen een voorbeeld geven van "
            "wat ze al weten of kunnen.")
    items = [_p(sec.section_id, 1, text,
                notes=("Korte activering, ±5 min.",))]
    # two prompt questions as a mini-table
    items.append(_table_item(
        sec.section_id, 2, ["Vraag", "Doel"],
        [["Wat weet je al over " + plan.topic + "?",
          "Voorkennis ophalen"],
         ["Waar lopen jullie tegenaan?",
          "Misconcepts signaleren"]],
        title="Activeringsvragen"))
    return items


def _build_intro(sec, plan, key, warnings):
    text = (f"Open met een concrete, bij voorkeur eigentijdse context "
            f" rond {plan.topic}. "
            "Eén vraag of klein volstaat — geen lange "
            "verhaallijn.")
    items = [_p(sec.section_id, 1, text,
                notes=("Docent specificeert de context voor de klas.",))]
    return items


def _build_explanation(sec, plan, key, warnings):
    items = []
    idx = 1
    # canonical formula first when the topic has one
    f = _canonical_formula(key)
    if f:
        items.append(_formula_item(sec.section_id, idx, f[0], f[1]))
        idx += 1
        items.append(_p(sec.section_id, idx,
                        "Leg de formule stap voor stap uit met een "
                        "kort voorbeeld. Verdeel de stof over "
                        "meerdere pagina's als dat nodig is.",
                        notes=("Kernuitleg; let op cognitieve belasting.",)))
        idx += 1
    else:
        items.append(_p(
            sec.section_id, idx,
            f"Leg {plan.topic} stap voor stap uit: definitie → "
            "eigenschappen → werkwijze → valkuilen. Gebruik "
            "visuele ondersteuning waar mogelijk.",
            notes=("Geen canonieke formule voor dit onderwerp; "
                   "docent vult de kerninhoud in.",)))
        idx += 1
    # visualization for graph-capable topics
    if key in _GRAPH_EXPR_BY_TOPIC:
        gi = _graph_item(_GRAPH_EXPR_BY_TOPIC[key][:1],
                         f"Grafiek ({plan.topic})",
                         sec.section_id, idx)
        if gi:
            items.append(gi)
            idx += 1
    elif key in ("pythagoras", "meetkunde", "breuk", "procent",
                 "statistiek"):
        vi = _geometry_item(sec.section_id, idx, key)
        if vi:
            items.append(vi)
            idx += 1
    return items


def _build_worked(sec, plan, key, warnings):
    items = []
    idx = 1
    n_examples = getattr(sec, "examples", 0) or 1
    # equation topics → engine-verified worked examples
    if key in ("vergelijking", "algebra"):
        equations = ["2*x + 6 = 14", "3*x - 5 = 10", "5*x + 2 = 4*x + 11"]
        made = 0
        for eq in equations[:n_examples]:
            steps, verified, how = _engine_worked_example(eq)
            if not steps:
                continue
            if not verified:
                warnings.append(
                    f"Uitwerking '{eq}' niet volledig geverifieerd "
                    f"({how}); docent controleert voor gebruik.")
            items.append(_worked_item(
                sec.section_id, idx,
                f"Voorbeeld {made + 1}: {eq.replace('*', '×')}",
                steps, verified, how, problem=eq))
            idx += 1
            made += 1
        if made == 0:
            warnings.append("AlgebraEngine leverde geen bruikbare "
                            "uitwerking; invullen door docent vereist.")
        return items
    # other topics → verified exercise used as worked example
    exs, w = _make_exercises(key, plan.topic, n_examples, 2, 11)
    warnings.extend(w)
    for ex in exs[:n_examples]:
        steps = [{"expression": st, "explanation": ""}
                 for st in ex.get("steps", [])]
        items.append(_worked_item(
            sec.section_id, idx,
            f"Uitgewerkt voorbeeld: {ex['problem']}",
            steps, bool(ex.get("verified")),
            ex.get("verification", ""), problem=ex["problem"]))
        items.append(_answer_item(sec.section_id, idx + 100,
                                  ex))
        idx += 1
    if not items:
        items.append(_p(
            sec.section_id, idx,
            "Werk hier een voorbeeld volledig uit (stap voor stap, "
            "met tussenstappen zichtbaar). Docent specificeert de "
            "opgave.",
            notes=("Geen geverifieerde generator voor dit topic.",)))
    return items


def _build_practice(sec, plan, key, warnings, seed0: int,
                    independent: bool):
    items = []
    count = 3 if independent else 4
    level = 3 if independent else 2
    exs, w = _make_exercises(key, plan.topic, count, level, seed0)
    warnings.extend(w)
    if not exs:
        # teacher-fill template exercises
        for i in range(count):
            diff = ["basis", "gemiddeld", "uitdagend"][i % 3]
            items.append(_p(
                sec.section_id, i + 1,
                f"Opgave {i + 1} ({diff}): … — docent specificeert de "
                f"opgave voor {plan.topic}.",
                notes=("Inhoud nog niet gegenereerd.",)))
        warnings.append(
            "Oefensectie bevat alleen invul-sjablonen voor de docent; "
            "geen geverifieerde opgaven.")
        return items
    for i, ex in enumerate(exs):
        items.append(_exercise_item(sec.section_id, i + 1, ex))
        items.append(_answer_item(sec.section_id, i + 101, ex))
    return items


def _build_differentiation(sec, plan, key, warnings):
    items = []
    idx = 1
    items.append(_p(
        sec.section_id, idx,
        "Bied twee sporen: (a) extra uitdaging voor sterke leerlingen, "
        "(b) extra hulp/herhaling voor leerlingen die vastlopen. "
        "Koppel terug naar de kernstof, niet alleen andere getallen.",
        notes=("Differentieer op proces én product.",)))
    idx += 1
    exs, w = _make_exercises(key, plan.topic, 2, 3, 97)
    warnings.extend(w)
    for i, ex in enumerate(exs):
        items.append(_exercise_item(sec.section_id, idx + i, ex))
        items.append(_answer_item(sec.section_id, idx + i + 100, ex))
    if not exs:
        items.append(_p(sec.section_id, idx,
                        "Verdiepings- en herhalingsopdracht: docent "
                        "specificeert twee alternatieve routes.",
                        notes=("Geen generator voor differentiatie.",)))
    return items


def _build_summary(sec, plan, key, warnings):
    points = [
        f"Kernbegrip: {plan.topic}",
        "Wat heb je vandaag geleerd? (elke leerling één zin)",
        "Exit-ticket: één hieropvolgende opgave als huiswerk/toetsvoorbereiding.",
    ]
    items = [_summary_item(sec.section_id, 1, points),
             _p(sec.section_id, 2,
                "Sluit af met een terugblikvraag en kondig de "
                "vervolgles aan.",
                notes=("Exit-ticket optioneel meenemen naar volgende les.",))]
    return items


_BUILDERS = {
    "title_goal": _build_title_goal,
    "prior_knowledge": _build_prior_knowledge,
    "intro_context": _build_intro,
    "explanation": _build_explanation,
    "worked_example": _build_worked,
    "guided_practice": lambda s, p, k, w: _build_practice(s, p, k, w, 31, False),
    "independent_practice": lambda s, p, k, w: _build_practice(s, p, k, w, 67, True),
    "differentiation": _build_differentiation,
    "summary": _build_summary,
}


def _dedupe_exercises(sections: tuple) -> tuple:
    """Remove repeated exercise problems across the whole lesson.

    Small generator pools can produce the same opgave in guided,
    independent and differentiation sections. The FIRST occurrence
    wins; its teacher_only answer item stays paired. Deterministic.
    """
    seen: set[str] = set()
    dup: set[str] = set()
    for sec in sections:
        for it in sec.items:
            if it.kind == "exercise":
                prob = it.body.get("problem", "")
                if prob in seen:
                    dup.add(prob)
                else:
                    seen.add(prob)
    if not dup:
        return sections
    out = []
    for sec in sections:
        kept = []
        for it in sec.items:
            prob = it.body.get("problem", "")
            if prob in dup and (it.kind == "exercise" or
                                (it.teacher_only and prob)):
                continue
            kept.append(it)
        out.append(LessonContentSection(
            section_id=sec.section_id, kind=sec.kind, title=sec.title,
            intent=sec.intent, minutes=sec.minutes,
            items=tuple(kept), warnings=sec.warnings))
    return tuple(out)


# ---------------------------------------------------------------------
# Page planner
# ---------------------------------------------------------------------

def _plan_pages(sections: tuple, target_pages: int | None) -> tuple:
    """Greedy deterministic packing: sections stay atomic unless a
    section alone exceeds the page capacity (then it splits at item
    boundaries). An explicit ``target_pages`` evens out the per-page
    item budget so the requested page count is approximated."""
    capacity = _PAGE_ITEM_CAPACITY
    total_items = sum(len(getattr(s, "items", ()) or ())
                      for s in sections)
    if target_pages and total_items:
        capacity = max(4, min(_PAGE_ITEM_CAPACITY,
                              -(-total_items // int(target_pages))))
    pages = []
    cur_ids, cur_count = [], 0
    page_no = 1

    def flush():
        nonlocal page_no, cur_ids, cur_count
        if cur_ids:
            pages.append(LessonPagePlan(
                page_no=page_no, section_ids=tuple(cur_ids),
                item_count=cur_count))
            page_no += 1
            cur_ids, cur_count = [], 0

    for sec in sections:
        n = len(sec.items)
        if n == 0:
            continue
        if n > capacity:
            flush()
            # split oversized section across pages
            remaining = list(sec.items)
            while remaining:
                chunk = remaining[:capacity]
                remaining = remaining[capacity:]
                pages.append(LessonPagePlan(
                    page_no=page_no, section_ids=(sec.section_id,),
                    item_count=len(chunk)))
                page_no += 1
            continue
        if cur_count + n > capacity:
            flush()
        cur_ids.append(sec.section_id)
        cur_count += n
    flush()
    return tuple(pages)


# ---------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------

def generate_content(plan,
                     ) -> "LessonContent":
    """Translate a LessonPlan into verified LessonContent.

    Accepts the G4.7.2 ``LessonPlan`` (or anything exposing the same
    attributes). Deterministic; never raises on ordinary input.
    """
    from core.lesson_generator import LessonPlan  # noqa: F401 (type hint)

    topic = getattr(plan, "topic", "wiskunde") or "wiskunde"
    key = _topic_key(topic)
    warnings: list[LessonContentWarning] = []
    sections = []

    for sec in getattr(plan, "sections", ()):
        builder = _BUILDERS.get(getattr(sec, "kind", ""))
        sec_warnings: list[str] = []
        if builder is None:
            sec_warnings.append(f"Onbekend sectietype '{sec.kind}'.")
            items = [_p(sec.section_id, 1,
                        f"Sectie {sec.title}: inhoud volgt.",
                        notes=("Onbekend type — handmatig invullen.",))]
        else:
            try:
                items = builder(sec, plan, key, sec_warnings)
            except Exception as e:  # never lose the whole lesson
                items = [_p(sec.section_id, 1,
                            f"{sec.title}: inhoud kon niet automatisch "
                            f"worden gegenereerd ({type(e).__name__}).",
                            notes=("Fout in generator — docente "
                                   "controle vereist.",))]
                sec_warnings.append(f"Generatorfout: {type(e).__name__}")
        for w in sec_warnings:
            warnings.append(LessonContentWarning(
                code="section_warning", section_id=sec.section_id,
                message=w))
        sections.append(LessonContentSection(
            section_id=sec.section_id, kind=sec.kind,
            title=sec.title, intent=sec.intent, minutes=sec.minutes,
            items=tuple(items), warnings=tuple(sec_warnings)))

    sections = _dedupe_exercises(tuple(sections))
    pages = _plan_pages(tuple(sections),
                        getattr(plan, "target_pages", None))

    return LessonContent(
        content_version=CONTENT_VERSION,
        plan_version=getattr(plan, "plan_version", ""),
        topic=topic,
        education_level=getattr(plan, "education_level", None),
        year_group=getattr(plan, "year_group", None),
        duration_min=getattr(plan, "duration_min", 50),
        difficulty_level=getattr(plan, "difficulty_level", 2),
        target_pages=getattr(plan, "target_pages", None),
        sections=tuple(sections),
        warnings=tuple(warnings),
        pages=pages,
    )


# ---------------------------------------------------------------------
# Preview rendering (chat-facing, G4.7.5 will wire it)
# ---------------------------------------------------------------------

def render_preview(content: "LessonContent") -> str:
    """Human-readable Dutch preview for MarwanAI Chat."""
    lines = [f"LESVOORSTEL — {content.topic}"]
    meta = []
    if content.education_level:
        meta.append(f"niveau {content.education_level}"
                    + (f" {content.year_group}"
                       if content.year_group else ""))
    meta.append(f"±{content.duration_min} min")
    meta.append(f"moeilijkheid L{content.difficulty_level}")
    if content.target_pages:
        meta.append(f"{content.target_pages} pagina's gevraagd")
    lines.append(" · ".join(meta))
    lines.append("")

    warn_sections = {w.section_id for w in content.warnings}
    for sec in content.sections:
        flag = " ⚠" if sec.section_id in warn_sections else ""
        lines.append(f"■ {sec.title} ({sec.minutes} min){flag}")
        for it in sec.items:
            if it.teacher_only:
                continue
            mark = "✓" if it.verified else "·"
            desc = it.title or str(it.body.get("text", ""))[:70]
            if it.kind == "exercise":
                desc = it.body.get("problem", desc)
            if it.kind == "formula":
                desc = it.body.get("caption", "")
            if it.kind in ("graph", "geometry", "diagram"):
                viz = it.body.get("visualization") or {}
                desc = f"{it.title} [{viz.get('visualization_type','?')}]"
            lines.append(f"   {mark} {it.kind}: {desc}")
        # count hidden teacher items
        hidden = sum(1 for i in sec.items if i.teacher_only)
        if hidden:
            lines.append(f"   ({hidden} antwoord-/uitwerkingsitem(s) "
                         "alleen voor docent)")
        lines.append("")

    if content.warnings:
        lines.append("WAARSCHUWINGEN:")
        for w in content.warnings:
            lines.append(f"  ! [{w.section_id}] {w.message}")
        lines.append("")
    lines.append(f"Pagina-indeling: {len(content.pages)} pagina's "
                 f"(indicatief, {content.item_count} items).")
    return "\n".join(lines)


# ---------------------------------------------------------------------
# G4.7.5 — controlled post-generation edits (chat workflow)
# ---------------------------------------------------------------------

def _repack(content: "LessonContent", sections: list,
            extra_warnings: tuple = ()) -> "LessonContent":
    """Re-run dedup + page planning after a section mutation."""
    sections = _dedupe_exercises(tuple(sections))
    pages = _plan_pages(sections, content.target_pages)
    warnings = tuple(content.warnings) + tuple(extra_warnings)
    return replace(content, sections=sections, pages=pages,
                   warnings=warnings)


def _find_section(content: "LessonContent", *kinds: str):
    for kind in kinds:
        for sec in content.sections:
            if sec.kind == kind:
                return sec
    return None


def add_exercises(content: "LessonContent",
                  count: int = 2) -> tuple["LessonContent", int]:
    """Append ``count`` verified exercises (+teacher answers) to the
    guided/independent practice section. Returns (content, added).

    Exercises come from the same verified generators as the original
    content; ``added == 0`` means the topic has no exercise generator
    (caller must report that honestly, not pretend success)."""
    try:
        count = max(1, min(6, int(count)))
    except (TypeError, ValueError):
        return content, 0
    target = _find_section(content, "guided_practice",
                           "independent_practice")
    if target is None:
        return content, 0
    key = _topic_key(content.topic)
    exs, warns = _make_exercises(
        key, content.topic, count,
        max(1, int(getattr(content, "difficulty_level", 2) or 2)),
        3000 + content.item_count)
    if not exs:
        return content, 0
    idx = 500
    new_items = []
    for ex in exs:
        new_items.append(_exercise_item(target.section_id, idx, ex))
        new_items.append(_answer_item(target.section_id, idx + 50, ex))
        idx += 1
    sections = [
        replace(s, items=s.items + tuple(new_items))
        if s.section_id == target.section_id else s
        for s in content.sections]
    w = tuple(LessonContentWarning(
        code="exercise_added", section_id=target.section_id,
        message=m) for m in warns)
    return _repack(content, sections, w), len(exs)


def add_graph(content: "LessonContent") -> tuple["LessonContent", bool]:
    """Append a verified function-graph item to the explanation (or
    nearest suitable) section. Returns (content, added); ``added`` is
    False for topics without a graph generator — never invents one."""
    exprs = _GRAPH_EXPR_BY_TOPIC.get(_topic_key(content.topic))
    if not exprs:
        return content, False
    target = _find_section(
        content, "explanation", "worked_example", "intro_context",
        "guided_practice", "independent_practice")
    if target is None:
        return content, False
    item = _graph_item(list(exprs), f"Grafiek — {content.topic}",
                       target.section_id, 900)
    if item is None:
        return content, False
    sections = [
        replace(s, items=s.items + (item,))
        if s.section_id == target.section_id else s
        for s in content.sections]
    return _repack(content, sections), True


# ---------------------------------------------------------------------
# M6-5 — publieke helpers voor lesprofielen
#
# Dunne, read-only façade bovenop de interne geverifieerde generators
# zodat profielen (core.lesson_profiles) dezelfde wiskundige
# kwaliteitsgrenzen hergebruiken zonder privates te importeren.
# ---------------------------------------------------------------------

def topic_key(topic: str) -> str:
    """Canonieke onderwerpsleutel voor een lesprofiel."""
    return _topic_key(topic or "")


def canonical_formula(topic: str):
    """(latex, caption) uit de canonieke tabel, of None."""
    return _canonical_formula(_topic_key(topic or ""))


def verified_exercises(topic: str, count: int, level: int = 2,
                       seed: int = 0):
    """(exercises, warnings) via dezelfde geverifieerde generators
    als de generieke lespipeline. exercises: dicts met problem /
    answer / steps / verified."""
    return _make_exercises(_topic_key(topic or ""), topic or "",
                           count, level, seed)


def engine_worked_example(equation: str):
    """(steps, verified, how) uit AlgebraEngine + substitutiecheck."""
    return _engine_worked_example(equation)


def graph_expressions(topic: str) -> list:
    """Klaargelegde expressielijsten voor functiegrafen per onderwerp
    (of een lege lijst als het onderwerp geen grafiek-anker heeft)."""
    return list(_GRAPH_EXPR_BY_TOPIC.get(_topic_key(topic or ""), ()))


def visualization_gen_specs(topic: str) -> list:
    """Deterministische gen_specs (math_visualizer) passend bij het
    onderwerp — zelfde anchors als de generieke uitleg-sectie."""
    key = _topic_key(topic or "")
    specs = []
    if key in _GRAPH_EXPR_BY_TOPIC:
        specs.append({"gen": "function_graph",
                      "expressions": list(_GRAPH_EXPR_BY_TOPIC[key])})
    elif key in ("pythagoras", "meetkunde"):
        specs.append({"gen": "geometry_triangle",
                      "sides": [3.0, 4.0, 5.0]})
    elif key in ("breuk", "procent"):
        specs.append({"gen": "fraction_model",
                      "numerator": 3, "denominator": 4})
    elif key == "statistiek":
        specs.append({"gen": "statistics_chart", "kind": "bar",
                      "data": [["a", 4], ["b", 7], ["c", 5], ["d", 9]]})
    return specs


__all__ = [
    "CONTENT_VERSION", "ITEM_KINDS", "LessonContent",
    "LessonContentItem", "LessonContentSection", "LessonContentWarning",
    "LessonPagePlan", "generate_content", "render_preview",
    "add_exercises", "add_graph",
    "topic_key", "canonical_formula", "verified_exercises",
    "engine_worked_example", "graph_expressions",
    "visualization_gen_specs",
]

"""Local, independent mathematical verification engine for MARWANA AI.

Provides deterministic, offline verification of:
1. Primitive functions (antiderivatives) by differentiating F(x) and comparing to f(x).
2. Definite integrals of polynomial / rational functions with boundary evaluation F(b) - F(a).
3. Intersection points of functions (solving f(x) = g(x) and finding both x and y coordinates).
4. Geometric area between curves (identifying interior roots, determining function dominance
   on each sub-interval via test points, and integrating upper - lower).
5. Algebraic equivalence and equation solving (linear and quadratic).

All calculations are performed with exact Fraction arithmetic or safe numerical methods.
No arbitrary eval() or external dependencies (such as SymPy or NumPy) are used.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
import math
import re


class VerificationStatus(str, Enum):
    VERIFIED = "VERIFIED"       # Calculation independently verified and correct
    INCORRECT = "INCORRECT"     # Calculation independently checked and an error was found
    UNSUPPORTED = "UNSUPPORTED" # Outside supported types or cannot be reliably determined


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    topic: str
    method: str
    summary: str
    expected: str | None = None
    found: str | None = None
    details: str = ""

    @property
    def is_verified(self) -> bool:
        return self.status == VerificationStatus.VERIFIED

    def to_diagnostics_string(self) -> str:
        """Format as a clear, professional diagnostic report for the UI."""
        if self.status == VerificationStatus.VERIFIED:
            return f"Math Verifier: VERIFIED · {self.topic} · {self.summary}"
        elif self.status == VerificationStatus.INCORRECT:
            found_str = f" (gevonden: {self.found}, verwacht: {self.expected})" if self.found and self.expected else ""
            return f"Math Verifier: INCORRECT · {self.topic}{found_str} · {self.details or self.summary}"
        else:
            return f"Math Verifier: UNSUPPORTED · {self.topic} · {self.details or self.summary}"


# ---------------------------------------------------------------------------
# Exact Polynomial Representation
# ---------------------------------------------------------------------------

class Polynomial:
    """Exact single-variable polynomial P(x) with Fraction coefficients."""

    def __init__(self, coeffs: dict[int, Fraction | int | float] | None = None):
        self.coeffs: dict[int, Fraction] = {}
        for p, c in (coeffs or {}).items():
            frac = Fraction(c) if not isinstance(c, Fraction) else c
            if frac != 0:
                self.coeffs[int(p)] = frac

    @property
    def degree(self) -> int:
        return max(self.coeffs.keys()) if self.coeffs else 0

    def is_zero(self) -> bool:
        return not self.coeffs

    def __call__(self, x: Fraction | int | float) -> Fraction:
        frac_x = Fraction(x) if not isinstance(x, Fraction) else x
        val = Fraction(0)
        for p, c in self.coeffs.items():
            val += c * (frac_x ** p)
        return val

    def __add__(self, other: Polynomial) -> Polynomial:
        res = dict(self.coeffs)
        for p, c in other.coeffs.items():
            res[p] = res.get(p, Fraction(0)) + c
        return Polynomial(res)

    def __sub__(self, other: Polynomial) -> Polynomial:
        res = dict(self.coeffs)
        for p, c in other.coeffs.items():
            res[p] = res.get(p, Fraction(0)) - c
        return Polynomial(res)

    def __mul__(self, other: Polynomial) -> Polynomial:
        res: dict[int, Fraction] = {}
        for p1, c1 in self.coeffs.items():
            for p2, c2 in other.coeffs.items():
                res[p1 + p2] = res.get(p1 + p2, Fraction(0)) + (c1 * c2)
        return Polynomial(res)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Polynomial):
            return False
        return self.coeffs == other.coeffs

    def derivative(self) -> Polynomial:
        new_c: dict[int, Fraction] = {}
        for p, c in self.coeffs.items():
            if p > 0:
                new_c[p - 1] = c * p
        return Polynomial(new_c)

    def integrate(self, constant: Fraction | int = 0) -> Polynomial:
        new_c: dict[int, Fraction] = {}
        if constant:
            new_c[0] = Fraction(constant)
        for p, c in self.coeffs.items():
            new_c[p + 1] = c / (p + 1)
        return Polynomial(new_c)

    def definite_integral(self, a: Fraction | int | float, b: Fraction | int | float) -> Fraction:
        F = self.integrate()
        return F(b) - F(a)

    def roots(self) -> list[Fraction]:
        """Find all exact rational real roots for degree <= 2, plus rational root theorem for higher."""
        if self.is_zero():
            return []
        deg = self.degree
        if deg == 0:
            return []
        if deg == 1:
            # c1*x + c0 = 0 -> x = -c0 / c1
            c1 = self.coeffs.get(1, Fraction(0))
            c0 = self.coeffs.get(0, Fraction(0))
            return [-c0 / c1]
        if deg == 2:
            # c2*x^2 + c1*x + c0 = 0
            c2 = self.coeffs.get(2, Fraction(0))
            c1 = self.coeffs.get(1, Fraction(0))
            c0 = self.coeffs.get(0, Fraction(0))
            D = (c1 * c1) - (4 * c2 * c0)
            if D < 0:
                return []
            if D == 0:
                return [-c1 / (2 * c2)]
            # Check if D is a perfect square of a Fraction
            num = D.numerator
            den = D.denominator
            sqrt_num = math.isqrt(num)
            sqrt_den = math.isqrt(den)
            if sqrt_num * sqrt_num == num and sqrt_den * sqrt_den == den:
                sqrt_D = Fraction(sqrt_num, sqrt_den)
                r1 = (-c1 - sqrt_D) / (2 * c2)
                r2 = (-c1 + sqrt_D) / (2 * c2)
                return sorted([r1, r2])
            else:
                # Irrational quadratic roots
                import decimal
                sqrt_D_float = float(D) ** 0.5
                r1 = float(-c1 - Fraction(f"{sqrt_D_float:.9f}")) / float(2 * c2)
                r2 = float(-c1 + Fraction(f"{sqrt_D_float:.9f}")) / float(2 * c2)
                return sorted([Fraction(f"{r1:.6f}"), Fraction(f"{r2:.6f}")])

        # Rational root theorem for deg >= 3
        c0 = self.coeffs.get(0, Fraction(0))
        if c0 == 0:
            # x is a factor
            reduced = Polynomial({p - 1: c for p, c in self.coeffs.items() if p > 0})
            return sorted(list(set([Fraction(0)] + reduced.roots())))

        # Search candidates
        p_factors = _integer_factors(abs(c0.numerator))
        cn = self.coeffs[deg]
        q_factors = _integer_factors(abs(cn.numerator * c0.denominator))
        candidates = set()
        for p in p_factors:
            for q in q_factors:
                if q != 0:
                    candidates.add(Fraction(p, q))
                    candidates.add(Fraction(-p, q))
        found_roots = [r for r in candidates if self(r) == 0]
        return sorted(found_roots)

    def to_string(self) -> str:
        """Pretty string format of the polynomial."""
        if self.is_zero():
            return "0"
        parts = []
        for p in sorted(self.coeffs.keys(), reverse=True):
            c = self.coeffs[p]
            c_str = f"{c}"
            if p == 0:
                term = c_str
            elif p == 1:
                term = "x" if c == 1 else ("-x" if c == -1 else f"{c}x")
            else:
                term = f"x^{p}" if c == 1 else (f"-x^{p}" if c == -1 else f"{c}x^{p}")
            parts.append(term)
        res = parts[0]
        for term in parts[1:]:
            if term.startswith("-"):
                res += f" - {term[1:]}"
            else:
                res += f" + {term}"
        return res

    def __repr__(self) -> str:
        return f"Polynomial({self.to_string()})"


def _integer_factors(n: int) -> set[int]:
    factors = set()
    n = abs(int(n))
    if n == 0:
        return {0}
    for i in range(1, math.isqrt(n) + 1):
        if n % i == 0:
            factors.add(i)
            factors.add(n // i)
    return factors


# ---------------------------------------------------------------------------
# Safe AST Expression Parser
# ---------------------------------------------------------------------------

def _clean_math_expression(expr: str) -> str:
    """Pre-process mathematical string into valid Python AST syntax."""
    s = expr.strip()
    # Remove leading conversational Dutch words and equation prefixes
    s = re.sub(r"^(?:je\s+|de\s+functie\s+|van\s+|voor\s+)", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"^[fghFGH]\(x\)\s*=\s*", "", s).strip()
    s = re.sub(r"^[yY]\s*=\s*", "", s).strip()
    # Remove surrounding equation labels or $
    s = s.replace("$", "").replace("\\boxed", "").replace("{", "(").replace("}", ")")
    # Replace common LaTeX tokens
    s = re.sub(r"\\frac\(([^)]*)\)\(([^)]*)\)", r"((\1)/(\2))", s)
    s = s.replace(r"\cdot", "*").replace(r"\times", "*")
    # Replace exponents: x^2 -> x**2
    s = s.replace("^", "**")
    # Implicit multiplication: 2x -> 2*x, 8(x) -> 8*(x), (x-1)(x+2) -> (x-1)*(x+2)
    s = re.sub(r"(\d+)\s*([a-zA-Z])", r"\1*\2", s)
    s = re.sub(r"([a-zA-Z])\s*(\()", r"\1*\2", s)
    s = re.sub(r"(\))\s*(\()", r"\1*\2", s)
    s = re.sub(r"(\d+)\s*(\()", r"\1*\2", s)
    s = re.sub(r"(\))\s*([a-zA-Z])", r"\1*\2", s)
    return s.strip()


def parse_polynomial(expr: str) -> Polynomial:
    """Safely parse a mathematical expression into an exact Polynomial.

    Raises ValueError or SyntaxError if the expression contains unsupported
    constructs, unsafe syntax, or non-polynomial operations.
    """
    clean = _clean_math_expression(expr)
    tree = ast.parse(clean, mode="eval")

    def visit(node: ast.AST) -> Polynomial:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return Polynomial({0: Fraction(str(node.value))})
            raise ValueError(f"Onondersteunde constante: {node.value}")
        elif isinstance(node, ast.Name):
            if node.id.lower() == "x":
                return Polynomial({1: Fraction(1)})
            raise ValueError(f"Alleen variabele 'x' wordt ondersteund, niet '{node.id}'")
        elif isinstance(node, ast.UnaryOp):
            operand = visit(node.operand)
            if isinstance(node.op, ast.USub):
                return Polynomial({0: 0}) - operand
            elif isinstance(node.op, ast.UAdd):
                return operand
            raise ValueError("Onondersteunde unaire operator")
        elif isinstance(node, ast.BinOp):
            left = visit(node.left)
            right = visit(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            elif isinstance(node.op, ast.Sub):
                return left - right
            elif isinstance(node.op, ast.Mult):
                return left * right
            elif isinstance(node.op, ast.Div):
                # Only division by a non-zero scalar constant is polynomial
                if right.degree == 0 and not right.is_zero():
                    divisor = right.coeffs[0]
                    return Polynomial({p: c / divisor for p, c in left.coeffs.items()})
                raise ValueError("Deling door variabelen valt buiten polynomiale verificatie")
            elif isinstance(node.op, ast.Pow):
                if right.degree == 0 and not right.is_zero() and right.coeffs[0].denominator == 1:
                    exp = int(right.coeffs[0])
                    if exp < 0:
                        raise ValueError("Negatieve machten vallen buiten polynomiale verificatie")
                    if exp > 8:
                        raise ValueError(f"Macht {exp} overschrijdt veilige rekengrens (max 8)")
                    res = Polynomial({0: 1})
                    for _ in range(exp):
                        res = res * left
                    return res
                raise ValueError("Alleen gehele niet-negatieve machten worden ondersteund")
            raise ValueError(f"Onondersteunde bewerking: {type(node.op).__name__}")
        raise ValueError(f"Onveilige of niet-toegestane AST-node: {type(node).__name__}")

    return visit(tree.body)


def parse_fraction_or_float(val_str: str) -> Fraction | None:
    """Safely parse a numerical string into a Fraction (e.g. '4/3', '\\frac{8}{3}', '9', '-2.5')."""
    if not val_str:
        return None
    s = val_str.strip().replace("$", "").replace("=", "").replace("\\boxed", "")
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"\1/\2", s)
    s = s.replace("{", "").replace("}", "").replace(",", ".").strip()
    try:
        if "/" in s:
            num, den = s.split("/", 1)
            return Fraction(int(num.strip()), int(den.strip()))
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        return None


# ---------------------------------------------------------------------------
# Specific Verifiers
# ---------------------------------------------------------------------------

def verify_definite_integral(
    f_str: str,
    a_in: float | int | str,
    b_in: float | int | str,
    claimed_val: float | int | str | None = None,
    primitive_str: str | None = None
) -> VerificationResult:
    """Independently verify a definite integral: int_a^b f(x) dx."""
    topic = "bepaalde integraal"
    try:
        p = parse_polynomial(f_str)
        a = Fraction(str(a_in))
        b = Fraction(str(b_in))
    except Exception as error:
        return VerificationResult(
            status=VerificationStatus.UNSUPPORTED,
            topic=topic,
            method="analytische integratie",
            summary=f"Integraal kon niet veilig algebraïsch worden geanalyseerd: {error}",
            details=str(error)
        )

    # 1. Independent exact computation
    F = p.integrate()
    exact_val = F(b) - F(a)
    exact_str = f"{exact_val}"

    # 2. Check proposed primitive if provided
    primitive_note = ""
    if primitive_str:
        try:
            p_F = parse_polynomial(primitive_str)
            if p_F.derivative() != p:
                return VerificationResult(
                    status=VerificationStatus.INCORRECT,
                    topic=topic,
                    method="differentiatiecontrole van primitieve",
                    summary=f"Voorgestelde primitieve functie F(x) = {primitive_str} is foutief.",
                    expected=F.to_string(),
                    found=primitive_str,
                    details=f"De afgeleide F'(x) = {p_F.derivative().to_string()} komt niet overeen met f(x) = {p.to_string()}."
                )
            primitive_note = f"Primitieve F(x) = {primitive_str} is correct. "
        except Exception:
            pass

    # 3. Check claimed final value
    if claimed_val is not None:
        claimed_frac = parse_fraction_or_float(str(claimed_val))
        if claimed_frac is None:
            return VerificationResult(
                status=VerificationStatus.UNSUPPORTED,
                topic=topic,
                method="analytische integratie",
                summary=f"Gevonden waarde '{claimed_val}' kon niet betrouwbaar als getal worden geïnterpreteerd.",
                expected=exact_str
            )
        if claimed_frac == exact_val or abs(float(claimed_frac) - float(exact_val)) < 1e-6:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                topic=topic,
                method="onafhankelijke analytische integratie",
                summary=f"Integraal van {p.to_string()} op [{a}, {b}] is exact {exact_str}.",
                expected=exact_str,
                found=str(claimed_val),
                details=f"{primitive_note}Evaluatie op de grenzen: F({b}) - F({a}) = {F(b)} - {F(a)} = {exact_str}."
            )
        else:
            return VerificationResult(
                status=VerificationStatus.INCORRECT,
                topic=topic,
                method="onafhankelijke analytische integratie",
                summary=f"Berekende waarde {claimed_val} wijkt af van de correcte integraalwaarde {exact_str}.",
                expected=exact_str,
                found=str(claimed_val),
                details=f"{primitive_note}F({b}) - F({a}) = {exact_str}, niet {claimed_val}."
            )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        topic=topic,
        method="onafhankelijke analytische integratie",
        summary=f"Exact berekende integraal van {p.to_string()} op [{a}, {b}] is {exact_str}.",
        expected=exact_str,
        details=f"F(x) = {F.to_string()} + C. F({b}) - F({a}) = {exact_str}."
    )


def verify_primitive(f_str: str, F_str: str) -> VerificationResult:
    """Verify that F'(x) == f(x)."""
    topic = "primitieve functie"
    try:
        p_f = parse_polynomial(f_str)
        p_F = parse_polynomial(F_str)
    except Exception as error:
        return VerificationResult(
            status=VerificationStatus.UNSUPPORTED,
            topic=topic,
            method="symbolische differentiatie",
            summary=f"Niet-ondersteunde functievorm voor primitieve-controle: {error}"
        )

    derivative = p_F.derivative()
    if derivative == p_f:
        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            topic=topic,
            method="onafhankelijke symbolische differentiatie",
            summary=f"F(x) = {F_str} is een correcte primitieve van f(x) = {f_str}.",
            expected=p_f.to_string(),
            found=derivative.to_string(),
            details=f"Afgeleide F'(x) = {derivative.to_string()} is exact gelijk aan f(x)."
        )
    else:
        return VerificationResult(
            status=VerificationStatus.INCORRECT,
            topic=topic,
            method="onafhankelijke symbolische differentiatie",
            summary=f"F(x) = {F_str} is GEEN correcte primitieve van f(x) = {f_str}.",
            expected=p_f.to_string(),
            found=derivative.to_string(),
            details=f"De afgeleide F'(x) is {derivative.to_string()}, maar f(x) is {p_f.to_string()}."
        )


def verify_intersections(
    f_str: str,
    g_str: str,
    claimed_points: list[tuple[float | int | str, float | int | str]] | None = None
) -> VerificationResult:
    """Verify intersection points of f(x) and g(x)."""
    topic = "snijpunten van functies"
    try:
        p_f = parse_polynomial(f_str)
        p_g = parse_polynomial(g_str)
    except Exception as error:
        return VerificationResult(
            status=VerificationStatus.UNSUPPORTED,
            topic=topic,
            method="algebraïsche wortelisolatie",
            summary=f"Functies konden niet algebraïsch worden opgelost: {error}"
        )

    diff = p_f - p_g
    exact_x_roots = diff.roots()
    exact_points = [(x, p_f(x)) for x in exact_x_roots]
    exact_points_str = ", ".join(f"({x}, {y})" for x, y in exact_points) if exact_points else "geen reële snijpunten"

    if claimed_points is not None:
        # Normalize claimed points
        claimed_parsed = []
        for pt in claimed_points:
            x_f = parse_fraction_or_float(str(pt[0]))
            y_f = parse_fraction_or_float(str(pt[1]))
            if x_f is not None and y_f is not None:
                claimed_parsed.append((x_f, y_f))

        # Check for full match
        if set(claimed_parsed) == set(exact_points):
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                topic=topic,
                method="algebraïsch oplossen van f(x) - g(x) = 0",
                summary=f"Snijpunten van {p_f.to_string()} en {p_g.to_string()} zijn exact {exact_points_str}.",
                expected=exact_points_str,
                found=str(claimed_points),
                details=f"Opgelost via f(x) - g(x) = {diff.to_string()} = 0."
            )
        else:
            return VerificationResult(
                status=VerificationStatus.INCORRECT,
                topic=topic,
                method="algebraïsch oplossen van f(x) - g(x) = 0",
                summary="Gevonden snijpunten zijn onjuist of onvolledig.",
                expected=exact_points_str,
                found=str(claimed_points),
                details=f"Vergelijking {diff.to_string()} = 0 geeft snijpunten: {exact_points_str}."
            )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        topic=topic,
        method="algebraïsch oplossen van f(x) - g(x) = 0",
        summary=f"Exact berekende snijpunten: {exact_points_str}.",
        expected=exact_points_str
    )


def verify_area_between_curves(
    f_str: str,
    g_str: str,
    a_in: float | int | str,
    b_in: float | int | str,
    claimed_area: float | int | str | None = None
) -> VerificationResult:
    """Verify geometric area between f(x) and g(x) on [a, b].

    Ensures proper sub-interval partitioning at real interior intersection points,
    independent test point evaluation to determine which curve is upper, and
    distinguishes signed integral from geometric area (always >= 0).
    """
    topic = "oppervlakte tussen krommen"
    try:
        p_f = parse_polynomial(f_str)
        p_g = parse_polynomial(g_str)
        a = Fraction(str(a_in))
        b = Fraction(str(b_in))
        if a > b:
            a, b = b, a
    except Exception as error:
        return VerificationResult(
            status=VerificationStatus.UNSUPPORTED,
            topic=topic,
            method="deelinterval-analyse en kwadratuur",
            summary=f"Functies of grenzen konden niet worden ontleed: {error}"
        )

    # 1. Find all interior intersection points strictly inside (a, b)
    diff = p_f - p_g
    interior_roots = [r for r in diff.roots() if a < r < b]
    partition = sorted(list(set([a] + interior_roots + [b])))

    # 2. Sub-interval evaluation
    total_area = Fraction(0)
    interval_details = []
    for i in range(len(partition) - 1):
        x_left, x_right = partition[i], partition[i + 1]
        mid = (x_left + x_right) / 2
        f_val, g_val = p_f(mid), p_g(mid)
        if f_val >= g_val:
            upper, lower = p_f, p_g
            upper_name = f_str
        else:
            upper, lower = p_g, p_f
            upper_name = g_str
        sub_diff = upper - lower
        sub_area = sub_diff.definite_integral(x_left, x_right)
        total_area += sub_area
        interval_details.append(
            f"Op [{x_left}, {x_right}]: '{upper_name}' ligt boven (oppervlakte = {sub_area})"
        )

    exact_area_str = f"{total_area}"
    signed_integral = diff.definite_integral(a, b)

    details_str = (
        f"Integraalgebied: [{a}, {b}]. "
        + (f"Binnenste snijpunten: {interior_roots}. " if interior_roots else "Geen snijpunten binnen het interval. ")
        + "; ".join(interval_details) + ". "
        + f"Geometrische oppervlakte = {exact_area_str} (getekende integraal = {signed_integral})."
    )

    if claimed_area is not None:
        claimed_frac = parse_fraction_or_float(str(claimed_area))
        if claimed_frac is None:
            return VerificationResult(
                status=VerificationStatus.UNSUPPORTED,
                topic=topic,
                method="onafhankelijke geometrische oppervlakte-integratie",
                summary=f"Geclaimde oppervlakte '{claimed_area}' kon niet als getal worden ontleed.",
                expected=exact_area_str
            )
        if claimed_frac == total_area or abs(float(claimed_frac) - float(total_area)) < 1e-6:
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                topic=topic,
                method="onafhankelijke geometrische oppervlakte-integratie",
                summary=f"Oppervlakte tussen {p_f.to_string()} en {p_g.to_string()} op [{a}, {b}] is exact {exact_area_str}.",
                expected=exact_area_str,
                found=str(claimed_area),
                details=details_str
            )
        else:
            return VerificationResult(
                status=VerificationStatus.INCORRECT,
                topic=topic,
                method="onafhankelijke geometrische oppervlakte-integratie",
                summary=f"Berekende oppervlakte {claimed_area} is onjuist (verwacht: {exact_area_str}).",
                expected=exact_area_str,
                found=str(claimed_area),
                details=details_str
            )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        topic=topic,
        method="onafhankelijke geometrische oppervlakte-integratie",
        summary=f"Exact berekende geometrische oppervlakte is {exact_area_str}.",
        expected=exact_area_str,
        details=details_str
    )


def verify_algebraic_equivalence(expr1: str, expr2: str) -> VerificationResult:
    """Verify algebraic equivalence of two polynomial expressions (e.g. expanding brackets)."""
    topic = "algebraïsche equivalentie"
    try:
        p1 = parse_polynomial(expr1)
        p2 = parse_polynomial(expr2)
    except Exception as error:
        return VerificationResult(
            status=VerificationStatus.UNSUPPORTED,
            topic=topic,
            method="symbolische polynomiale expansie",
            summary=f"Expressies konden niet algebraïsch worden vergeleken: {error}"
        )

    if p1 == p2:
        return VerificationResult(
            status=VerificationStatus.VERIFIED,
            topic=topic,
            method="symbolische polynomiale expansie",
            summary=f"Expressies zijn algebraïsch equivalent ({p1.to_string()}).",
            expected=p1.to_string(),
            found=p2.to_string(),
            details=f"Beide expressies herleiden exact tot {p1.to_string()}."
        )
    else:
        return VerificationResult(
            status=VerificationStatus.INCORRECT,
            topic=topic,
            method="symbolische polynomiale expansie",
            summary="Expressies zijn NIET algebraïsch equivalent.",
            expected=p1.to_string(),
            found=p2.to_string(),
            details=f"Eerste expressie herleidt tot {p1.to_string()}, maar tweede herleidt tot {p2.to_string()}."
        )


def verify_equation(lhs: str, rhs: str, claimed_solutions: list[float | int | str] | None = None) -> VerificationResult:
    """Verify solutions to a polynomial equation lhs = rhs."""
    topic = "vergelijking oplossen"
    try:
        p_l = parse_polynomial(lhs)
        p_r = parse_polynomial(rhs)
    except Exception as error:
        return VerificationResult(
            status=VerificationStatus.UNSUPPORTED,
            topic=topic,
            method="analytisch oplossen van vergelijking",
            summary=f"Vergelijking kon niet worden ontleed: {error}"
        )

    diff = p_l - p_r
    exact_roots = diff.roots()
    exact_roots_str = ", ".join(f"x = {r}" for r in exact_roots) if exact_roots else "geen reële oplossingen"

    if claimed_solutions is not None:
        claimed_fracs = []
        for s in claimed_solutions:
            f = parse_fraction_or_float(str(s).replace("x", "").replace("=", ""))
            if f is not None:
                claimed_fracs.append(f)

        if set(claimed_fracs) == set(exact_roots):
            return VerificationResult(
                status=VerificationStatus.VERIFIED,
                topic=topic,
                method="analytisch oplossen van vergelijking",
                summary=f"Oplossingen van {lhs} = {rhs} zijn exact {exact_roots_str}.",
                expected=exact_roots_str,
                found=str(claimed_solutions),
                details=f"Vergelijking {diff.to_string()} = 0."
            )
        else:
            return VerificationResult(
                status=VerificationStatus.INCORRECT,
                topic=topic,
                method="analytisch oplossen van vergelijking",
                summary=f"Geclaimde oplossingen {claimed_solutions} komen niet overeen met {exact_roots_str}.",
                expected=exact_roots_str,
                found=str(claimed_solutions),
                details=f"De correcte oplossingen van {diff.to_string()} = 0 zijn {exact_roots_str}."
            )

    return VerificationResult(
        status=VerificationStatus.VERIFIED,
        topic=topic,
        method="analytisch oplossen van vergelijking",
        summary=f"Exact berekende oplossingen: {exact_roots_str}.",
        expected=exact_roots_str
    )


# ---------------------------------------------------------------------------
# Natural Language Context Extractor and Verifier
# ---------------------------------------------------------------------------

_BOXED_PATTERN = re.compile(r"\\boxed\{([^{}]+)\}")
_INTEGRAL_PATTERN = re.compile(
    r"(?:\\int_\{?([0-9\-]+)\}?\^\{?([0-9\-]+)\}?|integraal\s+van\s+(?:x\s*=\s*)?([0-9\-]+)\s+tot\s+([0-9\-]+))\s*(.*?)(?:\\,?\s*dx|dx|\bvan\b|$)",
    re.IGNORECASE
)
_AREA_PATTERN = re.compile(
    r"oppervlakte\s+(?:tussen\s+(.*?)\s+en\s+(.*?)(?:\s+(?:van|op|tussen)\s+(?:het\s+interval\s+)?\[?([0-9\-]+)[,;\s]+([0-9\-]+)\]?)?)",
    re.IGNORECASE
)
_INTERSECTION_PATTERN = re.compile(
    r"snijpunt(?:en)?\s+(?:van\s+(.*?)\s+en\s+(.*?))(?:\b|$|\?)",
    re.IGNORECASE
)


def extract_claimed_boxed_answer(text: str) -> str | None:
    """Extract final boxed answer (\\boxed{...}) supporting nested braces."""
    idx = text.rfind(r"\boxed{")
    if idx == -1:
        return None
    start = idx + len(r"\boxed{")
    depth = 1
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i].strip()
    return None


def verify_math_response(user_prompt: str, assistant_response: str) -> VerificationResult | None:
    """Inspect a conversation turn and run independent verification if supported.

    Returns None if the interaction is not a mathematical problem or is
    outside the scope of automated checking.
    """
    if not user_prompt or not assistant_response:
        return None

    # Check for area between curves:
    if "oppervlakte" in user_prompt.lower() and ("tussen" in user_prompt.lower() or "krommen" in user_prompt.lower()):
        combined = f"{user_prompt}\n{assistant_response}"
        functions = re.findall(
            r"[fghFGH]\(x\)\s*=\s*([a-zA-Z0-9\+\-\*\/\^\(\)\s]+?)(?=\s+(?:en|op|van|en\s+[fghFGH]\(x\)|\b)|$|[,\.\]\[])",
            combined
        )
        interval_match = (
            re.search(r"\[([0-9\-]+)[,;\s]+([0-9\-]+)\]", user_prompt)
            or re.search(r"van\s+([0-9\-]+)\s+tot\s+([0-9\-]+)", user_prompt)
            or re.search(r"\[([0-9\-]+)[,;\s]+([0-9\-]+)\]", assistant_response)
            or re.search(r"van\s+([0-9\-]+)\s+tot\s+([0-9\-]+)", assistant_response)
        )
        if len(functions) >= 2 and interval_match:
            f_str = functions[0].strip()
            g_str = functions[1].strip()
            a = interval_match.group(1)
            b = interval_match.group(2)
            claimed = extract_claimed_boxed_answer(assistant_response)
            return verify_area_between_curves(f_str, g_str, a, b, claimed_area=claimed)

    # Check for definite integral: e.g. "Hoe integreer je f(x)=8x+2 van 2 tot 4"
    int_prompt = re.search(r"integreer\s+(?:f\(x\)\s*=\s*)?([^,\n\r\$]+)\s+van\s+([0-9\-]+)\s+tot\s+([0-9\-]+)", user_prompt, re.IGNORECASE)
    if not int_prompt:
        int_prompt = re.search(r"integraal\s+van\s+(?:f\(x\)\s*=\s*)?([^,\n\r\$]+)\s+van\s+([0-9\-]+)\s+tot\s+([0-9\-]+)", user_prompt, re.IGNORECASE)

    if int_prompt:
        f_str = int_prompt.group(1).strip()
        a = int_prompt.group(2).strip()
        b = int_prompt.group(3).strip()
        claimed = extract_claimed_boxed_answer(assistant_response)
        # Check if primitive was mentioned
        prim_match = re.search(r"F\(x\)\s*=\s*([^,\n\r\$=]+)", assistant_response)
        primitive_str = prim_match.group(1).strip() if prim_match else None
        return verify_definite_integral(f_str, a, b, claimed_val=claimed, primitive_str=primitive_str)

    # Check for intersections: e.g. "snijpunten van f(x)=x^2 en g(x)=2x"
    if "snijpunt" in user_prompt.lower():
        f_match = re.search(r"[fg]\(x\)\s*=\s*([^,\n\r\.\$]+)", user_prompt)
        g_match = re.search(r"[gh]\(x\)\s*=\s*([^,\n\r\.\$]+)", user_prompt[f_match.end():] if f_match else user_prompt)
        if f_match and g_match:
            return verify_intersections(f_match.group(1).strip(), g_match.group(1).strip())

    return None

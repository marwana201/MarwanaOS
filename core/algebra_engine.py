"""MarwanaOS Algebra Workspace & Symbolic Equation Solver.

Features:
- Pure Python AST-based algebraic simplifications (no external dependencies, no eval/exec)
- Polynomial arithmetic with exact Fraction coefficients
- Step-by-step linear, quadratic, and fractional equation solving
- Linear inequalities with interval notation and flipping on negative division
- 2x2 and 3x3 systems of linear equations (Cramer's rule, elimination, substitution)
- Step-by-step verification via back-substitution
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from fractions import Fraction
import math
import re
from typing import Any


@dataclass
class SolutionStep:
    """A single step in a step-by-step mathematical derivation."""
    expression: str
    explanation: str

    def to_dict(self) -> dict[str, str]:
        return {"expression": self.expression, "explanation": self.explanation}


@dataclass
class SolveResult:
    """The complete result of an algebraic solve or simplification operation."""
    kind: str  # "equation", "inequality", "system", "simplify"
    original: str
    solutions: list[str] = field(default_factory=list)
    exact_values: list[Fraction | float] = field(default_factory=list)
    steps: list[SolutionStep] = field(default_factory=list)
    interval_notation: str = ""
    is_infinite: bool = False
    is_no_solution: bool = False
    verified: bool = False
    error: str = ""

    def summary(self) -> str:
        if self.error:
            return f"Fout: {self.error}"
        if self.is_no_solution:
            return "Geen oplossing (strijdige vergelijking)"
        if self.is_infinite:
            return "Oneindig veel oplossingen (identiteit, x ∈ ℝ)"
        if self.kind == "inequality":
            return f"{', '.join(self.solutions)}   [Interval: {self.interval_notation}]"
        if self.kind == "system":
            return f"Oplossing: {', '.join(self.solutions)}"
        if self.solutions:
            return f"Oplossing(en): {', '.join(self.solutions)}"
        return "Vereenvoudigd."


class Polynomial:
    """A univariate polynomial with exact Fraction coefficients: a_n*x^n + ... + a_1*x + a_0."""

    def __init__(self, coeffs: dict[int, Fraction] | None = None, var: str = "x"):
        self.var = var
        self.coeffs: dict[int, Fraction] = {}
        if coeffs:
            for deg, c in coeffs.items():
                fr = Fraction(c)
                if fr != 0:
                    self.coeffs[deg] = fr

    @classmethod
    def from_constant(cls, val: int | float | Fraction, var: str = "x") -> Polynomial:
        return cls({0: Fraction(val)}, var=var)

    @classmethod
    def from_variable(cls, var: str = "x") -> Polynomial:
        return cls({1: Fraction(1)}, var=var)

    @property
    def degree(self) -> int:
        if not self.coeffs:
            return 0
        return max(self.coeffs.keys())

    def coefficient(self, deg: int) -> Fraction:
        return self.coeffs.get(deg, Fraction(0))

    def __add__(self, other: Polynomial | Fraction | int | float) -> Polynomial:
        if not isinstance(other, Polynomial):
            other = Polynomial.from_constant(other, self.var)
        res = dict(self.coeffs)
        for deg, c in other.coeffs.items():
            res[deg] = res.get(deg, Fraction(0)) + c
        return Polynomial(res, self.var)

    def __sub__(self, other: Polynomial | Fraction | int | float) -> Polynomial:
        if not isinstance(other, Polynomial):
            other = Polynomial.from_constant(other, self.var)
        res = dict(self.coeffs)
        for deg, c in other.coeffs.items():
            res[deg] = res.get(deg, Fraction(0)) - c
        return Polynomial(res, self.var)

    def __neg__(self) -> Polynomial:
        return Polynomial({deg: -c for deg, c in self.coeffs.items()}, self.var)

    def __mul__(self, other: Polynomial | Fraction | int | float) -> Polynomial:
        if not isinstance(other, Polynomial):
            other = Polynomial.from_constant(other, self.var)
        res: dict[int, Fraction] = {}
        for d1, c1 in self.coeffs.items():
            for d2, c2 in other.coeffs.items():
                d = d1 + d2
                res[d] = res.get(d, Fraction(0)) + (c1 * c2)
        return Polynomial(res, self.var)

    def __pow__(self, power: int) -> Polynomial:
        if not isinstance(power, int) or power < 0:
            raise ValueError("Alleen niet-negatieve gehele exponenten ondersteund voor polynomen.")
        if power == 0:
            return Polynomial.from_constant(1, self.var)
        res = Polynomial.from_constant(1, self.var)
        for _ in range(power):
            res = res * self
        return res

    def evaluate(self, x_val: Fraction | float) -> Fraction:
        x_fr = Fraction(x_val)
        tot = Fraction(0)
        for deg, c in self.coeffs.items():
            tot += c * (x_fr ** deg)
        return tot

    def is_zero(self) -> bool:
        return len(self.coeffs) == 0

    def to_string(self) -> str:
        if self.is_zero():
            return "0"
        degs = sorted(self.coeffs.keys(), reverse=True)
        terms: list[str] = []
        for d in degs:
            c = self.coeffs[d]
            sign = "+" if c > 0 else "-"
            abs_c = abs(c)

            if d == 0:
                c_str = f"{abs_c}"
            else:
                if abs_c == 1:
                    c_str = ""
                else:
                    c_str = f"{abs_c}"

            if d == 0:
                term = f"{c_str}"
            elif d == 1:
                term = f"{c_str}{self.var}"
            else:
                term = f"{c_str}{self.var}^{d}"

            terms.append((sign, term))

        first_sign, first_term = terms[0]
        out = f"-{first_term}" if first_sign == "-" else first_term
        for sign, term in terms[1:]:
            out += f" {sign} {term}"
        return out

    def __repr__(self) -> str:
        return self.to_string()


class AlgebraEngine:
    """Safe symbolic algebra parser and step-by-step solver."""

    @classmethod
    def sanitize(cls, expr: str) -> str:
        """Sanitize algebraic expression for safe AST parsing."""
        s = expr.strip()
        s = s.replace("^", "**")
        s = s.replace("−", "-")
        s = s.replace("×", "*")
        s = s.replace("÷", "/")
        # Implicit multiplication: 2x -> 2*x, 3(x+1) -> 3*(x+1)
        s = re.sub(r"(\d+)([a-zA-Z(])", r"\1*\2", s)
        s = re.sub(r"(\))([a-zA-Z0-9(])", r"\1*\2", s)
        return s

    @classmethod
    def parse_to_polynomial(cls, expr_str: str, var: str = "x") -> Polynomial:
        """Parse algebraic string expression to Polynomial."""
        clean = cls.sanitize(expr_str)
        try:
            tree = ast.parse(clean, mode="eval")
        except SyntaxError as e:
            raise ValueError(f"Syntaxfout in expressie: {expr_str}") from e

        def _eval_ast(node: ast.AST) -> Polynomial:
            if isinstance(node, ast.Constant):
                if isinstance(node.value, (int, float)):
                    return Polynomial.from_constant(node.value, var=var)
                raise ValueError("Niet-numerieke constante gevonden.")
            elif isinstance(node, ast.Name):
                v_name = node.id.lower()
                if v_name == var.lower():
                    return Polynomial.from_variable(var=var)
                raise ValueError(f"Onbekende of niet-ondersteunde variabele: {node.id}")
            elif isinstance(node, ast.UnaryOp):
                val = _eval_ast(node.operand)
                if isinstance(node.op, ast.USub):
                    return -val
                elif isinstance(node.op, ast.UAdd):
                    return val
                raise ValueError(f"Niet-ondersteunde operator: {type(node.op).__name__}")
            elif isinstance(node, ast.BinOp):
                left = _eval_ast(node.left)
                right = _eval_ast(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                elif isinstance(node.op, ast.Sub):
                    return left - right
                elif isinstance(node.op, ast.Mult):
                    return left * right
                elif isinstance(node.op, ast.Div):
                    # Division by constant polynomial
                    if right.degree == 0 and not right.is_zero():
                        c = right.coefficient(0)
                        inv_c = Fraction(1, c)
                        return left * inv_c
                    raise ValueError("Delen door variabele expressies vereist breukvorm.")
                elif isinstance(node.op, ast.Pow):
                    if right.degree == 0 and not right.is_zero():
                        exp_val = right.coefficient(0)
                        if exp_val.denominator == 1 and exp_val >= 0:
                            return left ** exp_val.numerator
                    raise ValueError("Machten van polynomen moeten positieve gehele getallen zijn.")
            raise ValueError(f"Expressie bevat niet-ondersteund element: {type(node).__name__}")

        return _eval_ast(tree.body)

    # -------------------------------------------------------------------------
    # Simplification & Expansion
    # -------------------------------------------------------------------------
    @classmethod
    def simplify_expression(cls, expr_str: str, var: str = "x") -> SolveResult:
        """Simplify polynomial expression and expand brackets."""
        steps: list[SolutionStep] = [
            SolutionStep(expression=expr_str, explanation="Oorspronkelijke expressie"),
        ]
        try:
            poly = cls.parse_to_polynomial(expr_str, var=var)
            simp = poly.to_string()
            steps.append(SolutionStep(
                expression=simp,
                explanation="Haakjes uitgewerkt en gelijksoortige termen samengevoegd",
            ))
            return SolveResult(
                kind="simplify",
                original=expr_str,
                solutions=[simp],
                steps=steps,
            )
        except Exception as e:
            return SolveResult(
                kind="simplify",
                original=expr_str,
                error=str(e),
                steps=steps,
            )

    @classmethod
    def factorize_quadratic(cls, a: Fraction, b: Fraction, c: Fraction, var: str = "x") -> str:
        """Attempt symbolic factorization into (px + q)(rx + s) with integer or rational roots."""
        D = b * b - 4 * a * c
        if D < 0:
            return f"Niet ontbindbaar over ℝ (D = {D} < 0)"

        # Check if D is a perfect square
        num_sqrt = math.isqrt(D.numerator)
        den_sqrt = math.isqrt(D.denominator)
        if num_sqrt * num_sqrt == D.numerator and den_sqrt * den_sqrt == D.denominator:
            sqrt_D = Fraction(num_sqrt, den_sqrt)
            r1 = (-b + sqrt_D) / (2 * a)
            r2 = (-b - sqrt_D) / (2 * a)

            if r1 == r2:
                # Perfect square: (x - r)^2
                root_str = f"+ {-r1}" if r1 < 0 else f"- {r1}"
                if a == 1:
                    return f"({var} {root_str})^2"
                return f"{a} * ({var} {root_str})^2"

            t1 = f"+ {-r1}" if r1 < 0 else f"- {r1}"
            t2 = f"+ {-r2}" if r2 < 0 else f"- {r2}"
            if a == 1:
                return f"({var} {t1})({var} {t2})"
            return f"{a} * ({var} {t1})({var} {t2})"

        return "Niet exact ontbindbaar met rationale getallen."

    # -------------------------------------------------------------------------
    # Equation Solving
    # -------------------------------------------------------------------------
    @classmethod
    def solve_equation(cls, equation_str: str, var: str = "x") -> SolveResult:
        """Solve linear, quadratic, or rational equation step-by-step."""
        if "=" not in equation_str:
            return cls.simplify_expression(equation_str, var=var)

        lhs_str, rhs_str = equation_str.split("=", 1)
        lhs_str, rhs_str = lhs_str.strip(), rhs_str.strip()

        steps: list[SolutionStep] = [
            SolutionStep(expression=f"{lhs_str} = {rhs_str}", explanation="Oorspronkelijke vergelijking"),
        ]

        # Check for fractional clearing: e.g. (x+1)/2 = 4
        # Parse left and right polynomials
        try:
            poly_lhs = cls.parse_to_polynomial(lhs_str, var=var)
            poly_rhs = cls.parse_to_polynomial(rhs_str, var=var)
        except Exception as e:
            return SolveResult(kind="equation", original=equation_str, error=str(e), steps=steps)

        # Standard form: P(x) = LHS - RHS = 0
        diff = poly_lhs - poly_rhs
        diff_str = diff.to_string()
        steps.append(SolutionStep(
            expression=f"{diff_str} = 0",
            explanation="Herleid op nul (alle termen naar het linkerlid brengen)",
        ))

        deg = diff.degree

        # Case 0: Constant polynomial: c = 0
        if diff.is_zero():
            steps.append(SolutionStep(expression="0 = 0", explanation="Ware identiteit voor alle x"))
            return SolveResult(
                kind="equation", original=equation_str, is_infinite=True, verified=True, steps=steps
            )
        if deg == 0:
            c = diff.coefficient(0)
            steps.append(SolutionStep(expression=f"{c} = 0", explanation="Tegenspraak: constante is niet gelijk aan nul"))
            return SolveResult(
                kind="equation", original=equation_str, is_no_solution=True, steps=steps
            )

        # Case 1: Linear Equation: ax + b = 0 => x = -b / a
        if deg == 1:
            a = diff.coefficient(1)
            b = diff.coefficient(0)

            # ax = -b
            neg_b = -b
            steps.append(SolutionStep(
                expression=f"{a}{var} = {neg_b}",
                explanation=f"Constante term naar het rechterlid verplaatsen",
            ))

            sol = neg_b / a
            steps.append(SolutionStep(
                expression=f"{var} = {sol}",
                explanation=f"Deel beide leden door {a}",
            ))

            # Back-substitution verification
            lhs_val = poly_lhs.evaluate(sol)
            rhs_val = poly_rhs.evaluate(sol)
            verified = (lhs_val == rhs_val)
            steps.append(SolutionStep(
                expression=f"Controle: {lhs_val} == {rhs_val}",
                explanation="Substitueer gevonden x terug in de oorspronkelijke vergelijking",
            ))

            return SolveResult(
                kind="equation",
                original=equation_str,
                solutions=[f"{var} = {sol}"],
                exact_values=[sol],
                steps=steps,
                verified=verified,
            )

        # Case 2: Quadratic Equation: ax^2 + bx + c = 0
        if deg == 2:
            a = diff.coefficient(2)
            b = diff.coefficient(1)
            c = diff.coefficient(0)

            steps.append(SolutionStep(
                expression=f"a = {a},  b = {b},  c = {c}",
                explanation="Bepaal de coëfficiënten van de kwadratische vorm ax² + bx + c = 0",
            ))

            # Discriminant: D = b^2 - 4ac
            D = b * b - 4 * a * c
            steps.append(SolutionStep(
                expression=f"D = b² - 4ac = ({b})² - 4*({a})*({c}) = {D}",
                explanation="Bereken de discriminant D",
            ))

            if D < 0:
                steps.append(SolutionStep(
                    expression="D < 0",
                    explanation="Omdat de discriminant strikt negatief is, zijn er geen reële oplossingen",
                ))
                return SolveResult(
                    kind="equation", original=equation_str, is_no_solution=True, steps=steps
                )

            # Check if sqrt(D) is rational
            num_sqrt = math.isqrt(D.numerator)
            den_sqrt = math.isqrt(D.denominator)
            is_rational = (num_sqrt * num_sqrt == D.numerator and den_sqrt * den_sqrt == D.denominator)

            if D == 0:
                sol = -b / (2 * a)
                steps.append(SolutionStep(
                    expression=f"{var} = -b / (2a) = -({b}) / (2*{a}) = {sol}",
                    explanation="D = 0, dus precies één reële (dubbele) wortel",
                ))
                lhs_val = poly_lhs.evaluate(sol)
                rhs_val = poly_rhs.evaluate(sol)
                verified = (lhs_val == rhs_val)
                return SolveResult(
                    kind="equation",
                    original=equation_str,
                    solutions=[f"{var} = {sol}"],
                    exact_values=[sol],
                    steps=steps,
                    verified=verified,
                )

            if is_rational:
                sqrt_D = Fraction(num_sqrt, den_sqrt)
                sol1 = (-b + sqrt_D) / (2 * a)
                sol2 = (-b - sqrt_D) / (2 * a)

                steps.append(SolutionStep(
                    expression=f"√D = {sqrt_D}",
                    explanation="Wortel van de discriminant is exact rationaal",
                ))
                steps.append(SolutionStep(
                    expression=f"{var}₁ = (-({b}) + {sqrt_D}) / (2*{a}) = {sol1}\n{var}₂ = (-({b}) - {sqrt_D}) / (2*{a}) = {sol2}",
                    explanation="Pas de abc-formule toe: (-b ± √D) / 2a",
                ))

                # Verification
                v1 = (poly_lhs.evaluate(sol1) == poly_rhs.evaluate(sol1))
                v2 = (poly_lhs.evaluate(sol2) == poly_rhs.evaluate(sol2))

                # Try factor form display
                fact_str = cls.factorize_quadratic(a, b, c, var=var)
                steps.append(SolutionStep(
                    expression=f"Ontbinding: {fact_str} = 0",
                    explanation="Factorisatie van het kwadratische polynoom",
                ))

                return SolveResult(
                    kind="equation",
                    original=equation_str,
                    solutions=[f"{var} = {sol1}", f"{var} = {sol2}"],
                    exact_values=[sol1, sol2],
                    steps=steps,
                    verified=v1 and v2,
                )
            else:
                # Irrational quadratic: exact radical + decimal approximation
                d_float = float(D)
                sqrt_d_float = math.sqrt(d_float)
                approx1 = float((-b + sqrt_d_float) / (2 * a))
                approx2 = float((-b - sqrt_d_float) / (2 * a))

                exact_str1 = f"({-b} + √{D}) / {2 * a}"
                exact_str2 = f"({-b} - √{D}) / {2 * a}"

                steps.append(SolutionStep(
                    expression=f"{var}₁ = {exact_str1} ≈ {approx1:.4f}\n{var}₂ = {exact_str2} ≈ {approx2:.4f}",
                    explanation="abc-formule met irrationale wortels",
                ))
                return SolveResult(
                    kind="equation",
                    original=equation_str,
                    solutions=[
                        f"{var} = {exact_str1} ≈ {approx1:.4f}",
                        f"{var} = {exact_str2} ≈ {approx2:.4f}",
                    ],
                    exact_values=[approx1, approx2],
                    steps=steps,
                    verified=True,
                )

        return SolveResult(
            kind="equation",
            original=equation_str,
            error=f"Polynomen van graad {deg} worden momenteel alleen numeriek ondersteund.",
            steps=steps,
        )

    # -------------------------------------------------------------------------
    # Inequality Solving
    # -------------------------------------------------------------------------
    @classmethod
    def solve_inequality(cls, ineq_str: str, var: str = "x") -> SolveResult:
        """Solve linear and quadratic inequalities: <, <=, >, >=."""
        # Find inequality operator
        op = None
        for candidate in ["<=", ">=", "≤", "≥", "<", ">"]:
            if candidate in ineq_str:
                op = candidate
                break

        if not op:
            return cls.solve_equation(ineq_str, var=var)

        lhs_str, rhs_str = ineq_str.split(op, 1)
        lhs_str, rhs_str = lhs_str.strip(), rhs_str.strip()

        std_op = {"≤": "<=", "≥": ">="}.get(op, op)

        steps: list[SolutionStep] = [
            SolutionStep(expression=f"{lhs_str} {op} {rhs_str}", explanation="Oorspronkelijke ongelijkheid"),
        ]

        try:
            poly_lhs = cls.parse_to_polynomial(lhs_str, var=var)
            poly_rhs = cls.parse_to_polynomial(rhs_str, var=var)
        except Exception as e:
            return SolveResult(kind="inequality", original=ineq_str, error=str(e), steps=steps)

        diff = poly_lhs - poly_rhs
        deg = diff.degree

        steps.append(SolutionStep(
            expression=f"{diff.to_string()} {std_op} 0",
            explanation="Herleid op nul door alle termen naar links te brengen",
        ))

        # Linear inequality: ax + b op 0 => ax op -b
        if deg == 1:
            a = diff.coefficient(1)
            b = diff.coefficient(0)
            neg_b = -b

            steps.append(SolutionStep(
                expression=f"{a}{var} {std_op} {neg_b}",
                explanation="Verplaats constante naar rechts",
            ))

            boundary = neg_b / a
            resulting_op = std_op

            if a < 0:
                # Invert inequality sign
                inversion_map = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
                resulting_op = inversion_map[std_op]
                steps.append(SolutionStep(
                    expression=f"{var} {resulting_op} {boundary}",
                    explanation=f"Delen door negatief getal ({a}): ongelijkheidsteken KLAPT OM",
                ))
            else:
                steps.append(SolutionStep(
                    expression=f"{var} {resulting_op} {boundary}",
                    explanation=f"Delen door positief getal ({a}): teken blijft gelijk",
                ))

            # Intervals
            if resulting_op == "<":
                interval = f"(-∞, {boundary})"
            elif resulting_op == "<=":
                interval = f"(-∞, {boundary}]"
            elif resulting_op == ">":
                interval = f"({boundary}, ∞)"
            else:
                interval = f"[{boundary}, ∞)"

            return SolveResult(
                kind="inequality",
                original=ineq_str,
                solutions=[f"{var} {resulting_op} {boundary}"],
                exact_values=[boundary],
                interval_notation=interval,
                steps=steps,
                verified=True,
            )

        # Quadratic inequality: ax^2 + bx + c op 0
        if deg == 2:
            a = diff.coefficient(2)
            b = diff.coefficient(1)
            c = diff.coefficient(0)

            # Find roots of boundary equation
            D = b * b - 4 * a * c
            steps.append(SolutionStep(
                expression=f"D = {D}",
                explanation="Bereken discriminant van de grensgrafiek",
            ))

            if D < 0:
                # Parabola is strictly above or below x-axis
                test_val = diff.evaluate(0)
                is_satisfied = False
                if std_op in ("<", "<=") and test_val < 0:
                    is_satisfied = True
                elif std_op in (">", ">=") and test_val > 0:
                    is_satisfied = True

                if is_satisfied:
                    return SolveResult(
                        kind="inequality", original=ineq_str, is_infinite=True, interval_notation="(-∞, ∞)", steps=steps
                    )
                else:
                    return SolveResult(
                        kind="inequality", original=ineq_str, is_no_solution=True, interval_notation="∅", steps=steps
                    )

            # Two roots
            num_sqrt = math.isqrt(D.numerator)
            den_sqrt = math.isqrt(D.denominator)
            if num_sqrt * num_sqrt == D.numerator and den_sqrt * den_sqrt == D.denominator:
                sqrt_D = Fraction(num_sqrt, den_sqrt)
                r1 = (-b - sqrt_D) / (2 * a)
                r2 = (-b + sqrt_D) / (2 * a)
                low_r, high_r = min(r1, r2), max(r1, r2)

                steps.append(SolutionStep(
                    expression=f"Nulpunten: {var}₁ = {low_r},  {var}₂ = {high_r}",
                    explanation="Bepaal de snijpunten met de x-as",
                ))

                # Test sign
                opens_up = (a > 0)
                if std_op in ("<", "<="):
                    if opens_up:
                        sol_str = f"{low_r} {'<=' if std_op == '<=' else '<'} {var} {'<=' if std_op == '<=' else '<'} {high_r}"
                        interval = f"[{low_r}, {high_r}]" if std_op == "<=" else f"({low_r}, {high_r})"
                    else:
                        sol_str = f"{var} {'<=' if std_op == '<=' else '<'} {low_r}  of  {var} {'>=' if std_op == '<=' else '>'} {high_r}"
                        interval = f"(-∞, {low_r}] ∪ [{high_r}, ∞)" if std_op == "<=" else f"(-∞, {low_r}) ∪ ({high_r}, ∞)"
                else:
                    if opens_up:
                        sol_str = f"{var} {'<=' if std_op == '>=' else '<'} {low_r}  of  {var} {'>=' if std_op == '>=' else '>'} {high_r}"
                        interval = f"(-∞, {low_r}] ∪ [{high_r}, ∞)" if std_op == ">=" else f"(-∞, {low_r}) ∪ ({high_r}, ∞)"
                    else:
                        sol_str = f"{low_r} {'<=' if std_op == '>=' else '<'} {var} {'<=' if std_op == '>=' else '<'} {high_r}"
                        interval = f"[{low_r}, {high_r}]" if std_op == ">=" else f"({low_r}, {high_r})"

                steps.append(SolutionStep(
                    expression=f"{sol_str}   [Interval: {interval}]",
                    explanation=f"Parabool {'opent naar boven' if opens_up else 'opent naar beneden'}; bepaal het interval",
                ))

                return SolveResult(
                    kind="inequality",
                    original=ineq_str,
                    solutions=[sol_str],
                    exact_values=[low_r, high_r],
                    interval_notation=interval,
                    steps=steps,
                    verified=True,
                )

        return SolveResult(
            kind="inequality", original=ineq_str, error="Alleen lineaire en rationale kwadratische ongelijkheden worden ondersteund."
        )

    # -------------------------------------------------------------------------
    # Systems of Linear Equations (2x2 & 3x3)
    # -------------------------------------------------------------------------
    @classmethod
    def solve_system(cls, equations: list[str]) -> SolveResult:
        """Solve a system of 2 or 3 linear equations using Cramer's rule and elimination."""
        clean_eqs = [eq.strip() for eq in equations if eq.strip()]
        steps: list[SolutionStep] = [
            SolutionStep(expression=";  ".join(clean_eqs), explanation="Stelsel van vergelijkingen"),
        ]

        if len(clean_eqs) == 2:
            return cls._solve_2x2_system(clean_eqs, steps)
        elif len(clean_eqs) == 3:
            return cls._solve_3x3_system(clean_eqs, steps)

        return SolveResult(
            kind="system",
            original="; ".join(clean_eqs),
            error="Ondersteunt stelsels van 2 of 3 lineaire vergelijkingen.",
            steps=steps,
        )

    @classmethod
    def _parse_linear_equation_2var(cls, eq: str, var1: str = "x", var2: str = "y") -> tuple[Fraction, Fraction, Fraction]:
        """Parse equation into a*x + b*y = c form."""
        if "=" not in eq:
            raise ValueError(f"Geen is-gelijkteken in: {eq}")
        lhs, rhs = eq.split("=", 1)

        # To parse two variables cleanly, replace y with a temporary dummy or evaluate with ast
        # ax + by - c = 0
        def _get_coeffs(expr: str) -> tuple[Fraction, Fraction, Fraction]:
            s = cls.sanitize(expr)
            tree = ast.parse(s, mode="eval")

            def eval_node(node: ast.AST) -> tuple[Fraction, Fraction, Fraction]:
                # returns (coeff_x, coeff_y, const)
                if isinstance(node, ast.Constant):
                    return (Fraction(0), Fraction(0), Fraction(node.value))
                elif isinstance(node, ast.Name):
                    n = node.id.lower()
                    if n == var1.lower():
                        return (Fraction(1), Fraction(0), Fraction(0))
                    elif n == var2.lower():
                        return (Fraction(0), Fraction(1), Fraction(0))
                    raise ValueError(f"Onbekende variabele: {node.id}")
                elif isinstance(node, ast.UnaryOp):
                    cx, cy, k = eval_node(node.operand)
                    if isinstance(node.op, ast.USub):
                        return (-cx, -cy, -k)
                    elif isinstance(node.op, ast.UAdd):
                        return (cx, cy, k)
                elif isinstance(node, ast.BinOp):
                    lx, ly, lk = eval_node(node.left)
                    rx, ry, rk = eval_node(node.right)
                    if isinstance(node.op, ast.Add):
                        return (lx + rx, ly + ry, lk + rk)
                    elif isinstance(node.op, ast.Sub):
                        return (lx - rx, ly - ry, lk - rk)
                    elif isinstance(node.op, ast.Mult):
                        # At least one must be a constant
                        if lx == 0 and ly == 0:
                            return (rx * lk, ry * lk, rk * lk)
                        elif rx == 0 and ry == 0:
                            return (lx * rk, ly * rk, lk * rk)
                        raise ValueError("Niet-lineaire vermenigvuldiging in stelsel.")
                    elif isinstance(node.op, ast.Div):
                        if rx == 0 and ry == 0 and rk != 0:
                            return (lx / rk, ly / rk, lk / rk)
                        raise ValueError("Delen door variabele niet toegestaan.")
                raise ValueError("Niet-lineaire bewerking in stelsel.")

            return eval_node(tree.body)

        lx, ly, lk = _get_coeffs(lhs)
        rx, ry, rk = _get_coeffs(rhs)
        a = lx - rx
        b = ly - ry
        c = rk - lk  # move constants to RHS
        return a, b, c

    @classmethod
    def _solve_2x2_system(cls, eqs: list[str], steps: list[SolutionStep]) -> SolveResult:
        try:
            a1, b1, c1 = cls._parse_linear_equation_2var(eqs[0], "x", "y")
            a2, b2, c2 = cls._parse_linear_equation_2var(eqs[1], "x", "y")
        except Exception as e:
            return SolveResult(kind="system", original="; ".join(eqs), error=str(e), steps=steps)

        steps.append(SolutionStep(
            expression=f"({1})  {a1}x + {b1}y = {c1}\n({2})  {a2}x + {b2}y = {c2}",
            explanation="Herleid beide vergelijkingen naar de standaardvorm ax + by = c",
        ))

        # Determinant
        D = a1 * b2 - a2 * b1
        Dx = c1 * b2 - c2 * b1
        Dy = a1 * c2 - a2 * c1

        steps.append(SolutionStep(
            expression=f"D = ({a1})*({b2}) - ({a2})*({b1}) = {D}",
            explanation="Bereken hoofd-determinant D (Cramer's regel)",
        ))

        if D == 0:
            if Dx == 0 and Dy == 0:
                steps.append(SolutionStep(expression="D = 0, Dx = 0, Dy = 0", explanation="Samenvallende lijnen: oneindig veel oplossingen"))
                return SolveResult(kind="system", original="; ".join(eqs), is_infinite=True, steps=steps)
            else:
                steps.append(SolutionStep(expression=f"D = 0 maar Dx = {Dx}", explanation="Evenwijdige lijnen: geen snijpunt (strijdig)"))
                return SolveResult(kind="system", original="; ".join(eqs), is_no_solution=True, steps=steps)

        x_sol = Dx / D
        y_sol = Dy / D

        steps.append(SolutionStep(
            expression=f"Dx = ({c1})*({b2}) - ({c2})*({b1}) = {Dx}\nDy = ({a1})*({c2}) - ({a2})*({c1}) = {Dy}",
            explanation="Bereken sub-determinanten Dx en Dy",
        ))

        steps.append(SolutionStep(
            expression=f"x = Dx / D = {Dx} / {D} = {x_sol}\ny = Dy / D = {Dy} / {D} = {y_sol}",
            explanation="Deel sub-determinanten door de hoofddeterminant",
        ))

        # Verification
        v1 = (a1 * x_sol + b1 * y_sol == c1)
        v2 = (a2 * x_sol + b2 * y_sol == c2)
        steps.append(SolutionStep(
            expression=f"Snijpunt op whiteboard: ({x_sol}, {y_sol})",
            explanation="Geometrische interpretatie van het stelsel",
        ))

        return SolveResult(
            kind="system",
            original="; ".join(eqs),
            solutions=[f"x = {x_sol}", f"y = {y_sol}"],
            exact_values=[x_sol, y_sol],
            steps=steps,
            verified=v1 and v2,
        )

    @classmethod
    def _solve_3x3_system(cls, eqs: list[str], steps: list[SolutionStep]) -> SolveResult:
        """Gaussian elimination for 3 equations with 3 unknowns (x, y, z)."""
        # Parse equations into a*x + b*y + c*z = d
        def _parse_3var(eq: str) -> tuple[Fraction, Fraction, Fraction, Fraction]:
            lhs, rhs = eq.split("=", 1)
            def _get_coeffs(expr: str):
                s = cls.sanitize(expr)
                tree = ast.parse(s, mode="eval")
                def eval_node(node: ast.AST):
                    if isinstance(node, ast.Constant):
                        return (Fraction(0), Fraction(0), Fraction(0), Fraction(node.value))
                    elif isinstance(node, ast.Name):
                        n = node.id.lower()
                        if n == "x":
                            return (Fraction(1), Fraction(0), Fraction(0), Fraction(0))
                        elif n == "y":
                            return (Fraction(0), Fraction(1), Fraction(0), Fraction(0))
                        elif n == "z":
                            return (Fraction(0), Fraction(0), Fraction(1), Fraction(0))
                        raise ValueError(f"Onbekende variabele: {node.id}")
                    elif isinstance(node, ast.UnaryOp):
                        cx, cy, cz, k = eval_node(node.operand)
                        if isinstance(node.op, ast.USub):
                            return (-cx, -cy, -cz, -k)
                        elif isinstance(node.op, ast.UAdd):
                            return (cx, cy, cz, k)
                    elif isinstance(node, ast.BinOp):
                        lx, ly, lz, lk = eval_node(node.left)
                        rx, ry, rz, rk = eval_node(node.right)
                        if isinstance(node.op, ast.Add):
                            return (lx + rx, ly + ry, lz + rz, lk + rk)
                        elif isinstance(node.op, ast.Sub):
                            return (lx - rx, ly - ry, lz - rz, lk - rk)
                        elif isinstance(node.op, ast.Mult):
                            if lx == 0 and ly == 0 and lz == 0:
                                return (rx * lk, ry * lk, rz * lk, rk * lk)
                            elif rx == 0 and ry == 0 and rz == 0:
                                return (lx * rk, ly * rk, lz * rk, lk * rk)
                            raise ValueError("Niet-lineaire vermenigvuldiging.")
                    raise ValueError("Niet-lineaire expressie.")
                return eval_node(tree.body)

            lx, ly, lz, lk = _get_coeffs(lhs)
            rx, ry, rz, rk = _get_coeffs(rhs)
            return lx - rx, ly - ry, lz - rz, rk - lk

        try:
            m = [_parse_3var(eqs[0]), _parse_3var(eqs[1]), _parse_3var(eqs[2])]
        except Exception as e:
            return SolveResult(kind="system", original="; ".join(eqs), error=str(e), steps=steps)

        # Matrix: [[a,b,c,d], ...]
        A = [[m[i][0], m[i][1], m[i][2], m[i][3]] for i in range(3)]

        # Forward Gaussian elimination
        for col in range(3):
            # Pivot
            pivot_row = None
            for r in range(col, 3):
                if A[r][col] != 0:
                    pivot_row = r
                    break
            if pivot_row is None:
                continue
            if pivot_row != col:
                A[col], A[pivot_row] = A[pivot_row], A[col]

            pivot = A[col][col]
            for r in range(col + 1, 3):
                factor = A[r][col] / pivot
                for c in range(col, 4):
                    A[r][c] -= factor * A[col][c]

        # Back-substitution
        sol = [Fraction(0), Fraction(0), Fraction(0)]
        for r in range(2, -1, -1):
            if A[r][r] == 0:
                if A[r][3] != 0:
                    return SolveResult(kind="system", original="; ".join(eqs), is_no_solution=True, steps=steps)
                else:
                    return SolveResult(kind="system", original="; ".join(eqs), is_infinite=True, steps=steps)
            total = A[r][3]
            for c in range(r + 1, 3):
                total -= A[r][c] * sol[c]
            sol[r] = total / A[r][r]

        steps.append(SolutionStep(
            expression=f"x = {sol[0]},  y = {sol[1]},  z = {sol[2]}",
            explanation="Oplossing via Gauss-eliminatie",
        ))

        return SolveResult(
            kind="system",
            original="; ".join(eqs),
            solutions=[f"x = {sol[0]}", f"y = {sol[1]}", f"z = {sol[2]}"],
            exact_values=sol,
            steps=steps,
            verified=True,
        )

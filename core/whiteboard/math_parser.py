"""Safe, ast-based mathematical expression parser and evaluator for MarwanaOS.

Parses strings like:
- "2x + 3"
- "x^2 - 4"
- "sin(x) + cos(2*x)"
- "1/x"
- "sqrt(x)"
- "abs(x - 2)"
- "3*e^(0.5*x)"

NO eval() or exec() is ever used. All evaluations traverse a strictly restricted AST.
"""
from __future__ import annotations

import ast
import math
import re
from typing import Callable


class MathSyntaxError(Exception):
    """Raised when an expression cannot be parsed or contains disallowed tokens."""
    pass


class SafeFunctionParser:
    """Safely converts mathematical text expressions into callable Python functions."""

    ALLOWED_NODES = (
        ast.Expression,
        ast.BinOp,
        ast.UnaryOp,
        ast.Constant,
        ast.Name,
        ast.Call,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Pow,
        ast.USub,
        ast.UAdd,
        ast.Load,
    )

    ALLOWED_FUNCTIONS: dict[str, Callable[[float], float]] = {
        "sin": math.sin,
        "cos": math.cos,
        "tan": math.tan,
        "asin": math.asin,
        "acos": math.acos,
        "atan": math.atan,
        "sinh": math.sinh,
        "cosh": math.cosh,
        "tanh": math.tanh,
        "sqrt": math.sqrt,
        "abs": abs,
        "ln": math.log,
        "log": math.log10,
        "log2": math.log2,
        "exp": math.exp,
        "floor": math.floor,
        "ceil": math.ceil,
    }

    ALLOWED_CONSTANTS: dict[str, float] = {
        "pi": math.pi,
        "e": math.e,
        "tau": math.tau,
    }

    @classmethod
    def sanitize_expression(cls, expr_str: str) -> str:
        """Standardize common mathematical notation:

        - 'f(x) = ...' -> '...'
        - '^' -> '**'
        - '2x' -> '2*x', '3sin(x)' -> '3*sin(x)'
        """
        s = expr_str.strip()
        # Remove f(x) = or y = prefix
        if "=" in s:
            s = s.split("=", 1)[1].strip()

        # Replace power notation
        s = s.replace("^", "**")

        # Preserve scientific notation (1e-3, 2.5E+2) before the implicit
        # multiplication pass would turn "1e-3" into "1*e-3" (= e - 3).
        sci_tokens: list[str] = []

        def _stash(match: re.Match) -> str:
            sci_tokens.append(match.group(0))
            return f"__SCI{len(sci_tokens) - 1}__"

        s = re.sub(r"\d(?:\.\d+)?[eE][+-]?\d+", _stash, s)

        # Implicit multiplication: number followed by variable or function, e.g. 2x -> 2*x, 3sin -> 3*sin
        s = re.sub(r"(\d+)([a-zA-Z(])", r"\1*\2", s)
        # Implicit multiplication: closing parenthesis followed by variable or opening parenthesis: (x+1)(x-1) -> (x+1)*(x-1)
        s = re.sub(r"(\))([a-zA-Z0-9(])", r"\1*\2", s)

        for index, token in enumerate(sci_tokens):
            s = s.replace(f"__SCI{index}__", token)

        return s

    @classmethod
    def extract_parameters(cls, raw_expr: str) -> list[str]:
        """Extract all free variable names other than 'x', functions, and constants."""
        expr = cls.sanitize_expression(raw_expr)
        if not expr:
            return []
        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError:
            return []

        params: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                name = node.id.lower()
                if (
                    name != "x"
                    and name not in cls.ALLOWED_FUNCTIONS
                    and name not in cls.ALLOWED_CONSTANTS
                    and name not in params
                ):
                    params.append(name)
        params.sort()
        return params

    @classmethod
    def parse_to_callable(
        cls,
        raw_expr: str,
        parameters: dict[str, float] | None = None,
    ) -> Callable[[float], float]:
        """Parse mathematical string into a safe callable f(x). Accepts optional parameter mapping."""
        expr = cls.sanitize_expression(raw_expr)
        if not expr:
            raise MathSyntaxError("Lege formule opgegeven.")

        try:
            tree = ast.parse(expr, mode="eval")
        except SyntaxError as e:
            raise MathSyntaxError(f"Wiskundige syntaxfout: {e.msg}") from e

        param_dict = {k.lower(): float(v) for k, v in (parameters or {}).items()}

        # Validate AST nodes strictly
        for node in ast.walk(tree):
            if not isinstance(node, cls.ALLOWED_NODES):
                raise MathSyntaxError(f"Niet-toegestane bewerking: {type(node).__name__}")
            if isinstance(node, ast.Name):
                name = node.id.lower()
                if (
                    name != "x"
                    and name not in cls.ALLOWED_FUNCTIONS
                    and name not in cls.ALLOWED_CONSTANTS
                    and name not in param_dict
                ):
                    raise MathSyntaxError(f"Onbekende variabele of parameter: '{node.id}'")
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name) or node.func.id.lower() not in cls.ALLOWED_FUNCTIONS:
                    func_name = getattr(node.func, "id", "onbekend")
                    raise MathSyntaxError(f"Niet-toegestane functieaanroep: '{func_name}()'")

        def evaluate(x: float) -> float:
            return cls._eval_node(tree.body, x, param_dict)

        return evaluate

    @classmethod
    def _eval_node(cls, node: ast.AST, x: float, params: dict[str, float] | None = None) -> float:
        """Recursive safe evaluation of AST nodes without eval()."""
        p_dict = params or {}
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return float(node.value)
            raise MathSyntaxError("Alleen numerieke constanten toegestaan.")

        elif isinstance(node, ast.Name):
            name = node.id.lower()
            if name == "x":
                return float(x)
            if name in p_dict:
                return p_dict[name]
            if name in cls.ALLOWED_CONSTANTS:
                return cls.ALLOWED_CONSTANTS[name]
            raise MathSyntaxError(f"Variabele {name} niet gedefinieerd.")

        elif isinstance(node, ast.UnaryOp):
            val = cls._eval_node(node.operand, x, params)
            if isinstance(node.op, ast.USub):
                return -val
            elif isinstance(node.op, ast.UAdd):
                return val
            raise MathSyntaxError(f"Niet-ondersteunde unair operator: {type(node.op).__name__}")

        elif isinstance(node, ast.BinOp):
            left = cls._eval_node(node.left, x, params)
            right = cls._eval_node(node.right, x, params)

            if isinstance(node.op, ast.Add):
                return left + right
            elif isinstance(node.op, ast.Sub):
                return left - right
            elif isinstance(node.op, ast.Mult):
                return left * right
            elif isinstance(node.op, ast.Div):
                if abs(right) < 1e-12:
                    return float("nan")
                return left / right
            elif isinstance(node.op, ast.Pow):
                try:
                    # Prevent imaginary numbers for fractional powers of negatives
                    if left < 0 and not right.is_integer():
                        return float("nan")
                    res = left ** right
                    if isinstance(res, complex):
                        return float("nan")
                    return float(res)
                except (OverflowError, ValueError):
                    return float("nan")

            raise MathSyntaxError(f"Niet-ondersteunde binair operator: {type(node.op).__name__}")

        elif isinstance(node, ast.Call):
            func_name = node.func.id.lower()  # type: ignore[attr-defined]
            fn = cls.ALLOWED_FUNCTIONS[func_name]
            if len(node.args) != 1:
                raise MathSyntaxError(f"Functie '{func_name}' verwacht 1 argument.")
            arg_val = cls._eval_node(node.args[0], x, params)
            try:
                res = fn(arg_val)
                return float(res)
            except (ValueError, OverflowError, ZeroDivisionError):
                return float("nan")

        raise MathSyntaxError(f"Onbekend expressieknooppunt: {type(node).__name__}")

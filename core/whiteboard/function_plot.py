"""Mathematical function plot object model and numerical calculus analyzer for MarwanaOS.

Supports:
- Safe continuous and piecewise evaluation of f(x)
- Root finding (bisection and secant approximation)
- Extrema (local min/max detection)
- Intersection between two functions
- Tangent line generation at a given point
- Table of values generator
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Callable

from core.whiteboard.math_parser import SafeFunctionParser
from core.whiteboard.models.base import WhiteboardObject


@dataclass
class FunctionPlotObject(WhiteboardObject):
    """Dynamic mathematical function curve object: y = f(x)."""

    kind: str = "function_plot"
    expression: str = "x^2 - 4"
    name: str = "f"
    color: str = "#7C3AED"
    samples_count: int = 300
    domain_min: float | None = None
    domain_max: float | None = None
    parameters: dict[str, float] = field(default_factory=dict)

    # Cached callable
    _callable: Callable[[float], float] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.stroke = self.color
        self._compile()

    def _compile(self) -> None:
        try:
            self._callable = SafeFunctionParser.parse_to_callable(self.expression, parameters=self.parameters)
        except Exception:
            self._callable = None

    def set_parameter(self, param_name: str, value: float) -> None:
        """Update a parameter value and recompile."""
        self.parameters[param_name.lower()] = float(value)
        self._compile()

    def set_parameters(self, params: dict[str, float]) -> None:
        """Update multiple parameters and recompile."""
        for k, v in params.items():
            self.parameters[k.lower()] = float(v)
        self._compile()

    def evaluate(self, x: float) -> float:
        """Evaluate f(x). Returns float('nan') on domain errors or invalid expressions."""
        if self._callable is None:
            self._compile()
        if self._callable is None:
            return float("nan")
        try:
            return self._callable(x)
        except Exception:
            return float("nan")

    def bounds(self) -> tuple[float, float, float, float]:
        # Function curves extend dynamically across the viewport; default reasonable bounds
        d_min = self.domain_min if self.domain_min is not None else -50.0
        d_max = self.domain_max if self.domain_max is not None else 50.0
        return d_min, -50.0, d_max, 50.0

    def translate(self, dx: float, dy: float) -> None:
        # Translating a function shifts its expression: y - dy = f(x - dx) => y = f(x - dx) + dy
        pass

    def scale(self, sx: float, sy: float, origin_x: float, origin_y: float) -> None:
        pass

    def rotate(self, angle_deg: float, origin_x: float, origin_y: float) -> None:
        pass

    def hit_test(self, x: float, y: float, tolerance: float = 5.0) -> bool:
        if not self.visible:
            return False
        val = self.evaluate(x)
        if math.isnan(val) or math.isinf(val):
            return False
        # Renderer plots the curve at world_y = -f(x) (math y-axis points up,
        # canvas y-axis points down), so the hit test must use the same sign.
        return abs(y + val) <= tolerance

    def to_dict(self) -> dict[str, Any]:
        data = self.base_dict()
        data.update({
            "expression": self.expression,
            "name": self.name,
            "color": self.color,
            "domain_min": self.domain_min,
            "domain_max": self.domain_max,
            "parameters": dict(self.parameters),
        })
        return data

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> FunctionPlotObject:
        obj = cls(
            expression=str(d.get("expression", "x")),
            name=str(d.get("name", "f")),
            color=str(d.get("color") or d.get("stroke") or "#7C3AED"),
            domain_min=float(d["domain_min"]) if d.get("domain_min") is not None else None,
            domain_max=float(d["domain_max"]) if d.get("domain_max") is not None else None,
            parameters={k: float(v) for k, v in d.get("parameters", {}).items()},
        )
        cls.apply_base_dict(obj, d)
        return obj


class FunctionAnalyzer:
    """Numerical analysis algorithms for roots, extrema, tangents, and intersections."""

    @staticmethod
    def find_roots(
        f: Callable[[float], float],
        x_min: float,
        x_max: float,
        steps: int = 150,
        tol: float = 1e-5,
    ) -> list[float]:
        """Find approximate roots where f(x) = 0 using sign-change detection and bisection."""
        roots: list[float] = []
        dx = (x_max - x_min) / float(steps)

        prev_x = x_min
        prev_y = f(prev_x)

        for i in range(1, steps + 1):
            curr_x = x_min + i * dx
            curr_y = f(curr_x)

            if math.isnan(curr_y) or math.isinf(curr_y):
                prev_x, prev_y = curr_x, curr_y
                continue

            if math.isnan(prev_y) or math.isinf(prev_y):
                prev_x, prev_y = curr_x, curr_y
                continue

            # Exact hit
            if abs(curr_y) < tol:
                if not any(abs(r - curr_x) < 2 * tol for r in roots):
                    roots.append(round(curr_x, 4))
            # Sign change detected -> bisect
            elif (prev_y < 0 and curr_y > 0) or (prev_y > 0 and curr_y < 0):
                # Ensure no vertical asymptote artifact (e.g. 1/x)
                if abs(curr_y - prev_y) < 100.0:
                    a, b = prev_x, curr_x
                    for _ in range(25):
                        mid = (a + b) / 2.0
                        mid_y = f(mid)
                        if math.isnan(mid_y) or abs(mid_y) < tol:
                            a = mid
                            break
                        if (prev_y < 0 and mid_y < 0) or (prev_y > 0 and mid_y > 0):
                            a = mid
                        else:
                            b = mid
                    root = (a + b) / 2.0
                    if not any(abs(r - root) < 1e-3 for r in roots):
                        roots.append(round(root, 4))

            prev_x, prev_y = curr_x, curr_y

        return roots

    @staticmethod
    def find_intersections(
        f1: Callable[[float], float],
        f2: Callable[[float], float],
        x_min: float,
        x_max: float,
    ) -> list[tuple[float, float]]:
        """Find intersection points (x, y) where f1(x) = f2(x)."""
        diff_func = lambda x: f1(x) - f2(x)
        roots = FunctionAnalyzer.find_roots(diff_func, x_min, x_max)
        results = []
        for rx in roots:
            ry = f1(rx)
            if not math.isnan(ry) and not math.isinf(ry):
                results.append((rx, round(ry, 4)))
        return results

    @staticmethod
    def calculate_tangent(
        f: Callable[[float], float],
        x0: float,
        h: float = 1e-5,
    ) -> tuple[float, float] | None:
        """Return (slope m, y-intercept b) of tangent line y = m*x + b at x0."""
        y0 = f(x0)
        y_plus = f(x0 + h)
        y_minus = f(x0 - h)
        if math.isnan(y0) or math.isnan(y_plus) or math.isnan(y_minus):
            return None
        m = (y_plus - y_minus) / (2 * h)
        b = y0 - m * x0
        return round(m, 4), round(b, 4)

    @staticmethod
    def generate_value_table(
        f: Callable[[float], float],
        x_start: float,
        x_end: float,
        step: float = 1.0,
    ) -> list[tuple[float, float | str]]:
        """Generate a discrete table of [(x, f(x)), ...] values."""
        table: list[tuple[float, float | str]] = []
        curr = x_start
        while curr <= x_end + 1e-9:
            val = f(curr)
            display_val = round(val, 4) if not math.isnan(val) and not math.isinf(val) else "Niet gedefinieerd"
            table.append((round(curr, 2), display_val))
            curr += step
        return table

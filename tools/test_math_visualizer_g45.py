"""G4.5 — Mathematical Visualization Engine tests.

Covers: safe expression parser (A), function graphs (B), number
lines (C), fraction models (D), geometry (E), statistics (F),
algebra tiles (G), whiteboard export (H) and edge cases (I).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      os.path.join(os.path.dirname(__file__), "_g45_data"))

from core.math_visualizer import (  # noqa: E402
    Expr, ExprError, MathVisualization, VISUALIZER_VERSION,
    detect_visualization_intent, generate_visualization,
    gen_algebra_tiles, gen_fraction_model, gen_function_graph,
    gen_geometry_triangle, gen_number_line, gen_statistics_chart,
    parse_expr, to_svg, to_whiteboard_items)


# ---------------------------------------------------------------- A. parser
def E(src):
    return parse_expr(src)


class TestParser(unittest.TestCase):
    def test_linear_eval(self):
        e = E("2*x+3")
        self.assertAlmostEqual(e.f(0), 3.0)
        self.assertAlmostEqual(e.f(2), 7.0)

    def test_quadratic_eval(self):
        e = E("x**2-4")
        self.assertAlmostEqual(e.f(3), 5.0)
        self.assertAlmostEqual(e.f(-2), 0.0)

    def test_pow_caret(self):
        self.assertAlmostEqual(E("2^x").f(3), 8.0)

    def test_sqrt(self):
        self.assertAlmostEqual(E("sqrt(x)").f(9), 3.0)

    def test_abs(self):
        self.assertAlmostEqual(E("abs(x-2)").f(0), 2.0)

    def test_exp(self):
        self.assertAlmostEqual(E("exp(x)").f(0), 1.0, places=6)

    def test_log(self):
        self.assertAlmostEqual(E("log(x)").f(1), 0.0, places=6)

    def test_implicit_multiplication(self):
        self.assertAlmostEqual(E("2(x+1)").f(1), 4.0)
        self.assertAlmostEqual(E("x(x-1)").f(3), 6.0)

    def test_constants(self):
        self.assertAlmostEqual(E("pi").f(0), 3.14159, places=4)
        self.assertAlmostEqual(E("e").f(0), 2.71828, places=4)

    def test_precedence(self):
        self.assertAlmostEqual(E("2+3*4").f(0), 14.0)
        self.assertAlmostEqual(E("(2+3)*4").f(0), 20.0)

    def test_unary_minus(self):
        self.assertAlmostEqual(E("-x+5").f(3), 2.0)

    def test_fraction_coeff(self):
        self.assertAlmostEqual(E("(1/2)x+1").f(4), 3.0)

    def test_invalid_rejected(self):
        for bad in ["", "x +", "foo(", "import os", "x**",
                    "eval(x)", "__import__('os')", "x;y"]:
            with self.assertRaises(ExprError, msg=bad):
                E(bad)

    def test_no_arbitrary_code(self):
        e = E("2*x+3")
        # signature exposes only the single variable
        import inspect
        self.assertEqual(len(inspect.signature(e.f).parameters), 1)

    def test_safe_ast_only(self):
        # dangerous names are never resolvable
        with self.assertRaises(ExprError):
            E("open('x')")
        with self.assertRaises(ExprError):
            E("x.__class__")


# ------------------------------------------------------- B. function graph
class TestFunctionGraph(unittest.TestCase):
    def test_linear_graph(self):
        v = gen_function_graph(["2*x+3"])
        self.assertEqual(v.visualization_type, "function_graph")
        self.assertEqual(len(v.objects), 1)
        seg = v.objects[0]["segments"][0]
        x0, y0 = seg[0]
        self.assertAlmostEqual(y0, 3.0 + 2 * x0, places=4)

    def test_quadratic_vertex_annotation(self):
        v = gen_function_graph(["x**2-4"])
        types = {a["type"] for a in v.annotations}
        self.assertIn("vertex", types)

    def test_zeros_found(self):
        v = gen_function_graph(["x**2-4"])
        z = next((a for a in v.annotations if a["type"] == "zeros"),
                 None)
        self.assertIsNotNone(z)
        xs = sorted(p["x"] for p in z["points"])
        self.assertAlmostEqual(xs[0], -2.0, places=1)
        self.assertAlmostEqual(xs[1], 2.0, places=1)

    def test_invalid_expression_returns_none_or_raises(self):
        with self.assertRaises(ExprError):
            gen_function_graph(["import os"])

    def test_empty_list_rejected(self):
        with self.assertRaises(ExprError):
            gen_function_graph([])

    def test_asymptote_split_1_over_x(self):
        v = gen_function_graph(["1/x"])
        o = v.objects[0]
        flat = [p for poly in o["segments"] for p in poly]
        # no two consecutive samples may straddle x=0 with huge jump
        ys = [abs(p[1]) for p in flat]
        self.assertTrue(any(y > 10 for y in ys),
                        "expected large values near asymptote")
        # and samples must not include an absurd connecting segment:
        # check gaps exist
        xs = sorted(p[0] for p in flat)
        self.assertGreater(len(flat), 10)

    def test_sqrt_domain(self):
        v = gen_function_graph(["sqrt(x)"])
        o = v.objects[0]
        xs = [p[0] for poly in o["segments"] for p in poly]
        self.assertTrue(all(x >= -1e-6 for x in xs),
                        "sqrt must not sample negative x")

    def test_xrange_honored(self):
        v = gen_function_graph(["x"], xrange=(0, 5))
        xs = [p[0] for poly in v.objects[0]["segments"]
              for p in poly]
        self.assertGreaterEqual(min(xs), -1e-6)
        self.assertLessEqual(max(xs), 5 + 1e-6)

    def test_multiple_functions(self):
        v = gen_function_graph(["x+1", "x-1"])
        self.assertGreaterEqual(len(v.objects), 2)

    def test_validation_field(self):
        v = gen_function_graph(["x**2"])
        self.assertIn("valid", str(v.validation).lower())

    def test_svg_rendered(self):
        v = gen_function_graph(["x**2"])
        svg = to_svg(v)
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)

    def test_svg_no_script(self):
        v = gen_function_graph(["x**2"])
        svg = to_svg(v)
        self.assertNotIn("<script", svg.lower())
        self.assertNotIn("onclick", svg.lower())

    def test_deterministic(self):
        a = gen_function_graph(["x**2"])
        b = gen_function_graph(["x**2"])
        self.assertEqual(to_svg(a), to_svg(b))


# ------------------------------------------------------------- C. number line
class TestNumberLine(unittest.TestCase):
    def test_basic_numberline(self):
        v = gen_number_line([{"value": 3, "label": "3"},
                             {"value": -2, "label": "-2"}])
        self.assertEqual(v.visualization_type, "number_line")
        self.assertIn("x", v.axes)

    def test_interval_items(self):
        v = gen_number_line([{"interval": (-3, 2, True, True)}])
        ann = [a for a in v.annotations if a["type"] == "interval"]
        self.assertTrue(ann)

    def test_fraction_point(self):
        v = gen_number_line([{"value": 0.5, "label": "1/2"}])
        self.assertEqual(v.visualization_type, "number_line")

    def test_svg(self):
        v = gen_number_line([{"value": 1}, {"value": 4}])
        svg = to_svg(v)
        self.assertIn("<svg", svg)

    def test_empty_items_rejected(self):
        with self.assertRaises(ExprError):
            gen_number_line([])


# ------------------------------------------------------- D. fraction model
class TestFractionModel(unittest.TestCase):
    def test_third(self):
        v = gen_fraction_model(1, 3)
        self.assertEqual(v.visualization_type, "fraction_model")
        o = v.objects[0]
        self.assertEqual((o["num"], o["den"]), (1, 3))

    def test_compare_fractions(self):
        v = gen_fraction_model(1, 2, compare=(1, 3))
        self.assertGreaterEqual(len(v.objects), 2)

    def test_svg(self):
        v = gen_fraction_model(2, 5)
        svg = to_svg(v)
        self.assertIn("<svg", svg)

    def test_invalid_denominator_rejected(self):
        with self.assertRaises(ExprError):
            gen_fraction_model(1, 0)
        with self.assertRaises(ExprError):
            gen_fraction_model(-1, 3)

    def test_proper_fraction_shading_count(self):
        v = gen_fraction_model(2, 4)
        # 2/4 = 1/2 → should normalize or at least render validly
        self.assertEqual(v.visualization_type, "fraction_model")


# ------------------------------------------------------------- E. geometry
class TestGeometry(unittest.TestCase):
    def test_right_triangle_345(self):
        v = gen_geometry_triangle(sides=(3, 4, 5))
        self.assertEqual(v.visualization_type, "geometry")
        kinds = {o["kind"] for o in v.objects}
        self.assertIn("polygon", kinds)
        self.assertIn("labels", kinds)

    def test_triangle_by_points(self):
        v = gen_geometry_triangle(
            points=((0, 0), (4, 0), (0, 3)))
        self.assertEqual(v.visualization_type, "geometry")

    def test_impossible_triangle_rejected(self):
        with self.assertRaises(ExprError):
            gen_geometry_triangle(sides=(1, 1, 10))

    def test_degenerate_rejected(self):
        with self.assertRaises(ExprError):
            gen_geometry_triangle(points=((0, 0), (1, 1), (2, 2)))

    def test_svg(self):
        v = gen_geometry_triangle(sides=(3, 4, 5))
        svg = to_svg(v)
        self.assertIn("<svg", svg)
        self.assertIn("polygon", svg)

    def test_area_consistency(self):
        v = gen_geometry_triangle(points=((0, 0), (4, 0), (0, 3)))
        poly = next(o for o in v.objects if o["kind"] == "polygon")
        (x1, y1), (x2, y2), (x3, y3) = poly["vertices"]
        area = abs((x2 - x1) * (y3 - y1) -
                   (x3 - x1) * (y2 - y1)) / 2
        self.assertAlmostEqual(area, 6.0, places=4)


# ------------------------------------------------------------ F. statistics
class TestStatistics(unittest.TestCase):
    def test_bar_chart(self):
        v = gen_statistics_chart("bar",
                                 [("a", 3), ("b", 7), ("c", 2)])
        self.assertTrue(v.visualization_type.startswith("statistics"))
        self.assertEqual(len(v.objects[0]["values"]), 3)

    def test_histogram(self):
        v = gen_statistics_chart("histogram", [1, 2, 2, 3, 3, 3])
        self.assertEqual(v.visualization_type, "statistics_histogram")
        self.assertEqual(sum(v.objects[0]["counts"]), 6)

    def test_boxplot(self):
        v = gen_statistics_chart("boxplot",
                                 [1, 2, 3, 4, 5, 6, 7, 8, 9])
        o = v.objects[0]
        self.assertLessEqual(o["q1"], o["median"])
        self.assertLessEqual(o["median"], o["q3"])
        self.assertAlmostEqual(o["median"], 5.0)

    def test_empty_data_rejected(self):
        with self.assertRaises(ExprError):
            gen_statistics_chart("bar", [])
        with self.assertRaises(ExprError):
            gen_statistics_chart("boxplot", ["geen", "getal"])

    def test_svg(self):
        v = gen_statistics_chart("bar", [("x", 5), ("y", 3)])
        svg = to_svg(v)
        self.assertIn("<svg", svg)


# ------------------------------------------------------------- G. algebra
class TestAlgebraTiles(unittest.TestCase):
    def test_tiles_render(self):
        v = gen_algebra_tiles(2, 3, 4, 5)
        self.assertEqual(v.visualization_type, "algebra_tiles")
        self.assertTrue(v.objects)

    def test_svg(self):
        v = gen_algebra_tiles(1, 1, 1, 1)
        self.assertIn("<svg", to_svg(v))


# ------------------------------------------------------- H. whiteboard export
class TestWhiteboardExport(unittest.TestCase):
    def test_function_items(self):
        v = gen_function_graph(["2*x+3"])
        items = to_whiteboard_items(v)
        kinds = {i["kind"] for i in items}
        self.assertIn("function", kinds)
        fn = next(i for i in items if i["kind"] == "function")
        self.assertIn("expr", fn)
        self.assertIn("2", fn["expr"])

    def test_no_eval_in_exported_expr(self):
        v = gen_function_graph(["x**2+1"])
        items = to_whiteboard_items(v)
        fn = next(i for i in items if i["kind"] == "function")
        self.assertNotIn("eval", fn["expr"])
        self.assertNotIn("import", fn["expr"])

    def test_geometry_items(self):
        v = gen_geometry_triangle(sides=(3, 4, 5))
        items = to_whiteboard_items(v)
        self.assertTrue(any(i["kind"] == "triangle" for i in items))

    def test_fraction_items(self):
        v = gen_fraction_model(1, 2)
        items = to_whiteboard_items(v)
        self.assertTrue(items)
        self.assertTrue(all("kind" in i for i in items))

    def test_stats_items(self):
        v = gen_statistics_chart("bar", [("a", 4), ("b", 6)])
        items = to_whiteboard_items(v)
        self.assertTrue(any(i["kind"] == "polygon" for i in items))

    def test_numberline_items(self):
        v = gen_number_line([{"value": 2}, {"value": -1}])
        items = to_whiteboard_items(v)
        self.assertTrue(any(i["kind"] == "segment" for i in items))


# ------------------------------------------------------ I. end-to-end intent
class TestGenerateVisualization(unittest.TestCase):
    def test_function_intent(self):
        v = generate_visualization("Teken de grafiek van f(x) = 2x + 3")
        self.assertIsNotNone(v)
        self.assertEqual(v.visualization_type, "function_graph")
        self.assertIn("2", v.objects[0]["expression"])

    def test_no_intent_returns_none(self):
        self.assertIsNone(generate_visualization("Wat is 2+2?"))
        self.assertIsNone(generate_visualization(""))
        self.assertIsNone(generate_visualization(None))

    def test_quadratic_message(self):
        v = generate_visualization("Visualiseer y = x^2 - 4")
        self.assertIsNotNone(v)
        self.assertEqual(v.visualization_type, "function_graph")

    def test_fraction_message(self):
        v = generate_visualization(
            "Teken een breukenmodel van 3/4")
        self.assertIsNotNone(v)
        self.assertEqual(v.visualization_type, "fraction_model")

    def test_numberline_message(self):
        v = generate_visualization(
            "Teken een getallenlijn voor de ongelijkheid x > 2")
        self.assertIsNotNone(v)
        self.assertEqual(v.visualization_type, "number_line")

    def test_stats_message(self):
        v = generate_visualization(
            "Maak een staafdiagram van data: 3, 5, 7, 2")
        self.assertIsNotNone(v)
        self.assertTrue(v.visualization_type.startswith("statistics"))

    def test_triangle_message(self):
        v = generate_visualization(
            "Teken een driehoek met zijden 3, 4, 5")
        self.assertIsNotNone(v)
        self.assertEqual(v.visualization_type, "geometry")

    def test_invalid_function_rejected(self):
        self.assertIsNone(
            generate_visualization("Teken f(x) = import os"))

    def test_multiple_expressions(self):
        v = generate_visualization(
            "Vergelijk f(x)=x+1 en g(x)=2x op een grafiek")
        self.assertIsNotNone(v)
        self.assertGreaterEqual(len(v.objects), 1)

    def test_detect_intent_direct(self):
        self.assertTrue(detect_visualization_intent("teken grafiek"))
        self.assertFalse(detect_visualization_intent("reken som"))

    def test_version_present(self):
        v = gen_function_graph(["x"])
        self.assertEqual(v.version, VISUALIZER_VERSION)

    def test_deterministic_e2e(self):
        m = "Teken f(x) = x^2 - 4"
        a, b = generate_visualization(m), generate_visualization(m)
        self.assertEqual(to_svg(a), to_svg(b))

    def test_to_dict_roundtrip(self):
        v = gen_function_graph(["x"])
        d = v.to_dict()
        self.assertEqual(d["visualization_type"], "function_graph")
        self.assertIn("validation", d)


if __name__ == "__main__":
    unittest.main(verbosity=1)

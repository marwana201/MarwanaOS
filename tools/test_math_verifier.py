"""Tests for MARWANA AI Math Verifier."""
from fractions import Fraction
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.math_verifier import (
    Polynomial,
    VerificationStatus,
    parse_polynomial,
    verify_algebraic_equivalence,
    verify_area_between_curves,
    verify_definite_integral,
    verify_equation,
    verify_intersections,
    verify_math_response,
    verify_primitive,
)


def test_polynomial_basics():
    p = parse_polynomial("x^2 - 2x + 1")
    assert p.degree == 2
    assert p(1) == 0
    assert p(0) == 1
    assert p(2) == 1
    # Derivative
    dp = p.derivative()
    assert dp.to_string() == "2x - 2"
    # Antiderivative of x^2 is (1/3)x^3
    p_x2 = parse_polynomial("x^2")
    F_x2 = p_x2.integrate()
    assert F_x2.coeffs[3] == Fraction(1, 3)


def test_definite_integrals():
    # int_0^3 x^2 dx = 9
    res1 = verify_definite_integral("x^2", 0, 3, claimed_val=9)
    assert res1.status == VerificationStatus.VERIFIED
    assert res1.expected == "9"
    assert "9" in res1.to_diagnostics_string()

    # int_0^1 2x dx = 1
    res2 = verify_definite_integral("2x", 0, 1, claimed_val=1)
    assert res2.status == VerificationStatus.VERIFIED
    assert res2.expected == "1"

    # Incorrect integral value: claimed 10 instead of 9
    res_wrong = verify_definite_integral("x^2", 0, 3, claimed_val=10)
    assert res_wrong.status == VerificationStatus.INCORRECT
    assert res_wrong.expected == "9"
    assert res_wrong.found == "10"

    # Verification of primitive function
    # Correct primitive of 8x + 2 is 4x^2 + 2x
    res_prim_ok = verify_primitive("8x + 2", "4x^2 + 2x")
    assert res_prim_ok.status == VerificationStatus.VERIFIED

    # Incorrect primitive of 8x + 2: 4x^2 + x
    res_prim_bad = verify_primitive("8x + 2", "4x^2 + x")
    assert res_prim_bad.status == VerificationStatus.INCORRECT


def test_intersections():
    # f(x) = x^2 and g(x) = 2x -> intersections at (0, 0) and (2, 4)
    res = verify_intersections("x^2", "2x", claimed_points=[(0, 0), (2, 4)])
    assert res.status == VerificationStatus.VERIFIED
    assert "(0, 0)" in res.expected
    assert "(2, 4)" in res.expected

    # Functions without real intersections: x^2 + 4 and 0
    res_no_roots = verify_intersections("x^2 + 4", "0")
    assert res_no_roots.status == VerificationStatus.VERIFIED
    assert "geen reële snijpunten" in res_no_roots.summary

    # Incomplete intersection claim
    res_incomplete = verify_intersections("x^2", "2x", claimed_points=[(0, 0)])
    assert res_incomplete.status == VerificationStatus.INCORRECT


def test_area_between_curves():
    # Standard classroom problem: f(x) = 2x and g(x) = x^2 on [0, 2]
    # Correct geometric area is 4/3
    res1 = verify_area_between_curves("2x", "x^2", 0, 2, claimed_area="4/3")
    assert res1.status == VerificationStatus.VERIFIED
    assert res1.expected == "4/3"

    # Reverse order: f(x) = x^2, g(x) = 2x on [0, 2] must still yield 4/3
    res2 = verify_area_between_curves("x^2", "2x", 0, 2, claimed_area="4/3")
    assert res2.status == VerificationStatus.VERIFIED
    assert res2.expected == "4/3"

    # Historical model hallucination check: model splitting at x=1 and getting 8/3
    res_error = verify_area_between_curves("x^2", "2x", 0, 2, claimed_area="8/3")
    assert res_error.status == VerificationStatus.INCORRECT
    assert res_error.expected == "4/3"
    assert res_error.found == "8/3"
    assert "8/3 is onjuist" in res_error.summary

    # Interval with interior intersection: f(x) = x, g(x) = x^3 on [-1, 1]
    # Intersects at x = -1, 0, 1. Area = int_{-1}^0 (x^3 - x)dx + int_0^1 (x - x^3)dx = 1/4 + 1/4 = 1/2
    res_multi = verify_area_between_curves("x", "x^3", -1, 1, claimed_area="1/2")
    assert res_multi.status == VerificationStatus.VERIFIED
    assert res_multi.expected == "1/2"


def test_algebra():
    # Expanding brackets: (x - 2)(x + 3) == x^2 + x - 6
    res_eq = verify_algebraic_equivalence("(x - 2) * (x + 3)", "x^2 + x - 6")
    assert res_eq.status == VerificationStatus.VERIFIED

    # Incorrect expansion
    res_bad = verify_algebraic_equivalence("(x - 2) * (x + 3)", "x^2 - x - 6")
    assert res_bad.status == VerificationStatus.INCORRECT

    # Solving equation: x^2 - 4 = 0 -> x = -2, 2
    res_sol = verify_equation("x^2 - 4", "0", claimed_solutions=[-2, 2])
    assert res_sol.status == VerificationStatus.VERIFIED

    # Incomplete solution
    res_sol_bad = verify_equation("x^2 - 4", "0", claimed_solutions=[2])
    assert res_sol_bad.status == VerificationStatus.INCORRECT


def test_robustness_and_safety():
    # Empty input
    assert verify_math_response("", "") is None
    assert verify_math_response("Hallo!", "Hoi!") is None

    # Non-mathematical questions
    assert verify_math_response("Wat is de hoofdstad van Frankrijk?", "Parijs.") is None
    assert verify_math_response("Hoe schrijf ik een loop in Python?", "Gebruik for i in range(10):") is None

    # Malicious / unsafe input syntax: ast must reject imports, exec, eval safely
    unsafe_samples = [
        "__import__('os').system('dir')",
        "eval('2+2')",
        "open('/etc/passwd')",
        "lambda x: x+1",
        "x.attribute",
    ]
    for sample in unsafe_samples:
        res = verify_definite_integral(sample, 0, 1)
        assert res.status == VerificationStatus.UNSUPPORTED, f"Expected UNSUPPORTED for unsafe input '{sample}'"

    # Unsupported advanced functions (trigonometric/exponential non-polynomials)
    res_trig = verify_definite_integral("sin(x)", 0, 1)
    assert res_trig.status == VerificationStatus.UNSUPPORTED

    # Very long / malformed input
    res_malformed = verify_definite_integral("x ++-- 2 **", 0, 1)
    assert res_malformed.status == VerificationStatus.UNSUPPORTED


def test_full_response_extraction():
    # Test checking a full prompt and assistant answer containing a boxed result
    prompt = "Hoe integreer je f(x)=8x+2 van 2 tot 4"
    answer_correct = (
        "Hier is de berekening stap voor stap:\n"
        "F(x) = 4x^2 + 2x\n"
        "F(4) - F(2) = 72 - 20 = \\boxed{52}\n"
    )
    res_ok = verify_math_response(prompt, answer_correct)
    assert res_ok is not None
    assert res_ok.status == VerificationStatus.VERIFIED
    assert res_ok.expected == "52"

    answer_incorrect = (
        "Hier is de berekening:\n"
        "\\boxed{40}\n"
    )
    res_bad = verify_math_response(prompt, answer_incorrect)
    assert res_bad is not None
    assert res_bad.status == VerificationStatus.INCORRECT
    assert res_bad.expected == "52"
    assert res_bad.found == "40"


def main():
    test_polynomial_basics()
    test_definite_integrals()
    test_intersections()
    test_area_between_curves()
    test_algebra()
    test_robustness_and_safety()
    test_full_response_extraction()
    print("All Math Verifier tests passed successfully!")


if __name__ == "__main__":
    main()

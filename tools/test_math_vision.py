"""G2.5 unit tests for core/ai_math_vision.py (no model calls)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import ai_math_vision as mv


def test_instruction_appended_once():
    msg = "Wat staat er op deze afbeelding?"
    out = mv.apply_vision_instruction(msg)
    assert mv._INSTRUCTION_MARKER in out
    assert out.count(mv._INSTRUCTION_MARKER) == 1
    assert mv.apply_vision_instruction(out) == out  # idempotent


def test_instruction_empty_message():
    out = mv.apply_vision_instruction("")
    assert mv._INSTRUCTION_MARKER in out


def test_detect_math_context_positive():
    for q in ["Los deze vergelijking op", "Wat is deoppervlakte van de driehoek?",
              "Controleer mijn uitwerking", "Welke hoeken zijn gelijk?",
              "Bereken de integraal", "Wat staat er op deze afbeelding?"]:
        assert mv.detect_math_context(q), q


def test_detect_math_context_negative():
    for q in ["Wie is de president van Frankrijk?", "Vertaal dit naar het Engels"]:
        assert not mv.detect_math_context(q), q


def test_analyze_expressions():
    text = "De breuk is 3/4 en de vergelijking is 2x + 6 = 14. " \
           "Bovendien $x^2 - 4 = 0$."
    a = mv.analyze_response(text)
    assert any("3/4" in e for e in a.expressions)
    assert any("=" in e for e in a.expressions)


def test_analyze_objects_and_geometry():
    text = "Het is een rechthoekige driehoek met een middellijn. " \
           "De twee zijden zijn even lang en de hoeken zijn gelijk."
    a = mv.analyze_response(text)
    assert "driehoek" in a.objects
    assert "rechthoek" in a.objects or "rechthoekige" in " ".join(a.objects)
    assert a.geometry_claims  # even lang / gelijk / middellijn


def test_analyze_uncertainty_detected():
    text = "Ik kan de noemer niet met zekerheid lezen; de schaal is onduidelijk."
    a = mv.analyze_response(text)
    assert a.has_uncertainty
    assert a.uncertainty_phrases


def test_analyze_confident_answer_no_uncertainty():
    text = "De vergelijking is 2x + 6 = 14, dus x = 4."
    a = mv.analyze_response(text)
    assert not a.has_uncertainty


def test_analyze_empty_and_bounds():
    assert mv.analyze_response("").answer_chars == 0
    text = "onduidelijk " * 50 + " ".join(f"{i}/7" for i in range(30))
    a = mv.analyze_response(text)
    assert len(a.expressions) <= 8
    assert len(a.uncertainty_phrases) <= 6
    d = a.to_dict()
    assert set(d) == {"expressions", "objects", "geometry_claims",
                      "uncertainty_phrases", "has_uncertainty", "answer_chars"}


def test_detect_math_context_broad_vision_questions():
    # Generic image questions still count as vision/math context.
    assert mv.detect_math_context("Beschrijf deze grafiek")
    assert mv.detect_math_context("Analyseer deze tabel")


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  ok  {fn.__name__}")
        except Exception as exc:
            failed += 1
            print(f"FAIL  {fn.__name__}: {exc}")
    print(f"\n=== {len(tests) - failed} PASS / {failed} FAIL ===")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core.ai_lab as lab

class FakeMathStream:
    def __init__(self, content):
        self.lines = [
            json.dumps({"message": {"content": content}, "done": False}).encode("utf-8") + b"\n",
            json.dumps({"done": True, "prompt_eval_count": 450, "eval_count": 20, "prompt_eval_duration": 100000000, "eval_duration": 200000000}).encode("utf-8") + b"\n"
        ]
    def __iter__(self):
        return iter(self.lines)
    def close(self): pass
    def __enter__(self): return self
    def __exit__(self, *args): return False

orig_status = lab.ollama_status
orig_url = lab.urlopen
try:
    lab.ollama_status = lambda: (True, [{"name": "test-model"}], "beschikbaar")

    # Test 1: Correct integral
    lab.urlopen = lambda req, timeout=0: FakeMathStream("Integraal: \\boxed{52}")
    diag1 = {}
    chunks1 = list(lab.ollama_chat_stream("test-model", [], "Hoe integreer je f(x)=8x+2 van 2 tot 4", diagnostics=diag1))
    full1 = "".join(chunks1)
    assert "Math Verifier:** ✓" in full1, f"Expected verified badge, got: {full1}"
    assert "VERIFIED" in diag1.get("math_verifier", "")
    print("Test 1 (Correct integral) -> VERIFIED passed!")

    # Test 2: Hallucinated area (8/3 instead of 4/3)
    lab.urlopen = lambda req, timeout=0: FakeMathStream("Oppervlakte: \\boxed{\\frac{8}{3}}")
    diag2 = {}
    chunks2 = list(lab.ollama_chat_stream("test-model", [], "Oppervlakte tussen f(x)=2x en g(x)=x^2 op [0, 2]", diagnostics=diag2))
    full2 = "".join(chunks2)
    assert "Math Verifier (Correctie):" in full2, f"Expected correction badge, got: {full2}"
    assert "4/3" in full2, "Expected 4/3 in correction"
    assert "INCORRECT" in diag2.get("math_verifier", "")
    print("Test 2 (Hallucinated area correction) -> INCORRECT + Correction passed!")

    # Test 3: Normal non-math text
    lab.urlopen = lambda req, timeout=0: FakeMathStream("Parijs is de hoofdstad van Frankrijk.")
    diag3 = {}
    chunks3 = list(lab.ollama_chat_stream("test-model", [], "Wat is de hoofdstad van Frankrijk?", diagnostics=diag3))
    full3 = "".join(chunks3)
    assert "Math Verifier" not in full3, "Non-math must not have verifier badges"
    assert "math_verifier" not in diag3, "Non-math must not have math_verifier diagnostic"
    print("Test 3 (Non-math clean pass-through) -> passed!")

finally:
    lab.ollama_status = orig_status
    lab.urlopen = orig_url

print("All end-to-end integration checks passed successfully!")

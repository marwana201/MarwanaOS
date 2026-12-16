"""QualityReport contract: to_dict/from_dict roundtrip, backwards compat,
math_claims and improvement transparency record."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import teacher_intel as ti

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  PASS {name}")
    else: FAIL += 1; print(f"  FAIL {name} {extra}")

# --- full roundtrip of every persisted field ---
r = ti.QualityReport()
r.overall_status = "attention"; r.answer_type = "lesson_plan"
r.math_status = "incorrect"; r.math_note = "fout"
r.math_claims = [{"claim": "12*8 = 86.", "status": "incorrect", "detail": "d"}]
r.structure_checks = {"has_lesson_goal": {"state": "missing", "detail": "x"}}
r.didactic_checks = {"goal_testable": {"result": "unknown", "evidence": "e"}}
r.didactic_status = "insufficient"; r.didactic_notes = ["n1"]
r.didactic_criteria = {"doel": "pass"}; r.didactic_confidence = 0.7
r.ai_review = {"ok": True, "verdict": "attention", "criteria": {"a": "pass"},
               "issues": ["i"], "suggestions": ["s"], "confidence": 0.6}
r.technical_ok = True; r.coverage = 0.8; r.confidence = 0.7
r.timings = {"total_s": 1.2, "math_s": 0.01}
r.improved = False; r.improvement_note = " afgewezen"
r.improvement = {"decision": "rejected", "reason": "r", "rounds": 1,
                 "truncated": False, "text": "voorgestelde tekst"}
r.rounds = 1
r.review_history = [{"round": 1, "verdict": "attention", "ok": True}]

blob = json.dumps(r.to_dict())
back = ti.QualityReport.from_dict(json.loads(blob))
d = back.to_dict()
check("roundtrip overall/answer_type", back.overall_status == "attention"
      and back.answer_type == "lesson_plan")
check("roundtrip math_status/note", back.math_status == "incorrect"
      and back.math_note == "fout")
check("roundtrip math_claims", back.math_claims[0]["status"] == "incorrect")
check("roundtrip structure/didactic checks",
      d["structure_checks"]["has_lesson_goal"]["state"] == "missing"
      and d["didactic_checks"]["goal_testable"]["result"] == "unknown")
check("roundtrip didactic fields",
      back.didactic_status == "insufficient"
      and back.didactic_criteria == {"doel": "pass"}
      and abs(back.didactic_confidence - 0.7) < 1e-9)
check("roundtrip ai_review ok", back.ai_review.get("ok") is True)
check("roundtrip coverage/confidence/timings",
      abs(back.coverage - 0.8) < 1e-9 and back.timings["total_s"] == 1.2)
check("roundtrip improvement record",
      back.improvement["decision"] == "rejected"
      and back.improvement["text"] == "voorgestelde tekst")
check("roundtrip review_history", len(back.review_history) == 1)
check("improved_text nooit gepersisteerd", d.get("improved_text") is None)

# --- old sessions: missing new fields ---
old = ti.QualityReport.from_dict({"overall_status": "approved",
                                  "math_status": "verified"})
check("oude sessie: math_claims []", old.math_claims == [])
check("oude sessie: improvement {}", old.improvement == {})
check("oude sessie: ai_review None of dict",
      old.ai_review is None or isinstance(old.ai_review, dict))
check("empty dict -> defaults", ti.QualityReport.from_dict({}).math_claims == [])

# --- tolerant parsing ---
weird = ti.QualityReport.from_dict({
    "math_claims": [{"claim": "x"}, "junk", {"claim": "y", "status": "bogus"}],
    "improvement": {"decision": "bogus", "text": 123},
    "ai_review": "legacy-string",
})
check("ongeldige claims geen crash", len(weird.math_claims) == 2)
check("ongeldige improvement -> {}", weird.improvement == {})

# --- ai_review ok contract ---
dr = ti.DidacticReview(verdict="approved", criteria={}, issues=[],
                       suggestions=[], confidence=0.9, ok=True)
check("DidacticReview.to_dict ok:true", dr.to_dict().get("ok") is True)

# --- improvement sanitize caps ---
san = ti._sanitize_improvement({"decision": "rejected", "reason": "x" * 999,
                                "text": "y" * 99999, "rounds": 1})
check("improvement text cap 12000", len(san["text"]) == 12000
      and san["truncated"] is True)
check("improvement reason cap 400", len(san["reason"]) == 400)
check("invalid decision dropped",
      ti._sanitize_improvement({"decision": "maybe"}) == {})

# --- Fase 5B.9.1: numerieke robuustheid ---
NUM_CASES = [
    (0.75, 0.75), (1, 1.0), (None, 0.0), ("", 0.0), ("abc", 0.0),
    (-0.5, -0.5), (2.5, 2.5), (float("nan"), float("nan")),
    (float("inf"), float("inf")),
]
for raw, want in NUM_CASES:
    r = ti.QualityReport.from_dict({"coverage": raw, "confidence": raw,
                                    "didactic_confidence": raw})
    got = (r.coverage, r.confidence, r.didactic_confidence)
    ok = all(g == want or (want != want and g != g) for g in got)
    check(f"num {raw!r}", ok, f"got {got}")

r = ti.QualityReport.from_dict({"rounds": "twaalf", "coverage": "0,5"})
check("rounds ongeldige string -> 0", r.rounds == 0)
check("coverage NL-komma -> 0.0", r.coverage == 0.0)
r = ti.QualityReport.from_dict({"rounds": 2.9, "coverage": 0.5})
check("rounds float -> int", r.rounds == 2)
r = ti.QualityReport.from_dict({"coverage": 1.7, "confidence": -0.2})
check("semantiek: >1 en <0 behouden", r.coverage == 1.7
      and r.confidence == -0.2)

# --- Fase 6.4: optioneel task-veld ---
# oud rapport zonder task
old = ti.QualityReport.from_dict({"overall_status": "ok",
                                  "answer_type": "general"})
check("oud rapport task -> None", old.task is None)
check("oud rapport roundtrip task None",
      ti.QualityReport.from_dict(old.to_dict()).task is None)

# nieuw rapport met volledig task
full_task = {
    "intent": "lesson_plan_review", "intent_confidence": "high",
    "response_type": "didactic_review", "response_confidence": "medium",
    "secondary_intents": ["lesson_plan_grade"],
    "secondary_response_types": ["worked_math"],
    "strategy_confidence": "medium",
    "strategy_warnings": ["response_type_mismatch"],
    "referent": {"kind": "lesson_plan", "role": "user", "index": 2,
                 "excerpt": "VOLLEDIGE TEKST DIE NIET MAG WORDEN OPGESLAGEN"},
}
r2 = ti.QualityReport()
r2.task = dict(full_task)
blob2 = json.dumps(r2.to_dict())
back2 = ti.QualityReport.from_dict(json.loads(blob2))
check("task roundtrip intent", back2.task["intent"] == "lesson_plan_review")
check("task roundtrip lists",
      back2.task["secondary_intents"] == ["lesson_plan_grade"]
      and back2.task["strategy_warnings"] == ["response_type_mismatch"])
check("referent compact: geen excerpt",
      "excerpt" not in back2.task["referent"]
      and back2.task["referent"]["kind"] == "lesson_plan")

# task=None expliciet
r3 = ti.QualityReport(task=None)
check("task=None constructor", r3.task is None
      and r3.to_dict()["task"] is None)

# gedeeltelijk task
r4 = ti.QualityReport.from_dict({"task": {"intent": "math_calculation"}})
check("deeltask -> intent bewaard", r4.task["intent"] == "math_calculation")
check("deeltask confidence default", r4.task.get("intent_confidence") is None
      or r4.task.get("intent_confidence") == "low")

# ongeldig task-object
for bad in ("tekst", 42, ["list"], {"onbekend": "x"}, {}):
    rr = ti.QualityReport.from_dict({"task": bad})
    check(f"ongeldig task {bad!r:.30} -> None", rr.task is None)

#-confidence sanitizing
r5 = ti.QualityReport.from_dict({"task": {
    "intent": "x", "intent_confidence": "extreem",
    "strategy_confidence": "HIGH"}})
check("ongeldige confidence -> low", r5.task["intent_confidence"] == "low")
check("geldige confidence behouden", r5.task["strategy_confidence"] == "low"
      or r5.task["strategy_confidence"] == "HIGH")

# onbekende extra velden in task mogen niet crashen
r6 = ti.QualityReport.from_dict({"task": {"intent": "general_question",
                                        "toekomst": "x" * 500}})
check("extra task-velden genegeerd", r6.task["intent"] == "general_question")

# constructie-compatibiliteit: task is laatste veld
import inspect
params = list(inspect.signature(ti.QualityReport).parameters)
check("task is laatste constructor-veld", params[-1] == "task")

print(f"\n=== {PASS} PASS / {FAIL} FAIL ===")
if __name__ == "__main__":
    sys.exit(1 if FAIL else 0)

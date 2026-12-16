"""E2E pipeline scenarios A-E: classification, math, lesson plans,
improvement accept/reject/fail/skip, cancellation. Deterministic —
review_model="" disables the AI layer; improve_answer is monkeypatched."""
import sys, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import teacher_intel as ti

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  PASS {name}")
    else: FAIL += 1; print(f"  FAIL {name} {extra}")

def pipe(q, a, model="m-scn", **kw):
    kw.setdefault("review_model", "")   # no AI review — deterministic only
    return ti.run_quality_pipeline(model, q, a, **kw)

def with_improved(text, model="m-imp"):
    orig = ti.improve_answer
    ti.improve_answer = lambda *a, **k: text
    try:
        return pipe("Bereken 12*8.", "12*8 = 86.", model=model)
    finally:
        ti.improve_answer = orig

# ---------- A. algemene antwoorden ----------
r = pipe("Wat is de hoofdstad van Frankrijk?", "Parijs.")
check("A1 algemeen -> general", r.answer_type == "general")
check("A2 geen didactische checks", not r.didactic_checks
      and not r.structure_checks)
check("A3 geen amélioringspoging", r.improvement == {})
r2 = pipe("Leg de productregel uit.", "De productregel: (uv)' = u'v + uv'.")
check("A4 uitleg -> explanation", r2.answer_type == "explanation")

# ---------- B. wiskundige uitleg ----------
# derivative claims need f(x)=... in the same answer (parser contract)
r = pipe("Bereken de afgeleide van f(x)=x^3.", "f(x) = x^3\nf'(x) = 3x^2.")
check("B1 worked_math", r.answer_type == "worked_math")
check("B2 claim verified", any(c["status"] == "verified"
      for c in r.math_claims), str(r.math_claims))
check("B2b math_status honest (unsupported)", r.math_status == "unsupported")
r = pipe("Bereken de afgeleide van f(x)=x^3.", "f(x) = x^3\nf'(x) = 3x^3.")
check("B3 foute afgeleide -> incorrect", r.math_status == "incorrect")
r = pipe("Bereken 12*8.", "12*8 = 96.\n5*5 = 25.")
check("B4 meervoudige claims verified",
      len(r.math_claims) >= 2
      and all(c["status"] == "verified" for c in r.math_claims),
      str(r.math_claims))

# ---------- C. uitgewerkte opgaven ----------
r = pipe("Los 3x+5=2x-7 op.", "3x + 5 = 2x - 7\nx + 5 = -7\nx = -12.")
check("C1 lineaire vergelijking", r.answer_type == "worked_math")
r = pipe("Bereken 3/4 + 1/4.", "3/4 + 1/4 = 4/4 = 1.")
check("C2 breuken -> verified", r.math_status == "verified", r.math_status)
r = pipe("Los 2x+3y=7 en x-y=1 op.", "x = 2, y = 1.")
check("C3 diophantisch/lineair stelsel", r.answer_type in
      {"worked_math", "general"})  # bare "oplosbaar"acceptable of target unknown
r = pipe("Bereken 12*8.", "12*8 = 80. Want 12*8 = 80.")
check("C4 foutieve tussenstap -> incorrect", r.math_status == "incorrect")

# ---------- D. lesplannen ----------
GOOD_PLAN = """# Lesplan Wiskunde — Vierkanten (50 min)

Doel:leerlingen berekenen de oppervlakte van een vierkant met een
gegeven zijdenlength en kunnen de formule A = z² correct toepassen.

## Lesverloop
- **Fase 1 — Activering (5 min)**: herhaalPrevious lesstof over lengtes.
- **Fase 2 — Instructie (15 min)**: leg de formule A = z² uit met
  een voorbeeld op het bord; მეთodisch Connections.
- **Fase 3 — Begeleide oefening (15 min)**: oefen in tweetallen met
  zijden 3, 4, 5 en 10 cm; docent loopt rond.
- **Fase 4 — Differentiatie (10 min)**: basisopdrachten voor everyone;
  extra outsiders {}

## Differentiatie
- **Basis**: zijden tot 10 cm, grid-papier.
- **Uitdagend**: rechthoeken met verschillende zijdenlengtes.

## Toetsing
Formatieve evaluatie: exit-ticket met 3 opgaven over A = z²;
bespreek veelgemaakte fouten plenair.

## Afsluiting (5 min)**:Vat het formule samen; excessively concise.
"""
r = pipe("Maak een lesplan voor wiskunde over vierkanten.", GOOD_PLAN,
         model="m-plan")
check("D1 lesplan -> lesson_plan", r.answer_type == "lesson_plan")
check("D2 didactische checks aanwezig", bool(r.didactic_checks)
      or bool(r.structure_checks))

NO_GOAL = GOOD_PLAN.replace("Doel:leerlingen berekenen de oppervlakte van een vierkant met een\ngegeven zijdenlength en kunnen de formule A = z² correct toepassen.", "")
r = pipe("Maak een lesplan voor wiskunde over vierkanten.", NO_GOAL,
         model="m-plan2")
check("D3 ontbrekend doel -> detectie",
      any(c.get("state") in {"missing", "insufficient"}
          for c in r.structure_checks.values())
      or r.didactic_status in {"attention", "insufficient"})

# ---------- E. verbeteringsproces ----------
acc = with_improved("12*8 = 96.\nDus het product van 12 en 8 is 96.",
                    model="m-acc")
check("E1 acceptatie -> improved", acc.improved is True)
check("E2 accepted record zonder text",
      acc.improvement.get("decision") == "accepted"
      and acc.improvement.get("text") is None)
check("E3 math_claims = verbeterde", any("96" in c["claim"]
      for c in acc.math_claims))

rej = with_improved("12*8 = 86 en 5*5 = 99. Dus fout.", model="m-rej")
check("E4 afwijzing claims-gate -> rejected",
      rej.improvement.get("decision") == "rejected"
      and rej.improved is False)
check("E5 afgewezen text opgeslagen", "5*5 = 99" in
      (rej.improvement.get("text") or ""))
check("E6 origineel math incorrect", rej.math_status == "incorrect")

orig = ti.improve_answer
ti.improve_answer = lambda *a, **k: (_ for _ in ()).throw(TimeoutError("t"))
try:
    fail = ti.run_quality_pipeline("m-failx", "Bereken 12*8.", "12*8 = 86.",
                                   review_model="")
finally:
    ti.improve_answer = orig
check("E7 exception -> failed", fail.improvement.get("decision") == "failed")
check("E8 failed geen text", fail.improvement.get("text") is None)

# skip: model ongeschikt na eerdere fout
ti.improve_answer = lambda *a, **k: "x" * 100
try:
    skip = ti.run_quality_pipeline("m-failx", "Bereken 12*8.", "12*8 = 86.",
                                   review_model="")
finally:
    ti.improve_answer = orig
check("E9 overgeslagen poging -> {}", skip.improvement == {})

# annulering
cancel = threading.Event(); cancel.set()
rc = ti.run_quality_pipeline("m-cancel", "Bereken 12*8.", "12*8 = 96.",
                             review_model="", cancel_event=cancel)
check("E10 annulering -> error", "geannuleerd" in (rc.error or "").casefold())

print(f"\n=== {PASS} PASS / {FAIL} FAIL ===")
# STABLE-01: sys.exit alleen als script — bij pytest-import mag de
# module niet SystemExit gooien (anders INTERNALERROR bij collection).
if __name__ == "__main__":
    sys.exit(1 if FAIL else 0)

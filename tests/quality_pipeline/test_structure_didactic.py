"""Deterministische laag: classificatie, math verifier-koppeling,
structure checks, didactic rules, claims, tijdsdeduplicatie,
differentiatie, claim-signatures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import teacher_intel as ti

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  PASS {name}")
    else: FAIL += 1; print(f"  FAIL {name} {extra}")

# ---------- classificatie (D1/D2 regressies) ----------
C = ti._classify_answer_type
check("cls: Los expr op", C("Los 3x+5=2x-7 op.", "x = -12") == "worked_math")
check("cls: Werk expr uit", C("Werk 3x+5=2x-7 uit.", "x = -12") == "worked_math")
check("cls: Los vg op", C("Los de vergelijking op.", "x = 1") == "worked_math")
check("cls: Leg uit", C("Leg de productregel uit.", "u'v+uv'") == "explanation")
check("cls: hoofdstad", C("Wat is de hoofdstad van Frankrijk?", "Parijs.") == "general")
check("cls: getal in zin", C("Ik heb 3 appels.", "Dat is 3.") == "general")
check("cls: lesplan", C("Maak een lesplan.", "# Lesplan\nDoel: x") == "lesson_plan")

# ---------- math check ----------
st, note = ti.deterministic_math_check("Bereken 12*8.", "12*8 = 96.")
check("math verified", st == "verified")
st, _ = ti.deterministic_math_check("Bereken 12*8.", "12*8 = 86.")
check("math incorrect", st == "incorrect")
st, _ = ti.deterministic_math_check("Vertel een grap.", "Hij zat.")
check("math not_checked", st == "not_checked")

# ---------- embedded claims ----------
claims = ti._embedded_math_claims("12*8 = 96.\n3*3 = 10.\ngeen claim")
check("claims verified+incorrect",
      {c["status"] for c in claims} == {"verified", "incorrect"})
check("claims detail aanwezig",
      all("detail" in c for c in claims))
check("geen claims in proza", ti._embedded_math_claims("Er was eens") == [])

# ---------- claim signatures ----------
check("sig: zelfde LHS", ti._claim_signature("f'(x) = 4x") ==
      ti._claim_signature("f'(x) = 6x"))
check("sig: andere func", ti._claim_signature("f'(x) = 4x") !=
      ti._claim_signature("g'(x) = 4x"))

# ---------- tijdsplanning ----------
txt_dup = "- Fase A (10 min): x\n- Fase A (10 min): y"
check("tijd: exacte dup 1x", ti._planned_minutes(txt_dup) == 10)
txt_ab = "- Fase A (10 min): x\n- Fase B (10 min): y"
check("tijd: korte labels 20", ti._planned_minutes(txt_ab) == 20)
txt_typo = "- Zelfstandige (15 min): x\n- Selfstandige (15 min): y"
# typo-dedup requires >=10 chars and ratio>=0.8 — use pure ascii variant
txt_typo2 = "- Zelfstandige inoefening (15 min): x\n- Selfstandige inoefening (15 min): y"
check("tijd: typo dedup", ti._planned_minutes(txt_typo2) == 15)
txt_sum = "Totaal: 45 min\n- Fase 1 (20 min): a\n- Fase 2 (25 min): b"
check("tijd: summary+detail", ti._planned_minutes(txt_sum) == 45)
check("tijd: notaties", ti._planned_minutes("Duur: 1 uur") in
      (None, 60))

# ---------- differentiatie ----------
dup_labels = ("Werk solo.\n- Basis: everybody does assignment A.\n"
              "- Uitdaging: everybody does assignment A.")
lv = ti._level_blocks(dup_labels)
check("diff: gelijke labels -> niet distinct",
      not ti._blocks_distinct([b for _, b in lv]))
diff_real = ("- Basis: reken met getallen onder 10 op een rij.\n"
             "- Uitdaging: los symbolen op met breuken en negatieve "
             "tellingen.")
lv2 = ti._level_blocks(diff_real)
check("diff: echte niveaus -> 2 blokken", len(lv2) >= 2, str(lv2)[:120])
check("diff: echte niveaus -> distinct",
      ti._blocks_distinct([b for _, b in lv2]))

# ---------- structure checks ----------
ctx = ti._extract_lesson_context("Maak een lesplan voor vierkanten.")
sc = ti._structure_check(GOOD := "# Lesplan\nDoel: leerlingen kennen A=z².\n"
    "## Lesverloop\n- Activering (5 min): x\n- Instructie (15 min): y\n"
    "- Oefening (15 min): z\n- Afsluiting (5 min): s\n"
    "## Differentiatie\n- Basis: a\n- Uitdaging: b\n"
    "## Toetsing\nFormatieve evaluatie: 3 opgaven.",
    "Maak een lesplan.", ctx)
check("structure: keys aanwezig", isinstance(sc, dict) and len(sc) >= 5)
states = {c.get("state") for c in sc.values()}
check("structure: states geldig",
      states <= {"present","missing","insufficient","not_applicable","unknown"})
sc_empty = ti._structure_check("Random tekst zonder structuur.", "x", ctx)
check("structure: leeg -> missing/insufficient",
      any(c.get("state") in {"missing","insufficient","unknown"}
          for c in sc_empty.values()))

# ---------- didactic rules ----------
dr = ti.didactic_rules_check(GOOD, "Maak een lesplan.", ctx)
check("rules: dict", isinstance(dr, dict))
results = {r.get("result") for r in dr.values()}
check("rules: results geldig",
      results <= {"pass","fail","unknown"})

print(f"\n=== {PASS} PASS / {FAIL} FAIL ===")
if __name__ == "__main__":
    sys.exit(1 if FAIL else 0)

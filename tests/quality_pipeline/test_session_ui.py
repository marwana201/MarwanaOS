"""Session persistence + UI display model: quality dict survives
save/load, variants/active_variant intact, rejected text never becomes
a variant, display model robust on old/partial reports."""
import sys, json, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from core import chat_sessions as cs
from core import teacher_intel as ti
import apps.marwana_chat as mc

PASS = FAIL = 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  PASS {name}")
    else: FAIL += 1; print(f"  FAIL {name} {extra}")

# ---------- session roundtrip ----------
sess = cs.new_session(title="QP-test", persist=True)
sid = sess["id"]
msg = {"id": str(uuid.uuid4()), "role": "assistant",
       "content": "12*8 = 96.",
       "variants": ["12*8 = 86.", "12*8 = 96."],
       "active_variant": 1}
rep = ti.QualityReport()
rep.answer_type = "worked_math"; rep.math_status = "verified"
rep.math_claims = [{"claim": "12*8 = 96.", "status": "verified", "detail": ""}]
rep.improvement = {"decision": "accepted", "reason": "ok", "rounds": 1,
                   "truncated": False, "text": None}
rep.improved = True
rep.overall_status = "approved"
msg["quality"] = rep.to_dict()
sess["messages"] = [{"id": "u1", "role": "user", "content": "Bereken 12*8."}, msg]
cs.save_session(sess)

loaded = cs.get_session(sid)
qm = loaded["messages"][1]
q = qm["quality"]
check("sess: quality behouden", q.get("overall_status") == "approved")
check("sess: math_claims", q["math_claims"][0]["status"] == "verified")
check("sess: improvement accepted", q["improvement"]["decision"] == "accepted")
check("sess: variants intact", qm["variants"] == ["12*8 = 86.", "12*8 = 96."])
check("sess: active_variant", qm["active_variant"] == 1)
check("sess: content = actief", qm["content"] == "12*8 = 96.")

# rejected improvement -> text in quality, NEVER in variants
sess2 = cs.new_session(title="QP-rej", persist=True)
msg2 = {"id": str(uuid.uuid4()), "role": "assistant", "content": "orig"}
rep2 = ti.QualityReport()
rep2.improvement = {"decision": "rejected", "reason": "gate",
                    "rounds": 1, "truncated": False,
                    "text": "VOORGESTELDE TEKST"}
msg2["quality"] = rep2.to_dict()
sess2["messages"] = [msg2]
cs.save_session(sess2)
l2 = cs.get_session(sess2["id"])["messages"][0]
check("sess: rejected text in quality",
      l2["quality"]["improvement"]["text"] == "VOORGESTELDE TEKST")
check("sess: rejected NIET in variants",
      "VOORGESTELDE TEKST" not in (l2.get("variants") or []))
check("sess: content ongewijzigd", l2["content"] == "orig")

# cleanup test sessions
for s in (sess, sess2):
    try: cs.delete_session(s["id"])
    except Exception: pass

# ---------- UI display model ----------
def sec(q, title):
    return [s for s in mc._quality_report_model(q) if s["title"] == title]

# rejected -> compare payload, geen variant-selectie
m = sec({"improvement": {"decision": "rejected", "reason": "gate",
                         "text": "VOORSTEL", "truncated": False,
                         "rounds": 1},
         "answer_type": "worked_math", "math_status": "incorrect"},
        "Verbetering")
check("UI: rejected compare", m and m[0].get("compare", {}).get("kind") == "rejected")
check("UI: compare text", m and "VOORSTEL" in m[0]["compare"]["text"])
check("UI: compare note", m and "NIET" in m[0]["compare"].get("note", ""))

# accepted -> geen compare
m = sec({"improvement": {"decision": "accepted", "reason": "ok",
                         "text": None, "rounds": 1}, "improved": True},
        "Verbetering")
check("UI: accepted geen compare", m and "compare" not in m[0])

# failed -> geen compare
m = sec({"improvement": {"decision": "failed", "reason": "timeout",
                         "text": None, "rounds": 1}}, "Verbetering")
check("UI: failed geen compare", m and "compare" not in m[0])

# geen poging -> geen compare
m = sec({"rounds": 0}, "Verbetering")
check("UI: geen poging -> muted result",
      m and any("Geen" in v or "noodig" in v for _, v, _ in m[0]["rows"]))

# robustness: partial/old reports
for bad in (None, {}, {"improvement": "x"}, {"improvement": {"decision": "?"}},
            {"math_claims": "bad", "ai_review": "oud"}):
    try:
        mc._quality_report_model(bad if isinstance(bad, dict) else {})
    except Exception as e:
        check(f"UI robust {bad!r}", False, str(e))
        break
else:
    check("UI: degenerate input geen crash", True)

# math_claims weergave
m = sec({"answer_type": "worked_math",
         "math_claims": [{"claim": "12*8 = 96.", "status": "verified",
                          "detail": ""},
                         {"claim": "x", "status": "bogus", "detail": ""}]},
        "Wiskundige controle (deterministisch)")
vals = " ".join(v for _, v, _ in (m[0]["rows"] if m else []))
check("UI: claim NL-statussen", "Geverifieerd" in vals and "bogus" in vals)

# ai_review status inferentie
lbl, tone = mc._quality_ai_review_status(
    {"ai_review": {"ok": False, "error": "review timeout"},
     "timings": {"review_s": 90.0}})
check("UI: ai timeout", "timeout" in lbl.casefold() and tone == "warn")
lbl, _ = mc._quality_ai_review_status({"ai_review": {"verdict": "approved"}})
check("UI: ai verdict", "approved" in lbl.casefold() or "Goedgekeurd" in lbl)

print(f"\n=== {PASS} PASS / {FAIL} FAIL ===")
if __name__ == "__main__":
    sys.exit(1 if FAIL else 0)

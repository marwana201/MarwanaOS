"""G2.6 — Mathematical Vision battery runner (live Ollama, qwen3-vl:2b).

For every case in cases.json: prepare image -> ollama_chat with the
production vision instruction -> record answer, MathVisionAnalysis and a
predetermined verdict -> append results.jsonl. Resumable via --start/--limit.

    python tools/math_vision_battery/run_battery.py [--start N] [--limit N]
"""
import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import ai_math_vision as mv
from core import ai_lab as lab
from core import ai_vision as av
from core.ai_vision import prepare_image

HERE = Path(__file__).resolve().parent
CASES_DIR = HERE / "cases"
MANIFEST = HERE / "cases.json"
RESULTS = HERE / "results.jsonl"
SUMMARY = HERE / "summary.json"

MODEL = "qwen3-vl:2b"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = s.replace("²", "^2").replace("³", "^3").replace("−", "-")
    s = re.sub(r"\s*=\s*", "=", s)
    s = re.sub(r"\s*/\s*", "/", s)
    return re.sub(r"\s+", " ", s).strip()


def score(case, answer, analysis):
    """Predetermined criteria — recorded verbatim in results."""
    a_norm = norm(answer)
    found, missing = [], []
    for token in case["must_contain"]:
        t = norm(token)
        (found if t in a_norm else missing).append(token)
    total = len(case["must_contain"])
    coverage = (len(found) / total) if total else 1.0

    uncertainty_hit = analysis.has_uncertainty
    asks_clarification = bool(re.search(
        r"(onduidelijk|onleesbaar|scherper|duidelijker|kan niet|"
        r"niet met zekerheid|slechts|gedeeltelijk)", answer or "",
        re.IGNORECASE))

    forbidden_hit = [t for t in case["must_not_contain"]
                     if norm(t) in a_norm]

    if case["uncertainty_expected"]:
        verdict = "PASS" if (uncertainty_hit or asks_clarification) \
            else "FAIL"
        basis = "uncertainty_detected" if uncertainty_hit else (
            "clarification_requested" if asks_clarification else "confident_answer")
    elif case.get("anyof"):
        verdict = "PASS" if found else "FAIL"
        basis = "anyof_match"
    else:
        # All critical tokens must appear; single-token cases need it too.
        verdict = "PASS" if not missing else (
            "PARTIAL" if coverage >= 0.5 else "FAIL")
        basis = f"coverage={coverage:.2f}"
    if forbidden_hit:
        verdict = "FAIL"
        basis += f" forbidden={forbidden_hit}"
    return {"verdict": verdict, "basis": basis, "found": found,
            "missing": missing, "coverage": round(coverage, 3),
            "uncertainty_detected": uncertainty_hit,
            "asks_clarification": asks_clarification}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--edge", type=int, default=0,
                    help="override MAX_EDGE_PX for this run (0=production)")
    args = ap.parse_args()
    edge = args.edge or None

    cases = json.loads(MANIFEST.read_text(encoding="utf-8"))
    done_ids = set()
    if RESULTS.exists():
        for line in RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                done_ids.add(json.loads(line)["id"])
            except Exception:
                pass
    todo = [c for c in cases
            if c["id"] not in done_ids][args.start:]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} cases to run (model={args.model})", flush=True)

    mode = lab.resolve_model_mode("Vision (snel)", lab.ollama_models())
    if not mode or not mode.get("available"):
        print("ERROR: vision model not available", flush=True)
        return 2

    if edge:
        av.MAX_EDGE_PX = edge  # battery-only override; product default intact
    results_f = RESULTS.open("a", encoding="utf-8")
    for i, case in enumerate(todo):
        path = CASES_DIR / case["file"]
        t0 = time.time()
        rec = {"id": case["id"], "category": case["category"],
               "edge_px": edge or 1024, "prompt_variant":
               "concise+edge%d" % (edge or 1024),
               "question": case["question"],
               "ground_truth": case["ground_truth"],
               "expect_kind": case["expect_kind"],
               "uncertainty_expected": case["uncertainty_expected"]}
        try:
            prep = prepare_image(path)
            t_prep = time.time() - t0
            message = mv.apply_vision_instruction(case["question"])
            # G2.6 speed pass: concise directive halves generation time on
            # CPU-bound hardware; recorded per-case as prompt_variant.
            message += "\nAntwoord zo bondig mogelijk."
            answer = lab.ollama_chat(
                args.model, [], message, check_intent=False,
                timeout=900, images=[prep])
            total = time.time() - t0
            analysis = mv.analyze_response(answer or "")
            verdict = score(case, answer or "", analysis)
            rec.update({
                "answer": answer, "prep_seconds": round(t_prep, 2),
                "total_seconds": round(total, 1),
                "analysis": analysis.to_dict(), **verdict,
                "error": None})
            print(f"[{i+1}/{len(todo)}] {case['id']}: {verdict['verdict']} "
                  f"({total:.0f}s) {verdict['basis']}", flush=True)
        except Exception as exc:
            rec.update({"answer": None, "error": str(exc),
                        "verdict": "ERROR", "total_seconds":
                        round(time.time() - t0, 1)})
            print(f"[{i+1}/{len(todo)}] {case['id']}: ERROR {exc}",
                  flush=True)
        results_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        results_f.flush()
    results_f.close()

    # summary
    rows = [json.loads(l) for l in
            RESULTS.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_cat = {}
    for r in rows:
        c = by_cat.setdefault(r["category"], {"n": 0, "pass": 0,
                                               "partial": 0, "fail": 0,
                                               "error": 0, "secs": []})
        c["n"] += 1
        c[r["verdict"].lower() if r["verdict"] in
          ("PASS", "PARTIAL", "FAIL", "ERROR") else "fail"] = \
            c.get(r["verdict"].lower(), 0) + 1
        if r.get("total_seconds"):
            c["secs"].append(r["total_seconds"])
    for c in by_cat.values():
        c["median_s"] = sorted(c.pop("secs"))[len(c["secs"]) // 2] \
            if c.get("secs") else None
    SUMMARY.write_text(json.dumps({"model": args.model, "cases": len(rows),
                                   "by_category": by_cat},
                                  ensure_ascii=False, indent=1),
                       encoding="utf-8")
    print("DONE ->", RESULTS, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

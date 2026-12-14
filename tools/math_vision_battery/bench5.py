"""G2.6 acceleration checkpoint — controlled A/B/C benchmark.

5+1 representative cases x variants:
  A = 1024px + original instruction   (production)
  B = 768px  + original instruction
  C = 768px  + concise directive      ("Antwoord zo bondig mogelijk.")

Variant A is reused from results.jsonl where already measured
(breuk01, algebra15, vergelijking25, vergelijking28) — only B and C
are re-run for those; grafiek35 and meetkunde45 get all three.

Metrics per run: prep_s, ttft_s (first content token), total_s,
answer_chars, thinking_chars, verdict (same scoring as battery).
Output: tools/math_vision_battery/bench5_results.jsonl
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import ai_math_vision as mv
from core import ai_lab as lab
from core import ai_vision as av
from core.ai_vision import prepare_image

import run_battery as rb  # reuse score()

HERE = Path(__file__).resolve().parent
CASES = {c["id"]: c for c in json.loads(
    (HERE / "cases.json").read_text(encoding="utf-8"))}
OUT = HERE / "bench5_results.jsonl"

CASES_TO_RUN = ["breuk01", "algebra15", "vergelijking25",
                "vergelijking28", "grafiek35", "meetkunde45"]
# variant A already measured at 1024/original for these:
A_REUSE = {"breuk01", "algebra15", "vergelijking25", "vergelijking28"}

VARIANTS = {
    "A": {"edge": 1024, "concise": False},
    "B": {"edge": 768, "concise": False},
    "C": {"edge": 768, "concise": True},
}


def run_variant(case, variant):
    cfg = VARIANTS[variant]
    av.MAX_EDGE_PX = cfg["edge"]
    path = HERE / "cases" / case["file"]
    t0 = time.time()
    prep = prepare_image(path)
    prep_s = time.time() - t0
    message = mv.apply_vision_instruction(case["question"])
    if cfg["concise"]:
        message += "\nAntwoord zo bondig mogelijk."
    ttft = None
    think_chars = [0]
    content_parts = []

    def sink(s):
        think_chars[0] += len(s)

    diag = {}
    try:
        for frag in lab.ollama_chat_stream(
                "qwen3-vl:2b", [], message, check_intent=False,
                images=[prep], timeout=900, diagnostics=diag,
                thinking_sink=sink):
            if ttft is None and frag.strip():
                ttft = time.time() - t0
            content_parts.append(frag)
    except Exception as exc:
        return {"variant": variant, "error": str(exc),
                "total_s": round(time.time() - t0, 1)}
    total = time.time() - t0
    answer = "".join(content_parts)
    analysis = mv.analyze_response(answer)
    verdict = rb.score(case, answer, analysis)
    return {"variant": variant, "prep_s": round(prep_s, 2),
            "ttft_s": round(ttft if ttft is not None else -1, 1),
            "total_s": round(total, 1),
            "answer_chars": len(answer),
            "think_chars": think_chars[0],
            "diagnostics": diag,
            "answer": answer, **verdict,
            "error": None}


def main():
    done = set()
    if OUT.exists():
        for line in OUT.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line)
                    done.add((r["case_id"], r["variant"]))
                except Exception:
                    pass
    out = OUT.open("a", encoding="utf-8")
    for cid in CASES_TO_RUN:
        case = CASES[cid]
        variants = ["B", "C"] if cid in A_REUSE else ["A", "B", "C"]
        for v in variants:
            if (cid, v) in done:
                print(f"skip {cid}/{v}", flush=True)
                continue
            print(f"=== {cid} variant {v} ===", flush=True)
            res = run_variant(case, v)
            res["case_id"] = cid
            res["category"] = case["category"]
            res["question"] = case["question"]
            res["ground_truth"] = case["ground_truth"]
            out.write(json.dumps(res, ensure_ascii=False) + "\n")
            out.flush()
            print(f"  -> {res.get('verdict','ERR')} "
                  f"total={res.get('total_s')}s ttft={res.get('ttft_s')}s",
                  flush=True)
    out.close()
    print("BENCH5 DONE", flush=True)


if __name__ == "__main__":
    main()

"""G2.6 — Performance benchmark matrix for MarwanAI text + vision path.

Measures, per scenario (median of N reps):
  - time to first streamed content token (TTFT)
  - total generation time
  - system available-RAM dip during the request (psutil sampled 1s)

Scenarios (§4.1): normal text, complex text, short vision, math vision,
graph vision, geometry vision, vision with long history, vision minimal.
Plus §5 decomposition: minimal call vs +vision instruction vs +history.

    python tools/perf_benchmark_g26.py [--reps 3] [--only name,name]
"""
import argparse
import json
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from core import ai_lab as lab
from core import ai_math_vision as mv
from core import ai_model_router as router
from core.ai_vision import prepare_image

HERE = Path(__file__).resolve().parent
BATTERY = HERE / "math_vision_battery" / "cases"
OUT = HERE / "perf_results_g26.json"

TEXT_MODEL = "qwen2.5:1.5b"
VISION_MODEL = "qwen3-vl:2b"

SIMPLE_Q = "Wat is 2 + 2?"
COMPLEX_Q = ("Leg in drie alinea's uit hoe een binaire zoekboom werkt, "
             "waarom hij O(log n) is, en wanneer een array-sneller is.")

# one representative image per vision scenario: (question, filename)
IMG = {
    "vision-short": ("Wat staat er op deze afbeelding?", "breuk01.png"),
    "vision-math": ("Los de opgave op die op de afbeelding staat.",
                    "vergelijking25.png"),
    "vision-graph": ("Wat voor grafiek is dit en wat is de Top()?",
                     "grafiek35.png"),
    "vision-geom": ("Welke meetkundige figuren zie je en wat zijn de "
                    "aangegeven grootheden?", "meetkunde45.png"),
}


def ram_sample(stop, sink):
    while not stop.is_set():
        sink.append(psutil.virtual_memory().available / 2**20)
        stop.wait(1.0)


def run_once(model, message, images=None, history=None, instruction=False):
    """One streamed request -> dict(ttft, total, chars, ram_min_avail_mb)."""
    if instruction:
        message = mv.apply_vision_instruction(message)
    stop = threading.Event()
    samples = []
    th = threading.Thread(target=ram_sample, args=(stop, samples),
                          daemon=True)
    t0 = time.time()
    th.start()
    ttft = None
    chars = 0
    try:
        for frag in lab.ollama_chat_stream(
                model, history or [], message, check_intent=False,
                images=images, timeout=600):
            if ttft is None and frag.strip():
                ttft = time.time() - t0
            chars += len(frag)
    finally:
        stop.set()
        th.join(timeout=2)
    total = time.time() - t0
    return {"ttft_s": round(ttft if ttft is not None else -1, 1),
            "total_s": round(total, 1), "chars": chars,
            "min_avail_ram_mb": round(min(samples), 0) if samples else None,
            "ram_start_mb": round(samples[0], 0) if samples else None}


def scenario_matrix(reps):
    sc = []
    hist_long = ([{"role": "user", "content": f"Contextdeel {i}: " +
                   "De batting average van een kromme grafiek is 0.5 " +
                   "wanneer de grafiek symmetrisch is over zijn top."}
                  for i in range(6)] +
                 [{"role": "assistant", "content": "Begrepen, context "
                   "geregistreerd."}])
    img_cache = {}

    def img_for(fname):
        if fname not in img_cache:
            img_cache[fname] = prepare_image(BATTERY / fname)
        return img_cache[fname]

    jobs = [
        ("text-simple", TEXT_MODEL, SIMPLE_Q, None, None, False),
        ("text-complex", TEXT_MODEL, COMPLEX_Q, None, None, False),
        ("vision-short", VISION_MODEL,
         mv.apply_vision_instruction(IMG["vision-short"][0]),
         img_for(IMG["vision-short"][1]), None, False),
        ("vision-math", VISION_MODEL,
         mv.apply_vision_instruction(IMG["vision-math"][0]),
         img_for(IMG["vision-math"][1]), None, False),
        ("vision-graph", VISION_MODEL,
         mv.apply_vision_instruction(IMG["vision-graph"][0]),
         img_for(IMG["vision-graph"][1]), None, False),
        ("vision-geom", VISION_MODEL,
         mv.apply_vision_instruction(IMG["vision-geom"][0]),
         img_for(IMG["vision-geom"][1]), None, False),
        ("vision-longctx", VISION_MODEL,
         mv.apply_vision_instruction("Wat is de vraag bij deze "
                                     "afbeelding?"),
         img_for("breuk01.png"), hist_long, False),
        ("vision-minimal", VISION_MODEL, "Beschrijf.",
         img_for("breuk01.png"), None, False),
        # §5 decomposition on the same image+question
        ("decomp-raw", VISION_MODEL, "Wat is de breuk?",
         img_for("breuk01.png"), None, False),
        ("decomp-instr", VISION_MODEL,
         mv.apply_vision_instruction("Wat is de breuk?"),
         img_for("breuk01.png"), None, False),
    ]
    for name, model, msg, image, hist, instr in jobs:
        imgs = [image] if image else None
        runs = []
        for r in range(reps):
            try:
                res = run_once(model, msg, images=imgs, history=hist,
                               instruction=instr)
            except Exception as exc:
                res = {"error": str(exc)}
            runs.append(res)
            print(f"  {name} rep{r+1}: {res}", flush=True)
        ok = [x for x in runs if "error" not in x]
        sc.append({"scenario": name, "model": model, "reps": len(ok),
                   "median_ttft_s": statistics.median(
                       [x["ttft_s"] for x in ok]) if ok else None,
                   "median_total_s": statistics.median(
                       [x["total_s"] for x in ok]) if ok else None,
                   "min_avail_ram_mb": min(
                       [x["min_avail_ram_mb"] for x in ok
                        if x.get("min_avail_ram_mb")]) if ok else None,
                   "runs": runs})
    return sc


def model_switch_probe():
    """§4.2 — time model switches via first-token latency."""
    out = {}
    seq = [("text->vision", TEXT_MODEL, VISION_MODEL),
           ("vision->text", VISION_MODEL, TEXT_MODEL)]
    img = prepare_image(BATTERY / "breuk01.png")
    for label, m1, m2 in seq:
        # warm both
        for m, imgs, q in ((m1, None, SIMPLE_Q),
                           (m2, [img], "Wat is dit?")):
            try:
                run_once(m, q, images=imgs)
            except Exception:
                pass
        t0 = time.time()
        try:
            res = run_once(m2, "Wat is dit?", images=[img])
            out[label] = {"switch_to_first_token_s": res["ttft_s"],
                          "total_s": res["total_s"]}
        except Exception as exc:
            out[label] = {"error": str(exc)}
        print(f"  switch {label}: {out[label]}", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = set(args.only.split(",")) if args.only else None

    results = {"started": time.strftime("%Y-%m-%d %H:%M:%S"),
               "models": {"text": TEXT_MODEL, "vision": VISION_MODEL},
               "ram_total_mb": round(psutil.virtual_memory().total / 2**20)}

    if not only or "matrix" in only:
        print("== benchmark matrix ==", flush=True)
        results["matrix"] = scenario_matrix(args.reps)
    if not only or "switch" in only:
        print("== model switch probe ==", flush=True)
        results["model_switch"] = model_switch_probe()

    results["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print("DONE ->", OUT, flush=True)


if __name__ == "__main__":
    main()

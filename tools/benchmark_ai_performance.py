"""Local-only Ollama benchmark for Marwana AI context and thread settings.

Usage: python tools/benchmark_ai_performance.py [model]
It sends a fixed short prompt to the already-installed local model and prints
only Ollama's own timing counters. It never downloads, deletes or changes a
model, and restores neither server nor Windows-wide settings because none are
changed in the first place.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.ai_lab import ollama_models, prompt_profile


PROMPT = "Leg in twee zinnen uit wat de stelling van Pythagoras betekent."


def request_metrics(model, context, threads):
    profile = prompt_profile([], PROMPT, context_size=context)
    payload = {
        "model": model,
        "messages": profile["messages"],
        "stream": False,
        "keep_alive": "0",
        "options": {"temperature": 0.2, "num_ctx": profile["context_size"], "num_thread": threads},
    }
    started = time.perf_counter()
    request = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json", "User-Agent": "MarwanaOS-AI-Benchmark"}, method="POST")
    with urlopen(request, timeout=240) as response:
        event = json.loads(response.read().decode("utf-8"))
    seconds = lambda key: round(event[key] / 1_000_000_000, 3) if isinstance(event.get(key), int | float) else None
    generation = seconds("eval_duration")
    return {
        "context": profile["context_size"], "threads": threads,
        "wall_seconds": round(time.perf_counter() - started, 3),
        "load_seconds": seconds("load_duration"), "prompt_seconds": seconds("prompt_eval_duration"),
        "prompt_tokens": event.get("prompt_eval_count"), "generation_seconds": generation,
        "generation_tokens": event.get("eval_count"),
        "generation_tokens_per_second": round(event["eval_count"] / generation, 2) if generation and event.get("eval_count") else None,
        "time_to_first_token_seconds": round((seconds("load_duration") or 0) + (seconds("prompt_eval_duration") or 0), 3),
    }


def main():
    models = ollama_models()
    if not models:
        raise SystemExit("Geen lokaal Ollama-model gevonden; benchmark niet uitgevoerd.")
    model = sys.argv[1] if len(sys.argv) > 1 else models[0]["name"]
    if model not in {item["name"] for item in models}:
        raise SystemExit(f"Model niet lokaal beschikbaar: {model}")
    results = []
    for context in (2048, 4096):
        for threads in (4, 6, 8):
            result = request_metrics(model, context, threads)
            results.append(result)
            print(json.dumps(result, ensure_ascii=False))
    print("RESULTS=" + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Run the curated MarwanAI test set defined in ai_test_manifest.json.

Categories: smoke, providers_g3, task_intel_g4, tools_g46,
lesson_workflow_g47, chat, lab, math_support.

Usage:
    python tools/run_ai_tests.py --list
    python tools/run_ai_tests.py --category smoke
    python tools/run_ai_tests.py --category providers_g3 task_intel_g4
    python tools/run_ai_tests.py --all          # every offline category
    python tools/run_ai_tests.py --all --fast   # smoke + providers + tools only

Each test runs as a subprocess with a 180s timeout (same contract as
tools/run_tests.py). Live provider and GUI-manual scripts are never
executed here — see the manifest's "live"/"gui_manual" sections.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
REPO_ROOT = TEST_DIR.parent
MANIFEST = TEST_DIR / "ai_test_manifest.json"
TIMEOUT_SECONDS = 180

FAST_CATEGORIES = ("smoke", "providers_g3", "tools_g46")


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def resolve_tests(manifest: dict, categories: list[str]) -> list[str]:
    cats = manifest["categories"]
    if "all" in categories:
        categories = list(cats)
    tests: list[str] = []
    for cat in categories:
        if cat not in cats:
            raise SystemExit(f"Unknown category '{cat}'. "
                             f"Available: {', '.join(sorted(cats))}, all")
        for name in cats[cat]:
            if name not in tests:
                tests.append(name)
    return tests


def run_one(test_name: str, env: dict) -> tuple[str, float]:
    test = TEST_DIR / f"{test_name}.py"
    # tools/ op sys.path zodat sibling-helpers (_g46_helpers e.d.)
    # importeerbaar zijn — zelfde fix als in run_tests.py.
    wrapper = (
        "import faulthandler, runpy, sys;"
        f"sys.path.insert(0, {str(TEST_DIR)!r});"
        f"faulthandler.dump_traceback_later({TIMEOUT_SECONDS - 30}, exit=True);"
        f"sys.argv=[{str(test)!r}];"
        f"runpy.run_path({str(test)!r}, run_name='__main__')"
    )
    start = time.monotonic()
    try:
        result = subprocess.run(
            [sys.executable, "-c", wrapper],
            cwd=REPO_ROOT,
            env=env,
            timeout=TIMEOUT_SECONDS,
            capture_output=False,
        )
        elapsed = time.monotonic() - start
        if result.returncode != 0:
            return f"FAILED (exit {result.returncode})", elapsed
        return "ok", elapsed
    except subprocess.TimeoutExpired:
        return f"TIMEOUT ({TIMEOUT_SECONDS}s)", TIMEOUT_SECONDS


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--category", "-c", nargs="+", default=None,
                        help="Category name(s), or 'all'")
    parser.add_argument("--all", action="store_true",
                        help="Run every offline AI category")
    parser.add_argument("--fast", action="store_true",
                        help="With --all: only smoke+providers_g3+tools_g46")
    parser.add_argument("--list", action="store_true",
                        help="List categories and tests without running")
    args = parser.parse_args()

    manifest = load_manifest()

    if args.list:
        for cat, tests in manifest["categories"].items():
            print(f"{cat} ({len(tests)}): {', '.join(tests)}")
        print("\nlive:", ", ".join(manifest["live"]["tests"]))
        print("gui_manual:", ", ".join(manifest["gui_manual"]["tests"]))
        return 0

    if args.all:
        categories = list(FAST_CATEGORIES) if args.fast else ["all"]
    elif args.category:
        categories = args.category
    else:
        parser.error("give --category, --all, or --list")

    tests = resolve_tests(manifest, categories)
    missing = [t for t in tests if not (TEST_DIR / f"{t}.py").exists()]
    if missing:
        print(f"Manifest references missing files: {missing}", file=sys.stderr)
        return 1

    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("SDL_AUDIODRIVER", "dummy")

    print(f"MarwanAI test run: {len(tests)} tests, categories={categories}", flush=True)
    failed = []
    for name in tests:
        print(f"== {name}", flush=True)
        status, elapsed = run_one(name, env)
        print(f"   {status} ({elapsed:.1f}s)", flush=True)
        if status != "ok":
            failed.append(f"{name} ({status})")

    print("-" * 60)
    if failed:
        print(f"FAILED: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"All {len(tests)} MarwanAI tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

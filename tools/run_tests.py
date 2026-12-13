"""Run every tools/test_*.py script with a per-test timeout.

Used by CI so a single hanging test fails fast instead of consuming the
whole job timeout. Exit code is non-zero if any test fails or times out.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
TIMEOUT_SECONDS = 180


def main() -> int:
    tests = sorted(TEST_DIR.glob("test_*.py"))
    if not tests:
        print("No test files found.", file=sys.stderr)
        return 1

    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("SDL_AUDIODRIVER", "dummy")

    failed = []
    for test in tests:
        print(f"== {test.name}", flush=True)
        start = time.monotonic()
        # Wrap each test so faulthandler dumps all thread stacks shortly
        # before the hard timeout — this pinpoints hangs in CI logs.
        wrapper = (
            "import faulthandler, runpy, sys;"
            f"sys.path.insert(0, {str(TEST_DIR)!r});"
            f"faulthandler.dump_traceback_later({TIMEOUT_SECONDS - 30}, exit=True);"
            f"sys.argv=[{str(test)!r}];"
            f"runpy.run_path({str(test)!r}, run_name='__main__')"
        )
        try:
            result = subprocess.run(
                [sys.executable, "-c", wrapper],
                cwd=TEST_DIR.parent,
                env=env,
                timeout=TIMEOUT_SECONDS,
                capture_output=False,
            )
            elapsed = time.monotonic() - start
            if result.returncode != 0:
                failed.append(f"{test.name} (exit {result.returncode})")
                print(f"   FAILED after {elapsed:.1f}s", flush=True)
            else:
                print(f"   ok ({elapsed:.1f}s)", flush=True)
        except subprocess.TimeoutExpired:
            failed.append(f"{test.name} (timeout {TIMEOUT_SECONDS}s)")
            print(f"   TIMEOUT after {TIMEOUT_SECONDS}s", flush=True)

    print("-" * 60)
    if failed:
        print(f"FAILED: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"All {len(tests)} test scripts passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

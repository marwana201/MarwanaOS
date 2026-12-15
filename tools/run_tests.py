"""Run every tools/test_*.py script with a per-test timeout.

Used by CI so a single hanging test fails fast instead of consuming the
whole job timeout. Exit code is non-zero if any test fails or times out.

WP-REL-04B: de .venv/python-shim kan bij CreateProcess van de échte
interpreter transient falen ("Unable to create process ... Only part of
a ReadProcessMemory or WriteProcessMemory request was completed.",
exit 101) — het testproces is dan NOOIT gestart. exclusively die
gerichte fout krijgt een kleine retry; alle andere fouten lopen
ongewijzigd door.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

TEST_DIR = Path(__file__).resolve().parent
TIMEOUT_SECONDS = 180

# Uitsluitend headed GUI-testbestanden die structureel langer dan het
# standaardbudget draaien (standalone gemeten). Geen exit om
# flaky tests te maskeren — alleen waar de dekking zelf de tijd kost.
TIMEOUT_OVERRIDES = {
    "test_math_studio_editor.py": 360,   # 53 echte-CTk-tests, ~210s
}

# Uitsluitend de transient Windows spawn-fout: shim CreateProcess faalt
# voordat het testproces bestaat. Beide markers zijn vereist — zo kan
# een test die zelf subprocess-fouten test nooit per ongeluk matchen.
SPAWN_ERROR_MARKERS = (
    "Unable to create process",
    "ReadProcessMemory or WriteProcessMemory",
)
MAX_SPAWN_ATTEMPTS = 3          # 1 initieel + 2 retries
SPAWN_RETRY_DELAY = 1.0         # seconden, begrensd


def _is_transient_spawn_failure(returncode: int, stderr_text: str) -> bool:
    """True alleen voor de exacte shim-CreateProcess-fout: niet-nul
    exit én beide Windows-foutmarkers in stderr."""
    if returncode == 0 or not stderr_text:
        return False
    return all(marker in stderr_text for marker in SPAWN_ERROR_MARKERS)


def _replay_stderr(text) -> None:
    """Schrijf gecaptureerde child-stderr door naar onze eigen stderr,
    zodat unittest-output en faulthandler-dumps in de CI-log blijven."""
    if not text:
        return
    try:
        sys.stderr.write(text)
        if not text.endswith("\n"):
            sys.stderr.write("\n")
        sys.stderr.flush()
    except Exception:
        pass


def _timeout_for(test: Path) -> int:
    return TIMEOUT_OVERRIDES.get(test.name, TIMEOUT_SECONDS)


def _spawn_command(test: Path, budget: int) -> list:
    # Wrap each test so faulthandler dumps all thread stacks shortly
    # before the hard timeout — this pinpoints hangs in CI logs.
    wrapper = (
        "import faulthandler, runpy, sys;"
        f"sys.path.insert(0, {str(TEST_DIR)!r});"
        f"faulthandler.dump_traceback_later({budget - 30}, exit=True);"
        f"sys.argv=[{str(test)!r}];"
        f"runpy.run_path({str(test)!r}, run_name='__main__')"
    )
    return [sys.executable, "-c", wrapper]


def _run_one(test: Path, env: dict):
    """Draai één testscript. Retourneert ``(returncode, elapsed,
    attempts)``; ``returncode`` is ``None`` bij timeout.

    Retry UITSLUITEND bij _is_transient_spawn_failure; bij elke
    poging wordt de stderr van die poging bewaard en alleen de
    allerlaatste wordt afgespeeld (geen duplicaat-foutregels)."""
    start = time.monotonic()
    last_stderr = ""
    attempt = 0
    budget = _timeout_for(test)
    while True:
        attempt += 1
        try:
            result = subprocess.run(
                _spawn_command(test, budget),
                cwd=TEST_DIR.parent,
                env=env,
                timeout=budget,
                stdout=None,                 # stdout blijft live
                stderr=subprocess.PIPE,      # detectie vereist capture
                text=True,
                errors="replace",
            )
        except subprocess.TimeoutExpired as exc:
            _replay_stderr(getattr(exc, "stderr", None) or last_stderr)
            return None, time.monotonic() - start, attempt

        last_stderr = result.stderr or ""
        rc = result.returncode
        if (rc == 0
                or not _is_transient_spawn_failure(rc, last_stderr)
                or attempt >= MAX_SPAWN_ATTEMPTS):
            break
        print(f"   spawn-fout: transient CreateProcess-fout "
              f"(poging {attempt}/{MAX_SPAWN_ATTEMPTS}) — "
              f"retry over {SPAWN_RETRY_DELAY}s", flush=True)
        time.sleep(SPAWN_RETRY_DELAY)
    _replay_stderr(last_stderr)
    return rc, time.monotonic() - start, attempt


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
        rc, elapsed, attempts = _run_one(test, env)
        budget = _timeout_for(test)
        note = f" ({attempts} pogingen)" if attempts > 1 else ""
        if rc is None:
            failed.append(f"{test.name} (timeout {budget}s)")
            print(f"   TIMEOUT after {budget:.0f}s{note}",
                  flush=True)
        elif rc != 0:
            failed.append(f"{test.name} (exit {rc})")
            print(f"   FAILED after {elapsed:.1f}s{note}", flush=True)
        else:
            print(f"   ok ({elapsed:.1f}s){note}", flush=True)

    print("-" * 60)
    if failed:
        print(f"FAILED: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"All {len(tests)} test scripts passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

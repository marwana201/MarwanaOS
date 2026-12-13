"""Drive a whiteboard_window test host: spawn, wait WBPORT, eval JS, shutdown.

Usage:
  python tools/_wb_eval_driver.py --port 47995 --page /app/test/conceptmap.html \
      --expr "JSON.stringify(window.__testResults)" [--wait-test] [--timeout 300]

The driver stays alive as the host's parent (the host watchdog exits
when its parent dies), polls the eval endpoint and prints results.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def http(port: int, path: str, timeout: float = 10.0):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        return None, str(e)


def eval_js(port: int, expr: str, timeout: float = 15.0):
    q = urllib.parse.urlencode({"expr": expr})
    st, body = http(port, f"/__wb_eval?{q}", timeout)
    if st != 200:
        return {"ok": False, "error": body}
    try:
        return json.loads(body)
    except Exception:
        return {"ok": False, "error": body}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--page", default="/app/index.html")
    ap.add_argument("--expr", default=None, help="JS to eval once ready")
    ap.add_argument("--wait-test", action="store_true",
                    help="poll until window.__testResults appears")
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--settle", type=float, default=8.0,
                    help="seconds to wait for webview boot before evals")
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--keep", action="store_true", help="don't shutdown at end")
    args = ap.parse_args()

    env = dict(os.environ)
    env["MARWANAOS_WB_PAGE"] = args.page
    if args.data_dir:
        env["MARWANAOS_DATA_DIR"] = args.data_dir

    proc = subprocess.Popen(
        [sys.executable, "-m", "apps.whiteboard_window", str(args.port)],
        cwd=str(REPO), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
    )
    port = None
    deadline = time.time() + 60
    lines = []
    try:
        # read WBPORT line
        while time.time() < deadline and port is None:
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                time.sleep(0.2)
                continue
            lines.append(line.rstrip())
            if line.startswith("WBPORT "):
                port = int(line.split()[1])
        if port is None:
            print("FAIL: no WBPORT; log:")
            print("\n".join(lines[-30:]))
            return 1
        print(f"host pid={proc.pid} port={port} page={args.page}")

        # wait for webview + page
        time.sleep(args.settle)
        for _ in range(30):
            st, body = http(port, "/__wb_state_report", timeout=5)
            if st == 200:
                break
            time.sleep(1)

        if args.wait_test:
            t0 = time.time()
            result = None
            while time.time() - t0 < args.timeout:
                r = eval_js(port, "JSON.stringify(window.__testResults||null)")
                res = r.get("result")
                if res and res != "null":
                    try:
                        result = json.loads(res)
                    except Exception:
                        result = res
                    break
                if proc.poll() is not None:
                    print("FAIL: host died during test")
                    break
                time.sleep(3)
            print("TESTRESULTS", json.dumps(result))
            # dump failing lines for context
            r = eval_js(port,
                "JSON.stringify([...document.querySelectorAll('#results div.fail')].map(d=>d.textContent))")
            fails = r.get("result")
            if fails and fails != "[]":
                try:
                    print("FAILURES", fails)
                except UnicodeEncodeError:
                    print("FAILURES", fails.encode("ascii", "backslashreplace").decode())
            ok = isinstance(result, dict) and result.get("failed", 1) == 0
            return 0 if ok else 1

        if args.expr:
            r = eval_js(port, args.expr)
            print(json.dumps(r, ensure_ascii=False))
            return 0 if r.get("ok") else 1
        return 0
    finally:
        if not args.keep:
            http(port or args.port, "/__wb_shutdown", timeout=5) if port else None
            try:
                proc.wait(timeout=15)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())

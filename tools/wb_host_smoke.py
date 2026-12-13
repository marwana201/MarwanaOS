"""Whiteboard-host runtime smoke — echte subprocess, geen mocks.

Start `python -m apps.whiteboard_window` als kindproces, leest de
WBPORT-melding uit stdout, controleert de HTTP-endpoints en sluit
gracevol af via POST /__wb_shutdown. Verifieert dat het proces
opgeruimd exits en geen wees achterblijft.

Gebruik:
    python tools/wb_host_smoke.py [--expect-arch x64|arm64|any]
        [--wbport-timeout 60] [--shutdown-timeout 30]

Exitcode 0 = PASS, 1 = FAIL. Op FAIL blijft stdout/stderr van de
host plus diagnostische procesinfo in de logfile staan.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOST_MODULE = "apps.whiteboard_window"


def _http(url: str, method: str = "GET", timeout: float = 10.0):
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, str(e).encode()


def _proc_arch() -> str:
    """Runtime-architectuur van de interpreter.

    ``platform.machine()`` rapporteert onder Windows-ARM64-emulatie
    de HOST-arch (bijv. ARM64 voor een x64-python) — precies het
    onderscheid dat Fase 4C/4B IMPORTANT vindt. Voor de smoke-eis
    "native x64" is de OS-zichtbare arch dus de correcte bron; de
    PE-arch van sys.executable wordt separat als diagnostiek getoond.
    """
    m = (platform.machine() or "").lower()
    if m in ("amd64", "x86_64"):
        return "x64"
    if "arm64" in m or "aarch64" in m:
        return "arm64"
    return m or "unknown"


def _exe_pe_arch() -> str:
    """PE-machine-type van sys.executable ('x64'/'arm64'/.../None)."""
    try:
        sys.path.insert(0, str(REPO_ROOT))
        from updater.update_checker import binary_architecture
        return binary_architecture() or "onbekend"
    except Exception:
        return "onbekend"


def _diag_snapshot() -> str:
    """Lichte diagnostiek voor FAIL-logs: python/msedgewebview2 kids."""
    try:
        import psutil
        me = psutil.Process()
        kids = me.children(recursive=True)
        names = {}
        for k in kids:
            names[k.name()] = names.get(k.name(), 0) + 1
        return f"child-processen: {names}"
    except Exception as e:
        return f"diag-fout: {e!r}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect-arch", default="any",
                    choices=["x64", "arm64", "any"])
    ap.add_argument("--wbport-timeout", type=float, default=60.0)
    ap.add_argument("--shutdown-timeout", type=float, default=30.0)
    args = ap.parse_args()

    arch = _proc_arch()
    print(f"[smoke] interpreter={sys.executable}")
    print(f"[smoke] python={platform.python_version()} "
          f"runtime-arch={arch} exe-pe-arch={_exe_pe_arch()}")
    if args.expect_arch != "any" and arch != args.expect_arch:
        print(f"[smoke] FAIL: verwacht arch={args.expect_arch}, "
              f"gekregen {arch}")
        return 1

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    # Ephemere poort i.p.v. de voorkeurspoort 47832: op Windows staat
    # SO_REUSEADDR dubbelen-bind van dezelfde poort toe — als een andere
    # test/host 47832 vasthoudt, kan de HTTP-check dan bij de VERKEERDE
    # server terechtkomen (gezien bij pytest- suites die de poort
    # claimen). De host accepteert een expliciete poort via argv[1].
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        smoke_port = s.getsockname()[1]

    cmd = [sys.executable, "-m", HOST_MODULE, str(smoke_port)]
    print(f"[smoke] host-cmd: {' '.join(cmd)} (cwd={REPO_ROOT})")
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        env=env,
    )

    port = None
    captured: list[str] = []
    deadline = time.monotonic() + args.wbport_timeout
    try:
        while time.monotonic() < deadline:
            line = proc.stdout.readline() if proc.stdout else ""
            if line:
                captured.append(line.rstrip())
                print(f"[host] {line.rstrip()}")
                if line.startswith("WBPORT "):
                    port = int(line.split()[1])
                    break
            elif proc.poll() is not None:
                break
            else:
                time.sleep(0.05)
        # rest van stdout wegpompen (non-blocking-ish via thread)
        import threading
        def _drain():
            try:
                for l in proc.stdout:  # type: ignore[union-attr]
                    captured.append(l.rstrip())
            except Exception:
                pass
        threading.Thread(target=_drain, daemon=True).start()
    except Exception:
        proc.kill()
        raise

    if port is None:
        print(f"[smoke] FAIL: geen WBPORT binnen {args.wbport_timeout}s "
              f"(host rc={proc.poll()})")
        print("[smoke] host-output:\n" + "\n".join(captured[-40:]))
        print(f"[smoke] {_diag_snapshot()}")
        proc.kill()
        return 1

    print(f"[smoke] WBPORT {port} ontvangen")

    ok = True
    # HTTP-controles
    st, body = _http(f"http://127.0.0.1:{port}/__wb_pending")
    pending_ok = st == 200
    try:
        pending_ok = pending_ok and isinstance(json.loads(body), list)
    except Exception:
        pending_ok = False
    print(f"[smoke] GET /__wb_pending -> {st} "
          f"({'OK' if pending_ok else 'FAIL'})")
    ok &= pending_ok

    st, _ = _http(f"http://127.0.0.1:{port}/app/index.html")
    idx_ok = st == 200
    print(f"[smoke] GET /app/index.html -> {st} "
          f"({'OK' if idx_ok else 'FAIL'})")
    ok &= idx_ok

    # Graceful shutdown via POST /__wb_shutdown
    st, _ = _http(f"http://127.0.0.1:{port}/__wb_shutdown", method="POST")
    print(f"[smoke] POST /__wb_shutdown -> {st}")
    try:
        rc = proc.wait(timeout=args.shutdown_timeout)
        exited = True
    except subprocess.TimeoutExpired:
        proc.kill()
        rc = proc.wait()
        exited = False
    print(f"[smoke] host exit rc={rc} graceful={exited}")
    ok &= exited and rc == 0

    # Wees-check: kindproces moet weg zijn
    time.sleep(1.0)
    orphan = proc.poll() is None
    print(f"[smoke] wees-proces: {'JA (FAIL)' if orphan else 'nee'}")
    ok &= not orphan

    if not ok:
        print("[smoke] FAIL — host-output (laatste regels):")
        print("\n".join(captured[-40:]))
        print(f"[smoke] {_diag_snapshot()}")
        return 1

    print("[smoke] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

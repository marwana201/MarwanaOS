"""Fase 4D.3 — Connected backend-kill & herstel (T-C1, API-niveau).

Gebruikt de connected_e2e Backend (eigen uvicorn + SQLite, port
8899) — GEÏSOLEERD van de dageligse backend/data.

Scenario:
  1. start backend, register+login → token
  2. authenticated calls (chat conversations, workspaces)
  3. HARD KILL (proc.kill — equivalents kill -9)
  4. gedrag tijdens uitval: health + api-call latency/fout
  5. restart, login opnieuw, authenticated calls opnieuw
  6. Session/token-persistentie over restart controleren

Meet: recovery-tijd, fouttyped, of data consistent blijft.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools" / "connected_e2e"))
import harness as H  # noqa: E402


def api(method, path, token=None, body=None, timeout=10):
    url = f"{H.BASE_URL}/api/v1{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type":
                                          "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}"), \
                round((time.monotonic() - t0) * 1000)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}"), \
                round((time.monotonic() - t0) * 1000)
        except Exception:
            return e.code, {}, round((time.monotonic() - t0) * 1000)
    except Exception as e:
        return None, {"error": repr(e)}, \
            round((time.monotonic() - t0) * 1000)


def main():
    workdir = Path(tempfile.mkdtemp(prefix="marwana_conn_res_"))
    b = H.Backend(workdir)
    log = []

    def rec(step, ok, detail=""):
        log.append((step, ok, detail))
        print(f"[conn] {step}: {'OK' if ok else 'FAIL'} {detail}")

    try:
        b.start()
        rec("backend-start", True)

        st, body, ms = api("POST", "/auth/register", body={
            "email": "resilience@example.com", "password": "Resilience123!",
            "username": "resilience", "display_name": "Res",
            "age": 30})
        rec("register", st in (200, 201), f"{st} {ms}ms")

        st, body, ms = api("POST", "/auth/login", body={
            "email": "resilience@example.com", "password": "Resilience123!"})
        token = (body.get("access_token") or body.get("token")
                 or (body.get("data") or {}).get("access_token"))
        rec("login", st == 200 and bool(token), f"{st} {ms}ms")

        st, convs, ms = api("GET", "/chat/conversations", token=token)
        rec("chat-conversations-authed", st == 200,
            f"{st} items={len(convs if isinstance(convs, list) else convs.get('items', convs.get('conversations', [])))} {ms}ms")

        st, ws, ms = api("GET", "/workspaces", token=token)
        rec("workspaces-authed", st == 200, f"{st} {ms}ms")

        # === HARD KILL ===
        b.proc.kill()
        try:
            b.proc.wait(timeout=10)
        except Exception:
            pass
        time.sleep(1.0)
        rec("backend-killed", b.proc.poll() is not None,
            f"rc={b.proc.returncode}")

        # Gedrag tijdens uitval
        t0 = time.monotonic()
        healthy = b.health()
        down_ms = round((time.monotonic() - t0) * 1000)
        rec("health-during-outage", not healthy,
            f"health={healthy} detect={down_ms}ms")

        st, body, ms = api("GET", "/chat/conversations",
                           token=token, timeout=5)
        rec("api-during-outage-fails-fast", st is None or st >= 500,
            f"status={st} {ms}ms (connect-refused = correct)")

        # Client-side callers moeten niet hangnen: meet dat de call
        # binnen redelijke tijd faalt (timeout=5s afgedwongen).
        rec("api-timeout-bounded", ms < 6000, f"{ms}ms")

        # === RESTART ===
        t0 = time.monotonic()
        b.start(timeout=60)
        rec("backend-restart", True,
            f"{round((time.monotonic() - t0) * 1000)}ms")

        # Oude token post-restart?
        st, convs2, ms = api("GET", "/chat/conversations",
                             token=token)
        rec("old-token-post-restart", st == 200,
            f"{st} {ms}ms — sessie persistent over restart")

        # Opnieuw inloggen
        st, body, ms = api("POST", "/auth/login", body={
            "email": "resilience@example.com", "password": "Resilience123!"})
        token2 = (body.get("access_token") or body.get("token")
                  or (body.get("data") or {}).get("access_token"))
        rec("relogin", st == 200 and bool(token2), f"{st} {ms}ms")

        st, ws2, ms = api("GET", "/workspaces", token=token2 or token)
        rec("workspaces-post-restart", st == 200, f"{st} {ms}ms")

        st, convs3, ms = api("GET", "/chat/conversations",
                             token=token2 or token)
        rec("chat-post-restart", st == 200, f"{st} {ms}ms")

        # Data-consistentie: conversations van voor/na kill gelijk?
        if isinstance(convs, list) and isinstance(convs3, list):
            same = len(convs) == len(convs3)
            rec("data-consistency", same,
                f"conv count {len(convs)} -> {len(convs3)}")
    finally:
        try:
            b.stop()
        except Exception:
            pass

    fails = [s for s, ok, _ in log if not ok]
    print(f"\n[conn] {len(log) - len(fails)}/{len(log)} OK")
    for f_ in fails:
        print(f"  FAIL: {f_}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())

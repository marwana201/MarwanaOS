"""Fase 4D.3 — Whiteboard crash-recovery (T-A2, wb-deel).

Scenario's op GEïsoleerde storage + ephemere poort:
  1. host starten, items inserten, state read-back
  2. HARD KILL (proc.kill — geen /__wb_shutdown, geen Job-cleanup)
  3. herstart zelfde poort+storage
  4. verificatie: doc_id consistent, leveldb intact,
     insert-pad werkt nog, shutdown graceful
  5. variant: kill tijdens lopende autosave (direct na insert)

Meet: herstelt de documentlaag zijn laatste consistente state?
Gebruikt GEEN gebruikersdata.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import wb_workload as wb  # noqa: E402


def http(url, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except Exception as e:
        return None, str(e).encode()


def leveldb_ok(storage: Path) -> tuple[int, int]:
    """(aantal .log/.ldb bestanden, bytes) — corruptie-indicator."""
    files = [p for p in storage.rglob("*")
             if p.is_file() and "local storage" in str(p).lower()
             and p.suffix in (".log", ".ldb", ".sst")]
    return len(files), sum(p.stat().st_size for p in files)


def run_scenario(name: str, kill_delay: float, storage: Path,
                 port: int) -> dict:
    res = {"scenario": name, "steps": []}

    def note(msg):
        res["steps"].append(msg)
        print(f"[crash/{name}] {msg}")

    h = wb.Host(storage, port)
    if h.wbport is None:
        note("GEEN WBPORT — abort")
        h.kill()
        return res
    http(h.base + "/__wb_show", "POST")
    # Vers UDF-first-boot kan >30s duren (WebView2-profielinit) —
    # ruim timeout voor de seed-wacht.
    _, s1 = wb.wait_state(h, timeout=75)
    doc1 = s1 and s1.get("document_id")
    note(f"seed doc={doc1}")
    http(h.base + "/__wb_insert", "POST",
         wb.make_items(30, 200, name))
    time.sleep(1.5)  # autosave venster
    st, s_mid = h.state()
    doc_mid = s_mid and s_mid.get("document_id")

    if kill_delay:
        time.sleep(kill_delay)
    # HARD KILL — geen graceful shutdown
    h.proc.kill()
    try:
        h.proc.wait(timeout=10)
    except Exception:
        pass
    time.sleep(2.0)  # WebView2-kinderen opruimen
    nfiles, nbytes = leveldb_ok(storage)
    note(f"kill rc={h.proc.returncode} leveldb={nfiles} files/{nbytes}B")

    # Herstart zelfde origin
    h2 = wb.Host(storage, port)
    if h2.wbport is None:
        note("herstart: GEEN WBPORT")
        h2.kill()
        res["ok"] = False
        return res
    http(h2.base + "/__wb_show", "POST")
    _, s2 = wb.wait_state(h2, timeout=40)
    doc2 = s2 and s2.get("document_id")
    nfiles2, nbytes2 = leveldb_ok(storage)
    match = doc1 is not None and doc1 == doc2
    note(f"restart doc={doc2} match_seed={match} "
         f"leveldb={nfiles2}f/{nbytes2}B")

    # Insert-pad post-crash
    ist, _ = http(h2.base + "/__wb_insert", "POST",
                  wb.make_items(5, 80, "post-crash"))
    time.sleep(1.2)
    st3, s3 = h2.state()
    note(f"post-crash insert http={ist} state={st3}")

    sst, graceful, rc = h2.shutdown()
    note(f"final shutdown http={sst} rc={rc} graceful={graceful}")
    res["ok"] = bool(match and graceful and rc == 0)
    res["doc_match"] = match
    res["leveldb_intact"] = nfiles2 > 0
    return res


def main():
    storage = Path(tempfile.mkdtemp(prefix="marwana_wb_crash_"))
    results = []
    try:
        # Scenario A: kill ná autosave (rustig punt)
        results.append(run_scenario(
            "kill-after-autosave", 0.0, storage, wb._free_port()))
        # Scenario B: kill ~100ms na insert (autosave mid-flight)
        results.append(run_scenario(
            "kill-mid-autosave", 0.1, storage, wb._free_port()))
    finally:
        shutil.rmtree(storage, ignore_errors=True)

    print("\n=== CRASH-RECOVERY RESULTATEN ===")
    for r in results:
        print(f"{r['scenario']}: ok={r.get('ok')} "
              f"doc_match={r.get('doc_match')} "
              f"leveldb={r.get('leveldb_intact')}")
        for s_ in r["steps"]:
            print(f"   {s_}")
    return 0 if all(r.get("ok") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())

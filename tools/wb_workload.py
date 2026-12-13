"""Fase 4D.1 — Whiteboard active workload (T-B1/B2/C2).

Drijft de échte whiteboard-host aan via HTTP-IPC:
  start → /__wb_insert (echte document-bewerkingen) → /__wb_state
  → /__wb_shutdown → herstart. Meet de volledige procesboom
  (python-host + msedgewebview2-kinderen), leveldb-opslag op schijf
  en start/stop-latency. Gebruikt een GEÏSOLEERDE
  MARWANAOS_DATA_DIR — nooit de echte gebruikersdata.

Scenario's:
  cycles      N× start→insert→state→shutdown (default)
  --persist   na shutdown herstart opZELFDE poort+storage → zelfde
              document_id verwacht (localStorage-persistentie)
  --origin    herstart op ANDERE poort, zelfde storage → andere
              origin → ander document_id (T-B2 empirisch bewijs)
  --items K --text-chars C   document-groei per cyclus

Gebruik:
    .venv/Scripts/python.exe tools/wb_workload.py \
        [--cycles 5] [--items 40] [--text-chars 200] \
        [--persist] [--origin] [--keep-data] \
        [--out tools/_wb_workload.csv]

Exitcode 0 = PASS, 1 = FAIL. Altijd cleanup van host + tempdir
(tenzij --keep-data).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOST_MODULE = "apps.whiteboard_window"


def _http(url: str, method: str = "GET", body=None, timeout: float = 10.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, str(e).encode()


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _leveldb_kb(storage: Path) -> int:
    """Grootte van localStorage-leveldb (proxy voor opgeslagen bytes)."""
    total = 0
    try:
        for p in storage.rglob("*"):
            if p.is_file() and ("Local Storage" in str(p)
                                or "Local Storage" in str(p.parent)):
                total += p.stat().st_size
    except OSError:
        pass
    return total // 1024


def _tree_stats(proc: subprocess.Popen):
    """private/WS/cpu over host + alle children (WebView2 incl.)."""
    try:
        import psutil
        root = psutil.Process(proc.pid)
        procs = [root] + root.children(recursive=True)
        priv = ws = 0
        cpu = 0.0
        wv2 = 0
        for p in procs:
            try:
                mi = p.memory_full_info()
                priv += getattr(mi, "private", p.memory_info().rss)
                ws += p.memory_info().rss
                ct = p.cpu_times()
                cpu += ct.user + ct.system
                if "msedgewebview2" in p.name().lower():
                    wv2 += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return {"procs": len(procs), "webview2": wv2,
                "private_mb": round(priv / 1048576, 1),
                "ws_mb": round(ws / 1048576, 1),
                "cpu_s": round(cpu, 1)}
    except Exception:
        return {"procs": 0, "webview2": 0, "private_mb": 0.0,
                "ws_mb": 0.0, "cpu_s": 0.0}


class Host:
    """Één whiteboard-host-proces met HTTP-helpers."""

    def __init__(self, storage: Path, port: int):
        self.storage = storage
        self.port = port
        env = dict(os.environ)
        env["MARWANAOS_DATA_DIR"] = str(storage)
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        self.t0 = time.monotonic()
        self.proc = subprocess.Popen(
            [sys.executable, "-m", HOST_MODULE, str(port)],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", env=env)
        self.wbport = None
        self._drained: list[str] = []
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            line = self.proc.stdout.readline() if self.proc.stdout else ""
            if line:
                self._drained.append(line.rstrip())
                if line.startswith("WBPORT "):
                    self.wbport = int(line.split()[1])
                    break
            elif self.proc.poll() is not None:
                break
            else:
                time.sleep(0.05)
        # stdout verder drainen zodat de pipe niet blokkeert
        import threading
        def _drain():
            try:
                for l in self.proc.stdout:  # type: ignore[union-attr]
                    self._drained.append(l.rstrip())
            except Exception:
                pass
        threading.Thread(target=_drain, daemon=True).start()
        self.start_ms = round((time.monotonic() - self.t0) * 1000)

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.wbport}"

    def insert(self, items) -> tuple[int | None, bytes]:
        return _http(self.base + "/__wb_insert", "POST", items)

    def state(self):
        st, body = _http(self.base + "/__wb_state")
        try:
            return st, json.loads(body)
        except Exception:
            return st, None

    def shutdown(self, timeout=45.0) -> tuple[int | None, bool, int | None]:
        st, _ = _http(self.base + "/__wb_shutdown", "POST")
        try:
            rc = self.proc.wait(timeout=timeout)
            return st, True, rc
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return st, False, self.proc.wait()

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
        try:
            self.proc.wait(timeout=10)
        except Exception:
            pass


def wait_state(h: "Host", timeout: float = 30.0):
    """Poll /__wb_state tot de webapp een docstate reportte.

    De eerste boot is traag (WebView2 + JS + doc-open + autosave);
    30s dekt cold-start op een drukke machine. Geeft (status, body).
    """
    deadline = time.monotonic() + timeout
    st = body = None
    while time.monotonic() < deadline:
        st, body = h.state()
        if st == 200 and body:
            return st, body
        time.sleep(0.5)
    return st, body


def make_items(n: int, text_chars: int, tag: str) -> list[dict]:
    """Echte insert-items via /__wb_insert → insertExternal-pad."""
    filler = (tag * ((text_chars // max(1, len(tag))) + 1))[:text_chars]
    return [{"kind": "text", "text": f"{filler}-{i}",
             "x": 40 + (i % 10) * 30, "y": 40 + (i // 10) * 30}
            for i in range(n)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=5)
    ap.add_argument("--items", type=int, default=40)
    ap.add_argument("--text-chars", type=int, default=200)
    ap.add_argument("--persist", action="store_true",
                    help="herstart zelfde poort+storage → doc-id-check")
    ap.add_argument("--origin", action="store_true",
                    help="herstart andere poort, zelfde storage → "
                         "origin-dependentie-check")
    ap.add_argument("--keep-data", action="store_true")
    ap.add_argument("--fresh-storage", action="store_true",
                    help="nieuwe MARWANAOS_DATA_DIR per cyclus "
                         "(A/B-test voor storage-contention)")
    ap.add_argument("--wbport-timeout", type=float, default=90.0)
    ap.add_argument("--out", default="tools/_wb_workload.csv")
    args = ap.parse_args()

    storage = Path(tempfile.mkdtemp(prefix="marwana_wb_workload_"))
    rows = []
    fails = []
    t_run = time.monotonic()
    extra_storages: list[Path] = []

    def record(cycle: str, phase: str, host: Host | None,
               extra: str = "", stor: Path | None = None):
        stor = stor or storage
        s = _tree_stats(host.proc) if host else {
            "procs": 0, "webview2": 0, "private_mb": 0.0,
            "ws_mb": 0.0, "cpu_s": 0.0}
        s.update({
            "cycle": cycle, "phase": phase, "port":
            host.wbport if host else "", "doc": extra,
            "ldb_kb": _leveldb_kb(stor),
            "t_s": round(time.monotonic() - t_run, 1)})
        rows.append(s)
        print(f"[wb] {cycle}/{phase}: port={s['port']} procs={s['procs']} "
              f"priv={s['private_mb']}MB ws={s['ws_mb']}MB "
              f"wv2={s['webview2']} ldb={s['ldb_kb']}KB {extra}")

    def start(port: int, stor: Path | None = None) -> Host:
        h = Host(stor or storage, port)
        if h.wbport is None:
            fails.append(f"{cycle_label}: geen WBPORT "
                         f"(rc={h.proc.poll()})")
            fails.extend(h._drained[-10:])
            h.kill()
            raise RuntimeError("WBPORT timeout")
        return h

    cycle_label = "init"
    try:
        for c in range(1, args.cycles + 1):
            cycle_label = f"c{c}"
            port = _free_port()
            if args.fresh_storage:
                cyc_storage = Path(tempfile.mkdtemp(
                    prefix=f"marwana_wb_c{c}_"))
                extra_storages.append(cyc_storage)
            else:
                cyc_storage = storage
            h = start(port, cyc_storage)
            record(c, "started", h, stor=cyc_storage)

            # /__wb_pending-poll loopt alleen als de pagina ZICHTBAAR
            # is (visibilitychange-stuurbaar, F1.5) — een hidden
            # pywebview-venster heeft document.hidden=true → de queue
            # zou nooit drainen. /__wb_show is het echte pad (parent
            # doet dit bij whiteboard-open).
            sst, _ = _http(h.base + "/__wb_show", "POST")
            record(c, "shown", h, f"http={sst}", stor=cyc_storage)
            time.sleep(1.2)

            # Wachtt tot webapp gedraaid heeft (state report)
            st, st_body = wait_state(h)
            record(c, "state-first", h,
                   f"doc={st_body and st_body.get('document_id')}",
                   stor=cyc_storage)
            if not st_body:
                fails.append(f"{cycle_label}: geen state-report "
                             f"binnen 30s")
                # Forensiek: host-output + procesboom bij de flake
                fails.extend(f"host: {l}" for l in h._drained[-15:])
                try:
                    import psutil
                    me = psutil.Process(h.proc.pid)
                    fails.append("boom: " + ", ".join(
                        f"{k.name()}x{v}" for k, v in
                        __import__('collections').Counter(
                            x.name() for x in
                            me.children(recursive=True)).items()))
                except Exception:
                    pass

            # Document-groei via echte insert-pijplijn
            items = make_items(args.items, args.text_chars, f"c{c}")
            ist, ibody = h.insert(items)
            ok_insert = ist == 204 or ist == 200
            time.sleep(1.5)  # autosave-debounce 600ms + render
            record(c, "inserted", h,
                   f"http={ist} items={len(items)}"
                   + ("" if ok_insert else f" body={ibody[:120]!r}"),
                   stor=cyc_storage)
            if not ok_insert:
                fails.append(f"{cycle_label}: insert http={ist}")

            st, st_body = h.state()
            record(c, "state-after", h,
                   f"pages={st_body and st_body.get('page_count')}",
                   stor=cyc_storage)

            sst, graceful, rc = h.shutdown()
            record(c, "stopped", h, f"http={sst} rc={rc} g={graceful}", stor=cyc_storage)
            if not graceful or rc != 0:
                fails.append(f"{cycle_label}: shutdown rc={rc} "
                             f"graceful={graceful}")
            h = None
            time.sleep(1.0)  # WebView2-processenhooter weg

        # --- persistentie-checks (één extra cyclus) ---
        if args.persist or args.origin:
            cycle_label = "persist"
            port1 = _free_port()
            h = start(port1)
            _http(h.base + "/__wb_show", "POST")
            time.sleep(1.2)
            _, s1 = wait_state(h)
            doc1 = s1 and s1.get("document_id")
            # marker-item zodat het doc Dirty→save wordt
            h.insert(make_items(5, 120, "persist-marker"))
            time.sleep(1.5)
            _, s1b = h.state()
            h.shutdown()
            record("persist", "seed-stopped", h, f"doc={doc1}")
            h = None
            time.sleep(1.0)

            if args.persist:
                h = start(port1)  # ZELFDE poort+storage=zelfde origin
                _http(h.base + "/__wb_show", "POST")
                _, s2 = wait_state(h)
                doc2 = s2 and s2.get("document_id")
                same = doc1 is not None and doc1 == doc2
                record("persist", "restarted-same-port", h,
                       f"doc={doc2} match={same}")
                if not same:
                    fails.append("persist: document_id na herstart "
                                 f"verschillend ({doc1} -> {doc2})")
                h.shutdown()

            if args.origin:
                port2 = _free_port()
                while port2 == port1:
                    port2 = _free_port()
                h = start(port2)  # ANDERE poort=andere origin
                _http(h.base + "/__wb_show", "POST")
                _, s3 = wait_state(h)
                doc3 = s3 and s3.get("document_id")
                diff = doc3 is not None and doc3 != doc1
                record("origin", "restarted-other-port", h,
                       f"doc={doc3} differs_from_seed={diff}")
                # doc3 ≠ doc1 is de VERWACHTING (lege bibliotheek op
                # nieuwe origin) — niet als fail, als bevinding.
                h.shutdown()
    except Exception as exc:
        fails.append(f"uitzondering: {exc!r}")
        if 'h' in dir() and h and h.proc.poll() is None:
            h.kill()
    finally:
        if 'h' in dir() and h and h.proc.poll() is None:
            h.kill()

    # CSV
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    # Growth-check over "inserted"-punten
    ins = [r for r in rows if r["phase"] == "inserted"]
    if len(ins) >= 2:
        first, last = ins[0]["private_mb"], ins[-1]["private_mb"]
        growth = (last - first) / first * 100 if first else 0.0
        print(f"[wb] private-growth over {len(ins)} insert-cycli: "
              f"{first} -> {last}MB ({growth:+.1f}%)")

    verdict = "FAIL" if fails else "PASS"
    print(f"[wb] {verdict} — fails={len(fails)} CSV: {out}")
    for f_ in fails[:20]:
        print(f"  - {f_}")
    if not args.keep_data:
        shutil.rmtree(storage, ignore_errors=True)
        for sd in extra_storages:
            shutil.rmtree(sd, ignore_errors=True)
    else:
        print(f"[wb] testdata bewaard: {storage}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

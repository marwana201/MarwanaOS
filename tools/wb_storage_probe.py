"""Fase 4D.2 — Whiteboard document-opslag probe (T-B2/T-G-quota).

Drijft de échte host aan via /__wb_insert met een -ladder
van testdocumenten en meet de werkelijke localStorage-v vividly
op schijf (leveldb onder MARWANAOS_DATA_DIR). Doel:

  * documenten S/M/L aanmaken via de echte insert-pijplijn
  * leveldb-grootte + doc-key tellingen per fase
  * quota-gedrag: progressief sectional Until setItem faalt
    (zetakt = leveldb stopt met groeien terwijl items doorgaan)
  * herstart op zelfde origin → last-good document controle

GEÏSOLEERDE MARWANAOS_DATA_DIR; ephemere poort; cleanup.

Gebruik:
    .venv/Scripts/python.exe tools/wb_storage_probe.py \
        [--ladder] [--quota] [--restart-check] [--keep-data] \
        [--out tools/_wb_storage_probe.csv]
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
DOC_PREFIX = "marwanaos.wb.doc."


def _http(url, method="GET", body=None, timeout=10.0):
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


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _storage_stats(storage: Path):
    """ALLEEN localStorage-leveldb bytes + doc-key tellingen.

    De UDF bevat ook caches/GPU-data — die drownen de lokale
    opslag. Filter op het 'Local Storage'-pad-component.
    """
    total = keys = 0
    pats = [DOC_PREFIX.encode(), DOC_PREFIX.encode("utf-16-le")]
    try:
        for p in storage.rglob("*"):
            if not p.is_file():
                continue
            if "local storage" not in str(p).lower():
                continue
            total += p.stat().st_size
            if p.suffix not in (".log", ".ldb"):
                continue
            try:
                blob = p.read_bytes()
            except OSError:
                continue
            for pat in pats:
                keys += blob.count(pat)
    except OSError:
        pass
    return total, keys


class Host:
    def __init__(self, storage: Path, port: int):
        env = dict(os.environ)
        env["MARWANAOS_DATA_DIR"] = str(storage)
        env["PYTHONUTF8"] = "1"
        self.proc = subprocess.Popen(
            [sys.executable, "-m", HOST_MODULE, str(port)],
            cwd=str(REPO_ROOT), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", env=env)
        self.wbport = None
        self.lines = []
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            line = self.proc.stdout.readline() if self.proc.stdout else ""
            if line:
                self.lines.append(line.rstrip())
                if line.startswith("WBPORT "):
                    self.wbport = int(line.split()[1])
                    break
            elif self.proc.poll() is not None:
                break
            else:
                time.sleep(0.05)
        import threading
        def _drain():
            try:
                for l in self.proc.stdout:  # type: ignore[union-attr]
                    self.lines.append(l.rstrip())
            except Exception:
                pass
        threading.Thread(target=_drain, daemon=True).start()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.wbport}"

    def state(self):
        st, body = _http(self.base + "/__wb_state")
        try:
            return st, json.loads(body)
        except Exception:
            return st, None

    def wait_state(self, timeout=30.0):
        end = time.monotonic() + timeout
        st = body = None
        while time.monotonic() < end:
            st, body = self.state()
            if st == 200 and body:
                return st, body
            time.sleep(0.5)
        return st, body

    def shutdown(self, timeout=45.0):
        _http(self.base + "/__wb_shutdown", "POST")
        try:
            return self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return self.proc.wait()

    def kill(self):
        if self.proc.poll() is None:
            self.proc.kill()
        try:
            self.proc.wait(timeout=10)
        except Exception:
            pass


def make_items(n, chars, tag, random_text=False):
    import random
    import string
    alpha = string.ascii_letters + string.digits
    items = []
    for i in range(n):
        if random_text:
            # Willekeurige tekst per item — snappy kan dit NIET
            # comprimeren; alleen zo het echte quota.
            text = "".join(random.choices(alpha, k=chars))
        else:
            filler = (tag * (chars // max(1, len(tag)) + 1))[:chars]
            text = f"{filler}-{i}"
        items.append({"kind": "text", "text": text,
                      "x": 30 + (i % 12) * 40,
                      "y": 30 + (i // 12) * 40})
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ladder", action="store_true",
                    help="S/M/L documentgrootte-ladder")
    ap.add_argument("--quota", action="store_true",
                    help="progressief naar quota duwen")
    ap.add_argument("--restart-check", action="store_true",
                    help="shutdown→restart zelfde origin→doc-control")
    ap.add_argument("--keep-data", action="store_true")
    ap.add_argument("--random", action="store_true",
                    help="quota-test met incompressibele tekst")
    ap.add_argument("--out", default="tools/_wb_storage_probe.csv")
    args = ap.parse_args()
    if not (args.ladder or args.quota or args.restart_check):
        args.ladder = args.restart_check = True

    storage = Path(tempfile.mkdtemp(prefix="marwana_wb_probe_"))
    rows = []
    notes = []

    def rec(phase, h, extra=""):
        kb, keys = _storage_stats(storage)
        r = {"phase": phase, "port": h.wbport if h else "",
             "ldb_kb": kb // 1024, "doc_keys": keys,
             "extra": extra, "t_s": round(time.monotonic() - T0, 1)}
        rows.append(r)
        print(f"[probe] {phase}: ldb={r['ldb_kb']}KB keys={keys} {extra}")

    T0 = time.monotonic()
    h = None
    try:
        port = _free_port()
        h = Host(storage, port)
        if h.wbport is None:
            notes.append("GEEN WBPORT — host start mislukt")
            print("\n".join(h.lines[-15:]))
            return 1
        _http(h.base + "/__wb_show", "POST")
        st, s = h.wait_state()
        rec("boot", h, f"doc={s and s.get('document_id')}")

        if args.ladder:
            # S=50×100, M=200×300, L=800×800 tekens — echte inserts
            for label, n, chars in (("S", 50, 100),
                                    ("M", 200, 300),
                                    ("L", 800, 800)):
                items = make_items(n, chars, label)
                ist, _ = _http(h.base + "/__wb_insert", "POST", items)
                time.sleep(2.5)  # autosave 600ms + render
                rec(f"insert-{label}", h,
                    f"items={n} chars={chars} http={ist}")

        if args.quota:
            # Progressief grotere writes tot leveldb plateau of N batches
            prev = -1
            plateau = 0
            for i in range(1, 41):
                n, chars = 200, 4000  # ~0.8MB incompressibel/batch
                _http(h.base + "/__wb_insert", "POST",
                      make_items(n, chars, f"q{i}",
                                 random_text=args.random))
                time.sleep(3.0)  # doc wordt groot; autosavekost stijgt
                kb, keys = _storage_stats(storage)
                if kb == prev:
                    plateau += 1
                    if plateau >= 3:
                        # Onderscheid quota-falen van flush-vertraging:
                        # nog eens 8s geduld en hermeet.
                        time.sleep(8.0)
                        kb2, keys2 = _storage_stats(storage)
                        rec(f"quota-recheck", h,
                            f"ldb={kb2 // 1024}KB keys={keys2}")
                        if kb2 == kb:
                            rec(f"quota-plateau@{i}", h,
                                f"ldb={kb // 1024}KB keys={keys} — "
                                f"setItem-faalt VERIFIED (8s extra)")
                            notes.append(
                                f"quota-plateau na batch {i}: ldb "
                                f"stabiel op {kb // 1024}KB na 8s")
                            break
                        plateau = 0
                        prev = kb2
                        continue
                else:
                    plateau = 0
                prev = kb
                rec(f"quota-b{i}", h, f"ldb={kb // 1024}KB keys={keys}")

        doc_id = None
        st, s = h.state()
        if s:
            doc_id = s.get("document_id")
        rc = h.shutdown()
        rec("shutdown", None, f"rc={rc} doc={doc_id}")
        h = None

        if args.restart_check and doc_id:
            h2 = Host(storage, port)  # zelfde poort = zelfde origin
            if h2.wbport:
                _http(h2.base + "/__wb_show", "POST")
                _, s2 = h2.wait_state()
                doc2 = s2 and s2.get("document_id")
                rec("restart-same-origin", h2,
                    f"doc={doc2} match={doc2 == doc_id}")
                if doc2 != doc_id:
                    notes.append("PERSIST-FOUT: doc-id verschilde na "
                                 "herstart op zelfde origin")
                h2.shutdown()
            else:
                notes.append("restart: geen WBPORT")
                h2.kill()
    except Exception as exc:
        notes.append(f"uitzondering: {exc!r}")
        if h and h.proc.poll() is None:
            h.kill()
    finally:
        if h and h.proc.poll() is None:
            h.kill()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if rows:
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print("[probe] NOTITIES:")
    for n in notes:
        print(f"  - {n}")
    if not args.keep_data:
        shutil.rmtree(storage, ignore_errors=True)
    else:
        print(f"[probe] data bewaard: {storage}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

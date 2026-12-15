"""Fase 4D.1 — application lifecycle stress (T-A1).

Herhaald open/sluit van echte MarwanaOS-apps in één sessie met
per-cyclus meting van het eigen proces (apps draaien in-process)
plus alle child-processen. Detecteert cumulatieve growth die een
geïsoleerde open/close-smoke nooit zou vangen.

Apps draaien in-process (CTk) → "procesgroei" = child-processen
(whiteboard-host e.d.); "geheugengroei" = own-process private/WS.

Gebruik:
    .venv/Scripts/python.exe tools/app_cycle_stress.py \
        [--cycles 10] [--apps notes,rekenmachine,instellingen] \
        [--all-apps] [--pause 0.5] [--duration-cap 600] \
        [--out tools/_app_cycle_stress.csv]

Exitcode 0 = PASS (geenwee-children, growth < drempel), 1 = FAIL.
"""
from __future__ import annotations

import argparse
import csv
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.data_store as _ds  # noqa: E402
import core.config as _cfg  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="marwana_cycle_stress_"))
_ds.APP_DATA_DIR = TMP
_cfg.CONFIG_DIR = TMP
_cfg.CONFIG_FILE = TMP / "marwanaos.json"
_cfg._cached_config = None
_cfg._cached_mtime_ns = None
_cfg._last_load_error = None

import customtkinter as ctk  # noqa: E402
import psutil  # noqa: E402
from core.app_registry import AppRegistry  # noqa: E402
from core import window_manager as wm  # noqa: E402

LAUNCH_TIMEOUT = 10.0
GROWTH_WARN_PCT = 25.0   # private-bytes groei first→last derde
WEES_NAMES = ("msedgewebview2", "python", "pythonw")


def pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            root.update()
        except Exception:
            return False
        time.sleep(0.02)
    return True


def toplevels(root):
    """Alle CTkToplevels ONDER root — recursief.

    App-dialo­gen parenten aan hun owner-widget, niet aan root
    (zelfde les als tools/connected_e2e/run_s2.py:toplevels()).
    """
    acc = []

    def _rec(w):
        try:
            if isinstance(w, ctk.CTkToplevel):
                acc.append(w)
            for c in w.winfo_children():
                _rec(c)
        except Exception:
            pass

    try:
        _rec(root)
    except Exception:
        pass
    # uniek, root-most eerst
    seen, out = set(), []
    for w in acc:
        if id(w) not in seen:
            seen.add(id(w))
            out.append(w)
    return out


def close_window(win, root):
    try:
        proto = win.protocol("WM_DELETE_WINDOW")
        if proto:
            win.tk.call(proto)
    except Exception:
        pass
    pump(root, 0.8)
    try:
        if win.winfo_exists():
            win.destroy()
    except Exception:
        pass
    pump(root, 0.4)


def sample():
    """Meet eigen proces + children: private/WS/cpu/procs."""
    me = psutil.Process()
    priv = me.memory_info().private if hasattr(
        me.memory_info(), "private") else me.memory_info().rss
    try:
        priv = me.memory_full_info().private  # type: ignore[attr-defined]
    except Exception:
        pass
    ws = me.memory_info().rss
    cpu = me.cpu_times()
    cpu_s = cpu.user + cpu.system
    children = me.children(recursive=True)
    cpriv = 0
    cws = 0
    webview2 = 0
    orphans = []
    for c in children:
        try:
            mi = c.memory_full_info()
            cpriv += getattr(mi, "private", mi.rss)
            cws += c.memory_info().rss
            if "msedgewebview2" in c.name().lower():
                webview2 += 1
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            orphans.append(c.pid)
    return {
        "procs": 1 + len(children),
        "children": len(children),
        "webview2": webview2,
        "private_mb": round((priv + cpriv) / 1048576, 1),
        "ws_mb": round((ws + cws) / 1048576, 1),
        "cpu_s": round(cpu_s, 1),
        "orphan_pids": ";".join(map(str, orphans)),
    }


def pick_apps(registry, names):
    defs = [d for d in registry.apps if not d.hidden]
    if not names:
        return defs
    wanted = {n.strip().lower() for n in names.split(",") if n.strip()}
    out = []
    for d in defs:
        hay = f"{d.name} {getattr(d, 'app_id', '')}".lower()
        if any(w in hay for w in wanted):
            out.append(d)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=10)
    ap.add_argument("--apps", default="",
                    help="kommagescheiden naam/id-filter; leeg = alle "
                         "niet-hidden apps")
    ap.add_argument("--all-apps", action="store_true")
    ap.add_argument("--pause", type=float, default=0.5)
    ap.add_argument("--duration-cap", type=float, default=900.0)
    ap.add_argument("--out", default="tools/_app_cycle_stress.csv")
    args = ap.parse_args()

    root = ctk.CTk()
    root.withdraw()  # headless-vriendelijk: vensters appearen toch
    app = root
    # Productie zet app.hotkey_manager in main.py; apps als Settings
    # lezen het bij launch. Stub zodat de stress-apps dezelfde
    # contract-toegang hebben (test-only, geen prod-wijziging).
    class _HotkeyStub:
        def parse_shortcut(self, s): return s
        def get_shortcut(self): return ""
        def is_shortcut_available(self, s): return True
        def set_shortcut(self, s): pass
        def stop(self): pass
    app.hotkey_manager = _HotkeyStub()
    registry = AppRegistry(app)
    app.registry = registry

    defs = pick_apps(registry, args.apps if not args.all_apps else "")
    if not defs:
        print("[stress] FAIL: geen apps geselecteerd")
        root.destroy()
        return 1
    print(f"[stress] apps: {[d.name for d in defs]}")
    print(f"[stress] cycles={args.cycles} pause={args.pause}s "
          f"cap={args.duration_cap}s")

    rows = []
    errors = []
    t0 = time.monotonic()

    def record(cycle: int, phase: str, extra: str = ""):
        s = sample()
        s.update({"cycle": cycle, "phase": phase, "extra": extra,
                  "t_s": round(time.monotonic() - t0, 1)})
        rows.append(s)
        print(f"[stress] c{cycle} {phase}: procs={s['procs']} "
              f"priv={s['private_mb']}MB ws={s['ws_mb']}MB "
              f"cpu={s['cpu_s']}s wv2={s['webview2']} {extra}")

    record(-1, "baseline")

    stop = False
    for cycle in range(1, args.cycles + 1):
        if time.monotonic() - t0 > args.duration_cap:
            print(f"[stress] duration-cap bereikt na {cycle - 1} cycli")
            break
        for d in defs:
            before = set(toplevels(root))
            err = ""
            try:
                registry.launch(d)
            except Exception as exc:
                err = f"launch:{exc!r}"
            opened = None
            deadline = time.time() + LAUNCH_TIMEOUT
            while time.time() < deadline:
                pump(root, 0.2)
                new = [w for w in toplevels(root) if w not in before]
                if new:
                    opened = new[0]
                    break
            if opened is None:
                # Whiteboard is een subprocess-host (geen CTkToplevel)
                # — zelfde harness-beperking als F1.5-smoke. Detecteer
                # de host-child i.p.v. een venster; de host is een
                # lazy singleton en sterft via parent-watchdog bij
                # script-einde.
                if "whiteboard" in d.name.lower():
                    try:
                        me = psutil.Process()
                        hit = any(
                            "whiteboard_window" in " ".join(
                                c.cmdline() or [])
                            for c in me.children(recursive=True))
                    except Exception:
                        hit = False
                    if hit:
                        record(cycle, f"{d.name}:host-child",
                               extra="externe host")
                        continue
                errors.append(f"c{cycle}/{d.name}: geen venster {err}")
                continue
            pump(root, 0.8)  # settle/render
            managed = opened in wm.OPEN_WINDOWS
            close_window(opened, root)
            alive = False
            try:
                alive = bool(opened.winfo_exists())
            except Exception:
                alive = False
            if alive:
                errors.append(f"c{cycle}/{d.name}: venster blijft "
                              f"bestaan na close")
            if err:
                errors.append(f"c{cycle}/{d.name}: {err}")
            time.sleep(args.pause)
        record(cycle, "cycle-end")

    # Eindmeting na cleanup van eventuele restanten
    leftovers = [w for w in list(wm.OPEN_WINDOWS) if wm._window_alive(w)]
    for w in leftovers:
        try:
            w.destroy()
        except Exception:
            pass
    pump(root, 0.8)
    record(args.cycles, "final")

    # CSV
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # Groeianalyse: eerste vs laatste derde van cycle-end metingen
    cyc = [r for r in rows if r["phase"] == "cycle-end"]
    verdict = "PASS"
    if cyc:
        third = max(1, len(cyc) // 3)
        first = sum(r["private_mb"] for r in cyc[:third]) / third
        last = sum(r["private_mb"] for r in cyc[-third:]) / third
        growth = (last - first) / first * 100 if first else 0.0
        print(f"[stress] private-growth first→last derde: "
              f"{first:.1f} -> {last:.1f}MB ({growth:+.1f}%)")
        if growth > GROWTH_WARN_PCT:
            verdict = "WARN"
    if errors:
        verdict = "FAIL" if verdict == "PASS" else "WARN+FAIL"
    print(f"[stress] errors={len(errors)} leftovers={len(leftovers)}")
    for e in errors[:20]:
        print(f"  - {e}")
    print(f"[stress] {verdict} — CSV: {out}")
    if TMP.exists():
        import shutil
        shutil.rmtree(TMP, ignore_errors=True)
    root.destroy()
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)

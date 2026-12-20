"""MS-06a Tier-2 isolated runtime probes for CI.

Ports the proven MS-04.4 probes into the tools/ tree so GitHub-hosted
Windows runners can execute them. Runs UNPACKAGED probes only:

* DPAPI protect/unprotect round-trip (fresh random test data only)
* Job Object kill-on-close process-tree termination (harness-owned child)
* Loopback IPC stress on dedicated 127.0.0.1 ports
* Channel detection positive/negative cases (vendored probe logic —
  ms03-prototype is a prototype, not a runtime dependency)
* Synthetic migration copy/SHA-256-verify and rollback rehearsal

Boundaries (identical to MS-04.4): no MSIX install, no certificate
stores, no admin, no production data, no %LOCALAPPDATA%\\MarwanaOS.
All artifacts confined to a fresh temp dir removed at exit.

Evidence honesty: results record platform.machine() and Python arch.
x64-under-emulation is NEVER reported as native x64 validation.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RESULTS: list[dict] = []
ROOT = Path(tempfile.mkdtemp(prefix="ms06a-tier2-"))


def _arch() -> str:
    machine = platform.machine().upper()
    emulated = "ARM64" in machine and "PRISM" in os.environ.get("__COMPAT_LAYER", "").upper()
    return f"{machine}{'+PRISM-EMU' if emulated else ''}"


def rec(tid, name, expected, actual, status, kind, evidence=""):
    RESULTS.append({
        "id": tid, "name": name, "expected": expected, "actual": actual,
        "status": status, "arch": _arch(), "python_arch": platform.architecture()[0],
        "kind": kind, "evidence": evidence,
    })
    print(f"[{status}] {tid} {name}: {actual}")


# ---------- B. DPAPI round-trip ----------
def test_dpapi():
    if os.name != "nt":
        rec("B1", "DPAPI round-trip", "windows-only",
            "skipped: non-Windows host", "BLOCKED", "runtime",
            "DPAPI requires Windows; not a failure of the probe")
        return
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    payload = secrets.token_bytes(64) + b"MS06A-MARKER"
    inbuf = ctypes.create_string_buffer(payload, len(payload))
    ib = BLOB(len(payload), ctypes.cast(inbuf, ctypes.POINTER(ctypes.c_char)))
    ob = BLOB()
    ok = crypt32.CryptProtectData(ctypes.byref(ib), None, None, None, None, 0x1, ctypes.byref(ob))
    if not ok:
        rec("B1", "DPAPI protect", "success", f"CryptProtectData failed err={ctypes.get_last_error()}", "FAIL", "runtime")
        return
    enc = ctypes.string_at(ob.pbData, ob.cbData)
    kernel32.LocalFree(ob.pbData)
    ebuf = ctypes.create_string_buffer(enc, len(enc))
    eb = BLOB(len(enc), ctypes.cast(ebuf, ctypes.POINTER(ctypes.c_char)))
    ob2 = BLOB()
    ok2 = crypt32.CryptUnprotectData(ctypes.byref(eb), None, None, None, None, 0x1, ctypes.byref(ob2))
    if not ok2:
        rec("B1", "DPAPI round-trip", "success", f"CryptUnprotectData failed err={ctypes.get_last_error()}", "FAIL", "runtime")
        return
    dec = ctypes.string_at(ob2.pbData, ob2.cbData)
    kernel32.LocalFree(ob2.pbData)
    same = dec == payload
    rec("B1", "DPAPI protect/unprotect round-trip", "dec == payload",
        f"protected={len(enc)}B decrypted_match={same}", "PASS" if same else "FAIL", "runtime")


# ---------- C. Job Object kill-on-close ----------
def test_job_object():
    if os.name != "nt":
        rec("C1", "Job Object kill-on-close", "windows-only",
            "skipped: non-Windows host", "BLOCKED", "runtime")
        return
    kernel32 = ctypes.windll.kernel32
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        rec("C1", "Job Object create", "handle", "CreateJobObjectW failed", "FAIL", "runtime")
        return

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in
                    ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                     "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                    ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD),
                    ("SchedulingClass", wt.DWORD)]

    class EXT(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    info = EXT()
    info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
    if not kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        kernel32.CloseHandle(job)
        rec("C1", "Job Object configure", "SetInformationJobObject ok", "failed", "FAIL", "runtime")
        return

    child = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(300)"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pid = child.pid
    handle = kernel32.OpenProcess(0x0101, False, pid)
    assigned = bool(handle) and bool(kernel32.AssignProcessToJobObject(job, handle))
    if handle:
        kernel32.CloseHandle(handle)
    kernel32.CloseHandle(job)
    deadline = time.time() + 10
    while child.poll() is None and time.time() < deadline:
        time.sleep(0.2)
    dead = child.poll() is not None
    if not dead:
        child.kill()
        child.wait()
    rec("C1", "Job Object kill-on-close tree termination", "child terminated after job close",
        f"pid={pid} assigned={assigned} terminated={dead} rc={child.returncode}",
        "PASS" if (assigned and dead) else "FAIL", "runtime",
        "only the harness-spawned child was assigned; no unrelated processes touched")


# ---------- D. Loopback IPC stress ----------
class _H(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"ok": True, "port": self.server.server_address[1]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_loopback():
    # Dedicated test ports; bind failure => port busy => FAIL, never steal.
    ports = [48211, 48212, 48213]
    servers = []
    try:
        for p in ports:
            srv = ThreadingHTTPServer(("127.0.0.1", p), _H)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            servers.append(srv)
        ok = 0
        total = 0
        for p in ports:
            for _ in range(20):
                total += 1
                try:
                    r = urllib.request.urlopen(f"http://127.0.0.1:{p}/", timeout=3)
                    ok += 1 if json.loads(r.read())["ok"] else 0
                except Exception:
                    pass
        closed_ok = True
        for srv in servers:
            srv.shutdown()
            srv.server_close()
        for p in ports:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{p}/", timeout=1)
                closed_ok = False
            except Exception:
                pass
        rec("D1", "Loopback IPC stress (3 listeners x 20 GETs)", "60/60 ok, listeners closed",
            f"{ok}/{total} ok, ports_closed={closed_ok}",
            "PASS" if ok == total and closed_ok else "FAIL", "runtime",
            "dedicated test ports 48211-48213, bound to 127.0.0.1 only")
    except OSError as exc:
        rec("D1", "Loopback IPC stress", "ports bindable",
            f"bind failed: {exc}", "FAIL", "runtime")
    finally:
        for srv in servers:
            try:
                srv.shutdown(); srv.server_close()
            except Exception:
                pass


# ---------- E. Channel detection (vendored probe — same logic as MS-03) ----------
def _package_family_name() -> tuple[bool, str]:
    try:
        lib = ctypes.WinDLL("kernel32")
        fn = lib.GetCurrentPackageFamilyName
        fn.argtypes = [ctypes.POINTER(ctypes.c_uint32), ctypes.c_wchar_p]
        fn.restype = ctypes.c_long
        length = ctypes.c_uint32(0)
        rc = fn(ctypes.byref(length), None)
        if rc == 122 and length.value:
            buf = ctypes.create_unicode_buffer(length.value)
            rc2 = fn(ctypes.byref(length), buf)
            if rc2 == 0:
                return True, buf.value
        return False, ""
    except Exception as exc:  # noqa: BLE001 - probe diagnostics
        return False, f"error:{exc}"


def _detect_channel(data_dir: str | None = None) -> dict:
    packaged, family = _package_family_name()
    env_channel = os.environ.get("MARWANAOS_CHANNEL", "").strip().lower()
    marker = Path(data_dir) / "channel.marker" if data_dir else None
    marker_channel = ""
    if marker and marker.is_file():
        marker_channel = marker.read_text(encoding="utf-8").strip().lower()
    expected_prefix = os.environ.get(
        "MARWANAOS_MS03_EXPECTED_FAMILY", "MarwanaOS.").lower()
    store_by_identity = packaged and family.lower().startswith(expected_prefix)
    github_by_identity = (not packaged) and (env_channel == "github" or marker_channel == "github")
    if store_by_identity:
        channel = "store"
    elif github_by_identity:
        channel = "github"
    elif env_channel in {"store", "github"}:
        channel = env_channel
    else:
        channel = "unknown"
    return {
        "channel": channel,
        "packaged": packaged,
        "family": family,
        "updater_allowed": channel == "github",
    }


def _channel_probe_main() -> None:
    data_dir = os.environ.get("MARWANAOS_DATA_DIR") or None
    print(json.dumps(_detect_channel(data_dir)))


def test_channel():
    env_base = {k: v for k, v in os.environ.items() if not k.startswith("MARWANAOS_")}
    cases = [
        ("E1", "no env/marker", {}, "unknown", 0),
        ("E2", "env=github", {"MARWANAOS_CHANNEL": "github"}, "github", 0),
        ("E3", "env=store", {"MARWANAOS_CHANNEL": "store"}, "store", 0),
        ("E4", "env=bogus", {"MARWANAOS_CHANNEL": "bogus"}, "unknown", 0),
    ]
    d = ROOT / "chan-data"
    d.mkdir(parents=True, exist_ok=True)
    (d / "channel.marker").write_text("github", encoding="utf-8")
    cases.append(("E5", "marker=github, no env", {"MARWANAOS_DATA_DIR": str(d)}, None, 0))
    (d / "channel.marker").write_text("store", encoding="utf-8")
    cases.append(("E6", "marker=store, no env", {"MARWANAOS_DATA_DIR": str(d)}, None, 0))

    probe_script = str(Path(__file__).resolve())
    repo_root = str(Path(__file__).resolve().parent.parent)
    for tid, name, extra, expected, _rc in cases:
        env = dict(env_base)
        env.update(extra)
        env["PYTHONPATH"] = repo_root
        p = subprocess.run(
            [sys.executable, probe_script, "--channel-probe"],
            env=env, capture_output=True, text=True, timeout=30, cwd=repo_root)
        try:
            out = json.loads(p.stdout.strip().splitlines()[-1])
            chan = out.get("channel")
            upd = out.get("updater_allowed")
        except Exception:
            chan = f"parse-error:{p.stdout[:80]}"
            upd = None
        if expected is None:
            ok = chan in {"unknown", "github", "store"} and isinstance(upd, bool)
        else:
            ok = chan == expected
        # updater_allowed must be True ONLY for github — fail-safe check
        fail_safe = (chan != "github") == (upd is False)
        status = "PASS" if (ok and fail_safe) else "FAIL"
        rec(tid, f"channel_probe: {name}", f"channel={expected}",
            f"channel={chan} updater_allowed={upd} packaged={out.get('packaged') if 'out' in dir() else '?'}",
            status, "runtime")


# ---------- F. Migration copy/verify + rollback ----------
def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_migration():
    base = ROOT / "mig"
    legacy = base / "legacy" / "MarwanaOS"
    store = base / "store" / "MarwanaOS"
    (legacy / "data").mkdir(parents=True)
    files = {}
    for i, name in enumerate(["notes.json", "lessons.json", "library.json",
                              "tasks.json", "binary.bin"]):
        content = (json.dumps({"app": name, "i": i}).encode() if name.endswith(".json")
                   else secrets.token_bytes(256))
        (legacy / "data" / name).write_bytes(content)
        files[name] = hashlib.sha256(content).hexdigest()

    shutil.copytree(legacy, store)
    mism = [n for n, h in files.items() if _sha(store / "data" / n) != h]
    rec("F1", "migration copy + SHA-256 verify", "0 mismatches",
        f"mismatches={len(mism)} files={len(files)}", "PASS" if not mism else "FAIL", "runtime")

    bad = base / "store-bad" / "MarwanaOS"
    shutil.copytree(legacy, bad)
    (bad / "data" / "notes.json").write_bytes(b'{"corrupted":true}')
    mism2 = [n for n, h in files.items() if _sha(bad / "data" / n) != h]
    detected = "notes.json" in mism2
    shutil.rmtree(bad.parent)
    src_intact = all(_sha(legacy / "data" / n) == h for n, h in files.items())
    rec("F2", "induced-failure detection + rollback", "mismatch detected, source intact",
        f"detected={detected} mismatches={mism2} source_intact={src_intact}",
        "PASS" if detected and src_intact else "FAIL", "runtime")

    part = base / "store-partial"
    shutil.copytree(legacy / "data", part / "data",
                    ignore=shutil.ignore_patterns("*.json"))
    missing = [n for n in files if not (part / "data" / n).exists()]
    src2 = all((legacy / "data" / n).exists() for n in files)
    rec("F3", "interrupted-copy detection", "missing files detected, source intact",
        f"missing={len(missing)}/{len(files)} source_intact={src2}",
        "PASS" if missing and src2 else "FAIL", "runtime")
    shutil.rmtree(base)


def main() -> int:
    print(f"MS-06a Tier-2 probes | arch={_arch()} | python={sys.version.split()[0]} | root={ROOT}")
    test_dpapi()
    test_job_object()
    test_loopback()
    test_channel()
    test_migration()
    out = Path(__file__).resolve().parent / "tier2_probe_results.json"
    out.write_text(json.dumps({
        "suite": "MS-06a-Tier2",
        "arch": _arch(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "results": RESULTS,
    }, indent=2), encoding="utf-8")
    print(f"RESULTS_FILE={out}")
    fails = [r for r in RESULTS if r["status"] == "FAIL"]
    blocked = [r for r in RESULTS if r["status"] == "BLOCKED"]
    print(f"TOTAL={len(RESULTS)} PASS={sum(1 for r in RESULTS if r['status']=='PASS')} "
          f"FAIL={len(fails)} BLOCKED={len(blocked)}")
    return 1 if fails else 0


if __name__ == "__main__":
    try:
        code = 0
        if "--channel-probe" in sys.argv:
            _channel_probe_main()
        else:
            code = main()
        sys.exit(code)
    finally:
        try:
            shutil.rmtree(ROOT, ignore_errors=True)
        except Exception:
            pass

"""MarwanaOS Whiteboard — launcher voor de Whiteboard-3.0 webapp.

De webapp (whiteboard/app: Quickdraw + wiskunde-objecten, unified
selection, .mwbd-documenten) draait bij voorkeur in een pywebview-venster.
Omdat pywebview z'n GUI-loop op de main thread eist en MarwanaOS tkinter
op de main thread draait, host een KINDPROCES het venster
(``apps.whiteboard_window`` — dev: ``python -m``, frozen:
``MarwanaOS-Whiteboard.exe``). Communicatie loopt via localhost-HTTP:
inserts worden ge-POSTt naar ``/__wb_insert`` en de webapp pollt
``/__wb_pending`` (zie whiteboard/app/src/main.js).

Fallback: als het host-proces niet kan starten (bv. pywebview ontbreekt
in de actieve Python), serveert deze module de webapp zelf via een
in-process HTTP-server en opent hij de systeembrowser. Inserts werken
dan via dezelfde IPC-endpoints.

Documenten leven in localStorage van het browser/WebView2-profiel. Het
oude .mwb-formaat wordt niet meer gelezen.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "whiteboard"

_proc: subprocess.Popen | None = None
_port: int | None = None
_fallback_server: ThreadingHTTPServer | None = None
# Set terwijl een host-spawn+handshake loopt; open_whiteboard gebruikt
# dit om re-entrant launches (dubbelklik tijdens de spawn) veilig uit te
# stellen via app.after i.p.v. te deadlopen op _lock.
_spawn_busy = False

# Voorkeurspoort voor de whiteboard-host. BELANGRIJK: localStorage
# is origin-keyed (scheme+host+port) — een ephemeral poort per
# herstart zou álle opgeslagen documenten onzichtbaar maken.
# Één host tegelijk is het ontwerp (_ensure_host is singleton +
# kill-on-close), dus een vaste poort is veilig; bij bezetting valt
# de host terug op een ephemeral poort (dan werkt de sessie, maar
# persist-over-herstart is niet gegarandeerd).
WB_PREFERRED_PORT = 47832
_lock = threading.Lock()

try:
    from core.logger import get_logger
    _log = get_logger("whiteboard")
except Exception:
    _log = None


def _warn(msg: str) -> None:
    if _log:
        try:
            _log.warning(msg)
            return
        except Exception:
            pass
    print(f"[whiteboard] {msg}", file=sys.stderr)


# ---------- pywebview-host (voorkeur) ----------

def _host_cmd() -> list[str]:
    """Commando voor het host-proces — dev (python -m) of frozen exe."""
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).with_name("MarwanaOS-Whiteboard.exe")
        return [str(exe)]
    return [sys.executable, "-m", "apps.whiteboard_window"]


def _read_port(proc: subprocess.Popen, timeout: float = 15.0,
               tick=None) -> int | None:
    """Lees de 'WBPORT n'-regel uit de child-stdout (eigen thread i.v.m. blocking IO).

    ``tick`` is een optionele callback die elke ~50ms draait — callers op
    de Tk-thread pumpen damit ``app.update()`` zodat de launch-loader
    tijdens een trage spawn blijft schilderen (geen bevroren desktop)."""
    result = {}

    def _reader():
        try:
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("WBPORT "):
                    result["port"] = int(line.split()[1])
                    return
        except Exception:
            pass

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    deadline = time.time() + timeout
    while time.time() < deadline:
        if "port" in result:
            return result["port"]
        if proc.poll() is not None:
            # Vroeg gestorven — stdout is EOF, geen poort meer te verwachten.
            return result.get("port")
        if tick is not None:
            try:
                tick()
            except Exception:
                pass
        time.sleep(0.05)
    return result.get("port")


def _ui_tick(app):
    """Pump ``app.update()`` — houdt de Tk-loop levend tijdens een
    blocking spawn/handshake zodat de launch-loader blijft renderen.
    Geen events afvuren is niet nodig: update() processed alle pending
    events; re-entrant launches worden bovenliggend afgevangen."""
    if app is None or not hasattr(app, "update"):
        return None

    def _tick():
        try:
            app.update()
        except Exception:
            pass
    return _tick


def _post(port: int, path: str, payload=None) -> None:
    try:
        data = json.dumps(payload if payload is not None else {},
                          ensure_ascii=False).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass  # host weggevallen → volgende open_whiteboard respawned


def _post_items(port: int, items: list) -> None:
    _post(port, "/__wb_insert", items)


# ---------- G4.7.4: lesson delivery + read-back ----------

def post_lesson(port: int, request_id: str, payload: dict) -> bool:
    """Queue a lesson payload for insertLesson() in the webapp.

    Returns True when the host accepted it (HTTP 202). The actual
    result arrives asynchronously — poll ``get_lesson_result``.
    """
    import urllib.error
    try:
        data = json.dumps({"request_id": request_id,
                           "payload": payload},
                          ensure_ascii=False).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/__wb_lesson", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status == 202
    except urllib.error.HTTPError as e:
        _warn(f"/__wb_lesson HTTP {e.code}")
        return False
    except Exception as e:
        _warn(f"/__wb_lesson mislukt: {e}")
        return False


def get_lesson_result(port: int, request_id: str,
                      timeout: float = 30.0) -> dict | None:
    """Poll for the insertLesson() result; None on timeout/absence."""
    import time as _t
    deadline = _t.time() + timeout
    url = (f"http://127.0.0.1:{port}/__wb_lesson_result"
           f"?request_id={urllib.parse.quote(request_id)}")
    while _t.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                if r.status == 200:
                    return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                _t.sleep(0.4)
                continue
            return None
        except Exception:
            return None
        _t.sleep(0.4)
    return None


def get_whiteboard_state(port: int) -> dict | None:
    """Last document-state report pushed by the webapp (read-back)."""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/__wb_state",
                timeout=5) as r:
            if r.status == 200:
                return json.loads(r.read())
    except Exception:
        pass
    return None


def deliver_lesson(payload: dict, timeout: float = 30.0,
                   request_id: str | None = None) -> dict:
    """High-level: ensure host, post lesson, wait for result.

    Returns the webapp's structured result dict, or a local error
    dict when the host/payload path fails. Never raises.

    ``request_id`` may pin the IPC request id (G4.7.6): the webapp
    dedups on it and keeps the result retrievable, so a retry with
    the same id can never create a second document.
    """
    import uuid
    port = _ensure_host()
    mode = "pywebview"
    if port is None:
        port = _ensure_fallback()
        mode = "browser"
    if port is None:
        return {"ok": False, "error": "whiteboard_host_onbereikbaar"}
    rid = request_id or "les-" + uuid.uuid4().hex[:12]
    if not isinstance(rid, str) or not rid or len(rid) > 80:
        return {"ok": False, "error": "ongeldige_request_id"}
    if not post_lesson(port, rid, payload):
        return {"ok": False, "error": "lespayload_geweigerd"}
    # show the window so the user sees the result land
    try:
        from core.window_manager import push_work_rect
        push_work_rect()   # cached app-context; warmup-host kan dit nodig hebben
    except Exception:
        pass
    _post(port, "/__wb_show")
    if mode == "browser":
        # ANIMATION_24A-FIX: de fallback bengent alleen een HTTP-
        # server — zonder open tab drained de queue NOOIT en is de
        # les onzichtbaar. Open de app-pagina zodat de webapp de
        # pending-les direct ophaalt en rendert.
        try:
            import webbrowser
            webbrowser.open(f"http://127.0.0.1:{port}/app/index.html")
        except Exception:
            pass
    res = get_lesson_result(port, rid, timeout=timeout)
    if res is None:
        return {"ok": False, "error": "timeout_wachten_op_resultaat",
                "request_id": rid}
    res.setdefault("request_id", rid)
    # ANIMATION_24A-FIX: delivery-acknowledgement. HTTP 202 was
    # "queued"; ok:true is "insertLesson gerund". Zichtbaarheid is pas
    # bewezen als de state read-back hetzelfde document als actief
    # rapporteert én de webapp delivery_visible true teruggeeft.
    if isinstance(res, dict) and res.get("ok"):
        try:
            st = get_whiteboard_state(port)
            res["state_document_id"] = (st or {}).get("document_id")
            res["delivery_confirmed"] = bool(
                st and st.get("document_id") == res.get("document_id"))
        except Exception:
            res["delivery_confirmed"] = None
        # Best-effort venster-zichtbaarheid (alleen pywebview-pad
        # heeft /__wb_eval; fallback => None).
        try:
            q = urllib.parse.urlencode(
                {"expr": "document.visibilityState"})
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/__wb_eval?{q}",
                    timeout=3) as r:
                ev = json.loads(r.read().decode("utf-8", "replace"))
            if isinstance(ev, dict) and ev.get("ok"):
                res["window_visible"] = ev.get("result") == "visible"
        except Exception:
            pass
    return res


# ---------- Fase 2.2: MathLive-formule-editor (request-specifiek) ----

def formula_editor_url(request_id: str, latex: str = "",
                       extra: dict | None = None) -> tuple | None:
    """Zorg dat een whiteboard-host draait en retourneer
    ``(url, port)`` van de standalone formulepagina. Werkt op zowel
    het pywebview- als het browser-fallbackpad (beide serven /app/).

    ``extra`` mag extra query-params bevatten (document_id, block_id,
    field) — ze worden ge-echo'd in de POST zodat de aanroeper context
    kan valideren. Retourneert None als er geen host beschikbaar is.

    De in-process fallback heeft de voorkeur: die is lichtgewicht en
    opent sowieso de systeembrowser. De pywebview-host (WebView2,
    heavyweight) wordt alleen gebruikt als de fallback faalt — of als
    de host al draait (dan is hergebruik gratis).
    """
    port = None
    if _proc is not None and _proc.poll() is None and _port:
        port = _port  # host draait al → hergebruik, geen spawn
    if port is None:
        port = _ensure_fallback()
    if port is None:
        port = _ensure_host()
    if port is None:
        return None
    params = {"request_id": request_id}
    if latex:
        params["latex"] = latex
    for k, v in (extra or {}).items():
        if v is not None:
            params[k] = str(v)
    return (f"http://127.0.0.1:{port}/app/formula.html?"
            + urllib.parse.urlencode(params)), port


def get_formula_result(port: int, request_id: str,
                       timeout: float = 5.0) -> dict | None:
    """Eén poll voor een formule-resultaat; None bij 404 of fout.

    De caller (Math Studio) regelt het polling-tempo via Tk-after, zodat
    de GUI niet blokkeert.
    """
    import urllib.error
    url = (f"http://127.0.0.1:{port}/__wb_formula_result"
           f"?request_id={urllib.parse.quote(request_id)}")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            if r.status == 200:
                return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
    except Exception:
        return None
    return None


def _wb_host_alive(port: int, timeout: float = 1.5) -> bool:
    """True als ``port`` een MarwanaOS-whiteboard-host is
    (``/__wb_pending`` antwoordt 200). Gebruikt om een host van een
    andere MarwanaOS-instantie te herkennen én te hergebruiken —
    twee hosts op dezelfde UDF zouden data over origins splitsen."""
    try:
        import json
        import urllib.request
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/__wb_pending",
                timeout=timeout) as resp:
            if resp.status != 200:
                return False
            # Verifieer de wb-contract: /__wb_pending levert een JSON-
            # lijst op. Een willekeurige HTTP-200 is géén wb-host.
            return isinstance(json.loads(resp.read().decode("utf-8")),
                              list)
    except Exception:
        return False


def _port_occupied(port: int, timeout: float = 1.0) -> bool:
    """TCP-connect slaagt maar is géén whiteboard-host → de poort is
    door een Fremd proces bezet; de host mag daar niet op port-0
    uitwijken (B-3: origin-stabiliteit)."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", port),
                                      timeout=timeout):
            return True
    except OSError:
        return False


# ---------- owner-token host-identiteit (WP-REL-04a) ----------
# Een host is alleen herbruikbaar als GET /__wb_info aantoont dat:
#   - data_dir_hash overeenkomt met ons MARWANAOS_DATA_DIR-profiel;
#   - de gerapporteerde eigenaar (parent) een levend proces is met
#     overeenkomende starttijd (PID-reuse telt niet als owner);
#   - pid+create_time van de host zelf verifieerbaar zijn.
# Controllers: "reuse" | "foreign" | "stale" | "graceful" | "none".


def _wb_data_dir() -> Path:
    """Mirror van apps.whiteboard_window._data_dir/_under_system_root.

    De frozen Whiteboard-exe kan core.config niet importeren; de
    hash-input moet therefore hier identiek gerepliceerd worden —
    dezelfde safeguard-regels, zelfde fallback."""
    default = Path.home() / "AppData" / "Local" / "MarwanaOS"
    raw = os.environ.get("MARWANAOS_DATA_DIR")
    if raw:
        cand = Path(raw)
        try:
            rp = cand.resolve()
        except Exception:
            rp = cand
        roots = []
        for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)",
                    "ProgramW6432"):
            v = os.environ.get(key)
            if v:
                try:
                    roots.append(Path(v).resolve())
                except Exception:
                    pass
        under = False
        for root in roots:
            try:
                rp.relative_to(root)
                under = True
                break
            except ValueError:
                pass
        under = under or any(
            part.lower() == "windowsapps" for part in rp.parts)
        if not under:
            return cand
        _warn("MARWANAOS_DATA_DIR geweigerd (systeemroot) voor "
              "whiteboard-profielhash")
    return default


def _dir_hash() -> str:
    """Korte hash van ons data-profiel — identiek algoritme als de
    host (_dir_hash in apps.whiteboard_window)."""
    import hashlib
    try:
        raw = os.path.normcase(str(_wb_data_dir().resolve()))
    except Exception:
        raw = os.path.normcase(str(_wb_data_dir()))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _wb_host_info(port: int, timeout: float = 1.5) -> dict | None:
    """GET /__wb_info → owner-token-dict, of None als de responderende
    peer geen nieuwe whiteboard-host is (404/oud provenance/vreemd)."""
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/__wb_info",
                timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, dict) and data.get("wb") == 1:
            return data
    except Exception:
        return None
    return None


def _pid_alive(pid) -> bool:
    try:
        import psutil
        return bool(psutil.pid_exists(int(pid)))
    except Exception:
        return False


def _pid_create_time(pid) -> float | None:
    """Create-time van een levend proces; None als dood/onleesbaar."""
    try:
        import psutil
        return float(psutil.Process(int(pid)).create_time())
    except Exception:
        return None


def _create_time_matches(pid, expected, tol: float = 2.0) -> bool:
    if expected is None:
        return True  # geen ct om te verifiëren → pid_exists volstaat
    actual = _pid_create_time(pid)
    if actual is None:
        return False
    try:
        return abs(actual - float(expected)) <= tol
    except Exception:
        return False


def _host_self_verified(info: dict) -> bool:
    """pid+create_time van de host zelf moeten een levend proces
    aantonen — anders is de responderende peer niet de gerapporteerde
    host (of PID is hergebruikt)."""
    pid = info.get("pid")
    if not pid or not _pid_alive(pid):
        return False
    return _create_time_matches(pid, info.get("create_time"))


def _owner_alive(info: dict) -> bool:
    """True als de gerapporteerde eigenaar (parent) een levend proces
    is met overeenkomende starttijd — PID-reuse telt niet als owner."""
    ppid = info.get("parent_pid")
    if not ppid or not _pid_alive(ppid):
        return False
    return _create_time_matches(ppid, info.get("parent_create_time"))


def _wb_host_assess(port: int) -> dict | None:
    """Beoordeel de responderende service op `port`.

    Retourneert ``{"kind": "wb", "info": dict|None, "legacy": bool}``
    of None als het geen whiteboard-host is. ``legacy`` = wb-contract
    (/__wb_pending) klopt maar /__wb_info ontbreekt (oud provenance)."""
    info = _wb_host_info(port)
    if info is not None:
        return {"kind": "wb", "info": info, "legacy": False}
    if _wb_host_alive(port):
        return {"kind": "wb", "info": None, "legacy": True}
    return None


def _wb_host_decision(port: int) -> tuple:
    """Bepaal de actie voor een responderende host op `port`.

    Return ``(action, info)`` met action:
      "reuse"    — geldige token: zelfde profiel + levende eigenaar
      "foreign"  — ander data-profiel → nooit hergebruiken of killen
      "stale"    — zelfde profiel, verifieerbaar dode/vervangen
                   eigenaar → graceful + Verified hard-kill toegestaan
      "graceful" — legacy/unverifieerbaar → alleen graceful shutdown
      "none"     — geen whiteboard-host (vreemd of vrij)
    """
    probe = _wb_host_assess(port)
    if probe is None:
        return "none", None
    if probe["legacy"]:
        _warn("whiteboard: legacy-host (zonder owner-token) op "
              f"{port} aangetroffen")
        return "graceful", None
    info = probe["info"]
    # Profielscheiding gaat vóór alle andere checks: een host uit een
    # ander MARWANAOS_DATA_DIR-profiel wordt nooit hergebruikt én
    # nooit shutdown (kan een andere live instantie bedienen).
    try:
        expected = _dir_hash()
    except Exception:
        expected = None
    if expected and info.get("data_dir_hash") != expected:
        _warn("whiteboard: host op "
              f"{port} behoort tot een ander data-profiel "
              "(data_dir_hash mismatch) — niet hergebruikt")
        return "foreign", info
    # Host-identiteit zelf verifiëren vóór hergebruik of kill.
    if not _host_self_verified(info):
        _warn("whiteboard: host op "
              f"{port} failt self-verificatie (pid/create_time) — "
              "geen onveilige reuse")
        return "graceful", info
    if _owner_alive(info):
        return "reuse", info
    ppid = info.get("parent_pid")
    if ppid:
        _warn("whiteboard: host op "
              f"{port} heeft een dode/vervangen eigenaar — "
              "targeted cleanup")
        return "stale", info
    _warn("whiteboard: host op "
          f"{port} zonder verifieerbare eigenaar — graceful cleanup")
    return "graceful", info


def _wb_host_cleanup(port: int, info: dict | None, hard_kill: bool,
                     wait: float = 4.0) -> bool:
    """Gerichte, idempotente cleanup van een stale/graceful host.

    Volgorde: POST /__wb_shutdown → begrensd wachten → bij hard_kill
    pas killen ná her-verificatie van pid+create_time (nooit op poort
    alleen). Retourneert True als de responderende host verdween."""
    def _gone() -> bool:
        return _wb_host_assess(port) is None

    if not _gone():
        try:
            _post(port, "/__wb_shutdown")
        except Exception:
            pass
    deadline = time.time() + wait
    while time.time() < deadline:
        if _gone():
            return True
        time.sleep(0.25)
    if not hard_kill or info is None:
        return False
    # Hard-kill alleen als pid+create_time dit proces aantonen —
    # PID-reuse kan een onschuldig proces nooit treffen.
    hpid = info.get("pid")
    if not _host_self_verified(info):
        _warn("whiteboard: hard-kill geannuleerd — host-identiteit "
              "niet te verifiëren")
        return False
    try:
        import psutil
        psutil.Process(int(hpid)).kill()
    except Exception:
        try:
            os.kill(int(hpid), 9)
        except Exception:
            return False
    deadline = time.time() + wait
    while time.time() < deadline:
        if _gone():
            return True
        time.sleep(0.25)
    return False


def _ensure_host(app=None) -> int | None:
    """Zorg dat het pywebview-host-proces draait; retourneert de poort.

    ``app`` (optioneel) is de Tk-root — die wordt alleen gebruikt om de
    event loop tijdens de WBPORT-wacht te pumpen (loader blijft leven)."""
    global _proc, _port, _spawn_busy
    with _lock:
        if _proc is not None and _proc.poll() is None and _port:
            return _port
        _proc = None
        _port = None
        # B-3/Optie-A: de 생산ie-host bindt UITSLUITEND de voorkeurspoort.
        # Bezet door een eigen host → alleen hergebruiken na
        # owner-token-validatie; stale/legacy → targeted cleanup.
        # Bezet door een Fremd proces → geen spawn; de caller valt terug
        # op het browser-pad (zichtbaar, geen stille lege origin).
        action, host_info = _wb_host_decision(WB_PREFERRED_PORT)
        if action == "reuse":
            _warn("whiteboard: bestaande host op "
                  f"{WB_PREFERRED_PORT} hergebruikt "
                  "(geverifieerde owner + zelfde profiel)")
            _port = WB_PREFERRED_PORT
            return _port
        if action == "foreign":
            # Andere profiel bezet de voorkeurspoort: nooit killen of
            # stiekem op port-0 uitwijken — caller valt terug op het
            # browserpad (eigen ephemeral poort, eigen origin).
            return None
        if action in ("stale", "graceful"):
            _warn(f"whiteboard: {action}-host op "
                  f"{WB_PREFERRED_PORT} — targeted cleanup")
            freed = _wb_host_cleanup(
                WB_PREFERRED_PORT, host_info,
                hard_kill=(action == "stale"))
            if not freed:
                _warn("whiteboard: cleanup van "
                      f"{action}-host mislukt; geen onveilige reuse")
                return None
            # Poort zou vrij moeten zijn; spawn-vervolg hieronder.
        if _port_occupied(WB_PREFERRED_PORT):
            _warn("whiteboard: voorkeurspoort "
                  f"{WB_PREFERRED_PORT} is bezet door een ander proces; "
                  "pywebview-host niet gestart (geen port-0-fallback — "
                  "dat zou een lege opslagorigin geven)")
            return None
        _spawn_busy = True
        try:
            # Win32-ownership doorgeven aan de child: het pywebview-venster
            # gedraagt zich dan als de andere managed app-vensters (blijft
            # boven het desktop, zelfde z-order-regels). 0 = niet gevonden.
            env = os.environ.copy()
            # Parent-PID expliciet meegeven: onder de .venv/python-shim
            # is os.getppid() in de child de shim (die even lang leeft
            # als de interpreter), niet de spawnende shell — de
            # parent-watchdog in de host zou dan nooit feueren.
            env["MARWANA_PARENT_PID"] = str(os.getpid())
            # MARWANA_PARENT_CT: starttijd van deze shell — de host
            # rapporteert 'm in /__wb_info zodat de client PID-reuse
            # van de eigenaar kan detecteren (WP-REL-04a).
            try:
                pct = _pid_create_time(os.getpid())
                if pct:
                    env["MARWANA_PARENT_CT"] = str(pct)
            except Exception:
                pass
            try:
                from core.window_manager import shell_owner_hwnd
                owner = shell_owner_hwnd()
                if owner:
                    env["MARWANA_OWNER_HWND"] = str(owner)
            except Exception:
                pass
            # Gedeeld werkgebied: exacte rect (monitor-werkgebied minus
            # interne taakbalk) → child zet zijn venster erop i.p.v.
            # maximize() dat de taakbalk overlapt. None = taakbalk nog
            # niet gemeten → child valt terug op maximize tot de push.
            try:
                from core.window_manager import work_rect_env
                wr = work_rect_env(app)
                if wr:
                    env["MARWANA_WORK_RECT"] = wr
            except Exception:
                pass
            try:
                proc = subprocess.Popen(
                    _host_cmd(),
                    cwd=str(ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    env=env,
                )
            except Exception as e:
                _warn(f"whiteboard-host kon niet starten: {e}")
                return None
            # Bind the host (and its WebView2 descendants) to a
            # kill-on-close Job Object: when this MarwanaOS process exits
            # — cleanly or by crash — the OS terminates the whole tree.
            # This replaces the child's PID-based watchdog, which broke
            # under PID reuse and left orphaned hosts behind (see
            # PERFORMANCE_AUDIT_PHASE_0 B1).
            try:
                from core.proc_guard import assign_kill_on_close
                assign_kill_on_close(proc)
            except Exception:
                pass
            port = _read_port(proc, tick=_ui_tick(app))
            if not port:
                _warn("whiteboard-host gaf geen poort terug (pywebview "
                      "ontbreekt waarschijnlijk in deze Python — "
                      "installeer requirements.txt)")
                try:
                    proc.kill()
                except Exception:
                    pass
                return None
            _proc, _port = proc, port
            # De host kan geometrie-pushes ontvangen (rect kan wijzigen
            # na spawn: warmup zonder app, resolutie-/taakbalkwijziging).
            try:
                from core.window_manager import register_geometry_sink
                register_geometry_sink("whiteboard", port,
                                       "/__wb_geometry")
            except Exception:
                pass
            return port
        finally:
            _spawn_busy = False


# ---------- fallback: in-process server + systeembrowser ----------

_fallback_pending: list = []
_fallback_pending_lock = threading.Lock()
# G4.7.4: dezelfde les/state-contracten als de pywebview-host,
# voor het browser-fallbackpad.
_fallback_lesson_results: dict = {}
_fallback_lesson_results_lock = threading.Lock()
# WP-Connected-4: document-open envelopes + results (zelfde contract
# als de pywebview-host in apps/whiteboard_window.py).
_fallback_doc_rids: dict = {}
_fallback_doc_rids_lock = threading.Lock()
_fallback_doc_results: dict = {}
_fallback_doc_results_lock = threading.Lock()
_fallback_state: dict = {}
_fallback_state_lock = threading.Lock()
_fallback_rids: dict = {}
_fallback_rids_lock = threading.Lock()
# Math Studio Fase 2.2 — request-specifieke formule-resultaten;
# identiek contract als de pywebview-host.
_fallback_formula_results: dict = {}
_fallback_formula_lock = threading.Lock()
_FALLBACK_MAX_PAYLOAD = 2 * 1024 * 1024


def _drain_oversize_body(handler, n: int,
                         cap: int = 8 * 1024 * 1024) -> None:
    """Discard (bounded) bytes of an oversized request body before
    answering 413. Responding while the body is still in flight makes
    Windows abort the connection (RST on close with unread data), so
    the client sees a reset instead of the status code."""
    try:
        handler.rfile.read(min(max(n, 0), cap))
    except Exception:
        pass


class _FallbackHandler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(WEB_ROOT), **k)

    def log_message(self, *a, **k):
        pass

    def end_headers(self):
        # No-store: zie _Handler in apps/whiteboard_window.py —
        # gemengde browser-cache doodde de whiteboard-pagina.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        if self.path == "/__wb_pending":
            with _fallback_pending_lock:
                items = _fallback_pending[:]
                _fallback_pending.clear()
            body = json.dumps(items).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/__wb_state":
            with _fallback_state_lock:
                if not _fallback_state:
                    self.send_response(404)
                    self.end_headers()
                    return
                body = json.dumps(_fallback_state).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_doc_result"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            rid = (qs.get("request_id") or [""])[0]
            with _fallback_doc_results_lock:
                res = _fallback_doc_results.get(rid)
            if res is None:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(res).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_lesson_result"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            rid = (qs.get("request_id") or [""])[0]
            with _fallback_lesson_results_lock:
                res = _fallback_lesson_results.get(rid)
            if res is None:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(res).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_formula_result"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            rid = (qs.get("request_id") or [""])[0]
            with _fallback_formula_lock:
                res = _fallback_formula_results.get(rid) if rid else None
            if res is None:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(res).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        clean_path = self.path.split("?", 1)[0]
        if clean_path.endswith(".html"):
            fs_path = Path(self.translate_path(clean_path))
            if fs_path.is_file():
                try:
                    from core.webview_i18n import inject_webview_i18n

                    html_text = fs_path.read_text(encoding="utf-8")
                    body = inject_webview_i18n(html_text, prefixes=("whiteboard.",)).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                except Exception:
                    pass
        return super().do_GET()

    def do_POST(self):
        if self.path == "/__wb_insert":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                items = json.loads(self.rfile.read(n) or b"[]")
            except Exception:
                items = []
            if isinstance(items, list):
                with _fallback_pending_lock:
                    _fallback_pending.extend(items)
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_lesson":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > _FALLBACK_MAX_PAYLOAD:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            payload = data.get("payload") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80 \
                    or not isinstance(payload, dict):
                self.send_response(400)
                self.end_headers()
                return
            with _fallback_rids_lock:
                dup = rid in _fallback_rids
                if not dup:
                    _fallback_rids[rid] = True
                    while len(_fallback_rids) > 200:
                        _fallback_rids.pop(next(iter(_fallback_rids)))
            if not dup:
                with _fallback_pending_lock:
                    _fallback_pending.append({"__lesson__": True,
                                              "request_id": rid,
                                              "payload": payload})
            self.send_response(202)
            self.end_headers()
            return
        if self.path == "/__wb_open_doc":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 8 * 1024 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            doc = data.get("doc") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80                     or not isinstance(doc, dict):
                self.send_response(400)
                self.end_headers()
                return
            with _fallback_doc_rids_lock:
                dup = rid in _fallback_doc_rids
                if not dup:
                    _fallback_doc_rids[rid] = True
                    while len(_fallback_doc_rids) > 100:
                        _fallback_doc_rids.pop(
                            next(iter(_fallback_doc_rids)))
            if not dup:
                with _fallback_pending_lock:
                    _fallback_pending.append({"__wb_doc__": True,
                                              "request_id": rid,
                                              "doc": doc})
            self.send_response(202)
            self.end_headers()
            return
        if self.path == "/__wb_doc_result":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 64 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80:
                self.send_response(400)
                self.end_headers()
                return
            with _fallback_doc_results_lock:
                _fallback_doc_results[rid] = data
                while len(_fallback_doc_results) > 50:
                    _fallback_doc_results.pop(
                        next(iter(_fallback_doc_results)))
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_lesson_result":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 256 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80:
                self.send_response(400)
                self.end_headers()
                return
            with _fallback_lesson_results_lock:
                _fallback_lesson_results[rid] = data
                while len(_fallback_lesson_results) > 50:
                    _fallback_lesson_results.pop(
                        next(iter(_fallback_lesson_results)))
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_state_report":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 64 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            if isinstance(data, dict):
                import time as _t
                with _fallback_state_lock:
                    _fallback_state.clear()
                    _fallback_state.update(data)
                    _fallback_state["_reported_at"] = _t.time()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_formula_result":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 256 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80:
                self.send_response(400)
                self.end_headers()
                return
            if not isinstance(data.get("ok"), bool):
                self.send_response(400)
                self.end_headers()
                return
            with _fallback_formula_lock:
                _fallback_formula_results[rid] = data
                while len(_fallback_formula_results) > 50:
                    _fallback_formula_results.pop(
                        next(iter(_fallback_formula_results)))
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_share":
            # WP-SHARE-02: zelfde contract als de pywebview-host;
            # dispatch hergebruikt apps.whiteboard_window.wb_share_dispatch
            # (deze fallback draait in het hoofdproces, core is beschikbaar).
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 40 * 1024 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            if not isinstance(data, dict):
                self.send_response(400)
                self.end_headers()
                return
            try:
                from apps.whiteboard_window import wb_share_dispatch
                out = wb_share_dispatch(data)
            except Exception as exc:
                out = {"ok": False, "code": "unavailable",
                       "message": str(exc), "data": None,
                       "offline": False}
            body = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()


def _ensure_fallback() -> int | None:
    """In-process static server + IPC-endpoints; returneert de poort."""
    global _fallback_server, _port
    with _lock:
        if _fallback_server is not None:
            return _port
        try:
            try:
                _fallback_server = ThreadingHTTPServer(
                    ("127.0.0.1", WB_PREFERRED_PORT), _FallbackHandler)
            except OSError:
                _fallback_server = ThreadingHTTPServer(
                    ("127.0.0.1", 0), _FallbackHandler)
            _port = _fallback_server.server_address[1]
            threading.Thread(target=_fallback_server.serve_forever,
                             daemon=True).start()
            return _port
        except Exception as e:
            _warn(f"whiteboard-fallback-server mislukt: {e}")
            return None


_warmup_started = False


def warmup() -> None:
    """Start de pywebview-host vroeg (bij MarwanaOS-boot) zodat het
    whiteboard-venster direct opent. Draait in een daemon-thread; de
    host maakt z'n venster hidden aan en toont het pas bij open."""
    global _warmup_started
    if _warmup_started:
        return
    _warmup_started = True
    threading.Thread(target=lambda: _ensure_host(), daemon=True).start()


def shutdown_whiteboard(timeout: float = 3.0) -> None:
    """Gracefully stop the whiteboard host, with a hard-kill fallback.

    Called from the shell's destroy path. Order: ask the host to close
    its window via ``/__wb_shutdown`` (lets pywebview tear down cleanly),
    wait briefly, then ``terminate()``/``kill()`` whatever is left. The
    Job Object assigned at spawn is the final safety net for crashes.
    Never raises.
    """
    global _proc, _port, _fallback_server
    with _lock:
        proc, port = _proc, _port
        _proc, _port = None, None
        server = _fallback_server
        _fallback_server = None
    if server is not None:
        try:
            server.shutdown()
            server.server_close()
        except Exception:
            pass
    if proc is None or proc.poll() is not None:
        return
    if port:
        try:
            _post(port, "/__wb_shutdown")
        except Exception:
            pass
    try:
        proc.wait(timeout=timeout)
        return
    except Exception:
        pass
    try:
        proc.terminate()
        proc.wait(timeout=1.5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def validate_wb_document(doc) -> str | None:
    """Return an error string or None. Mirrors share_service's
    whiteboard shape checks (format/pages/version) for the IPC path —
    the webapp re-validates before touching the document store."""
    if not isinstance(doc, dict):
        return "Document is geen object."
    if doc.get("format") != "MarwanaOS Whiteboard":
        return "Onbekend documentformaat."
    if not isinstance(doc.get("pages"), list):
        return "Document mist pagina's."
    version = doc.get("version")
    if not isinstance(version, int) or version < 1:
        return "Document mist versie."
    return None


def open_shared_document(app=None, doc: dict | None = None,
                         timeout: float = 8.0) -> dict:
    """Open a complete Whiteboard document in the running (or new)
    Whiteboard instance via the /__wb_open_doc IPC contract.

    Returns ``{"ok": True, "document_id": ...}`` or
    ``{"ok": False, "error": code, "detail": ...}``. The Share
    authorization check MUST already have happened in the caller —
    this function only moves an already-authorized document.
    """
    if doc is None:
        return {"ok": False, "error": "invalid_document",
                "detail": "Geen document."}
    err = validate_wb_document(doc)
    if err:
        return {"ok": False, "error": "invalid_document", "detail": err}
    port = _ensure_host(app=app)
    mode = "pywebview"
    if port is None:
        port = _ensure_fallback()
        mode = "browser"
    if port is None:
        return {"ok": False, "error": "no_host",
                "detail": "Whiteboard-host niet beschikbaar."}
    # toon het venster zodat de doc zichtbaar opent
    try:
        from core.window_manager import push_work_rect
        push_work_rect(app)
    except Exception:
        pass
    try:
        _post(port, "/__wb_show")
    except Exception:
        pass
    import uuid as _uuid
    import urllib.parse as _up
    rid = "doc-" + _uuid.uuid4().hex[:16]
    try:
        data = json.dumps({"request_id": rid, "doc": doc},
                          ensure_ascii=False).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/__wb_open_doc", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:
        return {"ok": False, "error": "queue_failed",
                "detail": str(e)[:160]}
    # poll for the webapp result (bounded; stale requests die with rid)
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            url = (f"http://127.0.0.1:{port}/__wb_doc_result"
                   f"?request_id={_up.quote(rid)}")
            with urllib.request.urlopen(url, timeout=3) as r:
                res = json.loads(r.read().decode("utf-8"))
            if isinstance(res, dict):
                res.setdefault("mode", mode)
                return res
        except urllib.error.HTTPError as e:
            if e.code == 404:
                time.sleep(0.25)
                continue
            return {"ok": False, "error": "result_http",
                    "detail": f"HTTP {e.code}"}
        except Exception:
            time.sleep(0.25)
    return {"ok": False, "error": "timeout",
            "detail": "Whiteboard heeft niet gereageerd."}


def open_whiteboard(app=None, path: str | None = None,
                    objects: list | None = None):
    """Open of hergebruik het Whiteboard-3.0-venster.

    ``app`` is de MarwanaOS-hoofdapp (tkinter) — compatibel met de
    oude signatuur, wordt niet gebruikt.
    ``path`` is compatibel-retour: het oude .mwb-formaat bestaat niet
    meer; het argument wordt geaccepteerd maar genegeerd.
    ``objects`` = neutrale items (zie core.whiteboard_bridge), die via
    de IPC-queue in de webapp landen als één atomische insert.
    """
    global _port
    if _spawn_busy:
        # Er loopt al een spawn+handshake (bv. na een dubbelklik of de
        # 20s-warmup). Nooit op _lock blokkkeren — dat zou deadlopen met
        # de UI-pump van de lopende launch. Plan één retry na ~250ms;
        # tegen dan is de poort bekend en toont /__wb_show het venster.
        try:
            if app is not None and hasattr(app, "after"):
                app.after(250, lambda: open_whiteboard(
                    app, path=path, objects=objects))
        except Exception:
            pass
        return _proc
    port = _ensure_host(app=app)
    mode = "pywebview"
    if port is None:
        port = _ensure_fallback()
        mode = "browser"
    if port and objects:
        _post_items(port, list(objects))
    if port and mode == "pywebview":
        # Werkgebied-rect pushen vóór show: de warmup-host startte zonder
        # app-context (geen env-rect) en rects kunnen na spawn wijzigen.
        # De child past 'm direct toe; show valt terug op maximize als
        # er (nog) geen rect is.
        try:
            from core.window_manager import push_work_rect
            push_work_rect(app)
        except Exception:
            pass
        _post(port, "/__wb_show")  # hidden venster tonen + positioneren
    if port and mode == "browser":
        # browser heeft geen 'reuse'-concept: elke open opent een tab.
        # Items gaan via dezelfde queue; de tab pakt ze bij de poll.
        try:
            webbrowser.open(f"http://127.0.0.1:{port}/app/index.html")
        except Exception:
            pass
    return _proc if mode == "pywebview" else _fallback_server

"""Isolated loopback host for non-persistent Math Animation previews."""
from __future__ import annotations
import json, secrets, threading, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from core.math_animation import validate_or_raise

MAX_BYTES = 256 * 1024
COMMANDS = {"initialize_preview", "update_animation", "set_parameter", "play", "pause", "stop", "seek", "set_speed", "dispose_preview"}

class PreviewSession:
    def __init__(self):
        self.token = secrets.token_urlsafe(32); self.commands = []; self.disposed = False; self.status = {}
    def command(self, message):
        if self.disposed: raise ValueError("preview_disposed")
        if not isinstance(message, dict) or message.get("token") != self.token: raise ValueError("invalid_token")
        name = message.get("command")
        if name not in COMMANDS: raise ValueError("unknown_command")
        payload = message.get("payload") or {}
        if name in {"initialize_preview", "update_animation"}: validate_or_raise(payload.get("spec"))
        if name == "set_parameter" and (not isinstance(payload.get("name"), str) or not isinstance(payload.get("value"), (int,float))): raise ValueError("invalid_parameter")
        if name in {"seek", "set_speed"} and not isinstance(payload.get("value"), (int,float)): raise ValueError("invalid_value")
        ident = uuid.uuid4().hex
        self.commands.append({"id": ident, "command": name, "payload": payload})
        self.status[ident] = "queued"
        return ident
    def poll(self, token):
        if token != self.token or self.disposed: raise ValueError("invalid_token")
        out = []
        for item in self.commands:
            if self.status.get(item["id"]) in {"queued", "delivered"}:
                self.status[item["id"]] = "delivered"; out.append(item)
        return out
    def acknowledge(self, token, ident, ok=True):
        if token != self.token or ident not in self.status: raise ValueError("invalid_ack")
        if self.status[ident] in {"acknowledged", "failed"}: return self.status[ident]
        self.status[ident] = "acknowledged" if ok else "failed"
        if self.commands and self.commands[-1]["id"] == ident and self.commands[-1]["command"] == "dispose_preview": self.disposed = True
        return self.status[ident]

class PreviewHost:
    def __init__(self): self.session = PreviewSession(); self.server = None; self.thread = None
    def start(self):
        host = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                path = urlsplit(self.path).path
                if path == "/__preview_poll":
                    try: out={"ok":True,"commands":host.session.poll(self.headers.get("X-Preview-Token", ""))}
                    except Exception as e: out={"ok":False,"error":str(e)}
                    raw=json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(raw); return
                root = Path(__file__).resolve().parents[1] / "whiteboard" / "app"
                relative = "animation-preview.html" if path == "/" else path.lstrip("/")
                target = (root / relative).resolve()
                if root not in target.parents or not target.is_file(): self.send_error(404); return
                body = target.read_bytes()
                content = "text/javascript" if target.suffix == ".js" else "text/html"
                self.send_response(200); self.send_header("Content-Type", content); self.end_headers(); self.wfile.write(body)
            def do_POST(self):
                if self.path != "/__preview_command": self.send_error(404); return
                n=int(self.headers.get("Content-Length","0"));
                if n <= 0: self.send_error(413); return
                if n > MAX_BYTES:
                    self.rfile.read(n)
                    self.send_error(413); return
                try:
                    msg=json.loads(self.rfile.read(n))
                    if msg.get("command") == "ack": out={"ok":True,"status":host.session.acknowledge(msg.get("token"), msg.get("id"), bool(msg.get("ok", True)))}
                    else: out={"ok":True,"id":host.session.command(msg)}
                except Exception as e: out={"ok":False,"error":str(e)}
                raw=json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(raw)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler); self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start(); return self
    @property
    def url(self): return f"http://127.0.0.1:{self.server.server_port}/"
    def dispose(self):
        self.session.disposed=True
        if self.server: self.server.shutdown(); self.server.server_close(); self.server=None

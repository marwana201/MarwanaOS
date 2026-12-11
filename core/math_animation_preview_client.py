"""Client and launcher for the isolated, non-persistent animation preview."""
from __future__ import annotations
import json
import webbrowser
from dataclasses import dataclass
from urllib.request import Request, urlopen
from apps.math_animation_preview import PreviewHost
from core.math_animation import validate_or_raise

@dataclass
class MathAnimationPreviewClient:
    host: PreviewHost | None = None

    def start_preview(self, open_window: bool = True) -> str:
        if self.host is None or self.host.server is None: self.host = PreviewHost().start()
        url = self.host.url + "?token=" + self.host.session.token
        if open_window: webbrowser.open(url)
        return url
    def _send(self, command: str, payload: dict | None = None) -> str:
        if self.host is None or self.host.server is None: raise RuntimeError("preview_not_started")
        message = {"token": self.host.session.token, "command": command, "payload": payload or {}}
        req = Request(self.host.url + "__preview_command", data=json.dumps(message).encode(), headers={"Content-Type":"application/json"}, method="POST")
        result = json.loads(urlopen(req, timeout=3).read())
        if not result.get("ok"): raise RuntimeError(result.get("error", "preview_command_failed"))
        return result["id"]
    def initialize_animation(self, spec: dict) -> str: return self._send("initialize_preview", {"spec": validate_or_raise(spec)})
    def update_animation(self, spec: dict) -> str: return self._send("update_animation", {"spec": validate_or_raise(spec)})
    def set_parameter(self, name: str, value: float) -> str: return self._send("set_parameter", {"name":name,"value":value})
    def play(self) -> str: return self._send("play")
    def pause(self) -> str: return self._send("pause")
    def stop(self) -> str: return self._send("stop")
    def seek(self, time_ms: float) -> str: return self._send("seek", {"value":time_ms})
    def set_speed(self, speed: float) -> str: return self._send("set_speed", {"value":speed})
    def get_status(self) -> dict: return {"started": bool(self.host and self.host.server), "disposed": bool(self.host and self.host.session.disposed)}
    def dispose(self) -> None:
        if self.host: self.host.dispose(); self.host = None

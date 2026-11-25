"""Local Ollama runtime lifecycle; it never downloads or deletes models."""
from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import threading
import time

from core.ai_lab import ollama_status
from core.config import load_config


class AIRuntimeManager:
    def __init__(self):
        self.process = None
        self.started_by_marwana = False
        self.last_error = ""
        self._lock = threading.Lock()

    def status(self):
        available, models, message = ollama_status()
        return {"ready": available, "models": models, "message": message,
                "started_by_marwana": self.started_by_marwana, "last_error": self.last_error}

    def find_executable(self):
        configured = load_config().get("ai", {}).get("ollama_path", "")
        candidates = [configured, shutil.which("ollama"),
                      Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
                      Path(os.environ.get("PROGRAMFILES", "")) / "Ollama" / "ollama.exe"]
        for candidate in candidates:
            if candidate and Path(candidate).is_file():
                return str(candidate)
        return None

    def ensure_running(self, timeout=12):
        """Start one hidden local server only when its API is absent."""
        with self._lock:
            if self.status()["ready"]:
                return True
            if self.process and self.process.poll() is None:
                return self._wait_ready(timeout)
            executable = self.find_executable()
            if not executable:
                self.last_error = "Ollama is niet geïnstalleerd of het pad is ongeldig."
                return False
            try:
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                self.process = subprocess.Popen([executable, "serve"], stdin=subprocess.DEVNULL,
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                creationflags=flags)
                self.started_by_marwana = True
            except OSError as error:
                self.last_error = f"Ollama kon niet starten: {error}"
                return False
        return self._wait_ready(timeout)

    def _wait_ready(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.status()["ready"]:
                self.last_error = ""
                return True
            time.sleep(0.25)
        self.last_error = "Ollama startte niet tijdig of de API is niet bereikbaar."
        return False

    def ensure_running_background(self, callback=None, force=False):
        if not force and not load_config().get("ai", {}).get("auto_start_runtime", True):
            return
        def work():
            ready = self.ensure_running()
            if ready:
                self._preload_model()
            if callback:
                callback(ready, self.status())
        threading.Thread(target=work, daemon=True, name="marwana-ai-runtime").start()

    def _preload_model(self):
        """Warm the configured model into Ollama memory when preload_model is on."""
        try:
            settings = load_config().get("ai", {})
            if not settings.get("preload_model", False):
                return
            from core.ai_lab import MODEL_MODES
            mode_name = settings.get("last_mode", "Balanced+ Mode")
            model = MODEL_MODES.get(mode_name, {}).get("model")
            if not model:
                return
            import json
            import urllib.request
            payload = json.dumps({
                "model": model,
                "keep_alive": settings.get("keep_alive", "5m"),
                "prompt": "",
            }).encode("utf-8")
            request = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(request, timeout=60).read()
        except Exception:
            pass


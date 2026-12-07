"""S3 probe — observe Chat status label while backend is down."""
from __future__ import annotations

import shutil
import sys
import threading
import time
from pathlib import Path

_WORK = Path(__file__).resolve().parent / "artifacts" / "work"
_DATA = _WORK / "gui_data"
_WORK.mkdir(parents=True, exist_ok=True)
_DATA.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.connected_e2e import harness as H  # noqa: E402
import os
os.environ["MARWANA_CONNECTED_BASE_URL"] = H.BASE_URL
os.environ["MARWANAOS_DATA_DIR"] = str(_DATA)

import customtkinter as ctk  # noqa: E402
from core.app_registry import AppRegistry  # noqa: E402
from core.i18n import tr  # noqa: E402
import run_s2 as S  # noqa: E402

for p in _WORK.iterdir():
    if p.is_dir():
        shutil.rmtree(p, ignore_errors=True)
    else:
        p.unlink(missing_ok=True)
_DATA.mkdir(parents=True, exist_ok=True)

S.BACKEND = H.Backend(_WORK)
S.BACKEND.start()
H.patch_dialogs()
S.ROOT = ctk.CTk()
S.ROOT.title("S3 J probe")
S.ROOT.withdraw()
S.ROOT.registry = AppRegistry(S.ROOT)
S.GUI = H.Gui(S.ROOT)

STATUS_KEYS = ["chat.status.online", "chat.status.connecting",
               "chat.status.reconnecting", "chat.status.offline",
               "chat.status.signed_out"]


def status_texts(win):
    def _do():
        out = []
        for w in H.all_widgets(win):
            try:
                if isinstance(w, ctk.CTkLabel):
                    t = w.cget("text")
                    if t:
                        out.append(t[:40])
            except Exception:
                pass
        return out
    return S.M(_do)


def driver():
    try:
        S.ensure_login("s2a@example.com", "s2usera")
        S.BACKEND.stop()
        H.pump(0.5)
        chat = S.open_win("chat")
        from core.connected.chat import chat_service
        t0 = time.time()
        orig_status = []
        def spy(s):
            print(f"{time.time() - t0:5.1f}s svc={s}", flush=True)
            orig_status.append(s)
        spy_tok = chat_service.subscribe(on_status=spy)
        for i in range(24):
            H.pump(0.5)
            print(f"t={i * 0.5 + 0.5:4.1f}s status={status_texts(chat)}",
                  flush=True)
        import faulthandler
        th = chat_service._stream_thread
        print("stream thread alive:", th.is_alive() if th else None,
              flush=True)
        faulthandler.dump_traceback()
        S.M(lambda: chat.destroy())
        chat_service.unsubscribe(spy_tok)
    except Exception:
        import traceback
        traceback.print_exc()
    finally:
        try:
            S.M(lambda: S.ROOT.destroy())
        except Exception:
            pass


d = threading.Thread(target=driver, daemon=True)
d.start()
S.ROOT.mainloop()
S.BACKEND.stop()
d.join(timeout=5)

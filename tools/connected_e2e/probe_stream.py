"""S3 probe — timestamp every chat_service status transition."""
from __future__ import annotations

import shutil
import sys
import threading
import time
from pathlib import Path

_WORK = Path(__file__).resolve().parent / "artifacts" / "work"
_DATA = _WORK / "gui_data"
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.connected_e2e import harness as H  # noqa: E402
import os
os.environ["MARWANA_CONNECTED_BASE_URL"] = H.BASE_URL
os.environ["MARWANAOS_DATA_DIR"] = str(_DATA)

for p in _WORK.iterdir():
    if p.is_dir():
        shutil.rmtree(p, ignore_errors=True)
    else:
        p.unlink(missing_ok=True)
_DATA.mkdir(parents=True, exist_ok=True)

S_BACKEND = H.Backend(_WORK)
S_BACKEND.start()

import run_s2 as S  # noqa: E402

# login via API then inject into session manager like the app would
body = S.login_via_api("s2a@example.com", "s2usera") \
    if False else None

# register+login fresh account
acct = S.register_via_api("probej@example.com", "probej", "S2TestPassword1!")
print("login ok:", bool(acct.get("access_token")))

from core.connected.session import session_manager  # noqa: E402
from core.connected.chat import chat_service  # noqa: E402

session_manager.set_tokens(
    acct["access_token"], acct["refresh_token"],
    acct.get("expires_in", 900), user=acct.get("user") or {})

t0 = time.time()
spy_tok = chat_service.subscribe(
    on_status=lambda s: print(
        f"{time.time() - t0:6.2f}s status={s}", flush=True),
    on_event=lambda e: print(
        f"{time.time() - t0:6.2f}s evt={e.get('type')}", flush=True))

S_BACKEND.stop()
print(f"{time.time() - t0:6.2f}s backend stopped", flush=True)

chat_service.start_stream()  # subscribe() already started it; idempotent
res = chat_service.conversations()
print(f"{time.time() - t0:6.2f}s conversations ok={res.ok} "
      f"code={res.code} offline={res.offline} msg={res.message[:60]!r}",
      flush=True)

time.sleep(15)
chat_service.unsubscribe(spy_tok)
S_BACKEND.stop()

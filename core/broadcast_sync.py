"""Remote broadcast sync for MarwanaOS.

Shares the local broadcast store with every MarwanaOS installation through
the public ``broadcasts.json`` file on the official GitHub repository — the
same channel already used for update manifests.

- Owner side: ``push_local_broadcasts()`` commits & pushes the local store.
- Client side: ``pull_remote_broadcasts()`` fetches the file and merges any
  unseen broadcasts into the local store; ``sync_cycle()`` then lets
  BroadcastService turn them into notifications.

All network/git work happens off the UI thread.
"""

from __future__ import annotations

import json
import subprocess
import threading
import urllib.request
from pathlib import Path
from typing import Any

from core import broadcast_keys
from core.broadcast_service import BROADCAST_STORE, broadcast_service
from core.logger import get_logger
from core.storage import atomic_write, read_json

logger = get_logger("BroadcastSync")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REMOTE_URL = (
    "https://raw.githubusercontent.com/"
    "marwana20/MarwanaOS/main/broadcasts.json"
)
REMOTE_FILE = PROJECT_ROOT / "broadcasts.json"
REMOTE_PUBKEY_FILE = PROJECT_ROOT / "broadcast_signing_key.pub"
HTTP_TIMEOUT = 6

_lock = threading.Lock()


def _read_store() -> list[dict[str, Any]]:
    data = read_json(BROADCAST_STORE, default=[])
    return data if isinstance(data, list) else []


def _write_store(items: list[dict[str, Any]]) -> None:
    atomic_write(BROADCAST_STORE, json.dumps(items[:100], indent=2))


def pull_remote_broadcasts() -> tuple[int, str]:
    """Fetch the remote broadcast feed and merge unseen entries locally.

    Returns ``(added_count, status_message)``. Never raises.
    """
    try:
        request = urllib.request.Request(
            REMOTE_URL,
            headers={"User-Agent": "MarwanaOS-BroadcastSync", "Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return 0, "No remote broadcast feed yet."
        return 0, f"Remote feed unavailable (HTTP {err.code})."
    except Exception as err:
        return 0, f"Remote feed unreachable: {err}"

    if not isinstance(payload, list):
        return 0, "Remote feed has an unexpected format."

    from core.data_lock import data_lock
    with _lock, data_lock():
        local = _read_store()
        known = {item.get("id") for item in local if isinstance(item, dict)}
        added = 0
        for item in payload:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id")
            if not item_id or item_id in known:
                continue
            local.insert(0, item)
            known.add(item_id)
            added += 1
        if added:
            _write_store(local)

    logger.info("Pulled %d new remote broadcast(s).", added)
    return added, f"{added} new broadcast(s) received."


def sync_cycle() -> int:
    """Pull remote broadcasts, then surface them as notifications.

    Returns the number of broadcasts applied. Safe to call from any thread;
    notification dispatch is marshalled by NotificationService callers.
    """
    added, _ = pull_remote_broadcasts()
    if added:
        broadcast_service.fetch_and_apply_new_broadcasts()
    return added


def _commit_message(items: list[dict[str, Any]], action: str) -> str:
    """Build the feed commit message. ``action`` is whitelisted so callers
    cannot inject arbitrary text into git history."""
    verb = "retract" if action == "retract" else "publish"
    latest = items[0] if items else {}
    title = str(latest.get("title", "broadcast"))[:60]
    return f"chore(broadcast): {verb} '{title}'"


def push_local_broadcasts(action: str = "publish") -> tuple[bool, str]:
    """Commit the local broadcast store to the repo and push to origin.

    Only touches ``broadcasts.json`` — never sweeps unrelated working-tree
    changes into the commit. ``action`` ("publish" or "retract") only
    affects the commit message wording. Returns ``(ok, message)``.
    """
    items = _read_store()
    if not items:
        return False, "Nothing to publish."

    try:
        atomic_write(REMOTE_FILE, json.dumps(items[:100], indent=2))
    except Exception as err:
        return False, f"Could not write feed file: {err}"

    # Publish the signing public key next to the feed so humans (and future
    # clients) can verify broadcasts out-of-band. Format: "<key_id> <b64>".
    pubkey_written = False
    try:
        status = broadcast_keys.owner_key_status()
        if status.get("available"):
            atomic_write(
                REMOTE_PUBKEY_FILE,
                f"{status['key_id']} {status['pubkey_b64']}\n",
            )
            pubkey_written = True
    except Exception as err:
        logger.warning("Could not write broadcast pubkey file: %s", err)

    def git(*args: str) -> tuple[bool, str]:
        try:
            result = subprocess.run(
                ["git", "-C", str(PROJECT_ROOT), *args],
                capture_output=True, text=True, timeout=60,
            )
            return result.returncode == 0, (result.stderr or result.stdout or "").strip()
        except Exception as err:
            return False, str(err)

    add_paths = ["broadcasts.json"] + (["broadcast_signing_key.pub"] if pubkey_written else [])
    ok, out = git("add", *add_paths)
    if not ok:
        return False, f"git add failed: {out}"

    # Only commit when the feed actually changed.
    ok, out = git("diff", "--cached", "--quiet", "--", "broadcasts.json")
    if ok:  # no staged changes
        return True, "Feed unchanged — already up to date."

    ok, out = git("commit", "-m", _commit_message(items, action))
    if not ok:
        return False, f"git commit failed: {out}"

    ok, branch_out = git("rev-parse", "--abbrev-ref", "HEAD")
    branch = branch_out.strip() if ok and branch_out.strip() else "main"
    ok, out = git("push", "origin", branch)
    if not ok:
        return False, f"git push failed: {out}"

    logger.info("Pushed %d broadcast(s) to remote feed.", len(items))
    return True, f"Broadcast pushed to all MarwanaOS installs ({len(items)} in feed)."

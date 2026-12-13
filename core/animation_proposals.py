"""ANIMATION_02 — durable opslag voor animatievoorstellen.

``_AnimFlow`` is by design in-memory; na een herstart of
sessiehervatting is "ja"/"preview"/"zet in een nieuwe les" op een
openstaande animatie-preview niet meer mogelijk. Deze kleine
JSON-store (``AI_LAB_DIR/animation_proposals.json``) bewaart het
 AnimatieBuild per sessie zodat de flow na herstel gewoon verder
kan — zelfde TTL (30 min) en dezelfde eerlijke expiratie.

Grenzen:

* Geen document-opslag — het document bestaat pas als de gebruiker
  bevestigt (Math Studio) of de les plaatsvindet (whiteboard).
  De store bevat hooguit spec + document-dict, geen data.
* Geen dubbele documente: recover happen alleen bij een
  ``preview``-status flow; een ``placed``/``opened``-flow wordt
  direct verwijderd.
* Opruiming: ``sweep_expired`` verwijdert verlopen entries;
  successful confirm/cancel verwijdert direct.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from core.ai_lab import AI_LAB_DIR

PROPOSALS_FILE = AI_LAB_DIR / "animation_proposals.json"
TTL_S = 1800.0
_lock = threading.Lock()


def _read() -> dict:
    try:
        data = json.loads(PROPOSALS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write(data: dict) -> None:
    AI_LAB_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PROPOSALS_FILE.with_name(
        PROPOSALS_FILE.stem + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False),
                   encoding="utf-8")
    import os
    for attempt in range(6):
        try:
            os.replace(tmp, PROPOSALS_FILE)
            break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.025 * (attempt + 1))


def save(session_id: str, payload: dict) -> None:
    """Bewaart {"build": build_to_dict, "request_text", "created"}."""
    if not session_id:
        return
    with _lock:
        data = _read()
        data[session_id] = dict(payload)
        _write(data)


def get(session_id: str) -> dict | None:
    with _lock:
        return _read().get(session_id)


def delete(session_id: str) -> None:
    with _lock:
        data = _read()
        if session_id in data:
            data.pop(session_id, None)
            _write(data)


def is_expired(entry: dict, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    created = float((entry or {}).get("created") or 0)
    return created <= 0 or (now - created) > TTL_S


def sweep_expired() -> int:
    """Verwijder verlopen proposals; retourneert aantal."""
    with _lock:
        data = _read()
        keep = {k: v for k, v in data.items()
                if not is_expired(v)}
        removed = len(data) - len(keep)
        if removed:
            _write(keep)
        return removed


__all__ = ["PROPOSALS_FILE", "TTL_S", "save", "get", "delete",
           "is_expired", "sweep_expired"]

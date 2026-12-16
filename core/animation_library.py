"""ANIMATION_24D — standalone animatiebibliotheek.

Durable JSON-store voor.MarwanaMathAnimation-specs die de docent
zelfstandig opslaat — los van lessen en van whiteboard-documenten.

Model:

* ``animation_library.json`` in ``AI_LAB_DIR`` — één record per
  opgeslagen animatie: ``{id, name, topic, spec, created, version}``.
* De spec is de volledige gevalideerde declaratieve spec
  (``MarwanaMathAnimation``) — inclusief parameters, scenes,
  timeline, presentatiemomenten en interacties. Geen screenshot,
  geen video.
* Ingevoegde whiteboard-objecten zijn **snapshots**: bij invoeging
  wordt de spec gedupliceerd in ``props.spec`` van het object.
  Hernoemen of verwijderen van de bibliotheekbron raakt
  bestaande objecten niet; een object aanpassen raakt de bron niet.
  Dat is bewust: de docs classical predictable snapshot-semantiek
  i.p.v. een live link die bij hernoemen/verwijderen kan breken.

Grenzen:

* Geen TTL — dit is een bibliotheek, geen sessievoorstel
  (dat is ``animation_proposals``).
* Alle writes gaan via ``validate_or_raise`` — ongeldig spec wordt
  geweigerd, nooit stil opgeslagen.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from uuid import uuid4

from core.ai_lab import AI_LAB_DIR

LIBRARY_FILE = AI_LAB_DIR / "animation_library.json"
_lock = threading.Lock()


def _read() -> dict:
    try:
        data = json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError) as exc:
        # STABLE-01: damaged bibliotheekbestand wordt eenmalig
        # bewaard als .corrupt-<ts> zodat data niet stil verloren
        # gaat bij de eerstvolgende write. Lezen degradeert naar
        # een lege bibliotheek — writes blijven atomair.
        try:
            if LIBRARY_FILE.exists():
                bak = LIBRARY_FILE.with_name(
                    LIBRARY_FILE.stem + f".corrupt-{int(time.time())}"
                    + LIBRARY_FILE.suffix)
                LIBRARY_FILE.replace(bak)
        except OSError:
            pass
        return {}


def _write(data: dict) -> None:
    AI_LAB_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LIBRARY_FILE.with_name(LIBRARY_FILE.stem + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    import os
    for attempt in range(6):
        try:
            os.replace(tmp, LIBRARY_FILE)
            break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.025 * (attempt + 1))


def _entry_public(e: dict, *, with_spec: bool = False) -> dict:
    out = {"id": e.get("id"), "name": e.get("name"),
           "topic": e.get("topic"), "created": e.get("created"),
           "version": e.get("version")}
    if with_spec:
        out["spec"] = e.get("spec")
    return out


def list_entries() -> list[dict]:
    """Alle bibliotheekitems (metadata, geen spec) — nieuwste eerst."""
    with _lock:
        data = _read()
    items = [_entry_public(e) for e in data.values()
             if isinstance(e, dict) and e.get("spec")]
    items.sort(key=lambda e: e.get("created") or 0, reverse=True)
    return items


def get(entry_id: str) -> dict | None:
    """Volledige entry inclusief spec, of ``None``."""
    with _lock:
        e = _read().get(entry_id)
    if not isinstance(e, dict) or not e.get("spec"):
        return None
    return _entry_public(e, with_spec=True)


def save(spec: dict, *, name: str = "", topic: str = "",
         entry_id: str | None = None) -> dict:
    """Valideer en sla een animatiespec op. Retourneert de entry
    (metadata). Bij ``entry_id`` wordt een bestaande entry
    overschreven (heropslaan na edit)."""
    from core.math_animation import validate_or_raise
    clean = validate_or_raise(spec)
    name = (name or "").strip()[:120] or "Animatie"
    topic = (topic or "").strip()[:80]
    with _lock:
        data = _read()
        eid = entry_id or ("animlib_" + uuid4().hex[:12])
        existing = data.get(eid) or {}
        data[eid] = {
            "id": eid,
            "name": name,
            "topic": topic or existing.get("topic", ""),
            "spec": clean,
            "created": existing.get("created") or time.time(),
            "updated": time.time(),
            "version": "1.0",
        }
        _write(data)
    return _entry_public(data[eid])


def rename(entry_id: str, name: str) -> dict | None:
    name = (name or "").strip()[:120]
    if not name:
        return None
    with _lock:
        data = _read()
        e = data.get(entry_id)
        if not isinstance(e, dict):
            return None
        e["name"] = name
        e["updated"] = time.time()
        _write(data)
        return _entry_public(e)


def delete(entry_id: str) -> bool:
    with _lock:
        data = _read()
        if entry_id not in data:
            return False
        data.pop(entry_id)
        _write(data)
        return True


__all__ = ["LIBRARY_FILE", "list_entries", "get", "save",
           "rename", "delete"]

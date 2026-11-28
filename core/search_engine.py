"""Universal search across MarwanaOS apps and local teaching content."""
from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable

from core.data_store import read_json

# Providers hit disk on every call; search runs per keystroke, so raw
# candidates are cached briefly. Scoring still happens fresh each query.
_CACHE_TTL = 2.0
_provider_cache: dict[str, tuple[float, Any]] = {}


def _cached(key: str, loader: Callable[[], Any]) -> Any:
    now = time.monotonic()
    entry = _provider_cache.get(key)
    if entry is not None and now - entry[0] < _CACHE_TTL:
        return entry[1]
    value = loader()
    _provider_cache[key] = (now, value)
    return value


@dataclass(frozen=True)
class SearchResult:
    kind: str
    title: str
    subtitle: str
    icon: str
    category: str
    payload: dict[str, Any]
    score: int = 0


_KIND_ORDER = {
    "note": 0,
    "lesson": 1,
    "math_document": 2,
    "whiteboard": 3,
    "material": 4,
    "question": 4,
    "event": 5,
    "app": 6,
}


def _score(query: str, *fields: Any) -> int:
    q = query.casefold().strip()
    if not q:
        return 1
    haystack = " ".join(str(field) for field in fields if field).casefold()
    if not haystack:
        return 0
    if q in haystack:
        return 100
    terms = [term for term in q.split() if term]
    if terms and all(term in haystack for term in terms):
        return 80
    if any(term in haystack for term in terms):
        return 40
    return 0


def _json_list(name: str) -> list[dict[str, Any]]:
    data = _cached(f"json:{name}", lambda: read_json(name, []))
    return data if isinstance(data, list) else []


def _app_results(query: str, registry: Any, limit: int) -> list[SearchResult]:
    if registry is None:
        return []
    results = []
    for app in getattr(registry, "apps", ()):
        if getattr(app, "hidden", False):
            continue
        score = _score(query, app.name, app.description, app.category)
        if not score:
            continue
        results.append(SearchResult(
            kind="app",
            title=app.name,
            subtitle=app.description,
            icon=app.icon,
            category=app.category,
            payload={"app": app.name},
            score=score,
        ))
    return results[:limit]


def _note_results(query: str, limit: int) -> list[SearchResult]:
    results = []
    for note in _json_list("notes.json"):
        title = str(note.get("title", "Untitled note"))
        body = str(note.get("body", ""))
        score = max(_score(query, title), _score(query, body) - 15)
        if score <= 0:
            continue
        results.append(SearchResult(
            kind="note",
            title=title,
            subtitle=body[:110].replace("\n", " "),
            icon="📝",
            category="Productivity",
            payload={"app": "Notes", "note_id": note.get("id")},
            score=score,
        ))
    return results[:limit]


def _lesson_results(query: str, limit: int) -> list[SearchResult]:
    results = []
    for index, lesson in enumerate(_json_list("lessons.json")):
        title = str(lesson.get("title", "Untitled lesson"))
        score = _score(
            query,
            title,
            lesson.get("date", ""),
            lesson.get("goals", ""),
            lesson.get("phases", ""),
            lesson.get("notes", ""),
        )
        if score <= 0:
            continue
        results.append(SearchResult(
            kind="lesson",
            title=title,
            subtitle=f"{lesson.get('date', '')} • lesplan".strip(" •"),
            icon="▧",
            category="Productivity",
            payload={"app": "Lesson Planner", "lesson_index": index},
            score=score,
        ))
    return results[:limit]


def _math_document_results(query: str, limit: int) -> list[SearchResult]:
    try:
        from core.math_studio import load_documents
        documents = _cached("math_documents", load_documents)
    except Exception:
        return []
    results = []
    for document in documents if isinstance(documents, list) else []:
        if not isinstance(document, dict):
            continue
        blocks = document.get("blocks", [])
        prompts = " ".join(
            str(block.get("prompt", ""))
            for block in blocks
            if isinstance(block, dict)
        )[:800]
        score = _score(query, document.get("title"), document.get("subtitle"), prompts)
        if score <= 0:
            continue
        results.append(SearchResult(
            kind="math_document",
            title=str(document.get("title", "Naamloos werkblad")),
            subtitle=f"Math Studio • {len(blocks)} blok(ken)",
            icon="∫",
            category="Mathematics",
            payload={"app": "Math Studio", "document_id": document.get("id")},
            score=score,
        ))
    return results[:limit]


def _material_results(query: str, limit: int) -> list[SearchResult]:
    results = []
    for record in _json_list("library.json"):
        name = str(record.get("name", "Teaching material"))
        category = str(record.get("category", "Uncategorized"))
        score = _score(query, name, category)
        if score <= 0:
            continue
        path = str(record.get("path", ""))
        payload = {"app": "Teaching Library"}
        if path and Path(path).exists():
            payload = {"type": "open_path", "path": path, "fallback_app": "Teaching Library"}
        results.append(SearchResult(
            kind="material",
            title=name,
            subtitle=f"{category} • lesmateriaal",
            icon="▦",
            category="Productivity",
            payload=payload,
            score=score,
        ))
    return results[:limit]


def _question_results(query: str, limit: int) -> list[SearchResult]:
    try:
        from core.math_studio import load_question_bank
        bank = _cached("question_bank", load_question_bank)
    except Exception:
        return []
    results = []
    for item in bank if isinstance(bank, list) else []:
        if not isinstance(item, dict):
            continue
        prompt = str(item.get("prompt", ""))
        score = _score(query, prompt, item.get("topic", ""), item.get("level", ""))
        if score <= 0:
            continue
        results.append(SearchResult(
            kind="question",
            title=prompt[:80],
            subtitle=f"Vragenbank • {item.get('level') or item.get('topic') or 'opgave'}",
            icon="?",
            category="Mathematics",
            payload={"app": "Math Studio", "question_prompt": prompt[:120]},
            score=score,
        ))
    return results[:limit]


def _calendar_results(query: str, limit: int) -> list[SearchResult]:
    results = []
    for event in _json_list("calendar.json"):
        title = str(event.get("title", "Appointment"))
        score = _score(query, title, event.get("date", ""))
        if score <= 0:
            continue
        results.append(SearchResult(
            kind="event",
            title=title,
            subtitle=f"{event.get('date', '')} • agenda",
            icon="▦",
            category="Productivity",
            payload={"app": "Calendar"},
            score=score,
        ))
    return results[:limit]


def _whiteboard_candidates() -> list[tuple[str, str, Any]]:
    """(title, path, page_count) for recent whiteboards — the expensive scan."""
    try:
        from core.whiteboard.persistence import WhiteboardPersistence
        directory = WhiteboardPersistence.get_whiteboards_dir()
    except Exception:
        return []
    if not directory.exists():
        return []
    files = sorted(directory.glob("*.mwb"), key=lambda p: p.stat().st_mtime, reverse=True)[:200]
    candidates = []
    for path in files:
        metadata = WhiteboardPersistence.get_document_metadata(path) or {}
        candidates.append((
            str(metadata.get("title") or path.stem),
            str(path),
            metadata.get("page_count", "?"),
        ))
    return candidates


def _whiteboard_results(query: str, limit: int) -> list[SearchResult]:
    results = []
    for title, path_str, page_count in _cached("whiteboard_candidates", _whiteboard_candidates):
        path = Path(path_str)
        score = _score(query, title, path.name)
        if score <= 0:
            continue
        results.append(SearchResult(
            kind="whiteboard",
            title=title,
            subtitle=f"Whiteboard • {page_count} pagina('s)",
            icon="✎",
            category="Classroom",
            payload={"type": "open_whiteboard", "path": path_str},
            score=score,
        ))
    return results[:limit]


def _dedupe(results: Iterable[SearchResult]) -> list[SearchResult]:
    seen = set()
    unique = []
    for result in results:
        key = (result.kind, result.title.casefold(), str(sorted(result.payload.items())))
        if key in seen:
            continue
        seen.add(key)
        unique.append(result)
    return unique


def search(query: str = "", registry: Any = None, limit: int = 80, per_provider: int = 12) -> list[SearchResult]:
    """Return ranked universal search results for apps and teaching content."""
    query = (query or "").strip()
    if not query:
        if registry is None:
            return []
        return [
            SearchResult(
                kind="app",
                title=app.name,
                subtitle=app.description,
                icon=app.icon,
                category=app.category,
                payload={"app": app.name},
                score=1,
            )
            for app in getattr(registry, "apps", ())
            if not getattr(app, "hidden", False)
        ][:limit]

    results: list[SearchResult] = []
    results.extend(_app_results(query, registry, per_provider))
    results.extend(_note_results(query, per_provider))
    results.extend(_lesson_results(query, per_provider))
    results.extend(_math_document_results(query, per_provider))
    results.extend(_material_results(query, per_provider))
    results.extend(_question_results(query, per_provider))
    results.extend(_calendar_results(query, per_provider))
    results.extend(_whiteboard_results(query, per_provider))

    results = _dedupe(results)
    results.sort(key=lambda item: (-item.score, _KIND_ORDER.get(item.kind, 9), item.title.casefold()))
    return results[:limit]

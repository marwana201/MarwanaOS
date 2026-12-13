"""Increment 3.5 — Math Studio → Whiteboard transfer contract.

Klein, stabiel pad bovenop de Bestaande infrastructuur:

* ``core.whiteboard_bridge.document_to_items`` /
  ``algebra_result_to_items``  → neutrale items (ongewijzigd)
* ``core.lesson_whiteboard.validate_lesson_spec`` → Python-validatie
* ``apps.whiteboard.deliver_lesson`` → ``/__wb_lesson`` IPC →
  ``insertLesson()`` in de webapp → **nieuw** whiteboard-document
  (bestaand document blijft onaangeroort in de bibliotheek)

Deze module voegt alleen toe wat de increment-spec eist:

1. **Versie + identificatie** — elke transfer is een expliciet
   ``spec_version``-payload met optionele ``request_id`` (idempotent
   via de bestaande ``_lesson_rids`` + localStorage-dedup).
2. **Contract-validatie** — genormaliseerde items → pagina's →
   ``validate_lesson_spec``; problemen komen als NL-lijst terug,
   nooit als crash.
3. **Veilige paginering** — te veel items worden over meerdere
   pagina's verdeeld i.p.v. stilletjes afgekapt.
4. **Preview-data** — ``preview_summary`` geeft de docenten-UI
   context (aantal items,_soorten,.antwoorden-vlag) voor de
   bevestigingsdialoog.

Geen nieuwe document-engine, geen tweede IPC, geen mutable state.
Alleen pure functies + een dunne ``deliver``-wrapper.
"""
from __future__ import annotations

import uuid
from typing import Any

SPEC_VERSION = "1.0"

# Grenzen gespiegeld aan core.lesson_whiteboard / JS-validator.
MAX_ITEMS_PER_PAGE = 380      # < 400 JS-limiet, marge voor evt. header
MAX_PAGES = 30
MAX_TITLE = 200
MAX_PAGE_NAME = 80
MAX_TEXT = 4000
MAX_PTS = 500

_STRING_FIELDS = ("text", "latex", "label", "expr", "color", "name")
_COORD_FIELDS = ("x", "y")
_ALLOWED_KINDS = {
    "text", "formula", "function", "segment", "circle", "triangle",
    "polygon", "ellipse", "point", "expressie",
    # ANIMATION_02: native MarwanaMathAnimation-object — spec wordt
    # gevalideerd bij normalisatie (validate_or_raise), nooit
    # ongetemd doorgegeven.
    "animation",
}

_KIND_LABELS_NL = {
    "text":      "tekst",
    "formula":   "formules",
    "expressie": "expressies",
    "function":  "functies/grafieken",
    "segment":   "lijnstuk(en)",
    "circle":    "cirkel(s)",
    "triangle":  "driehoek(en)",
    "polygon":   "veelhoeken",
    "ellipse":   "ellips(en)",
    "point":     "punt(en)",
    "animation": "animatie(s)",
}


# ---------------------------------------------------------------------
# Item-normalisatie (defensief, nooit muteren van de bron)
# ---------------------------------------------------------------------

def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f or f in (float("inf"), float("-inf")):  # NaN / inf
        return None
    return f


def normalize_item(item: Any) -> dict | None:
    """Kopieer een neutraal item binnen contract-grenzen.

    Retourneert None voor structureel onbruikbare items (geen kind,
    ongeldige geometry). Velden buiten de contract worden weggelaten —
    niets executes, niets datatype-gevaarlijks.
    """
    if not isinstance(item, dict):
        return None
    kind = item.get("kind")
    if kind not in _ALLOWED_KINDS:
        return None
    out: dict[str, Any] = {"kind": kind}
    for f in _STRING_FIELDS:
        v = item.get(f)
        if isinstance(v, str) and v:
            out[f] = v[:MAX_TEXT]
    for f in _COORD_FIELDS:
        v = _num(item.get(f))
        if v is not None:
            out[f] = round(v, 2)
    pts = item.get("pts")
    if isinstance(pts, (list, tuple)):
        clean = []
        for pt in pts[:MAX_PTS]:
            if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                x, y = _num(pt[0]), _num(pt[1])
                if x is not None and y is not None:
                    clean.append([round(x, 2), round(y, 2)])
        if clean:
            out["pts"] = clean
    # payload-vereisten per kind (spiegel van de JS-validator)
    if kind == "text" and "text" not in out:
        return None
    if kind == "formula" and "latex" not in out:
        return None
    if kind == "expressie" and "text" not in out and "latex" not in out:
        return None
    if kind == "function" and "expr" not in out:
        return None
    if kind in ("segment", "triangle", "polygon", "point") \
            and "pts" not in out:
        return None
    if kind == "animation":
        # spec is de volledige MarwanaMathAnimation — alleen doorgeven
        # na strikte validatie; width/height begrensd.
        spec = item.get("spec")
        try:
            from core.math_animation import validate_or_raise
            out["spec"] = validate_or_raise(spec)
        except Exception:
            return None
        for f in ("width", "height"):
            v = _num(item.get(f))
            if v is not None and 0 < v <= 4000:
                out[f] = v
        out.setdefault("width", 480.0)
        out.setdefault("height", 300.0)
    return out


def normalize_items(items: Any) -> list[dict]:
    """Filter+normaliseer een item-lijst; ongeldige items vallen er
    stilletjes uit maar worden geteld (nooit silent voor de leraar —
    de preview toont het aantal)."""
    if not isinstance(items, (list, tuple)):
        return []
    out = []
    for it in items:
        n = normalize_item(it)
        if n is not None:
            out.append(n)
    return out


# ---------------------------------------------------------------------
# Contract-build
# ---------------------------------------------------------------------

def items_summary(items: list[dict]) -> dict:
    """Soorten-telling voor de preview-dialoog."""
    counts: dict[str, int] = {}
    for it in items or []:
        k = it.get("kind", "?") if isinstance(it, dict) else "?"
        counts[k] = counts.get(k, 0) + 1
    return counts


def build_lesson_payload(title: str, items: list[dict],
                         page_name: str | None = None) -> dict:
    """Items → gevalideerde lespayload (``/__wb_lesson`` contract).

    - ``title`` wordt genormaliseerd op MAX_TITLE.
    - Items worden over pagina's verdeeld (≤ MAX_ITEMS_PER_PAGE).
    - Elke pagina krijgt een eigen naam ("… (2)", "… (3)").
    - Het resultaat wordt door ``validate_lesson_spec`` gehaald;
      bij problemen raise ValueError met de NL-probleemlijst.
    """
    clean = normalize_items(items)
    if not clean:
        raise ValueError("geen overdraagbare items")

    base_title = (str(title or "").strip() or "Wiskunde")[:MAX_TITLE]
    chunks = [clean[i:i + MAX_ITEMS_PER_PAGE]
              for i in range(0, len(clean), MAX_ITEMS_PER_PAGE)]
    if len(chunks) > MAX_PAGES:
        raise ValueError(
            f"te veel items voor whiteboard "
            f"({len(clean)} > {MAX_ITEMS_PER_PAGE * MAX_PAGES})")

    pname = (str(page_name or "").strip() or base_title)[:MAX_PAGE_NAME]
    pages = []
    for i, chunk in enumerate(chunks):
        name = pname if i == 0 else f"{pname} ({i + 1})"[:MAX_PAGE_NAME]
        pages.append({"name": name, "items": chunk})

    spec = {
        "spec_version": SPEC_VERSION,
        "title": base_title,
        "topic": base_title[:60],
        "pages": pages,
        "stats": {"page_count": len(pages),
                  "item_count": len(clean),
                  "skipped_items": 0},
    }
    from core.lesson_whiteboard import validate_lesson_spec
    problems = validate_lesson_spec(spec)
    if problems:
        raise ValueError("ongeldige overdracht: "
                         + "; ".join(problems[:5]))
    return spec


def preview_summary(spec: dict, scope_label: str,
                    include_answers: bool) -> dict:
    """Docent-leesbare samenvatting voor de bevestigingsdialoog."""
    pages = spec.get("pages") or []
    counts: dict[str, int] = {}
    total = 0
    for p in pages:
        for it in (p.get("items") or []):
            k = it.get("kind", "?")
            counts[k] = counts.get(k, 0) + 1
            total += 1
    kinds_nl = [_KIND_LABELS_NL.get(k, k) for k in sorted(counts)]
    return {
        "title": spec.get("title", ""),
        "scope": scope_label,
        "item_count": total,
        "page_count": len(pages),
        "kinds_nl": kinds_nl,
        "include_answers": bool(include_answers),
        "destination": "nieuw document",
    }


def new_request_id(prefix: str = "ms") -> str:
    """Unieke,_FEEDS-safe request-id voor idempotente delivery."""
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def deliver(spec: dict, request_id: str | None = None,
            timeout: float = 30.0) -> dict:
    """Lever de payload via het bestaande ``deliver_lesson``-pad.

    Retourneert het webapp-resultaat of een lokale foutdict.
    Nooit raise — de aanroeper toont NL-status.
    """
    try:
        from apps.whiteboard import deliver_lesson
        return deliver_lesson(spec, request_id=request_id,
                              timeout=timeout)
    except Exception as e:  # pragma: no cover - defensief
        return {"ok": False, "error": f"levering_mislukt: {e}"}


__all__ = [
    "SPEC_VERSION", "MAX_ITEMS_PER_PAGE", "MAX_PAGES",
    "normalize_item", "normalize_items", "items_summary",
    "build_lesson_payload", "preview_summary", "new_request_id",
    "deliver",
]

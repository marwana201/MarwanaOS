"""Collaborative operation application — pure state transforms.

``apply_op`` mutates the canonical in-memory state dict for one
accepted operation and returns the (possibly server-enriched) payload
to persist. Rejections raise ``collab_state.OpReject``.

Whiteboard state is the ``.mwb`` document dict; supported ops are
object-granular (upsert = full object state covers create/move/
resize/property/transform), page ops and document title. Viewport and
per-user selection are intentionally NOT synchronized.

Note state is ``{"title", "blocks":[{id,type,content}]}``; ops are
block-granular — the documented Notes editing granularity.
"""

from __future__ import annotations

import copy
import json
import uuid
from typing import Any

from services.collab_state import (
    NOTE_MAX_BLOCKS, NOTE_MAX_BLOCK_CHARS, NOTE_MAX_TITLE_CHARS,
    OpReject, WB_MAX_OBJECTS_PER_PAGE, WB_MAX_OBJECT_BYTES,
    WB_MAX_PAGES,
)


def apply_op(state: dict[str, Any], resource_type: str, op_type: str,
             payload: dict[str, Any]) -> dict[str, Any]:
    if resource_type == "whiteboard":
        return _apply_wb(state, op_type, payload)
    return _apply_note(state, op_type, payload)


# ---------------------------------------------------------------------------
# Whiteboard
# ---------------------------------------------------------------------------

def _wb_pages(state: dict[str, Any]) -> list[dict[str, Any]]:
    pages = state.setdefault("pages", [])
    if not isinstance(pages, list):
        state["pages"] = pages = []
    return pages


def _wb_find_page(state: dict[str, Any],
                  page_id: str) -> dict[str, Any] | None:
    for p in _wb_pages(state):
        if isinstance(p, dict) and p.get("id") == page_id:
            return p
    return None


def _wb_objects(page: dict[str, Any]) -> list[dict[str, Any]]:
    objs = page.setdefault("objects", [])
    if not isinstance(objs, list):
        page["objects"] = objs = []
    return objs


def _wb_check_object(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise OpReject("invalid_op", "object must be an object.")
    oid = obj.get("id")
    kind = obj.get("kind")
    if not isinstance(oid, str) or not (1 <= len(oid) <= 64):
        raise OpReject("invalid_op",
                       "object.id must be a string <= 64 chars.")
    if not isinstance(kind, str) or not (1 <= len(kind) <= 64):
        raise OpReject("invalid_op",
                       "object.kind must be a string <= 64 chars.")
    size = len(json.dumps(obj, ensure_ascii=False).encode())
    if size > WB_MAX_OBJECT_BYTES:
        raise OpReject("payload_too_large", "Object too large.")
    return obj


def _apply_wb(state: dict[str, Any], op_type: str,
              payload: dict[str, Any]) -> dict[str, Any]:
    if op_type == "wb.object.upsert":
        page_id = payload.get("page_id")
        obj = _wb_check_object(payload.get("object"))
        page = _wb_find_page(state, str(page_id))
        if page is None:
            raise OpReject("page_not_found", "Target page does not exist.")
        objs = _wb_objects(page)
        if len(objs) >= WB_MAX_OBJECTS_PER_PAGE and not any(
                o.get("id") == obj["id"] for o in objs):
            raise OpReject("limit_reached",
                           "Too many objects on this page.")
        for i, o in enumerate(objs):
            if o.get("id") == obj["id"]:
                objs[i] = obj
                return payload
        if "z_index" not in obj:
            obj["z_index"] = (max((o.get("z_index", 0) for o in objs),
                                  default=0) + 1)
        objs.append(obj)
        return payload

    if op_type == "wb.object.delete":
        page = _wb_find_page(state, str(payload.get("page_id")))
        if page is None:
            return payload  # noop — page already gone
        objs = _wb_objects(page)
        oid = payload.get("object_id")
        page["objects"] = [o for o in objs if o.get("id") != oid]
        return payload

    if op_type == "wb.page.upsert":
        page = payload.get("page")
        if not isinstance(page, dict):
            raise OpReject("invalid_op", "page must be an object.")
        pid = page.get("id")
        if not isinstance(pid, str) or not (1 <= len(pid) <= 64):
            raise OpReject("invalid_op",
                           "page.id must be a string <= 64.")
        pages = _wb_pages(state)
        existing = next((p for p in pages if p.get("id") == pid), None)
        if existing is None:
            if len(pages) >= WB_MAX_PAGES:
                raise OpReject("limit_reached", "Too many pages.")
            new_page = {
                "id": pid,
                "name": str(page.get("name") or "Pagina")[:120],
                "background": page.get("background")
                if isinstance(page.get("background"), dict) else {},
                "objects": page.get("objects")
                if isinstance(page.get("objects"), list) else [],
                "viewport": {},
            }
            # WP-COLLAB-B: format/extensions reizen mee zodat een
            #Canonical-pagina (paperformaat, geo/conceptmap-state)
            # de collab-roundtrip heel overleeft. objects/math leven
            # apart als wb.*-ops — extensions.Math.objects wordt
            # client-side gestript voor het versturen.
            if isinstance(page.get("format"), dict):
                new_page["format"] = page["format"]
            if isinstance(page.get("extensions"), dict):
                new_page["extensions"] = page["extensions"]
            for o in new_page["objects"]:
                _wb_check_object(o)
            pages.append(new_page)
            return payload
        # Existing page: only name + background are collaborative;
        # objects are op-managed — a rename must never clobber them.
        existing["name"] = str(page.get("name") or existing.get(
            "name") or "Pagina")[:120]
        if isinstance(page.get("background"), dict):
            existing["background"] = page["background"]
        # WP-COLLAB-B: niet-object pagina velden zijn collaborative
        # tot dese autoriteit — rename mag objects nooit clobberen,
        # maar format/extensions zijn het wel document-state.
        if isinstance(page.get("format"), dict):
            existing["format"] = page["format"]
        if isinstance(page.get("extensions"), dict):
            existing["extensions"] = page["extensions"]
        return payload

    if op_type == "wb.page.delete":
        pages = _wb_pages(state)
        if len(pages) <= 1:
            raise OpReject("last_page",
                           "A whiteboard must keep at least one page.")
        pid = payload.get("page_id")
        state["pages"] = [p for p in pages if p.get("id") != pid]
        if not state["pages"]:
            raise OpReject("last_page",
                           "A whiteboard must keep at least one page.")
        return payload

    if op_type == "wb.page.move":
        pages = _wb_pages(state)
        pid = payload.get("page_id")
        idx = next((i for i, p in enumerate(pages)
                    if p.get("id") == pid), None)
        if idx is None:
            raise OpReject("page_not_found", "Page does not exist.")
        to = payload.get("to_index")
        if not isinstance(to, int) or isinstance(to, bool):
            raise OpReject("invalid_op", "to_index must be an integer.")
        to = max(0, min(to, len(pages) - 1))
        page = pages.pop(idx)
        pages.insert(to, page)
        return payload

    if op_type == "wb.doc.update":
        meta = state.setdefault("metadata", {})
        if isinstance(payload.get("title"), str):
            meta["title"] = payload["title"][:200]
        return payload

    if op_type == "wb.doc.replace":
        # Whole-state overwrite — het recovery-pad voor een app die
        # offline bewerkte terwijl het doc collaboration-managed is
        # (whole-doc PUT /content is dan geblokkeerd). Alleen
        # signed-in editors (afgedwongen in apply_batch); guests
        # synchroniseren feingranular. Last-writer-wins: de aanroeper
        # dient de_volledige canonieke state aan te leveren.
        new = payload.get("state")
        if not isinstance(new, dict):
            raise OpReject("invalid_op", "state must be an object.")
        pages = new.get("pages")
        if not isinstance(pages, list) \
                or len(pages) > WB_MAX_PAGES:
            raise OpReject(
                "invalid_op",
                "state.pages must be a list within the page limit.")
        for p in pages:
            if not isinstance(p, dict) \
                    or not isinstance(p.get("id"), str) \
                    or not (1 <= len(p["id"]) <= 64):
                raise OpReject(
                    "invalid_op", "Each page needs a string id <= 64.")
        # State krijgt een deepcopy: de op-row payload en de live
        # state mogen niet dezelfde objecten delen (latere ops
        # muteren page-objecten — die mutaties mogen de persisted
        # payload niet vervuilen).
        resolved = {"state": new}
        state.clear()
        state.update(copy.deepcopy(new))
        return resolved

    raise OpReject("unsupported_op", f"Unknown op '{op_type}'.")


# ---------------------------------------------------------------------------
# Notes (block model)
# ---------------------------------------------------------------------------

def _note_blocks(state: dict[str, Any]) -> list[dict[str, Any]]:
    blocks = state.setdefault("blocks", [])
    if not isinstance(blocks, list):
        state["blocks"] = blocks = []
    return blocks


def _note_find(blocks: list[dict[str, Any]],
               block_id: str) -> dict[str, Any] | None:
    return next((b for b in blocks if b.get("id") == block_id), None)


def _note_check_block(block: Any) -> dict[str, Any]:
    if not isinstance(block, dict):
        raise OpReject("invalid_op", "block must be an object.")
    content = block.get("content", "")
    if not isinstance(content, str):
        raise OpReject("invalid_op", "block.content must be a string.")
    if len(content) > NOTE_MAX_BLOCK_CHARS:
        raise OpReject("payload_too_large", "Block content too large.")
    btype = block.get("type", "paragraph")
    if not isinstance(btype, str) or len(btype) > 24:
        raise OpReject("invalid_op", "Invalid block type.")
    return {"id": str(block.get("id") or ""),
            "type": btype, "content": content}


def _apply_note(state: dict[str, Any], op_type: str,
                payload: dict[str, Any]) -> dict[str, Any]:
    blocks = _note_blocks(state)

    if op_type == "note.title.set":
        title = payload.get("title")
        if not isinstance(title, str):
            raise OpReject("invalid_op", "title must be a string.")
        state["title"] = title[:NOTE_MAX_TITLE_CHARS]
        return payload

    if op_type == "note.block.insert":
        if len(blocks) >= NOTE_MAX_BLOCKS:
            raise OpReject("limit_reached", "Too many blocks.")
        block = _note_check_block(payload.get("block"))
        if not block["id"] or _note_find(blocks, block["id"]):
            block["id"] = uuid.uuid4().hex[:16]
        anchor = payload.get("after_block_id")
        if anchor is None:
            blocks.insert(0, block)  # documented: null -> top
        else:
            idx = next((i for i, b in enumerate(blocks)
                        if b.get("id") == anchor), None)
            if idx is None:
                raise OpReject("anchor_not_found",
                               "Insert anchor block does not exist.")
            blocks.insert(idx + 1, block)
        # Enrich payload so clients learn the assigned block id.
        payload = dict(payload)
        payload["block"] = block
        return payload

    if op_type == "note.block.update":
        bid = payload.get("block_id")
        block = _note_find(blocks, str(bid))
        if block is None:
            raise OpReject("block_not_found",
                           "Target block does not exist.")
        if "content" in payload:
            content = payload["content"]
            if not isinstance(content, str):
                raise OpReject("invalid_op",
                               "content must be a string.")
            if len(content) > NOTE_MAX_BLOCK_CHARS:
                raise OpReject("payload_too_large",
                               "Block content too large.")
            block["content"] = content
        if "type" in payload:
            btype = payload["type"]
            if not isinstance(btype, str) or len(btype) > 24:
                raise OpReject("invalid_op", "Invalid block type.")
            block["type"] = btype
        return payload

    if op_type == "note.block.delete":
        bid = payload.get("block_id")
        state["blocks"] = [b for b in blocks if b.get("id") != bid]
        return payload

    if op_type == "note.block.move":
        bid = payload.get("block_id")
        blocks = _note_blocks(state)
        idx = next((i for i, b in enumerate(blocks)
                    if b.get("id") == bid), None)
        if idx is None:
            raise OpReject("block_not_found",
                           "Target block does not exist.")
        block = blocks.pop(idx)
        anchor = payload.get("after_block_id")
        if anchor is None:
            blocks.insert(0, block)
        else:
            aidx = next((i for i, b in enumerate(blocks)
                         if b.get("id") == anchor), None)
            if aidx is None:
                blocks.insert(idx, block)  # restore before rejecting
                raise OpReject("anchor_not_found",
                               "Move anchor block does not exist.")
            blocks.insert(aidx + 1, block)
        return payload

    raise OpReject("unsupported_op", f"Unknown op '{op_type}'.")

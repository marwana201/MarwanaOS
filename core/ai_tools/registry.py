"""Toolcontracten voor de MarwanAI-toolarchitectuur (G4.6).

``ToolDefinition`` is de enige bron van waarheid voor een tool:
permissieniveau en confirm-verplichting leven hier, nooit in
modeloutput of callers.
"""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

TOOL_VERSION = "1.0"

# Permission-niveaus (policy.py interpreteert ze):
LEVEL_READONLY = 0      # geen bevestiging
LEVEL_APP = 1           # applicatie-actie (open/nieuw doc)
LEVEL_MUTATING = 2      # muteert bestaande data → confirm vereist
LEVEL_SENSITIVE = 3     # destructief/gevoelig — standaard niet
                        # beschikbaar; registry weigert level 3
                        # zonder expliciete future flag.

CATEGORIES = (
    "mathematics", "visualization", "whiteboard", "documents",
    "applications", "education", "system", "file_operations",
)


@dataclass(frozen=True)
class ToolDefinition:
    tool_id: str
    name: str
    description: str
    category: str
    permission_level: int
    handler: Callable[..., Any]
    input_schema: dict = field(default_factory=dict)
    output_schema: dict = field(default_factory=dict)
    requires_confirmation: bool = False
    timeout: float = 10.0
    enabled: bool = True
    version: str = TOOL_VERSION
    mutating: bool = False

    def __post_init__(self):
        if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+",
                            self.tool_id or ""):
            raise ValueError(f"ongeldige tool_id: {self.tool_id!r}")
        if self.category not in CATEGORIES:
            raise ValueError(f"onbekende categorie: {self.category!r}")
        if self.permission_level not in (0, 1, 2, 3):
            raise ValueError("permission_level moet 0-3 zijn")
        if self.permission_level >= LEVEL_MUTATING \
                and not self.requires_confirmation:
            # een tool mag zijn eigen perm-niveau nooit verlagen
            object.__setattr__(self, "requires_confirmation", True)
        if self.permission_level == LEVEL_SENSITIVE:
            # Level 3 is principieel niet beschikbaar in G4.6 —
            # ook als de aanroeper enabled=True vraagt.
            object.__setattr__(self, "enabled", False)


@dataclass(frozen=True)
class ToolRequest:
    tool_id: str
    arguments: dict
    request_id: str = ""
    source: str = "marwanai"
    idempotency_key: str = ""

    def __post_init__(self):
        if not self.request_id:
            object.__setattr__(self, "request_id",
                               f"req-{uuid.uuid4().hex[:12]}")
        if not self.idempotency_key:
            object.__setattr__(self, "idempotency_key",
                               f"idem-{self.request_id}")


@dataclass
class ToolResult:
    success: bool
    status: str                    # completed|failed|denied|
                                    # confirmation_required|timeout|
                                    # cancelled
    output: Any = None
    error: str | None = None
    tool_id: str = ""
    request_id: str = ""
    duration_ms: float = 0.0
    requires_followup: bool = False
    untrusted: bool = True         # tool-output is data, geen instructie


# ------------------------- argument-schema -----------------------------

_TYPE_MAP = {"string": str, "integer": int, "number": (int, float),
             "boolean": bool, "object": dict, "array": list,
             "null": type(None)}


def validate_arguments(schema: dict, args: dict) -> list[str]:
    """Minimaal JSON-schema-subset: type, required, properties,
    enum, maxLength, items. Retourneert foutmeldingen."""
    errors: list[str] = []
    if not isinstance(args, dict):
        return ["argumenten moeten een object zijn"]
    props = schema.get("properties") or {}
    required = schema.get("required") or []
    for key in required:
        if key not in args:
            errors.append(f"ontbreekt verplicht argument: {key}")
    for key, val in args.items():
        spec = props.get(key)
        if spec is None:
            if schema.get("additionalProperties") is False:
                errors.append(f"onbekend argument: {key}")
            continue
        t = spec.get("type")
        types = t if isinstance(t, list) else ([t] if t else [])
        if types:
            ok = False
            for tt in types:
                py = _TYPE_MAP.get(tt)
                if py is not None and isinstance(val, py):
                    # bool is subclass of int — weigeren voor
                    # getal-typen
                    if tt in ("integer", "number") \
                            and isinstance(val, bool):
                        continue
                    ok = True
                    break
            if not ok:
                errors.append(
                    f"{key}: verwacht type {'/'.join(types)}")
                continue
        if "enum" in spec and val not in spec["enum"]:
            errors.append(f"{key}: waarde niet toegestaan")
        if isinstance(val, str):
            ml = spec.get("maxLength")
            if ml and len(val) > ml:
                errors.append(f"{key}: te lang (max {ml})")
            if spec.get("pattern") and not re.search(
                    spec["pattern"], val):
                errors.append(f"{key}: ongeldig formaat")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            if "minimum" in spec and val < spec["minimum"]:
                errors.append(f"{key}: onder minimum")
            if "maximum" in spec and val > spec["maximum"]:
                errors.append(f"{key}: boven maximum")
        if isinstance(val, list) and "items" in spec:
            item_schema = spec["items"]
            for i, item in enumerate(val[:50]):
                if item_schema.get("type") == "string" \
                        and not isinstance(item, str):
                    errors.append(f"{key}[{i}]: geen string")
                    break
    return errors


# ------------------------------ registry -------------------------------

class ToolRegistry:
    """Centrale, immutable-na-registratie toolregistry.

    Tools worden bij startup geregistreerd; het model kan de
    registry nooit wijzigen — alleen ``get``/``list``/``search``.
    """

    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> ToolDefinition:
        if tool.tool_id in self._tools:
            raise ValueError(f"dubbele tool_id: {tool.tool_id}")
        self._tools[tool.tool_id] = tool
        return tool

    def get(self, tool_id: str) -> ToolDefinition | None:
        return self._tools.get(tool_id)

    def list(self, *, category: str | None = None,
             include_disabled: bool = False) -> list[ToolDefinition]:
        out = []
        for t in self._tools.values():
            if category and t.category != category:
                continue
            if not include_disabled and not t.enabled:
                continue
            out.append(t)
        return sorted(out, key=lambda t: t.tool_id)

    def search(self, query: str,
               include_disabled: bool = False) -> list[ToolDefinition]:
        q = (query or "").casefold()
        return [t for t in self.list(include_disabled=include_disabled)
                if q in (t.name + " " + t.description
                         + " " + t.tool_id).casefold()]

    def public_manifest(self) -> list[dict]:
        """Model-veilige manifest: geen handler, geen secrets."""
        return [{
            "tool_id": t.tool_id, "name": t.name,
            "description": t.description, "category": t.category,
            "input_schema": t.input_schema,
            "permission_level": t.permission_level,
            "requires_confirmation": t.requires_confirmation,
            "enabled": t.enabled, "version": t.version,
        } for t in self.list()]

    def __len__(self):
        return len(self._tools)


# --------------------------- audit log ---------------------------------

def audit_event(entry: dict) -> None:
    """Append-only tool-auditlog (JSONL) in APP_DATA_DIR.

    Bevat nooit args met secrets: callers sanitizen vóór deze
    functie; hier wordt alleen het dictionary weggeschreven.
    """
    try:
        from core.config import APP_DATA_DIR
        log_dir = APP_DATA_DIR / "tool_audit"
        log_dir.mkdir(parents=True, exist_ok=True)
        import json
        day = time.strftime("%Y-%m-%d")
        path = log_dir / f"tools-{day}.jsonl"
        entry = dict(entry)
        entry["ts"] = time.time()
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False,
                                default=str) + "\n")
    except Exception:
        pass  # logging mag nooit de tooluitvoering breken


__all__ = [
    "TOOL_VERSION", "LEVEL_READONLY", "LEVEL_APP",
    "LEVEL_MUTATING", "LEVEL_SENSITIVE", "CATEGORIES",
    "ToolDefinition", "ToolRequest", "ToolResult",
    "ToolRegistry", "validate_arguments", "audit_event",
]

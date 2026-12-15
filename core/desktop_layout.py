"""Desktop 3.0 — layout model, widget registry and persistence.

Pure-Python (no tkinter) so the engine is headless-testable. Coordinates
are stored as fractions (0..1) of the desktop area so saved layouts survive
resolution and DPI changes; pixel clamping happens at render time.
"""
from __future__ import annotations

import itertools
import time
from core.i18n import tr
from dataclasses import dataclass, field

LAYOUT_VERSION = 1


# ---------------------------------------------------------------------------
# Widget definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WidgetDef:
    """Static contract for a desktop widget type (not an instance)."""
    id: str
    name: str
    description: str
    category: str
    default_size: tuple[float, float]   # w, h as fractions of desktop area
    min_size: tuple[int, int] | None = None      # px
    max_size: tuple[int, int] | None = None      # px
    resizable: bool = False
    removable: bool = True
    configurable: bool = False
    allow_multiple: bool = False
    config_defaults: dict = field(default_factory=dict)
    # Lifecycle status shown in the catalog:
    #   "stable"       — implemented, supported
    #   "experimental" — implemented, may change
    #   "planned"      — catalog entry only; cannot be added yet
    status: str = "stable"
    # Minimal permission declarations — what the widget may touch.
    # "local_data": app config/json stores; "system_metrics": psutil;
    # "app_launch": start registered apps. Widgets get nothing else.
    permissions: tuple = ()

    @property
    def implemented(self) -> bool:
        return self.status != "planned"


WIDGETS: dict[str, WidgetDef] = {}


def register_widget(defn: WidgetDef) -> WidgetDef:
    if defn.id in WIDGETS:
        raise ValueError(f"duplicate widget id: {defn.id}")
    WIDGETS[defn.id] = defn
    return defn


def widget_def(widget_id: str) -> WidgetDef | None:
    return WIDGETS.get(widget_id)


def available_widgets() -> list[WidgetDef]:
    return sorted(WIDGETS.values(), key=lambda d: (d.category, d.name))


def categories() -> list[str]:
    seen = []
    for d in available_widgets():
        if d.category not in seen:
            seen.append(d.category)
    return seen


# ---------------------------------------------------------------------------
# Layout instances
# ---------------------------------------------------------------------------

_ids = itertools.count(1)


def new_instance_id() -> str:
    return f"w{int(time.time() * 1000) % 10_000_000}_{next(_ids)}"


def make_instance(widget_id: str, x: float, y: float,
                  w: float | None = None, h: float | None = None,
                  cfg: dict | None = None) -> dict | None:
    """Create a validated instance dict, or None if the widget is unknown."""
    defn = widget_def(widget_id)
    if defn is None or not defn.implemented:
        return None
    size = defn.default_size
    inst = {
        "iid": new_instance_id(),
        "wid": widget_id,
        "x": _clamp01(x), "y": _clamp01(y),
        "w": _clamp01(w if w is not None else size[0]),
        "h": _clamp01(h if h is not None else size[1]),
        "cfg": _clean_config(defn, cfg or {}),
        "visible": True,
    }
    return inst


def _clamp01(v) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, f))


def _clean_config(defn: WidgetDef, cfg: dict) -> dict:
    """Keep only declared config keys with coerced primitive types."""
    out = dict(defn.config_defaults)
    if not isinstance(cfg, dict):
        return out
    for key, default in defn.config_defaults.items():
        if key not in cfg:
            continue
        value = cfg[key]
        if isinstance(default, bool):
            out[key] = bool(value)
        elif isinstance(default, int):
            try:
                out[key] = int(value)
            except (TypeError, ValueError):
                pass
        elif isinstance(default, str):
            out[key] = str(value)[:200]
        else:
            out[key] = value
    return out


# ---------------------------------------------------------------------------
# Validation / serialization
# ---------------------------------------------------------------------------

def default_layout() -> list[dict]:
    """What a fresh install gets: an EMPTY desktop.

    Widgets are optional, user-added objects — a fresh MarwanaOS
    profile must show zero widgets. Users who want the curated set can
    load it explicitly via :func:`starter_layout` (editor "Standaard-
    herstel" / command palette reset).
    """
    return []


def starter_layout() -> list[dict]:
    """The curated starter set — only used on explicit user request.

    Blueprint 5.1 zone composition: a left information column (~33%),
    a right information column (~31%) and an intentionally open
    central workspace. Fractions of the widget area.
    """
    spec = [
        # left zone — primary information
        ("clock",         0.03, 0.04, None, None),
        ("agenda",        0.03, 0.30, None, None),
        # right zone — secondary information, top to bottom
        ("favorites",     0.66, 0.08, None, None),
        ("notifications", 0.66, 0.45, None, None),
        ("recents",       0.66, 0.73, None, None),
        ("system",        0.86, 0.04, None, None),
    ]
    return [inst for inst in
            (make_instance(wid, x, y, fw, fh)
             for wid, x, y, fw, fh in spec)
            if inst is not None]


# ---------------------------------------------------------------------------
# Layout presets — real, validated instance lists built through the same
# make_instance() path as everything else (single-instance rules apply).
# ---------------------------------------------------------------------------

_PRESET_SPECS = {
    # name: [(wid, x, y, w, h), ...] — fractions of the widget area
    "minimal": [
        ("clock", 0.04, 0.05, None, None),
        ("system", 0.82, 0.05, None, None),
    ],
    "starter": None,  # sentinel → starter_layout()
    "productivity": [
        ("clock",         0.04, 0.05, None, None),
        ("agenda",        0.04, 0.27, None, None),
        ("favorites",     0.30, 0.05, None, None),
        ("notes_access",  0.57, 0.05, None, None),
        ("timer_access",  0.57, 0.38, None, None),
        ("system",        0.82, 0.38, None, None),
    ],
    "teacher": [
        ("clock",         0.04, 0.05, None, None),
        ("agenda",        0.04, 0.27, None, None),
        ("timer_access",  0.57, 0.05, None, None),
        ("math_access",   0.57, 0.38, None, None),
        ("notifications", 0.30, 0.38, None, None),
        ("system",        0.82, 0.05, None, None),
    ],
    "classroom": [
        ("clock",         0.04, 0.05, None, None),
        ("agenda",        0.04, 0.27, None, None),
        ("lesson_status", 0.30, 0.05, None, None),
        ("classroom_timer", 0.57, 0.05, None, None),
        ("math_access",   0.57, 0.45, None, None),
        ("timer_access",  0.30, 0.45, None, None),
        ("system",        0.82, 0.27, None, None),
    ],
}

PRESET_NAMES = ("clean", "minimal", "starter", "productivity",
                "teacher", "classroom")
PRESET_LABELS = {
    "clean":        "Leeg (geen widgets)",
    "minimal":      "Minimaal",
    "starter":      "Starter-set",
    "productivity": "Productiviteit",
    "teacher":      "Docent",
    "classroom":    "Klaslokaal",
}


def preset_layout(name: str) -> list[dict] | None:
    """Build a preset layout, or None for an unknown preset name."""
    if name == "clean":
        return []
    if name == "starter":
        return starter_layout()
    spec = _PRESET_SPECS.get(name)
    if spec is None:
        return None
    return [inst for inst in
            (make_instance(wid, x, y, fw, fh)
             for wid, x, y, fw, fh in spec)
            if inst is not None]


def serialize_layout(instances: list[dict]) -> dict:
    return {
        "version": LAYOUT_VERSION,
        "widgets": [
            {**{k: inst[k] for k in ("iid", "wid", "x", "y", "w", "h", "cfg", "visible")},
             **({"label": inst["label"]} if inst.get("label") else {})}
            for inst in instances
        ],
    }


def validate_layout(data) -> list[dict] | None:
    """Sanitize untrusted layout data. Returns instance list or None."""
    if not isinstance(data, dict):
        return None
    widgets = data.get("widgets")
    if not isinstance(widgets, list):
        return None
    out, seen_ids, seen_single = [], set(), set()
    for raw in widgets:
        if not isinstance(raw, dict):
            continue
        wid = raw.get("wid")
        defn = widget_def(wid) if isinstance(wid, str) else None
        if defn is None or not defn.implemented:
            continue
        iid = raw.get("iid")
        if not isinstance(iid, str) or not iid or iid in seen_ids:
            iid = new_instance_id()
        else:
            seen_ids.add(iid)
        if not defn.allow_multiple:
            if wid in seen_single:
                continue
            seen_single.add(wid)
        inst = {
            "iid": iid,
            "wid": wid,
            "x": _clamp01(raw.get("x")),
            "y": _clamp01(raw.get("y")),
            "w": _clamp01(raw.get("w") if raw.get("w") is not None else defn.default_size[0]),
            "h": _clamp01(raw.get("h") if raw.get("h") is not None else defn.default_size[1]),
            "cfg": _clean_config(defn, raw.get("cfg") or {}),
            "visible": bool(raw.get("visible", True)),
        }
        _lbl = raw.get("label")
        if isinstance(_lbl, str) and _lbl.strip():
            inst["label"] = _lbl.strip()[:80]
        out.append(inst)
    return out


def add_widget(instances: list[dict], widget_id: str,
               x: float | None = None, y: float | None = None) -> dict | None:
    """Append a new instance (cascade position when coords omitted)."""
    defn = widget_def(widget_id)
    if defn is None:
        return None
    if not defn.allow_multiple and any(i["wid"] == widget_id for i in instances):
        return None
    count = sum(1 for i in instances)
    nx = x if x is not None else min(0.85, 0.06 + 0.07 * count)
    ny = y if y is not None else min(0.80, 0.06 + 0.07 * count)
    inst = make_instance(widget_id, nx, ny)
    if inst is None:
        return None
    instances.append(inst)
    return inst


def remove_widget(instances: list[dict], iid: str) -> bool:
    before = len(instances)
    instances[:] = [i for i in instances if i["iid"] != iid]
    return len(instances) != before


def move_widget(instances: list[dict], iid: str, x: float, y: float) -> bool:
    for inst in instances:
        if inst["iid"] == iid:
            inst["x"], inst["y"] = _clamp01(x), _clamp01(y)
            return True
    return False


def resize_widget(instances: list[dict], iid: str, w: float, h: float) -> bool:
    defn_of = {i["iid"]: widget_def(i["wid"]) for i in instances}
    for inst in instances:
        if inst["iid"] == iid:
            defn = defn_of[iid]
            if defn is None or not defn.resizable:
                return False
            inst["w"], inst["h"] = _clamp01(w), _clamp01(h)
            return True
    return False


def set_widget_visible(instances: list[dict], iid: str,
                       visible: bool) -> bool:
    """Enable/disable a widget instance without removing it."""
    for inst in instances:
        if inst["iid"] == iid:
            inst["visible"] = bool(visible)
            return True
    return False


def rename_widget(instances: list[dict], iid: str,
                  label: str | None) -> bool:
    """Set/clear a user label shown in widget chrome and menus."""
    for inst in instances:
        if inst["iid"] == iid:
            if label and label.strip():
                inst["label"] = label.strip()[:80]
            else:
                inst.pop("label", None)
            return True
    return False


def reset_widget_config(instances: list[dict], iid: str) -> bool:
    """Restore a widget instance's config to its declared defaults."""
    for inst in instances:
        if inst["iid"] == iid:
            defn = widget_def(inst["wid"])
            if defn is None or not defn.configurable:
                return False
            inst["cfg"] = dict(defn.config_defaults)
            return True
    return False


def configure_widget(instances: list[dict], iid: str, **cfg) -> bool:
    for inst in instances:
        if inst["iid"] == iid:
            defn = widget_def(inst["wid"])
            if defn is None or not defn.configurable:
                return False
            inst["cfg"] = _clean_config(defn, {**inst["cfg"], **cfg})
            return True
    return False


# ---------------------------------------------------------------------------
# Persistence (thin layer over core.config)
# ---------------------------------------------------------------------------

def load_saved_layout(config: dict | None = None) -> list[dict]:
    """Return validated saved layout, or the balanced default."""
    if config is None:
        from core.config import load_config
        config = load_config()
    data = config.get("desktop_layout") if isinstance(config, dict) else None
    valid = validate_layout(data)
    return valid if valid is not None else default_layout()


def persist_layout(instances: list[dict]) -> bool:
    """Atomically persist via save_config (full-dict merge handled there)."""
    try:
        from core.config import load_config, save_config
        config = load_config()
        config["desktop_layout"] = serialize_layout(instances)
        save_config(config)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Built-in widget library — every entry backed by real data sources.
# ---------------------------------------------------------------------------

def register_builtin_widgets() -> None:
    """Idempotent registration of the shipped widget set."""
    if WIDGETS:
        return
    for defn in (
        WidgetDef("clock", tr("dl.clock"), tr("dl.clock_desc"),
                  "Essentials", (0.20, 0.13), min_size=(220, 100),
                  configurable=True,
                  config_defaults={"hour24": True, "show_date": True}),
        WidgetDef("agenda", tr("dl.agenda"), tr("dl.agenda_desc"),
                  "Productivity", (0.24, 0.30), min_size=(260, 170), resizable=True,
                  permissions=("local_data",)),
        WidgetDef("quick_notes", tr("dl.quick_notes"), tr("dl.quick_notes_desc"),
                  "Productivity", (0.24, 0.24), min_size=(240, 140), resizable=True,
                  permissions=("local_data",)),
        WidgetDef("classroom_timer", tr("dl.timer"), tr("dl.timer_desc"),
                  "Classroom", (0.22, 0.20), min_size=(220, 130), resizable=True),
        WidgetDef("lesson_status", tr("dl.lesson_status"), tr("dl.lesson_status_desc"),
                  "Classroom", (0.26, 0.22), min_size=(240, 160), resizable=True,
                  permissions=("local_data",)),
        WidgetDef("math_quickref", tr("dl.math_ref"), tr("dl.math_ref_desc"),
                  "Mathematics", (0.24, 0.30), min_size=(240, 160), resizable=True),
        WidgetDef("favorites", tr("dl.favorites"), tr("dl.favorites_desc"),
                  "Applications", (0.26, 0.34), min_size=(240, 160), resizable=True,
                  permissions=("local_data", "app_launch")),
        WidgetDef("notifications", tr("dl.notifications"), tr("dl.notifications_desc"),
                  "System", (0.24, 0.26), min_size=(240, 150), resizable=True,
                  permissions=("local_data",)),
        WidgetDef("recents", tr("dl.recents"), tr("dl.recents_desc"),
                  "Applications", (0.24, 0.26), min_size=(240, 150), resizable=True,
                  permissions=("local_data", "app_launch")),
        WidgetDef("system", tr("dl.system"), tr("dl.system_desc"),
                  "System", (0.18, 0.17), min_size=(200, 130),
                  permissions=("system_metrics",)),
        # Quick-access launch widgets — explicit buttons only, no
        # background work, no network, no credentials.
        WidgetDef("ai_access", tr("dl.ai_access"), tr("dl.ai_access_desc"),
                  "Applications", (0.22, 0.15), min_size=(220, 110),
                  config_defaults={"app": "MarwanAI"},
                  permissions=("app_launch",)),
        WidgetDef("notes_access", tr("dl.notes_access"), tr("dl.notes_access_desc"),
                  "Productivity", (0.22, 0.15), min_size=(220, 110),
                  config_defaults={"app": "Notes"},
                  permissions=("app_launch",)),
        WidgetDef("timer_access", tr("dl.timer_access"), tr("dl.timer_access_desc"),
                  "Classroom", (0.22, 0.15), min_size=(220, 110),
                  config_defaults={"app": "Classroom Timer"},
                  permissions=("app_launch",)),
        WidgetDef("math_access", tr("dl.math_access"), tr("dl.math_access_desc"),
                  "Mathematics", (0.22, 0.15), min_size=(220, 110),
                  config_defaults={"app": "Calculator"},
                  permissions=("app_launch",)),
        # Catalog-only entries: visible in the library so users can see
        # what is coming, but they cannot be added until implemented.
        WidgetDef("weather", tr("dl.weather"), tr("dl.weather_desc"),
                  "Information", (0.22, 0.18), min_size=(220, 120),
                  status="planned",
                  permissions=("network",)),
    ):
        register_widget(defn)


register_builtin_widgets()

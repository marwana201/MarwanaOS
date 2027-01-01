"""WP-SHARE-03 — Whiteboard ↔ Share-viewer snapshot-pariteit.

Semantische pariteitscontrole tussen de lebensechte whiteboard-app
(``whiteboard/app/src``) en de bevroren share-viewer-snapshot
(``backend/app/static/shareapp/wb/app/src``). Geen bestands-voor-
bestandsvergelijking: de viewer is bewust read-only en smaller van
scope — drift is toegestaan, maar wel *expliciet*.

Wat er wél afdwingbaar is:

1. **Module-inventaris** — elke whiteboard-bronmodule moet in de
   shareapp bestaan of in ``ALLOWED_ABSENT`` staan met reden
   (edit-only, geo-deferred, publish-flow). Een NIEUWE whiteboard-
   module faalt de test → vereist een bewuste share-beslissing.
2. **Gesynchroniseerde renderers** — ``conceptmap/{model,render}.js``
   zijn pure render-pockets en moeten byte-identiek zijn.
3. **Object-kind dekking** — canonieke ``KIND_*`` ⊆ viewer
   ``KNOWN_KINDS``.
4. **Math-objecttypes** — ``OBJECT_TYPES``-sleutelsets identiek.
5. **Extensions-dekking** — elke ``extensions.<key>`` in de
   whiteboard-bron is geclassificeerd als rendered of unsupported
   in de viewer (UNRENDERED_EXTS) — nieuwe types kunnen niet stil
   verdwijnen.
6. **Shape-types** — viewer ``KNOWN_SHAPE_TYPES`` dekt de shape-
   ``case``-types van beide quickdraw-versies.
7. **Warning-pad** — unsupportedReport/UNRENDERED_EXTS/'geogebra'
   blijven bestaan; conceptmap is eruit (wordt getoond).
8. **DrawGrid-integratie** — shareapp backgrounds.js roept
   renderConceptMaps aan; viewer.js levert ``conceptmaps`` aan.

Alle checks zijn bestandslectuur — geen browser, netwerk of prod.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WB = ROOT / "whiteboard" / "app" / "src"
SA = ROOT / "backend" / "app" / "static" / "shareapp" / "wb" / "app" / "src"
VIEWER = ROOT / "backend" / "app" / "static" / "shareapp" / "viewer.js"
QD_WB = ROOT / "whiteboard" / "quickdraw" / "packages" / "core" / "src"
QD_SA = ROOT / "backend" / "app" / "static" / "shareapp" / "wb" / \
    "quickdraw" / "packages" / "core" / "src"


def _rel_files(base: Path) -> set[str]:
    return {str(p.relative_to(base)).replace("\\", "/")
            for p in base.rglob("*.js") if p.is_file()}


# Modules die bewust NIET in de read-only viewer thuishoren.
# Pad is relatief t.o.v. whiteboard/app/src.
ALLOWED_ABSENT = {
    "geogebra.js": "WP-05x deferred — geen geo-renderer tot license+"
                   "multi-monitor groen",
    "share/shareui.js": "edit/publicatie-UI — viewer is read-only",
    "share/publishflow.js": "publicatie-state-machine — desktop-only",
    "share/i18n.js": "share-UI-strings — viewer gebruikt viewer.js-i18n",
    "conceptmap/interact.js": "conceptmap-bewerking — viewer read-only",
    # WP-MATH-ANIM-12: preview-only lagen — de viewer is read-only en
    # animationObject negeert het `interactions`-veld; construct-checks
    # worden client-side in de preview uitgerekend, niet in de spec.
    "math/animationInteractions.js": "preview-only interactielaag "
                                     "(drag/predict/choice/construct) — "
                                     "viewer is read-only",
    "math/constructionGeometry.js": "alleen gebruikt door "
                                    "animationInteractions.js — "
                                    "preview-only construct-checks",
    # J3-D: embed/preview-apps zijn editor-kant (animation-embed.html);
    # de read-only viewer rendert via animationObject.js →
    # AnimationRuntime/CanvasAnimationRenderer, niet via deze app-laag.
    "math/animationEmbedApp.js": "embed/preview-app — editor-only, "
                                 "viewer is read-only",
    # Editor-kant whiteboard-UI: de read-only viewer rendert het
    # snapshot en heeft geen documentmenu of easter-egg-detector.
    "docmenu.js": "documentmenu-model — editor-only, viewer "
                  "read-only",
    "alert67.js": "easter-egg 67-detector — editor-only, "
                  "viewer read-only",
    "lesson-chip.js": "statusbalk-lesindicator — pollt "
                      "/__wb_lesson_context (editor-API), "
                      "geen documentinhoud",
    "math/formulaBitmap.js": "animation-WIP (untracked) — "
                             "bitmap-cache voor animatie-formules; "
                             "wordt gesynced zodra de animatie-"
                             "feature commit",
}

# Render-pockets die identiek moeten blijven (WP-SHARE-02-sync).
SYNCED_IDENTICAL = [
    "conceptmap/model.js",
    "conceptmap/render.js",
]

# Extensions die de viewer WEL rendert (via _wbBg/math/pdf/conceptmaps).
RENDERED_EXTS = {"math", "pdf", "conceptmap"}


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _js_files(base: Path) -> dict[str, Path]:
    return {str(p.relative_to(base)).replace("\\", "/"): p
            for p in base.rglob("*.js") if p.is_file()}


# ---------------------------------------------------------------- module-inventaris

def test_module_inventory_parity():
    wb = _js_files(WB)
    sa = _js_files(SA)
    missing = sorted(set(wb) - set(sa) - set(ALLOWED_ABSENT))
    assert not missing, (
        "Whiteboard-modules zonder shareapp-tegenhanger en zonder "
        "bewuste absent-reden — beslis of ze in de viewer thuishoren: "
        + ", ".join(missing))
    # ALLOWED_ABSENT mag niet verouderen: pad moet echt bestaan in wb
    stale = [p for p in ALLOWED_ABSENT if p not in wb]
    assert not stale, f"ALLOWED_ABSENT-vermeldingen zonder bronbestand: {stale}"


def test_synced_render_files_identical():
    for rel in SYNCED_IDENTICAL:
        a = WB / rel
        b = SA / rel
        assert a.is_file() and b.is_file(), f"{rel} ontbreekt in één tree"
        assert a.read_bytes() == b.read_bytes(), (
            f"{rel} is gedrift — sync de shareapp-copy expliciet "
            "(WP-SHARE-02-patroon) of werk ALLOWED_ABSENT bij")


# ---------------------------------------------------------------- object-kind dekking

def _canonical_kinds() -> set[str]:
    src = _read(WB / "share" / "canonical.js")
    return set(re.findall(r"export const KIND_\w+\s*=\s*'([^']+)'", src))


def _viewer_known_kinds() -> set[str]:
    src = _read(VIEWER)
    m = re.search(r"KNOWN_KINDS\s*=\s*new Set\(\[([^\]]*)\]\)", src)
    assert m, "KNOWN_KINDS niet gevonden in viewer.js"
    return set(re.findall(r"'([^']+)'", m.group(1)))


def test_canonical_kinds_covered_by_viewer():
    kinds = _canonical_kinds()
    known = _viewer_known_kinds()
    assert kinds, "geen KIND_* exports gevonden in canonical.js"
    missing = kinds - known
    assert not missing, (
        f"canonieke object-kinds zonder viewer-dekking: {sorted(missing)}")


# ---------------------------------------------------------------- math objecttypes

def _object_type_keys(path: Path) -> set[str]:
    src = _read(path)
    m = re.search(r"OBJECT_TYPES\s*=\s*\{([\s\S]*?)\n\}", src)
    assert m, f"OBJECT_TYPES niet gevonden in {path}"
    return set(re.findall(r"^\s{2}(\w+):\s*\{", m.group(1), re.M))


def test_math_object_types_parity():
    wb = _object_type_keys(WB / "math" / "objects.js")
    sa = _object_type_keys(SA / "math" / "objects.js")
    assert wb == sa, (
        f"math OBJECT_TYPES gedrift — wb-only: {sorted(wb-sa)}, "
        f"share-only: {sorted(sa-wb)}")


# ---------------------------------------------------------------- extensions-dekking

def _wb_extension_keys() -> set[str]:
    keys = set()
    for p in WB.rglob("*.js"):
        keys.update(re.findall(r"extensions\.(\w+)", _read(p)))
    return keys


def _viewer_unrendered_exts() -> set[str]:
    src = _read(VIEWER)
    m = re.search(r"UNRENDERED_EXTS\s*=\s*\{([\s\S]*?)\n\}", src)
    assert m, "UNRENDERED_EXTS niet gevonden in viewer.js"
    return set(re.findall(r"^\s*(\w+):", m.group(1), re.M))


def test_extensions_classified():
    keys = _wb_extension_keys()
    # 'koppeling' e.d. alleen in commentaren — filter commentaarregels
    real = set()
    for p in WB.rglob("*.js"):
        src = _read(p)
        # blokcommentaren strippen ('/* ... */') — geo-docstrings noemen
        # extensions.koppeling zonder dat het een data-key is
        src = re.sub(r"/\*[\s\S]*?\*/", "", src)
        for line in src.splitlines():
            code = line.split("//", 1)[0]
            real.update(re.findall(r"extensions\.(\w+)", code))
    unrendered = _viewer_unrendered_exts()
    unclassified = real - RENDERED_EXTS - unrendered
    assert not unclassified, (
        "extensions-sleutels in whiteboard zonder share-classificatie "
        f"( rendered={sorted(RENDERED_EXTS)}, unsupported="
        f"{sorted(unrendered)}): {sorted(unclassified)}")
    # rendered-exts mogen niet ook in UNRENDERED_EXTS staan
    overlap = RENDERED_EXTS & unrendered
    assert not overlap, f"extensions zowel rendered als unsupported: {overlap}"


# ---------------------------------------------------------------- shape-types

def _shape_case_types(qd: Path) -> set[str]:
    src = _read(qd / "shapes.js")
    # case-labels in drawShape/hitShape-achtige switches
    return set(re.findall(r"case '(\w+)':", src))


def _viewer_shape_types() -> set[str]:
    src = _read(VIEWER)
    m = re.search(r"KNOWN_SHAPE_TYPES\s*=\s*new Set\(\s*\[([^\]]*)\]",
                  src)
    assert m, "KNOWN_SHAPE_TYPES niet gevonden in viewer.js"
    return set(re.findall(r"'([^']+)'", m.group(1)))


# 'none' is een interne QD-tool-toestand, geen recordtype.
_QD_INTERNAL = {"none"}


def test_shape_types_parity():
    wb = _shape_case_types(QD_WB) - _QD_INTERNAL
    sa = _shape_case_types(QD_SA) - _QD_INTERNAL
    viewer = _viewer_shape_types()
    assert wb == sa, (
        f"shape-case-types gedrift — wb-only: {sorted(wb-sa)}, "
        f"share-only: {sorted(sa-wb)}")
    missing = (wb | sa) - viewer
    assert not missing, (
        f"shape-types zonder viewer-dekking: {sorted(missing)}")


# ---------------------------------------------------------------- warning-pad

def test_warning_path_intact():
    src = _read(VIEWER)
    assert "unsupportedReport" in src and "noteDrawErrors" in src
    unrendered = _viewer_unrendered_exts()
    assert "geogebra" in unrendered, (
        "geogebra moet unsupported blijven zolang WP-05x niet groen is")
    assert "conceptmap" not in unrendered, (
        "conceptmap wordt sinds WP-SHARE-02 getoond — niet als "
        "unsupported markeren")


def test_drawgrid_integration():
    bg = _read(SA / "backgrounds.js")
    assert "renderConceptMaps" in bg and "conceptmaps" in bg
    v = _read(VIEWER)
    assert "conceptmaps:" in v and "conceptmap?.maps" in v


def test_canonical_viewer_files_present():
    # shareapp/wb/app/src/share/canonical.js is de viewer-side kopie —
    # moet canonicalPageToPageJson + canonicalImages exporteren
    src = _read(SA / "share" / "canonical.js")
    for fn in ("canonicalPageToPageJson", "canonicalImages",
               "validateCanonical"):
        assert fn in src, f"{fn} ontbreekt in shareapp-canonical.js"

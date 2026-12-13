"""M6-2 — structurele regressietests voor de MarwanaChat-decompositie.

Controleert dat de modularisatie geen methoden verloor of dupliceerde,
dat de publieke interface intact is en dat er geen circulaire imports
ontstaan. Draait volledig offline.
"""
import ast
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MAIN = ROOT / "apps" / "marwana_chat.py"
PARTS = ROOT / "apps" / "marwana_chat_parts"
DISPLAY = ROOT / "ui" / "chat_display.py"

EXPECTED_MIXINS = {
    "transcript": "ChatTranscriptMixin",
    "sessions": "ChatSessionsMixin",
    "attachments": "ChatAttachmentsMixin",
    "dialogs": "ChatDialogsMixin",
    "conversation": "ChatConversationMixin",
    "lesson_flow": "ChatLessonFlowMixin",
    "memory": "ChatMemoryMixin",
    "providers": "ChatProvidersMixin",
    "commands": "ChatCommandsMixin",
    "reactions": "ChatReactionsMixin",
    "quality": "ChatQualityMixin",
}

#_methods die in MarwanaChat zelf thuishoren (UI-skelet)
EXPECTED_MAIN_METHODS = {
    "__init__", "_load_theme_config", "_save_chat_config", "_build",
    "_bind_shortcuts", "_handle_enter", "_handle_shift_enter",
    "_handle_escape", "_track_popup", "refresh_runtime", "mode_changed",
    "show_diagnostics", "_rebuild_ui", "_open_settings",
    "_forget_memory_from_settings", "_show_shortcuts_help", "close",
}

EXPECTED_TOTAL_METHODS = 147  # 145 + 2 G8.y AI-lescontent (_lesson_context_text, _lesson_ai_fill)


def _methods(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    out.append(m.name)
    return out


def test_main_file_below_target():
    n = len(MAIN.read_text(encoding="utf-8").splitlines())
    assert n < 2500, f"marwana_chat.py is {n} regels"


def test_all_mixins_present():
    for mod, cls in EXPECTED_MIXINS.items():
        p = PARTS / f"{mod}.py"
        assert p.exists(), f"ontbreekt {p}"
        tree = ast.parse(p.read_text(encoding="utf-8"))
        names = {n.name for n in tree.body
                 if isinstance(n, ast.ClassDef)}
        assert cls in names, f"{cls} niet in {p}"


def test_no_lost_or_duplicated_methods():
    all_names = []
    for f in [MAIN] + sorted(PARTS.glob("*.py")):
        if f.name == "__init__.py":
            continue
        all_names += _methods(f)
    assert len(all_names) == EXPECTED_TOTAL_METHODS, (
        f"{len(all_names)} methods gevonden, "
        f"verwacht {EXPECTED_TOTAL_METHODS}")
    assert len(set(all_names)) == len(all_names), "dubbele methoden"


def test_main_keeps_core_methods():
    names = set(_methods(MAIN))
    missing = EXPECTED_MAIN_METHODS - names
    assert not missing, f"kern-methoden weg uit main: {missing}"


def test_public_surface_intact():
    import apps.marwana_chat as mc
    for name in ("MarwanaChat", "open_marwana_chat", "THEMES",
                 "EMOJI_CATEGORIES", "DEFAULT_SHORTCUTS",
                 "SUPPORTED_FILE_TYPES", "MAX_FILE_SIZE",
                 "_read_text_file", "_quality_report_model",
                 "_task_metadata_section", "_quality_ai_review_status"):
        assert hasattr(mc, name), f"marwana_chat.{name} verdween"
    # mixin-methoden bereikbaar via de klasse
    for meth in ("send", "poll", "finish", "_lesson_workflow_step",
                 "_quality_worker", "_work_provider", "refresh_sessions",
                 "_open_emoji_picker", "_handle_slash_command",
                 "_toggle_reaction", "_maybe_compact"):
        assert hasattr(mc.MarwanaChat, meth), meth


def test_display_module_has_no_tk_dependency():
    src = DISPLAY.read_text(encoding="utf-8")
    for banned in ("customtkinter", "import tkinter", "CTk"):
        assert banned not in src, f"chat_display importeert Tk: {banned}"


def test_no_circular_imports():
    import importlib
    for mod in ["apps.marwana_chat"] + [
            f"apps.marwana_chat_parts.{p.stem}"
            for p in sorted(PARTS.glob("*.py")) if p.stem != "__init__"]:
        importlib.import_module(mod)


def test_mixin_methods_are_unmodified_moves():
    """Elke mixin-methode moet selfAls eerste arg hebben (conventie) —
    vangt per ongeluk verplaatste modulefuncties."""
    for p in sorted(PARTS.glob("*.py")):
        if p.stem == "__init__":
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for m in node.body:
                    if isinstance(m, ast.FunctionDef) \
                            and m.name != "__init__":
                        is_static = any(
                            isinstance(d, ast.Name)
                            and d.id == "staticmethod"
                            for d in m.decorator_list)
                        args = [a.arg for a in m.args.args]
                        if is_static:
                            continue
                        assert args and args[0] == "self", (
                            f"{p.name}:{m.name} mist self")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))

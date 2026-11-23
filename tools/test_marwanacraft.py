"""Headless regression checks for MarwanaCraft storage and registry visibility."""
from pathlib import Path
import os
import sys
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from apps.marwanacraft import game
from apps.marwanacraft import launcher
from core.app_registry import AppDefinition
from core.app_registry import AppRegistry


def main():
    with tempfile.TemporaryDirectory() as temporary:
        original_save = game.SAVE_FILE
        try:
            game.SAVE_FILE = Path(temporary) / "world.json"
            game.generate_world(seed=7)
            expected_blocks = dict(game.world)
            game.inventory[1] = 17
            game.player.x, game.player.y = 100, 100
            game.save_world()
            assert game.SAVE_FILE.exists()
            game.world = {}
            game.inventory[1] = 0
            game.load_world()
            assert game.world == expected_blocks
            assert game.inventory[1] == 17
        finally:
            game.SAVE_FILE = original_save
    hidden = AppDefinition("MarwanaCraft", "◆", "hidden", "Tools", lambda _app: None, hidden=True)
    assert hidden.hidden
    registry = AppRegistry(object())
    assert not any(item.name == "MarwanaCraft" for item in registry.search())
    assert registry.by_name("MarwanaCraft", include_hidden=True).hidden

    class Process:
        pid = 1234
        def poll(self): return None
    original_process, original_popen = launcher._process, launcher.subprocess.Popen
    original_messagebox = launcher.messagebox
    calls = []

    class _SilentMessagebox:
        @staticmethod
        def showinfo(*args, **kwargs):
            calls.append(("info", args))

        @staticmethod
        def showerror(*args, **kwargs):
            calls.append(("error", args))

    try:
        launcher._process = None
        launcher.subprocess.Popen = lambda command, **kwargs: (calls.append((command, kwargs)) or Process())
        # The "already running" path opens a modal tkinter dialog that would
        # block forever on a headless CI runner; stub it out.
        launcher.messagebox = _SilentMessagebox
        first = launcher.open_marwanacraft(None)
        second = launcher.open_marwanacraft(None)
        assert first is second and len(calls) == 2
        assert calls[0][0][0] == sys.executable
        assert calls[1][0] == "info"
    finally:
        launcher._process, launcher.subprocess.Popen, launcher.messagebox = (
            original_process, original_popen, original_messagebox)
    print("MarwanaCraft storage and hidden registry tests passed")


if __name__ == "__main__":
    main()

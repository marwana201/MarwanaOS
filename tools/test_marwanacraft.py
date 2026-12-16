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
            game.inventory_slots = {i: {} for i in range(game.INVENTORY_SIZE + 9)}
            game.inventory_slots[0][1] = 17
            crop_pos = (5, game._surface_y(5) - 1)
            game.crops = {crop_pos: 0.5}
            game.player.x, game.player.y = 100, 100
            game.save_world()
            assert game.SAVE_FILE.exists()
            expected_decor = dict(game.decorations)
            game.world = {}
            game.decorations = {}
            game.crops = {}
            game.inventory_slots = {i: {} for i in range(game.INVENTORY_SIZE + 9)}
            game.load_world()
            assert game.world == expected_blocks
            assert game.decorations == expected_decor
            assert game.get_inventory_count(1) == 17
            assert game.crops == {crop_pos: 0.5}
            # v1-bestand (zonder decorations/gems) moet blijven laden
            import json
            v1 = {
                "version": 1,
                "world": [[5, 30, 1], [5, 31, 2]],
                "inventory": {"1": 3},
                "player": [100, 100],
                "selected_slot": 0,
            }
            game.SAVE_FILE.write_text(json.dumps(v1), encoding="utf-8")
            game.world = {}
            game.decorations = {(9, 9): 1}
            assert game.load_world()
            assert game.world == {(5, 30): 1, (5, 31): 2}
            assert game.decorations == {}
            assert game.get_inventory_count(1) == 3
        finally:
            game.SAVE_FILE = original_save

    # Crafting uses the slot-based inventory and never relies on the removed
    # legacy ``inventory`` mapping.
    game.inventory_slots = {i: {} for i in range(game.INVENTORY_SIZE + 9)}
    assert not game.craft_item(-1)
    assert not game.craft_item(0)
    assert game.add_to_inventory(11, 9)
    gold_recipe = next(i for i, recipe in enumerate(game.CRAFTING_RECIPES)
                       if recipe["name"] == "Goud Blok")
    assert game.craft_item(gold_recipe)
    assert game.get_inventory_count(11) == 0
    assert game.get_inventory_count(19) == 1

    # Basisrecepten zijn zichtbaar in de gewone craftinglijst.
    game.inventory_slots = {i: {} for i in range(game.INVENTORY_SIZE + 9)}
    assert game.add_to_inventory(4, 10)
    chest_recipe = next(i for i, recipe in enumerate(game.CRAFTING_RECIPES)
                        if recipe["name"] == "Chest")
    door_recipe = next(i for i, recipe in enumerate(game.CRAFTING_RECIPES)
                       if recipe["name"] == "Deuren")
    assert game.craft_item(chest_recipe)
    assert game.craft_item(door_recipe)
    assert game.get_inventory_count(21) == 1
    assert game.get_inventory_count(26) == 2

    # Right-click gameplay calls this direct placement path; it must not need
    # the old context menu or mutate unrelated inventory slots.
    original_world = game.world
    original_selected_slot = game.selected_slot
    original_player = game.player.copy()
    try:
        game.world = {}
        game.inventory_slots = {i: {} for i in range(game.INVENTORY_SIZE + 9)}
        game.inventory_slots[0][2] = 1
        game.selected_slot = 0
        game.player.x, game.player.y = 4 * game.TILE, 5 * game.TILE
        assert game.place_block(5, 5)
        assert game.world[(5, 5)] == 2
        assert game.get_inventory_count(2) == 0
    finally:
        game.world = original_world
        game.selected_slot = original_selected_slot
        game.player.x, game.player.y = original_player.x, original_player.y

    # Planting and harvesting are separate from the terrain block, so a crop
    # never destroys its farmland on harvest.
    game.world = {(5, 6): 29}
    game.crops = {}
    game.inventory_slots = {i: {} for i in range(game.INVENTORY_SIZE + 9)}
    game.inventory_slots[0][27] = 1
    game.selected_slot = 0
    game.player.x, game.player.y = 4 * game.TILE, 5 * game.TILE
    assert game.place_block(5, 5)
    assert (5, 5) in game.crops
    game.crops[(5, 5)] = 1.0
    assert game.mine_block(5, 5)
    assert (5, 5) not in game.crops
    assert game.world[(5, 6)] == 29

    # Update Game Mode: close-flag detectie
    with tempfile.TemporaryDirectory() as temporary:
        flag = Path(temporary) / "close.flag"
        original_flag = game.CLOSE_FLAG
        try:
            game.CLOSE_FLAG = ""
            assert not game.close_requested()
            game.CLOSE_FLAG = str(flag)
            assert not game.close_requested()          # flag nog niet gezet
            flag.write_text("close")
            assert game.close_requested()
        finally:
            game.CLOSE_FLAG = original_flag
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

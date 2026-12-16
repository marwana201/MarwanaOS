"""MarwanaCraft — 2D block-avontuur (WP-MARWANACRAFT-UPDATE-MODE-01).

Klassieke Minecraft-achtige gameplay in pygame:
graven, bouwen, verzamelen, Terwijl de updater op de achtergrond werkt.

Update Game Mode:
    De updater zet MARWANACRAFT_UPDATE_MODE=1 en MARWANACRAFT_CLOSE_FLAG=<pad>.
    De game pollt de flag-file; bij existentie wordt de wereld opgeslagen
    en sluit de game netjes af. ESC of het venster-kruis doet hetzelfde.

Opslag: APP_DATA_DIR/MarwanaCraft/world.json (buiten de installatiemap —
overleeft updates). Formaat v2; v1-bestanden laden gewoon.
"""

import array
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path

import pygame

from core.config import APP_DATA_DIR

# =========================================================
# CONFIGURATIE
# =========================================================

SCREEN_WIDTH = 960
SCREEN_HEIGHT = 640
FPS = 60

TILE = 32
WORLD_WIDTH = 320
WORLD_HEIGHT = 100

PLAYER_WIDTH = 22
PLAYER_HEIGHT = 46

PLAYER_SPEED = 210
JUMP_STRENGTH = 430
GRAVITY = 1150
MAX_FALL_SPEED = 650

REACH = TILE * 5

SAVE_DIR = APP_DATA_DIR / "MarwanaCraft"
RECORDS_FILE = SAVE_DIR / "records.json"  # highscores van parkour/toren —
# apart van world.json zodat modi elkaars wereld nooit overschrijven.
SAVE_DIR.mkdir(parents=True, exist_ok=True)
SAVE_FILE = SAVE_DIR / "world.json"

# Update Game Mode: close-flag die de updater kan zetten (filesystem-IPC).
CLOSE_FLAG = os.environ.get("MARWANACRAFT_CLOSE_FLAG") or ""
UPDATE_MODE = os.environ.get("MARWANACRAFT_UPDATE_MODE") == "1"

AUTOSAVE_SECONDS = 30.0
DAY_LENGTH = 300.0          # seconden voor een volledige dagcyclus
GEM_MAX_ACTIVE = 4
GEM_SPAWN_SECONDS = 9.0

# pygame initialiseert alleen de gebruikte modules. pygame.init() probeert
# ook joystick/gamecontroller-hardware, wat op sommige Windows-machines
# oneindig kan hangen (bekende SDL2 joystick-enumeratie hang).
pygame.display.init()
pygame.font.init()
try:
    pygame.mixer.init(44100, -16, 1, 512)
    _AUDIO_OK = True
except pygame.error:
    _AUDIO_OK = False

screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("MarwanaCraft")
clock = pygame.time.Clock()

font = pygame.font.SysFont("Arial", 20, bold=True)
small_font = pygame.font.SysFont("Arial", 14)
title_font = pygame.font.SysFont("Arial", 38, bold=True)
big_font = pygame.font.SysFont("Arial", 56, bold=True)

# ---------------------------------------------------------
# KLEUREN
# ---------------------------------------------------------

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
SKY_DAY = (125, 190, 245)
SKY_DUSK = (240, 150, 90)
SKY_NIGHT = (18, 24, 48)
SUN = (255, 225, 100)
MOON = (220, 225, 240)

# ---------------------------------------------------------
# BLOKKEN
# ---------------------------------------------------------
# id -> naam, basis>Kleur en detail-stijl voor het surface-cache.

BLOCKS = {
    1:  {"name": "Gras",       "color": (100, 180, 65),  "style": "grass"},
    2:  {"name": "Aarde",      "color": (135, 88, 53),   "style": "dirt"},
    3:  {"name": "Steen",      "color": (125, 125, 125), "style": "stone"},
    4:  {"name": "Hout",       "color": (120, 82, 45),   "style": "wood"},
    5:  {"name": "Bladeren",   "color": (55, 135, 55),   "style": "leaves"},
    6:  {"name": "Glas",       "color": (170, 215, 235), "style": "glass"},
    7:  {"name": "Baksteen",   "color": (165, 90, 70),   "style": "brick"},
    8:  {"name": "Steenkool",  "color": (105, 105, 110), "style": "ore_coal"},
    9:  {"name": "Lamp",       "color": (255, 205, 90),  "style": "lamp"},
    10: {"name": "Zand",       "color": (220, 200, 140), "style": "sand"},
    11: {"name": "Goud",       "color": (235, 195, 50),  "style": "ore_gold"},
    12: {"name": "Ijzer",      "color": (185, 185, 195), "style": "ore_iron"},
    13: {"name": "Diamant",    "color": (60, 220, 220),  "style": "ore_diamond"},
    14: {"name": "Water",      "color": (60, 130, 230),  "style": "water"},
    15: {"name": "Lava",       "color": (230, 90, 30),   "style": "lava"},
    16: {"name": "Obsidiaan",  "color": (30, 20, 45),    "style": "obsidian"},
    17: {"name": "DiamandBlok", "color": (80, 240, 240),  "style": "diamond_block"},
    18: {"name": "Bed",        "color": (200, 80, 80),   "style": "bed"},
    19: {"name": "GoudBlok",   "color": (255, 220, 60),  "style": "gold_block"},
    20: {"name": "Sneeuw",     "color": (245, 250, 255), "style": "snow"},
    21: {"name": "Chest",     "color": (160, 100, 50),  "style": "chest"},
    22: {"name": "Zwaard",     "color": (180, 180, 190), "style": "sword"},
    23: {"name": "CraftingTable", "color": (139, 90, 43), "style": "crafting_table"},
    24: {"name": "Brood",      "color": (210, 180, 100), "style": "bread"},
    25: {"name": "Appel",      "color": (220, 60, 60),   "style": "apple"},
    26: {"name": "Deur",       "color": (145, 95, 48),   "style": "wood"},
    27: {"name": "Zaden",      "color": (105, 175, 55),  "style": "leaves"},
    28: {"name": "Tarwe",      "color": (235, 205, 70),  "style": "sand"},
    29: {"name": "Akkergrond", "color": (105, 70, 42),   "style": "dirt"},
    30: {"name": "Wateremmer", "color": (75, 155, 240),  "style": "water"},
    31: {"name": "Rauw vlees", "color": (190, 75, 65),   "style": "apple"},
    32: {"name": "Geroosterd vlees", "color": (145, 75, 40), "style": "bread"},
    33: {"name": "Steenblok", "color": (145, 145, 155), "style": "stone_brick"},
    34: {"name": "Plank",     "color": (175, 135, 80),  "style": "plank"},
    35: {"name": "Glowstone", "color": (255, 220, 120), "style": "glowstone"},
    36: {"name": "Trampoline","color": (80, 160, 220),  "style": "trampoline"},
    37: {"name": "Doornen",   "color": (115, 115, 120), "style": "spikes"},
    38: {"name": "Kopererts", "color": (195, 125, 75),  "style": "ore_copper"},
    39: {"name": "KoperBlok", "color": (230, 145, 85),  "style": "copper_block"},
    40: {"name": "Houten zwaard",   "color": (170, 120, 65),  "style": "sword_wood"},
    41: {"name": "IJzeren zwaard",   "color": (205, 205, 215), "style": "sword_iron"},
    42: {"name": "Gouden zwaard",    "color": (255, 225, 85),  "style": "sword_gold"},
    43: {"name": "Diamanten zwaard","color": (85, 245, 245),   "style": "sword_diamond"},
    44: {"name": "Appeltaart",     "color": (222, 175, 95),   "style": "bread"},
    45: {"name": "Kunstmest",      "color": (125, 165, 75),   "style": "leaves"},
    46: {"name": "Houten hek",     "color": (145, 105, 58),   "style": "fence"},
    47: {"name": "Houten vat",     "color": (155, 110, 58),   "style": "barrel"},
    48: {"name": "Kampvuur",       "color": (115, 72, 38),    "style": "campfire"},
    49: {"name": "Gouden appel",   "color": (255, 205, 70),   "style": "apple"},
    50: {"name": "Koekje",         "color": (222, 190, 130),  "style": "bread"},
    51: {"name": "Hooi baal",      "color": (218, 196, 95),   "style": "sand"},
    52: {"name": "Bord",           "color": (150, 105, 55),   "style": "wood"},
    53: {"name": "IJs",            "color": (170, 215, 240),  "style": "ice"},
    54: {"name": "Terracotta",     "color": (190, 105, 65),   "style": "brick"},
    55: {"name": "Beton",          "color": (140, 145, 150),  "style": "stone"},
    56: {"name": "Zandsteen",      "color": (216, 203, 160),  "style": "sand"},
    57: {"name": "Magma",          "color": (205, 70, 25),    "style": "lava"},
    58: {"name": "Steenmuur",      "color": (105, 108, 115),  "style": "stone"},
    59: {"name": "Compostvat",     "color": (105, 80, 50),    "style": "barrel"},
}

HOTBAR = list(range(1, 10))  # 9 slots voor hotbar
INVENTORY_SIZE = 27  # 27 slots voor main inventory

# Inventory systeem: dict {slot_index: {block_id: count}}
# slot 0-8 = hotbar, slot 9-35 = main inventory
inventory_slots = {i: {} for i in range(INVENTORY_SIZE + 9)}

# Geselecteerd item in hotbar (drag/click)
selected_slot = 0
held_item = None  # {block_id: count} voor drag & drop

# Chest opslag
chests = {}  # (x, y) -> {bid: count}
open_chest = None  # (x, y) van open chest
doors = {}  # (x, y) -> True = open (passable); ontbrekend/False = dicht
crops = {}  # (x, y) -> groeivoortgang in seconden; los van world-blokken
grass_regrow = {}  # (x, y) -> seconden tot gras-terugkeer (alleen survival)
composters = {}    # (x, y) -> organische items in compostvat (0-2)
play_time = 0.0  # cumulatieve speeltijd — stuurt de moeilijkheidsgraad
day_count = 1    # aantal gespeelde dagen (wrap van day_time)

# ---------------------------------------------------------
# SPELMODI: "survival" (avontuur), "parkour", "tower"
# ---------------------------------------------------------
game_mode = "survival"

# --- Parkour-state ---
pk_checkpoints = []   # [(x_px, y_px)] respawnpunten op volgorde
pk_cp_idx = 0         # index van het laatst bereikte checkpoint
pk_start_time = 0.0   # monotone clock bij mode-start
pk_finish_time = None # timestamp bij finish (None = nog bezig)
pk_movers = []        # [{x,y,w,dir,speed,minx,maxx,ox}] bewegende platforms
PK_KILL_Y = 78 * TILE # onder deze regel = terug naar checkpoint
PK_FINISH_X = 0       # x-grens van de finish (tile-coord)

# --- Toren-state ---
tw_lives = 3
tw_last_safe = None   # (x_px, y_px) laatste grond waar je veilig stond
tw_max_height = 0.0   # hoogste punt in tiles
tw_over = False       # game over / finish-scherm
tw_won = False        # de top gehaald?
tw_start_y = 0.0
tw_kill_y = 0         # pixel-y waaronder een val een leven kost
TW_FINISH = None      # (fx, fy, fw) tile-coords van het topplatform
TW_PLATS = []         # [(left, top_row, w)] toren-platforms (debug/test)
PK_COURSE = None      # {"segs","finish","movers"} parkour-course (debug/test)
pk_saws = []          # [{"x","y","dir","speed","minx","maxx","cd"}] zaag-bladen
pk_pendulums = []     # [{"px","py","ln","ang","av","cd"}] slinger-zagen
pk_zones = []               # [{"x0","x1","y0","y1"}] lage-gravitatie zones (px)
pk_combo = 0          # air-combo voor edelstenen
pk_flash_t = 0.0      # lightning-flash timer
pk_flash_a = 0.0      # flash alpha 0..1
pk_stars = 0          # sterren bij finish (1-3)
pk_par = 0.0          # par-time voor sterren
crumbling = []        # [{"tiles","bid","state","t"}] instortende platforms
tw_elevators = []     # [{"x","y","w","dir","speed","miny","maxy","oy"}] toren-lifts
# --- ARENA (golf-overleving) ---
arena_wave = 0         # huidige golf (1..ARENA_WAVES)
arena_phase = "fight"  # "fight" | "break"
arena_break_t = 0.0    # teller tussen golven
arena_queue = []      # typen nog te spawnen
arena_spawn_t = 0.0   # teller tot volgende spawn
arena_over = False    # game over (dood)
arena_won = False     # alle 10 golven overleefd
ARENA_WAVES = 10
ARENA_BOUNDS = (4, 6, 24, 20)   # (x0, y_top, x1, y_floor) tile-coords
arena_lives = 3        # deaths die je kunt overleven
# --- RUNNER (endless-hardloop) ---
runner_dist = 0.0      # afstand in tiles
runner_speed = 0.0     # px/s, loopt op
RUNNER_BASE_SPEED = 215.0
RUNNER_MAX_SPEED = 360.0
RUNNER_GROUND_Y = 76   # tile-rij van de grondbovenkant
RUNNER_KILL_Y = 95 * TILE
runner_gen_x = 0       # volgende te genereren tile-kolom
runner_safe_until = 0  # geen gat voor deze kolom (keten-gaten guard)
runner_obs = []        # [{"x","y","w","h"}] obstakel-rects in px
runner_over = False
# --- DOELWIT (target rush) ---
dt_score = 0           # hits
dt_lives = 3           # missers
dt_targets = []        # [{"x","y","r","t","max_t","vx","vy"}] px-coords
dt_spawn_t = 0.0
dt_last_hit = -99.0    # tijd van laatste hit (combo)
dt_combo = 0
dt_over = False
TW_BASE_Y = 0         #(socket) y-tegel van de torenvloer
grav_scale = 1.0      # 1.0 normaal, ~0.45 in lage-gravitatie zones


def _load_records():
    """Highscores van de extramodi — bestand mag ontbreken of corrupt zijn."""
    try:
        import json
        if RECORDS_FILE.exists():
            data = json.loads(RECORDS_FILE.read_text(encoding="utf-8"))
            return {"parkour_best": data.get("parkour_best"),
                    "tower_best": float(data.get("tower_best", 0.0))}
    except (OSError, ValueError):
        pass
    return {"parkour_best": None, "tower_best": 0.0}


def _save_records(records):
    try:
        import json
        RECORDS_FILE.parent.mkdir(parents=True, exist_ok=True)
        RECORDS_FILE.write_text(json.dumps(records), encoding="utf-8")
    except OSError:
        pass


RECORDS = _load_records()


def get_inventory_count(block_id):
    """Totaal aantal van een blok in alle inventory slots + item in hand."""
    total = 0
    for slot in inventory_slots.values():
        total += slot.get(block_id, 0)
    if held_item:
        total += held_item.get(block_id, 0)
    return total


def add_to_inventory(block_id, count=1):
    """Voeg item toe aan eerste beschikbare slot."""
    for slot in inventory_slots.values():
        if block_id in slot:
            slot[block_id] += count
            if slot[block_id] <= 0:
                del slot[block_id]
            return True
    # Nieuw slot
    for slot in inventory_slots.values():
        if not slot:
            slot[block_id] = count
            return True
    return False  # inventory vol


def remove_from_inventory(block_id, count=1):
    """Verwijder item uit inventory (eerst uit de hand, dan de slots)."""
    global held_item
    remaining = count
    if held_item and held_item.get(block_id, 0) > 0:
        take = min(held_item[block_id], remaining)
        held_item[block_id] -= take
        remaining -= take
        if held_item[block_id] <= 0:
            held_item = None
    for slot in inventory_slots.values():
        if block_id in slot:
            if slot[block_id] >= remaining:
                slot[block_id] -= remaining
                if slot[block_id] <= 0:
                    del slot[block_id]
                return True
            else:
                remaining -= slot[block_id]
                del slot[block_id]
    return False

selected_slot = 0

# ---------------------------------------------------------
# WERELD
# ---------------------------------------------------------

world = {}        # (x, y) -> block id (alleen solide blokken)
decorations = {}  # (x, y) -> decor-type (1 flower-rood, 2 flower-geel, 3 grass-tuft)


def _surface_y(x):
    """Eerste world-y van het aardoppervlak (gras) op kolom x."""
    for y in range(WORLD_HEIGHT):
        if world.get((x, y)) == 1:
            return y
    return WORLD_HEIGHT - 1


def generate_world(seed=None):
    """Genereert een nieuwe wereld: heuvels, grotten, ertsen, bomen, decor."""

    global world, decorations
    rng = random.Random(seed)
    world = {}
    decorations = {}

    ground_height = 27

    # Biomes schalen mee met de wereldgrootte.
    forest_end = WORLD_WIDTH // 3
    desert_start = (WORLD_WIDTH * 2) // 3
    def get_biome(x):
        if x < forest_end:
            return "forest"
        elif x < desert_start:
            return "normal"
        else:
            return "desert"

    # Terrein genereren (heuvels, valleien, bergkick)
    for x in range(WORLD_WIDTH):
        biome = get_biome(x)
        # afwisselende dynamiek: kleine rol(bewegingen) met af en toe een
        # sprong — berg of dal — zodat de wereld niet een vlak lint is.
        step = rng.choice([-2, -1, -1, 0, 0, 0, 1, 1, 2])
        if rng.random() < 0.07:
            step += rng.choice([-3, 3])
        ground_height += step
        ground_height = max(17, min(37, ground_height))

        # Biome-specifieke oppervlak
        if biome == "forest":
            surface_block = 1  # gras
        elif biome == "desert":
            surface_block = 10  # zand
            ground_height = max(23, ground_height)  # woestijn wat vlakker
        else:
            surface_block = 1

        # Sneeuwkap op de hoogste punten (niet in de woestijn)
        if biome != "desert" and ground_height <= 20:
            surface_block = 20

        for y in range(ground_height, WORLD_HEIGHT):
            if y == ground_height:
                block = surface_block
            elif y < ground_height + 4:
                block = 2 if biome != "desert" else 10
            else:
                block = 3
            world[(x, y)] = block

    # Vijvers in forest/normal: ondiepe waterplekken met zandbodem.
    for _ in range(14):
        cx = rng.randint(8, WORLD_WIDTH - 9)
        if get_biome(cx) == "desert":
            continue
        w = rng.randint(3, 5)
        for dx in range(-w, w + 1):
            sx = cx + dx
            sy = _surface_y(sx)
            top = (sx, sy - 1)
            if top[1] < 1 or top in world:
                continue
            world[top] = 14            # wateroppervlak
            bottom = (sx, sy - 2)
            if bottom[1] >= 1 and bottom not in world:
                world[bottom] = 10     # zandbodem onder de poel

    # Grotten: willekeurige gewelven onder het oppervlak
    for _ in range(26):
        cx = rng.randint(4, WORLD_WIDTH - 5)
        cy = rng.randint(24, WORLD_HEIGHT - 8)
        rx = rng.randint(2, 5)
        ry = rng.randint(1, 3)
        for dx in range(-rx, rx + 1):
            for dy in range(-ry, ry + 1):
                if (dx * dx) / (rx * rx) + (dy * dy) / (ry * ry) <= 1.0:
                    pos = (cx + dx, cy + dy)
                    if pos[1] > _surface_y(cx + dx) + 3 and pos[1] < WORLD_HEIGHT - 1:
                        world.pop(pos, None)

    # Ertsen: steenkool, goud, ijzer, diamant in de diepte
    for _ in range(60):
        x = rng.randint(2, WORLD_WIDTH - 3)
        y = rng.randint(30, WORLD_HEIGHT - 3)
        if world.get((x, y)) == 3 and rng.random() < 0.6:
            world[(x, y)] = 8
            for _nb in range(rng.randint(0, 2)):
                nx, ny = x + rng.choice([-1, 1]), y + rng.choice([-1, 0, 1])
                if world.get((nx, ny)) == 3:
                    world[(nx, ny)] = 8

    # Goud (dieper dan steenkool)
    for _ in range(40):
        x = rng.randint(2, WORLD_WIDTH - 3)
        y = rng.randint(35, WORLD_HEIGHT - 3)
        if world.get((x, y)) == 3 and rng.random() < 0.5:
            world[(x, y)] = 11
            for _nb in range(rng.randint(0, 2)):
                nx, ny = x + rng.choice([-1, 1]), y + rng.choice([-1, 0, 1])
                if world.get((nx, ny)) == 3:
                    world[(nx, ny)] = 11

    # Ijzer (middelmatige diepte)
    for _ in range(50):
        x = rng.randint(2, WORLD_WIDTH - 3)
        y = rng.randint(25, WORLD_HEIGHT - 3)
        if world.get((x, y)) == 3 and rng.random() < 0.55:
            world[(x, y)] = 12
            for _nb in range(rng.randint(0, 2)):
                nx, ny = x + rng.choice([-1, 1]), y + rng.choice([-1, 0, 1])
                if world.get((nx, ny)) == 3:
                    world[(nx, ny)] = 12

    # Diamant (zeer diep, zeldzaam)
    for _ in range(15):
        x = rng.randint(2, WORLD_WIDTH - 3)
        y = rng.randint(45, WORLD_HEIGHT - 3)
        if world.get((x, y)) == 3 and rng.random() < 0.4:
            world[(x, y)] = 13
            for _nb in range(rng.randint(0, 1)):
                nx, ny = x + rng.choice([-1, 1]), y + rng.choice([-1, 0, 1])
                if world.get((nx, ny)) == 3:
                    world[(nx, ny)] = 13

    # Kopererts (ondiep — tussen ijzer en steenkool in)
    for _ in range(45):
        x = rng.randint(2, WORLD_WIDTH - 3)
        y = rng.randint(22, 45)
        if world.get((x, y)) == 3 and rng.random() < 0.55:
            world[(x, y)] = 38
            for _nb in range(rng.randint(0, 2)):
                nx, ny = x + rng.choice([-1, 1]), y + rng.choice([-1, 0, 1])
                if world.get((nx, ny)) == 3:
                    world[(nx, ny)] = 38

    # Lava meren in de diepte
    for _ in range(5):
        cx = rng.randint(5, WORLD_WIDTH - 6)
        cy = rng.randint(40, WORLD_HEIGHT - 5)
        rx = rng.randint(3, 6)
        ry = rng.randint(2, 4)
        for dx in range(-rx, rx + 1):
            for dy in range(-ry, ry + 1):
                if (dx * dx) / (rx * rx) + (dy * dy) / (ry * ry) <= 1.0:
                    pos = (cx + dx, cy + dy)
                    if pos[1] > _surface_y(cx + dx) + 8 and pos[1] < WORLD_HEIGHT - 2:
                        world[pos] = 15

    # Bomen (dense in forest, sporadisch in de normale zone)
    for x in range(5, desert_start):
        if world.get((x, _surface_y(x))) != 1:
            continue
        chance = 0.08 if x < forest_end else 0.025
        if rng.random() > chance:
            continue
        ground = _surface_y(x)
        tree_height = rng.randint(3, 5)
        top = ground - tree_height
        for i in range(1, tree_height + 1):
            if top + i >= 0:
                world[(x, top + i)] = 4
        for dx in range(-2, 3):
            for dy in range(-2, 2):
                pos = (x + dx, top + dy)
                if pos not in world and 0 <= pos[1] < WORLD_HEIGHT:
                    world[pos] = 5

        # Appels in bomen (random kans)
        if rng.random() < 0.3:
            for _ in range(rng.randint(1, 3)):
                dx = rng.randint(-2, 2)
                dy = rng.randint(-2, 2)
                pos = (x + dx, top + dy)
                if pos not in world and 0 <= pos[1] < WORLD_HEIGHT:
                    decorations[pos] = 4  # 4 = apple

    # Cactussen in woestijn
    for x in range(desert_start, WORLD_WIDTH - 5):
        if rng.random() > 0.06:
            continue
        if world.get((x, _surface_y(x))) != 10:
            continue
        ground = _surface_y(x)
        cactus_height = rng.randint(2, 4)
        for i in range(cactus_height):
            if ground - 1 - i >= 0:
                world[(x, ground - 1 - i)] = 7  # baksteen als cactus
        # Armen
        if cactus_height >= 3 and rng.random() < 0.5:
            arm_y = ground - 2
            if rng.random() < 0.5:
                world[(x - 1, arm_y)] = 7
            else:
                world[(x + 1, arm_y)] = 7

    # Decoratie op gras: bloemetjes en gras-plukjes
    for x in range(2, WORLD_WIDTH - 2):
        sy = _surface_y(x)
        if world.get((x, sy)) != 1:
            continue
        air = (x, sy - 1)
        if air in world or air in decorations:
            continue
        r = rng.random()
        if r < 0.06:
            decorations[air] = rng.choice([1, 2])
        elif r < 0.16:
            decorations[air] = 3


generate_world()

# ---------------------------------------------------------
# BLOCK-SURFACES (voorgedefinieerd — snel en mooi)
# ---------------------------------------------------------

def _make_surface(bid):
    """Render één blok-type naar een TILE×TILE surface met detail."""
    style = BLOCKS[bid]["style"]
    base = BLOCKS[bid]["color"]
    surf = pygame.Surface((TILE, TILE))
    rng = random.Random(bid * 977)

    def shade(c, f):
        return tuple(max(0, min(255, int(v * f))) for v in c)

    if style == "glass":
        surf.fill((200, 230, 245, 110))
        surf.set_colorkey((0, 0, 0), pygame.RLEACCEL)
        # doorzichtige tint via alfa-laag
        tint = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        tint.fill((190, 225, 245, 120))
        surf.blit(tint, (0, 0))
    else:
        surf.fill(base)

    dark = shade(base, 0.72)
    light = shade(base, 1.18)

    if style == "grass":
        pygame.draw.rect(surf, light, (0, 0, TILE, 7))
        pygame.draw.rect(surf, dark, (0, TILE - 4, TILE, 4))
        for _ in range(9):
            x, y = rng.randrange(TILE), 8 + rng.randrange(TILE - 12)
            pygame.draw.rect(surf, shade(base, 0.85), (x, y, 3, 2))
        # Gras straatjes
        for _ in range(5):
            gx = rng.randrange(TILE)
            gy = rng.randrange(6)
            pygame.draw.line(surf, shade(base, 0.75), (gx, gy), (gx + 2, gy - 3), 1)
    elif style == "dirt":
        for _ in range(12):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pygame.draw.rect(surf, dark if rng.random() < 0.5 else light,
                             (x, y, 3 + rng.randrange(3), 2 + rng.randrange(3)))
    elif style == "stone":
        pygame.draw.line(surf, dark, (6, 8), (14, 20), 1)
        pygame.draw.line(surf, dark, (20, 26), (10, 30), 1)
        pygame.draw.rect(surf, light, (8, 6, 8, 5))
        pygame.draw.rect(surf, dark, (18, 18, 9, 6))
    elif style == "wood":
        for gx in (7, 16, 25):
            pygame.draw.line(surf, dark, (gx, 0), (gx, TILE), 2)
        pygame.draw.line(surf, light, (9, 0), (9, TILE), 1)
        pygame.draw.rect(surf, dark, (0, 0, TILE, 3))
        pygame.draw.rect(surf, dark, (0, TILE - 3, TILE, 3))
    elif style == "leaves":
        for _ in range(14):
            x, y = rng.randrange(TILE - 3), rng.randrange(TILE - 3)
            pygame.draw.rect(surf, dark if rng.random() < 0.6 else light,
                             (x, y, 4, 4))
        pygame.draw.rect(surf, dark, (0, 0, TILE, TILE), 1)
    elif style == "glass":
        pass  # tint staat al op de surface
        pygame.draw.rect(surf, (230, 245, 252, 200), (0, 0, TILE, 2))
        pygame.draw.line(surf, (240, 250, 255, 220), (4, TILE - 4), (14, 4), 2)
    elif style == "brick":
        mortar = (90, 60, 50)
        pygame.draw.rect(surf, mortar, (0, 0, TILE, TILE))
        for row in range(4):
            y = row * 8
            off = 8 if row % 2 else 0
            for col in range(-1, 4):
                x = col * 16 + off
                pygame.draw.rect(surf, base, (x + 1, y + 1, 14, 6))
                pygame.draw.rect(surf, shade(base, 1.15), (x + 1, y + 1, 14, 2))
    elif style == "ore_coal":
        # stone-basis met koolstof-klontjes
        stone = pygame.Surface((TILE, TILE))
        stone.blit(_make_surface(3), (0, 0))
        surf.blit(stone, (0, 0))
        for _ in range(6):
            x, y = rng.randrange(TILE - 5), rng.randrange(TILE - 5)
            pygame.draw.circle(surf, (35, 35, 40), (x + 2, y + 2), 3)
            pygame.draw.circle(surf, (70, 70, 78), (x + 1, y + 1), 1)
    elif style == "lamp":
        glow = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        pygame.draw.circle(glow, (255, 220, 120, 220), (TILE // 2, TILE // 2), 11)
        pygame.draw.circle(glow, (255, 245, 200, 255), (TILE // 2, TILE // 2), 6)
        surf.blit(glow, (0, 0))
        pygame.draw.rect(surf, dark, (0, 0, TILE, TILE), 1)
    elif style == "sand":
        for _ in range(10):
            x, y = rng.randrange(TILE - 3), rng.randrange(TILE - 3)
            pygame.draw.rect(surf, light if rng.random() < 0.5 else dark,
                             (x, y, 3, 2))
    elif style == "ore_gold":
        stone = pygame.Surface((TILE, TILE))
        stone.blit(_make_surface(3), (0, 0))
        surf.blit(stone, (0, 0))
        for _ in range(5):
            x, y = rng.randrange(TILE - 5), rng.randrange(TILE - 5)
            pygame.draw.circle(surf, (255, 215, 50), (x + 2, y + 2), 3)
            pygame.draw.circle(surf, (255, 240, 150), (x + 1, y + 1), 1)
    elif style == "ore_iron":
        stone = pygame.Surface((TILE, TILE))
        stone.blit(_make_surface(3), (0, 0))
        surf.blit(stone, (0, 0))
        for _ in range(6):
            x, y = rng.randrange(TILE - 5), rng.randrange(TILE - 5)
            pygame.draw.rect(surf, (160, 160, 170), (x, y, 4, 3))
    elif style == "ore_diamond":
        stone = pygame.Surface((TILE, TILE))
        stone.blit(_make_surface(3), (0, 0))
        surf.blit(stone, (0, 0))
        for _ in range(4):
            x, y = rng.randrange(TILE - 6), rng.randrange(TILE - 6)
            pts = [(x, y - 3), (x + 3, y), (x, y + 3), (x - 3, y)]
            pygame.draw.polygon(surf, (50, 200, 210), pts)
            pygame.draw.polygon(surf, (100, 240, 250), pts, 1)
    elif style == "water":
        surf.fill((60, 130, 230, 150))
        surf.set_colorkey((0, 0, 0), pygame.RLEACCEL)
        tint = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        tint.fill((70, 140, 240, 130))
        surf.blit(tint, (0, 0))
        for _ in range(5):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pygame.draw.line(surf, (180, 220, 255, 100), (x, y), (x + 6, y - 2), 1)
    elif style == "lava":
        surf.fill((230, 90, 30, 180))
        surf.set_colorkey((0, 0, 0), pygame.RLEACCEL)
        tint = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        tint.fill((240, 100, 40, 160))
        surf.blit(tint, (0, 0))
        for _ in range(6):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pygame.draw.circle(surf, (255, 200, 80, 200), (x, y), 2)
    elif style == "obsidian":
        surf.fill((30, 20, 45))
        for _ in range(8):
            x, y = rng.randrange(TILE - 3), rng.randrange(TILE - 3)
            pygame.draw.rect(surf, (45, 35, 60) if rng.random() < 0.5 else (20, 15, 30),
                             (x, y, 3, 2))
        pygame.draw.rect(surf, (60, 50, 75), (0, 0, TILE, TILE), 1)
    elif style == "diamond_block":
        surf.fill((80, 240, 240))
        for _ in range(9):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pts = [(x, y - 2), (x + 2, y), (x, y + 2), (x - 2, y)]
            pygame.draw.polygon(surf, (120, 255, 255), pts)
        pygame.draw.rect(surf, (40, 180, 180), (0, 0, TILE, TILE), 2)
    elif style == "bed":
        surf.fill((200, 80, 80))
        pygame.draw.rect(surf, (180, 70, 70), (0, 0, TILE, 6))
        pygame.draw.rect(surf, (230, 220, 240), (0, 6, TILE, TILE - 6))
        pygame.draw.line(surf, (220, 210, 230), (8, 10), (8, TILE - 4), 2)
        pygame.draw.line(surf, (220, 210, 230), (16, 10), (16, TILE - 4), 2)
        pygame.draw.line(surf, (220, 210, 230), (24, 10), (24, TILE - 4), 2)
    elif style == "gold_block":
        surf.fill((255, 220, 60))
        for _ in range(7):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pygame.draw.rect(surf, (255, 240, 150) if rng.random() < 0.5 else (230, 200, 40),
                             (x, y, 4, 3))
        pygame.draw.rect(surf, (200, 170, 30), (0, 0, TILE, TILE), 2)
    elif style == "snow":
        surf.fill((245, 250, 255))
        for _ in range(12):
            x, y = rng.randrange(TILE - 3), rng.randrange(TILE - 3)
            pygame.draw.circle(surf, (255, 255, 255), (x, y), 1)
        pygame.draw.rect(surf, (220, 230, 240), (0, 0, TILE, TILE), 1)
    elif style == "chest":
        surf.fill((160, 100, 50))
        pygame.draw.rect(surf, (130, 80, 40), (0, 0, TILE, 4))
        pygame.draw.rect(surf, (130, 80, 40), (0, TILE - 4, TILE, 4))
        pygame.draw.rect(surf, (120, 70, 35), (0, 0, TILE, TILE), 2)
        # Slot
        pygame.draw.rect(surf, (200, 160, 60), (TILE // 2 - 3, TILE // 2 - 4, 6, 8))
        pygame.draw.circle(surf, (200, 160, 60), (TILE // 2, TILE // 2), 2)
    elif style == "sword":
        surf.fill((220, 220, 230))
        # Zwaard lemmet
        pygame.draw.polygon(surf, (180, 180, 200), [(14, 4), (18, 4), (20, 20), (16, 28), (12, 20)])
        pygame.draw.polygon(surf, (140, 140, 160), [(14, 4), (18, 4), (20, 20), (16, 28), (12, 20)], 1)
        # Handvat
        pygame.draw.rect(surf, (100, 60, 40), (14, 20, 4, 8))
        pygame.draw.rect(surf, (60, 30, 20), (14, 20, 4, 8), 1)
        # Kruisbeschermer
        pygame.draw.rect(surf, (200, 180, 50), (13, 18, 6, 2))
        pygame.draw.rect(surf, (150, 130, 30), (13, 18, 6, 2), 1)
    elif style == "crafting_table":
        surf.fill((139, 90, 43))
        # Hout textuur
        for _ in range(8):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pygame.draw.rect(surf, shade(base, 0.85) if rng.random() < 0.5 else shade(base, 1.15),
                             (x, y, 3, 2))
        # Werkblad
        pygame.draw.rect(surf, (160, 110, 60), (4, 8, TILE - 8, TILE - 12))
        pygame.draw.rect(surf, (120, 80, 40), (4, 8, TILE - 8, TILE - 12), 2)
        # Hamer icoon
        pygame.draw.rect(surf, (100, 60, 40), (TILE // 2 - 8, TILE // 2 - 10, 16, 4))
        pygame.draw.rect(surf, (120, 80, 50), (TILE // 2 - 8, TILE // 2 - 10, 16, 4), 1)
        pygame.draw.rect(surf, (140, 100, 60), (TILE // 2 - 3, TILE // 2 - 6, 6, 8))
    elif style == "bread":
        surf.fill((210, 180, 100))
        # Korst boven
        pygame.draw.rect(surf, (180, 150, 80), (2, 2, TILE - 4, 4))
        pygame.draw.rect(surf, (180, 150, 80), (2, 2, TILE - 4, 4), 1)
        # Textuur
        for _ in range(6):
            x, y = rng.randrange(4, TILE - 6), rng.randrange(6, TILE - 6)
            pygame.draw.circle(surf, (190, 160, 90), (x, y), 2)
    elif style == "apple":
        surf.fill((220, 60, 60))
        # Appel vorm
        pygame.draw.circle(surf, (200, 50, 50), (TILE // 2, TILE // 2), TILE // 2 - 2)
        pygame.draw.circle(surf, (180, 40, 40), (TILE // 2, TILE // 2), TILE // 2 - 2, 2)
        # Stengel
        pygame.draw.rect(surf, (60, 100, 40), (TILE // 2 - 1, 2, 3, 4))
        # Blad
        pygame.draw.ellipse(surf, (60, 140, 50), (TILE // 2 + 4, 6, 8, 6))
        pygame.draw.ellipse(surf, (60, 140, 50), (TILE // 2 + 4, 6, 8, 6), 1)
    elif style == "stone_brick":
        mortar = shade(base, 0.55)
        pygame.draw.rect(surf, mortar, (0, 0, TILE, TILE))
        for row in range(4):
            y = row * 8
            off = 8 if row % 2 else 0
            for col in range(-1, 4):
                x = col * 16 + off
                pygame.draw.rect(surf, base, (x + 1, y + 1, 14, 6))
                pygame.draw.rect(surf, light, (x + 1, y + 1, 14, 2))
    elif style == "plank":
        for py in range(4):
            y = py * 8
            pygame.draw.rect(surf, shade(base, 0.8), (0, y, TILE, 7))
            pygame.draw.line(surf, dark, (0, y + 7), (TILE, y + 7), 1)
        for _ in range(6):
            x = rng.randrange(TILE)
            y = rng.randrange(4) * 8 + rng.randrange(2, 6)
            pygame.draw.line(surf, dark, (x, y), (x + 5, y), 1)
    elif style == "glowstone":
        for _ in range(10):
            x, y = rng.randrange(TILE - 5), rng.randrange(TILE - 5)
            pygame.draw.circle(surf, (255, 240, 160) if rng.random() < 0.5 else (255, 200, 90),
                               (x, y), 3)
        pygame.draw.rect(surf, (200, 150, 60), (0, 0, TILE, TILE), 1)
    elif style == "trampoline":
        surf.fill((60, 60, 70))
        pygame.draw.rect(surf, base, (0, 0, TILE, TILE), 2)
        # gerekte-mat
        for i in range(4):
            y = 4 + i * 8
            pygame.draw.line(surf, (220, 230, 240), (6, y), (TILE - 6, y), 2)
            pygame.draw.line(surf, (160, 170, 185), (6, y + 2), (TILE - 6, y + 2), 1)
    elif style == "spikes":
        pygame.draw.rect(surf, (70, 70, 78), (0, TILE - 10, TILE, 10))
        for i in range(6):
            x = i * 6 + 1
            pygame.draw.polygon(surf, (170, 175, 185),
                                [(x, TILE - 10), (x + 3, TILE - 26), (x + 6, TILE - 10)])
            pygame.draw.polygon(surf, (210, 215, 225),
                                [(x + 1, TILE - 12), (x + 3, TILE - 24), (x + 5, TILE - 12)])
    elif style == "ore_copper":
        stone = pygame.Surface((TILE, TILE))
        stone.blit(_make_surface(3), (0, 0))
        surf.blit(stone, (0, 0))
        for _ in range(6):
            x, y = rng.randrange(TILE - 5), rng.randrange(TILE - 5)
            pygame.draw.circle(surf, (200, 120, 60), (x + 2, y + 2), 3)
            pygame.draw.circle(surf, (240, 170, 110), (x + 1, y + 1), 1)
    elif style == "copper_block":
        surf.fill((230, 145, 85))
        for _ in range(8):
            x, y = rng.randrange(TILE - 4), rng.randrange(TILE - 4)
            pygame.draw.rect(surf, (245, 175, 115) if rng.random() < 0.5 else (200, 115, 60),
                             (x, y, 4, 3))
        pygame.draw.rect(surf, (160, 95, 45), (0, 0, TILE, TILE), 2)
    elif style in ("sword_wood", "sword_iron", "sword_gold", "sword_diamond"):
        blade = {"sword_wood": (175, 125, 70), "sword_iron": (190, 195, 205),
                 "sword_gold": (255, 215, 70),
                 "sword_diamond": (90, 240, 245)}[style]
        guard = {"sword_wood": (110, 75, 40), "sword_iron": (140, 140, 150),
                 "sword_gold": (190, 150, 40),
                 "sword_diamond": (60, 190, 195)}[style]
        surf.fill((225, 225, 235))
        pygame.draw.polygon(surf, blade, [(14, 4), (18, 4), (20, 20), (16, 28), (12, 20)])
        pygame.draw.polygon(surf, shade(blade, 0.75), [(14, 4), (18, 4), (20, 20), (16, 28), (12, 20)], 1)
        pygame.draw.rect(surf, (100, 60, 40), (14, 20, 4, 8))
        pygame.draw.rect(surf, guard, (13, 18, 6, 2))
        pygame.draw.rect(surf, guard, (13, 18, 6, 2), 1)
    elif style == "fence":
        # horizontale planken met open plekken — hek-look
        for yy in (8, 18, 26):
            pygame.draw.rect(surf, shade(base, 0.85), (2, yy, TILE - 4, 5))
            pygame.draw.rect(surf, dark, (2, yy, TILE - 4, 5), 1)
        pygame.draw.rect(surf, shade(base, 0.7), (13, 0, 6, TILE))
        pygame.draw.rect(surf, dark, (13, 0, 6, TILE), 1)
    elif style == "barrel":
        # vat: verticale duigen + metalen banden
        for xx in (6, 14, 22):
            pygame.draw.line(surf, dark, (xx, 2), (xx, TILE - 2), 2)
        for yy in (6, TILE - 8):
            pygame.draw.rect(surf, (95, 95, 105), (2, yy, TILE - 4, 4))
        pygame.draw.rect(surf, light, (4, 3, TILE - 8, 3))
    elif style == "campfire":
        # houtstapel met vlammetjes
        pygame.draw.rect(surf, shade(base, 0.6), (0, TILE - 10, TILE, 10))
        for i, (fx, fy, fr) in enumerate(((10, 12, 6), (18, 8, 7), (25, 14, 5))):
            pygame.draw.circle(surf, (240, 140, 40), (fx, fy), fr)
            pygame.draw.circle(surf, (255, 220, 90), (fx, fy), max(2, fr - 3))
    elif style == "ice":
        pygame.draw.line(surf, (225, 242, 252), (4, 22), (13, 9), 2)
        pygame.draw.line(surf, (225, 242, 252), (19, 29), (15, 15), 2)
        pygame.draw.rect(surf, (242, 250, 255), (7, 4, 9, 3))

    # subtiel randje voor diepte
    if style not in ("glass", "water", "lava"):
        pygame.draw.rect(surf, dark, (0, 0, TILE, TILE), 1)
    return surf


BLOCK_SURFACES = {bid: _make_surface(bid) for bid in BLOCKS}

# Open-deur: doors/deur"] horizontaal open Registers — semi-transparant
# planken zodat je ziet dat hij doordringbaar is.
DOOR_OPEN_SURFACE = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
DOOR_OPEN_SURFACE.fill((165, 115, 65, 110))
for _i in range(3):
    pygame.draw.line(DOOR_OPEN_SURFACE, (125, 85, 45, 170),
                     (_i * 12 + 2, TILE - 2), (_i * 12 + 14, 2), 3)

# decor-sprites (klein, op het gras-blok)
DECOR_SURFACES = {}
for _kind, _col in ((1, (220, 60, 60)), (2, (255, 220, 60)), (3, (90, 160, 70)), (4, (220, 60, 60))):
    s = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    if _kind == 3:
        for i in range(3):
            pygame.draw.line(s, _col, (14 + i * 4, TILE - 2),
                             (12 + i * 5, TILE - 10 - (i % 2) * 3), 2)
    elif _kind == 4:  # Apple
        pygame.draw.circle(s, (200, 50, 50), (TILE // 2, TILE // 2), 6)
        pygame.draw.circle(s, (180, 40, 40), (TILE // 2, TILE // 2), 6, 1)
        pygame.draw.rect(s, (60, 100, 40), (TILE // 2 - 1, TILE // 2 - 4, 3, 4))
    else:
        pygame.draw.line(s, (60, 120, 50), (16, TILE - 2), (16, TILE - 12), 2)
        pygame.draw.circle(s, _col, (16, TILE - 14), 4)
        pygame.draw.circle(s, WHITE, (15, TILE - 15), 1)
    DECOR_SURFACES[_kind] = s

# lamp-glow (radiaal, voor de nacht)
GLOW_SURFACE = None


def _make_glow():
    global GLOW_SURFACE
    if GLOW_SURFACE is None:
        s = pygame.Surface((TILE * 3, TILE * 3), pygame.SRCALPHA)
        for r in range(TILE * 3 // 2, 0, -2):
            a = int(90 * (1 - r / (TILE * 1.5)))
            pygame.draw.circle(s, (255, 210, 110, max(0, a)),
                               (TILE * 3 // 2, TILE * 3 // 2), r)
        GLOW_SURFACE = s
    return GLOW_SURFACE


# ---------------------------------------------------------
# AUDIO (procedural — geen externe bestanden)
# ---------------------------------------------------------

_sfx = {}


def _tone(freq, ms=90, vol=0.25, slide=0.0):
    """Synthesizeer een korte piep als pygame.mixer.Sound (16-bit mono)."""
    if not _AUDIO_OK:
        return None
    rate = 22050
    n = int(rate * ms / 1000)
    samples = array.array("h")
    for i in range(n):
        t = i / rate
        f = freq * (1 + slide * t)
        env = 1 - (i / n)
        samples.append(int(32767 * vol * env * math.sin(2 * math.pi * f * t)))
    try:
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except pygame.error:
        return None


def _init_sfx():
    global _sfx
    if _sfx or not _AUDIO_OK:
        return
    _sfx = {
        "jump": _tone(300, 110, 0.18, 0.8),
        "mine": _tone(160, 70, 0.22, -0.4),
        "place": _tone(220, 60, 0.2, -0.2),
        "gem": _tone(880, 140, 0.2, 0.6),
        "hurt": _tone(120, 200, 0.25, -0.5),
        "click": _tone(600, 40, 0.12),
    }
    _sfx = {k: v for k, v in _sfx.items() if v is not None}


def sfx(name):
    s = _sfx.get(name)
    if s is not None:
        try:
            s.play()
        except pygame.error:
            pass


_init_sfx()

# ---------------------------------------------------------
# SPELER
# ---------------------------------------------------------

player = pygame.Rect(100, 100, PLAYER_WIDTH, PLAYER_HEIGHT)

velocity_x = 0.0
velocity_y = 0.0
on_ground = False
facing = 1
walk_phase = 0.0
coyote_time = 0.0  # Coyote time: korte tijd na het verlaten van de grond

# Health systeem
max_health = 10
health = 10
health_regen_timer = 0.0
invulnerable_timer = 0.0
eating_timer = 0.0  # Timer voor eten animatie

# Crafting recepten
CRAFTING_RECIPES = [
    {"name": "Chest", "input": {4: 4}, "output": 21, "output_count": 1},
    {"name": "Deuren", "input": {4: 6}, "output": 26, "output_count": 2},
    {"name": "Crafting Table", "input": {4: 4}, "output": 23, "output_count": 1},
    {"name": "Akkergrond", "input": {2: 1}, "output": 29, "output_count": 1},
    {"name": "Brood", "input": {28: 3}, "output": 24, "output_count": 1},
    {"name": "Wateremmer", "input": {14: 1}, "output": 30, "output_count": 1},
    {"name": "Geroosterd vlees", "input": {31: 1, 15: 1}, "output": 32, "output_count": 1},
    {"name": "Goud Blok", "input": {11: 9}, "output": 19, "output_count": 1},
    {"name": "Diamand Blok", "input": {13: 9}, "output": 17, "output_count": 1},
    {"name": "Obsidiaan", "input": {15: 1, 14: 1}, "output": 16, "output_count": 1},
    {"name": "Lamp", "input": {4: 1, 8: 1}, "output": 9, "output_count": 1},
    {"name": "Zwaard", "input": {4: 2, 3: 2}, "output": 22, "output_count": 1},
    {"name": "IJzeren zwaard", "input": {12: 3, 4: 1}, "output": 41, "output_count": 1},
    {"name": "Gouden zwaard", "input": {11: 3, 4: 1}, "output": 42, "output_count": 1},
    {"name": "Diamanten zwaard", "input": {13: 3, 4: 1}, "output": 43, "output_count": 1},
    {"name": "Steenblok", "input": {3: 4}, "output": 33, "output_count": 1},
    {"name": "Plank", "input": {4: 1}, "output": 34, "output_count": 4},
    {"name": "Glowstone", "input": {6: 2, 8: 2}, "output": 35, "output_count": 1},
    {"name": "Trampoline", "input": {4: 4, 10: 2}, "output": 36, "output_count": 1},
    {"name": "Doornen", "input": {3: 3, 4: 2}, "output": 37, "output_count": 2},
    {"name": "KoperBlok", "input": {38: 9}, "output": 39, "output_count": 1},
    {"name": "Deur (plank)", "input": {34: 6}, "output": 26, "output_count": 2},
]

# 3x3 Crafting recepten (voor crafting table)
# Let op: patronen zijn dichte rechthoeken (geen 0-gaten). Grotere patronen
# worden eerst getest — een 1x1 "Plank" mag een 2x2 "Chest" niet overschaduwen.
CRAFTING_TABLE_RECIPES = [
    {"name": "Goud Blok", "pattern": [[11, 11, 11], [11, 11, 11], [11, 11, 11]], "output": 19, "output_count": 1},
    {"name": "Diamand Blok", "pattern": [[13, 13, 13], [13, 13, 13], [13, 13, 13]], "output": 17, "output_count": 1},
    {"name": "KoperBlok", "pattern": [[38, 38, 38], [38, 38, 38], [38, 38, 38]], "output": 39, "output_count": 1},
    {"name": "Glowstone", "pattern": [[6, 6, 6], [6, 8, 6], [6, 6, 6]], "output": 35, "output_count": 1},
    {"name": "Doornen", "pattern": [[3, 3, 3], [4, 4, 4], [4, 4, 4]], "output": 37, "output_count": 2},
    {"name": "Trampoline", "pattern": [[4, 4, 4], [10, 10, 10], [4, 4, 4]], "output": 36, "output_count": 1},
    {"name": "Chest", "pattern": [[4, 4], [4, 4]], "output": 21, "output_count": 1},
    {"name": "Steenblok", "pattern": [[3, 3], [3, 3]], "output": 33, "output_count": 1},
    {"name": "Akkergrond", "pattern": [[2, 2], [2, 2]], "output": 29, "output_count": 4},
    {"name": "Lamp", "pattern": [[8, 4], [4, 8]], "output": 9, "output_count": 1},
    {"name": "Brood", "pattern": [[28, 28, 28]], "output": 24, "output_count": 1},
    {"name": "Plank", "pattern": [[4]], "output": 34, "output_count": 4},
    {"name": "Houten zwaard", "pattern": [[34], [34], [4]], "output": 40, "output_count": 1},
    {"name": "Appeltaart", "pattern": [[25, 28, 25], [28, 24, 28]], "output": 44, "output_count": 1},
    {"name": "Kunstmest", "pattern": [[5, 5], [28, 28]], "output": 45, "output_count": 2},
    {"name": "Houten hek", "pattern": [[34, 34, 34]], "output": 46, "output_count": 3},
    {"name": "Houten vat", "pattern": [[34, 34], [34, 34]], "output": 47, "output_count": 1},
    {"name": "Kampvuur", "pattern": [[4, 8, 4], [4, 4, 4]], "output": 48, "output_count": 1},
    {"name": "Zaden", "pattern": [[28]], "output": 27, "output_count": 3},
    {"name": "Baksteen", "pattern": [[3, 3, 3], [3, 3, 3]], "output": 7, "output_count": 8},
    {"name": "Glas", "pattern": [[10, 10, 10], [15, 15, 15]], "output": 6, "output_count": 6},
    {"name": "Gouden appel", "pattern": [[11, 25]], "output": 49, "output_count": 1},
    {"name": "Koekje", "pattern": [[28, 28], [28, 28]], "output": 50, "output_count": 2},
    {"name": "IJzeren zwaard", "pattern": [[12, 12, 12], [4, 4, 4]], "output": 41, "output_count": 1},
    {"name": "Gouden zwaard", "pattern": [[11, 11, 11], [4, 4, 4]], "output": 42, "output_count": 1},
    {"name": "Diamanten zwaard", "pattern": [[13, 13, 13], [4, 4, 4]], "output": 43, "output_count": 1},
    {"name": "Zwaard", "pattern": [[34, 34, 34], [3, 3, 3]], "output": 22, "output_count": 1},
    {"name": "Deur", "pattern": [[4, 4, 4], [4, 4, 4]], "output": 26, "output_count": 2},
    {"name": "Wateremmer", "pattern": [[7, 7], [14, 14]], "output": 30, "output_count": 1},
    {"name": "Obsidiaan", "pattern": [[15, 15], [14, 14]], "output": 16, "output_count": 2},
    {"name": "Bed", "pattern": [[34, 34, 34], [4, 4, 4]], "output": 18, "output_count": 1},
    {"name": "Hooi baal", "pattern": [[28, 28, 28], [28, 28, 28], [28, 28, 28]], "output": 51, "output_count": 1},
    {"name": "Bord", "pattern": [[34], [34]], "output": 52, "output_count": 2},
    {"name": "IJs", "pattern": [[20, 20], [14, 14]], "output": 53, "output_count": 4},
    {"name": "Terracotta", "pattern": [[7, 10], [7, 10]], "output": 54, "output_count": 4},
    {"name": "Beton", "pattern": [[10, 10, 10], [3, 3, 3]], "output": 55, "output_count": 8},
    {"name": "Zandsteen", "pattern": [[10, 10], [10, 10]], "output": 56, "output_count": 2},
    {"name": "Magma", "pattern": [[15, 3], [15, 3]], "output": 57, "output_count": 2},
    {"name": "Steenmuur", "pattern": [[3, 3, 3]], "output": 58, "output_count": 3},
    {"name": "Compostvat", "pattern": [[34, 5], [34, 5]], "output": 59, "output_count": 1},
]

# Achievements
ACHIEVEMENTS = {
    "first_gem": {"name": "Eerste Edelsteen", "desc": "Verzamel je eerste edelsteen", "unlocked": False},
    "gem_collector": {"name": "Edelsteen Verzamelaar", "desc": "Verzamel 10 edelstenen", "unlocked": False},
    "mob_killer": {"name": "Mob Jager", "desc": "Dood 5 mobs", "unlocked": False},
    "crafter": {"name": "Bouwmeester", "desc": "Craft je eerste item", "unlocked": False},
    "miner": {"name": "Delfstof Zoeker", "desc": "Mijn 100 blokken", "unlocked": False},
    "boss_killer": {"name": "Boss Jager", "desc": "Versla de Destruction Lord", "unlocked": False},
    "swordsman": {"name": "Wapensmid", "desc": "Craft een zwaard", "unlocked": False},
    "harvest": {"name": "Eerste Oogst", "desc": "Oogst rijpe tarwe", "unlocked": False},
    "doorman": {"name": "Deurbel", "desc": "Open of sluit een deur", "unlocked": False},
    "trampoline": {"name": "Lucht Springen", "desc": "Stuit op een trampoline", "unlocked": False},
    "delver": {"name": "Diepteduiker", "desc": "Raak diepte onder de helft van de wereld", "unlocked": False},
}
_achievement_queue = []  # achievements om te tonen
_mobs_killed = 0
_blocks_mined = 0

# Update Game Mode: sluiten-sequentie (save + statusmelding) zodra de
# updater de close-flag zet — de game blijft ~1.2s staan zodat de
# speler ziet dat zijn wereld veilig wordt opgeslagen.
_update_closing = False
_update_closing_since = 0.0

# ---------------------------------------------------------
# BEGELEIDE TUTORIAL
# ---------------------------------------------------------
# tutorial_flags: sessie-vlaggen voor stappen die niet uit de wereld of
# inventaris af te leiden zijn (table crafts, planting, eten, ...).
tutorial_flags = set()
tutorial_done = False  # alle stappen afgerond → checklist blijft op ✓

# Elke stap: (sleutel, tekst, klaar-check). De check draait elke frame —
# houd hem goedkoop (flags of inventaris-tellingen, geen world-scan).
TUTORIAL_STEPS = [
    ("mine5", "Mijn 5 blokken — linkermuisklik op grond of stone",
     lambda: _blocks_mined >= 5),
    ("wood4", "Verzamel 4 Hout (bruine stamblokken)",
     lambda: get_inventory_count(4) >= 4),
    ("table_craft", "Craft een Crafting Table in het 2x2-menu (ESC)",
     lambda: "table_crafted" in tutorial_flags),
    ("table_place", "Plaats de table en druk F erop",
     lambda: "table_placed" in tutorial_flags),
    ("table_use", "Maak iets in de 3x3-table — bv. Plank of een Chest",
     lambda: "table_used" in tutorial_flags),
    ("farm", "Plant Zaden op gras of akkergrond en oogst de tarwe",
     lambda: "farm_done" in tutorial_flags),
    ("food", "Eet met Q — Brood heb je van 3 Tarwe",
     lambda: "ate" in tutorial_flags),
    ("sword", "Smeed een Zwaard in de table (stijlen + erts)",
     lambda: any(get_inventory_count(b) > 0 for b in WEAPON_DAMAGE)),
    ("door", "Zet een Deur en open hem met F of rechtsklik",
     lambda: "door_used" in tutorial_flags),
    ("gem", "Vind een fonkelende edelsteen",
     lambda: gems_collected > 0),
]


def tutorial_progress():
    """(aantal_klaar, volgende_stap_of_None)."""
    done = 0
    nxt = None
    for key, text, check in TUTORIAL_STEPS:
        try:
            ok = bool(check())
        except Exception:
            ok = False
        if ok:
            done += 1
        elif nxt is None:
            nxt = (key, text)
    return done, nxt

# ---------------------------------------------------------
# CAMERA
# ---------------------------------------------------------

camera_x = 0.0
camera_y = 0.0


def update_camera(dt):
    """Laat de camera vloeiend de speler volgen."""

    global camera_x, camera_y

    target_x = player.centerx - SCREEN_WIDTH / 2
    target_y = player.centery - SCREEN_HEIGHT / 2

    # Runner is oneindig: de camera mag oneindig verachter/meeverGEN
    # volgen zonder de WORLD_WIDTH-grens van de survival-wereld.
    max_x = (WORLD_WIDTH * TILE - SCREEN_WIDTH) if game_mode != "runner" \
        else float("inf")
    max_y = max(0, WORLD_HEIGHT * TILE - SCREEN_HEIGHT)

    target_x = max(0, min(target_x, max_x))
    target_y = max(0, min(target_y, max_y))

    smoothness = 1 - math.exp(-8 * dt)

    camera_x += (target_x - camera_x) * smoothness
    camera_y += (target_y - camera_y) * smoothness


# ---------------------------------------------------------
# COLLISION DETECTION
# ---------------------------------------------------------

def get_collisions(rect):
    """Zoekt alle blokken die een rechthoek overlappen."""

    collisions = []

    left = max(0, rect.left // TILE)
    # Runner genereert tiles voorbij WORLD_WIDTH — daar moet de botsing
    # gewoon blijven werken. Voor andere modi blijft de wereld begrensd.
    right = min((WORLD_WIDTH - 1) if game_mode != "runner" else 1 << 30,
                rect.right // TILE)

    top = max(0, rect.top // TILE)
    bottom = min(WORLD_HEIGHT - 1, rect.bottom // TILE)

    for x in range(left, right + 1):
        for y in range(top, bottom + 1):

            bid = world.get((x, y))
            if bid is None:
                continue
            # Water en lava zijn doordringbaar (je valt er doorheen);
            # een open deur laat je simply doorlopen.
            if bid in (14, 15):
                continue
            if bid == 26 and doors.get((x, y)):
                continue

            block_rect = pygame.Rect(
                x * TILE, y * TILE, TILE, TILE
            )

            if rect.colliderect(block_rect):
                collisions.append(block_rect)

    return collisions


def move_player(dx, dy):
    """Verplaatst de speler en verwerkt botsingen per as."""

    global velocity_x, velocity_y, on_ground, coyote_time

    player.x += round(dx)

    for block in get_collisions(player):
        if dx > 0:
            player.right = block.left
        elif dx < 0:
            player.left = block.right

    player.y += round(dy)

    # Check of speler op de grond staat (coyote time)
    feet_rect = pygame.Rect(player.left + 2, player.bottom, PLAYER_WIDTH - 4, 2)
    on_ground_this_frame = False
    for block in get_collisions(feet_rect):
        on_ground_this_frame = True
        break

    if on_ground_this_frame:
        on_ground = True
        coyote_time = 0.1  # Reset coyote time
    else:
        coyote_time -= 0.016  # Coyote time loopt af (1 frame op 60fps)
        if coyote_time <= 0:
            on_ground = False

    for block in get_collisions(player):
        if dy > 0:
            player.bottom = block.top
            velocity_y = 0
            on_ground = True
            coyote_time = 0.1
        elif dy < 0:
            player.top = block.bottom
            velocity_y = 0

    player.left = max(0, player.left)
    # Runner is oneindig — geen rechter-grens. Andere modi wel.
    if game_mode != "runner":
        player.right = min(WORLD_WIDTH * TILE, player.right)

    if player.bottom >= WORLD_HEIGHT * TILE:
        player.bottom = WORLD_HEIGHT * TILE
        velocity_y = 0
        on_ground = True
        coyote_time = 0.1


# ---------------------------------------------------------
# BLOKKEN
# ---------------------------------------------------------

def get_mouse_block():
    mouse_x, mouse_y = pygame.mouse.get_pos()
    world_x = mouse_x + camera_x
    world_y = mouse_y + camera_y
    return (int(world_x // TILE), int(world_y // TILE))


def in_reach(x, y):
    center_x = x * TILE + TILE / 2
    center_y = y * TILE + TILE / 2
    distance = math.hypot(
        player.centerx - center_x,
        player.centery - center_y,
    )
    return distance <= REACH


def mine_block(x, y):
    # Rijpe gewassen oogsten zonder de grond eronder te breken.
    if (x, y) in crops:
        growth = crops[(x, y)]
        if growth >= 1.0:
            crops.pop((x, y), None)
            add_to_inventory(28, 1 + (1 if random.random() < 0.35 else 0))
            add_to_inventory(27, 1)
            tutorial_flags.add("farm_done")
            check_achievement("harvest", True)
            sfx("gem")
            return True
        return False
    # Check boss eerst
    mx, my = get_mouse_block()
    mouse_world_x = mx * TILE + TILE // 2
    mouse_world_y = my * TILE + TILE // 2

    dmg = weapon_damage(get_selected_block())
    if boss is not None:
        dist = math.hypot(boss["x"] - mouse_world_x, boss["y"] - mouse_world_y)
        if dist < 45 and in_reach(mx, my):
            boss["hp"] -= dmg
            spawn_debris(boss["x"], boss["y"], (255, 100, 100), 8)
            sfx("mine")
            return True

    # Check mobs
    for mob in mobs:
        dist = math.hypot(mob["x"] - mouse_world_x, mob["y"] - mouse_world_y)
        if dist < 30 and in_reach(mx, my):
            mob["hp"] -= dmg
            spawn_debris(mob["x"], mob["y"], (200, 100, 100), 5)
            sfx("mine")
            if mob["hp"] <= 0:
                mobs.remove(mob)
                spawn_debris(mob["x"], mob["y"], (100, 200, 100), 12)
                if mob.get("passive"):
                    add_to_inventory(31, 1)
                sfx("gem")
                global _mobs_killed
                _mobs_killed += 1
                check_achievement("mob_killer", _mobs_killed >= 5)
            return True

    pos = (x, y)
    if pos not in world or not in_reach(x, y) or y >= WORLD_HEIGHT - 1:
        return False
    block = world.pop(pos)
    # Bijbehorende state opruimen: een deur verliest zijn open/dicht-status,
    # een chest geeft zijn inhoud terug aan de inventaris (best effort).
    if block == 26:
        doors.pop(pos, None)
    elif block == 59:
        composters.pop(pos, None)
    elif block in (21, 47):
        chest_inv = chests.pop(pos, None)
        if chest_inv:
            for c_bid, c_count in chest_inv.items():
                if c_count > 0:
                    add_to_inventory(c_bid, c_count)
    add_to_inventory(block, 1)
    if block == 1:
        # Gras:allonAlmost-always seeds; watinstances deliveren ook aarde
        # zodat je akkergrond (en daarmee de boerderij-keten) kunt starten.
        r = random.random()
        if r < 0.55:
            add_to_inventory(27, 1 + (1 if random.random() < 0.2 else 0))
        elif r < 0.80:
            add_to_inventory(2, 1)
        # Gemynd gras groeit na 1–2.5 min terug (update_grass_regrow).
        grass_regrow[pos] = random.uniform(60.0, 150.0)
    spawn_debris(x * TILE + TILE // 2, y * TILE + TILE // 2,
                 BLOCKS[block]["color"], 8)
    sfx("mine")
    global _blocks_mined
    _blocks_mined += 1
    check_achievement("miner", _blocks_mined >= 100)
    return True


def get_selected_block():
    """Haal het geselecteerde blok uit de hotbar."""
    slot_items = inventory_slots[selected_slot]
    if slot_items:
        return list(slot_items.keys())[0]
    return None


def place_block(x, y):
    pos = (x, y)
    if not (0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT - 1):
        return False
    if pos in world or not in_reach(x, y):
        return False
    block = get_selected_block()
    if block is None or block in (30, 45):
        return False  # wateremmer is een tool, kunstmest geen blok
    # Zaden plant je op gras of akkergrond, niet als los blok. De crop is
    # bewust aparte data: bestaande wereldblokken en saves blijven compatibel.
    below = world.get((x, y + 1))
    if block == 27 and below in (1, 29) and pos not in crops:
        if remove_from_inventory(27, 1):
            crops[pos] = 0.0
            sfx("place")
            return True
        return False
    if get_inventory_count(block) <= 0:
        return False
    block_rect = pygame.Rect(x * TILE, y * TILE, TILE, TILE)
    if player.colliderect(block_rect):
        return False
    world[pos] = block
    remove_from_inventory(block, 1)
    spawn_debris(x * TILE + TILE // 2, y * TILE + TILE // 2,
                 BLOCKS[block]["color"], 4)
    sfx("place")

    # Bed functionaliteit
    if block == 18:
        sleep_in_bed()

    # Chest / vat functionaliteit
    if block in (21, 47):
        chests[pos] = {}

    # Crafting table function
    if block == 23:
        tutorial_flags.add("table_placed")

    return True


def use_bucket(x, y):
    """Wateremmer (30): rechtermuisklik schept water of place een bron.
    Oneindig herbruikbaar — een vaardigheidsitem, geen verbruiksgoed."""
    if world.get((x, y)) == 14:
        world.pop((x, y), None)
        spawn_debris(x * TILE + TILE // 2, y * TILE + TILE // 2,
                     BLOCKS[14]["color"], 6)
        sfx("mine")
        return True
    # Plaats een waterbron in een leeg blok met een_dragbare floor eronder.
    if (x, y) not in world:
        below = world.get((x, y + 1))
        if below is not None and below not in (14, 15):
            world[(x, y)] = 14
            spawn_debris(x * TILE + TILE // 2, y * TILE + TILE // 2,
                         BLOCKS[14]["color"], 4)
            sfx("place")
            return True
    return False


def _cook_meat(x, y):
    """Kampvuur (48): RMB met rauw vlees (31) garen het tot 32."""
    if get_selected_block() != 31 or get_inventory_count(31) <= 0:
        return False
    remove_from_inventory(31, 1)
    add_to_inventory(32, 1)
    spawn_debris(x * TILE + TILE // 2, y * TILE + TILE // 2,
                 BLOCKS[32]["color"], 6)
    sfx("gem")
    return True


def _compost(x, y):
    """Compostvat (59): RMB met organisch materiaal (bladeren, zaden,
    tarwe, rauw vlees). Elke 3 items leveren 1 kunstmest (45) op."""
    sel = get_selected_block()
    if sel not in (5, 27, 28, 31) or get_inventory_count(sel) <= 0:
        return False
    remove_from_inventory(sel, 1)
    n = composters.get((x, y), 0) + 1
    if n >= 3:
        composters.pop((x, y), None)
        add_to_inventory(45, 1)
        spawn_debris(x * TILE + TILE // 2, y * TILE - 8,
                     BLOCKS[45]["color"], 8)
        sfx("gem")
    else:
        composters[(x, y)] = n
        spawn_debris(x * TILE + TILE // 2, y * TILE - 8,
                     BLOCKS[sel]["color"], 4)
        sfx("place")
    return True


def _fertilize_crop(x, y):
    """Kunstmest (45): RMB op een gewas versnelct de groei met +40%."""
    if (x, y) not in crops or get_inventory_count(45) <= 0:
        return False
    remove_from_inventory(45, 1)
    crops[(x, y)] = min(1.0, crops[(x, y)] + 0.4)
    spawn_debris(x * TILE + TILE // 2, y * TILE - 6,
                 BLOCKS[45]["color"], 5)
    sfx("place")
    return True


def sleep_in_bed():
    """Skip naar ochtend en herstel health."""
    global day_time, health
    if _darkness() > 0.3:  # alleen 's nachts
        day_time = 0.35  # ochtend
        health = max_health
        sfx("gem")  # geluidseffect als feedback


# ---------------------------------------------------------
# DEUR / FLUIDEN / VALSCHADE / MOEILIJKHEID
# ---------------------------------------------------------

def toggle_door(x, y):
    """Open/dicht een deurblok (26). Retourneert True bij succes."""
    if world.get((x, y)) != 26:
        return False
    doors[(x, y)] = not doors.get((x, y), False)
    tutorial_flags.add("door_used")
    check_achievement("doorman", True)
    sfx("place")
    return True


def _player_tiles():
    """Set van world-tegelcoördinaten die de spelerrect overlapt."""
    left = max(0, int(player.left // TILE))
    right = min(WORLD_WIDTH - 1, int(player.right // TILE))
    top = max(0, int(player.top // TILE))
    bottom = min(WORLD_HEIGHT - 1, int(player.bottom // TILE))
    return ((x, y) for x in range(left, right + 1)
            for y in range(top, bottom + 1))


def fluid_at_player(bid):
    """True als het.bid-vloeistofblok (14 water / 15 lava) de speler raakt."""
    return any(world.get(pos) == bid for pos in _player_tiles())


def feet_block():
    """Blok direct onder de voeten (waar de speler op staat)."""
    cx = int(player.centerx // TILE)
    cy = int(player.bottom // TILE)
    return world.get((cx, cy))


# Valschade: pas bij meer dan 4 blokken (~128px) — kleine sprongen en
# afstapjes doen nooit pijn. Daarboven lopen de tiers op tot 4 damage.
FALL_SAFE_PX = TILE * 4      # ≤4 tegels vallen = veilig
FALL_TIERS = ((TILE * 7, 1), (TILE * 10, 2), (TILE * 13, 3), (10 ** 9, 4))

_fall_peak_y = None  # hoogste player.y sinds de sprong/het lopen
_bounce_grace = False  # landing ná een trampoline-stuiter is val-vrij


def _apply_landing(fall_px):
    """Verwerkt een landing: trampoline stuitert, water dempt, verder valt
    de val-afhankelijk van de valafstand."""
    global _fall_peak_y, _bounce_grace, velocity_y
    below = feet_block()
    if below == 36:  # trampoline — oneindig stuiteren, nooit val-schade
        velocity_y = -JUMP_STRENGTH * 1.7
        on_ground_reset()
        _fall_peak_y = None
        _bounce_grace = True
        check_achievement("trampoline", True)
        spawn_debris(player.centerx, player.bottom, (120, 200, 255), 10)
        sfx("jump")
        return
    _fall_peak_y = None
    if _bounce_grace:
        _bounce_grace = False
        return
    if fluid_at_player(14):  # waterlanding: geen val-schade
        return
    if fall_px <= FALL_SAFE_PX:
        return
    for limit, dmg in FALL_TIERS:
        if fall_px <= limit:
            if dmg:
                take_damage(dmg)
                spawn_debris(player.centerx, player.bottom, (200, 200, 200), 6)
            return


def on_ground_reset():
    """Kleine helper: zet de_ground vlaggen na een externally gestarte sprong."""
    global on_ground, coyote_time
    on_ground = False
    coyote_time = 0.0


# --- Moeilijkheidsgraad: hoe langer je speelt, hoe zwaarder de mobs ---
DIFFICULTY_FULL_SECONDS = 1500.0   # 25 min tot maximale moeilijkheid


def difficulty():
    """0.0 (start, heel makkelijk) → 1.0 (na 25 min, fel lastiger)."""
    return min(1.0, play_time / DIFFICULTY_FULL_SECONDS)


def mob_contact_damage():
    """Contactscha van een mob op de speler. Eerste 90s: grip-grace (0)."""
    if play_time < 90.0:
        return 0
    return 1 + int(difficulty() * 2)   # 1 → 3


def boss_contact_damage():
    return 2 + int(difficulty() * 3)   # 2 → 5


def mob_hp_bonus():
    return int(difficulty() * 2)       # +0 → +2 hp per mob


def mob_speed_scale():
    return 1.0 + 0.30 * difficulty()


def mob_spawn_interval():
    """Secunden tussen spawn-pogingen; krimpt naarmate de tijd vordert."""
    return MOB_SPAWN_SECONDS * (1.0 - 0.40 * difficulty())


def depth_darkness():
    """Extra duisternis naarmate je dieper under de grond komt (0..1).
    Boven het oppervlak is het 0; onderin de wereld nadert het 1."""
    deep_start = int(WORLD_HEIGHT * 0.45)
    cam_ty = int(camera_y // TILE)
    if cam_ty <= deep_start:
        return 0.0
    span = max(1, WORLD_HEIGHT - deep_start)
    frac = min(1.0, (cam_ty - deep_start) / span)
    return frac * 0.55  # max ~55% extra dimming in de diepste laag


# ---------------------------------------------------------
# DEBRIS-PARTIKELS
# ---------------------------------------------------------

particles = []


def spawn_debris(wx, wy, color, count=8):
    for _ in range(count):
        if len(particles) > 300:
            particles.pop(0)
        particles.append({
            "x": wx + random.uniform(-8, 8),
            "y": wy + random.uniform(-8, 8),
            "vx": random.uniform(-90, 90),
            "vy": random.uniform(-160, -20),
            "life": random.uniform(0.4, 0.8),
            "color": color,
        })


def update_particles(dt):
    for p in particles:
        p["x"] += p["vx"] * dt
        p["y"] += p["vy"] * dt
        p["vy"] += 700 * dt
        p["life"] -= dt
    particles[:] = [p for p in particles if p["life"] > 0]


# ---------------------------------------------------------
# EDELSTENEN (verzamel-objecten)
# ---------------------------------------------------------

gems = []           # {"x","y","phase"} in world-pixels
_gem_spawn_timer = 0.0
gems_collected = 0


# ---------------------------------------------------------
# MOBS (vijanden)
# ---------------------------------------------------------

mobs = []           # {"type","x","y","vx","vy","hp","phase","max_hp"}
_mob_spawn_timer = 0.0
MOB_SPAWN_SECONDS = 15.0
MOB_MAX_ACTIVE = 6
ANIMAL_MAX_ACTIVE = 5
arrows = []         # skelet-pijlen: {"x","y","vx","vy","life"}
_crop_growth_timer = 0.0
hunger = 10.0
boss = None         # {"x","y","vx","vy","hp","max_hp","phase","name"}
_boss_spawn_score = 0


def spawn_mob():
    if len(mobs) >= MOB_MAX_ACTIVE:
        return
    # Nacht maakt monsters veel waarschijnlijker. Overdag kunnen ze alleen
    # in echte ondergrondse luchtkamers verschijnen (caves/tunnels).
    dark = _darkness()
    cave = dark < 0.35 and random.random() < 0.55
    if cave:
        x = random.randint(3 * TILE, (WORLD_WIDTH - 3) * TILE)
        tx = int(x // TILE)
        surface = _surface_y(tx)
        air = [ty for ty in range(surface + 3, WORLD_HEIGHT - 2)
               if (tx, ty) not in world and (tx, ty + 1) in world]
        if not air:
            return
        y = min(air) * TILE - 4
    else:
        if dark < 0.12 and random.random() > 0.10:
            return
        x = random.randint(3 * TILE, (WORLD_WIDTH - 3) * TILE)
        y = _gem_surface_y(x)
    if (int(x // TILE), int(y // TILE)) in world:
        return
    mob_type = random.choice(["zombie", "slime", "spider", "skeleton", "creeper", "bat"])
    hp_base = {"zombie": 3, "slime": 2, "spider": 2, "skeleton": 2,
               "creeper": 4, "bat": 1}[mob_type]
    max_hp = hp_base + mob_hp_bonus()
    mobs.append({
        "type": mob_type,
        "x": x,
        "y": y,
        "vx": 0,
        "vy": 0,
        "hp": max_hp,
        "max_hp": max_hp,
        "phase": random.uniform(0, 6.28),
        "shoot_t": random.uniform(1.0, 2.0),   # skelet: volgende pijlsalve
        "hop_t": random.uniform(0.5, 1.5),     # slime: volgende sprong
        "fuse": -1.0,                          # creeper: ontploffingsteller (<0 = rust)
        "wander_t": random.uniform(1.0, 3.0),  # dieren: volgende loopkeuze
    })


def spawn_animal():
    """Schaars passief dier op een grasoppervlak; levert voedsel bij verslaan."""
    if sum(1 for m in mobs if m.get("passive")) >= ANIMAL_MAX_ACTIVE:
        return
    x = random.randint(5 * TILE, (WORLD_WIDTH - 5) * TILE)
    tx = int(x // TILE)
    if world.get((tx, _surface_y(tx))) != 1:
        return
    y = _gem_surface_y(x)
    mobs.append({"type": random.choice(["sheep", "cow", "pig", "chicken", "rabbit", "parrot"]),
                 "x": x, "y": y,
                 "vx": random.choice([-18, 18]), "vy": 0, "hp": 2,
                 "max_hp": 2, "phase": random.uniform(0, 6.28), "passive": True,
                 "wander_t": random.uniform(0.5, 2.5)})


def spawn_boss():
    global boss, _boss_spawn_score
    if boss is not None:
        return
    if _boss_spawn_score < 100:
        return

    x = random.randint(5 * TILE, (WORLD_WIDTH - 5) * TILE)
    y = _gem_surface_y(x)

    boss = {
        "x": x,
        "y": y,
        "vx": 0,
        "vy": 0,
        "hp": 50,
        "max_hp": 50,
        "phase": 0,
        "name": "Destruction Lord",
    }
    _boss_spawn_score = 0
    sfx("gem")  # boss spawn geluid


def update_mobs(dt):
    global _mob_spawn_timer, _boss_spawn_score
    update_arrows(dt)
    _mob_spawn_timer -= dt
    # Random-spawn van vijanden/dieren/boss is survival-only; de arena
    # stuurt zijn eigen golf-queue (_arena_spawn_one).
    if game_mode == "survival" and _mob_spawn_timer <= 0:
        _mob_spawn_timer = mob_spawn_interval()
        spawn_mob()
        if _darkness() < 0.2 and random.random() < 0.45:
            spawn_animal()
        _boss_spawn_score += 1
        spawn_boss()

    keep = []
    px, py = player.centerx, player.centery

    # Snapshot: take_damage kan _respawn()-triggeren die mobs.clear() doet —
    # we itereren een kopie en schrijven alleen terug wat de clear overleefde.
    for mob in list(mobs):
        mob["phase"] += dt * 3
        mtype = mob["type"]
        # AI: beweeg naar speler als dichtbij
        dx = px - mob["x"]
        dy = py - mob["y"]
        dist = math.hypot(dx, dy)

        if mob.get("passive"):
            # Dieren dwalen rond en vluchten voor de speler; de papegaai vliegt.
            if mtype == "parrot":
                mob["vx"] = (math.sin(mob["phase"] * 0.7) * 40
                             + random.uniform(-15, 15))
                mob["vy"] = math.sin(mob["phase"] * 1.3) * 25
                if dist < 120:
                    mob["vx"] += (mob["x"] - px) / max(dist, 1) * 60
            else:
                mob["wander_t"] -= dt
                if mob["wander_t"] <= 0:
                    mob["wander_t"] = random.uniform(1.5, 4.5)
                    mob["vx"] = random.uniform(-22, 22) if random.random() < 0.8 else 0
                if dist < 70:  # vluchten
                    mob["vx"] = (mob["x"] - px) / max(dist, 1) * 42
                    mob["vx"] *= 0.98
                else:
                    mob["vx"] *= 0.98
        elif dist < 400:  # aggro range
            scale = mob_speed_scale()
            if mtype == "zombie":
                speed = 40 * scale
                if dist > 0:
                    mob["vx"] = (dx / dist) * speed
                    mob["vy"] = (dy / dist) * speed * 0.4
            elif mtype == "spider":
                speed = 78 * scale
                if dist > 0:
                    mob["vx"] = (dx / dist) * speed
                    mob["vy"] = (dy / dist) * speed
            elif mtype == "slime":
                # Kruipend Tempo + periodieke sprongen.
                speed = 46 * scale
                if dist > 0:
                    mob["vx"] = (dx / dist) * speed
                mob["hop_t"] -= dt
                if mob["hop_t"] <= 0:
                    mob["hop_t"] = random.uniform(0.9, 1.8)
                    mob["vy"] = -200
            elif mtype == "skeleton":
                # Houdt ~120px afstand en schiet pijlen.
                if dist > 140:
                    mob["vx"] = (dx / dist) * 55 * scale
                    mob["vy"] = (dy / dist) * 55 * scale * 0.4
                elif dist < 80:
                    mob["vx"] = -(dx / dist) * 60 * scale
                    mob["vy"] = -(dy / dist) * 60 * scale * 0.4
                else:
                    mob["vx"] *= 0.9
                mob["shoot_t"] -= dt
                if mob["shoot_t"] <= 0 and dist < 320:
                    mob["shoot_t"] = random.uniform(1.6, 2.4)
                    _fire_arrow(mob)
            elif mtype == "creeper":
                speed = 44 * scale
                if dist > 0:
                    mob["vx"] = (dx / dist) * speed
                    mob["vy"] = (dy / dist) * speed * 0.3
                if dist < 46 and mob["fuse"] < 0:
                    mob["fuse"] = 0.9   # piep-tijd
            elif mtype == "bat":
                # Vliegt: geen zwaartekracht, jaagt op oyuncshoogte.
                speed = 95 * scale
                target_y = py - 46
                if dist > 0:
                    mob["vx"] = (dx / dist) * speed
                    mob["vy"] = (dy / dist) * speed * 0.6 + (target_y - mob["y"]) * 0.8
            else:
                mob["vx"] *= 0.95
                mob["vy"] *= 0.95
        else:
            mob["vx"] *= 0.95
            mob["vy"] *= 0.95

        # Vleermuizen en papegaaien negeren zwaartekracht.
        if mtype in ("bat", "parrot"):
            if mtype == "parrot":
                pass  # vy al gezet door wander-logica
            else:
                mob["vy"] += GRAVITY * 0.12 * dt  # lichte "zweef"-val
                mob["vy"] = max(mob["vy"], -140)
        else:
            mob["vy"] += GRAVITY * dt
            if mob["vy"] > MAX_FALL_SPEED:
                mob["vy"] = MAX_FALL_SPEED

        # Creeper-ontploffing
        if mtype == "creeper" and mob["fuse"] >= 0:
            mob["fuse"] -= dt
            if mob["fuse"] <= 0:
                _explode_creeper(mob)
                continue  # mob is weg

        # Move en collision
        new_x = mob["x"] + mob["vx"] * dt
        new_y = mob["y"] + mob["vy"] * dt

        # Simple collision detection
        tx = int(new_x // TILE)
        ty = int(new_y // TILE)
        if (tx, ty) in world:
            mob["vy"] = 0
            new_y = ty * TILE - TILE

        # Arena: mobs blijven binnen de bak (wanden zijn tiles, maar
        # vleermuizen/vliegen kunnen de rand passeren — clamp als vangnet).
        if game_mode == "arena":
            bx0 = (ARENA_BOUNDS[0] + 1) * TILE
            bx1 = (ARENA_BOUNDS[2] - 1) * TILE
            new_x = max(bx0, min(bx1, new_x))
            new_y = max(ARENA_BOUNDS[1] * TILE, min(ARENA_BOUNDS[3] * TILE - 4, new_y))
            mob["vx"] *= 0.5 if new_x in (bx0, bx1) else 1

        mob["x"] = new_x
        mob["y"] = new_y

        # Schade aan speler (schaalt met speeltijd; eerste 90s grace)
        if not mob.get("passive") and dist < 30:
            dmg = mob_contact_damage()
            if dmg:
                take_damage(dmg)
            mob["vx"] = -mob["vx"] * 2  # knockback
            mob["vy"] = -100

        # Verwijder als uit wereld
        if mob["y"] > WORLD_HEIGHT * TILE:
            continue

        keep.append(mob)

    mobs[:] = [m for m in keep if m in mobs]


def _fire_arrow(mob):
    """Skelet-schot: pijltje recht op de speler."""
    dx = player.centerx - mob["x"]
    dy = player.centery - mob["y"]
    dist = math.hypot(dx, dy) or 1
    arrows.append({"x": mob["x"], "y": mob["y"] - 8,
                   "vx": dx / dist * 300, "vy": dy / dist * 300,
                   "life": 1.3})


def _explode_creeper(mob):
    """Creeper ontploft: AoE-schade +vuureffecten; de mob zelf verdwijnt."""
    global velocity_x, velocity_y
    spawn_debris(mob["x"], mob["y"], (80, 200, 60), 26)
    spawn_debris(mob["x"], mob["y"], (255, 140, 40), 14)
    if math.hypot(player.centerx - mob["x"], player.centery - mob["y"]) < 72:
        dmg = mob_contact_damage() + 1
        if dmg:
            take_damage(dmg)
            velocity_x = (player.centerx - mob["x"]) * 4
            velocity_y = -160
    sfx("mine")


def update_arrows(dt):
    """Pijlen van skeletons: vliegen recht, kwijtraken bij wand of speler."""
    global velocity_x, velocity_y
    keep = []
    for a in arrows:
        a["x"] += a["vx"] * dt
        a["y"] += a["vy"] * dt
        a["life"] -= dt
        tx, ty = int(a["x"] // TILE), int(a["y"] // TILE)
        if a["life"] <= 0 or (tx, ty) in world:
            if (tx, ty) in world:
                spawn_debris(a["x"], a["y"], (160, 130, 90), 3)
            continue
        if math.hypot(player.centerx - a["x"], player.centery - a["y"]) < 16:
            dmg = mob_contact_damage()
            if dmg:
                take_damage(dmg)
                velocity_x = a["vx"] * 0.4
                velocity_y = -120
            continue
        keep.append(a)
    # take_damage kan _respawn() triggeren (arrows.clear()) — filteren op
    # „nog.in.arrows" voorkomt dat pijlen na een dood worden hersteld.
    arrows[:] = [a for a in keep if a in arrows]


def update_boss(dt):
    global boss, _boss_spawn_score
    if boss is None:
        return

    boss["phase"] += dt * 2
    px, py = player.centerx, player.centery

    dx = px - boss["x"]
    dy = py - boss["y"]
    dist = math.hypot(dx, dy)

    # Boss AI: agressiever naar speler
    if dist < 600:
        speed = 55
        if dist > 0:
            boss["vx"] = (dx / dist) * speed
            boss["vy"] = (dy / dist) * speed
    else:
        boss["vx"] *= 0.98
        boss["vy"] *= 0.98

    # Zwaartekracht
    boss["vy"] += GRAVITY * dt
    if boss["vy"] > MAX_FALL_SPEED:
        boss["vy"] = MAX_FALL_SPEED

    # Move en collision
    new_x = boss["x"] + boss["vx"] * dt
    new_y = boss["y"] + boss["vy"] * dt

    tx = int(new_x // TILE)
    ty = int(new_y // TILE)
    if (tx, ty) in world:
        boss["vy"] = 0
        new_y = ty * TILE - TILE

    boss["x"] = new_x
    boss["y"] = new_y

    # Schade aan speler (meer schade dan normale mobs; schaalt mee)
    if dist < 45:
        dmg = boss_contact_damage()
        if dmg:
            take_damage(dmg)
        if boss is None:
            return  # speler is doodgegaan → _respawn() heeft de boss gewist
        boss["vx"] = -boss["vx"] * 1.5
        boss["vy"] = -120

    # Boss dood?
    if boss["hp"] <= 0:
        spawn_debris(boss["x"], boss["y"], (255, 50, 50), 30)
        sfx("gem")
        check_achievement("boss_killer", True)
        boss = None


def take_damage(amount):
    global health, invulnerable_timer, velocity_x, velocity_y, arena_lives
    if invulnerable_timer > 0:
        return
    health -= amount
    if health < 0:
        health = 0
    invulnerable_timer = 1.0  # 1 seconde onkwetsbaar
    sfx("hurt")
    if health <= 0:
        # Dood afhandelen per modus: de-survival spawnlogica (_find_spawn_tile
        # zoekt gras) werkt niet in deegdachte-moduswerelden.
        if game_mode == "arena":
            # Elke dood kost een leven; bij 0 is het game over. Respawn in
            # het midden van de bak met extra onkwetsbaarheid.
            arena_lives -= 1
            if arena_lives <= 0:
                _arena_gameover()
            else:
                health = max_health
                invulnerable_timer = 2.0
                player.x = ((ARENA_BOUNDS[0] + ARENA_BOUNDS[2]) // 2) * TILE
                player.y = ARENA_BOUNDS[3] * TILE - PLAYER_HEIGHT - 2
                velocity_x = velocity_y = 0.0
        elif game_mode == "runner":
            _runner_gameover()
        elif game_mode == "doelwit":
            _doelwit_gameover()
        elif game_mode == "parkour":
            health = max_health
            _parkour_respawn()
        elif game_mode == "tower":
            health = max_health
            _tower_respawn()
        else:
            _respawn()


def _find_spawn_tile():
    """Heldere kolom searching — twee luchttegels boven een _solids
    oppervlak, geen stam/blad er dwars door. Gebruikt door new_game
    én _respawn."""
    for tx in range(4, 30):
        sy = _surface_y(tx)
        feet = sy - 1
        if feet < 2:
            continue
        blocked = any(world.get((tx + dx, feet - dy)) in (4, 5)
                      for dx in (-1, 0, 1) for dy in (0, 1, 2))
        if not blocked and world.get((tx, sy)) in (1, 10):
            return tx
    return 6


def _respawn():
    """Overlijden = terug naar de spawn. De wereld, inventaris en=vorderingen
    blijven behouden — alleen de speler reset."""
    global health, hunger, velocity_x, velocity_y, on_ground, invulnerable_timer
    global _fall_peak_y, _bounce_grace, boss
    tx = _find_spawn_tile()
    player.x = tx * TILE + TILE // 2 - PLAYER_WIDTH // 2
    player.y = _surface_y(tx) * TILE - PLAYER_HEIGHT - 1
    velocity_x = velocity_y = 0.0
    on_ground = False
    _fall_peak_y = None
    _bounce_grace = False
    health = max_health
    hunger = 10.0
    invulnerable_timer = 3.0  # spawned-in-onschendbaar
    mobs.clear()
    arrows.clear()
    boss = None
    sfx("gem")


def update_health(dt):
    global health, health_regen_timer, invulnerable_timer, hunger, _crop_growth_timer

    if invulnerable_timer > 0:
        invulnerable_timer -= dt

    # Herstellen kost verzadiging: voedsel is nu belangrijk na gevechten.
    if health < max_health and invulnerable_timer <= 0 and hunger >= 1:
        health_regen_timer += dt
        if health_regen_timer > 5.0:  # regen elke 5 seconden
            health = min(max_health, health + 1)
            hunger = max(0, hunger - 1)
            health_regen_timer = 0

    _crop_growth_timer += dt
    if _crop_growth_timer >= 1.0:
        _crop_growth_timer = 0.0
        for pos in list(crops):
            crops[pos] = min(1.0, crops[pos] + 1 / 45.0)


def _grass_supported(x, y):
    """True als gras op (x,y) mag terugkeren: er is een
    ``dirt``-achtige ondergrond (1 gras / 2 aarde / 29 akkergrond) én
    zicht op de lucht — een ondoorzichtig blok >12 tegels erboven
    (behalve bladeren/glas) blokkeert de terugkeer."""
    if world.get((x, y + 1)) not in (1, 2, 29):
        return False
    for yy in range(y - 1, max(-1, y - 13), -1):
        b = world.get((x, yy))
        if b is not None and b not in (5, 6):  # bladeren en glas zijn doorzichtig
            return False
    return True


def update_grass_regrow(dt):
    """Gemynd gras groeit na een willekeurige tijd (60–150s) terug.
    Alleen aangeroepen in de survival-modus."""
    if not grass_regrow:
        return
    for pos in list(grass_regrow):
        grass_regrow[pos] -= dt
        if grass_regrow[pos] > 0:
            continue
        del grass_regrow[pos]
        x, y = pos
        if pos in world or not _grass_supported(x, y):
            continue
        world[pos] = 29 if world.get((x, y + 1)) == 29 else 1
        if random.random() < 0.25:
            decorations[pos] = random.randint(1, 3)


def draw_mobs():
    for mob in mobs:
        x = int(mob["x"] - camera_x)
        y = int(mob["y"] - camera_y)

        if not (0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT):
            continue

        mtype = mob["type"]
        phase = mob["phase"]

        if mtype == "zombie":
            # Groen mannetje
            color = (80, 140, 80)
            pygame.draw.rect(screen, color, (x - 8, y - 16, 16, 20))
            pygame.draw.rect(screen, (60, 100, 60), (x - 8, y - 16, 16, 20), 1)
            # Ogen
            pygame.draw.rect(screen, (200, 80, 80), (x - 4, y - 12, 3, 3))
            pygame.draw.rect(screen, (200, 80, 80), (x + 1, y - 12, 3, 3))
        elif mtype == "slime":
            # Bouncende groene blob
            bob = int(math.sin(phase) * 3)
            pygame.draw.ellipse(screen, (100, 200, 100), (x - 10, y - 8 + bob, 20, 16))
            pygame.draw.ellipse(screen, (70, 160, 70), (x - 10, y - 8 + bob, 20, 16), 1)
            # Ogen
            pygame.draw.circle(screen, WHITE, (x - 3, y - 4 + bob), 2)
            pygame.draw.circle(screen, WHITE, (x + 3, y - 4 + bob), 2)
            pygame.draw.circle(screen, BLACK, (x - 3, y - 4 + bob), 1)
            pygame.draw.circle(screen, BLACK, (x + 3, y - 4 + bob), 1)
        elif mtype == "spider":
            pygame.draw.ellipse(screen, (65, 45, 80), (x - 11, y - 8, 22, 14))
            for dx in (-8, -4, 4, 8):
                flap = int(math.sin(phase + dx) * 3)
                pygame.draw.line(screen, (45, 30, 55), (x + dx, y), (x + dx * 2, y + 7 + flap), 2)
            pygame.draw.circle(screen, (220, 60, 60), (x - 4, y - 4), 2)
            pygame.draw.circle(screen, (220, 60, 60), (x + 4, y - 4), 2)
        elif mtype == "skeleton":
            # Bottenfiguur: bleke romp, kale schedel
            pygame.draw.rect(screen, (215, 210, 195), (x - 7, y - 18, 14, 20))
            pygame.draw.rect(screen, (170, 165, 150), (x - 7, y - 18, 14, 20), 1)
            pygame.draw.circle(screen, (225, 220, 205), (x, y - 24), 7)
            pygame.draw.circle(screen, BLACK, (x - 3, y - 25), 2)
            pygame.draw.circle(screen, BLACK, (x + 3, y - 25), 2)
            # Ribcage-lijnen
            for ry in range(y - 14, y - 2, 4):
                pygame.draw.line(screen, (150, 145, 130), (x - 5, ry), (x + 5, ry), 1)
        elif mtype == "creeper":
            # Groene torso met vierkantig gezicht; flitst wit vlak voor ontploffing
            fuse = mob.get("fuse", -1)
            flash = fuse >= 0 and fuse < 0.45 and int(fuse * 14) % 2 == 0
            body = (235, 235, 235) if flash else (70, 160, 60)
            dark = (200, 200, 200) if flash else (50, 120, 45)
            pygame.draw.rect(screen, body, (x - 8, y - 26, 16, 28))
            pygame.draw.rect(screen, dark, (x - 8, y - 26, 16, 28), 1)
            # Gezicht: twee ogen + Mond
            fc = (30, 30, 30) if not flash else (120, 120, 120)
            pygame.draw.rect(screen, fc, (x - 5, y - 21, 3, 4))
            pygame.draw.rect(screen, fc, (x + 2, y - 21, 3, 4))
            pygame.draw.rect(screen, fc, (x - 2, y - 12, 4, 2))
            pygame.draw.rect(screen, fc, (x - 1, y - 10, 2, 3))
        elif mtype == "bat":
            # Kleine vleermuis met flapende vleugels
            wing = int(math.sin(phase * 2.5) * 6)
            pygame.draw.ellipse(screen, (55, 45, 70), (x - 6, y - 6, 12, 10))
            pygame.draw.polygon(screen, (45, 35, 60),
                                [(x - 5, y - 4), (x - 16, y - 10 - wing), (x - 5, y - 1)])
            pygame.draw.polygon(screen, (45, 35, 60),
                                [(x + 5, y - 4), (x + 16, y - 10 - wing), (x + 5, y - 1)])
            pygame.draw.circle(screen, (255, 80, 80), (x - 2, y - 4), 1)
            pygame.draw.circle(screen, (255, 80, 80), (x + 2, y - 4), 1)
        elif mtype == "sheep":
            color = (235, 235, 225)
            pygame.draw.ellipse(screen, color, (x - 12, y - 12, 24, 15))
            pygame.draw.ellipse(screen, (60, 55, 50), (x - 13, y - 4, 5, 4))
            pygame.draw.ellipse(screen, (60, 55, 50), (x + 8, y - 4, 5, 4))
            pygame.draw.circle(screen, (50, 45, 40), (x + 10, y - 9), 5)
            pygame.draw.circle(screen, WHITE, (x + 11, y - 10), 1)
        elif mtype == "cow":
            pygame.draw.ellipse(screen, (135, 88, 53), (x - 12, y - 12, 24, 15))
            # Zwarte vlekken
            pygame.draw.ellipse(screen, (40, 30, 25), (x - 6, y - 10, 8, 6))
            pygame.draw.ellipse(screen, (40, 30, 25), (x + 4, y - 6, 6, 5))
            pygame.draw.circle(screen, (200, 170, 140), (x + 11, y - 10), 6)
            pygame.draw.circle(screen, (120, 90, 70), (x + 11, y - 10), 3)
            pygame.draw.circle(screen, WHITE, (x + 12, y - 11), 1)
        elif mtype == "pig":
            pygame.draw.ellipse(screen, (235, 160, 170), (x - 12, y - 11, 24, 14))
            pygame.draw.circle(screen, (225, 140, 150), (x + 11, y - 8), 6)
            pygame.draw.circle(screen, (180, 90, 100), (x + 13, y - 8), 2)  # snuit-gat
            pygame.draw.circle(screen, (60, 40, 40), (x + 10, y - 12), 1)   # oog
        elif mtype == "chicken":
            bob = int(math.sin(phase * 1.4) * 2)
            pygame.draw.ellipse(screen, (240, 240, 235), (x - 8, y - 10 + bob, 16, 12))
            pygame.draw.circle(screen, (245, 245, 240), (x + 6, y - 14 + bob), 6)
            pygame.draw.polygon(screen, (240, 180, 40),   # snavel
                                [(x + 11, y - 14 + bob), (x + 16, y - 13 + bob), (x + 11, y - 12 + bob)])
            pygame.draw.rect(screen, (220, 60, 60), (x + 4, y - 21 + bob, 4, 4))  # kam
            pygame.draw.circle(screen, BLACK, (x + 8, y - 15 + bob), 1)
        elif mtype == "rabbit":
            pygame.draw.ellipse(screen, (170, 150, 130), (x - 8, y - 8, 16, 10))
            ear = int(math.sin(phase) * 2)
            pygame.draw.ellipse(screen, (170, 150, 130), (x - 5, y - 18 + ear, 4, 10))
            pygame.draw.ellipse(screen, (170, 150, 130), (x + 1, y - 18 - ear, 4, 10))
            pygame.draw.circle(screen, WHITE, (x + 8, y - 7), 1)
        elif mtype == "parrot":
            # Papegaai: kleine colourfulombi, hijscht rond
            pygame.draw.ellipse(screen, (60, 160, 220), (x - 7, y - 8, 14, 10))
            pygame.draw.circle(screen, (60, 160, 220), (x + 6, y - 9), 5)
            pygame.draw.polygon(screen, (240, 180, 40),   # snavel
                                [(x + 10, y - 9), (x + 15, y - 8), (x + 10, y - 7)])
            wing = int(math.sin(phase * 2) * 3)
            pygame.draw.ellipse(screen, (40, 120, 190), (x - 9, y - 6 + wing, 8, 5))
            pygame.draw.circle(screen, WHITE, (x + 7, y - 10), 1)
        else:
            # Onbekend type: grijze blob
            pygame.draw.ellipse(screen, (150, 150, 150), (x - 8, y - 10, 16, 12))


def draw_arrows():
    for a in arrows:
        x = int(a["x"] - camera_x)
        y = int(a["y"] - camera_y)
        ang = math.atan2(a["vy"], a["vx"])
        ex = x + math.cos(ang) * 8
        ey = y + math.sin(ang) * 8
        pygame.draw.line(screen, (170, 140, 100), (x, y), (ex, ey), 2)
        pygame.draw.circle(screen, (220, 200, 150), (x, y), 2)


def draw_boss():
    if boss is None:
        return

    x = int(boss["x"] - camera_x)
    y = int(boss["y"] - camera_y)

    if not (0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT):
        return

    # Grote rode demon
    bob = int(math.sin(boss["phase"]) * 2)

    # Lichaam
    pygame.draw.rect(screen, (180, 40, 40), (x - 20, y - 40 + bob, 40, 50))
    pygame.draw.rect(screen, (120, 20, 20), (x - 20, y - 40 + bob, 40, 50), 3)

    # Hoofd
    pygame.draw.rect(screen, (200, 60, 60), (x - 15, y - 60 + bob, 30, 25))
    pygame.draw.rect(screen, (140, 30, 30), (x - 15, y - 60 + bob, 30, 25), 2)

    # Hoorns
    pygame.draw.polygon(screen, (100, 20, 20), [(x - 15, y - 60 + bob), (x - 20, y - 75 + bob), (x - 10, y - 60 + bob)])
    pygame.draw.polygon(screen, (100, 20, 20), [(x + 15, y - 60 + bob), (x + 20, y - 75 + bob), (x + 10, y - 60 + bob)])

    # Gloeiende ogen
    pygame.draw.circle(screen, (255, 200, 50), (x - 6, y - 52 + bob), 5)
    pygame.draw.circle(screen, (255, 200, 50), (x + 6, y - 52 + bob), 5)
    pygame.draw.circle(screen, (255, 100, 50), (x - 6, y - 52 + bob), 2)
    pygame.draw.circle(screen, (255, 100, 50), (x + 6, y - 52 + bob), 2)

    # Health bar boven boss
    bar_width = 60
    bar_height = 8
    bar_x = x - bar_width // 2
    bar_y = y - 80 + bob
    pygame.draw.rect(screen, (60, 60, 60), (bar_x, bar_y, bar_width, bar_height))
    health_fill = int((boss["hp"] / boss["max_hp"]) * bar_width)
    pygame.draw.rect(screen, (220, 40, 40), (bar_x, bar_y, health_fill, bar_height))
    pygame.draw.rect(screen, (200, 200, 200), (bar_x, bar_y, bar_width, bar_height), 1)

    # Naam
    name_label = small_font.render(boss["name"], True, (255, 200, 200))
    screen.blit(name_label, (x - name_label.get_width() // 2, bar_y - 12))


def _gem_surface_y(x):
    """Surfaceer-Y (pixel) voor een x — eerste lucht boven gras."""
    tx = int(x // TILE)
    sy = _surface_y(tx)
    return sy * TILE - 4


def spawn_gem():
    global gems_collected
    if len(gems) >= GEM_MAX_ACTIVE:
        return
    x = random.randint(3 * TILE, (WORLD_WIDTH - 3) * TILE)
    y = _gem_surface_y(x)
    # niet in een blok
    if (int(x // TILE), int(y // TILE)) in world:
        return
    gems.append({"x": x, "y": y, "phase": random.uniform(0, 6.28)})


def update_gems(dt):
    global _gem_spawn_timer, gems_collected
    _gem_spawn_timer -= dt
    if _gem_spawn_timer <= 0 and game_mode == "survival":
        _gem_spawn_timer = GEM_SPAWN_SECONDS
        spawn_gem()
    px, py = player.centerx, player.centery
    keep = []
    for g in gems:
        g["phase"] += dt * 3
        if abs(g["x"] - px) < 26 and abs(g["y"] - py) < 34:
            gems_collected += 1
            spawn_debris(g["x"], g["y"], (80, 255, 200), 10)
            sfx("gem")
            check_achievement("first_gem", True)
            check_achievement("gem_collector", gems_collected >= 10)
            continue
        keep.append(g)
    gems[:] = keep


# Wapens: blok-id -> schade per treffer op mobs (blank = vuist 1)
WEAPON_DAMAGE = {40: 2, 22: 2, 41: 3, 42: 4, 43: 5}


def weapon_damage(block_id):
    return WEAPON_DAMAGE.get(block_id, 1)


def is_food(block_id):
    """Check of een blok eten is."""
    return block_id in (24, 25, 31, 32, 44, 49, 50)  # brood, appel, vlees, taarten, koekje


def is_weapon(block_id):
    """Check of een blok een wapen is."""
    return block_id in WEAPON_DAMAGE


def eat_food():
    """Eet het geselecteerde eten."""
    global health, hunger, eating_timer
    selected = get_selected_block()
    if selected and is_food(selected):
        if get_inventory_count(selected) > 0:
            remove_from_inventory(selected, 1)
            healing = {24: 3, 25: 2, 31: 1, 32: 4, 44: 6, 49: 10, 50: 2}.get(selected, 2)
            health = min(max_health, health + healing)
            hunger = min(10.0, hunger + healing)
            tutorial_flags.add("ate")
            eating_timer = 0.5  # 0.5 seconden eten animatie
            sfx("gem")  # geluidseffect
            return True
    return False


def collect_decorations():
    """Verzamel decoraties (bloemetjes, gras, appels) bij speler."""
    px, py = player.centerx, player.centery
    keep = {}
    for pos, kind in list(decorations.items()):
        dx = pos[0] * TILE + TILE // 2 - px
        dy = pos[1] * TILE + TILE // 2 - py
        if abs(dx) < 30 and abs(dy) < 30:
            if kind == 4:  # Apple
                add_to_inventory(25, 1)  # Voeg appel toe
                sfx("gem")
            elif kind in (1, 2):  # Bloemen - geen speciaal item, gewoon verzamelen als decoratie
                # Voor nu: geen effect
                pass
            elif kind == 3:  # Gras
                add_to_inventory(2, 1)  # Gras
                sfx("place")
            continue
        keep[pos] = kind
    decorations.clear()
    decorations.update(keep)


def get_context_actions(target_x, target_y):
    """Haal beschikbare acties op basis van item in hand en target."""
    selected = get_selected_block()
    actions = []

    # Wat is er in de hand?
    if selected:
        # Eten
        if is_food(selected):
            actions.append({
                "label": "Eten",
                "key": "Q",
                "action": "eat",
                "desc": "+2 Health"
            })
        # Wapen
        elif is_weapon(selected):
            actions.append({
                "label": "Aanvallen",
                "key": "LMB",
                "action": "attack",
                "desc": "Schade aan mobs"
            })
        # Blokken kunnen altijd geplaatst worden
        actions.append({
            "label": "Plaatsen",
            "key": "RMB",
            "action": "place",
            "desc": BLOCKS[selected]["name"]
        })
    else:
        # Als niks in hand: altijd kunnen mijnen
        actions.append({
            "label": "Mijnen",
            "key": "LMB",
            "action": "mine",
            "desc": "Blok graven"
        })

    # Target-specifieke acties
    target_block = world.get((target_x, target_y))
    target_decor = decorations.get((target_x, target_y))

    if target_block in (21, 47):  # Chest / vat
        actions.append({
            "label": "Open Chest" if target_block == 21 else "Open Vat",
            "key": "RMB",
            "action": "open_chest",
            "desc": "Open opslag"
        })
    elif target_block == 23:  # Crafting Table
        actions.append({
            "label": "Crafting Table",
            "key": "RMB",
            "action": "open_crafting",
            "desc": "Open crafting menu"
        })
    elif target_block == 18:  # Bed
        actions.append({
            "label": "Slapen",
            "key": "RMB",
            "action": "sleep",
            "desc": "Skip naar ochtend"
        })

    return actions


def draw_context_menu():
    global _context_menu_buttons, _context_menu_actions
    if _context_menu_target is None:
        return
    mx, my = pygame.mouse.get_pos()

    # Haal eerst acties op voor menu height berekening
    actions = get_context_actions(_context_menu_target[0], _context_menu_target[1])
    _context_menu_actions = actions  # Bewaar voor klik afhandeling
    menu_width = 220
    menu_height = 40 + len(actions) * 50

    # Zorg dat menu binnen scherm blijft
    menu_x = min(mx, SCREEN_WIDTH - menu_width - 10)
    menu_y = min(my, SCREEN_HEIGHT - menu_height - 10)

    # Background
    overlay = pygame.Surface((menu_width, menu_height), pygame.SRCALPHA)
    overlay.fill((30, 35, 45, 240))
    screen.blit(overlay, (menu_x, menu_y))
    pygame.draw.rect(screen, (80, 90, 110), (menu_x, menu_y, menu_width, menu_height), border_radius=8)
    pygame.draw.rect(screen, (120, 130, 150), (menu_x, menu_y, menu_width, menu_height), 2, border_radius=8)

    # Titel: item in hand
    selected = get_selected_block()
    if selected:
        title = font.render(f"Item: {BLOCKS[selected]['name']}", True, WHITE)
    else:
        title = font.render("Geen item", True, (200, 200, 200))
    screen.blit(title, (menu_x + 10, menu_y + 10))

    # Keybinds hint
    hint = small_font.render("ESC = Sluiten", True, (180, 180, 180))
    screen.blit(hint, (menu_x + menu_width - hint.get_width() - 10, menu_y + 10))

    _context_menu_buttons = []
    y_offset = 40

    for action in _context_menu_actions:
        # Button
        btn_rect = pygame.Rect(menu_x + 10, menu_y + y_offset, menu_width - 20, 45)
        bg_color = (60, 70, 90)
        pygame.draw.rect(screen, bg_color, btn_rect, border_radius=4)
        pygame.draw.rect(screen, (100, 110, 130), btn_rect, 2, border_radius=4)

        # Label
        label = font.render(action["label"], True, WHITE)
        screen.blit(label, (menu_x + 20, menu_y + y_offset + 8))

        # Key
        key_label = small_font.render(f"[{action['key']}]", True, (200, 200, 100))
        screen.blit(key_label, (menu_x + menu_width - 50, menu_y + y_offset + 8))

        # Description
        desc = small_font.render(action["desc"], True, (180, 180, 180))
        screen.blit(desc, (menu_x + 20, menu_y + y_offset + 28))

        _context_menu_buttons.append((btn_rect, action["action"]))

        y_offset += 50


def draw_gems():
    for g in gems:
        bob = math.sin(g["phase"]) * 3
        x = int(g["x"] - camera_x)
        y = int(g["y"] - camera_y + bob)
        if not (0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT):
            continue
        # ruit-vormige edelsteen met glans
        pts = [(x, y - 9), (x + 7, y), (x, y + 9), (x - 7, y)]
        pygame.draw.polygon(screen, (40, 200, 150), pts)
        pygame.draw.polygon(screen, (120, 255, 210), pts, 1)
        pygame.draw.circle(screen, WHITE, (x - 2, y - 3), 2)


# ---------------------------------------------------------
# OPSLAAN / LADEN (v2; v1 blijft laden)
# ---------------------------------------------------------

def save_world():
    data = {
        "version": 3,
        "world": [[x, y, block] for (x, y), block in world.items()],
        "decorations": [[x, y, k] for (x, y), k in decorations.items()],
        "inventory_slots": {i: dict(inv) for i, inv in inventory_slots.items()},
        "selected_slot": selected_slot,
        "player": [player.x, player.y],
        "gems_collected": gems_collected,
        "health": health,
        "boss": [boss["x"], boss["y"], boss["hp"], boss["max_hp"]] if boss else None,
        "_boss_spawn_score": _boss_spawn_score,
        "chests": [[x, y, dict(inv)] for (x, y), inv in chests.items()],
        "doors": [[x, y] for (x, y), op in doors.items() if op],
        "play_time": play_time,
        "coyote_time": coyote_time,
        "eating_timer": eating_timer,
        "hunger": hunger,
        "crops": [[x, y, growth] for (x, y), growth in crops.items()],
        "grass_regrow": [[x, y, round(t, 1)] for (x, y), t in grass_regrow.items()],
        "composters": [[x, y, n] for (x, y), n in composters.items()],
        "tutorial_done": tutorial_done,
        "day_count": day_count,
    }
    try:
        from core.storage import write_json as _atomic_write_json
        # Rotate the previous save to .bak — a corrupt/overwritten world.json
        # must never be the only copy (mode worlds once clobbered this file).
        if SAVE_FILE.exists():
            shutil.copy2(SAVE_FILE, SAVE_FILE.with_name("world.json.bak"))
        _atomic_write_json(SAVE_FILE, data)
    except (OSError, TypeError, ValueError) as error:
        print("Opslaan mislukt:", error)


def load_world():
    """Laadt world.json; valt terug op world.json.bak als het origineel
    ontbreekt of corrupt is. Accepteert oude v1/v2 saves en v3 landbouwdata."""
    if _load_world_file(SAVE_FILE):
        return True
    bak = SAVE_FILE.with_name("world.json.bak")
    if bak.exists():
        print("world.json onbruikbaar — herstellen vanuit world.json.bak")
        return _load_world_file(bak)
    return False


def _load_world_file(save_path):
    """Laadt een opgeslagen wereld uit ``save_path`` (intern voor load_world)."""
    global world, decorations, velocity_x, velocity_y, selected_slot
    global gems_collected, gems, particles, health, mobs, boss, _boss_spawn_score, chests, inventory_slots, coyote_time
    global on_ground, eating_timer, hunger, crops, doors, play_time
    global tutorial_done, day_count, grass_regrow, composters

    if not save_path.exists():
        return False

    try:
        import json
        with open(save_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        version = data.get("version")
        if version not in (1, 2, 3):
            print("Onbekende opslagversie.")
            return False

        loaded_world = {}
        for entry in data["world"]:
            if len(entry) != 3:
                continue
            x, y, block = map(int, entry)
            if 0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT and block in BLOCKS:
                loaded_world[(x, y)] = block

        # Moduweerelden (parkour ~230, toren ~250 tiles) zijn hier per
        # ongeluk in world.json beland voordat de save-gating bestond.
        # Een echte survival-wereld heeft duizenden tegels — weigeren.
        if len(loaded_world) < 800:
            print(f"Opslag afgewezen: slechts {len(loaded_world)} tegels "
                  "(moduweereld per ongeluk opgeslagen?).")
            return False

        # Nieuw inventory systeem
        if "inventory_slots" in data:
            inventory_slots = {int(k): {int(k2): v2 for k2, v2 in v.items()}
                             for k, v in data["inventory_slots"].items()}
        else:
            # Legacy: oude inventory formaat
            old_inventory = data.get("inventory", {})
            inventory_slots = {i: {} for i in range(INVENTORY_SIZE + 9)}
            slot_idx = 0
            for block_id, count in old_inventory.items():
                block_id = int(block_id)
                for _ in range(count):
                    if slot_idx < len(inventory_slots):
                        inventory_slots[slot_idx][block_id] = inventory_slots[slot_idx].get(block_id, 0) + 1
                        slot_idx += 1

        px, py = map(int, data["player"])
        loaded_player = pygame.Rect(px, py, PLAYER_WIDTH, PLAYER_HEIGHT)

        # Open-deur states vooraf parsen — de spawn-validatie moet een
        # deuropening net zo behandeling als de gameplay-collision.
        pending_doors = {}
        for entry in data.get("doors", []):
            if len(entry) == 2:
                dx, dy = int(entry[0]), int(entry[1])
                if 0 <= dx < WORLD_WIDTH and 0 <= dy < WORLD_HEIGHT and \
                        loaded_world.get((dx, dy)) == 26:
                    pending_doors[(dx, dy)] = True

        if get_collisions_for_world(loaded_player, loaded_world, pending_doors):
            print("Opslag afgewezen: spelerpositie is ongeldig.")
            return False

        world = loaded_world

        decorations = {}
        if version >= 2:
            for entry in data.get("decorations", []):
                if len(entry) == 3:
                    x, y, k = map(int, entry)
                    if 0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT and k in DECOR_SURFACES:
                        decorations[(x, y)] = k

        gems_collected = int(data.get("gems_collected", 0)) if version >= 2 else 0
        gems = []
        particles = []
        mobs = []
        arrows.clear()
        health = int(data.get("health", max_health)) if version >= 2 else max_health

        # Boss herstellen
        boss_data = data.get("boss")
        if boss_data:
            boss = {
                "x": boss_data[0],
                "y": boss_data[1],
                "vx": 0,
                "vy": 0,
                "hp": boss_data[2],
                "max_hp": boss_data[3],
                "phase": 0,
                "name": "Destruction Lord",
            }
        else:
            boss = None

        _boss_spawn_score = int(data.get("_boss_spawn_score", 0))

        # Chests herstellen
        chests = {}
        for entry in data.get("chests", []):
            if len(entry) == 3:
                x, y, inv = entry[0], entry[1], entry[2]
                if 0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT:
                    chests[(x, y)] = {int(k): v for k, v in inv.items()}

        # Open deuren herstellen (alleen open-state wordt opgeslagen)
        doors = pending_doors

        play_time = max(0.0, float(data.get("play_time", 0.0)))

        player.x = px
        player.y = py
        velocity_x = 0
        velocity_y = 0
        on_ground = False
        coyote_time = float(data.get("coyote_time", 0.0))
        eating_timer = float(data.get("eating_timer", 0.0))
        hunger = max(0.0, min(10.0, float(data.get("hunger", 10.0))))
        crops = {}
        for entry in data.get("crops", []):
            if len(entry) != 3:
                continue
            x, y, growth = entry
            if (isinstance(x, int) and isinstance(y, int) and
                    0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT and
                    world.get((x, y + 1)) in (1, 29)):
                crops[(x, y)] = max(0.0, min(1.0, float(growth)))

        grass_regrow = {}
        for entry in data.get("grass_regrow", []):
            if len(entry) != 3:
                continue
            x, y, t = entry
            if (isinstance(x, int) and isinstance(y, int) and
                    0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT and
                    float(t) > 0):
                grass_regrow[(x, y)] = float(t)

        composters = {}
        for entry in data.get("composters", []):
            if len(entry) == 3:
                x, y, n = entry
                if (0 <= x < WORLD_WIDTH and 0 <= y < WORLD_HEIGHT
                        and world.get((x, y)) == 59 and 0 < n < 3):
                    composters[(x, y)] = int(n)

        slot = int(data.get("selected_slot", 0))
        selected_slot = max(0, min(slot, 8))
        tutorial_done = bool(data.get("tutorial_done", False))
        day_count = max(1, int(data.get("day_count", 1)))
        tutorial_flags.clear()  # sessievlaggen opnieuw opbouwen via latere acties
        return True

    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Laden mislukt:", error)
        return False


def get_collisions_for_world(rect, target_world, open_doors=None):
    # Een grote wereld kan tienduizenden blokken bevatten. Alleen de paar
    # tegels rond de rechthoek kunnen botsen; dit houdt grote werelden vlot.
    collisions = []
    left = max(0, rect.left // TILE - 1)
    right = min(WORLD_WIDTH - 1, (rect.right - 1) // TILE + 1)
    top = max(0, rect.top // TILE - 1)
    bottom = min(WORLD_HEIGHT - 1, (rect.bottom - 1) // TILE + 1)
    for x in range(left, right + 1):
        for y in range(top, bottom + 1):
            bid = target_world.get((x, y))
            if bid is None:
                continue
            # zelfde regels als get_collisions: water/lava en open deuren
            # zijn doordringbaar — een opgeslagen spawn in een open deuropening
            # mag de load niet afwijzen.
            if bid in (14, 15):
                continue
            if bid == 26 and open_doors and open_doors.get((x, y)):
                continue
            block_rect = pygame.Rect(x * TILE, y * TILE, TILE, TILE)
            if rect.colliderect(block_rect):
                collisions.append(block_rect)
    return collisions


def has_save():
    return SAVE_FILE.exists() or SAVE_FILE.with_name("world.json.bak").exists()


def close_requested():
    """Update Game Mode: true zodra de updater de close-flag heeft gezet."""
    return bool(CLOSE_FLAG) and os.path.exists(CLOSE_FLAG)


# ---------------------------------------------------------
# ACHTERGROND + DAGCYCLUS
# ---------------------------------------------------------

clouds = [
    [100, 100], [450, 170], [800, 90], [1150, 200],
    [700, 60], [1300, 150],
]

stars = [(random.uniform(0, SCREEN_WIDTH), random.uniform(0, 200),
          random.uniform(1, 2.5)) for _ in range(70)]

day_time = 0.35  # start 's ochtends


def _sky_colors():
    """Lerpkleur over de dagcyclus."""
    # keyframes: (t, color) — nacht → zonsopgang → dag → zonsondergang → nacht
    keys = [
        (0.00, SKY_NIGHT), (0.22, SKY_NIGHT), (0.27, SKY_DUSK),
        (0.35, SKY_DAY), (0.68, SKY_DAY), (0.75, SKY_DUSK),
        (0.80, SKY_NIGHT), (1.00, SKY_NIGHT),
    ]
    t = day_time % 1.0
    for i in range(len(keys) - 1):
        t0, c0 = keys[i]
        t1, c1 = keys[i + 1]
        if t0 <= t <= t1:
            f = 0 if t1 == t0 else (t - t0) / (t1 - t0)
            return tuple(int(c0[k] + (c1[k] - c0[k]) * f) for k in range(3))
    return SKY_DAY


def _darkness():
    """0 = vol dag, 1 = pikdonker."""
    t = day_time % 1.0
    if 0.30 <= t <= 0.70:
        return 0.0
    if 0.22 <= t < 0.30:
        return 1 - (t - 0.22) / 0.08
    if 0.70 < t <= 0.80:
        return (t - 0.70) / 0.10
    return 1.0


def draw_background():
    sky = _sky_colors()
    screen.fill(sky)
    dark = _darkness()

    # zon/maan boog
    t = day_time % 1.0
    ang = (t - 0.25) * 2 * math.pi  # 0.25=zonsopgang…
    sx = SCREEN_WIDTH / 2 + math.cos(ang) * SCREEN_WIDTH * 0.42
    sy = SCREEN_HEIGHT * 0.75 - math.sin(ang) * SCREEN_HEIGHT * 0.62
    if dark < 0.6:
        pygame.draw.circle(screen, SUN, (int(sx), int(sy)), 34)
        glow = pygame.Surface((90, 90), pygame.SRCALPHA)
        pygame.draw.circle(glow, (255, 225, 100, 60), (45, 45), 45)
        screen.blit(glow, (int(sx) - 45, int(sy) - 45))
    mx = SCREEN_WIDTH - sx
    my = SCREEN_HEIGHT - sy + 60
    if dark > 0.4:
        pygame.draw.circle(screen, MOON, (int(mx), int(max(30, my))), 26)

    # sterren 's nachts
    if dark > 0.55:
        for sx0, sy0, r in stars:
            a = int(200 * (dark - 0.55) / 0.45 * (0.6 + 0.4 * math.sin(day_time * 40 + sx0)))
            if a > 10:
                pygame.draw.circle(screen, (255, 255, 240, min(220, a)),
                                   (int(sx0), int(sy0)), max(1, int(r)))

    # wolken met parallax
    for cloud_x, cloud_y in clouds:
        screen_x = int((cloud_x - camera_x * 0.25) % (SCREEN_WIDTH + 160) - 80)
        shade = tuple(min(255, int(c * (1 - dark * 0.55))) for c in WHITE)
        pygame.draw.circle(screen, shade, (screen_x, cloud_y), 20)
        pygame.draw.circle(screen, shade, (screen_x + 25, cloud_y - 8), 25)
        pygame.draw.circle(screen, shade, (screen_x + 50, cloud_y), 20)


# ---------------------------------------------------------
# WERELD TEKENEN
# ---------------------------------------------------------

def draw_world():
    start_x = max(0, int(camera_x // TILE))
    # Runner: geen WORLD_WIDTH-cap — de wereld is oneindig gegenereerd.
    end_x = (int((camera_x + SCREEN_WIDTH) // TILE) + 2
             if game_mode == "runner" else min(WORLD_WIDTH, int((camera_x + SCREEN_WIDTH) // TILE) + 2))
    start_y = max(0, int(camera_y // TILE))
    end_y = min(WORLD_HEIGHT, int((camera_y + SCREEN_HEIGHT) // TILE) + 2)

    for x in range(start_x, end_x):
        for y in range(start_y, end_y):
            block = world.get((x, y))
            if block is None:
                continue
            sx = int(x * TILE - camera_x)
            sy = int(y * TILE - camera_y)
            if block == 26 and doors.get((x, y)):
                screen.blit(DOOR_OPEN_SURFACE, (sx, sy))
            else:
                screen.blit(BLOCK_SURFACES[block], (sx, sy))

    # decor bovenop de blokken
    for (x, y), kind in decorations.items():
        if start_x <= x < end_x and start_y <= y < end_y:
            screen.blit(DECOR_SURFACES[kind],
                        (int(x * TILE - camera_x), int(y * TILE - camera_y)))

    # Gewassen zijn losse entiteiten bovenop akkergrond. De kleur en hoogte
    # tonen duidelijk of je nog moet wachten of kunt oogsten.
    for (x, y), growth in crops.items():
        if not (start_x <= x < end_x and start_y <= y < end_y):
            continue
        sx, sy = int(x * TILE - camera_x), int(y * TILE - camera_y)
        height = max(5, int(8 + growth * 20))
        color = (95, 185, 55) if growth < 1 else (235, 205, 70)
        for dx in (9, 15, 21):
            pygame.draw.line(screen, color, (sx + dx, sy + TILE - 3),
                             (sx + dx + (dx % 3) - 1, sy + TILE - 3 - height), 2)

    # de nacht-donker-overlay (globale dim)
    dark = _darkness()
    if dark > 0.02:
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((4, 6, 18, int(120 * dark)))
        screen.blit(overlay, (0, 0))

    # lamp/glowstone-gloed NA de overlay: echte lichtvlekken in de nacht
    if dark > 0.25:
        glow = _make_glow()
        gs = TILE * 3
        for x in range(start_x, end_x):
            for y in range(start_y, end_y):
                if world.get((x, y)) not in (9, 35, 48):  # lamp + glowstone + kampvuur
                    continue
                dx = int(x * TILE - camera_x) + TILE // 2 - gs // 2
                dy = int(y * TILE - camera_y) + TILE // 2 - gs // 2
                glow_copy = glow.copy()
                glow_copy.set_alpha(int(200 * dark))
                screen.blit(glow_copy, (dx, dy),
                            special_flags=pygame.BLEND_ADD)

    # Diepte-darkness: hoe dieper je onder de grond komt, hoe minder je ziet.
    # Alleen relevant in de overlevingswereld (toren/parkour hebben geen dieptes)
    dd = depth_darkness() if game_mode == "survival" else 0.0
    if dd > 0.02:
        deep_overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        deep_overlay.fill((2, 3, 12, int(150 * dd)))
        screen.blit(deep_overlay, (0, 0))

    draw_gems()
    draw_mobs()
    draw_arrows()
    draw_boss()

    # debris-partikels
    for p in particles:
        sx = int(p["x"] - camera_x)
        sy = int(p["y"] - camera_y)
        if 0 <= sx < SCREEN_WIDTH and 0 <= sy < SCREEN_HEIGHT:
            pygame.draw.rect(screen, p["color"], (sx, sy, 4, 4))


# ---------------------------------------------------------
# SPELER TEKENEN (met loop-animatie)
# ---------------------------------------------------------

def draw_player():
    global walk_phase
    x = int(player.x - camera_x)
    y = int(player.y - camera_y)

    moving = abs(velocity_x) > 1 and on_ground
    if moving:
        walk_phase += 0.35
    leg_swing = int(math.sin(walk_phase) * 5) if moving else 0
    airborne = not on_ground

    SKIN = (224, 178, 135)
    SHIRT = (45, 85, 210)
    PANTS = (45, 45, 125)
    HAIR = (75, 45, 25)

    # Poten (geanimeerd)
    if airborne:
        pygame.draw.rect(screen, PANTS, (x + 3, y + 34, 8, 9))
        pygame.draw.rect(screen, PANTS, (x + 11, y + 35, 8, 8))
    else:
        pygame.draw.rect(screen, PANTS, (x + 2 + leg_swing // 2, y + 34, 8, 12))
        pygame.draw.rect(screen, PANTS, (x + 12 - leg_swing // 2, y + 34, 8, 12))

    # Lichaam
    pygame.draw.rect(screen, SHIRT, (x, y + 17, PLAYER_WIDTH, PLAYER_HEIGHT - 19))
    # Armen: twee, meebewegend met de poten (tegenfase), omhoog in de lucht.
    # De "achterste" arm is iets donkerder voor diepte.
    ARM_BACK = (32, 68, 175)
    arm_swing = int(math.sin(walk_phase + math.pi) * 4) if moving else 0
    if airborne:
        pygame.draw.rect(screen, ARM_BACK, (x + 3, y + 13, 4, 12))
        pygame.draw.rect(screen, SHIRT,     (x + 15, y + 13, 4, 12))
    else:
        pygame.draw.rect(screen, ARM_BACK, (x + 2 - arm_swing // 2, y + 18, 4, 13))
        pygame.draw.rect(screen, SHIRT,     (x + 16 + arm_swing // 2, y + 18, 4, 13))
    # Mini-wapen in de voorste hand als er een zwaard is geselecteerd.
    sel = get_selected_block()
    if sel in WEAPON_DAMAGE:
        wx = x + (20 if facing > 0 else 0)
        pygame.draw.rect(screen, (215, 215, 225), (wx, y + 20, 3, 11))
        pygame.draw.rect(screen, (110, 75, 40), (wx - 1 if facing > 0 else wx + 3,
                                              y + 30, 5, 2))
    # Schoenen
    pygame.draw.rect(screen, (60, 40, 30), (x + 2 + leg_swing // 2, y + 42, 8, 4))
    pygame.draw.rect(screen, (60, 40, 30), (x + 12 - leg_swing // 2, y + 42, 8, 4))

    # Hoofd
    pygame.draw.rect(screen, SKIN, (x + 1, y, PLAYER_WIDTH - 2, 18))
    pygame.draw.rect(screen, HAIR, (x + 1, y, PLAYER_WIDTH - 2, 5))
    pygame.draw.rect(screen, HAIR, (x + 1 if facing > 0 else x + PLAYER_WIDTH - 5, y + 2, 4, 8))

    # Ogen
    eye_x = x + (15 if facing > 0 else 5)
    pygame.draw.rect(screen, BLACK, (eye_x, y + 9, 3, 3))
    # Pupillen
    pygame.draw.rect(screen, WHITE, (eye_x + 1, y + 10, 1, 1))
    # Mond
    pygame.draw.rect(screen, (180, 100, 80), (x + 8, y + 14, 6, 2))


# ---------------------------------------------------------
# HOTBAR + HUD
# ---------------------------------------------------------

def draw_hotbar():
    n = 9  # Hotbar heeft 9 slots
    slot = 48
    gap = 4
    bar_width = n * slot + (n - 1) * gap + 12
    start_x = SCREEN_WIDTH // 2 - bar_width // 2
    start_y = SCREEN_HEIGHT - slot - 16

    for i in range(n):
        x = start_x + i * (slot + gap) + 6
        rect = pygame.Rect(x, start_y, slot, slot)
        background = (210, 185, 90) if i == selected_slot else (65, 65, 65)
        pygame.draw.rect(screen, background, rect, border_radius=4)
        pygame.draw.rect(screen, (220, 220, 220), rect, 2, border_radius=4)

        # Highlight voor geselecteerd
        if i == selected_slot:
            pygame.draw.rect(screen, (255, 255, 200), rect, 3, border_radius=4)

        # Item uit inventory slot
        slot_items = inventory_slots[i]
        if slot_items:
            block_id = list(slot_items.keys())[0]
            count = slot_items[block_id]
            icon = pygame.transform.scale(BLOCK_SURFACES[block_id], (30, 30))
            screen.blit(icon, (x + 9, start_y + 5))

            if count > 1:
                count = small_font.render(str(count), True, WHITE)
                screen.blit(count, (x + slot - 18, start_y + slot - 18))

        number = small_font.render(str((i + 1) % 10), True, WHITE)
        screen.blit(number, (x + 3, start_y + 2))


def draw_hud():
    selected_block = get_selected_block()
    if selected_block:
        label = font.render(f"Blok: {BLOCKS[selected_block]['name']}", True, WHITE)
    else:
        label = font.render("Blok: Geen item", True, (200, 200, 200))
    screen.blit(label, (15, 15))

    # Health bar
    health_width = 200
    health_height = 16
    health_x = SCREEN_WIDTH - health_width - 15
    health_y = 15
    pygame.draw.rect(screen, (60, 60, 60), (health_x, health_y, health_width, health_height), border_radius=4)
    health_fill = int((health / max_health) * health_width)
    health_color = (220, 60, 60) if health < 4 else (220, 180, 60) if health < 7 else (60, 200, 80)
    pygame.draw.rect(screen, health_color, (health_x, health_y, health_fill, health_height), border_radius=4)
    pygame.draw.rect(screen, (200, 200, 200), (health_x, health_y, health_width, health_height), 2, border_radius=4)
    health_text = small_font.render(f"{health}/{max_health}", True, WHITE)
    screen.blit(health_text, (health_x + health_width // 2 - health_text.get_width() // 2, health_y + 2))

    hunger_label = small_font.render(f"Verzadiging: {int(hunger)}/10", True, (245, 205, 105))
    screen.blit(hunger_label, (health_x, health_y + 22))

    # edelsteen-teller
    if gems_collected:
        gem_label = small_font.render(f"Edelstenen: {gems_collected}", True, (140, 255, 210))
        screen.blit(gem_label, (15, 42))

    # dagteller + huidig tutorialdoel (zolang de checklist niet af is)
    day_label = small_font.render(f"Dag {day_count}", True, (200, 210, 235))
    screen.blit(day_label, (SCREEN_WIDTH - day_label.get_width() - 15, 12))
    if not tutorial_done:
        _dn, _nxt = tutorial_progress()
        if _nxt is not None:
            obj = small_font.render(f"Doel: {_nxt[1]}", True, (255, 220, 120))
            screen.blit(obj, (SCREEN_WIDTH - obj.get_width() - 15, 30))

    if UPDATE_MODE:
        hint = small_font.render(
            "Update-modus: MarwanaCraft sluit vanzelf als de update klaar is",
            True, (255, 230, 150))
        hw = hint.get_width()
        screen.blit(hint, (SCREEN_WIDTH // 2 - hw // 2, 12))

    controls = small_font.render(
        "A/D: Bewegen | SPACE: Springen | Links: Mijn | Rechts: Bouwen | F: Gebruik",
        True, WHITE)
    screen.blit(controls, (15, SCREEN_HEIGHT - 92))

    controls2 = small_font.render(
        "1-0: Selecteren | Muiswiel: Wisselen | E: Inventaris | Q: Eten | T: Tutorial",
        True, WHITE)
    screen.blit(controls2, (15, SCREEN_HEIGHT - 74))

    draw_hotbar()

    # selectiekader rond het doelblok
    mx, my = get_mouse_block()
    if in_reach(mx, my):
        rect = pygame.Rect(
            int(mx * TILE - camera_x),
            int(my * TILE - camera_y),
            TILE, TILE)
        pygame.draw.rect(screen, WHITE, rect, 2)


def draw_tutorial():
    """Begeleide checklist: elke stap wordt live afgevinkt zodra je 'm
    hebt gedaan. De eerstvolgende stap wordt extra uitgelicht."""
    panel_w = 580
    panel_h = 70 + len(TUTORIAL_STEPS) * 34 + 26
    panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
    panel.fill((18, 25, 38, 235))
    x, y = SCREEN_WIDTH // 2 - panel_w // 2, SCREEN_HEIGHT // 2 - panel_h // 2
    screen.blit(panel, (x, y))
    pygame.draw.rect(screen, (115, 205, 145), (x, y, panel_w, panel_h), 2, border_radius=12)

    done_count, nxt = tutorial_progress()
    total = len(TUTORIAL_STEPS)
    title = font.render(f"Tutorial — {done_count}/{total}", True, (130, 225, 155))
    screen.blit(title, (x + 20, y + 14))
    if done_count == total:
        done_txt = small_font.render("Alles gedaan — veel plezier! Druk T om te sluiten.",
                                     True, (190, 205, 220))
        screen.blit(done_txt, (x + 20, y + panel_h - 32))

    ty = y + 50
    for key, text, check in TUTORIAL_STEPS:
        try:
            ok = bool(check())
        except Exception:
            ok = False
        is_next = nxt is not None and nxt[0] == key
        if ok:
            marker, mcol, tcol = "OK", (120, 230, 130), (140, 150, 145)
        elif is_next:
            marker, mcol, tcol = ">>", (255, 220, 120), WHITE
        else:
            marker, mcol, tcol = "--", (110, 115, 130), (170, 175, 190)
        m = small_font.render(marker, True, mcol)
        screen.blit(m, (x + 22, ty + 1))
        line = small_font.render(text, True, tcol)
        screen.blit(line, (x + 52, ty))
        if is_next:
            pygame.draw.rect(screen, (255, 220, 120),
                             (x + 14, ty - 4, panel_w - 28, 32), 1, border_radius=6)
        ty += 34

    foot = small_font.render("T of ESC sluit dit paneel — de stappen gaan automatisch.",
                             True, (150, 160, 175))
    screen.blit(foot, (x + 20, y + panel_h - 26))



# ---------------------------------------------------------
# SPELMODI — PARKOUR & TORENKLIM
# ---------------------------------------------------------
# Beide modi hergebruiken de tile-wereld, move_player en de camera.
# .world wordt per mode opnieuw opgebouwd; de overlevingswereld staat
# veilig in world.json omdat alleen de survival-modus save_world() roept.

def _clear_mode_state():
    """Reset alle world-achtige state voor een schone modiworld."""
    global world, decorations, crops, doors, chests, mobs, boss, gems
    global particles, inventory_slots, held_item, _crafting_table_grid
    global _mobs_killed, _blocks_mined, _boss_spawn_score, gems_collected
    global pk_saws, pk_pendulums, pk_zones, runner_obs, dt_targets
    world = {}
    decorations = {}
    crops = {}
    doors = {}
    chests = {}
    mobs = []
    arrows.clear()
    boss = None
    gems = []
    particles = []
    pk_saws = []
    pk_pendulums = []
    pk_zones = []
    runner_obs = []
    dt_targets = []
    inventory_slots = {i: {} for i in range(INVENTORY_SIZE + 9)}
    held_item = None
    _crafting_table_grid.clear()
    _mobs_killed = 0
    _blocks_mined = 0
    _boss_spawn_score = 0
    gems_collected = 0


def _plat(x0, y0, w, h=1, bid=3):
    """Zet een rechthoekig platform van tiles in de world."""
    for dx in range(w):
        for dy in range(h):
            world[(x0 + dx, y0 + dy)] = bid


def _gem_at(wx, wy):
    """Plaats een edelsteen op pixelpositie (voor modes)."""
    gems.append({"x": float(wx), "y": float(wy), "phase": random.uniform(0, 6.28)})


# ---------- PARKOUR ----------

def generate_parkour():
    """Nachtelijke obstructie-course. Physics-gevalideerd (zie
    test_mc_physics): klim<=2 (gap<=3), klim1 (gap<=4), vlak (gap<=4),
    daling1-3 (gap<=5), daling4+ (gap<=6). Movers alleen in
    7-9-gaten. Hoe verder, hoe smaller platforms, meer spikes,
    instortende platforms en zaag-bladen."""
    global world, decorations, gems, particles, mobs, boss, chests, crops, doors
    global day_time, play_time, health, hunger, pk_checkpoints, pk_cp_idx
    global pk_start_time, pk_finish_time, pk_movers, PK_FINISH_X, PK_KILL_Y, PK_COURSE
    global pk_saws, pk_pendulums, pk_zones, pk_combo, pk_flash_t, pk_flash_a, pk_par, pk_stars, crumbling
    global velocity_x, velocity_y, on_ground, facing, coyote_time, eating_timer
    global camera_x, camera_y, _fall_peak_y, _bounce_grace, invulnerable_timer

    _clear_mode_state()
    world = {}
    random.seed()
    pk_saws = []
    pk_pendulums = []
    pk_zones = []
    pk_combo = 0
    pk_flash_t = 0.0
    pk_flash_a = 0.0
    pk_stars = 0
    crumbling = []

    # --- Course genereren met getoetste sprongen + difficulty-ramp ---
    segs = []         # (left, top, w)
    seg_bids = []     # thema-blok per platform
    seg_crumble = []  # True = instortend
    mover_specs = []  # (gap_left, gap_right, y, span_lo, span_hi)
    prev_right = 15      # starteiland x2-15, top=y30
    top = 30
    while prev_right < 285:
        prog = prev_right / 290.0                    # 0->1 over de baan
        want_mover = bool(segs) and random.random() < (0.20 + prog * 0.22) and prev_right < 250
        if want_mover:
            delta = random.choice([-1, 0, 0, 1])
            gap = random.randint(7, 9)
        else:
            r = random.random()
            if r < 0.38:
                delta = random.choice([0, 1, 1, 2]);   gap = random.randint(3, 5 if delta else 4)
            elif r < 0.62:
                delta = -1;                            gap = random.randint(2, 4)
            elif r < 0.78:
                delta = -2;                            gap = random.randint(2, 3)
            else:
                delta = random.choice([4, 4, 5]);       gap = random.randint(3, 6)
        nt = max(14, min(52, top + delta))
        if not want_mover:
            actual = nt - top
            maxgap = 3 if actual <= -2 else (4 if actual in (-1, 0) else (5 if actual <= 3 else 6))
            if gap > maxgap:
                gap = maxgap
        left = prev_right + 1 + gap
        # Platforms krimpen naarmate je verder komt: 5-7 -> 3-4.
        # Elite-secties: smalle balken rond 1/3 en 2/3 van de baan.
        wmax = 7 - int(prog * 4)
        if (0.30 < prog < 0.38) or (0.60 < prog < 0.68):
            wmax = 3
        w = random.randint(max(3, wmax - 2), wmax)
        if left + w > 296:
            w = 296 - left
        if w < 3:
            break
        # Thema: steen -> baksteen -> glowstone (licht aan het eind)
        bid = 3 if prog < 0.40 else (7 if prog < 0.72 else 35)
        segs.append((left, nt, w))
        seg_bids.append(bid)
        seg_crumble.append(prog > 0.50 and random.random() < 0.16)
        if want_mover:
            my = max(top, nt)
            mover_specs.append((prev_right + 1, left - 1, my,
                                prev_right + 2, left - 1 - 4))
        prev_right = left + w - 1
        top = nt

    # --- Finish-eiland: zelfde sprong-logica als elk platform ---
    fx = prev_right + 1 + random.randint(2, 4)
    fy = max(14, min(52, top + random.choice([-1, 0, 1])))
    fw = min(16, WORLD_WIDTH - 4 - fx)
    if fw < 6:
        fx = WORLD_WIDTH - 20
        fw = 16
        fy = max(14, min(52, top))
    _plat(fx, fy, fw, 2, 35)   # gloeiende finish
    PK_FINISH_X = fx
    PK_COURSE = {"segs": list(segs), "finish": (fx, fy, fw),
                 "movers": list(mover_specs), "bids": list(seg_bids),
                 "par": 55.0 + len(segs) * 1.9}

    # Platforms + thema-neerslag: spikes, trampolines, instorting
    for i, (sx, sy, sw) in enumerate(segs):
        bid = seg_bids[i]
        _plat(sx, sy, sw, 1, bid)
        prog = sx / 290.0
        # doornen op het superficie (alleen later, smaller wordende platforms)
        if prog > 0.45 and sw >= 4 and random.random() < 0.16:
            world[(sx + random.randint(1, sw - 2), sy - 1)] = 37
        # trampolines: vaker later
        if random.random() < (0.14 + prog * 0.22) and sw >= 5:
            world[(sx + random.randint(1, sw - 2), sy - 1)] = 36
        # instortende platforms (laat, prefabde set)
        if seg_crumble[i]:
            tiles = {(sx + dx, sy) for dx in range(sw)}
            crumbling.append({"tiles": tiles, "bid": bid,
                              "state": "idle", "t": 0.0})
    _plat(2, 30, 14, 2)    # starteiland

    # --- Movers neerleggen ---
    pk_movers = []
    for i, (gl, gr, my, lo, hi) in enumerate(mover_specs):
        if hi <= lo:
            continue
        mid = (lo + hi) // 2
        m = {"x": float(mid * TILE), "y": my, "w": 4,
             "dir": 1 if i % 2 == 0 else -1,
             "speed": 55.0 + (i % 3) * 18.0,   # px/s — gat per ~2-3 sec
             "minx": float(lo * TILE),
             "maxx": float(hi * TILE),           # linkerrand tile hi
             "ox": mid}
        pk_movers.append(m)
        for dx in range(m["w"]):
            world[(mid + dx, my)] = 4   # houtenrade mover

    # --- Zaag-bladen: in brede late gaten, dwars door het sprongpad ---
    for i in range(len(segs) - 1):
        ax_, ay_, aw_ = segs[i]
        bx_, by_, bw_ = segs[i + 1]
        pr, lf = ax_ + aw_ - 1, bx_
        gap = lf - pr - 1
        if (lf > 150 and gap >= 4 and abs(by_ - ay_) <= 2
                and random.random() < 0.5 and len(pk_saws) < 6):
            low_top = max(ay_, by_)          # rij van het lagre platform
            y_px = low_top * TILE - TILE // 2
            minx = (pr + 1) * TILE + 10
            maxx = lf * TILE - 34
            if maxx > minx + 30:
                pk_saws.append({"x": float(minx), "y": y_px,
                                "dir": 1 if random.random() < 0.5 else -1,
                                "speed": random.uniform(55, 95),
                                "minx": float(minx), "maxx": float(maxx),
                                "cd": 0.0})

    # --- Slinger-zagen: pendulums boven de breedste late gaten ---
    wide = []
    for i in range(len(segs) - 1):
        ax_, ay_, aw_ = segs[i]
        bx_, by_, bw_ = segs[i + 1]
        pr, lf = ax_ + aw_ - 1, bx_
        gap = lf - pr - 1
        if lf > 140 and gap >= 5 and abs(by_ - ay_) <= 2:
            wide.append((pr, lf, ay_, by_))
    random.shuffle(wide)
    for (pr, lf, ay_, by_) in wide[:4]:
        pivx = ((pr + 1 + lf) // 2) * TILE
        pivy = (min(ay_, by_) - 5) * TILE     #ophanging 5 tiles boven het gat
        pk_pendulums.append({"px": float(pivx), "py": float(pivy),
                             "ln": 2.6 * TILE, "ang": 0.0,
                             "av": random.uniform(1.4, 2.0) * random.choice([-1, 1]),
                             "cd": 0.0})
        # lage-gravitatie zone over dit gat: zweef eroverheen
        pk_zones.append({"x0": (pr + 1) * TILE, "x1": lf * TILE,
                         "y0": (min(ay_, by_) - 6) * TILE,
                         "y1": (max(ay_, by_) + 4) * TILE})

    # --- Zwevende trampoline-stenen in  niet-mover gaten ---
    # Springveer-plank midden in het gat: stuiter over de finish.
    mover_gaps = {(gl, gr) for (gl, gr, my, lo, hi) in mover_specs}
    tramp_placed = 0
    for i in range(len(segs) - 1):
        if tramp_placed >= 6:
            break
        ax_, ay_, aw_ = segs[i]
        bx_, by_, bw_ = segs[i + 1]
        pr, lf = ax_ + aw_ - 1, bx_
        gap = lf - pr - 1
        if gap >= 5 and (pr + 1, lf - 1) not in mover_gaps and bx_ > 120:
            mx = (pr + 1 + lf) // 2
            my = max(ay_, by_) - 1     # 1 tile boven het lagre platform
            world[(mx, my)] = 36
            tramp_placed += 1

    pk_par = PK_COURSE["par"]

    # --- Checkpoints ~elke 55 tiles ---
    pk_checkpoints = [(16 * TILE, 28 * TILE)]
    last_cx = 16
    for si, (sx, sy, sw) in enumerate(segs):
        if sx - last_cx >= 52 and not seg_crumble[si]:
            pk_checkpoints.append(((sx + sw // 2) * TILE, (sy - 2) * TILE))
            last_cx = sx
    pk_cp_idx = 0
    pk_start_time = time.time()
    pk_finish_time = None
    PK_KILL_Y = 76 * TILE

    # --- Edelstenen: bogen boven gaten + op platforms ---
    for i in range(len(segs) - 1):
        ax_, ay_, aw_ = segs[i]
        bx_, by_, bw_ = segs[i + 1]
        gap_cx = (ax_ + aw_ + bx_) / 2
        gap_top = min(ay_, by_)
        for k in range(3):
            _gem_at((gap_cx + (k - 1) * 1.5) * TILE,
                    (gap_top - 4 - abs(k - 1)) * TILE)
    for i, (sx, sy, sw) in enumerate(segs):
        if i % 3 == 0 or sx > 200:
            _gem_at((sx + sw // 2) * TILE, (sy - 3) * TILE)

    # Speler op het starteiland — diepe nacht voor de sfeer
    player.x = 8 * TILE
    player.y = 28 * TILE - PLAYER_HEIGHT - 2
    velocity_x = velocity_y = 0.0
    on_ground = False
    facing = 1
    coyote_time = 0.0
    eating_timer = 0.0
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 0.0
    play_time = 0.0
    health = max_health
    hunger = 10.0
    day_time = 0.84   #biespikdonker: sterren, maan, lampen gloeien
    camera_x = max(0, player.centerx - SCREEN_WIDTH / 2)
    camera_y = max(0, player.centery - SCREEN_HEIGHT / 2)



def _update_movers(dt):
    """Schuif de bewegende platforms en herschrijf hun tiles."""
    for m in pk_movers:
        for dx in range(m["w"]):
            world.pop((m["ox"] + dx, m["y"]), None)
        m["x"] += m["dir"] * m["speed"] * dt
        if m["x"] <= m["minx"]:
            m["x"] = m["minx"]; m["dir"] = 1
        elif m["x"] >= m["maxx"]:
            m["x"] = m["maxx"]; m["dir"] = -1
        m["ox"] = int(m["x"] // TILE)
        for dx in range(m["w"]):
            world[(m["ox"] + dx, m["y"])] = 4


def _parkour_respawn():
    """Terug naar het laatst bereikte checkpoint na een val."""
    global velocity_x, velocity_y, on_ground, _fall_peak_y, _bounce_grace
    global invulnerable_timer, pk_combo
    cp = pk_checkpoints[min(pk_cp_idx, len(pk_checkpoints) - 1)]
    player.x = cp[0] - PLAYER_WIDTH / 2
    player.y = cp[1] - PLAYER_HEIGHT - 2
    velocity_x = velocity_y = 0.0
    on_ground = False
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 1.5   # even ademhalen; gevaren pal ernaast
    pk_combo = 0


def _parkour_update(dt):
    global pk_cp_idx, pk_finish_time, gems_collected, pk_stars, pk_combo
    global pk_flash_t, pk_flash_a
    if pk_finish_time is None:
        # Checkpoint bijhouden: welke cp ligt het dichtst voor de speler?
        feet_tx = int(player.centerx // TILE)
        while (pk_cp_idx + 1 < len(pk_checkpoints) and
               feet_tx * TILE >= pk_checkpoints[pk_cp_idx + 1][0]):
            pk_cp_idx += 1
        # Finish: op het eindplatform komen na de finish-lijn
        if on_ground and feet_tx >= PK_FINISH_X:
            pk_finish_time = time.time()
            elapsed = pk_finish_time - pk_start_time
            best = RECORDS.get("parkour_best")
            if best is None or elapsed < best:
                RECORDS["parkour_best"] = round(elapsed, 2)
                _save_records(RECORDS)
            sfx("gem")
            # sterren-rating: hoe closer bij de par, hoe meer sterren
            pk_stars = 3 if elapsed < pk_par else (2 if elapsed < pk_par * 1.45 else 1)
            for _ in range(40):   # confetti-burst
                spawn_debris(player.centerx, player.centery,
                             random.choice([(140, 255, 160), (255, 220, 100),
                                            (120, 200, 255), (255, 140, 200)]), 1)
    # Kill-plane geldt óók ná de finish — anders val je oneindig door.
    if player.y > PK_KILL_Y:
        _parkour_respawn()
    _update_movers(dt)
    _saws_update(dt)
    _saws_collide()
    _pendulums_update(dt)
    _pendulums_collide()
    _crumble_arm_if_grounded()
    _crumble_update(dt)
    before_gems = gems_collected
    update_gems(dt)  # verzamelt coins; spawnt niet in modes (gate in update_gems)
    # air-combo: elke gem zonder de grond te raken verhoogt de streak
    if gems_collected > before_gems:
        pk_combo += 1
    elif on_ground:
        pk_combo = 0
    # lightning: willekeurige flitsen voor de stemming
    pk_flash_t -= dt
    if pk_flash_t <= 0:
        pk_flash_t = random.uniform(6.0, 14.0)
        pk_flash_a = 1.0
    pk_flash_a = max(0.0, pk_flash_a - dt * 5.0)


def _parkour_time_str():
    t = (pk_finish_time or time.time()) - pk_start_time
    return f"{t:.1f}s"


# ---------- INSTORTENDE PLATFORMS (gedeeld door parkour + toren) ----------

def _support_is_crumble():
    """Staat de speler op een platform dat (gaat) instorten?"""
    if not crumbling:
        return False
    stx = int(player.centerx // TILE)
    sty = int(player.bottom // TILE)
    return any((stx, sty) in c["tiles"] for c in crumbling)


def _support_is_lift():
    """Staat de speler op een toren-lift (bid 4)? Die beweegt weg —
    dus geen 'safe' respawn-plek."""
    if not tw_elevators:
        return False
    stx = int(player.centerx // TILE)
    sty = int(player.bottom // TILE)
    return world.get((stx, sty)) == 4


def _crumble_arm_if_grounded():
    """Sta je op een instortend platform? Begin de timer."""
    if not on_ground or not crumbling:
        return
    stx = int(player.centerx // TILE)
    sty = int(player.bottom // TILE)
    for c in crumbling:
        if c["state"] == "idle" and (stx, sty) in c["tiles"]:
            c["state"] = "armed"
            c["t"] = 0.55
            return


def _crumble_update(dt):
    """armed -> tiles weg na 0.55s; gone -> na 3.5s weer terug."""
    for c in crumbling:
        if c["state"] == "armed":
            c["t"] -= dt
            if c["t"] <= 0:
                for t in c["tiles"]:
                    world.pop(t, None)
                c["state"] = "gone"
                c["t"] = 3.5
                tl = list(c["tiles"])
                for t in tl[:4]:
                    spawn_debris(t[0] * TILE + 16, t[1] * TILE + 16,
                                 (125, 112, 96), 5)
        elif c["state"] == "gone":
            c["t"] -= dt
            if c["t"] <= 0:
                for t in c["tiles"]:
                    world[t] = c["bid"]
                c["state"] = "idle"


# ---------- ZAAG-BLADEN (parkour-gevaren) ----------

def _saws_update(dt):
    for s in pk_saws:
        s["x"] += s["dir"] * s["speed"] * dt
        if s["x"] <= s["minx"]:
            s["x"] = s["minx"]; s["dir"] = 1
        elif s["x"] >= s["maxx"]:
            s["x"] = s["maxx"]; s["dir"] = -1
        s["cd"] = max(0.0, s["cd"] - dt)


def _saws_collide():
    global velocity_x, velocity_y
    for s in pk_saws:
        if s["cd"] > 0:
            continue
        r = pygame.Rect(int(s["x"]) - 13, int(s["y"]) - 13, 26, 26)
        pr = pygame.Rect(int(player.x), int(player.y), PLAYER_WIDTH, PLAYER_HEIGHT)
        if r.colliderect(pr):
            s["cd"] = 1.2
            # Eerst wegschieten, dan damage: take_damage kan respawnen
            # (zet velocity op 0) — achteraf schrijven zou de
            # respawn-snelheid overschrijven.
            velocity_y = -280.0
            velocity_x = -facing * 120.0
            take_damage(1)
            spawn_debris(s["x"], s["y"], (220, 80, 70), 8)


# ---------- TORRRN-LIFTS (verticale oscillatie-platforms) ----------

def _update_lifts(dt):
    for m in tw_elevators:
        # Alleen OWN bid-4 tiles pops/schrijft — een lift mag nooit
        # een vreemd platform (of spike/trampoline) overschrijven.
        for dx in range(m["w"]):
            cell = (m["ox"] + dx, m["y"])
            if world.get(cell) == 4:
                world.pop(cell, None)
        m["x"] += m["dir"] * m["speed"] * dt
        if m["x"] <= m["minx"]:
            m["x"] = m["minx"]; m["dir"] = 1
        elif m["x"] >= m["maxx"]:
            m["x"] = m["maxx"]; m["dir"] = -1
        m["ox"] = int(m["x"] // TILE)
        for dx in range(m["w"]):
            cell = (m["ox"] + dx, m["y"])
            if world.get(cell) in (None, 4):
                world[cell] = 4


# ---------- PENDULUMS (slinger-zagen) ----------

def _pendulums_update(dt):
    for p in pk_pendulums:
        p["ang"] += p["av"] * dt
        if p["ang"] > 0.75:
            p["ang"] = 0.75; p["av"] = -abs(p["av"])
        elif p["ang"] < -0.75:
            p["ang"] = -0.75; p["av"] = abs(p["av"])
        p["cd"] = max(0.0, p["cd"] - dt)
        # zaag-positie: pendel onder pivot
        p["sx"] = p["px"] + math.sin(p["ang"]) * p["ln"]
        p["sy"] = p["py"] + math.cos(p["ang"]) * p["ln"]


def _pendulums_collide():
    global velocity_x, velocity_y
    for p in pk_pendulums:
        if p["cd"] > 0 or "sx" not in p:
            continue
        r = pygame.Rect(int(p["sx"]) - 13, int(p["sy"]) - 13, 26, 26)
        pr = pygame.Rect(int(player.x), int(player.y), PLAYER_WIDTH, PLAYER_HEIGHT)
        if r.colliderect(pr):
            p["cd"] = 1.2
            velocity_y = -280.0
            velocity_x = -facing * 120.0
            take_damage(1)
            spawn_debris(p["sx"], p["sy"], (220, 80, 70), 8)


def _draw_pendulums():
    for p in pk_pendulums:
        if "sx" not in p:
            continue
        px = int(p["px"] - camera_x); py = int(p["py"] - camera_y)
        sx = int(p["sx"] - camera_x); sy = int(p["sy"] - camera_y)
        # ketting van pivot naar zaag
        pygame.draw.line(screen, (70, 70, 80), (px, py), (sx, sy), 3)
        pygame.draw.circle(screen, (120, 120, 130), (px, py), 5)
        ang = time.time() * 14
        pygame.draw.circle(screen, (190, 55, 55), (sx, sy), 14)
        pygame.draw.circle(screen, (235, 225, 205), (sx, sy), 8)
        for k in range(8):
            a = ang + k * math.pi / 4
            pygame.draw.line(screen, (215, 215, 230),
                             (sx + math.cos(a) * 8, sy + math.sin(a) * 8),
                             (sx + math.cos(a) * 15, sy + math.sin(a) * 15), 3)


# ---------- LAGE-GRAVITATIE ZONES ----------

def _grav_scale_at():
    """1.0 normaal; ~0.45 in een lage-gravitatie zone (alleen parkour)."""
    if game_mode != "parkour" or not pk_zones:
        return 1.0
    px, py = player.centerx, player.centery
    for z in pk_zones:
        if z["x0"] <= px <= z["x1"] and z["y0"] <= py <= z["y1"]:
            return 0.45
    return 1.0


def _draw_zones():
    """Zichtbare rand om lage-grav zones: lichtblauwe waas."""
    if game_mode != "parkour":
        return
    for z in pk_zones:
        x0 = int(z["x0"] - camera_x); y0 = int(z["y0"] - camera_y)
        x1 = int(z["x1"] - camera_x); y1 = int(z["y1"] - camera_y)
        if x1 < 0 or x0 > SCREEN_WIDTH or y1 < 0 or y0 > SCREEN_HEIGHT:
            continue
        surf = pygame.Surface((x1 - x0, y1 - y0), pygame.SRCALPHA)
        surf.fill((90, 170, 255, 26))
        screen.blit(surf, (x0, y0))
        pygame.draw.rect(screen, (140, 200, 255, 160),
                         pygame.Rect(x0, y0, x1 - x0, y1 - y0), 2)


def _draw_runner_obs():
    """Obstakels als doorn-struiken op de grond."""
    for o in runner_obs:
        sx = int(o["x"] - camera_x)
        sy = int(o["y"] - camera_y)
        sw = int(o["w"])
        if not (-60 < sx < SCREEN_WIDTH + 60):
            continue
        # driehoekige doorns
        for k in range(int(o["w"]) // 14 + 1):
            bx = sx + k * 14
            pygame.draw.polygon(screen, (90, 90, 100),
                                [(bx, sy + int(o["h"])), (bx + 7, sy), (bx + 14, sy + int(o["h"]))])
        pygame.draw.rect(screen, (60, 60, 70),
                         (sx, sy + int(o["h"]) - 6, sw, 6))


def _draw_doelwit_targets():
    """Doelwitten: rode-rode cirkels met krimpende timer-ring."""
    for t in dt_targets:
        sx = int(t["x"] - camera_x)
        sy = int(t["y"] - camera_y)
        if not (-40 < sx < SCREEN_WIDTH + 40 and -40 < sy < SCREEN_HEIGHT + 40):
            continue
        frac = max(0.0, t["t"] / t["max_t"])
        pygame.draw.circle(screen, (200, 45, 45), (sx, sy), int(t["r"]))
        pygame.draw.circle(screen, (240, 230, 220), (sx, sy), int(t["r"] * 0.62))
        pygame.draw.circle(screen, (200, 45, 45), (sx, sy), int(t["r"] * 0.3))
        # timer-ring: bogen die dichtloopt
        col = (140, 255, 140) if frac > 0.4 else (255, 120, 90)
        pygame.draw.arc(screen, col,
                        (sx - int(t["r"]) - 5, sy - int(t["r"]) - 5,
                         int(t["r"] * 2) + 10, int(t["r"] * 2) + 10),
                        -math.pi / 2, -math.pi / 2 + frac * math.pi * 2, 3)


def _draw_saws():
    for s in pk_saws:
        sx = int(s["x"] - camera_x)
        sy = int(s["y"] - camera_y)
        if not (-40 < sx < SCREEN_WIDTH + 40 and -40 < sy < SCREEN_HEIGHT + 40):
            continue
        ang = time.time() * 14
        pygame.draw.circle(screen, (190, 55, 55), (sx, sy), 14)
        pygame.draw.circle(screen, (235, 225, 205), (sx, sy), 8)
        for k in range(8):
            a = ang + k * math.pi / 4
            pygame.draw.line(screen, (215, 215, 230),
                             (sx + math.cos(a) * 8, sy + math.sin(a) * 8),
                             (sx + math.cos(a) * 15, sy + math.sin(a) * 15), 3)


# ---------- MODE-WELDRAWING: vlaggen, labels, Licht ----------

def _draw_pk_flags():
    """Checkpoint-vlaggetjes: groen=reached, grijs=nog te gaan."""
    for i, (cx, cy) in enumerate(pk_checkpoints):
        sx = int(cx - camera_x)
        sy = int(cy - camera_y)
        if not (-30 < sx < SCREEN_WIDTH + 30):
            continue
        reached = i <= pk_cp_idx
        col = (90, 220, 120) if reached else (120, 125, 135)
        base_y = sy + 2 * TILE          # platform-oppervlak
        pygame.draw.line(screen, (95, 72, 45), (sx, sy), (sx, base_y), 3)
        pygame.draw.polygon(screen, col,
                            [(sx, sy - 44), (sx + 26, sy - 36), (sx, sy - 28)])
        if reached:
            pygame.draw.circle(screen, (140, 255, 160), (sx + 5, sy - 6), 3)


def _draw_mode_labels():
    """START-/FINISH-banners in world-ruimte."""
    if game_mode != "parkour":
        return
    fx, fy, fw = PK_COURSE["finish"] if PK_COURSE else (0, 0, 0)
    if fx:
        sx = int((fx + fw // 2) * TILE - camera_x)
        sy = int(fy * TILE - camera_y)
        s = font.render("FINISH", True, (140, 255, 160))
        screen.blit(s, (sx - s.get_width() // 2, sy - 52))
    sx = int(9 * TILE - camera_x)
    sy = int(28 * TILE - camera_y)
    s = small_font.render("START", True, (200, 205, 215))
    screen.blit(s, (sx - s.get_width() // 2, sy - 40))


def _draw_tower_marks():
    """Hoogte-markeringen langs de schachtwand (elke 10 tiles)."""
    if TW_BASE_Y <= 0:
        return
    for h in range(10, int(TW_BASE_Y) - 6, 10):
        sx = int(4 * TILE - camera_x)
        sy = int((TW_BASE_Y - h) * TILE - camera_y)
        if not (-20 < sx < SCREEN_WIDTH + 20 and -20 < sy < SCREEN_HEIGHT + 20):
            continue
        s = small_font.render(f"{h}m", True, (140, 150, 170))
        screen.blit(s, (sx - s.get_width() // 2, sy))


def _draw_mode_extras():
    """Alles wat de extramodi bovenop de wereld tekenen."""
    if game_mode == "parkour":
        _draw_pk_flags()
        _draw_saws()
        _draw_pendulums()
        _draw_zones()
        _draw_mode_labels()
        # lightning-flash over alles
        if pk_flash_a > 0.02:
            fl = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            fl.fill((220, 225, 255, int(150 * pk_flash_a)))
            screen.blit(fl, (0, 0))
    elif game_mode == "tower":
        _draw_tower_marks()
        _draw_saws()
        _draw_pendulums()
        if pk_flash_a > 0.02:
            fl = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
            fl.fill((220, 225, 255, int(120 * pk_flash_a)))
            screen.blit(fl, (0, 0))
    elif game_mode == "runner":
        _draw_runner_obs()
    elif game_mode == "doelwit":
        _draw_doelwit_targets()


# ---------- TORENKLIM ----------

def generate_tower():
    """Verticale nachtklim-tocht met ALTIJD haalbare sprongen.
    Physics: elke platformstap is exact 3 rijen (=96px) omhoog — nodig
    voor headroom (speler is 46px; met 1-2 rijen botste de sprong tegen
    de onderkant van het platform erboven). Horizontale rand-gap <=2
    (<=1 hoog in de toren), strakker naarmate je hoger komt. De sprong
    in tower-modus is versterkt (JUMP_STRENGTH*1.3).
    Thema: steen -> baksteen -> glowstone. Bovenin: spikes en
    instortende platforms. Finish = 2 tiles boven het laatste platform."""
    global world, decorations, gems, particles, mobs, boss, chests, crops, doors
    global day_time, play_time, health, hunger, velocity_x, velocity_y
    global on_ground, facing, coyote_time, eating_timer, camera_x, camera_y
    global _fall_peak_y, _bounce_grace, invulnerable_timer
    global tw_lives, tw_last_safe, tw_max_height, tw_over, tw_won, tw_start_y
    global tw_kill_y, TW_FINISH, TW_PLATS, crumbling, tw_elevators, TW_BASE_Y
    global pk_flash_t, pk_flash_a

    _clear_mode_state()
    world = {}
    crumbling = []
    tw_elevators = []
    pk_flash_t = 0.0
    pk_flash_a = 0.0

    x0, x1 = 5, 22           # schacht van 18 tiles breed
    base_y = 94              # vloer onderin
    TW_BASE_Y = base_y
    _plat(x0 - 2, base_y, (x1 - x0) + 6, 3)   # dikke vloer
    tw_kill_y = (base_y + 4) * TILE  # onder de vloer = leven verloren

    widths = [6, 6, 5, 5, 4, 4, 4, 3, 3, 3, 3, 3]
    wi = 0
    gems_left = 10
    plats = []               # (left, top_row, w)
    px = random.randint(x0, x1 - widths[0] + 1)
    py = base_y - 2
    _plat(px, py, widths[0])
    plats.append((px, py, widths[0]))
    wi = 1
    if gems_left > 0 and random.random() < 0.4:
        _gem_at((px + widths[0] // 2) * TILE, (py - 3) * TILE)
        gems_left -= 1

    # Doel: row ~6 — de toren is merkbaar hoger dan voorheen (was ~10).
    # Finish komt dan ~3 rijen hoger uit.
    while plats[-1][1] > 6:
        pl, pt, pw = plats[-1]
        w = widths[min(wi, len(widths) - 1)]
        wi += 1
        # Verplichte stap = 3 rijen: met 1-2 rijen was de headroom boven een
        # platform (rise-1)*32 = 0-32px kleiner dan de speler (46px) — dan
        # botst de speler met de onderkant van het platform erboven.
        rise = 3
        gmax = 2
        if pt < 48:                     # hoger = strakker
            gmax = 1
        ny = pt - rise
        # Thema-band: diep=steen, midden=baksteen, top=glowstone
        bid = 3 if ny > 65 else (7 if ny > 32 else 35)
        lo = max(x0, pl - w - gmax)
        hi = min(x1 - w + 1, pl + pw + gmax)
        # Min-ofset ~2 tiles tussen de platform-middens: een (bijna)
        # exact bovenliggend platform is onhaalbaar — de sprong moet van
        # opzij komen. mid = nx-waarde met offset 0; filter de range.
        mid = pl + pw / 2 - w / 2
        cands = [v for v in range(lo, hi + 1) if abs(v - mid) >= 2] \
            if hi >= lo else []
        if cands:
            nx = random.choice(cands)
        elif hi >= lo:
            nx = random.randint(lo, hi)   # schacht te smal: toch willekeurig
        else:
            nx = max(x0, min(x1 - w + 1, pl + pw // 2 - w // 2))
        _plat(nx, ny, w, 1, bid)
        plats.append((nx, ny, w))
        # trampoline op bredere platforms: stuiter 2-3 platforms over
        if w >= 4 and random.random() < 0.10:
            world[(nx + random.randint(1, w - 2), ny - 1)] = 36
        # spikes: vaker en hogerop — de klim iskeveller dan hij LOOKT
        if w >= 3 and ny < 70 and random.random() < 0.18:
            for _ in range(2 if w >= 4 and random.random() < 0.3 else 1):
                world[(nx + random.randint(0, w - 1), ny - 1)] = 37
        # instortende platforms in de upperhelft, sneller gekald Dan
        if ny < 65 and random.random() < 0.22:
            tiles = {(nx + dx, ny) for dx in range(w)}
            crumbling.append({"tiles": tiles, "bid": bid,
                              "state": "idle", "t": 0.0})
        if gems_left > 0 and random.random() < 0.4:
            _gem_at((nx + w // 2) * TILE, (ny - 3) * TILE)
            gems_left -= 1

    # --- Toren-lifts: zwevende platforms die horizontaal oscilleren.
    # Pure bonus-route — de normale platforms blijven de hoofdmoot.
    # BELANGRIJK: de sweep moet binnen een x-venster blijven dat op
    # rijen lr-1..lr+1 vrij is van álle tiles — anders wist de lift
    # bij elke doorkomst de hoofdpads-tegels (permanente gaten).
    lift_rows = [p[1] for p in plats if 30 < p[1] < 75]
    random.shuffle(lift_rows)
    for lr in lift_rows[:4]:
        lw = random.choice([3, 4])
        # vrije tile-x's in de obstakelzone (lift zelf nog niet gezet)
        blocked = set()
        for (tx, ty), bid in world.items():
            if ty in (lr - 1, lr, lr + 1):
                blocked.add(tx)
        # breedste aaneengesloten vrije run binnen de schacht
        best_len, best_w0 = 0, x0
        cur_start = None
        for tx in range(x0, x1 + 2):
            free = tx <= x1 and tx not in blocked
            if free and cur_start is None:
                cur_start = tx
            elif not free and cur_start is not None:
                if tx - cur_start > best_len:
                    best_len, best_w0 = tx - cur_start, cur_start
                cur_start = None
        run_len, w0 = best_len, best_w0
        w1 = w0 + run_len - 1                      # laatste vrije tile
        # Sweep-venster mag het platform op lr+3 (de afzet voor de sprong
        # ernaartoe) niet volledig bedekken — anders bonkt de sprong op de
        # onderkant van de lift en is dat platform onbespeelbaar.
        below = [tx for tx in range(x0, x1 + 1)
                 if world.get((tx, lr + 3)) is not None]
        wins = []
        if below:
            bx0, bx1 = min(below), max(below) + 1
            if bx1 <= w1 - lw + 1:                 # lift volledig rechts
                wins.append((bx1, w1 - lw + 1))
            if bx0 - lw >= w0:                     # volledig links
                wins.append((w0, bx0 - lw))
            if bx0 + 2 <= w1 - lw + 1:             # 2 kolommen vrij
                wins.append((bx0 + 2, w1 - lw + 1))
            if w0 <= bx1 - lw - 2:
                wins.append((w0, bx1 - lw - 2))
            if bx0 + 1 <= w1 - lw + 1:             # 1 kolom vrij
                wins.append((bx0 + 1, w1 - lw + 1))
            if w0 <= bx1 - lw - 1:
                wins.append((w0, bx1 - lw - 1))
        else:
            wins.append((w0, w1 - lw + 1))
        wins = [c for c in wins if c[0] <= c[1]]
        if not wins:
            continue
        # Breedste sweep; bij gelijke breedte het venster zonder overlap.
        lmin, lmax = max(wins, key=lambda c: (c[1] - c[0], c[0] != w0))
        lx = random.randint(lmin, lmax)
        _plat(lx, lr, lw, 1, 4)
        tw_elevators.append({"x": float(lx * TILE), "y": lr,
                             "w": lw, "dir": 1 if random.random() < 0.5 else -1,
                             "speed": 22.0 + random.random() * 14.0,
                             "minx": float(lmin * TILE), "maxx": float(lmax * TILE),
                             "ox": lx})

    # --- Zaag-bladen in de schacht: horizontale vegers op spronghoogte.
    # Ze staan 2 rijen boven een platform = midden in het sprongpad naar
    # het volgende; timing-obstacle dat de klim echtSpain.
    saw_rows = [p[1] - 2 for p in plats if 14 < p[1] - 2 < 80]
    random.shuffle(saw_rows)
    for ry in saw_rows[:7]:
        y_px = ry * TILE - TILE // 2
        minx = (x0 + 1) * TILE + 8
        maxx = (x1) * TILE - 44
        if maxx <= minx + 40:
            continue
        # Hoe hoger, hoe sneller de zaag — de top is de echte test.
        height_boost = 1.0 + max(0.0, (75 - ry) / 75.0) * 0.9
        pk_saws.append({"x": float(minx) if random.random() < 0.5 else float(maxx),
                        "y": float(y_px),
                        "dir": 1 if random.random() < 0.5 else -1,
                        "speed": random.uniform(70, 105) * height_boost,
                        "minx": float(minx), "maxx": float(maxx),
                        "cd": 0.0})

    # --- Slinger-zagen in de schacht: hang van een denkbeeldig
    # gondel-punt boven platformparen; de zaag veegt horizontaal door
    # het sprongpad. Pure timing-obstacle, geen constantes doodsnik.
    pend_rows = [p[1] for p in plats if 24 < p[1] < 72]
    random.shuffle(pend_rows)
    pend_rows = sorted(pend_rows[::max(1, len(pend_rows) // 4)][:4])
    shaft_cx = (x0 + x1) // 2
    for i, pr in enumerate(pend_rows):
        # pivot iets boven het , light offset per pendulum
        pivx = (shaft_cx + random.choice((-4, 0, 4))) * TILE
        pivy = (pr - 6) * TILE
        pk_pendulums.append({"px": float(pivx), "py": float(pivy),
                             "ln": random.uniform(3.6, 4.4) * TILE,
                             "ang": 0.0,
                             "av": random.uniform(1.1, 1.7) * random.choice([-1, 1]),
                             "cd": 0.0})

    # --- Gem-bogen tussen elke ~5e platform ---
    for i in range(2, len(plats) - 1, 5):
        pl, pt, pw = plats[i]
        p2 = plats[i + 1]
        gx = (pl + pw + p2[0]) / 2 * TILE
        gy = (min(pt, p2[1]) - 3) * TILE
        for k in range(3):
            _gem_at(gx + (k - 1) * TILE, gy - abs(k - 1) * 10)

    # Finish-platform: exact 3 rijen boven het laatste (zelfde stap als de
    # rest). Met pt-2 overhing de brede finish het vorige platform en
    # blokkeerde zo de sprong naar de näst-liggende platforms.
    pl, pt, pw = plats[-1]
    fw = 6
    fy = pt - 3
    flo = max(x0, pl - fw - 2)
    fhi = min(x1 - fw + 1, pl + pw + 2)
    fmid = pl + pw / 2 - fw / 2
    fall = list(range(flo, fhi + 1)) if fhi >= flo else []
    # Voorkeur: finish overlapt het vorige platform horizontaal niet —
    # een overhangende finish blokkeert de staan-ruimte én de sprong.
    fno = [v for v in fall if v + fw <= pl or v >= pl + pw]
    foff = [v for v in fall if abs(v - fmid) >= 2]
    if fno:
        fx = random.choice(fno)
    elif foff:
        fx = random.choice(foff)
    elif fall:
        fx = random.choice(fall)
    else:
        fx = max(x0, min(x1 - fw + 1, pl + pw // 2 - fw // 2))
    _plat(fx, fy, fw, 1, 35)   # glowstone-boventop
    TW_FINISH = (fx, fy, fw)
    global TW_PLATS
    TW_PLATS = plats + [(fx, fy, fw)]

    tw_lives = 3
    tw_over = False
    tw_won = False
    tw_max_height = 0.0
    tw_start_y = (base_y - 1) * TILE
    player.x = (x0 + 4) * TILE
    player.y = (base_y - 1) * TILE - PLAYER_HEIGHT - 2
    tw_last_safe = (player.x, player.y)
    velocity_x = velocity_y = 0.0
    on_ground = False
    facing = 1
    coyote_time = 0.0
    eating_timer = 0.0
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 0.0
    play_time = 0.0
    health = max_health
    hunger = 10.0
    day_time = 0.88   # pikdonkere nachtklim
    camera_x = max(0, player.centerx - SCREEN_WIDTH / 2)
    camera_y = max(0, player.centery - SCREEN_HEIGHT / 2)



def _tower_respawn():
    """Val = leven eraf + terug naar het laatste veilige platform."""
    global velocity_x, velocity_y, on_ground, _fall_peak_y, _bounce_grace, tw_lives
    global tw_over, tw_won, invulnerable_timer
    tw_lives -= 1
    if tw_lives <= 0:
        tw_over = True
        tw_won = False
        # Levens op via een schade-pad (spikes/zaag) slaat anders dan
        # de kill-plane-pad in _tower_update het record over.
        if tw_max_height > RECORDS.get("tower_best", 0.0):
            RECORDS["tower_best"] = round(tw_max_height, 1)
            _save_records(RECORDS)
        return
    if tw_last_safe:
        player.x, player.y = tw_last_safe
    else:
        player.x = 9 * TILE
        player.y = 92 * TILE
    velocity_x = velocity_y = 0.0
    on_ground = False
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 1.5


def _tower_update(dt):
    global tw_last_safe, tw_max_height, tw_over, tw_won
    global pk_flash_t, pk_flash_a
    if tw_over:
        return
    # Veiliegste plek bijhouden zodra je staat — maar nooit op een
    # platform dat (gaat) instorten of wegglijdt (lift), anders
    # respawn je in de leegte.
    if on_ground and not _support_is_crumble() and not _support_is_lift():
        tw_last_safe = (player.x, player.y)
    # Hoogterecord bijhouden (tiles geklommen)
    climbed = max(0.0, (tw_start_y - player.y) / TILE)
    if climbed > tw_max_height:
        tw_max_height = climbed
    # Win: op het glowstone-topplatform staan
    if TW_FINISH is not None:
        fx, fy, fw = TW_FINISH
        if (on_ground and abs(player.bottom - fy * TILE) < 6
                and fx * TILE <= player.centerx < (fx + fw) * TILE):
            tw_over = True
            tw_won = True
            if tw_max_height > RECORDS.get("tower_best", 0.0):
                RECORDS["tower_best"] = round(tw_max_height, 1)
                _save_records(RECORDS)
            sfx("gem")
            return
    # Gevallen onder de kill-plane = leven verliezen
    if player.y > tw_kill_y:
        _tower_respawn()
        if tw_over and tw_max_height > RECORDS.get("tower_best", 0.0):
            RECORDS["tower_best"] = round(tw_max_height, 1)
            _save_records(RECORDS)
    _crumble_arm_if_grounded()
    _crumble_update(dt)
    _update_lifts(dt)
    _saws_update(dt)
    _saws_collide()
    _pendulums_update(dt)
    _pendulums_collide()
    update_gems(dt)
    # Willekeurige bliksem-flitsen in de stormcomponents van de toren
    pk_flash_t -= dt
    if pk_flash_t <= 0:
        pk_flash_t = random.uniform(5.0, 11.0)
        pk_flash_a = 1.0
    pk_flash_a = max(0.0, pk_flash_a - dt * 5.0)


# ---------- ARENA (golf-overleving) ----------

def _arena_wave_comp(n):
    """Mob-types voor golf n: echte mix die meeschaalt."""
    pool = ["zombie", "slime"]
    if n >= 3:
        pool += ["spider"] * 2
    if n >= 5:
        pool += ["skeleton"] * 2
    if n >= 7:
        pool += ["creeper"]
    if n >= 9:
        pool += ["bat"] * 2
    count = 3 + n                      # g1=4 ... g10=13
    return [random.choice(pool) for _ in range(count)]


def _arena_build_wave():
    """Queue vullen voor de huidige golf."""
    global arena_queue, arena_phase, arena_spawn_t
    arena_queue = _arena_wave_comp(arena_wave)
    random.shuffle(arena_queue)
    arena_phase = "fight"
    arena_spawn_t = 0.4


def generate_arena():
    """Arena-modus: overleef ARENA_WAVES golven mobs in een omsloten bak."""
    global world, decorations, gems, particles, mobs, boss, chests, crops, doors
    global day_time, play_time, health, hunger, velocity_x, velocity_y
    global on_ground, facing, coyote_time, eating_timer, camera_x, camera_y
    global _fall_peak_y, _bounce_grace, invulnerable_timer
    global arena_wave, arena_phase, arena_break_t, arena_queue, arena_spawn_t
    global arena_over, arena_won, arena_lives, crumbling, tw_elevators, selected_slot

    _clear_mode_state()
    world = {}
    crumbling = []
    tw_elevators = []

    ax0, ay0, ax1, ay_floor = ARENA_BOUNDS
    # Boden + wanden + dak (volledig omsloten — bats kunnen er niet uit)
    _plat(ax0 - 1, ay_floor, (ax1 - ax0) + 3, 1, 3)
    _plat(ax0 - 1, ay0 - 1, 1, ay_floor - ay0 + 2, 3)   # linkermuur
    _plat(ax1, ay0 - 1, 1, ay_floor - ay0 + 2, 3)       # rechtermuur
    _plat(ax0 - 1, ay0 - 1, (ax1 - ax0) + 3, 1, 3)      # plafond
    # Dekking: tweeFTC pijlers
    _plat(ax0 + 5, ay_floor - 3, 2, 3, 7)
    _plat(ax1 - 7, ay_floor - 3, 2, 3, 7)
    _plat((ax0 + ax1) // 2 - 1, ay_floor - 2, 2, 2, 7)

    arena_wave = 1
    arena_lives = 3
    arena_over = False
    arena_won = False
    arena_break_t = 0.0
    arena_queue = []
    arena_spawn_t = 0.0
    _arena_build_wave()

    # Startuitrusting: diamanten zwaard (5 dmg) — zonder wapen zijn de
    # latere golven (hp +wave//3) practically ondoodbaar.
    inventory_slots[0] = {43: 1}
    selected_slot = 0

    player.x = ((ax0 + ax1) // 2) * TILE
    player.y = ay_floor * TILE - PLAYER_HEIGHT - 2
    velocity_x = velocity_y = 0.0
    on_ground = False
    facing = 1
    coyote_time = 0.0
    eating_timer = 0.0
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 0.0
    play_time = 0.0
    health = max_health
    hunger = 10.0
    day_time = 0.45              # schemer —Geen volle zon in de arena
    camera_x = max(0, player.centerx - SCREEN_WIDTH / 2)
    camera_y = max(0, player.centery - SCREEN_HEIGHT / 2)


def _arena_spawn_one():
    """Eén mob uit de queue op een willekeurige plek op de arena-vloer."""
    if not arena_queue:
        return
    mtype = arena_queue.pop()
    ax0, _ay0, ax1, ay_floor = ARENA_BOUNDS
    x = random.randint((ax0 + 1) * TILE, (ax1 - 1) * TILE)
    # niet pal naast de speler spawnen
    if abs(x - player.centerx) < 3 * TILE:
        x = random.randint((ax0 + 1) * TILE, (ax1 - 1) * TILE)
    y = ay_floor * TILE - 6
    hp_base = {"zombie": 3, "slime": 2, "spider": 2, "skeleton": 2,
               "creeper": 4, "bat": 1}.get(mtype, 2)
    max_hp = hp_base + mob_hp_bonus() + arena_wave // 3
    mobs.append({"type": mtype, "x": float(x), "y": float(y),
                 "vx": 0, "vy": 0, "hp": max_hp, "max_hp": max_hp,
                 "phase": random.uniform(0, 6.28),
                 "shoot_t": random.uniform(1.0, 2.0),
                 "hop_t": random.uniform(0.5, 1.5),
                 "fuse": -1.0, "wander_t": 1.0})
    spawn_debris(x, y, (200, 80, 255), 10)


def _arena_update(dt):
    global arena_wave, arena_phase, arena_break_t, arena_spawn_t
    global arena_over, arena_won, health
    if arena_over or arena_won:
        return
    alive = sum(1 for m in mobs if not m.get("passive"))
    if arena_phase == "fight":
        # gestagede spawns
        if arena_queue:
            arena_spawn_t -= dt
            if arena_spawn_t <= 0:
                arena_spawn_t = 0.7
                _arena_spawn_one()
        elif alive == 0:
            # golf gepakt
            if arena_wave >= ARENA_WAVES:
                arena_won = True
                if RECORDS.get("arena_best", 0) < ARENA_WAVES:
                    RECORDS["arena_best"] = ARENA_WAVES
                    _save_records(RECORDS)
                sfx("gem")
                return
            arena_phase = "break"
            arena_break_t = 4.0
            health = min(max_health, health + 2)   # adempauze-heal
            sfx("click")
    else:  # break
        arena_break_t -= dt
        if arena_break_t <= 0:
            arena_wave += 1
            _arena_build_wave()
    update_mobs(dt)   # update_mobs roept zelf update_arrows aan


def _arena_gameover():
    """Dood in de arena: record opslaan, geen respawn."""
    global arena_over
    arena_over = True
    best = RECORDS.get("arena_best", 0)
    if arena_wave - 1 > best:
        RECORDS["arena_best"] = arena_wave - 1
        _save_records(RECORDS)
    sfx("hurt")


def _arena_attack():
    """Linkerklik in de arena: ONLY mobs raken — nooit blokken breken
    (de wand is de vijand-grens; mijnen zou hem openbreken)."""
    global _mobs_killed
    mx, my = get_mouse_block()
    mouse_world_x = mx * TILE + TILE // 2
    mouse_world_y = my * TILE + TILE // 2
    dmg = weapon_damage(get_selected_block())
    for mob in list(mobs):
        dist = math.hypot(mob["x"] - mouse_world_x, mob["y"] - mouse_world_y)
        if dist < 36 and in_reach(mx, my):
            mob["hp"] -= dmg
            spawn_debris(mob["x"], mob["y"], (200, 100, 100), 5)
            sfx("mine")
            if mob["hp"] <= 0:
                mobs.remove(mob)
                spawn_debris(mob["x"], mob["y"], (100, 200, 100), 12)
                _mobs_killed += 1
                check_achievement("mob_killer", _mobs_killed >= 5)
                sfx("gem")
            return


# ---------- RUNNER (endless-hardloop) ----------

def _runner_tile_top(x):
    """Hoogste solidity-rij op kolom x (voor obstakel-plaatsing)."""
    for y in range(RUNNER_GROUND_Y - 4, RUNNER_GROUND_Y + 4):
        if (x, y) in world:
            return y * TILE
    return RUNNER_GROUND_Y * TILE


def _runner_ensure(px):
    """Genereer wereld tiles + obstakels tot voorbij px + marge.
    Grond is oneindig; gaten (2-3 tiles) en obstakel-rects worden
    seeded per kolom — deterministisch per(run_distance)."""
    global runner_gen_x, runner_safe_until
    target = int(px // TILE) + 90
    x = runner_gen_x
    while x < target:
        # Grond: rij RUNNER_GROUND_Y (gras) + 1 rij steen eronder.
        # Gat: ~9% kans, breedte 2-4, maar min. 9 tiles gewoon grond ertussen.
        gap_w = 0
        if x > 30 and x >= runner_safe_until:
            diff = min(1.0, runner_dist / 400.0)
            if random.random() < 0.07 + 0.05 * diff:
                gap_w = random.choice((2, 2, 3, 3, 4))
        if gap_w:
            runner_safe_until = x + gap_w + 9
            x += gap_w
            runner_gen_x = x
            continue
        _plat(x, RUNNER_GROUND_Y, 1, 2, 1 if random.random() < 0.7 else 3)
        # Obstakel: ~6% per kolom, alleen op niet-verloop-kolommen.
        # We plaatsen rects op de grond; spawn-cooldown voorkomt stapels.
        if x > 40 and random.random() < 0.055:
            ow = random.choice((1, 1, 2)) * TILE
            top = _runner_tile_top(x) - random.choice((14, 22, 30))
            runner_obs.append({"x": float(x * TILE), "y": float(top),
                               "w": float(ow), "h": float(RUNNER_GROUND_Y * TILE - top)})
        x += 1
    runner_gen_x = max(runner_gen_x, x)


def _runner_cull(px):
    """Verwijder tiles en obstakels ver achter de speler."""
    cut = int(px // TILE) - 12
    for k in [k for k in world if k[0] < cut]:
        world.pop(k, None)
    runner_obs[:] = [o for o in runner_obs if o["x"] + o["w"] > cut * TILE]


def generate_runner():
    """Marwan Runner: oneindig rennen, spring over gaten en obstakels."""
    global world, decorations, gems, particles, mobs, boss, chests, crops, doors
    global day_time, play_time, health, hunger, velocity_x, velocity_y
    global on_ground, facing, coyote_time, eating_timer, camera_x, camera_y
    global _fall_peak_y, _bounce_grace, invulnerable_timer, selected_slot
    global runner_dist, runner_speed, runner_gen_x, runner_safe_until
    global runner_obs, runner_over
    global crumbling, tw_elevators

    _clear_mode_state()
    world = {}
    crumbling = []
    tw_elevators = []
    runner_obs = []
    runner_over = False
    runner_dist = 0.0
    runner_speed = RUNNER_BASE_SPEED
    runner_gen_x = 0
    runner_safe_until = 0
    random.seed()   # verse baan elke run — échte random generatie

    # Start-platform: 40 tiles gras, dan neemt de generator over.
    _plat(0, RUNNER_GROUND_Y, 40, 3, 1)
    _plat(0, RUNNER_GROUND_Y + 1, 40, 2, 3)
    runner_gen_x = 40

    player.x = 6 * TILE
    player.y = RUNNER_GROUND_Y * TILE - PLAYER_HEIGHT - 2
    _runner_ensure(player.x + SCREEN_WIDTH * 1.5)
    velocity_x = velocity_y = 0.0
    on_ground = False
    facing = 1
    coyote_time = 0.0
    eating_timer = 0.0
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 0.0
    play_time = 0.0
    health = max_health
    hunger = 10.0
    day_time = 0.3              # late middag —-readable
    camera_x = max(0, player.centerx - SCREEN_WIDTH / 2)
    camera_y = max(0, player.centery - SCREEN_HEIGHT / 2)


def _runner_update(dt):
    """Auto-run + obstakel-collision + records."""
    global runner_dist, runner_speed, runner_over
    if runner_over:
        return
    # snelheid loopt op met afstand
    runner_speed = min(RUNNER_MAX_SPEED,
                       RUNNER_BASE_SPEED + runner_dist * 0.9)
    runner_dist += runner_speed * dt / TILE
    _runner_ensure(player.x + SCREEN_WIDTH * 1.5)
    _runner_cull(player.x)

    # obstakel-collision (AABB)
    px0, py0 = player.x, player.y
    px1, py1 = player.x + PLAYER_WIDTH, player.y + PLAYER_HEIGHT
    for o in runner_obs:
        if px1 > o["x"] and px0 < o["x"] + o["w"] \
                and py1 > o["y"] and py0 < o["y"] + o["h"]:
            _runner_gameover()
            return
    # val door een gat
    if player.y > RUNNER_KILL_Y:
        _runner_gameover()
        return
    # record
    if runner_dist > RECORDS.get("runner_best", 0.0):
        RECORDS["runner_best"] = round(runner_dist, 1)


def _runner_gameover():
    global runner_over
    runner_over = True
    best = RECORDS.get("runner_best", 0.0)
    RECORDS["runner_best"] = round(max(best, runner_dist), 1)
    _save_records(RECORDS)
    sfx("hurt")


# ---------- DOELWIT (target rush) ----------

def _doelwit_spawn():
    """Eén target in de zichtbare zona (net boven de grond)."""
    global dt_targets, dt_spawn_t
    ax = camera_x + 60
    aw = SCREEN_WIDTH - 120
    ay = camera_y + 90
    ah = SCREEN_HEIGHT - 260
    r = random.uniform(16, 24)
    dt_targets.append({
        "x": float(random.uniform(ax + r, ax + aw - r)),
        "y": float(random.uniform(ay + r, ay + ah - r)),
        "r": r,
        "t": 2.6,
        "max_t": 2.6,
        "vx": random.uniform(-26, 26),
        "vy": random.uniform(-14, 14),
    })


def generate_doelwit():
    """Doelwit: klik de targets — 3 missers = game over, score = hits."""
    global world, decorations, gems, particles, mobs, boss, chests, crops, doors
    global day_time, play_time, health, hunger, velocity_x, velocity_y
    global on_ground, facing, coyote_time, eating_timer, camera_x, camera_y
    global _fall_peak_y, _bounce_grace, invulnerable_timer, selected_slot
    global dt_score, dt_lives, dt_targets, dt_spawn_t, dt_last_hit, dt_combo, dt_over
    global crumbling, tw_elevators

    _clear_mode_state()
    world = {}
    crumbling = []
    tw_elevators = []
    dt_targets = []
    dt_over = False
    dt_score = 0
    dt_lives = 3
    dt_spawn_t = 0.8
    dt_last_hit = -99.0
    dt_combo = 0

    # Speelveld: scène met eenexercise-lijn gras + wat decoratie.
    _plat(0, 20, 34, 1, 1)
    _plat(4, 21, 2, 2, 3)
    _plat(26, 21, 2, 2, 3)

    player.x = 17 * TILE - PLAYER_WIDTH // 2
    player.y = 20 * TILE - PLAYER_HEIGHT - 2
    velocity_x = velocity_y = 0.0
    on_ground = True
    facing = 1
    coyote_time = 0.0
    eating_timer = 0.0
    _fall_peak_y = None
    _bounce_grace = False
    invulnerable_timer = 0.0
    play_time = 0.0
    health = max_health
    hunger = 10.0
    day_time = 0.35
    camera_x = 0
    camera_y = 0


def _doelwit_attack():
    """Linkerklik: alle targets binnen strike-afstand van de cursor raken."""
    global dt_score, dt_combo, dt_last_hit
    mx, my = pygame.mouse.get_pos()
    wx, wy = mx + camera_x, my + camera_y
    hit = False
    for t in list(dt_targets):
        if math.hypot(t["x"] - wx, t["y"] - wy) <= t["r"] + 10:
            dt_targets.remove(t)
            hit = True
            # combo: hits binnen 0.9s van elkaar
            now = play_time
            dt_combo = dt_combo + 1 if now - dt_last_hit < 0.9 else 1
            dt_last_hit = now
            gained = 1 + (dt_combo - 1) // 3   # elke 3e combo-hit = bonus
            dt_score += gained
            spawn_debris(t["x"], t["y"], (255, 220, 80), 14)
            sfx("gem")
    if not hit:
        dt_combo = 0


def _doelwit_update(dt):
    """Targets spawnen/verouderen; missers kosten een leven."""
    global dt_spawn_t, dt_lives, dt_over, dt_combo
    if dt_over:
        return
    # spawn-rate stijgt met score
    interval = max(0.38, 0.95 - dt_score * 0.012)
    dt_spawn_t -= dt
    if dt_spawn_t <= 0 and len(dt_targets) < 7:
        dt_spawn_t = interval
        _doelwit_spawn()
    for t in list(dt_targets):
        t["t"] -= dt
        t["x"] += t["vx"] * dt
        t["y"] += t["vy"] * dt
        # stuiter binnen het veld
        if t["x"] < camera_x + 50 or t["x"] > camera_x + SCREEN_WIDTH - 50:
            t["vx"] *= -1
        if t["y"] < camera_y + 70 or t["y"] > camera_y + SCREEN_HEIGHT - 230:
            t["vy"] *= -1
        if t["t"] <= 0:
            dt_targets.remove(t)
            dt_lives -= 1
            dt_combo = 0
            spawn_debris(t["x"], t["y"], (255, 90, 90), 8)
            sfx("hurt")
            if dt_lives <= 0:
                _doelwit_gameover()
                return
    # record
    if dt_score > RECORDS.get("doelwit_best", 0):
        RECORDS["doelwit_best"] = dt_score


def _doelwit_gameover():
    global dt_over
    dt_over = True
    RECORDS["doelwit_best"] = max(RECORDS.get("doelwit_best", 0), dt_score)
    _save_records(RECORDS)
    sfx("hurt")


# ---------- MODE BELEID (start/herschrijf/HUD) ----------

def _start_mode(mode):
    """Zet game_mode en bouwt de juiste wereld."""
    global game_mode, state, tutorial_visible
    # Wegswitchen uit survival: bewaar eerst — de world-dict wordt anders
    # overschreven door het parkour-/torenlevel.
    if game_mode == "survival" and mode != "survival" and state == STATE_PLAY:
        save_world()
    if mode == "survival":
        game_mode = "survival"
        if has_save():
            load_world()
        else:
            new_game()
        state = STATE_PLAY
        tutorial_visible = False
    elif mode == "parkour":
        game_mode = "parkour"
        generate_parkour()
        state = STATE_PLAY
        tutorial_visible = False
    elif mode == "tower":
        game_mode = "tower"
        generate_tower()
        state = STATE_PLAY
        tutorial_visible = False
    elif mode == "arena":
        game_mode = "arena"
        generate_arena()
        state = STATE_PLAY
        tutorial_visible = False
    elif mode == "runner":
        game_mode = "runner"
        generate_runner()
        state = STATE_PLAY
        tutorial_visible = False
    elif mode == "doelwit":
        game_mode = "doelwit"
        generate_doelwit()
        state = STATE_PLAY
        tutorial_visible = False


def _restart_mode():
    """Opnieuw beginnen in de huidige mode (F1 / pauze-knop)."""
    if game_mode == "survival":
        new_game()
    elif game_mode == "parkour":
        generate_parkour()
        state = STATE_PLAY
    elif game_mode == "tower":
        generate_tower()
        state = STATE_PLAY
    elif game_mode == "arena":
        generate_arena()
        state = STATE_PLAY
    elif game_mode == "runner":
        generate_runner()
        state = STATE_PLAY
    elif game_mode == "doelwit":
        generate_doelwit()
        state = STATE_PLAY


def draw_mode_hud():
    """HUD voor parkour en toren - geen health/hotbar, wel score/tijd."""
    if game_mode == "parkour":
        t = _parkour_time_str()
        best = RECORDS.get("parkour_best")
        best_s = f"{best:.1f}s" if best else "--"
        lines = [
            (f"Tijd: {t}", (255, 230, 140)),
            (f"Edelstenen: {gems_collected}", (140, 255, 210)),
            (f"Checkpoint: {pk_cp_idx + 1}/{len(pk_checkpoints)}", (180, 200, 255)),
            (f"Beste: {best_s}", (200, 205, 215)),
        ]
        if pk_combo >= 2:
            lines.append((f"Combo x{pk_combo}!", (255, 200, 90)))
        if pk_finish_time is not None:
            lines.insert(0, ("FINISH!", (140, 255, 160)))
            lines.insert(1, ("*" * pk_stars, (255, 220, 90)))
        elif player.y > PK_KILL_Y - 4 * TILE:
            lines.insert(0, ("Val niet!", (255, 140, 140)))
    elif game_mode == "tower":
        best = RECORDS.get("tower_best", 0.0)
        lines = [
            (f"Hoogte: {tw_max_height:.0f} tiles", (140, 255, 210)),
            (f"Levens: {'#' * max(0, tw_lives)}", (255, 120, 120)),
            (f"Beste: {best:.0f}", (200, 205, 215)),
        ]
        if tw_over:
            lines = [("TOP!" if tw_won else "Game Over",
                      (140, 255, 160) if tw_won else (255, 140, 140))]
            if tw_won:
                lines.append((f"Hoogte: {tw_max_height:.0f} tiles", (140, 255, 210)))
    elif game_mode == "arena":
        best = RECORDS.get("arena_best", 0)
        alive = sum(1 for m in mobs if not m.get("passive"))
        if arena_phase == "break":
            status = f"GOLF {arena_wave}/{ARENA_WAVES} — rust {arena_break_t:.0f}s"
        else:
            status = f"GOLF {arena_wave}/{ARENA_WAVES} — {alive} over"
        lines = [
            (status, (255, 230, 140)),
            (f"Leven: {'#' * max(0, arena_lives)}", (255, 120, 120)),
            (f"Beste: golf {best}/{ARENA_WAVES}", (200, 205, 215)),
        ]
        if arena_won:
            lines = [("GEWONNEN!", (140, 255, 160)),
                     ("Alle 10 golven overleefd", (200, 205, 215))]
        elif arena_over:
            lines = [("Game Over", (255, 140, 140)),
                     (f"Gevallen op golf {arena_wave}", (200, 205, 215)),
                     (f"Beste: golf {best}", (200, 205, 215))]
    elif game_mode == "runner":
        best = RECORDS.get("runner_best", 0.0)
        lines = [
            (f"{runner_dist:.0f} m", (140, 255, 210)),
            (f"Snelheid: {runner_speed:.0f}", (200, 205, 215)),
            (f"Beste: {best:.0f} m", (255, 220, 140)),
        ]
        if runner_over:
            lines = [("GAME OVER", (255, 140, 140)),
                     (f"Afstand: {runner_dist:.0f} m", (200, 205, 215)),
                     (f"Beste: {best:.0f} m", (255, 220, 140))]
    elif game_mode == "doelwit":
        best = RECORDS.get("doelwit_best", 0)
        lines = [
            (f"Score: {dt_score}", (255, 220, 80)),
            (f"Leven: {'#' * max(0, dt_lives)}", (255, 120, 120)),
            (f"Beste: {best}", (200, 205, 215)),
        ]
        if dt_combo >= 3:
            lines.append((f"Combo x{dt_combo}!", (255, 200, 90)))
        if dt_over:
            lines = [("GAME OVER", (255, 140, 140)),
                     (f"Score: {dt_score}", (200, 205, 215)),
                     (f"Beste: {best}", (255, 220, 140))]
    else:
        return
    y = 14
    for text, col in lines:
        s = font.render(text, True, col) if (text.isupper() or "!" in text) else small_font.render(text, True, col)
        screen.blit(s, (SCREEN_WIDTH // 2 - s.get_width() // 2, y))
        y += 24
    if game_mode == "tower" and not tw_over:
        ctl = small_font.render("A/D bewegen - Space springen - ESC menu", True, (170, 175, 190))
        screen.blit(ctl, (15, SCREEN_HEIGHT - 40))
    elif game_mode == "parkour":
        ctl = small_font.render("A/D bewegen - Space springen - ESC menu", True, (170, 175, 190))
        screen.blit(ctl, (15, SCREEN_HEIGHT - 40))


# ---------------------------------------------------------
# MENU'S
# ---------------------------------------------------------

STATE_MENU = "menu"
STATE_PLAY = "play"
STATE_PAUSE = "pause"
STATE_CRAFTING = "crafting"
STATE_CHEST = "chest"
STATE_INVENTORY = "inventory"
STATE_CRAFTING_TABLE = "crafting_table"
STATE_CONTEXT_MENU = "context_menu"

state = STATE_MENU
tutorial_visible = False
_menu_buttons = []   # (rect, label, action)
_pause_buttons = []
_crafting_buttons = []
_chest_buttons = []
_inventory_buttons = []
_crafting_table_buttons = []
_crafting_table_grid = {}  # (row, col) -> block_id
_recipe_scroll = 0         # scroll-offset voor de receptenlijst
_context_menu_buttons = []
_context_menu_target = None  # (x, y) waar geklikt
_context_menu_actions = []   # opslaan voor draw


def _button(cx, cy, w, h, label):
    rect = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
    pygame.draw.rect(screen, (52, 58, 72), rect, border_radius=8)
    pygame.draw.rect(screen, (90, 100, 120), rect, 2, border_radius=8)
    txt = font.render(label, True, WHITE)
    screen.blit(txt, (rect.centerx - txt.get_width() // 2,
                      rect.centery - txt.get_height() // 2))
    return rect


def _mode_card(cx, cy, w, h, title_txt, sub_txt, accent, best_txt=None):
    """Groot modus-kaartje voor het hoofdmenu. Retourneert de rect."""
    rect = pygame.Rect(cx - w // 2, cy - h // 2, w, h)
    pygame.draw.rect(screen, (30, 36, 48), rect, border_radius=14)
    pygame.draw.rect(screen, accent, rect, 3, border_radius=14)
    compact = h < 84
    t = font.render(title_txt, True, accent)
    screen.blit(t, (rect.centerx - t.get_width() // 2, rect.top + (10 if compact else 14)))
    if sub_txt:
        s = small_font.render(sub_txt, True, (205, 210, 220))
        screen.blit(s, (rect.centerx - s.get_width() // 2, rect.top + (32 if compact else 46)))
    if best_txt:
        b = small_font.render(best_txt, True, (255, 220, 140))
        screen.blit(b, (rect.centerx - b.get_width() // 2,
                        rect.bottom - (22 if compact else 26)))
    return rect


def draw_menu():
    global _menu_buttons
    screen.fill((24, 28, 38))
    # decoratieve horizon
    pygame.draw.rect(screen, (60, 90, 55), (0, SCREEN_HEIGHT - 160, SCREEN_WIDTH, 160))
    pygame.draw.rect(screen, (45, 110, 60), (0, SCREEN_HEIGHT - 160, SCREEN_WIDTH, 26))

    title = big_font.render("MARWANACRAFT", True, (120, 220, 140))
    screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 60))
    sub = font.render("Kies je avontuur", True, (200, 205, 215))
    screen.blit(sub, (SCREEN_WIDTH // 2 - sub.get_width() // 2, 120))

    _menu_buttons = []
    cx = SCREEN_WIDTH // 2

    # --- Kaarten in 2 kolommen × 3 rijen ---
    pk_best = RECORDS.get("parkour_best")
    tw_best = RECORDS.get("tower_best", 0.0)
    ar_best = RECORDS.get("arena_best", 0)
    rn_best = RECORDS.get("runner_best", 0.0)
    dw_best = RECORDS.get("doelwit_best", 0)
    cards = [
        ("AVONTUUR", "Overleven · bouwen · farmen", (120, 220, 140),
         "Verder" if has_save() else "Spelen", "mode_survival"),
        ("PARKOUR", "Spring over gaps — beat je tijd!", (255, 200, 90),
         f"Beste: {pk_best:.1f}s" if pk_best else "Nog geen record", "mode_parkour"),
        ("TORENKLIM", "Klim hoog — 3 levens", (120, 190, 255),
         f"Beste: {tw_best:.0f} tiles" if tw_best else "Nog geen record", "mode_tower"),
        ("ARENA", "Overleef 10 golven — 3 levens", (255, 110, 170),
         f"Beste: golf {ar_best}/10" if ar_best else "Nog geen record", "mode_arena"),
        ("RENNER", "Ren endeloos — spring obstáculos!", (90, 230, 255),
         f"Beste: {rn_best:.0f} m" if rn_best else "Nog geen record", "mode_runner"),
        ("DOELWIT", "Klik targets — 3 missers", (255, 160, 60),
         f"Beste: {dw_best} pts" if dw_best else "Nog geen record", "mode_doelwit"),
    ]
    CW, CH, GX, GY = 240, 78, 20, 12
    for i, (name, desc, accent, btn_label, action) in enumerate(cards):
        col, row = i % 2, i // 2
        ccx = cx - (CW + GX) // 2 + col * (CW + GX)
        ccy = 158 + row * (CH + GY)
        best_txt = btn_label if action != "mode_survival" else None
        rect = _mode_card(ccx, ccy + CH // 2, CW, CH, name, desc, accent,
                          best_txt if action != "mode_survival" else None)
        # Avontuur heeft een tweede keuzeknop: Nieuw (verse wereld).
        # BELANGRIJK: de sub-knop moet VOOR de kaart in de lijst staan —
        # _menu_click pakt de eerste match en de sub-rect ligt ín de kaart.
        if action == "mode_survival":
            sub_r = pygame.Rect(rect.right - 104, rect.top + 8, 94, 24)
            pygame.draw.rect(screen, (52, 78, 56), sub_r, border_radius=6)
            pygame.draw.rect(screen, (95, 140, 100), sub_r, 1, border_radius=6)
            nt = small_font.render("Nieuw", True, WHITE)
            screen.blit(nt, (sub_r.centerx - nt.get_width() // 2,
                             sub_r.centery - nt.get_height() // 2))
            _menu_buttons.append((sub_r, "mode_survival_new"))
        _menu_buttons.append((rect, action))

    # Kleine tekstknoppen onder de kaarten
    r = _button(cx - 185, 158 + 3 * (CH + GY) + 16, 160, 36, "Hoe speel ik?")
    _menu_buttons.append((r, "tutorial"))
    r = _button(cx + 25, 158 + 3 * (CH + GY) + 16, 160, 36, "Afsluiten")
    _menu_buttons.append((r, "quit"))

    foot = small_font.render(
        "A/D bewegen · Space springen · Links graven · Rechts bouwen · ESC menu",
        True, (150, 155, 165))
    screen.blit(foot, (SCREEN_WIDTH // 2 - foot.get_width() // 2, SCREEN_HEIGHT - 40))


def draw_pause():
    global _pause_buttons
    # dim-laag over de bevroren wereld
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((10, 12, 18, 170))
    screen.blit(overlay, (0, 0))

    title = font.render("Gepauzeerd", True, WHITE)
    screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 150))

    _pause_buttons = []
    y = 230
    if game_mode == "survival":
        items = [
            ("Hervatten", "resume"),
            ("Crafting", "crafting"),
            ("Opslaan", "save"),
            ("Nieuwe wereld", "new"),
            ("Hoofdmenu", "menu"),
            ("Afsluiten", "quit"),
        ]
    else:
        items = [
            ("Hervatten", "resume"),
            ("Opnieuw", "new"),
            ("Hoofdmenu", "menu"),
            ("Afsluiten", "quit"),
        ]
    for label, action in items:
        r = _button(SCREEN_WIDTH // 2, y, 280, 42, label)
        _pause_buttons.append((r, action))
        y += 54


def draw_crafting():
    global _crafting_buttons
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((20, 24, 35, 200))
    screen.blit(overlay, (0, 0))

    title = font.render("Crafting", True, WHITE)
    screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 50))

    _crafting_buttons = []
    for i, recipe in enumerate(CRAFTING_RECIPES):
        col, row = i % 2, i // 2
        x = 38 + col * 455
        y = 94 + row * 88
        # Check of je het recept kunt maken
        can_craft = all(get_inventory_count(bid) >= count for bid, count in recipe["input"].items())

        # Background
        bg_color = (60, 90, 70) if can_craft else (50, 50, 60)
        pygame.draw.rect(screen, bg_color, (x, y, 430, 74), border_radius=8)
        pygame.draw.rect(screen, (100, 120, 140) if can_craft else (70, 70, 80),
                        (x, y, 430, 74), 2, border_radius=8)

        # Naam
        name_label = small_font.render(recipe["name"], True, WHITE)
        screen.blit(name_label, (x + 12, y + 8))

        # Input items
        x_offset = 0
        for bid, count in recipe["input"].items():
            icon = pygame.transform.scale(BLOCK_SURFACES[bid], (24, 24))
            screen.blit(icon, (x + 12 + x_offset, y + 38))
            count_label = small_font.render(f"x{count}", True, WHITE)
            screen.blit(count_label, (x + 38 + x_offset, y + 42))
            x_offset += 62

        # Output item
        output_icon = pygame.transform.scale(BLOCK_SURFACES[recipe["output"]], (32, 32))
        screen.blit(output_icon, (x + 360, y + 20))
        if recipe["output_count"] > 1:
            out_count = small_font.render(f"x{recipe['output_count']}", True, WHITE)
            screen.blit(out_count, (x + 392, y + 28))

        # Craft button
        if can_craft:
            btn_rect = pygame.Rect(x + 265, y + 18, 82, 38)
            pygame.draw.rect(screen, (80, 150, 80), btn_rect, border_radius=6)
            pygame.draw.rect(screen, (120, 200, 120), btn_rect, 2, border_radius=6)
            btn_text = small_font.render("Craft", True, WHITE)
            screen.blit(btn_text, (btn_rect.centerx - btn_text.get_width() // 2,
                                 btn_rect.centery - btn_text.get_height() // 2))
            _crafting_buttons.append((btn_rect, i))

    # Terug knop
    back_rect = _button(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 32, 200, 38, "Terug")
    _crafting_buttons.append((back_rect, "back"))


def draw_chest():
    global _chest_buttons
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((20, 24, 35, 200))
    screen.blit(overlay, (0, 0))

    title = font.render("Chest", True, WHITE)
    screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 50))

    _chest_buttons = []

    if open_chest not in chests:
        chests[open_chest] = {}

    chest_inv = chests[open_chest]

    slot_size, gap, cols = 38, 4, 9
    start_x = SCREEN_WIDTH // 2 - (cols * slot_size + (cols - 1) * gap) // 2

    chest_label = small_font.render("Chest — klik om één item te nemen", True, (235, 205, 145))
    screen.blit(chest_label, (start_x, 78))
    chest_items = [(bid, count) for bid, count in chest_inv.items() if count > 0]
    for index, (bid, count) in enumerate(chest_items):
        row, col = divmod(index, cols)
        x, y = start_x + col * (slot_size + gap), 100 + row * (slot_size + gap)
        rect = pygame.Rect(x, y, slot_size, slot_size)
        pygame.draw.rect(screen, (92, 63, 38), rect, border_radius=4)
        pygame.draw.rect(screen, (185, 135, 75), rect, 2, border_radius=4)
        icon = pygame.transform.scale(BLOCK_SURFACES[bid], (28, 28))
        screen.blit(icon, (x + 5, y + 4))
        if count > 1:
            label = small_font.render(str(count), True, WHITE)
            screen.blit(label, (x + slot_size - label.get_width() - 3, y + slot_size - 15))
        _chest_buttons.append((rect, ("take", bid)))

    inv_y = 300
    inv_label = small_font.render("Jouw inventaris — klik om één item te storten", True, (210, 220, 235))
    screen.blit(inv_label, (start_x, inv_y - 22))
    for slot_idx in range(INVENTORY_SIZE + 9):
        row, col = divmod(slot_idx, cols)
        x, y = start_x + col * (slot_size + gap), inv_y + row * (slot_size + gap)
        rect = pygame.Rect(x, y, slot_size, slot_size)
        pygame.draw.rect(screen, (78, 72, 62) if slot_idx < 9 else (58, 62, 72), rect, border_radius=4)
        pygame.draw.rect(screen, (205, 180, 90) if slot_idx == selected_slot else (125, 130, 145), rect, 1, border_radius=4)
        slot_items = inventory_slots[slot_idx]
        if slot_items:
            bid = next(iter(slot_items))
            count = slot_items[bid]
            icon = pygame.transform.scale(BLOCK_SURFACES[bid], (28, 28))
            screen.blit(icon, (x + 5, y + 4))
            if count > 1:
                label = small_font.render(str(count), True, WHITE)
                screen.blit(label, (x + slot_size - label.get_width() - 3, y + slot_size - 15))
            _chest_buttons.append((rect, ("deposit_slot", slot_idx)))

    back_rect = _button(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 32, 200, 38, "Sluiten")
    _chest_buttons.append((back_rect, "close"))


def draw_inventory():
    global _inventory_buttons, held_item
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((20, 24, 35, 200))
    screen.blit(overlay, (0, 0))

    title = font.render("Inventory", True, WHITE)
    screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 30))

    _inventory_buttons = []

    # Inventory grid
    slot_size = 40
    gap = 4
    cols = 9
    start_x = SCREEN_WIDTH // 2 - (cols * (slot_size + gap)) // 2
    start_y = 80

    for i in range(len(inventory_slots)):
        row = i // cols
        col = i % cols
        x = start_x + col * (slot_size + gap)
        y = start_y + row * (slot_size + gap)

        # Background
        bg_color = (65, 65, 65)
        if i == selected_slot:
            bg_color = (100, 100, 80)
        pygame.draw.rect(screen, bg_color, (x, y, slot_size, slot_size), border_radius=4)
        pygame.draw.rect(screen, (120, 120, 120), (x, y, slot_size, slot_size), 2, border_radius=4)

        # Item
        slot_items = inventory_slots[i]
        if slot_items:
            block_id = list(slot_items.keys())[0]
            count = slot_items[block_id]
            icon = pygame.transform.scale(BLOCK_SURFACES[block_id], (32, 32))
            screen.blit(icon, (x + 4, y + 4))

            if count > 1:
                count_label = small_font.render(str(count), True, WHITE)
                screen.blit(count_label, (x + slot_size - 12, y + slot_size - 14))

        _inventory_buttons.append((pygame.Rect(x, y, slot_size, slot_size), i))

    # Held item op cursor
    if held_item:
        mx, my = pygame.mouse.get_pos()
        block_id = list(held_item.keys())[0]
        count = held_item[block_id]
        icon = pygame.transform.scale(BLOCK_SURFACES[block_id], (32, 32))
        screen.blit(icon, (mx - 16, my - 16))
        if count > 1:
            count_label = small_font.render(str(count), True, WHITE)
            screen.blit(count_label, (mx, my))

    # Hotbar label
    hotbar_label = small_font.render("Hotbar (1-9)", True, (200, 200, 200))
    screen.blit(hotbar_label, (start_x, start_y - 20))

    # Sluiten met E
    hint = small_font.render("Druk op E om te sluiten", True, (150, 150, 150))
    screen.blit(hint, (SCREEN_WIDTH // 2 - hint.get_width() // 2, SCREEN_HEIGHT - 50))


def draw_crafting_table():
    global _crafting_table_buttons, _crafting_table_grid, held_item, _recipe_scroll
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((20, 24, 35, 200))
    screen.blit(overlay, (0, 0))

    title = font.render("Crafting Table", True, WHITE)
    screen.blit(title, (SCREEN_WIDTH // 2 - title.get_width() // 2, 30))

    _crafting_table_buttons = []

    # 3x3 grid
    slot_size = 40
    gap = 4
    grid_start_x = SCREEN_WIDTH // 2 - 70
    grid_start_y = 80

    for row in range(3):
        for col in range(3):
            x = grid_start_x + col * (slot_size + gap)
            y = grid_start_y + row * (slot_size + gap)

            pygame.draw.rect(screen, (65, 65, 65), (x, y, slot_size, slot_size), border_radius=4)
            pygame.draw.rect(screen, (120, 120, 120), (x, y, slot_size, slot_size), 2, border_radius=4)

            block_id = _crafting_table_grid.get((row, col))
            if block_id:
                icon = pygame.transform.scale(BLOCK_SURFACES[block_id], (32, 32))
                screen.blit(icon, (x + 4, y + 4))

            _crafting_table_buttons.append((pygame.Rect(x, y, slot_size, slot_size), ("grid", row, col)))

    # Output slot
    output_x = grid_start_x + 3 * (slot_size + gap) + 20
    output_y = grid_start_y + slot_size + gap

    pygame.draw.rect(screen, (70, 90, 70), (output_x, output_y, slot_size, slot_size), border_radius=4)
    pygame.draw.rect(screen, (120, 150, 120), (output_x, output_y, slot_size, slot_size), 2, border_radius=4)

    # Check output
    output_item, output_count, _cells = check_crafting_table_output()
    if output_item:
        icon = pygame.transform.scale(BLOCK_SURFACES[output_item], (32, 32))
        screen.blit(icon, (output_x + 4, output_y + 4))

        if output_count > 1:
            count_label = small_font.render(str(output_count), True, WHITE)
            screen.blit(count_label, (output_x + slot_size - 12, output_y + slot_size - 14))

        # Craft button
        craft_btn = pygame.Rect(output_x, output_y + slot_size + 10, slot_size, 30)
        pygame.draw.rect(screen, (80, 150, 80), craft_btn, border_radius=4)
        craft_text = small_font.render("Craft", True, WHITE)
        screen.blit(craft_text, (craft_btn.centerx - craft_text.get_width() // 2,
                              craft_btn.centery - craft_text.get_height() // 2))
        _crafting_table_buttons.append((craft_btn, "craft"))

    # Recepten-lijst (links): ALLEEN wat je met je huidige inventaris kunt
    # maken — geen lijst van onmogelijke combinaties.
    craftable = [(i, r) for i, r in enumerate(CRAFTING_TABLE_RECIPES)
                 if can_table_craft(r)]
    rx, rw = 16, 270  # eindigt vóór de inventarisgrid (start x≈293)
    # Scrollbare lijst: max 12 rijen passen boven de inventaris-sectie.
    max_rows = 12
    _recipe_scroll = max(0, min(_recipe_scroll, max(0, len(craftable) - max_rows)))
    visible = craftable[_recipe_scroll:_recipe_scroll + max_rows]
    screen.blit(small_font.render("Recepten — wat je kunt maken",
                                  True, (235, 205, 145)), (rx, 34))
    if len(craftable) > max_rows:
        pos_txt = small_font.render(
            f"{_recipe_scroll + 1}-{_recipe_scroll + len(visible)} / {len(craftable)}",
            True, (170, 175, 190))
        screen.blit(pos_txt, (rx + rw - pos_txt.get_width(), 34))
    if not craftable:
        screen.blit(small_font.render("Nog niets te maken — verzamel voor een recept.",
                                      True, (170, 175, 190)), (rx, 60))
    for ci, (ridx, recipe) in enumerate(visible):
        ry = 58 + ci * 44
        rrect = pygame.Rect(rx, ry, rw, 40)
        pygame.draw.rect(screen, (52, 78, 56), rrect, border_radius=6)
        pygame.draw.rect(screen, (95, 140, 100), rrect, 2, border_radius=6)
        # naam + output (links van de Craft-knop)
        nm = small_font.render(recipe["name"], True, WHITE)
        screen.blit(nm, (rx + 8, ry + 4))
        out_icon = pygame.transform.scale(BLOCK_SURFACES[recipe["output"]], (24, 24))
        screen.blit(out_icon, (rx + rw - 92, ry + 8))
        if recipe.get("output_count", 1) > 1:
            oc = small_font.render(f"x{recipe['output_count']}", True, WHITE)
            screen.blit(oc, (rx + rw - 90, ry + 25))
        # benodigde items (kleine iconen + aantallen)
        req = table_recipe_requirements(recipe)
        ix = rx + 8
        iy = ry + 24
        for bid, need in req.items():
            if ix > rx + rw - 130:
                break  # smal paneel — geen iconen onder de output-zone
            have = get_inventory_count(bid)
            col = (140, 230, 140) if have >= need else (230, 140, 140)
            ic = pygame.transform.scale(BLOCK_SURFACES[bid], (16, 16))
            screen.blit(ic, (ix, iy))
            cnt = small_font.render(f"{have}/{need}", True, col)
            screen.blit(cnt, (ix + 18, iy + 1))
            ix += 48 + cnt.get_width()
        # Craft-knop
        cbtn = pygame.Rect(rx + rw - 58, ry + 4, 48, 32)
        pygame.draw.rect(screen, (80, 150, 80), cbtn, border_radius=5)
        cbtn_txt = small_font.render("Maak", True, WHITE)
        screen.blit(cbtn_txt, (cbtn.centerx - cbtn_txt.get_width() // 2,
                               cbtn.centery - cbtn_txt.get_height() // 2))
        _crafting_table_buttons.append((cbtn, ("quick", ridx)))

    # Volledige inventaris in hetzelfde scherm: materialen hoeven niet eerst
    # via een apart menu naar de crafting table te worden verplaatst.
    inv_title = small_font.render("Inventaris — klik om op te pakken of terug te leggen", True, (210, 220, 235))
    screen.blit(inv_title, (SCREEN_WIDTH // 2 - inv_title.get_width() // 2, 255))
    inv_size, inv_gap = 38, 4
    inv_x = SCREEN_WIDTH // 2 - (9 * inv_size + 8 * inv_gap) // 2
    inv_y = 278
    for slot_idx in range(INVENTORY_SIZE + 9):
        row, col = divmod(slot_idx, 9)
        x = inv_x + col * (inv_size + inv_gap)
        y = inv_y + row * (inv_size + inv_gap)
        rect = pygame.Rect(x, y, inv_size, inv_size)
        pygame.draw.rect(screen, (78, 72, 62) if slot_idx < 9 else (58, 62, 72), rect, border_radius=4)
        pygame.draw.rect(screen, (205, 180, 90) if slot_idx == selected_slot else (125, 130, 145), rect, 1, border_radius=4)
        slot_items = inventory_slots[slot_idx]
        if slot_items:
            block_id = next(iter(slot_items))
            icon = pygame.transform.scale(BLOCK_SURFACES[block_id], (28, 28))
            screen.blit(icon, (x + 5, y + 4))
            count = slot_items[block_id]
            if count > 1:
                label = small_font.render(str(count), True, WHITE)
                screen.blit(label, (x + inv_size - label.get_width() - 3, y + inv_size - 15))
        _crafting_table_buttons.append((rect, ("inventory", slot_idx)))

    # Held item op cursor
    if held_item:
        mx, my = pygame.mouse.get_pos()
        block_id = list(held_item.keys())[0]
        count = held_item[block_id]
        icon = pygame.transform.scale(BLOCK_SURFACES[block_id], (32, 32))
        screen.blit(icon, (mx - 16, my - 16))
        if count > 1:
            count_label = small_font.render(str(count), True, WHITE)
            screen.blit(count_label, (mx, my))

    # Hint
    hint = small_font.render("Klik inventaris → grid → Craft. Druk E om te sluiten", True, (150, 150, 150))
    screen.blit(hint, (SCREEN_WIDTH // 2 - hint.get_width() // 2, SCREEN_HEIGHT - 50))


def check_crafting_table_output():
    """Check of het 3x3 grid een recept matcht.
    Returns (output, count, cellen) — cellen = de grid-posities die het
    patroon beslaan, zodat craften alleen díe items verbruikt en items
    buiten het patroon behouden blijven. Grootste patronen eerst, zodat
    een 1x1 "Plank" nooit een 2x2 "Chest" overschaduwt."""
    recipes = sorted(CRAFTING_TABLE_RECIPES,
                     key=lambda r: -sum(1 for row in r["pattern"] for i in row if i))
    for recipe in recipes:
        pattern = recipe["pattern"]
        pattern_rows = len(pattern)
        pattern_cols = len(pattern[0]) if pattern else 0

        # Check alle mogelijke posities
        for start_row in range(3 - pattern_rows + 1):
            for start_col in range(3 - pattern_cols + 1):
                match = True
                cells = set()
                for r, row in enumerate(pattern):
                    for c, item in enumerate(row):
                        cell = (start_row + r, start_col + c)
                        cells.add(cell)
                        if item != _crafting_table_grid.get(cell):
                            match = False
                            break
                    if not match:
                        break
                if match:
                    return recipe["output"], recipe.get("output_count", 1), cells
    return None, 0, set()


# ---------- crafting-table receptenlijst (alleen wat je kunt maken) ------

def table_recipe_requirements(recipe):
    """Vlakke {block_id: aantal}-eis van een 3x3-patroonrecept."""
    req = {}
    for row in recipe["pattern"]:
        for item in row:
            if item:
                req[item] = req.get(item, 0) + 1
    return req


def can_table_craft(recipe):
    """True als de inventaris alle benodigde blokken bevat."""
    return all(get_inventory_count(b) >= c
               for b, c in table_recipe_requirements(recipe).items())


def craft_table_recipe(recipe_index):
    """Direct craften vanuit dePak-assign-from-inventory lijst:materials
    komen uit de inventaris (grid wordt niet gebruikt)."""
    if not isinstance(recipe_index, int) or not 0 <= recipe_index < len(CRAFTING_TABLE_RECIPES):
        return False
    recipe = CRAFTING_TABLE_RECIPES[recipe_index]
    req = table_recipe_requirements(recipe)
    if not can_table_craft(recipe):
        return False
    for bid, count in req.items():
        remove_from_inventory(bid, count)
    out, out_count = recipe["output"], recipe.get("output_count", 1)
    if not add_to_inventory(out, out_count):
        for bid, count in req.items():  # inventaris zat vol — terug
            add_to_inventory(bid, count)
        return False
    sfx("place")
    check_achievement("crafter", True)
    tutorial_flags.add("table_used")
    if out in WEAPON_DAMAGE:
        check_achievement("swordsman", True)
    return True


def _menu_click(buttons):
    if not pygame.mouse.get_pressed()[0]:
        return None
    mx, my = pygame.mouse.get_pos()
    for rect, action in buttons:
        if rect.collidepoint(mx, my):
            return action
    return None


def new_game(seed=None):
    global state, day_time, gems_collected, gems, particles, walk_phase
    global velocity_x, velocity_y, on_ground, facing, health, hunger, mobs, boss, _boss_spawn_score, chests, crops, inventory_slots, coyote_time, eating_timer
    global doors, play_time, _fall_peak_y, _bounce_grace, held_item
    global tutorial_done, tutorial_visible, day_count, _blocks_mined, _mobs_killed
    global grass_regrow, composters
    if seed is None:
        seed = random.SystemRandom().randint(1, 2**31 - 1)
    generate_world(seed)
    spawn_tx = _find_spawn_tile()
    sx = spawn_tx * TILE + TILE // 2
    player.x = sx - PLAYER_WIDTH // 2
    player.y = _surface_y(spawn_tx) * TILE - PLAYER_HEIGHT - 1
    velocity_x = velocity_y = 0.0
    on_ground = False
    facing = 1
    walk_phase = 0.0
    coyote_time = 0.0
    eating_timer = 0.0
    gems = []
    particles = []
    mobs = []
    arrows.clear()
    boss = None
    _boss_spawn_score = 0
    chests = {}
    doors = {}
    crops = {}
    grass_regrow = {}
    composters = {}
    play_time = 0.0
    _fall_peak_y = None
    _bounce_grace = False
    inventory_slots = {i: {} for i in range(INVENTORY_SIZE + 9)}
    held_item = None
    _crafting_table_grid.clear()   # geen spoke items mee de nieuwe wereld in
    # Start met 0 items
    gems_collected = 0
    health = max_health
    hunger = 10.0
    day_time = random.uniform(0.3, 0.7)
    day_count = 1
    _blocks_mined = 0
    _mobs_killed = 0
    tutorial_flags.clear()
    tutorial_done = False
    tutorial_visible = True   # nieuwe spelers krijgen de checklist te zien
    state = STATE_PLAY
    save_world()


def _quit_game():
    # Alleen de survival-wereld mag in world.json — anders zou een
    # parkour-/torenlevel de echte save overschrijven.
    if game_mode == "survival":
        save_world()
    _save_records(RECORDS)
    pygame.quit()
    sys.exit(0)


def craft_item(recipe_index):
    if not isinstance(recipe_index, int) or not 0 <= recipe_index < len(CRAFTING_RECIPES):
        return False
    recipe = CRAFTING_RECIPES[recipe_index]
    # Check of je genoeg hebt
    for bid, count in recipe["input"].items():
        if get_inventory_count(bid) < count:
            return False

    # Verbruik input
    for bid, count in recipe["input"].items():
        if not remove_from_inventory(bid, count):
            return False

    # Voeg output toe
    output = recipe["output"]
    output_count = recipe.get("output_count", 1)
    if not add_to_inventory(output, output_count):
        # Inventory became full between consumption and output: restore input.
        for bid, count in recipe["input"].items():
            add_to_inventory(bid, count)
        return False

    sfx("place")
    check_achievement("crafter", True)
    if output == 23:
        tutorial_flags.add("table_crafted")
    if output in WEAPON_DAMAGE:
        check_achievement("swordsman", True)
    return True


def check_achievement(key, condition):
    global _achievement_queue
    if not ACHIEVEMENTS[key]["unlocked"] and condition:
        ACHIEVEMENTS[key]["unlocked"] = True
        _achievement_queue.append({"key": key, "time": time.time()})


def draw_achievements():
    global _achievement_queue
    if not _achievement_queue:
        return

    current_time = time.time()
    _achievement_queue = [a for a in _achievement_queue if current_time - a["time"] < 3.0]

    for i, ach in enumerate(_achievement_queue):
        key = ach["key"]
        alpha = int(255 * (1 - (current_time - ach["time"]) / 3.0))
        if alpha <= 0:
            continue

        y = 60 + i * 50
        overlay = pygame.Surface((300, 40), pygame.SRCALPHA)
        overlay.fill((50, 150, 50, alpha))
        screen.blit(overlay, (SCREEN_WIDTH - 310, y))

        name = font.render(ACHIEVEMENTS[key]["name"], True, (255, 255, 255, alpha))
        screen.blit(name, (SCREEN_WIDTH - 300, y + 5))

        desc = small_font.render(ACHIEVEMENTS[key]["desc"], True, (200, 255, 200, alpha))
        screen.blit(desc, (SCREEN_WIDTH - 300, y + 22))


# ---------------------------------------------------------
# HOOFDLOOP
# ---------------------------------------------------------

def run():
    global running, velocity_x, velocity_y, on_ground, facing
    global selected_slot, day_time, state, eating_timer, held_item, tutorial_visible
    global coyote_time, open_chest, _context_menu_target, _context_menu_actions, _mobs_killed
    global play_time, _fall_peak_y, tutorial_done, day_count, game_mode
    global _recipe_scroll, _update_closing, _update_closing_since

    running = True
    _last_autosave = time.time()
    _frame = 0
    _menu_down = False
    _pause_down = False

    # Update Game Mode start op het hoofdmenu — direct doorgaan naar play
    # is niet nodig; de speler kiest zelf. Bij UPDATE_MODE starten we wel
    # direct in de play-state voor minimale frictie.
    if UPDATE_MODE:
        if has_save():
            load_world()
            state = STATE_PLAY
        else:
            new_game()

    while running:
        dt = min(clock.tick(FPS) / 1000.0, 0.05)
        _frame += 1

        # --- Update Game Mode: close-flag pollen (elke ~20 frames) ---
        if _frame % 20 == 0 and close_requested() and not _update_closing:
            _update_closing = True
            _update_closing_since = time.time()
        if _update_closing and time.time() - _update_closing_since > 1.2:
            _quit_game()

        # --- autosave in play-state (alleen de overlevingswereld) ---
        if (state == STATE_PLAY and game_mode == "survival"
                and time.time() - _last_autosave > AUTOSAVE_SECONDS):
            save_world()
            _last_autosave = time.time()

        # =====================================================
        # EVENTS
        # =====================================================
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:
                if state == STATE_MENU:
                    if event.key == pygame.K_RETURN:
                        sfx("click")
                        game_mode = "survival"
                        if has_save():
                            load_world()
                            state = STATE_PLAY
                        else:
                            new_game()
                    elif event.key == pygame.K_t:
                        tutorial_visible = not tutorial_visible
                    elif event.key == pygame.K_ESCAPE and tutorial_visible:
                        tutorial_visible = False
                elif state == STATE_PAUSE:
                    if event.key == pygame.K_ESCAPE:
                        state = STATE_PLAY
                elif state == STATE_CRAFTING:
                    if event.key == pygame.K_ESCAPE:
                        state = STATE_PAUSE
                elif state == STATE_CHEST:
                    if event.key == pygame.K_ESCAPE:
                        state = STATE_PLAY
                        open_chest = None
                elif state == STATE_INVENTORY:
                    if event.key == pygame.K_ESCAPE or event.key == pygame.K_e or event.key == pygame.K_TAB:
                        if held_item:
                            add_to_inventory(list(held_item.keys())[0], held_item[list(held_item.keys())[0]])
                            held_item = None
                        state = STATE_PLAY
                elif state == STATE_CRAFTING_TABLE:
                    if event.key == pygame.K_ESCAPE or event.key == pygame.K_e or event.key == pygame.K_TAB:
                        if held_item:
                            add_to_inventory(list(held_item.keys())[0], held_item[list(held_item.keys())[0]])
                            held_item = None
                        # Grid-items terug in de inventaris — anders verdwijnen
                        # ze bij het sluiten (items in de grid zitten in een
                        # limbo: niet in inventory_slots, niet in hand).
                        for cell, bid in list(_crafting_table_grid.items()):
                            if bid:
                                add_to_inventory(bid, 1)
                        _crafting_table_grid.clear()
                        state = STATE_PLAY
                elif state == STATE_CONTEXT_MENU:
                    if event.key == pygame.K_ESCAPE:
                        state = STATE_PLAY
                        _context_menu_target = None
                        _context_menu_actions = []
                elif state == STATE_PLAY:
                    if event.key == pygame.K_ESCAPE:
                        if tutorial_visible:
                            tutorial_visible = False
                        else:
                            state = STATE_PAUSE
                    elif event.key == pygame.K_t and game_mode == "survival":
                        tutorial_visible = not tutorial_visible
                    elif (event.key == pygame.K_e or event.key == pygame.K_TAB) \
                            and game_mode == "survival":
                        state = STATE_INVENTORY
                    elif event.key == pygame.K_SPACE and (on_ground or coyote_time > 0):
                        # Toren: fellere sprong — platforms staan nu 3 rijen
                        # (=96px) uit elkaar; de normale apex (~2.5 tegels)
                        # halverwege de sprong al ontoereikend.
                        velocity_y = -JUMP_STRENGTH * (1.3 if game_mode == "tower" else 1.0)
                        on_ground = False
                        coyote_time = 0
                        sfx("jump")
                    elif event.key == pygame.K_q and game_mode == "survival":
                        eat_food()
                    elif event.key == pygame.K_f and game_mode == "survival":
                        x, y = get_mouse_block()
                        target = world.get((x, y))
                        if in_reach(x, y):
                            if target in (21, 47):
                                open_chest = (x, y); state = STATE_CHEST
                            elif target == 23:
                                state = STATE_CRAFTING_TABLE
                            elif target == 18:
                                sleep_in_bed()
                            elif target == 26:
                                toggle_door(x, y)
                    elif event.key == pygame.K_F5 and game_mode == "survival":
                        save_world()
                        _last_autosave = time.time()
                    elif event.key == pygame.K_F9 and game_mode == "survival":
                        load_world()
                    elif event.key == pygame.K_F1:
                        _restart_mode()
                    elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4,
                                       pygame.K_5, pygame.K_6, pygame.K_7, pygame.K_8,
                                       pygame.K_9):
                        idx = (event.key - pygame.K_1) % 9
                        if idx < 9:
                            selected_slot = idx

            elif event.type == pygame.MOUSEBUTTONDOWN and state != STATE_PLAY:
                pass  # menu- clicks via get_pressed edge hieronder

            elif event.type == pygame.MOUSEBUTTONDOWN and state == STATE_PLAY:
                if game_mode == "arena":
                    # Arena: linkerklik = alleen aanvallen (geen blokken
                    # breken — de bak moet heel blijven), muiswiel = wapen
                    # wisselen als je er meerdere had.
                    if event.button == 1:
                        _arena_attack()
                    elif event.button in (4, 5):
                        selected_slot = (selected_slot + (1 if event.button == 5 else -1)) % 9
                elif game_mode == "doelwit":
                    if event.button == 1:
                        _doelwit_attack()
                    elif event.button in (4, 5):
                        selected_slot = (selected_slot + (1 if event.button == 5 else -1)) % 9
                elif game_mode == "runner":
                    if event.button in (4, 5):
                        selected_slot = (selected_slot + (1 if event.button == 5 else -1)) % 9
                elif game_mode != "survival":
                    # Parkour/toren: geen mijnen/builden — alleen beet event 4/5
                    if event.button in (4, 5):
                        selected_slot = (selected_slot + (1 if event.button == 5 else -1)) % 9
                elif event.button == 1:
                    x, y = get_mouse_block()
                    mine_block(x, y)
                elif event.button == 3:
                    x, y = get_mouse_block()
                    target = world.get((x, y))
                    # Interactieve blokken:vóór plaatsen-handler — rechtermuisklik
                    # opent chest/tabel, slaapt in bed, togglet de deur of
                    # gebruikt de wateremmer. Overige blokken: direct plaatsen.
                    if in_reach(x, y) and target in (21, 47, 23, 18, 26):
                        if target in (21, 47):
                            open_chest = (x, y); state = STATE_CHEST
                        elif target == 23:
                            state = STATE_CRAFTING_TABLE
                        elif target == 18:
                            sleep_in_bed()
                        elif target == 26:
                            toggle_door(x, y)
                    elif in_reach(x, y) and target == 48 and get_selected_block() == 31:
                        _cook_meat(x, y)
                    elif in_reach(x, y) and target == 59 and get_selected_block() in (5, 27, 28, 31):
                        _compost(x, y)
                    elif in_reach(x, y) and get_selected_block() == 45 and (x, y) in crops:
                        _fertilize_crop(x, y)
                    elif in_reach(x, y) and get_selected_block() == 30:
                        use_bucket(x, y)
                    else:
                        place_block(x, y)
                elif event.button == 4:
                    selected_slot = (selected_slot - 1) % 9
                elif event.button == 5:
                    selected_slot = (selected_slot + 1) % 9

            elif event.type == pygame.MOUSEWHEEL and state == STATE_PLAY:
                selected_slot = (selected_slot - event.y) % 9
            elif event.type == pygame.MOUSEWHEEL and state == STATE_CRAFTING_TABLE:
                # Scrollen binnen het receptenpaneel (links)
                mx, _my = pygame.mouse.get_pos()
                if mx < 290:
                    _recipe_scroll -= event.y

        # --- menu/pauze klik-afhandeling (één per druk) ---
        mouse_down = pygame.mouse.get_pressed()[0]
        if state == STATE_MENU:
            if mouse_down and not _menu_down:
                _menu_down = True
                action = _menu_click(_menu_buttons)
                if action == "mode_survival":
                    sfx("click"); _start_mode("survival")
                elif action == "mode_survival_new":
                    sfx("click"); game_mode = "survival"; new_game()
                elif action == "mode_parkour":
                    sfx("click"); _start_mode("parkour")
                elif action == "mode_tower":
                    sfx("click"); _start_mode("tower")
                elif action == "mode_arena":
                    sfx("click"); _start_mode("arena")
                elif action == "mode_runner":
                    sfx("click"); _start_mode("runner")
                elif action == "mode_doelwit":
                    sfx("click"); _start_mode("doelwit")
                elif action == "tutorial":
                    tutorial_visible = not tutorial_visible
                elif action == "quit":
                    _quit_game()
        elif state == STATE_PAUSE:
            if mouse_down and not _pause_down:
                _pause_down = True
                action = _menu_click(_pause_buttons)
                if action == "resume":
                    state = STATE_PLAY
                elif action == "crafting":
                    state = STATE_CRAFTING
                elif action == "save":
                    save_world(); _last_autosave = time.time(); state = STATE_PLAY
                elif action == "new":
                    _restart_mode()
                elif action == "menu":
                    if game_mode == "survival":
                        save_world()
                    _save_records(RECORDS)   # renner/doelwit-records veiligstellen
                    game_mode = "survival"
                    state = STATE_MENU
                elif action == "quit":
                    _quit_game()
        elif state == STATE_CRAFTING:
            if mouse_down and not _pause_down:
                _pause_down = True
                mx, my = pygame.mouse.get_pos()
                for rect, action in _crafting_buttons:
                    if rect.collidepoint(mx, my):
                        if action == "back":
                            state = STATE_PAUSE
                        elif isinstance(action, int):
                            craft_item(action)
        elif state == STATE_CHEST:
            if mouse_down and not _pause_down:
                _pause_down = True
                mx, my = pygame.mouse.get_pos()
                for rect, action in _chest_buttons:
                    if rect.collidepoint(mx, my):
                        if action == "close":
                            state = STATE_PLAY
                            open_chest = None
                        elif action[0] == "take":
                            _, bid = action
                            if chests[open_chest].get(bid, 0) > 0:
                                # Alleen uit de chest halen als de inventaris
                                # de item echt accepteert — anders item-verlies.
                                if add_to_inventory(bid, 1):
                                    chests[open_chest][bid] -= 1
                                    if chests[open_chest][bid] <= 0:
                                        del chests[open_chest][bid]
                                    sfx("place")
                        elif action[0] == "deposit_slot":
                            slot_idx = action[1]
                            slot_items = inventory_slots[slot_idx]
                            if slot_items:
                                bid = next(iter(slot_items))
                                slot_items[bid] -= 1
                                if slot_items[bid] <= 0:
                                    del slot_items[bid]
                                chests[open_chest][bid] = chests[open_chest].get(bid, 0) + 1
                                sfx("place")
        elif state == STATE_INVENTORY:
            if mouse_down and not _pause_down:
                _pause_down = True
                mx, my = pygame.mouse.get_pos()
                for rect, slot_idx in _inventory_buttons:
                    if rect.collidepoint(mx, my):
                        if held_item:
                            # Place held item in slot
                            slot_items = inventory_slots[slot_idx]
                            if not slot_items:
                                inventory_slots[slot_idx] = held_item.copy()
                                held_item = None
                                sfx("place")
                            elif list(slot_items.keys())[0] == list(held_item.keys())[0]:
                                slot_items[list(held_item.keys())[0]] += held_item[list(held_item.keys())[0]]
                                held_item = None
                                sfx("place")
                        else:
                            # Pick up item from slot
                            slot_items = inventory_slots[slot_idx]
                            if slot_items:
                                held_item = slot_items.copy()
                                inventory_slots[slot_idx] = {}
                                sfx("mine")
        elif state == STATE_CRAFTING_TABLE:
            if mouse_down and not _pause_down:
                _pause_down = True
                mx, my = pygame.mouse.get_pos()
                for rect, action in _crafting_table_buttons:
                    if rect.collidepoint(mx, my):
                        if action == "craft":
                            output, count, cells = check_crafting_table_output()
                            if output and add_to_inventory(output, count):
                                # Alleen de cellen van het gematchte patroon
                                # verbruiken — items erbuiten blijven in de grid.
                                for cell in cells:
                                    _crafting_table_grid[cell] = None
                                sfx("place")
                                tutorial_flags.add("table_used")
                                if output in WEAPON_DAMAGE:
                                    check_achievement("swordsman", True)
                        elif action[0] == "quick":
                            craft_table_recipe(action[1])
                        elif action[0] == "grid":
                            _, row, col = action
                            if held_item:
                                block_id = list(held_item.keys())[0]
                                _crafting_table_grid[(row, col)] = block_id
                                held_item[block_id] -= 1
                                if held_item[block_id] <= 0:
                                    held_item = None
                                sfx("place")
                            else:
                                block_id = _crafting_table_grid.get((row, col))
                                if block_id:
                                    held_item = {block_id: 1}
                                    _crafting_table_grid[(row, col)] = None
                                    sfx("mine")
                        elif action[0] == "inventory":
                            slot_idx = action[1]
                            slot_items = inventory_slots[slot_idx]
                            if held_item:
                                held_id = next(iter(held_item))
                                held_count = held_item[held_id]
                                if not slot_items:
                                    inventory_slots[slot_idx] = {held_id: held_count}
                                    held_item = None
                                    sfx("place")
                                elif next(iter(slot_items)) == held_id:
                                    slot_items[held_id] += held_count
                                    held_item = None
                                    sfx("place")
                            elif slot_items:
                                held_item = slot_items.copy()
                                inventory_slots[slot_idx] = {}
                                sfx("mine")
        elif state == STATE_CONTEXT_MENU:
            if mouse_down and not _pause_down:
                _pause_down = True
                mx, my = pygame.mouse.get_pos()
                for rect, action in _context_menu_buttons:
                    if rect.collidepoint(mx, my):
                        target_x, target_y = _context_menu_target
                        if action == "mine":
                            mine_block(target_x, target_y)
                        elif action == "place":
                            place_block(target_x, target_y)
                        elif action == "eat":
                            eat_food()
                        elif action == "attack":
                            # Aanval dichtsbijzijnde mobs met het geselecteerde wapen
                            selected = get_selected_block()
                            dmg = weapon_damage(selected) if selected else 1
                            px, py = player.centerx, player.centery
                            for mob in mobs:
                                dist = math.hypot(mob["x"] - px, mob["y"] - py)
                                if dist < 50:
                                    mob["hp"] -= dmg
                                    spawn_debris(mob["x"], mob["y"], (200, 100, 100), 8)
                                    sfx("mine")
                                    if mob["hp"] <= 0:
                                        mobs.remove(mob)
                                        spawn_debris(mob["x"], mob["y"], (100, 200, 100), 12)
                                        sfx("gem")
                                        _mobs_killed += 1
                                        check_achievement("mob_killer", _mobs_killed >= 5)
                        elif action == "open_chest":
                            open_chest = (target_x, target_y)
                            state = STATE_CHEST
                        elif action == "open_crafting":
                            state = STATE_CRAFTING_TABLE
                        elif action == "sleep":
                            sleep_in_bed()
                        state = STATE_PLAY
                        _context_menu_target = None
                        _context_menu_actions = []
            if not mouse_down:
                held_item = None
        else:
            _menu_down = _pause_down = False
        if not mouse_down:
            _menu_down = _pause_down = False

        # =====================================================
        # UPDATE (alleen in play)
        # =====================================================
        if state == STATE_PLAY:
            keys = pygame.key.get_pressed()
            velocity_x = 0
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                velocity_x = -PLAYER_SPEED
                facing = -1
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                velocity_x = PLAYER_SPEED
                facing = 1
            # Runner: auto-loop — A/D wordt genegeerd, de speed komt uit
            # _runner_update (start RUNNER_BASE_SPEED, loopt op).
            if game_mode == "runner" and not runner_over:
                velocity_x = runner_speed
                facing = 1

            play_time += dt  # difficultieklok — hoe langer, hoe zwaarder

            # Fluiden: water vertraagt de val en laat je met SPACE swimmen;
            # lava volgt normale zwaartekracht maar doet contact damage.
            in_water = fluid_at_player(14)
            in_lava = fluid_at_player(15)
            if in_water:
                velocity_y = min(velocity_y + GRAVITY * dt * 0.25, 90.0)
                if keys[pygame.K_SPACE]:
                    velocity_y = -140.0
            else:
                gs = _grav_scale_at()
                velocity_y = min(velocity_y + GRAVITY * gs * dt, MAX_FALL_SPEED)

            # Valschade-tracking: piekhoogte bijhouden terwijl je losstaat.
            was_airborne = not on_ground
            if not on_ground:
                if _fall_peak_y is None or player.y < _fall_peak_y:
                    _fall_peak_y = player.y

            move_player(velocity_x * dt, velocity_y * dt)

            if was_airborne and on_ground and _fall_peak_y is not None:
                fall_px = player.bottom - (_fall_peak_y + PLAYER_HEIGHT)
                _apply_landing(max(0, fall_px))
            elif on_ground:
                _fall_peak_y = None

            # Environmentale gevaren: lava verbrandt, doornen/magma prikken.
            if in_lava:
                take_damage(1)
            if feet_block() in (37, 57):
                take_damage(1)

            update_camera(dt)

            # Dag/nacht-cyclus loopt in álle modi
            prev_day_time = day_time
            day_time = (day_time + dt / DAY_LENGTH) % 1.0
            if game_mode == "survival" and day_time < prev_day_time:
                day_count += 1  # dagcyclus net rondgegaan

            if game_mode == "survival":
                if player.y > WORLD_HEIGHT * TILE * 0.6:
                    check_achievement("delver", True)
                if not tutorial_done:
                    done_n, _ = tutorial_progress()
                    if done_n >= len(TUTORIAL_STEPS):
                        tutorial_done = True
                update_mobs(dt)
                update_boss(dt)
                update_health(dt)
                update_grass_regrow(dt)
                collect_decorations()
            else:
                if game_mode == "parkour":
                    _parkour_update(dt)
                elif game_mode == "tower":
                    _tower_update(dt)
                elif game_mode == "arena":
                    _arena_update(dt)
                elif game_mode == "runner":
                    _runner_update(dt)
                elif game_mode == "doelwit":
                    _doelwit_update(dt)
            update_particles(dt)
            if game_mode == "survival":
                update_gems(dt)
            if eating_timer > 0:
                eating_timer -= dt

            draw_background()
            draw_world()
            draw_player()
            if game_mode == "survival":
                draw_hud()
                if tutorial_visible:
                    draw_tutorial()
            else:
                _draw_mode_extras()
                draw_mode_hud()
            draw_achievements()
        elif state == STATE_MENU:
            draw_menu()
            if tutorial_visible:
                draw_tutorial()
        elif state == STATE_CRAFTING:
            draw_background()
            draw_world()
            draw_player()
            draw_crafting()
        elif state == STATE_CHEST:
            draw_background()
            draw_world()
            draw_player()
            draw_chest()
        elif state == STATE_INVENTORY:
            draw_background()
            draw_world()
            draw_player()
            draw_inventory()
        elif state == STATE_CRAFTING_TABLE:
            draw_background()
            draw_world()
            draw_player()
            draw_crafting_table()
        elif state == STATE_CONTEXT_MENU:
            draw_background()
            draw_world()
            draw_player()
            draw_hud()
            draw_context_menu()
        else:
            draw_background()
            draw_world()
            draw_player()
            draw_pause()

        if _update_closing:
            overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
            overlay.set_alpha(210)
            overlay.fill((10, 12, 20))
            screen.blit(overlay, (0, 0))
            line1 = title_font.render("MarwanaOS wordt bijgewerkt", True, WHITE)
            line2 = small_font.render(
                "Je wereld wordt veilig opgeslagen…", True, (220, 225, 240))
            screen.blit(line1, (SCREEN_WIDTH // 2 - line1.get_width() // 2,
                                SCREEN_HEIGHT // 2 - 24))
            screen.blit(line2, (SCREEN_WIDTH // 2 - line2.get_width() // 2,
                                SCREEN_HEIGHT // 2 + 14))

        pygame.display.flip()

    if game_mode == "survival":
        save_world()
    pygame.quit()


# =========================================================
# AFSLUITEN
# =========================================================

if __name__ == "__main__":
    run()

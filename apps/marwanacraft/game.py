
import pygame
import random
import json
import math
import sys
from pathlib import Path

from core.config import APP_DATA_DIR

# =========================================================
# MINECRAFT 2D - CLASSIC EDITION
# Gebaseerd op het oorspronkelijke Pygame-project
# =========================================================

# Initialize only the modules this game uses. pygame.init() also probes
# joystick/gamecontroller hardware, which can stall indefinitely on some
# Windows machines (known SDL2 joystick-enumeration hang).
pygame.display.init()
pygame.font.init()

# ---------------------------------------------------------
# CONFIGURATIE
# ---------------------------------------------------------

SCREEN_WIDTH = 960
SCREEN_HEIGHT = 640
FPS = 60

TILE = 32
WORLD_WIDTH = 180
WORLD_HEIGHT = 60

PLAYER_WIDTH = 22
PLAYER_HEIGHT = 46

PLAYER_SPEED = 210
JUMP_STRENGTH = 430
GRAVITY = 1150
MAX_FALL_SPEED = 650

REACH = TILE * 5

SAVE_DIR = APP_DATA_DIR / "MarwanaCraft"
SAVE_DIR.mkdir(parents=True, exist_ok=True)
SAVE_FILE = SAVE_DIR / "world.json"

screen = pygame.display.set_mode(
    (SCREEN_WIDTH, SCREEN_HEIGHT)
)
pygame.display.set_caption("Minecraft 2D - Classic Edition")

clock = pygame.time.Clock()

font = pygame.font.SysFont("Arial", 20, bold=True)
small_font = pygame.font.SysFont("Arial", 14)
title_font = pygame.font.SysFont("Arial", 38, bold=True)

# ---------------------------------------------------------
# KLEUREN
# ---------------------------------------------------------

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

SKY = (125, 190, 245)
SUN = (255, 225, 100)

# ---------------------------------------------------------
# BLOKKEN
# ---------------------------------------------------------

BLOCKS = {
    1: {
        "name": "Gras",
        "color": (100, 180, 65)
    },
    2: {
        "name": "Aarde",
        "color": (135, 88, 53)
    },
    3: {
        "name": "Steen",
        "color": (125, 125, 125)
    },
    4: {
        "name": "Hout",
        "color": (120, 82, 45)
    },
    5: {
        "name": "Bladeren",
        "color": (55, 135, 55)
    },
}

HOTBAR = [1, 2, 3, 4, 5]

inventory = {
    1: 20,
    2: 40,
    3: 20,
    4: 10,
    5: 10,
}

selected_slot = 0

# ---------------------------------------------------------
# WERELD
# ---------------------------------------------------------

world = {}


def generate_world(seed=None):
    """Genereert een nieuwe wereld met terrein en bomen."""

    global world

    rng = random.Random(seed)
    world = {}

    ground_height = 27

    # Terrein genereren
    for x in range(WORLD_WIDTH):

        ground_height += rng.choice(
            [-1, 0, 0, 0, 1]
        )

        ground_height = max(
            19,
            min(34, ground_height)
        )

        for y in range(ground_height, WORLD_HEIGHT):

            if y == ground_height:
                block = 1
            elif y < ground_height + 5:
                block = 2
            else:
                block = 3

            world[(x, y)] = block

    # Bomen genereren
    for x in range(5, WORLD_WIDTH - 5):

        if rng.random() > 0.045:
            continue

        ground = next(
            (
                y for y in range(WORLD_HEIGHT)
                if world.get((x, y)) == 1
            ),
            None
        )

        if ground is None:
            continue

        tree_height = rng.randint(3, 5)
        top = ground - tree_height

        # Boomstam
        for i in range(1, tree_height + 1):
            if top + i >= 0:
                world[(x, top + i)] = 4

        # Boombladeren
        for dx in range(-2, 3):
            for dy in range(-2, 2):

                pos = (x + dx, top + dy)

                if pos not in world and 0 <= pos[1] < WORLD_HEIGHT:
                    world[pos] = 5


generate_world()

# ---------------------------------------------------------
# SPELER
# ---------------------------------------------------------

player = pygame.Rect(
    100,
    100,
    PLAYER_WIDTH,
    PLAYER_HEIGHT
)

velocity_x = 0.0
velocity_y = 0.0

on_ground = False
facing = 1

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

    max_x = max(
        0,
        WORLD_WIDTH * TILE - SCREEN_WIDTH
    )

    max_y = max(
        0,
        WORLD_HEIGHT * TILE - SCREEN_HEIGHT
    )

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
    right = min(WORLD_WIDTH - 1, rect.right // TILE)

    top = max(0, rect.top // TILE)
    bottom = min(WORLD_HEIGHT - 1, rect.bottom // TILE)

    for x in range(left, right + 1):
        for y in range(top, bottom + 1):

            if (x, y) not in world:
                continue

            block_rect = pygame.Rect(
                x * TILE,
                y * TILE,
                TILE,
                TILE
            )

            if rect.colliderect(block_rect):
                collisions.append(block_rect)

    return collisions


def move_player(dx, dy):
    """Verplaatst de speler en verwerkt botsingen per as."""

    global velocity_x, velocity_y, on_ground

    # Horizontale beweging
    player.x += round(dx)

    for block in get_collisions(player):

        if dx > 0:
            player.right = block.left

        elif dx < 0:
            player.left = block.right

    # Verticale beweging
    player.y += round(dy)

    on_ground = False

    for block in get_collisions(player):

        if dy > 0:
            player.bottom = block.top
            velocity_y = 0
            on_ground = True

        elif dy < 0:
            player.top = block.bottom
            velocity_y = 0

    # Wereldgrenzen
    player.left = max(0, player.left)
    player.right = min(
        WORLD_WIDTH * TILE,
        player.right
    )

    # Onderkant van de wereld
    if player.bottom >= WORLD_HEIGHT * TILE:
        player.bottom = WORLD_HEIGHT * TILE
        velocity_y = 0
        on_ground = True


# ---------------------------------------------------------
# BLOKKEN
# ---------------------------------------------------------

def get_mouse_block():
    mouse_x, mouse_y = pygame.mouse.get_pos()

    world_x = mouse_x + camera_x
    world_y = mouse_y + camera_y

    return (
        int(world_x // TILE),
        int(world_y // TILE)
    )


def in_reach(x, y):
    center_x = x * TILE + TILE / 2
    center_y = y * TILE + TILE / 2

    distance = math.hypot(
        player.centerx - center_x,
        player.centery - center_y
    )

    return distance <= REACH


def mine_block(x, y):
    pos = (x, y)

    if pos not in world:
        return

    if not in_reach(x, y):
        return

    if y >= WORLD_HEIGHT - 1:
        return

    block = world.pop(pos)

    inventory[block] = inventory.get(block, 0) + 1


def place_block(x, y):
    pos = (x, y)

    if not (0 <= x < WORLD_WIDTH):
        return

    if not (0 <= y < WORLD_HEIGHT - 1):
        return

    if pos in world:
        return

    if not in_reach(x, y):
        return

    block = HOTBAR[selected_slot]

    if inventory.get(block, 0) <= 0:
        return

    block_rect = pygame.Rect(
        x * TILE,
        y * TILE,
        TILE,
        TILE
    )

    # Je kunt geen blok in jezelf plaatsen.
    if player.colliderect(block_rect):
        return

    world[pos] = block
    inventory[block] -= 1


# ---------------------------------------------------------
# OPSLAAN
# ---------------------------------------------------------

def save_world():
    data = {
        "version": 1,
        "world": [
            [x, y, block]
            for (x, y), block in world.items()
        ],
        "inventory": inventory,
        "player": [player.x, player.y],
        "selected_slot": selected_slot
    }

    try:
        temp_file = SAVE_FILE.with_suffix(".tmp")

        with open(temp_file, "w", encoding="utf-8") as file:
            json.dump(data, file)

        temp_file.replace(SAVE_FILE)

        print("Wereld succesvol opgeslagen!")

    except (OSError, TypeError, ValueError) as error:
        print("Opslaan mislukt:", error)


def load_world():
    global world, velocity_x, velocity_y, selected_slot

    if not SAVE_FILE.exists():
        print("Geen opgeslagen wereld gevonden.")
        return

    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        if data.get("version") != 1:
            print("Onbekende opslagversie.")
            return

        loaded_world = {}

        for entry in data["world"]:

            if len(entry) != 3:
                continue

            x, y, block = map(int, entry)

            if (
                0 <= x < WORLD_WIDTH
                and 0 <= y < WORLD_HEIGHT
                and block in BLOCKS
            ):
                loaded_world[(x, y)] = block

        loaded_inventory = {}

        for block in HOTBAR:
            amount = int(data["inventory"].get(str(block), 0))
            loaded_inventory[block] = max(0, amount)

        px, py = map(int, data["player"])

        loaded_player = pygame.Rect(
            px, py, PLAYER_WIDTH, PLAYER_HEIGHT
        )

        # Alleen laden als de speler niet in een blok staat.
        if get_collisions_for_world(loaded_player, loaded_world):
            print("Opslag afgewezen: spelerpositie is ongeldig.")
            return

        world = loaded_world
        inventory.update(loaded_inventory)

        player.x = px
        player.y = py

        velocity_x = 0
        velocity_y = 0

        slot = int(data.get("selected_slot", 0))
        selected_slot = max(0, min(slot, len(HOTBAR) - 1))

        print("Wereld succesvol geladen!")

    except (OSError, ValueError, KeyError, TypeError) as error:
        print("Laden mislukt:", error)


def get_collisions_for_world(rect, target_world):
    collisions = []

    for x, y in target_world:

        block_rect = pygame.Rect(
            x * TILE,
            y * TILE,
            TILE,
            TILE
        )

        if rect.colliderect(block_rect):
            collisions.append(block_rect)

    return collisions


# ---------------------------------------------------------
# ACHTERGROND
# ---------------------------------------------------------

clouds = [
    [100, 100],
    [450, 170],
    [800, 90],
    [1150, 200],
]


def draw_background():
    screen.fill(SKY)

    pygame.draw.circle(
        screen,
        SUN,
        (SCREEN_WIDTH - 120, 105),
        42
    )

    # Wolken met parallax
    for cloud_x, cloud_y in clouds:

        screen_x = int(
            (cloud_x - camera_x * 0.25) % (SCREEN_WIDTH + 160) - 80
        )

        pygame.draw.circle(
            screen, WHITE, (screen_x, cloud_y), 20
        )
        pygame.draw.circle(
            screen, WHITE, (screen_x + 25, cloud_y - 8), 25
        )
        pygame.draw.circle(
            screen, WHITE, (screen_x + 50, cloud_y), 20
        )


# ---------------------------------------------------------
# WERELD TEKENEN
# ---------------------------------------------------------

def draw_world():
    start_x = max(0, int(camera_x // TILE))
    end_x = min(
        WORLD_WIDTH,
        int((camera_x + SCREEN_WIDTH) // TILE) + 2
    )

    start_y = max(0, int(camera_y // TILE))
    end_y = min(
        WORLD_HEIGHT,
        int((camera_y + SCREEN_HEIGHT) // TILE) + 2
    )

    for x in range(start_x, end_x):

        for y in range(start_y, end_y):

            block = world.get((x, y))

            if block is None:
                continue

            rect = pygame.Rect(
                int(x * TILE - camera_x),
                int(y * TILE - camera_y),
                TILE,
                TILE
            )

            color = BLOCKS[block]["color"]

            pygame.draw.rect(screen, color, rect)

            # Klassieke blokdetails
            if block == 1:

                pygame.draw.rect(
                    screen,
                    (120, 195, 75),
                    (rect.x, rect.y, TILE, 6)
                )

            elif block == 2:

                pygame.draw.rect(
                    screen,
                    (115, 70, 42),
                    (rect.x + 5, rect.y + 12, 4, 3)
                )

                pygame.draw.rect(
                    screen,
                    (155, 105, 65),
                    (rect.x + 21, rect.y + 22, 5, 4)
                )

            elif block == 3:

                pygame.draw.rect(
                    screen,
                    (150, 150, 150),
                    (rect.x + 7, rect.y + 8, 6, 5)
                )

                pygame.draw.rect(
                    screen,
                    (95, 95, 95),
                    (rect.x + 21, rect.y + 21, 5, 5)
                )

            elif block == 4:

                pygame.draw.line(
                    screen,
                    (85, 55, 30),
                    (rect.x + 9, rect.y),
                    (rect.x + 9, rect.bottom),
                    2
                )

            elif block == 5:

                pygame.draw.rect(
                    screen,
                    (35, 105, 35),
                    (rect.x + 7, rect.y + 8, 5, 5)
                )

            pygame.draw.rect(
                screen,
                (35, 35, 35),
                rect,
                1
            )


# ---------------------------------------------------------
# SPELER TEKENEN
# ---------------------------------------------------------

def draw_player():
    x = int(player.x - camera_x)
    y = int(player.y - camera_y)

    # Lichaam
    pygame.draw.rect(
        screen,
        (45, 85, 210),
        (x, y + 17, PLAYER_WIDTH, PLAYER_HEIGHT - 17)
    )

    # Hoofd
    pygame.draw.rect(
        screen,
        (220, 175, 130),
        (x + 1, y, PLAYER_WIDTH - 2, 18)
    )

    # Haar
    pygame.draw.rect(
        screen,
        (75, 45, 25),
        (x + 1, y, PLAYER_WIDTH - 2, 4)
    )

    # Ogen
    eye_x = x + (15 if facing > 0 else 5)

    pygame.draw.rect(
        screen,
        BLACK,
        (eye_x, y + 8, 3, 3)
    )

    # Benen
    pygame.draw.rect(
        screen,
        (45, 45, 125),
        (x + 2, y + 34, 8, 12)
    )

    pygame.draw.rect(
        screen,
        (45, 45, 125),
        (x + 12, y + 34, 8, 12)
    )


# ---------------------------------------------------------
# HOTBAR
# ---------------------------------------------------------

def draw_hotbar():
    bar_width = 5 * 58 + 10
    start_x = SCREEN_WIDTH // 2 - bar_width // 2
    start_y = SCREEN_HEIGHT - 68

    for i, block in enumerate(HOTBAR):

        x = start_x + i * 58

        rect = pygame.Rect(
            x, start_y, 52, 52
        )

        background = (
            (210, 185, 90)
            if i == selected_slot
            else (65, 65, 65)
        )

        pygame.draw.rect(
            screen,
            background,
            rect
        )

        pygame.draw.rect(
            screen,
            (220, 220, 220),
            rect,
            2
        )

        pygame.draw.rect(
            screen,
            BLOCKS[block]["color"],
            (x + 10, start_y + 9, 32, 30)
        )

        count = small_font.render(
            str(inventory[block]),
            True,
            WHITE
        )

        screen.blit(
            count,
            (x + 34, start_y + 34)
        )

        number = small_font.render(
            str(i + 1),
            True,
            WHITE
        )

        screen.blit(
            number,
            (x + 4, start_y + 2)
        )


# ---------------------------------------------------------
# INTERFACE
# ---------------------------------------------------------

def draw_interface():
    selected_block = HOTBAR[selected_slot]

    label = font.render(
        f"Blok: {BLOCKS[selected_block]['name']}",
        True,
        WHITE
    )

    screen.blit(label, (15, 15))

    controls = small_font.render(
        "A/D: Bewegen | SPACE: Springen | Links: Mijn | Rechts: Bouw",
        True,
        WHITE
    )

    screen.blit(
        controls,
        (15, SCREEN_HEIGHT - 94)
    )

    controls2 = small_font.render(
        "1-5: Selecteren | F5: Opslaan | F9: Laden | ESC: Afsluiten",
        True,
        WHITE
    )

    screen.blit(
        controls2,
        (15, SCREEN_HEIGHT - 76)
    )

    draw_hotbar()

    # Selectiekader rond het doelblok
    mx, my = get_mouse_block()

    if in_reach(mx, my):
        rect = pygame.Rect(
            int(mx * TILE - camera_x),
            int(my * TILE - camera_y),
            TILE,
            TILE
        )

        pygame.draw.rect(
            screen,
            WHITE,
            rect,
            2
        )


# =========================================================
# HOOFDLOOP
# =========================================================

def run():
    global running, velocity_x, velocity_y, on_ground, facing, selected_slot
    running = True
    while running:

        dt = min(clock.tick(FPS) / 1000.0, 0.05)

    # -----------------------------------------------------
    # EVENTS
    # -----------------------------------------------------

        for event in pygame.event.get():

            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:

                if event.key == pygame.K_ESCAPE:
                    running = False

                elif event.key == pygame.K_SPACE and on_ground:
                    velocity_y = -JUMP_STRENGTH
                    on_ground = False

                elif event.key == pygame.K_F5:
                    save_world()

                elif event.key == pygame.K_F9:
                    load_world()

                elif event.key == pygame.K_F1:
                    generate_world()

                    player.x = 100
                    player.y = 100

                    velocity_x = 0
                    velocity_y = 0

                    on_ground = False

                elif pygame.K_1 <= event.key <= pygame.K_5:
                    selected_slot = event.key - pygame.K_1

            elif event.type == pygame.MOUSEBUTTONDOWN:

                if event.button == 1:
                    x, y = get_mouse_block()
                    mine_block(x, y)

                elif event.button == 3:
                    x, y = get_mouse_block()
                    place_block(x, y)

                elif event.button == 4:
                    selected_slot = (
                        selected_slot - 1
                    ) % len(HOTBAR)

                elif event.button == 5:
                    selected_slot = (
                        selected_slot + 1
                    ) % len(HOTBAR)

            elif event.type == pygame.MOUSEWHEEL:

                selected_slot = (
                    selected_slot - event.y
                ) % len(HOTBAR)

    # -----------------------------------------------------
    # BEWEGING
    # -----------------------------------------------------

        keys = pygame.key.get_pressed()

        velocity_x = 0

        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            velocity_x = -PLAYER_SPEED
            facing = -1

        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            velocity_x = PLAYER_SPEED
            facing = 1

    # Zwaartekracht
        velocity_y = min(
            velocity_y + GRAVITY * dt,
            MAX_FALL_SPEED
        )

    # Speler bewegen
        move_player(
            velocity_x * dt,
            velocity_y * dt
        )

    # Camera bijwerken
        update_camera(dt)

    # -----------------------------------------------------
    # RENDEREN
    # -----------------------------------------------------

        draw_background()
        draw_world()
        draw_player()
        draw_interface()

        pygame.display.flip()


# =========================================================
# AFSLUITEN
# =========================================================

    pygame.quit()


if __name__ == "__main__":
    run()

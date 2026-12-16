#!/usr/bin/env python3
"""Generate all of Tidepool's pixel art from text pixel grids.

This is the real art (decided 2026-10-12): every frame is drawn here as
characters mapped to a palette, so it can be tweaked and regenerated.
Hand-drawn replacements stay possible if they keep the same sheet layout
and manifest keys.

Outputs:
    Assets/Skins/pibbo/   sprites.png, manifest.json, preview.gif, sprites@8x.png
    Assets/UI/            ui.png + ui.json (pixel font, emoji icons, speech bubble)
    Assets/AppIcon/       AppIcon.icns + AppIcon.png (Pibbo in his tide pool; needs macOS iconutil)
    Assets/Games/         games.png + games.json (game window frame, game art), preview-games.png

Usage:
    python3 Tools/generate_sprites.py

Requires: Python 3.10+, Pillow
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SKIN_DIR = ROOT / "Assets/Skins/pibbo"
UI_DIR = ROOT / "Assets/UI"
ICON_DIR = ROOT / "Assets/AppIcon"
GAMES_DIR = ROOT / "Assets/Games"

SIZE = 16  # frame size in pixels; the bottom 3 rows are water

PALETTE = {
    "o": (62, 42, 31),     # outline
    "b": (140, 90, 60),    # fur
    "d": (110, 69, 48),    # dark fur / eyelid
    "l": (233, 210, 176),  # cream face
    "e": (42, 27, 18),     # eye / mouth
    "n": (42, 27, 18),     # nose
    "c": (232, 160, 160),  # cheek / tongue
    "p": (90, 58, 40),     # paw
    "s": (244, 199, 184),  # shell
    "S": (217, 150, 127),  # shell ridge
    "h": (108, 123, 168),  # headphone band
    "H": (74, 86, 128),    # headphone cup
    "m": (245, 214, 110),  # yellow: music note, sun, flower centre, spark
    "k": (94, 156, 82),    # kelp / leaf
    "K": (63, 122, 58),    # dark kelp / stem
    "z": (159, 179, 217),  # zzz
    "u": (207, 234, 247),  # bubble
    "w": (111, 183, 217),  # water / raindrop
    "W": (191, 230, 245),  # foam / steam
    "x": (76, 147, 189),   # deep water
    "X": (250, 250, 255),  # snow / star
    "g": (96, 168, 160),   # watering can
    "G": (64, 124, 118),   # watering can dark
    "r": (150, 150, 146),  # rock
    "R": (108, 108, 104),  # rock shadow
    "q": (34, 34, 44),     # sunglasses
    "M": (200, 92, 80),    # mug
    "D": (96, 60, 40),     # cocoa / soil
    "L": (222, 130, 60),   # autumn leaf
    "f": (240, 150, 180),  # petal / flower
    "F": (214, 108, 146),  # dark petal
    "t": (196, 110, 74),   # terracotta pot
    "T": (160, 85, 58),    # pot rim
    "j": (176, 88, 36),    # pumpkin ridge
    "y": (255, 226, 120),  # candle glow
    "Y": (250, 176, 70),   # candle glow, dimmer
    "v": (52, 44, 64),     # bat
    "C": (214, 92, 72),    # crab
    "Q": (150, 58, 46),    # crab dark
    "B": (198, 160, 118),  # friend otter's fur (lighter than Pibbo)
    "A": (166, 128, 92),   # friend otter's dark fur / paws
    "a": (222, 146, 66),   # autumn leaf on the plants
    "E": (170, 92, 46),    # autumn leaf, dark
    "U": (236, 208, 150),  # light wood: oar, rod, baton
    "8": (156, 120, 196),  # lavender
    "9": (120, 88, 168),   # lavender, darker
    "0": (110, 150, 214),  # bluebell
    "i": (190, 182, 140),  # winter: dry grass
    "I": (146, 138, 104),  # winter: dry grass, dark
    "J": (236, 160, 200),  # jellyfish (v2.5)
    "P": (255, 214, 236),  # jellyfish glow
    "1": (250, 214, 90),   # duckling
    "2": (232, 140, 50),   # duck's beak
    "3": (128, 156, 84),   # turtle shell
    "4": (88, 112, 60),    # turtle shell, dark
    "5": (156, 186, 128),  # turtle skin
    "O": (236, 124, 104),  # octopus (v2.6)
    "V": (196, 88, 78),    # octopus arms
    "N": (84, 108, 140),   # whale, far off
    "Z": (132, 156, 186),  # whale, lit
}

# The plants' greens per season (flower stem/leaves and the meadow): autumn
# turns them orange, winter dries them out. Spring and summer keep the greens.
SEASON_GREENS = {"autumn": {"k": "a", "K": "E"}, "winter": {"k": "i", "K": "I"}}

# Left half of Pibbo's base pose (columns 0-7); mirrored to columns 8-15.
BASE_HALF = [
    "........",  # 0
    "....oooo",  # 1  top of head
    "...obbbb",  # 2
    ".dobbbbb",  # 3  ear nubs
    "..obbbbb",  # 4  eyes
    "..obblln",  # 5  muzzle + nose
    "..obclll",  # 6  cheek
    "...oblll",  # 7  chin
    "...obbbb",  # 8  neck
    "..obbbbb",  # 9
    "..obppss",  # 10 paws + shell
    "..obbpSs",  # 11
    "..obbbbb",  # 12
    "..obbbbb",  # 13 (under water)
    "..obbbbb",  # 14
    "...ooooo",  # 15
]


# ---------------------------------------------------------------- helpers

def base():
    return [list(r + r[::-1]) for r in BASE_HALF]


def blank():
    return [["."] * SIZE for _ in range(SIZE)]


def put(grid, points, ch):
    for r, c in points:
        if 0 <= r < SIZE and 0 <= c < SIZE:
            grid[r][c] = ch


def stamp(grid, top, left, rows):
    """Draw a small picture; '.' is transparent."""
    for dr, row in enumerate(rows):
        for dc, ch in enumerate(row):
            if ch != ".":
                put(grid, [(top + dr, left + dc)], ch)


def eyes(grid, style):
    """style: 'lazy' (half-closed), 'open', 'closed' (happy arcs), 'up' (looking up)."""
    if style == "lazy":
        put(grid, [(3, 4), (3, 5), (3, 10), (3, 11)], "d")
        put(grid, [(4, 4), (4, 5), (4, 10), (4, 11)], "e")
    elif style == "open":
        put(grid, [(3, 5), (4, 5), (3, 10), (4, 10)], "e")
    elif style == "closed":
        put(grid, [(4, 4), (3, 5), (3, 10), (4, 11)], "e")
    elif style == "up":
        put(grid, [(3, 5), (3, 10)], "e")


def remove_shell(grid):
    for c in (6, 7, 8, 9):
        grid[10][c] = "b"
        grid[11][c] = "p" if c in (6, 9) else "b"


def shift(grid, dy):
    """Move the otter down by dy rows (content above becomes empty)."""
    return [["."] * SIZE for _ in range(dy)] + grid[: SIZE - dy] if dy > 0 else grid


def water(grid, phase):
    for c in range(SIZE):
        grid[13][c] = "W" if (c + phase) % 5 == 0 else "w"
        grid[14][c] = "w"
        grid[15][c] = "x" if (c + phase) % 3 else "w"
    return grid


def headphones(grid):
    put(grid, [(0, c) for c in range(4, 12)], "h")
    put(grid, [(1, 3), (1, 12), (2, 2), (2, 13)], "h")
    put(grid, [(r, c) for r in (3, 4, 5) for c in (0, 1, 14, 15)], "H")


def kelp(grid):
    put(grid, [(9, 2), (9, 3), (10, 4), (10, 5), (10, 6), (11, 7), (11, 8),
               (11, 9), (12, 10), (12, 11), (12, 12)], "k")
    put(grid, [(9, 4), (12, 13)], "K")


def mouth(grid, size):
    """0 = none, 1 = small 'o', 2 = big yawn."""
    if size == 1:
        put(grid, [(7, 7), (7, 8)], "e")
    elif size == 2:
        put(grid, [(6, 7), (6, 8), (7, 6), (7, 9)], "e")
        put(grid, [(7, 7), (7, 8)], "c")


# ---------------------------------------------------------------- states

def frame_hidden(i):
    g = base()
    eyes(g, "lazy")
    g = shift(g, 8 + (i % 2))  # only eyes and head top above water
    return water(g, i)


def frame_peek(i):
    g = base()
    eyes(g, "lazy" if i == 2 else "open")  # frame 2 is a slow blink
    g = shift(g, [5, 5, 6, 5][i])
    return water(g, i)


def frame_chill(i):
    g = base()
    eyes(g, "lazy")
    g = shift(g, [0, 0, 1, 1][i])
    return water(g, i // 2)


def frame_music(i):
    g = base()
    eyes(g, "closed")
    headphones(g)
    g = shift(g, [1, 0, 1, 0][i])  # the gentle bob lives in the frames; head down on the beat
    note = [(1, 14), (2, 14), (1, 15)] if i < 2 else [(0, 15), (1, 15), (0, 14)]
    put(g, note, "m")
    return water(g, i)


def frame_sleep(i):
    g = base()
    eyes(g, "closed")
    remove_shell(g)
    kelp(g)
    g = shift(g, i)
    if i == 0:
        put(g, [(0, 13), (0, 14), (1, 14), (2, 14), (2, 15)], "z")
    else:
        put(g, [(1, 14), (1, 15), (2, 15)], "z")
    g = water(g, i)
    put(g, [(13, 2), (14, 1), (15, 2), (13, 14), (14, 15), (15, 14)], "K")
    return g


# ---------------------------------------------------------------- actions

def frame_submerged(i):
    """Work mode: under water, a few bubbles."""
    g = water(blank(), i)
    put(g, [(14, c) for c in range(5, 11)], "x")  # shadow under water
    put(g, [[(12, 7)], [(11, 7), (12, 9)], [(10, 8), (11, 9)], [(12, 6)]][i], "u")
    return g


def frame_unplug(i):
    """Music stops: lifts the headphones off and sets them aside (plays once)."""
    g = base()
    if i == 0:
        eyes(g, "closed")
        headphones(g)
    elif i == 1:  # lifting
        eyes(g, "closed")
        put(g, [(0, c) for c in range(4, 12)] + [(1, 3), (1, 12)], "h")
        put(g, [(r, c) for r in (2, 3) for c in (1, 2, 13, 14)], "H")
        put(g, [(4, 1), (4, 14)], "p")
    elif i == 2:  # held above his head
        eyes(g, "open")
        put(g, [(0, c) for c in range(3, 13)], "h")
        put(g, [(r, c) for r in (0, 1) for c in (1, 2, 13, 14)], "H")
        put(g, [(2, 1), (2, 14)], "p")
    else:  # set down beside him
        eyes(g, "lazy")
        put(g, [(9, 13), (9, 14)], "h")
        put(g, [(10, 14), (10, 15), (11, 14), (11, 15)], "H")
    return water(g, 0)


BACK_BODY = [
    "..........oooo..",
    "..pp.psp..obbbbo",
    ".obbbbbbbbblelbo",
    ".obllllllbblnlco",
    ".obbbbbbbbbbbbo.",
    "..oooooooooooo..",
]


def frame_backfloat(i):
    """Petted: rolls onto his back and floats, a little heart rising."""
    g = blank()
    body = BACK_BODY
    stamp(g, 7 + [0, 0, 1, 1][i], 0, body)
    heart = ["f.f", "fff", ".f."]
    stamp(g, [4, 3, 2, 1][i], 6 + (i % 2), heart)
    g = water(g, i // 2)
    # the body floats on the surface: draw it back over the top water row
    for c, ch in enumerate(body[5 if i < 2 else 4]):
        if ch != ".":
            put(g, [(12 + [0, 0, 1, 1][i] - (0 if i < 2 else 1), c)], ch)
    return g


def frame_holdpaw(i):
    """Cursor resting on him: reaches up and holds your 'paw', swaying."""
    g = base()
    eyes(g, "closed")
    put(g, [(6, 4), (6, 11)], "c")
    # a chunky raised arm on his right, swaying a pixel side to side
    col = 12 if i % 2 == 0 else 13
    top = 0 if i < 2 else 1
    arm = ["opo", "opp", ".bbo", ".bbo"]
    stamp(g, top, col - 1, arm)
    put(g, [(top + 4, col), (top + 4, col + 1)], "b")
    return water(g, i // 2)


def frame_friendpaw(i):
    """Holding paws with the friend otter on his left (holdpaw, mirrored)."""
    g = frame_holdpaw(i)
    return [row[::-1] for row in g[:13]] + g[13:]  # mirror the otter, keep the water as is


def frame_admire(i):
    """After the rain: looks up at the rainbow, a little 'oh'."""
    g = base()
    eyes(g, "up")
    if i >= 2:
        mouth(g, 1)
    return water(g, i // 2)


def frame_look(i):
    """A splash nearby: turns to look at it."""
    g = base()
    put(g, [(3, 4), (4, 4), (3, 9), (4, 9)], "e")  # eyes glance left
    if i == 1:
        put(g, [(0, 1), (1, 1), (3, 1)], "m")  # !
    return water(g, i)


def frame_ripple(i):
    """Effect drawn over the water where you clicked (transparent elsewhere)."""
    g = blank()
    if i == 0:
        put(g, [(10, 7), (9, 8), (11, 9), (10, 6)], "u")
        put(g, [(12, 7), (12, 8)], "W")
    elif i == 1:
        put(g, [(11, 5), (10, 10)], "u")
        put(g, [(13, c) for c in (6, 7, 8, 9)] + [(12, 5), (12, 10)], "W")
    elif i == 2:
        put(g, [(13, c) for c in (3, 4, 11, 12)] + [(12, 5), (12, 10), (14, 6), (14, 9)], "W")
    else:
        put(g, [(13, c) for c in (1, 2, 13, 14)] + [(14, 4), (14, 11)], "W")
    return g


def frame_water(i):
    """Idle: waters the flower on his left with a tiny can."""
    g = base()
    eyes(g, "lazy")
    can = [
        ["..GG.", ".g..g", "gggg.", "gggg.", ".gg.."],   # upright
        ["..GG.", "g...g", "gggg.", "gggg.", ".gg.."],   # tilting
        ["..GG.", "g...g", "gggg.", "gggg.", ".gg.."],
        ["..GG.", "g...g", "gggg.", "gggg.", ".gg.."],
    ][i]
    stamp(g, 6 if i == 0 else 7, 0, can)
    put(g, [(9, 4), (10, 4)], "p")  # paw holding it
    drops = [[], [(9, 0)], [(10, 0), (12, 0)], [(11, 0)]][i]
    put(g, drops, "w")
    return water(g, i)


def frame_note(i):
    """Opens a message in a bottle and reads the note, eyes moving along it."""
    g = base()
    remove_shell(g)
    put(g, [(4, 5), (4, 10)] if i % 2 == 0 else [(4, 6), (4, 11)], "e")  # reading left to right
    stamp(g, 8, 4, ["XXXXXXXX", "XzzXzzzX", "XXXXXXXX", "XzzzXzzX"])
    put(g, [(9, 3), (11, 3), (9, 12), (11, 12)], "p")  # paws holding the note
    return water(g, i // 2)


def frame_wish(i):
    """Saw a shooting star: paws together, eyes shut, making a wish."""
    g = base()
    eyes(g, "closed")
    put(g, [(7, 7), (7, 8), (8, 7), (8, 8)], "p")  # paws together under his chin
    put(g, [(6, 6), (6, 9)], "o")
    sparkles = [[(1, 2), (3, 14)], [(0, 13), (2, 1)], [(1, 14), (3, 2)], [(0, 2), (2, 13)]][i]
    put(g, sparkles, "y")
    return water(g, i // 2)


def frame_game(i):
    """Pixel Tide is on: headphones on, playing the little handheld, paws mashing."""
    g = base()
    headphones(g)
    remove_shell(g)
    put(g, [(4, 5), (4, 10)], "e")  # eyes down on the screen
    stamp(g, 7, 5, ["oooooo", "okkkko", "orRrMo", "oooooo"])
    put(g, [[(8, 7)], [(8, 8)], [(8, 9)], [(8, 8)]][i], "m")  # the game on its screen
    put(g, [(9, 4), (9, 11)] if i % 2 == 0 else [(10, 4), (10, 11)], "p")  # paws mashing
    return water(shift(g, [0, 1, 0, 1][i]), i // 2)


KEYBOARD = ["DDDDDDDDDD", "DXqXqXXqXD", "DXXXXXXXXD"]


def frame_piano(i):
    """Paws on Keys is on: a toy keyboard on his belly, paws hopping across the
    keys, eyes closed and smiling, little notes rising."""
    g = base()
    remove_shell(g)
    eyes(g, "closed")
    stamp(g, 9, 3, KEYBOARD)
    paws = [[(9, 4), (9, 9)], [(9, 6), (9, 11)], [(9, 5), (9, 10)], [(9, 7), (9, 8)]][i]
    put(g, paws, "p")
    notes = [[(2, 1), (1, 1)], [(1, 14), (0, 14)], [(0, 2)], [(2, 13), (1, 13)]][i]  # a note hops up beside him
    put(g, notes, "m")
    return water(shift(g, [0, 0, 1, 0][i]), i // 2)


def keyboard_rises(rows):
    """The toy keyboard comes up out of the water onto his belly (or goes back)."""
    def fn(i):
        g = base()
        remove_shell(g)
        eyes(g, "lazy")
        stamp(g, rows[i], 3, KEYBOARD)
        return water(g, i)
    return fn


def handheld_rises(rows):
    """The handheld comes up into his paws, headphones going on (or both away)."""
    def fn(i):
        g = base()
        remove_shell(g)
        headphones(g)
        eyes(g, "lazy")
        stamp(g, rows[i], 5, ["oooooo", "okkkko", "orRrMo", "oooooo"])
        return water(g, i)
    return fn


def note_unrolls(widths):
    """The note from the bottle unrolls between his paws (or rolls up)."""
    def fn(i):
        g = base()
        remove_shell(g)
        w = widths[i]
        left = 8 - w // 2
        stamp(g, 8, left, ["X" * w, "X" * w, "X" * w, "X" * w])
        put(g, [(9, left - 1), (11, left - 1), (9, left + w), (11, left + w)], "p")
        return water(g, 0)
    return fn


def frame_flip(i):
    """The secret: a flip out of the water with a big splash (plays once)."""
    if i == 0:  # crouch
        g = water(shift(base(), 3), 0)
        splash(g)
        return g
    if i in (1, 3):  # flying, side-on
        g = blank()
        body = BACK_BODY if i == 1 else [row[::-1] for row in BACK_BODY]
        stamp(g, 1 if i == 1 else 2, 0, body)
        g = water(g, 1)
        put(g, [(10, 2), (11, 13), (9, 7)], "W")
        return g
    if i == 2:  # upside down at the top
        g = base()
        eyes(g, "closed")
        upside = [row[:] for row in g[:12]][::-1]
        g = water(upside + [["."] * SIZE for _ in range(4)], 0)
        return g
    if i == 4:  # back into the water: a big splash
        g = water(blank(), 1)
        splash(g, wide=True)
        put(g, [(9, 4), (8, 7), (9, 11), (10, 6), (10, 9)], "W")
        return g
    g = base()  # pops back up, very pleased
    eyes(g, "closed")
    mouth(g, 1)
    g = water(shift(g, 1), 0)
    put(g, [(2, 1), (1, 14)], "W")
    return g


def frame_crack(i):
    """Idle: cracks the shell on his belly with a rock."""
    g = base()
    eyes(g, "open")
    if i % 2 == 0:
        stamp(g, 8, 7, ["rr", "RR"])
        put(g, [(9, 6), (9, 9)], "p")
    else:
        stamp(g, 9, 7, ["rr", "RR"])
        put(g, [(10, 6), (10, 9)], "p")
        put(g, [(9, 5), (9, 10), (8, 4), (8, 11)], "m")  # tok!
    return water(g, i // 2)


def frame_groom(i):
    """Idle: rubs his face with both paws."""
    g = base()
    eyes(g, "closed")
    top = 4 if i % 2 == 0 else 5
    # paws poke out past the outline so they read against the fur
    put(g, [(top, 1), (top, 2), (top + 1, 2), (top + 1, 3), (top, 14), (top, 13), (top + 1, 13), (top + 1, 12)], "p")
    put(g, [(top - 1, 1), (top - 1, 14)], "o")
    return water(g, i // 2)


def frame_stretch(i):
    """Dawn: big stretch, arms up."""
    g = base()
    eyes(g, "closed")
    if i in (1, 2):
        put(g, [(0, 3), (0, 12)], "p")
        put(g, [(1, 2), (2, 2), (1, 13), (2, 13)], "b")
        mouth(g, 1)
    elif i == 0 or i == 3:
        put(g, [(2, 1), (2, 14)], "p")
    return water(g, i)


def frame_yawn(i):
    """Dawn / dusk / night: a slow yawn."""
    g = base()
    eyes(g, "closed" if i in (1, 2) else "lazy")
    mouth(g, [1, 2, 2, 1][i])
    return water(g, i // 2)


def frame_sunbathe(i):
    """Clear day: sunglasses on, soaking up the sun."""
    g = base()
    put(g, [(3, c) for c in (3, 4, 5, 6, 9, 10, 11, 12)] + [(4, c) for c in (4, 5, 10, 11)], "q")
    put(g, [(3, 7), (3, 8)], "q")
    put(g, [(3, 4) if i % 2 == 0 else (3, 10)], "W")  # glint
    g = shift(g, [0, 0, 1, 1][i])
    put(g, [(0, 15), (1, 15), (0, 14)], "m")  # sun
    if i % 2:
        put(g, [(2, 15), (0, 12)], "m")
    return water(g, i // 2)


def frame_raindrops(i):
    """Rain: happily catches raindrops."""
    g = base()
    eyes(g, "closed")
    mouth(g, 1)
    drops = [
        [(0, 3), (2, 12), (5, 15)],
        [(1, 3), (3, 12), (0, 8)],
        [(2, 3), (4, 12), (1, 8)],
        [(3, 3), (0, 13), (2, 8)],
    ][i]
    put(g, drops, "w")
    return water(g, i)


def frame_cocoa(i):
    """Snow: sips hot cocoa, steam rising."""
    g = base()
    eyes(g, "lazy")
    remove_shell(g)
    stamp(g, 9, 6, ["DDDD", "MMMMM", "MMMMM", "MMMM."])
    put(g, [(10, 10), (11, 10)], "M")
    steam = [[(8, 7), (7, 8), (6, 7)], [(8, 8), (7, 7), (6, 8)]][i % 2]
    put(g, steam, "W")
    flakes = [[(0, 2), (3, 14)], [(1, 2), (4, 14)], [(2, 1), (0, 13)], [(3, 1), (1, 13)]][i]
    put(g, flakes, "X")
    return water(g, i // 2)


def frame_huddle(i):
    """Storm: sinks low and keeps an eye on the sky."""
    g = base()
    eyes(g, "open")
    g = shift(g, [5, 5, 6, 5][i])
    streaks = [[(0, 2), (1, 1), (2, 12), (3, 11)], [(1, 4), (2, 3), (0, 14), (1, 13)],
               [(0, 8), (1, 7), (3, 2), (4, 1)], [(2, 14), (3, 13), (0, 5), (1, 4)]][i]
    put(g, streaks, "w")
    return water(g, i)


def frame_leaf(i):
    """Autumn: a maple leaf drifts down onto his head."""
    g = base()
    eyes(g, "up" if i < 2 else "lazy")
    leaf = ["L.L", "LLL", ".K."]
    stamp(g, [-1, 0, 0, 0][i] + [0, 0, 1, 1][i] - 1, [11, 9, 7, 7][i], leaf)
    return water(g, i // 2)


def frame_petal(i):
    """Spring: a petal lands on his nose."""
    g = base()
    eyes(g, "up" if i < 3 else "open")
    put(g, [[(0, 11), (0, 12)], [(2, 10), (2, 11)], [(4, 9), (3, 9)], [(5, 8), (4, 8)]][i], "f")
    return water(g, i // 2)


def frame_stargaze(i):
    """Clear night: looks up at twinkling stars."""
    g = base()
    eyes(g, "up")
    stars = [[(0, 1), (1, 14)], [(0, 1), (0, 9)], [(1, 14), (0, 9)], [(0, 1), (1, 14), (0, 9)]][i]
    put(g, stars, "X")
    return water(g, i // 2)


# ---------------------------------------------------------------- lively days (v2.5)
# More of Pibbo's own life while he's out: everyday things, a few that follow
# the weather and season, and more ways to answer when you play with him.

def back_view(g):
    """The back of his head: the face covered in fur (for a twirl)."""
    for r in range(3, 8):
        for c in range(3, 13):
            if g[r][c] in "lenc":
                g[r][c] = "b"
    put(g, [(3, 1), (3, 14)], "d")
    return g


JUGGLE_LOOP = [(6, 14), (2, 14), (0, 11), (0, 7), (0, 3), (2, 0), (6, 0), (8, 2)]


def frame_juggle(i):
    """Everyday: juggles two little balls over his head, eyes following them."""
    g = base()
    remove_shell(g)
    eyes(g, "up")
    g = shift(g, 1)
    for k, ball in ((2 * i, "M"), (2 * i + 4, "0")):
        r, c = JUGGLE_LOOP[k % 8]
        stamp(g, r, c, [ball * 2, ball * 2])
    put(g, [(10, 3), (10, 12)] if i % 2 == 0 else [(11, 3), (9, 12)], "p")
    return water(g, i // 2)


def frame_blowbubble(i):
    """Everyday: blows one big soap bubble until it pops."""
    g = base()
    eyes(g, "closed" if i < 3 else "open")
    put(g, [(7, 7), (7, 8)], "e")  # lips pursed
    if i == 0:
        put(g, [(6, 10), (7, 10)], "u")
    elif i == 1:
        put(g, [(5, 10), (5, 11), (6, 9), (6, 12), (7, 9), (7, 12), (8, 10), (8, 11)], "u")
        put(g, [(6, 11)], "X")
    elif i == 2:
        ring = [(3, 11), (3, 12), (3, 13), (4, 10), (4, 14), (5, 9), (5, 15), (6, 9), (6, 15),
                (7, 9), (7, 15), (8, 10), (8, 14), (9, 11), (9, 12), (9, 13)]
        put(g, ring, "u")
        put(g, [(4, 12), (5, 11)], "X")
    else:  # pop!
        put(g, [(2, 11), (3, 15), (5, 9), (9, 14), (8, 10), (1, 13)], "W")
        mouth(g, 1)
    return water(g, i // 2)


def frame_slurp(i):
    """Everyday: slurps a long kelp noodle, cheeks puffing at the end."""
    g = base()
    remove_shell(g)
    eyes(g, "closed")
    strand = [(12, 9), (11, 10), (10, 10), (9, 9), (8, 8)]
    length = [5, 4, 2, 0][i]
    put(g, strand[len(strand) - length:], "k")
    put(g, [(7, 7), (7, 8)], "e" if i < 3 else "d")
    if length:
        put(g, [(10, 11)] if length > 2 else [(9, 10)], "p")
    if i == 3:
        put(g, [(6, 3), (6, 4), (6, 11), (6, 12)], "c")  # puffed, happy cheeks
        put(g, [(2, 14)], "m")
    return water(g, i // 2)


def frame_hiccup(i):
    """Everyday: a little hiccup that bounces him up, and a bubble pops out."""
    g = base()
    up = i == 1
    eyes(g, "open" if up else "lazy")
    if up:
        mouth(g, 1)
    g = shift(g, 0 if up else 1)
    put(g, [[], [(1, 14), (0, 13)], [(4, 11)], [(2, 12)]][i], "u" if i else "W")
    if up:
        put(g, [(0, 2), (1, 2), (3, 2)], "m")  # !
    return water(g, i // 2)


def frame_peekaboo(i):
    """Everyday: ducks under the water and pops back up. Peekaboo!"""
    if i in (2, 3):  # under: only bubbles
        g = water(blank(), i)
        put(g, [(14, c) for c in range(5, 11)], "x")
        put(g, [[(12, 7)], [(11, 8), (12, 6)]][i - 2], "u")
        return g
    g = base()
    if i == 0:
        eyes(g, "lazy")
        g = water(shift(g, 7), 0)
        return g
    if i == 1:
        eyes(g, "closed")
        g = water(shift(g, 11), 1)
        put(g, [(12, 4), (12, 11)], "W")
        return g
    eyes(g, "closed")
    mouth(g, 1)
    put(g, [(6, 3), (6, 12)], "c")
    g = water(shift(g, 0 if i == 4 else 1), i)
    if i == 4:
        splash(g, wide=True)
        put(g, [(1, 1), (0, 14)], "W")
    return g


def frame_hello(i):
    """Waves hello at you, smiling (also when ducklings paddle by)."""
    g = base()
    eyes(g, "closed")
    put(g, [(6, 3), (6, 12)], "c")
    col = [12, 13, 12, 11][i]
    stamp(g, 1, col - 1, ["opo", "opp", ".bbo", ".bbo"])
    return water(g, i // 2)


def frame_twirl(i):
    """Everyday: a slow twirl in the water, rings spreading."""
    g = base()
    if i == 0:
        eyes(g, "closed")
    elif i == 1:  # turning: face to his left
        put(g, [(4, 3), (4, 4), (4, 8), (4, 9)], "e")
    elif i == 2:
        remove_shell(g)
        back_view(g)
    else:  # coming round on the other side
        put(g, [(4, 6), (4, 7), (4, 11), (4, 12)], "e")
    g = water(g, i)
    put(g, [[(12, 1), (12, 14)], [(12, 0), (13, 2), (12, 15)], [(13, 0), (13, 15)], [(12, 2), (12, 13)]][i], "W")
    return g


def frame_leafbrella(i):
    """Rain: holds a big leaf over his head like an umbrella."""
    g = base()
    eyes(g, "lazy")
    g = shift(g, 1)
    stamp(g, 0, 1, ["...kkkkkkkk...", ".kkkkkKKkkkkk.", "kk..........kk"])
    put(g, [(r, 14) for r in range(2, 8)], "K")
    put(g, [(8, 13), (8, 14)], "p")
    drops = [[(3, 0), (5, 15)], [(4, 0), (0, 0)], [(6, 0), (1, 15)], [(1, 0), (3, 15)]][i]
    put(g, drops, "w")
    return water(g, i)


def frame_snowball(i):
    """Snow: pats a little snowball together on his belly."""
    g = base()
    remove_shell(g)
    eyes(g, "closed" if i % 2 else "lazy")
    size = [0, 1, 1, 2][i]
    ball = [["XX"], [".XX.", "XzXX"], [".XX.", "XzXX"], [".XXX.", "XXzXX", ".XXX."]][i]
    stamp(g, 9 - (size == 2), 6 if size else 7, ball)
    put(g, [(9, 5), (9, 10)] if i % 2 == 0 else [(10, 5), (10, 10)], "p")
    flakes = [[(0, 2), (3, 14)], [(1, 2), (4, 14)], [(2, 1), (0, 13)], [(3, 1), (1, 13)]][i]
    put(g, flakes, "X")
    return water(g, i // 2)


def frame_fireflies(i):
    """Summer nights: fireflies blink around him; one lands on his nose."""
    g = base()
    eyes(g, "up" if i < 3 else "closed")
    glow = [[(1, 2), (0, 13)], [(2, 1), (1, 13), (0, 7)], [(0, 3), (2, 14), (1, 8)], [(1, 1), (0, 14)]][i]
    put(g, glow, "y")
    put(g, [[(0, 3)], [(3, 0)], [(2, 2)], [(2, 15)]][i], "Y")
    if i == 3:
        put(g, [(4, 7)], "y")  # on his nose
        put(g, [(6, 3), (6, 12)], "c")
    return water(g, i // 2)


def frame_butterfly(i):
    """Spring and summer days: a butterfly lands on his nose; he goes cross-eyed."""
    g = base()
    path = [(0, 13), (2, 11), (1, 9), (4, 7)]
    r, c = path[i]
    wings = ["f.f", ".K."] if i % 2 == 0 else [".f.", "fKf"]
    stamp(g, r, c - 1, wings)
    if i == 3:
        put(g, [(3, 6), (4, 6), (3, 9), (4, 9)], "e")  # looking at his nose
    else:
        eyes(g, "up")
    return water(g, i // 2)


def frame_cloudwatch(i):
    """Cloudy days: watches a little cloud drift over, pointing at it."""
    g = base()
    eyes(g, "up")
    if i >= 2:
        mouth(g, 1)
    g = shift(g, 2)
    stamp(g, 0, [10, 8, 6, 4][i] - 1, [".XXX.", "XXWXX"])
    stamp(g, 3, 13, ["p", "b"])
    return water(g, i // 2)


def frame_giggle(i):
    """Rubbed: wriggles and giggles, cheeks pink."""
    g = base()
    eyes(g, "closed")
    put(g, [(6, 3), (6, 4), (6, 11), (6, 12)], "c")
    mouth(g, 1 if i % 2 else 0)
    if i % 2 == 0:
        put(g, [(7, 7), (7, 8)], "c")
    g = nudge(g, [0, 1, 0, -1][i])
    put(g, [[(1, 1)], [(0, 14), (2, 15)], [(0, 1), (2, 0)], [(1, 14)]][i], "m")
    return water(g, i // 2)


def frame_purr(i):
    """Rubbed: eyes shut, content, little hearts floating up."""
    g = base()
    eyes(g, "closed")
    put(g, [(6, 3), (6, 12)], "c")
    heart = ["f.f", ".f."]
    stamp(g, [3, 2, 1, 0][i], 13, heart)
    stamp(g, [1, 0, 3, 2][i], 0, heart)
    return water(shift(g, [0, 0, 1, 1][i]), i // 2)


def frame_splashback(i):
    """A splash beside him: he splashes back, paws flicking water to the left."""
    g = base()
    eyes(g, "closed" if i else "open")
    mouth(g, 1)
    put(g, [(9, 2), (9, 3)] if i == 0 else [(8, 1), (8, 2), (9, 2)], "p")
    spray = [[(12, 1)],
             [(7, 0), (9, 0), (10, 1), (11, 0)],
             [(4, 1), (5, 0), (7, 0), (8, 0), (6, 2)],
             [(2, 0), (3, 1), (5, 0), (9, 0)]][i]
    put(g, spray, "W")
    put(g, [[], [(8, 0)], [(6, 1), (3, 0)], [(4, 0), (1, 1)]][i], "u")
    return water(g, i)


# ---------------------------------------------------------------- winter tides (v2.6)
# Five more everyday things he does while out.

def frame_balance(i):
    """Everyday: balances his shell on his nose, paws out, wobbling."""
    g = base()
    remove_shell(g)
    put(g, [(3, 6), (3, 9)], "e")  # eyes crossed on the shell
    g = shift(g, 2)
    col = [7, 8, 7, 6][i]
    stamp(g, 0, col - 1, [".SS.", "SsSS", ".SS."])
    left, right = ([(9, 1), (9, 2)], [(10, 13), (10, 14)]) if col >= 7 else ([(10, 1), (10, 2)], [(9, 13), (9, 14)])
    put(g, left + right, "p")
    if i == 3:
        put(g, [(1, 3)], "m")  # whoa
    return water(nudge(g, [0, 1, 0, -1][i]), i // 2)


def frame_sneeze(i):
    """Everyday: a nose twitch, a big 'ah', a tiny 'choo' and a sniff."""
    g = base()
    step = [0, 0, 1, 2, 3, 3, 0, 0][i]
    if step == 0:
        eyes(g, "lazy")
        if i == 1:
            put(g, [(5, 9)], "c")  # the nose twitches
    elif step == 1:  # ah...
        eyes(g, "up")
        mouth(g, 1)
        g = shift(g, 0)
    elif step == 2:  # choo!
        eyes(g, "closed")
        put(g, [(7, 7), (7, 8)], "e")
        g = nudge(g, 1)
        put(g, [(4, 15), (6, 15), (5, 14), (3, 13)], "W")
        put(g, [(2, 15)], "u")
    else:  # a sniff, a little embarrassed
        eyes(g, "closed")
        put(g, [(6, 3), (6, 4), (6, 11), (6, 12)], "c")
    return water(shift(g, 1 if step == 2 else 0), i // 2)


def frame_roll(i):
    """Everyday: rolls over in the water, a splash as he comes round."""
    if i == 2:  # all the way round: only his tail and bubbles show
        g = water(blank(), i)
        put(g, [(11, 6), (11, 7), (12, 8)], "b")
        put(g, [(10, 6), (12, 7)], "o")
        put(g, [(10, 10), (9, 11)], "u")
        return g
    g = base()
    if i == 0:
        eyes(g, "closed")
        g = shift(g, 1)
    elif i == 1:
        remove_shell(g)
        back_view(g)
        g = shift(g, 4)
    else:
        eyes(g, "closed")
        mouth(g, 1)
        put(g, [(6, 3), (6, 12)], "c")
        g = shift(g, 0 if i == 3 else 1)
    g = water(g, i)
    if i == 3:
        splash(g, wide=True)
        put(g, [(8, 0), (7, 15)], "W")
    return g


def frame_pebbles(i):
    """Everyday: stacks little pebbles on his belly, until they tumble."""
    g = base()
    remove_shell(g)
    eyes(g, "open" if i < 3 else "closed")
    stones = [["RRRR"], [".rr.", "RRRR"], ["..r.", ".rr.", "RRRR"], []][i]
    if stones:
        stamp(g, 12 - len(stones), 6, stones)
        put(g, [(11, 5), (11, 10)], "p")
    else:  # tumbled: pebbles in the water, a little laugh
        put(g, [(12, 2), (12, 13), (11, 4)], "r")
        put(g, [(6, 3), (6, 12)], "c")
        mouth(g, 1)
        put(g, [(10, 1), (9, 14)], "W")
    if i == 2:
        put(g, [(7, 12), (6, 13)], "m")  # ta-da
    return water(g, i // 2)


def frame_urchin(i):
    """Everyday: cracks open a sea urchin on his belly and nibbles it."""
    g = base()
    remove_shell(g)
    if i == 0:
        eyes(g, "open")
        stamp(g, 8, 5, ["9.9.9.", ".9889.", "988889", ".9889.", "9.9.9."][:4])
    elif i == 1:
        eyes(g, "open")
        stamp(g, 9, 5, [".9889.", "988889", ".9889."])
        put(g, [(8, 5), (8, 10)], "p")
        put(g, [(7, 4), (7, 11)], "m")  # tok!
    else:
        eyes(g, "closed")
        stamp(g, 9, 5, [".9..9.", "9YYYY9", ".9889."])
        put(g, [(7, 7), (7, 8)] if i == 2 else [(7, 7)], "e")
        put(g, [(6, 3), (6, 12)], "c")
        if i == 3:
            put(g, [(1, 13), (2, 14)], "f")  # yum
    return water(g, i // 2)


# ---------------------------------------------------------------- moves while listening (v2.2)
# While music plays Pibbo now and then sets the plain bob aside for a move:
# general ones for any music, and each radio theme's own (theme.json "moves").
# Headphones stay on (he's listening). Props are drawn with a `dy` so the
# in-betweens can bring them up out of the water.

def listener(eye="closed"):
    g = base()
    headphones(g)
    remove_shell(g)
    eyes(g, eye)
    return g


def nudge(g, dx):
    """Shifts the otter (rows 0-12) sideways by dx columns; the water stays."""
    if dx == 0:
        return g
    for r in range(13):
        row = g[r]
        g[r] = (["."] * dx + row[:-dx]) if dx > 0 else (row[-dx:] + ["."] * -dx)
    return g


def move_sway(i, dy=0):
    """General: swaying side to side to the music, a note drifting up."""
    g = nudge(listener(), [0, 1, 0, -1][i])
    put(g, [[(2, 14), (1, 14)], [(1, 15), (0, 15)], [(2, 1), (1, 1)], [(1, 0), (0, 0)]][i], "m")
    return water(g, i // 2)


def move_sing(i, dy=0):
    """General: singing along, mouth open, notes rising from it."""
    g = listener()
    put(g, [(7, 7), (7, 8)] if i % 2 == 0 else [(7, 7), (7, 8), (8, 7), (8, 8)], "e")
    put(g, [[(6, 12)], [(5, 13), (4, 13)], [(3, 13), (2, 14)], [(1, 14), (0, 14)]][i], "m")
    return water(g, i // 2)


def move_drum(i, dy=0):
    """General: drumming on a little bongo on his belly, paws taking turns."""
    g = listener()
    stamp(g, 10, 5, ["XXXXXX", "LLLLLL", ".LLLL."])
    left_up = i % 2 == 0
    put(g, [(8, 5)] if left_up else [(9, 6)], "p")
    put(g, [(9, 9)] if left_up else [(8, 10)], "p")
    put(g, [(8, 7)] if not left_up else [(8, 8)], "W")  # the tap
    return water(shift(g, [0, 0, 1, 0][i]), i // 2)


def move_paddle(i, dy=0):
    """Pibbo's Raft Days: paddling along with a little oar, splashes left and right."""
    g = listener("lazy")
    oar = [[(6, 13), (7, 12), (8, 11), (9, 10), (10, 9), (11, 8), (12, 7), (12, 6)],
           [(6, 2), (7, 3), (8, 4), (9, 5), (10, 6), (11, 7), (12, 8), (12, 9)]][(i // 2) % 2]
    put(g, [(r + dy, c) for r, c in oar], "U")
    put(g, [(9, 5), (9, 10)], "p")
    g = water(g, i // 2)
    if dy == 0:
        put(g, [(12, 1), (11, 0)] if (i // 2) % 2 == 0 else [(12, 14), (11, 15)], "W")
    return g


def move_fishing(i, dy=0):
    """Pibbo's Raft Days: a little fishing line off to the side, the float bobbing."""
    g = listener("lazy")
    put(g, [(r + dy, c) for r, c in [(9, 11), (8, 12), (7, 13), (6, 14), (5, 15)]], "U")  # rod
    put(g, [(9, 10)], "p")
    g = water(g, i // 2)
    if dy == 0:
        put(g, [(6, 15), (7, 15), (8, 15), (9, 15), (10, 15), (11, 15)], "X")  # line
        put(g, [(12 + (1 if i == 2 else 0), 15)], "M")  # the float dips now and then
    return g


def move_tea(i, dy=0):
    """Solo Float: a cup of tea, steam curling; a sip on the third beat."""
    g = listener("lazy")
    top = (6 if i == 2 else 8) + dy
    stamp(g, top, 5, ["oggo.", "oXXoo", "oXXoo", ".oo.."])
    put(g, [(top + 1, 4), (top + 1, 10)], "p")
    if dy == 0 and i != 2:
        put(g, [[(7, 6), (6, 7)], [(7, 7), (6, 6)], [], [(7, 6), (5, 7)]][i], "W")
    return water(g, 0)


def move_read(i, dy=0):
    """Solo Float: reading a little book, eyes down; a page turns."""
    g = listener("closed")
    put(g, [(3, 5), (3, 10), (4, 4), (4, 11)], "b")
    put(g, [(4, 5), (4, 10)], "e")  # looking down at the page
    stamp(g, 9 + dy, 4, ["gXXXXXXg", "gXzXXzXg", "GGGGGGGG"] if i != 3 else ["gXXXX.Xg", "gXzX.XXg", "GGGGGGGG"])
    put(g, [(10 + dy, 3), (10 + dy, 12)], "p")
    return water(g, 0)


def move_levelup(i, dy=0):
    """Pixel Tide: the handheld held up high after a good level, stars popping."""
    g = listener("closed")
    stamp(g, 1 - (i % 2), 5, ["oooooo", "okkkko", "oooooo"])
    put(g, [(4 - (i % 2), 4), (4 - (i % 2), 11)], "p")
    put(g, [[(2, 2), (6, 14)], [(1, 13), (5, 1)], [(3, 14), (7, 2)], [(0, 2), (4, 13)]][i], "m")
    put(g, [[(3, 1)], [(2, 14)], [(1, 1)], [(5, 14)]][i], "X")
    return water(g, i // 2)


def move_conduct(i, dy=0):
    """Paws on Keys: conducting with a twig, notes following it."""
    g = listener("closed")
    tip = [(4, 14), (6, 15), (8, 14), (6, 13)][i]
    put(g, [(9, 11), (8, 12), (7, 13)] if i in (0, 3) else [(9, 11), (9, 12), (8, 13)], "U")
    put(g, [tip], "U")
    put(g, [(9, 11)], "p")
    put(g, [[(2, 13)], [(3, 15)], [(5, 15)], [(1, 12)]][i], "m")
    return water(g, i // 2)


UKULELE = [".......oo", "......oDo", ".....oDo.", ".oLLoDo..", "oLLLLo...", "oLeLLo...", ".oLLo...."]


def move_strum(i, dy=0):
    """Driftwood Strings: a little ukulele across his belly, strumming."""
    g = listener("closed")
    stamp(g, 6 + dy, 3, UKULELE)
    put(g, [(10 + dy, 7) if i % 2 == 0 else (11 + dy, 7)], "p")  # the strumming paw
    if dy == 0:
        put(g, [[(3, 14)], [(2, 15), (1, 15)], [(4, 13)], [(1, 14)]][i], "m")
    return water(g, i // 2)


def move_whistle(i, dy=0):
    """Driftwood Strings: whistling a tune, lips pursed, notes floating off."""
    g = listener("closed")
    put(g, [(7, 8)], "e")
    put(g, [(7, 9)] if i % 2 else [(6, 9)], "c")
    put(g, [[(6, 11)], [(5, 12), (4, 12)], [(3, 13)], [(2, 14), (1, 14)]][i], "m")
    return water(shift(g, [0, 1, 0, 0][i]), i // 2)


# ---- more moves (v2.2): four more general ones and four more per theme

def held(g, top, left, rows, dy):
    """Draws a held prop `dy` rows lower (in-betweens raise it out of the water)."""
    stamp(g, top + dy, left, rows)


# general
def move_clap(i, dy=0):
    """Clapping along: paws meet in front of him, a little sparkle on the beat."""
    g = listener()
    put(g, [(7, 5), (7, 10)] if i % 2 == 0 else [(7, 7), (7, 8)], "p")  # in front of his cream chin
    if i % 2:
        put(g, [(6, 3), (5, 12), (8, 13)], "m")
    return water(g, i // 2)


def move_shimmy(i, dy=0):
    """A little shimmy: shoulders up and down, ears wiggling."""
    g = listener("closed")
    up = i % 2 == 0
    put(g, [(3, 1), (3, 14)] if up else [(4, 1), (4, 14)], "d")
    put(g, [(9, 2), (9, 13)] if up else [(10, 2), (10, 13)], "p")
    put(g, [[(1, 15), (2, 15)], [], [(1, 0), (2, 0)], []][i], "m")
    return water(nudge(g, [0, 1, 0, -1][i]), i // 2)


def move_hum(i, dy=0):
    """Humming with eyes closed, soft waves of sound drifting off."""
    g = listener()
    put(g, [(7, 7), (7, 8)], "d")
    waves = [[(5, 13)], [(5, 13), (4, 14)], [(4, 14), (3, 15)], [(3, 15)]][i]
    put(g, waves, "z")
    put(g, [[(2, 1)], [(1, 1), (2, 1)], [(1, 0)], [(0, 0), (1, 0)]][i], "m")
    return water(g, i // 2)


def move_bubbles(i, dy=0):
    """Blowing bubbles to the beat, one floating up each time."""
    g = listener()
    put(g, [(7, 8)], "e")
    trail = [[(6, 10)], [(5, 11), (6, 10)], [(3, 12), (5, 11)], [(1, 12), (3, 12)]][i]
    put(g, trail, "u")
    return water(g, i // 2)


# Pibbo's Raft Days
def move_spyglass(i, dy=0):
    """Looking out over the water through a little spyglass."""
    g = listener("closed")
    held(g, 4, 9, ["oUUUUq"], dy if dy else (1 if i == 2 else 0))
    put(g, [(5 + dy, 9)], "p")
    put(g, [(4, 4)], "e")
    return water(g, 0)


def move_map(i, dy=0):
    """Studying a treasure map, a little red X on it."""
    g = listener("lazy")
    held(g, 8, 4, ["XXXXXXXX", "XzXXXMXX", "XXzzXXXX"], dy)
    put(g, [(9 + dy, 3), (9 + dy, 12)], "p")
    put(g, [(4, 4), (4, 11)], "b")
    put(g, [(4, 5), (4, 10)], "e")
    return water(g, 0)


def move_wave(i, dy=0):
    """Waving to a passing boat."""
    g = listener("closed")
    col = [12, 13, 12, 11][i]  # a raised arm, waving to and fro
    stamp(g, 1, col - 1, ["opo", "opp", ".bbo", ".bbo"])
    return water(g, i // 2)


def move_kite(i, dy=0):
    """Flying a little kite on a string."""
    g = listener("closed")
    put(g, [(9, 11)], "p")
    put(g, [(8, 12), (6, 13), (4, 14)], "X")  # the string
    kite = [(0, 13), (1, 12), (1, 14), (2, 13)] if i % 2 == 0 else [(0, 14), (1, 13), (1, 15), (2, 14)]
    put(g, kite, "M")
    put(g, [(3, 13 + i % 2)], "m")  # its tail
    return water(g, i // 2)


# Solo Float
def move_knit(i, dy=0):
    """Knitting something cosy, needles clicking, a ball of yarn."""
    g = listener("lazy")
    held(g, 9, 5, ["fFffF", "FffFf"], dy)
    put(g, [(8 + dy, 6 + i % 2), (8 + dy, 9 - i % 2)], "U")
    put(g, [(9 + dy, 4), (9 + dy, 11)], "p")
    return water(g, 0)


def move_write(i, dy=0):
    """Writing in a journal, pencil moving along the line."""
    g = listener("lazy")
    held(g, 9, 4, ["XXXXXXXX", "XzzzXzzX"], dy)
    put(g, [(8 + dy, 5 + i)], "U")
    put(g, [(9 + dy, 5 + i)], "p")
    put(g, [(4, 4), (4, 11)], "b")
    put(g, [(4, 5), (4, 10)], "e")
    return water(g, 0)


def move_doze(i, dy=0):
    """Dozing off to a slow song, headphones still on, a tiny z."""
    g = listener("closed")
    g = shift(g, [0, 1, 1, 0][i])
    put(g, [[(2, 14)], [(1, 15)], [(0, 14)], []][i], "z")
    return water(g, 0)


def move_cookie(i, dy=0):
    """Nibbling a cookie, crumbs falling."""
    g = listener("lazy")
    held(g, 7, 9, ["LL", "LD"] if i != 2 else ["L.", "LD"], dy)
    put(g, [(8 + dy, 8)], "p")
    put(g, [[(10, 9)], [(11, 10)], [(10, 10), (12, 9)], [(11, 9)]][i], "L")
    return water(g, 0)


# Pixel Tide
def move_joystick(i, dy=0):
    """Playing with a little arcade stick, the ball top wobbling."""
    g = listener("lazy")
    held(g, 10, 5, ["qqqqqq", "qMqqgq"], dy)
    put(g, [(8 + dy, 7 + (i % 2)), (9 + dy, 7)], "q")
    put(g, [(8 + dy, 7 + (i % 2))], "M")
    put(g, [(9 + dy, 6), (9 + dy, 10)], "p")
    return water(g, 0)


def move_coin(i, dy=0):
    """Coins popping up out of his paws, one per beat: ding!"""
    g = listener("closed")
    put(g, [(9, 6), (9, 9)], "p")
    coin = [(7, 7)], [(5, 7), (5, 8)], [(3, 8)], [(1, 8)]
    put(g, coin[i], "m")
    put(g, [(6, 6)] if i == 1 else [], "X")
    return water(g, i // 2)


def move_pixelheart(i, dy=0):
    """Pixel hearts floating up: he likes this level."""
    g = listener("closed")
    heart = ["M.M", "MMM", ".M."]
    stamp(g, [5, 3, 1, 0][i], 12, heart)
    if i >= 2:
        stamp(g, [0, 0, 3, 1][i], 1, heart)
    return water(g, i // 2)


def move_robot(i, dy=0):
    """A stiff little 8-bit robot dance, arms out at right angles."""
    g = listener("open")
    if i % 2 == 0:
        put(g, [(8, 1), (8, 0), (7, 0)], "p")
        put(g, [(10, 14), (10, 15)], "p")
    else:
        put(g, [(10, 0), (10, 1)], "p")
        put(g, [(8, 14), (8, 15), (7, 15)], "p")
    return water(g, i // 2)


# Paws on Keys
def move_xylophone(i, dy=0):
    """A toy xylophone with rainbow bars, a little mallet hopping across."""
    g = listener("closed")
    held(g, 9, 3, ["MLmkhF..", "MLmkhF.."], dy)
    put(g, [(8 + dy, 3 + 2 * i), (7 + dy, 4 + 2 * i)], "U")
    if dy == 0:
        put(g, [(4, 14 - i % 2)], "m")
    return water(g, 0)


def move_metronome(i, dy=0):
    """Watching a little metronome tick to and fro."""
    g = listener("lazy")
    held(g, 8, 6, ["..UU..", ".UUUU.", "UUqqUU"], dy)
    arm = [(6, 6), (7, 7)] if i % 2 == 0 else [(6, 11), (7, 10)]
    put(g, [(r + dy, c) for r, c in arm], "q")
    put(g, [(4, 4 + 2 * (i % 2)), (4, 9 + 2 * (i % 2))], "e")
    return water(g, 0)


def move_sheet(i, dy=0):
    """Reading sheet music, a note lifting off the page."""
    g = listener("lazy")
    held(g, 9, 4, ["XXXXXXXX", "XzqXXqzX", "XXXzXXXX"], dy)
    put(g, [(10 + dy, 3), (10 + dy, 12)], "p")
    put(g, [(4, 4), (4, 11)], "b")
    put(g, [(4, 5), (4, 10)], "e")
    if dy == 0:
        put(g, [[(7, 12)], [(6, 13)], [(4, 13)], [(2, 14)]][i], "m")
    return water(g, 0)


def move_bow(i, dy=0):
    """A little bow after a piece, then up again with a flower in his paw."""
    g = listener("closed")
    g = shift(g, [0, 2, 2, 0][i])
    put(g, [(8 + [0, 2, 2, 0][i], 12)], "p")
    put(g, [(7 + [0, 2, 2, 0][i], 12)], "f")
    return water(g, 0)


# Driftwood Strings
def move_marshmallow(i, dy=0):
    """Toasting a marshmallow on a stick over an imaginary campfire."""
    g = listener("lazy")
    put(g, [(r + dy, c) for r, c in [(9, 10), (8, 11), (7, 12), (6, 13)]], "U")
    held(g, 4, 13, ["XX", "XX"] if i < 2 else ["LX", "XL"], dy)
    put(g, [(9 + dy, 10)], "p")
    if dy == 0:
        put(g, [[(3, 14)], [(2, 13)], [(2, 15)], [(1, 14)]][i], "W")
    return water(g, 0)


def move_harmonica(i, dy=0):
    """Playing a harmonica, sliding it side to side."""
    g = listener("closed")
    held(g, 7, 5 + (i % 2), ["MXMXM"], dy)
    put(g, [(7 + dy, 4 + (i % 2)), (7 + dy, 10 + (i % 2))], "p")
    if dy == 0:
        put(g, [[(5, 13)], [(4, 14)], [(5, 1)], [(4, 2)]][i], "m")
    return water(g, 0)


def move_maracas(i, dy=0):
    """Shaking two little maracas."""
    g = listener("closed")
    up = i % 2 == 0
    for c, high in ((1, up), (13, not up)):
        top = 6 if high else 8
        stamp(g, top + dy, c, ["LL", "Lm", ".U"])
    if dy == 0:
        put(g, [(5, 0), (5, 3)] if up else [(7, 12), (7, 15)], "m")
    return water(g, 0)


def move_tailtap(i, dy=0):
    """Keeping time with his tail: a little tap on the water each beat."""
    g = listener("closed")
    g = water(g, i // 2)
    if i % 2 == 0:
        put(g, [(12, 14), (12, 15)], "d")
    else:
        put(g, [(13, 14), (12, 15)], "d")
        put(g, [(11, 15), (12, 13)], "W")
    return g



# ---- Velvet Whiskers (sassy sax) and Midnight Marina (city pop jazz), v2.4

def move_sax(i, dy=0):
    """Velvet Whiskers: a golden saxophone, leaning into it, notes curling out of the bell."""
    g = listener("closed")
    stamp(g, 6 + dy, 7, ["qmm....", "..mY...", "..mY..m", "..mm.mY", "..Ymmmm", "...YYY."])
    put(g, [(8 + dy, 9) if i % 2 else (9 + dy, 9), (10 + dy, 8)], "p")
    if dy == 0:
        put(g, [[(6, 14)], [(5, 14), (4, 14)], [(3, 15), (2, 15)], [(1, 14), (0, 14)]][i], "f")
        g = nudge(g, [0, 0, -1, 0][i])
    return water(g, i // 2)


def move_wink(i, dy=0):
    """Velvet Whiskers: a slow wink, a heart floating off."""
    g = listener("open")
    if i >= 2:
        put(g, [(3, 10), (4, 10)], "b")
        put(g, [(4, 9), (3, 10), (4, 11)], "e")
        stamp(g, 4 - i, 12, ["f.f", "fff", ".f."]) if i == 2 else stamp(g, 0, 13, ["f.f", "fff", ".f."])
    return water(g, i // 2)


def move_rose(i, dy=0):
    """Velvet Whiskers: a rose between his teeth, a petal falling."""
    g = listener("closed")
    put(g, [(7, c) for c in range(4, 12)], "K")
    put(g, [(8, 6)], "k")
    stamp(g, 5, 11, [".MM.", "MQMM", "MMQM", ".MM."])
    put(g, [[(9, 13)], [(10, 14)], [(11, 13)], []][i], "M")
    return water(nudge(g, [0, 1, 0, -1][i]), i // 2)


def move_fedora(i, dy=0):
    """Velvet Whiskers: tips his fedora."""
    g = shift(listener("lazy"), 2)
    tip = 1 if i in (1, 2) else 0
    for r in range(3):
        g[r] = ["."] * SIZE
    stamp(g, 0, 2 + tip, ["............", "...vv.vvv...", "..vMMMMMMv..", "vvvvvvvvvvvv"])
    put(g, [(3, 13 + tip), (4, 13 + tip)] if tip else [(12, 11)], "p")
    return water(g, i // 2)


def move_fizz(i, dy=0):
    """Velvet Whiskers: a tall pink fizz with a straw."""
    g = listener("lazy")
    top = (6 if i == 2 else 8) + dy
    stamp(g, top, 9, ["..k", "uku", "fFf", "ffF", ".u."])
    put(g, [(top + 2, 8), (top + 3, 12)], "p")
    if dy == 0:
        put(g, [[(6, 13)], [(4, 13)], [], [(5, 14)]][i], "u")
    return water(g, 0)


def move_smolder(i, dy=0):
    """Velvet Whiskers: lowers his sunglasses for a look."""
    g = listener("lazy")
    r = 3 if i < 2 else 5
    if i >= 2:  # eyes over the rims
        put(g, [(4, 4), (4, 5), (4, 10), (4, 11)], "b")
        put(g, [(3, 5), (3, 10)], "e")
    put(g, [(r, c) for c in range(3, 13)] if i < 2 else [(r, c) for c in (3, 4, 5, 6, 9, 10, 11, 12)] + [(r, 7), (r, 8)], "q")
    put(g, [(r + 1, c) for c in (4, 5, 6, 9, 10, 11)], "q")
    put(g, [(r, 4), (r, 10)], "z")  # a glint on each lens
    if i == 3:
        put(g, [(2, 13), (1, 14), (2, 15), (3, 14), (2, 14)], "m")
    return water(g, 0)


def move_bass(i, dy=0):
    """Midnight Marina: a teal electric bass, slapping along."""
    g = listener("closed")
    stamp(g, 5 + dy, 3, [".........", ".........", ".........", "......UUU", ".ggUUUo..", "gggGgg...", "ggGggg...", ".gg.gg..."])
    put(g, [(9 + dy, 6) if i % 2 == 0 else (10 + dy, 6), (9 + dy, 10)], "p")
    if dy == 0:
        put(g, [[(3, 14)], [(2, 15), (1, 15)], [(4, 1)], [(2, 1), (1, 1)]][i], "u")
    return water(shift(g, [0, 1, 0, 1][i] if dy == 0 else 0), i // 2)


def move_cruise(i, dy=0):
    """Midnight Marina: cruising the coast, wheel in his paws, wind going by."""
    g = listener("lazy")
    stamp(g, 8 + dy, 4, ["..rrrr..", ".r.RR.r.", "r.RRRR.r", ".r.RR.r."])
    put(g, [(10 + dy, 4 if i % 2 else 5), (9 + dy, 11 if i % 2 else 10)], "p")
    if dy == 0:
        put(g, [[(2, 14), (2, 15), (8, 0)], [(6, 14), (6, 15), (1, 0)], [(8, 15), (2, 0)], [(1, 14), (1, 15), (7, 0)]][i], "W")
        g = nudge(g, [0, 1, 0, -1][i])
    return water(g, i // 2)


def move_neonshades(i, dy=0):
    """Midnight Marina: shades on, neon signs sliding by in the lenses."""
    g = listener("closed")
    put(g, [(3, c) for c in range(3, 13)] + [(4, c) for c in (4, 5, 6, 9, 10, 11)], "q")
    put(g, [(3, 4 + i % 3), (4, 9 + i % 3)], "f")
    put(g, [(4, 4 + (i + 1) % 3), (3, 9 + (i + 1) % 3)], "u")
    return water(nudge(g, [0, 1, 0, -1][i]), i // 2)


def move_cassette(i, dy=0):
    """Midnight Marina: a pink cassette player, reels turning."""
    g = listener("lazy")
    stamp(g, 9 + dy, 5, ["ffffff", "fyqqyf" if i % 2 else "fqyyqf", "FFFFFF"])
    put(g, [(10 + dy, 4), (10 + dy, 11)], "p")
    if dy == 0:
        put(g, [[(3, 14)], [(2, 14), (1, 14)], [(3, 1)], [(2, 1), (1, 1)]][i], "m")
    return water(g, 0)


def move_soda(i, dy=0):
    """Midnight Marina: a cold can from the vending machine."""
    g = listener("lazy")
    top = (6 if i == 2 else 8) + dy
    stamp(g, top, 9, ["rrr", "ggg", "gyg", "ggg"])
    put(g, [(top + 1, 8), (top + 2, 12)], "p")
    if dy == 0 and i != 2:
        put(g, [(top - 1 - i % 2, 10)], "W")
    return water(g, 0)


def move_snap(i, dy=0):
    """Midnight Marina: snapping along, left then right, a spark each time."""
    g = listener("closed")
    arm = ["olo.", "oll.", ".bbo", ".bbo"]  # a pale paw, so it shows
    if i < 2:
        stamp(g, 3, 11, arm)
        put(g, [(1, 13), (2, 15)] if i else [], "m")
    else:
        stamp(g, 3, 1, [r[::-1] for r in arm])
        put(g, [(1, 2), (2, 0)] if i == 3 else [], "m")
    return water(g, i // 2)


MORE_MOVES = {
    "sax": (move_sax, 4, 4), "wink": (move_wink, 4, 2), "rose": (move_rose, 4, 3),
    "fedora": (move_fedora, 4, 2), "fizz": (move_fizz, 4, 2), "smolder": (move_smolder, 4, 2),
    "bass": (move_bass, 4, 6), "cruise": (move_cruise, 4, 4), "neonshades": (move_neonshades, 4, 4),
    "cassette": (move_cassette, 4, 4), "soda": (move_soda, 4, 2), "snap": (move_snap, 4, 4),
    "clap": (move_clap, 4, 6), "shimmy": (move_shimmy, 4, 5), "hum": (move_hum, 4, 3), "bubbles": (move_bubbles, 4, 3),
    "spyglass": (move_spyglass, 4, 2), "map": (move_map, 4, 2), "wave": (move_wave, 4, 5), "kite": (move_kite, 4, 3),
    "knit": (move_knit, 4, 4), "write": (move_write, 4, 3), "doze": (move_doze, 4, 1), "cookie": (move_cookie, 4, 3),
    "joystick": (move_joystick, 4, 6), "coin": (move_coin, 4, 5), "pixelheart": (move_pixelheart, 4, 3), "robot": (move_robot, 4, 4),
    "xylophone": (move_xylophone, 4, 5), "metronome": (move_metronome, 4, 2), "sheet": (move_sheet, 4, 2), "bow": (move_bow, 4, 2),
    "marshmallow": (move_marshmallow, 4, 2), "harmonica": (move_harmonica, 4, 4), "maracas": (move_maracas, 4, 6), "tailtap": (move_tailtap, 4, 4),
}
# moves holding something get an in-between that brings it up out of the water
HELD_MOVES = ["map", "knit", "write", "cookie", "joystick", "xylophone", "metronome", "sheet", "marshmallow", "harmonica", "maracas",
              "sax", "fizz", "bass", "cruise", "cassette", "soda"]


def move_rises(fn, dys):
    """In-between: the move's prop comes up out of the water (or goes back)."""
    def frame(i):
        return fn(0, dys[i])
    return frame


# ---------------------------------------------------------------- transitions
# In-between frames played once when Pibbo switches clips, so he glides
# between poses instead of jumping. Clips share transitions through their pose
# (how high he sits in the water); a few prop changes get their own. Keys are
# "from>to", each side a clip name or "@pose" (the app picks the most specific).

POSES = {"hidden": "low", "peek": "peek", "huddle": "peek", "submerged": "under", "backfloat": "back"}
NO_POSE = {"ripple"}  # an effect layer, never switched to
TRANSITION_FPS = 10


def splash(grid, wide=False):
    """Drops thrown up where he breaks the surface."""
    put(grid, [(12, 3), (11, 2), (12, 12), (11, 13)], "W")
    if wide:
        put(grid, [(10, 1), (10, 14)], "W")


def bubble_trail(grid, i):
    put(grid, [[(12, 7)], [(11, 8), (12, 6)]][i % 2], "u")


def slide(shifts, eye_style, splash_at=(), bubbles=False):
    """Rise or sink through the water line, one shift per frame."""
    def fn(i):
        g = base()
        eyes(g, eye_style)
        g = water(shift(g, shifts[i]), i)
        if i in splash_at:
            splash(g)
        if bubbles:
            bubble_trail(g, i)
        return g
    return fn


def roll_over(i):
    """Chill -> back-float: tucks in with a splash, then lands on his back."""
    if i == 0:
        g = base()
        eyes(g, "closed")
        g = water(shift(g, 2), 0)
        splash(g)
        return g
    g = blank()
    stamp(g, 9, 0, BACK_BODY)
    g = water(g, 1)
    splash(g, wide=True)
    return g


def roll_back(i):
    return roll_over(1 - i)


def headphones_on(i):
    return frame_unplug([2, 1][i])  # held above his head, then lowered on


def doze(i):
    """Eyes droop and the kelp wraps around him before he falls asleep."""
    g = base()
    eyes(g, "lazy" if i == 0 else "closed")
    remove_shell(g)
    wrap = [(9, 2), (9, 3), (10, 4), (10, 5), (10, 6)] if i == 0 else \
           [(9, 2), (9, 3), (10, 4), (10, 5), (10, 6), (11, 7), (11, 8), (11, 9)]
    put(g, wrap, "k")
    return water(g, i)


def wake(i):
    """Blinks awake while the kelp slips away."""
    g = base()
    eyes(g, "closed" if i == 0 else "lazy")
    remove_shell(g)
    put(g, [(10, 4), (10, 5), (11, 6), (11, 7), (12, 8)] if i == 0 else [(12, 3), (12, 4), (12, 5)], "k")
    return water(g, i)


def glasses(row):
    def fn(i):
        g = base()
        eyes(g, "lazy")
        r = row(i)
        put(g, [(r, c) for c in (3, 4, 5, 6, 7, 8, 9, 10, 11, 12)] + [(r + 1, c) for c in (4, 5, 10, 11)], "q")
        return water(g, 0)
    return fn


def mug(rows):
    """The cocoa mug comes up out of the water (or goes back down)."""
    def fn(i):
        g = base()
        eyes(g, "lazy")
        remove_shell(g)
        stamp(g, rows[i], 6, ["DDDD", "MMMMM", "MMMMM", "MMMM."])
        return water(g, i)
    return fn


def reach(i):
    """Halfway up to hold your paw."""
    g = base()
    eyes(g, "closed")
    stamp(g, 3, 11, ["opo", "opp", ".bbo", ".bbo"])
    return water(g, 0)


def can(rows):
    """The watering can comes up from beside him (or goes away)."""
    def fn(i):
        g = base()
        eyes(g, "lazy")
        stamp(g, rows[i], 0, ["..GG.", ".g..g", "gggg.", "gggg.", ".gg.."])
        put(g, [(rows[i] + 3, 4), (rows[i] + 4, 4)], "p")
        return water(g, i)
    return fn


# key -> (frame function, frame count, fps)
TRANSITIONS = {
    # rising and sinking between poses
    "@under>@low": (slide([12, 10], "lazy", bubbles=True), 2, TRANSITION_FPS),
    "@under>@peek": (slide([11, 8, 6], "open", bubbles=True), 3, TRANSITION_FPS),
    "@under>@up": (slide([11, 7, 4, 2, 1], "lazy", splash_at=(2,)), 5, TRANSITION_FPS),
    "@low>@under": (slide([10, 12], "closed", bubbles=True), 2, TRANSITION_FPS),
    "@peek>@under": (slide([7, 9, 11], "closed", bubbles=True), 3, TRANSITION_FPS),
    "@up>@under": (slide([1, 3, 6, 9, 12], "closed", splash_at=(2,), bubbles=True), 5, TRANSITION_FPS),
    "@low>@peek": (slide([7, 6], "open"), 2, TRANSITION_FPS),
    "@low>@up": (slide([6, 3, 1], "lazy", splash_at=(1,)), 3, TRANSITION_FPS),
    "@peek>@low": (slide([6, 7], "lazy"), 2, TRANSITION_FPS),
    "@peek>@up": (slide([3, 1], "lazy", splash_at=(0,)), 2, TRANSITION_FPS),
    "@up>@low": (slide([1, 3, 6], "lazy", splash_at=(2,)), 3, TRANSITION_FPS),
    "@up>@peek": (slide([2, 4], "open"), 2, TRANSITION_FPS),
    # rolling onto his back and back up
    "@up>@back": (roll_over, 2, 8),
    "@back>@up": (roll_back, 2, 8),
    # props coming and going
    "@up>music": (headphones_on, 2, 6),
    "@up>sleep": (doze, 2, 4),
    "sleep>@up": (wake, 2, 5),
    "@up>sunbathe": (glasses(lambda i: [1, 2][i]), 2, 6),
    "sunbathe>@up": (glasses(lambda i: [2, 1][i]), 2, 6),
    "@up>cocoa": (mug([12, 10]), 2, 8),
    "cocoa>@up": (mug([10, 12]), 2, 8),
    "@up>holdpaw": (reach, 1, 8),
    "holdpaw>@up": (reach, 1, 8),
    "@up>water": (can([9, 8]), 2, 8),
    "water>@up": (can([8, 9]), 2, 8),
    "@up>piano": (keyboard_rises([11, 10]), 2, 8),
    "piano>@up": (keyboard_rises([10, 11]), 2, 8),
    "@up>game": (handheld_rises([12, 9]), 2, 8),
    "game>@up": (handheld_rises([9, 12]), 2, 8),
    "@up>note": (note_unrolls([2, 5]), 2, 8),
    "@up>paddle": (move_rises(move_paddle, [4, 2]), 2, 8),
    "paddle>@up": (move_rises(move_paddle, [2, 4]), 2, 8),
    "@up>fishing": (move_rises(move_fishing, [4, 2]), 2, 8),
    "fishing>@up": (move_rises(move_fishing, [2, 4]), 2, 8),
    "@up>tea": (move_rises(move_tea, [5, 3]), 2, 8),
    "tea>@up": (move_rises(move_tea, [3, 5]), 2, 8),
    "@up>read": (move_rises(move_read, [4, 2]), 2, 8),
    "read>@up": (move_rises(move_read, [2, 4]), 2, 8),
    "@up>strum": (move_rises(move_strum, [5, 3]), 2, 8),
    "strum>@up": (move_rises(move_strum, [3, 5]), 2, 8),
    # back to the bob after a move with nothing in his paws: headphones stay on
    "sway>music": (lambda i: frame_music(1), 1, 10),
    **{f"@up>{name}": (move_rises(MORE_MOVES[name][0], [5, 3]), 2, 8) for name in HELD_MOVES},
    **{f"{name}>@up": (move_rises(MORE_MOVES[name][0], [3, 5]), 2, 8) for name in HELD_MOVES},
    "note>@up": (note_unrolls([5, 2]), 2, 8),
}


def pose_of(name):
    return POSES.get(name, "up")


# ---------------------------------------------------------------- garden

def garden_stage(stage):
    """The flower on a rock beside Pibbo; one frame per growth stage."""
    g = water(blank(), 0)
    stamp(g, 11, 3, [".rrrrrrr.", "rrrrrrrrr", "RRRRRRRRR"])        # rock at the water line
    stamp(g, 7, 5, ["TTTTTT", ".tttt.", ".tttt.", "..tt.."])        # pot
    put(g, [(7, c) for c in range(6, 10)], "D")                       # soil
    plants = [
        [],
        [(6, 8, "k"), (5, 8, "k"), (5, 9, "k")],
        [(6, 8, "K"), (5, 8, "K"), (4, 8, "K"), (5, 7, "k"), (4, 9, "k"), (3, 9, "k")],
        [(6, 8, "K"), (5, 8, "K"), (4, 8, "K"), (3, 8, "K"), (5, 7, "k"), (4, 9, "k"),
         (6, 6, "k"), (2, 8, "F"), (1, 8, "f")],
        [(6, 8, "K"), (5, 8, "K"), (4, 8, "K"), (3, 8, "K"), (5, 7, "k"), (4, 9, "k"), (6, 6, "k"),
         (1, 8, "f"), (2, 7, "f"), (2, 9, "f"), (3, 7, "F"), (3, 9, "F"), (2, 8, "m")],
        [(6, 8, "K"), (5, 8, "K"), (4, 8, "K"), (5, 7, "k"), (4, 9, "k"), (6, 6, "k"), (5, 10, "k"),
         (0, 8, "f"), (1, 7, "f"), (1, 9, "f"), (2, 6, "f"), (2, 10, "f"), (3, 7, "F"), (3, 9, "F"),
         (1, 8, "m"), (2, 8, "m"), (2, 7, "m"), (2, 9, "m"), (4, 11, "f"), (3, 11, "F")],
    ][stage]
    for r, c, ch in plants:
        put(g, [(r, c)], ch)
    return g


GARDEN_STAGES = 6

POT_FLOWER_KINDS = ["tulip", "daisy", "sunflower", "lavender", "poppy", "bluebell",
                    "rose", "daffodil", "snowdrop", "cosmos", "marigold", "forgetmenot"]


def pot_flower(kind):
    """v2.3: the flower picked in the garden, in the pot by the pool."""
    g = garden_stage(1)
    put(g, [(r, 8) for r in range(2, 7)], "K")
    put(g, [(5, 7), (4, 9), (6, 6)], "k")
    heads = {
        "tulip": (0, 7, ["f.f", "fff", "FfF"]),
        "daisy": (0, 6, [".X.X.", "XXmXX", ".XXX."]),
        "sunflower": (0, 6, [".mmm.", "mmDmm", ".mmm."]),
        "lavender": (0, 7, ["898", ".8.", "898"]),
        "poppy": (0, 7, ["MMM", "MqM", ".M."]),
        "bluebell": (1, 7, ["KK.", "0.0", "h.h"]),
        "rose": (0, 7, ["MMM", "MQM", ".M."]),
        "daffodil": (0, 6, [".m.m.", "mmYmm", ".mYm."]),
        "snowdrop": (1, 7, ["KK.", "..X", "..W"]),
        "cosmos": (0, 6, ["c.c.c", ".cmc.", "c.c.c"]),
        "marigold": (0, 7, ["LEL", "EjE", "LEL"]),
        "forgetmenot": (0, 6, [".z.z.", "zzmzz", ".z.z."]),
    }
    top, left, rows = heads[kind]
    stamp(g, top, left, rows)
    return g

# The meadow: a long rock to the left of the flower that slowly fills up over
# a few months after the flower blooms (World.Garden.meadowDays). Each stage
# keeps everything from the ones before; nothing ever wilts or resets.
MEADOW_PLANTS = [
    [],                                                                   # bare rock
    [(10, 4, "k"), (10, 5, "K"), (10, 6, "k"), (11, 4, "K"), (10, 7, "k")],  # moss
    [(8, 12, "M"), (9, 11, "M"), (9, 12, "X"), (9, 13, "M"), (10, 12, "l"),  # mushrooms
     (9, 14, "M"), (10, 14, "l")],
    [(7, 5, "k"), (8, 4, "k"), (8, 5, "K"), (8, 6, "k"), (9, 3, "k"),       # succulent
     (9, 4, "K"), (9, 5, "k"), (9, 6, "K"), (9, 7, "k"), (10, 4, "K"), (10, 5, "K"), (10, 6, "K")],
    [(3, 9, "h"), (2, 9, "h"), (3, 8, "h"), (3, 10, "h"), (4, 9, "h"),     # a little blue flower
     (3, 9, "m"), (5, 9, "K"), (6, 9, "K"), (7, 9, "K"), (8, 9, "K"), (9, 9, "K"), (10, 9, "K"),
     (7, 8, "k"), (8, 10, "k")],
    [(11, 13, "L"), (12, 12, "L"), (12, 13, "L"), (12, 14, "L"), (13, 12, "L"), (13, 14, "L")],  # starfish
    [(10, 2, "s"), (10, 3, "S"), (9, 2, "s"), (2, 12, "f"), (2, 14, "f"), (3, 13, "q")],  # shell, butterfly
]
MEADOW_STAGES = len(MEADOW_PLANTS)


def meadow_stage(stage):
    g = water(blank(), 0)
    stamp(g, 11, 2, [".rrrrrrrrrrrrr", "rrrrrrrrrrrrrr", "RRRRRRRRRRRRRR"])
    for plants in MEADOW_PLANTS[: stage + 1]:
        for r, c, ch in plants:
            put(g, [(r, c)], ch)
    return g


def frame_shooting_star(i):
    """A shooting star streaking down over the pool, right to left (plays once)."""
    g = blank()
    path = [(0, 15), (1, 13), (2, 11), (3, 9), (4, 7), (5, 5)]
    if i < 5:
        put(g, [path[i]], "X")
        if i >= 1:
            put(g, [path[i - 1]], "y")
        if i >= 2:
            put(g, [path[i - 2]], "Y")
    else:  # it fades into a little twinkle
        r, c = path[4]
        put(g, [(r, c - 1), (r - 1, c), (r + 1, c), (r, c + 1)], "Y")
    return g


SHOOTING_STAR_FRAMES = 6


# ---------------------------------------------------------------- weather in the pool
# Overlays drawn over every cell of the pool (Pibbo's, the flower's, the
# meadow's), transparent elsewhere. The ripples sit in the water rows, so the
# app's water light recolours them with the rest of the pool.

def frame_rain(i):
    """Raindrops falling and little rings spreading on the water."""
    g = blank()
    drops = [[(1, 3), (5, 11), (9, 7)], [(3, 3), (7, 11), (0, 14), (11, 7)],
             [(5, 3), (9, 11), (2, 14), (1, 6)], [(7, 3), (11, 11), (4, 14), (3, 6)]][i]
    for r, c in drops:
        put(g, [(r, c), (r + 1, c)], "w")
    rings = [[(13, 6), (13, 8)], [(13, 2), (13, 4), (13, 12), (13, 14)], [(13, 9), (13, 11), (14, 10)], [(13, 1), (13, 3)]][i]
    put(g, rings, "W")
    return g


def frame_snowfall(i):
    """Snowflakes drifting down over the pool."""
    g = blank()
    flakes = [[(1, 2), (4, 9), (8, 13), (10, 5)], [(2, 3), (5, 8), (9, 14), (11, 4)],
              [(3, 2), (6, 9), (0, 13), (12, 5)], [(4, 3), (7, 8), (1, 14), (0, 6)]][i]
    put(g, flakes, "X")
    return g


def snow_cover(cell):
    """Snow resting on the rocks and the pot rim. cell 0: the flower's rock, 1: the meadow's."""
    g = blank()
    if cell == 0:
        put(g, [(10, 4), (11, 3), (11, 11), (10, 10)], "X")
        put(g, [(6, c) for c in (5, 6, 7, 9, 10)], "X")  # pot rim (the stem keeps col 8)
    else:
        put(g, [(10, c) for c in range(3, 16) if c % 5 != 1], "X")
        put(g, [(11, 2)], "X")
        # v2.6: a little snowman on the rock while it snows (and a while after)
        stamp(g, 1, 9, [".qqq.", "qqqqq", ".XXX.", "XeXeX", ".XX22", "XMMMX", "XXeXX", "XXXXX", ".XXX."])
    return g


# ---------------------------------------------------------------- visitors
# Each visit is one sequence played once on a layer that moves along the pool
# in whole art pixels (`path`: the layer's left edge per frame, in art pixels
# from the window's left edge: meadow 0-15, flower 16-31, Pibbo 32-47).
# Frames are transparent outside the visitor; nothing in the water rows except
# splashes, so the pool's own water shows through.

FRIEND = {"b": "B", "d": "A", "p": "A"}  # Pibbo's colours -> the friend's


def recolor(grid, mapping):
    return [[mapping.get(ch, ch) for ch in row] for row in grid]


def no_water(grid):
    """Clears the water rows so the visitor sits in the pool's own water."""
    return [row if r < 13 else ["."] * SIZE for r, row in enumerate(grid)]


def crab_frame(legs, wave=False):
    g = blank()
    if wave:
        put(g, [(9, 0), (9, 4)], "C")
    put(g, [(10, 1), (10, 3)], "e")                     # eyes on stalks
    put(g, [(11, c) for c in range(5)], "C")
    put(g, [(11, 0), (11, 4)] if not wave else [], "Q")  # claws down while walking
    put(g, [(12, c) for c in ((0, 2, 4) if legs else (1, 3))], "Q")
    return g


def visit_crab():
    walk_in = list(range(2, 20, 2))          # 9 steps along the shore toward Pibbo
    frames = [crab_frame(i % 2) for i in range(len(walk_in))]
    frames += [crab_frame(i % 2, wave=True) for i in range(4)]  # waves its claws
    frames += [crab_frame(i % 2) for i in range(len(walk_in))]
    path = walk_in + [walk_in[-1]] * 4 + walk_in[::-1]
    return frames, path, 4


def gull_frame(pose, top=6, left=1):
    """pose: stand, hop, look (head turned back), fly (wings up), glide (wings out)."""
    g = blank()
    if pose in ("fly", "glide"):
        body = {"fly": ["R.....R", ".RXXXR.", "..XXXem", "...m..."],
                "glide": [".......", "RRXXXRR", "..XXXem", "......."]}[pose]
        stamp(g, top, left, body)
        return g
    head = "...XXe." if pose != "look" else "..eXX.."
    beak = "...XXXm" if pose != "look" else ".mXXX.."
    stamp(g, top - (1 if pose == "hop" else 0), left, [head, beak, ".RXXXX.", "RRXXXX.", "..m.m.."])
    return g


GIFT_FEATHER = [(9, 1, "R"), (9, 2, "X"), (9, 3, "X"), (9, 4, "r"),         # vane, edged in grey
                (10, 2, "r"), (10, 3, "X"), (10, 4, "X"), (10, 5, "R"), (10, 6, "R")]  # and its quill


def gift_frame():
    """The seagull's present, lying on the meadow rock for good (meadow cell)."""
    g = blank()
    for r, c, ch in GIFT_FEATHER:
        put(g, [(r, c)], ch)
    return g


def carry(g, top, left, pose):
    """A little feather held in the beak (just right of it)."""
    if pose in ("fly", "glide"):
        put(g, [(top + 2, left + 7), (top + 3, left + 7)], "X")
    else:
        put(g, [(top + 1, left + 7), (top + 2, left + 7)], "X")
    return g


def visit_seagull_gift():
    """The seagull's fifth visit: it brings a feather, sets it on the rock, flies off."""
    seq = [("glide", 0, 6, True), ("fly", 2, 4, True), ("glide", 4, 2, True),
           ("stand", 6, 1, True), ("stand", 6, 1, True), ("hop", 6, 1, True),
           ("look", 6, 1, False), ("look", 6, 1, False), ("stand", 6, 1, False), ("hop", 6, 1, False),
           ("stand", 6, 1, False), ("stand", 6, 1, False), ("fly", 4, 3, False), ("glide", 2, 6, False), ("fly", 0, 9, False)]
    frames = []
    for k, (pose, top, left, holding) in enumerate(seq):
        g = gull_frame(pose, top, left)
        if holding:
            carry(g, top - (1 if pose == "hop" else 0), left, pose)
        elif k >= 6:  # dropped while it looks round: from now on it lies on the rock
            for r, c, ch in GIFT_FEATHER:
                if g[r][c] == ".":
                    put(g, [(r, c)], ch)
        frames.append(g)
    return frames, [0] * len(frames), 3


def visit_seagull():
    frames = [gull_frame("glide", 0, 6), gull_frame("fly", 2, 4), gull_frame("glide", 4, 2)]  # coming down
    frames += [gull_frame("stand")] * 2 + [gull_frame("hop"), gull_frame("stand"), gull_frame("hop"), gull_frame("stand")]
    frames += [gull_frame("look")] * 2 + [gull_frame("stand")] * 2
    frames += [gull_frame("fly", 4, 3), gull_frame("glide", 2, 6), gull_frame("fly", 0, 9)]  # off again
    return frames, [0] * len(frames), 3


def fish_frame(i):
    g = blank()
    fish = [None, (11, 12, ["LLm"]), (8, 11, [".mL.", "LLLL", ".L.."]), (7, 12, ["LLL", "mLL", "..L"]),
            (9, 13, ["L.", "LL", "Lm"]), None, None][i]
    if fish:
        stamp(g, fish[0], fish[1], fish[2])
    splash = [[(13, 12), (13, 14)], [(13, 11), (13, 15)], [], [], [(12, 13)],
              [(11, 12), (11, 14), (12, 13), (13, 11), (13, 15)], [(13, 10), (13, 15)]][i]
    put(g, splash, "W")
    return g


def visit_fish():
    frames = [fish_frame(i) for i in range(7)]
    return frames, [16] * len(frames), 6


def friend_swim(i):
    g = base()
    eyes(g, "lazy")
    remove_shell(g)
    return no_water(recolor(shift(g, [5, 6][i % 2]), FRIEND))


def friend_hold(i):
    return no_water(recolor(shift(frame_holdpaw(i), 1), FRIEND))


def visit_friend():
    swim_in = list(range(-12, 20, 2))         # from off the left edge to just beside Pibbo
    frames = [friend_swim(i) for i in range(len(swim_in))]
    frames += [friend_hold(i % 4) for i in range(10)]
    frames += [friend_swim(i) for i in range(len(swim_in))]
    path = swim_in + [swim_in[-1]] * 10 + swim_in[::-1]
    return frames, path, 3


# ---- more visitors (v2.5)

TURTLE = [["...4444....", "..433433...", ".43343343.55", "5.4444444.5e", ".5......5..."],
          ["...4444....", "..433433...", ".43343343.55", "..4444444.5e", "5.......5..."]]


def turtle_frame(i, sink=0):
    g = blank()
    stamp(g, 8 + sink, 0, TURTLE[i % 2])
    for r in range(13, SIZE):
        g[r] = ["."] * SIZE  # under the surface: the pool's own water hides it
    if sink:
        put(g, [(12, 3 + sink), (11 - sink, 5)], "u")
    return g


def visit_turtle():
    """A sea turtle paddles slowly over to Pibbo, rests a moment, dives away."""
    swim_in = list(range(-12, 20, 2))
    frames = [turtle_frame(i) for i in range(len(swim_in))]
    frames += [turtle_frame(i // 2) for i in range(6)]
    frames += [turtle_frame(0, sink) for sink in (1, 2, 3, 4, 5)]
    path = swim_in + [swim_in[-1]] * 6 + [swim_in[-1]] * 5
    return frames, path, 4


JELLY = [".PPP.", "PJPJP", "JJJJJ"]
JELLY_LEGS = [["J.J.J", ".J.J."], [".J.J.", "J.J.J"]]


def jelly_frame(i, top):
    """A glowing jellyfish bobbing at the surface, tentacles in the water."""
    g = blank()
    stamp(g, top, 5, JELLY)
    stamp(g, top + 3, 5, JELLY_LEGS[i % 2])
    if i % 2:
        put(g, [(top - 1, 4), (top + 1, 11)], "P")  # its glow
    return g


def visit_jelly():
    """Night: a glowing jellyfish rises beside Pibbo, bobs a while, sinks."""
    tops = [14, 12, 11, 10] + [10, 9, 10, 11, 10, 9, 10, 11] * 2 + [11, 12, 14]
    frames = [jelly_frame(i, top) for i, top in enumerate(tops)]
    return frames, [18] * len(frames), 3


DUCK = ["....XX.", "...XXe2", "X..XX..", "XXXXXX.", ".XXXX.."]
DUCKLING = ["..12", "111.", ".11."]


def duck_frame(i, back=False):
    """A duck and two ducklings paddling along, bobbing out of step."""
    g = blank()
    stamp(g, 8 + (i % 2), 9, DUCK)
    stamp(g, 10 + ((i + 1) % 2), 4, DUCKLING)
    stamp(g, 10 + (i % 2), 0, DUCKLING)
    put(g, [(12, 9 + (i % 2) * 2), (12, 15)] if i % 2 else [(12, 1), (12, 5)], "W")  # ripples
    if back:
        g = [row[::-1] for row in g]
    return g


def visit_ducks():
    """Spring and summer: a duck leads her ducklings past; Pibbo waves."""
    paddle_in = list(range(-16, 18, 2))
    frames = [duck_frame(i) for i in range(len(paddle_in))]
    frames += [duck_frame(i // 2) for i in range(8)]
    frames += [duck_frame(i, back=True) for i in range(len(paddle_in))]
    path = paddle_in + [paddle_in[-1]] * 8 + paddle_in[::-1]
    return frames, path, 4


# winter tides (v2.6): a penguin in winter, a puffin by day, a little octopus
# at night and, far off, a whale.

PENGUIN = [
    [".qqq..", "qqqXq.", "qqXeX2", "qXXXq.", "qXXXXq", "qXXXXq", ".qXXq.", ".2..2."],
    [".qqq..", "qqqXq.", "qqXeX2", "qXXXq.", "qXXXXq", "qXXXXq", ".qXXq.", "..22.."],
]
PENGUIN_FLAP = [".qqq..", "qqqXq.", "qqXeX2", "qXXXq.", "qXXXXqq", "qXXXXq.", ".qXXq.", ".2..2."]
PENGUIN_SLIDE = ["....qqq...", "2qXXXXqqqq", ".qqqqqqqq."]


def penguin_frame(pose, i=0):
    """Standing on the meadow rock (its top is row 11); facing right."""
    g = blank()
    if pose == "slide":
        stamp(g, 8, 3, [r[::-1] for r in PENGUIN_SLIDE])  # belly-sliding off to the left
        put(g, [(10, 14), (9, 15)], "X")  # a puff of snow
    else:
        art = PENGUIN_FLAP if pose == "flap" else PENGUIN[i % 2]
        if pose == "left":
            art = [r[::-1] for r in art]
        stamp(g, 3, 5, art)
    return g


def visit_penguin():
    """Winter: a little penguin waddles onto the meadow rock, flaps hello,
    and belly-slides away."""
    waddle = list(range(-6, 4, 1))
    frames = [penguin_frame("walk", i) for i in range(len(waddle))]
    frames += [penguin_frame("walk", 0)] * 2 + [penguin_frame("flap"), penguin_frame("walk", 0)] * 3
    frames += [penguin_frame("left")] * 2
    frames += [penguin_frame("slide")] * 6
    path = waddle + [waddle[-1]] * 8 + [waddle[-1]] * 2 + [3, 0, -3, -6, -10, -14]
    return frames, path, 4


PUFFIN = {
    "stand": ["..qq..", ".qXXq.", ".qXe22", ".qXqM.", "qqqXq.", "qqXXq.", ".qqq..", ".2.2.."],
    "bob": ["......", "..qq..", ".qXXq.", ".qXe22", ".qXqM.", "qqqXqq", ".qqqq.", ".2.2.."],
    "fly": ["q....q", "qq..qq", ".qXXq.", ".qXe22", "..qqM.", "......", "......", "......"],
}


def puffin_frame(pose, top=3):
    g = blank()
    stamp(g, top, 6, PUFFIN[pose])
    return g


def visit_puffin():
    """By day: a puffin flutters down onto the meadow rock, bobs its head, flies off."""
    frames = [puffin_frame("fly", 0), puffin_frame("fly", 1), puffin_frame("fly", 2)]
    frames += [puffin_frame("stand")] * 2 + [puffin_frame("bob"), puffin_frame("stand")] * 3
    frames += [puffin_frame("fly", 2), puffin_frame("fly", 0)]
    path = [-6, -2, 2] + [4] * 8 + [8, 14]
    return frames, path, 3


OCTOPUS = [".OOO.", "OOOOO", "OeOeO", "OOOOO"]
OCTO_ARMS = [["V.V.V", ".V.V."], [".V.V.", "V.V.V"]]


def octopus_frame(i, top, wave=False):
    """Night: a little octopus at the surface, tentacles in the water."""
    g = blank()
    stamp(g, top, 5, OCTOPUS)
    if top <= 9:
        stamp(g, top + 4, 5, OCTO_ARMS[i % 2])
    if wave:  # one arm up, waving
        put(g, [(top + 1, 10), (top, 11), (top - 1, 11)], "V")
    for r in range(14, SIZE):
        g[r] = ["."] * SIZE
    return g


def visit_octopus():
    """Night: a little octopus peeks up between the flower and Pibbo, waves an
    arm, and slips away in a puff of ink."""
    tops = [13, 11, 10, 9]
    frames = [octopus_frame(i, t) for i, t in enumerate(tops)]
    frames += [octopus_frame(i, 9, wave=i % 2 == 0) for i in range(8)]
    frames += [octopus_frame(0, 10), octopus_frame(1, 12)]
    ink = blank()
    put(ink, [(12, 6), (12, 8), (11, 7), (13, 7), (12, 10)], "v")
    frames += [ink]
    return frames, [20] * len(frames), 3


def whale_frame(i):
    """Far off: a whale's back rolling at the water line and a spout of spray."""
    g = blank()
    back = [None, [".NN."], [".NNN.", "NZNNN"], [".NNN.", "NZNNN"],
            [".NNN.", "NZNNN"], [".NN.", "NNNN"], ["N..N", ".NN."], [".N.N", "..N."], None][i]
    if back:
        stamp(g, 15 - len(back), 4, back)
    spout = [[], [], [(11, 5)], [(10, 5), (9, 4), (9, 6)], [(8, 5), (7, 4), (7, 6), (8, 3), (8, 7)], [(9, 4), (9, 6)], [], [], []][i]
    put(g, spout, "W")
    return g


def visit_whale():
    """Now and then, far off: a whale surfaces, blows and dives, tail last."""
    frames = [whale_frame(i) for i in range(9)]
    return frames, [8, 8, 9, 9, 10, 10, 11, 11, 12], 3


VISIT_WRAP = 8  # long visits wrap onto further rows, 8 frames per row (keeps the sheet narrow)

VISITORS = {
    "crab": visit_crab,
    "seagull": visit_seagull,
    "seagullGift": visit_seagull_gift,
    "fish": visit_fish,
    "friend": visit_friend,
    "turtle": visit_turtle,
    "jelly": visit_jelly,
    "ducks": visit_ducks,
    "penguin": visit_penguin,
    "puffin": visit_puffin,
    "octopus": visit_octopus,
    "whale": visit_whale,
}


# Things that drift by with the season while Pibbo is out: a tiny item in the
# top-left corner of its cell; the app moves the layer across the pool.
def frame_drift(season, i):
    g = blank()
    item = {
        "spring": [["f.", "Ff"], [".f", "fF"]],          # a petal turning
        "summer": [[".X.", "XWX", ".R."], ["X.X", ".W.", ".R."]],  # dandelion fluff
        "autumn": [["LL", ".L"], ["L.", "LL"]],          # a leaf tumbling
    }[season][i]
    stamp(g, 0, 0, item)
    return g


DRIFT_SEASONS = ["spring", "summer", "autumn"]


# The rainbow after rain: one arc over the whole pool (meadow, flower, Pibbo),
# split into three cells. Half see-through, so the flower shows behind it.
RAINBOW_BANDS = [(222, 96, 92), (240, 168, 84), (244, 218, 112), (130, 196, 120), (112, 160, 214)]
RAINBOW_ALPHA = 170


def rainbow_cells():
    width = SIZE * 3
    img = Image.new("RGBA", (width, SIZE), (0, 0, 0, 0))
    px = img.load()
    cx, cy = width / 2 - 0.5, SIZE - 0.5
    for x in range(width):
        for y in range(SIZE - 1):  # stops just above the water's lowest row
            # elliptical distance: 1.0 on the outer edge of the arc
            d = (((x - cx) / (width / 2 - 1)) ** 2 + ((y - cy) / (SIZE - 1.5)) ** 2) ** 0.5
            band = int((1 - d) * 18)  # each band ~1 pixel wide at the top
            if 0 <= band < len(RAINBOW_BANDS):
                px[x, y] = RAINBOW_BANDS[band] + (RAINBOW_ALPHA,)
    return [img.crop((k * SIZE, 0, (k + 1) * SIZE, SIZE)) for k in range(3)]


# The aurora (v2.6): now and then on a clear winter night, in place of a
# shooting star, ribbons of light wave over the whole pool (meadow, flower,
# Pibbo: three rows of frames). See-through, fading in and out.
AURORA_FRAMES = 16
AURORA_COLORS = [(120, 236, 170), (96, 210, 190), (150, 128, 226)]


def aurora_cells():
    import math
    width = SIZE * 3
    cells = [[], [], []]
    for f in range(AURORA_FRAMES):
        fade = min(1.0, (f + 1) / 4, (AURORA_FRAMES - f) / 4)
        img = Image.new("RGBA", (width, SIZE), (0, 0, 0, 0))
        px = img.load()
        for x in range(width):
            for band, (amp, base, phase) in enumerate(((2.0, 3, 0.0), (1.5, 5, 1.7), (1.2, 7, 3.1))):
                top = int(round(base + amp * math.sin(x / 5.0 + f * 0.55 + phase)))
                height = 2 + (x + f + band) % 3 // 2
                for y in range(top, min(top + height, 10)):
                    if 0 <= y:
                        a = int((150 if y == top else 90) * fade)
                        if a > 0 and px[x, y][3] < a:
                            px[x, y] = AURORA_COLORS[band] + (a,)
        for k in range(3):
            cells[k].append(img.crop((k * SIZE, 0, (k + 1) * SIZE, SIZE)))
    return cells


WEATHER_EFFECTS = {
    "rain": (frame_rain, 4, 6),
    "snow": (frame_snowfall, 4, 2),
}


def frame_bottle(i):
    """A message in a bottle bobbing in the channel left of the flower's rock.
    It brings its own strip of water, so it shows even while the garden hides."""
    g = water(blank(), 0)
    top = [8, 8, 9, 9][i]
    stamp(g, top, 0, [".D.", ".G.", "GuG", "GXG", "GXG", "GuG", "GGG"])  # cork, neck, glass, note
    pool = water(blank(), 0)
    for r in range(14, 16):  # the water covers its underside
        for c in range(3):
            g[r][c] = pool[r][c]
    return g

# ---------------------------------------------------------------- holiday outfits
# Hats are 3 rows tall and sit *on* the head (there is only one free row above
# it in a 16x16 frame): their bottom row covers the head's top outline and the
# row below it. Keys match World.Holiday raw values.
OUTFITS = {
    "halloween": ["..K..", ".LLL.", "LLLLL"],                 # pumpkin hat
    "christmas": ["....MMX", ".MMMMM.", "XXXXXXX"],           # Santa hat
    "newYear": ["..X..", ".hmh.", "hmhmh"],                   # party hat
    "lunarNewYear": [".M.M.", "MMmMM", ".M.M."],              # red flower knot
}
NO_OUTFIT = {"fedora", "submerged", "ripple"}  # no otter visible in these


# ---------------------------------------------------------------- holiday decor
# Animated extras drawn over the flower's frame (same 16x16 cell, transparent
# elsewhere) while a holiday is on. Keys match World.Holiday raw values.

def frame_decor_halloween(i):
    """A jack-o'-lantern bobbing in the water in front of the rock, its candle
    flickering, and a little bat flapping above the flower."""
    g = blank()
    top = [9, 9, 10, 10][i]
    glow = "y" if i in (0, 3) else "Y"
    stamp(g, top, 0, ["..K..", ".LjL.", "LyLyL", "LLLLL", "jyyyj"])
    put(g, [(top + 2, 1), (top + 2, 3), (top + 4, 1), (top + 4, 2), (top + 4, 3)], glow)
    # it floats: the water covers its bottom (same pattern as the garden's water)
    pool = water(blank(), 0)
    for r in range(14, 16):
        for c in range(5):
            if g[r][c] != ".":
                g[r][c] = pool[r][c]
    bat = [["v.....v", "vv.v.vv", ".vvvvv."], ["..v.v..", ".vvvvv.", "vv...vv"]][i % 2]
    stamp(g, [1, 2, 1, 0][i], 0, bat)
    return g


def frame_decor_christmas_pot(i):
    """Christmas: a string of tiny lights around the flower pot, twinkling."""
    g = blank()
    spots = [(8, 5), (9, 6), (8, 7), (9, 8), (8, 9), (9, 10)]
    colors = ["M", "m", "h", "k"]
    for k, spot in enumerate(spots):
        put(g, [spot], colors[(k + i) % len(colors)])
    return g


def frame_decor_christmas_tree(i):
    """Christmas: a little tree with a star on the meadow rock, lights blinking."""
    g = blank()
    stamp(g, 2, 11, ["..m..", "..K..", ".KKK.", ".KKK.", "KKKKK", ".KKK.", "KKKKK", "KKKKK", "..D.."])
    lights = [[(4, 13), (6, 12), (8, 14), (9, 12)], [(5, 12), (6, 14), (8, 11), (9, 14)]][i % 2]
    for k, spot in enumerate(lights):
        put(g, [spot], ["M", "m", "h", "y"][k])
    if i % 2:
        put(g, [(1, 13), (2, 12), (2, 14)], "y")  # the star twinkles
    return g


def bunting(g, i):
    """A string of little flags sagging across the meadow rock."""
    line = [(2, 0), (2, 1), (3, 2), (3, 3), (4, 4), (4, 5), (4, 6), (5, 7), (5, 8), (4, 9), (4, 10), (4, 11), (3, 12), (3, 13), (2, 14), (2, 15)]
    put(g, line, "R")
    colors = ["M", "m", "h", "f"]
    for k, (r, c) in enumerate(line[1::3]):
        color = colors[(k + i) % len(colors)]
        put(g, [(r + 1, c), (r + 1, c + 1), (r + 2, c + (i % 2))], color)  # flags flutter
    return g


def frame_decor_newyear_bunting(i):
    return bunting(blank(), i)


def frame_decor_newyear_fireworks(i):
    """New Year's nights: little fireworks bursting above the flower."""
    g = blank()
    bursts = [  # (row, col, radius, colour) per frame; radius 0 = a rocket going up
        [(6, 3, 0, "y")], [(3, 3, 0, "y")], [(2, 3, 1, "M")], [(2, 3, 2, "f")],
        [(2, 3, 3, "Y"), (6, 13, 0, "y")], [(3, 13, 0, "y")], [(2, 13, 1, "h")], [(2, 13, 2, "u")],
    ][i]
    for r, c, radius, color in bursts:
        if radius == 0:
            put(g, [(r, c), (r + 1, c)], color)
        else:
            put(g, [(r - radius, c), (r + radius, c), (r, c - radius), (r, c + radius),
                    (r - radius + 1, c - radius + 1), (r - radius + 1, c + radius - 1),
                    (r + radius - 1, c - radius + 1), (r + radius - 1, c + radius - 1)], color)
    return g


def frame_decor_lunar_lanterns(i):
    """Lunar New Year: two red lanterns on a string over the meadow rock, swaying."""
    g = blank()
    put(g, [(2, c) for c in range(16)], "D")
    for c in (4, 11):
        put(g, [(3, c)], "m")
        put(g, [(4, c - 1), (4, c), (4, c + 1), (5, c - 1), (5, c + 1), (6, c - 1), (6, c), (6, c + 1)], "M")
        put(g, [(5, c)], "m")
        put(g, [(7, c + (i % 2) - (1 if c == 11 and i % 2 else 0))], "m")  # tassels swing
    return g


# Over the flower's cell. A key "holiday@night" replaces the holiday's decor at night.
DECOR = {
    "halloween": (frame_decor_halloween, 4, 3),
    "christmas": (frame_decor_christmas_pot, 4, 2),
    "newYear@night": (frame_decor_newyear_fireworks, 8, 4),
}

# Over the meadow's cell (the long rock), same keys.
MEADOW_DECOR = {
    "christmas": (frame_decor_christmas_tree, 2, 2),
    "newYear": (frame_decor_newyear_bunting, 2, 2),
    "newYear@night": (frame_decor_newyear_bunting, 2, 2),
    "lunarNewYear": (frame_decor_lunar_lanterns, 2, 2),
}
DECOR_ROWS = len(DECOR) + len(MEADOW_DECOR)


# ---------------------------------------------------------------- seasons (v2.0)
# The rocks dress for the real season, quietly: buds in spring, grass tufts in
# summer (and fireflies on summer nights), fallen leaves and an acorn in
# autumn, frost in winter. Static over the flower's rock / the meadow rock
# (flower rock: rows 11-13, cols 3-11; meadow rock: rows 11-13, cols 2-15).

def season_flower(season, night=False):
    def fn(i):
        g = blank()
        if season == "spring":
            put(g, [(10, 3), (10, 11)], "k")
            put(g, [(9, 3)], "f")
            put(g, [(9, 11)], "X")
            put(g, [(10, 4)], "K")
        elif season == "summer":
            put(g, [(10, 3), (9, 3), (10, 4), (10, 11), (9, 11), (10, 10)], "k")
            put(g, [(10, 2), (10, 12)], "K")
            if night:  # fireflies blinking around the flower
                spots = [[(2, 3), (5, 12)], [(3, 2), (4, 13)], [(1, 4), (6, 12)], [(2, 2), (5, 14)]][i]
                put(g, spots, "y")
                put(g, [[(7, 1)], [], [(6, 1)], []][i], "Y")
        elif season == "autumn":
            put(g, [(10, 4), (11, 9)], "L")
            put(g, [(10, 10)], "j")
            put(g, [(10, 3)], "M")
            put(g, [(9, 11)], "T")   # an acorn cap...
            put(g, [(10, 11)], "D")  # ...and its nut
        else:  # winter: frost on the rock and the pot rim
            put(g, [(11, 4), (11, 6), (11, 8), (11, 10)], "W")
            put(g, [(12, 3), (12, 11)], "W")
        return g
    return fn


def season_meadow(season, night=False):
    def fn(i):
        g = blank()
        if season == "spring":
            put(g, [(10, 3), (10, 8), (10, 13), (10, 15)], "k")
            put(g, [(9, 3), (9, 13)], "f")
            put(g, [(9, 8)], "X")
            put(g, [(9, 15)], "m")
        elif season == "summer":
            for c in (3, 8, 11, 15):
                put(g, [(10, c), (9, c)], "k")
                put(g, [(10, c - 1)], "K")
            if night:
                spots = [[(4, 5), (6, 12)], [(5, 4), (5, 13)], [(3, 6), (7, 11)], [(4, 4), (6, 14)]][i]
                put(g, spots, "y")
        elif season == "autumn":
            put(g, [(10, 3), (11, 7), (10, 13)], "L")
            put(g, [(10, 9), (11, 15)], "j")
            put(g, [(11, 11)], "M")
        else:
            put(g, [(11, c) for c in range(3, 15, 2)], "W")
            put(g, [(12, 2), (12, 15)], "W")
        return g
    return fn


SEASON_DECOR = {
    "spring": (season_flower("spring"), 1, 1),
    "summer": (season_flower("summer"), 1, 1),
    "summer@night": (season_flower("summer", night=True), 4, 2),
    "autumn": (season_flower("autumn"), 1, 1),
    "winter": (season_flower("winter"), 1, 1),
}
SEASON_MEADOW = {
    "spring": (season_meadow("spring"), 1, 1),
    "summer": (season_meadow("summer"), 1, 1),
    "summer@night": (season_meadow("summer", night=True), 4, 2),
    "autumn": (season_meadow("autumn"), 1, 1),
    "winter": (season_meadow("winter"), 1, 1),
}


# ---------------------------------------------------------------- radio props
# While the built-in radio plays, the theme's prop stands in the gap between
# the flower and Pibbo (columns 11-15 of the flower's cell; the left side is
# kept for holiday decor). A theme names its prop in theme.json ("prop").

def pebble(g):
    """A little stone for a prop to stand on, at the water line."""
    stamp(g, 11, 11, [".rrr.", "rrrrr", "RRRRR"])


def frame_prop_piano(i):
    """Paws on Keys: a tiny upright piano on a pebble, a note bobbing above it."""
    g = blank()
    pebble(g)
    stamp(g, 5, 11, ["ooooo", "oDDDo", "oXqXo", "oXXXo", "oDDDo", "o...o"])
    put(g, [[(2, 13), (3, 13)], [(1, 14), (2, 14)]][i % 2], "m")
    return g


def frame_prop_teacup(i):
    """Solo Float: a cup of tea for one, steaming."""
    g = blank()
    pebble(g)
    stamp(g, 7, 11, ["oggo.", "oXXoo", "oXXoo", ".oo.."])
    put(g, [[(6, 12), (5, 13), (4, 12)], [(6, 13), (5, 12), (4, 13)]][i % 2], "W")
    return g


def frame_prop_paperboat(i):
    """Pibbo's Raft Days: a paper boat bobbing on the water."""
    g = blank()
    top = [8, 8, 9, 9][i]
    stamp(g, top, 11, ["..o..", ".oXo.", "oXXXo", "oXXXo", ".ooo."])
    pool = water(blank(), 0)
    for r in range(14, 16):  # it floats: the water covers its keel
        for c in range(11, 16):
            if g[r][c] != ".":
                g[r][c] = pool[r][c]
    return g


def frame_prop_handheld(i):
    """Pixel Tide: a little handheld game on a pebble, a dot hopping on its screen."""
    g = blank()
    pebble(g)
    stamp(g, 4, 11, ["ooooo", "orrro", "okkko", "okkko", "orrro", "oRrMo", "ooooo"])
    put(g, [[(6, 12)], [(7, 13)], [(6, 14)], [(7, 13)]][i], "m")  # the little game
    return g


def frame_prop_ukulele(i):
    """Driftwood Strings: a little ukulele leaning on a pebble, a note above it."""
    g = blank()
    pebble(g)
    stamp(g, 3, 11, ["...oo", "..oDo", "..oD.", ".oLLo", "oLLLo", "oLeLo", ".ooo."])
    put(g, [[(1, 11), (2, 11)], [(0, 12), (1, 12)]][i % 2], "m")
    return g


def frame_prop_sax(i):
    """Velvet Whiskers: a golden saxophone on a pebble, a heart rising from it."""
    g = blank()
    pebble(g)
    stamp(g, 5, 11, ["qm...", ".mY..", ".mY.m", ".mmmY", "..YY."])
    put(g, [(3 - i % 2, 15), (4 - i % 2, 14)], "f")
    return g


def frame_prop_neonpalm(i):
    """Midnight Marina: a little neon palm sign, flickering pink and blue."""
    g = blank()
    pebble(g)
    a, b = ("f", "u") if i % 2 == 0 else ("F", "0")
    stamp(g, 4, 11, [a + a + "." + a + a, "." + a * 3 + ".", a + "." + b + "." + a, ".." + b + "..", ".." + b + "..", ".." + b + "..", ".." + b + ".."])
    return g


PROPS = {
    "piano": (frame_prop_piano, 2, 2),
    "ukulele": (frame_prop_ukulele, 2, 2),
    "sax": (frame_prop_sax, 2, 2),
    "neonpalm": (frame_prop_neonpalm, 2, 2),
    "teacup": (frame_prop_teacup, 2, 2),
    "paperboat": (frame_prop_paperboat, 4, 2),
    "handheld": (frame_prop_handheld, 4, 3),
}


def wear(grid, hat):
    """Puts `hat` on the head: the topmost run of 4+ outline pixels (a raised
    paw or a heart above the head is never that wide)."""
    for r, row in enumerate(grid):
        line = "".join(row)
        start = line.find("oooo")
        if start >= 0:
            end = start
            while end < len(line) and line[end] == "o":
                end += 1
            middle = (start + end) // 2
            stamp(grid, r + 1 - (len(hat) - 1), middle - len(hat[0]) // 2, hat)
            return grid
    return grid

# name -> (frame function, frame count, fps). Row order = sheet row order.
STATES = {
    "hidden": (frame_hidden, 2, 2),
    "peek": (frame_peek, 4, 6),
    "chill": (frame_chill, 4, 4),
    "music": (frame_music, 4, 6),
    "sleep": (frame_sleep, 2, 1),
}
ACTIONS = {
    "submerged": (frame_submerged, 4, 2),  # work mode
    "unplug": (frame_unplug, 4, 3),        # plays once when music stops
    "backfloat": (frame_backfloat, 4, 3),  # petted (rub)
    "holdpaw": (frame_holdpaw, 4, 2),      # cursor resting on him
    "look": (frame_look, 2, 2),            # a splash nearby
    "friendpaw": (frame_friendpaw, 4, 2),  # holding paws with the friend otter
    "admire": (frame_admire, 4, 2),        # looking up at a rainbow
    "game": (frame_game, 4, 3),            # playing the handheld while Pixel Tide plays
    "piano": (frame_piano, 4, 5),          # playing a toy keyboard while Paws on Keys plays
    # moves while listening (v2.2): general, then each theme's own
    "sway": (move_sway, 4, 3),
    "sing": (move_sing, 4, 4),
    "drum": (move_drum, 4, 6),
    "paddle": (move_paddle, 4, 4),
    "fishing": (move_fishing, 4, 2),
    "tea": (move_tea, 4, 2),
    "read": (move_read, 4, 2),
    "levelup": (move_levelup, 4, 5),
    "conduct": (move_conduct, 4, 4),
    "strum": (move_strum, 4, 6),
    "whistle": (move_whistle, 4, 3),
    **MORE_MOVES,
    "flip": (frame_flip, 6, 8),            # the secret: tap the water three times
    "ripple": (frame_ripple, 4, 7),        # splash effect, drawn over the water
    "note": (frame_note, 4, 2),            # reading a message in a bottle
    "wish": (frame_wish, 4, 3),            # wishing on a shooting star
    "water": (frame_water, 4, 3),
    "crack": (frame_crack, 4, 4),
    "groom": (frame_groom, 4, 4),
    "stretch": (frame_stretch, 4, 2),
    "yawn": (frame_yawn, 4, 2),
    "sunbathe": (frame_sunbathe, 4, 2),
    "raindrops": (frame_raindrops, 4, 4),
    "cocoa": (frame_cocoa, 4, 3),
    "huddle": (frame_huddle, 4, 4),
    "leaf": (frame_leaf, 4, 2),
    "petal": (frame_petal, 4, 2),
    "stargaze": (frame_stargaze, 4, 2),
    # lively days (v2.5): everyday, by weather and season, and answers to play
    "juggle": (frame_juggle, 4, 5),
    "blowbubble": (frame_blowbubble, 4, 2),
    "slurp": (frame_slurp, 4, 3),
    "hiccup": (frame_hiccup, 4, 3),
    "peekaboo": (frame_peekaboo, 6, 4),
    "hello": (frame_hello, 4, 5),
    "twirl": (frame_twirl, 4, 4),
    "leafbrella": (frame_leafbrella, 4, 4),
    "snowball": (frame_snowball, 4, 3),
    "fireflies": (frame_fireflies, 4, 2),
    "butterfly": (frame_butterfly, 4, 2),
    "cloudwatch": (frame_cloudwatch, 4, 1),
    "giggle": (frame_giggle, 4, 6),
    "purr": (frame_purr, 4, 3),
    "splashback": (frame_splashback, 4, 6),
    # winter tides (v2.6): more everyday things
    "balance": (frame_balance, 4, 3),
    "sneeze": (frame_sneeze, 8, 4),
    "roll": (frame_roll, 4, 4),
    "pebbles": (frame_pebbles, 4, 2),
    "urchin": (frame_urchin, 4, 3),
}


# Clips that play once and hold their last frame.
ONE_SHOT = {"unplug", "ripple", "flip"}
# Beats one loop spans: with built-in music, the app plays these in time with
# the track (one nod per beat) instead of at their fps.
CLIP_BEATS = {"music": 2}


def to_image(grid, palette=PALETTE):
    img = Image.new("RGBA", (len(grid[0]), len(grid)), (0, 0, 0, 0))
    px = img.load()
    for r, row in enumerate(grid):
        for c, ch in enumerate(row):
            if ch in palette:
                px[c, r] = palette[ch] + (255,)
    return img


# ---------------------------------------------------------------- UI: font, icons, bubble

LINE_HEIGHT = 9  # rows 0-1 ascender, 2-6 x-height, 7-8 descender
TEXT = (62, 42, 31)
BUBBLE_FILL = (255, 250, 238)

GLYPHS = {
    "a": ["...", "...", "##.", "..#", ".##", "#.#", ".##"],
    "b": ["#..", "#..", "##.", "#.#", "#.#", "#.#", "##."],
    "c": ["...", "...", ".##", "#..", "#..", "#..", ".##"],
    "d": ["..#", "..#", ".##", "#.#", "#.#", "#.#", ".##"],
    "e": ["...", "...", ".#.", "#.#", "###", "#..", ".##"],
    "f": [".##", "#..", "###", "#..", "#..", "#..", "#.."],
    "g": ["...", "...", ".##", "#.#", "#.#", "#.#", ".##", "..#", "##."],
    "h": ["#..", "#..", "##.", "#.#", "#.#", "#.#", "#.#"],
    "i": ["#", ".", "#", "#", "#", "#", "#"],
    "j": [".#", "..", ".#", ".#", ".#", ".#", ".#", ".#", "#."],
    "k": ["#..", "#..", "#.#", "#.#", "##.", "#.#", "#.#"],
    "l": ["#", "#", "#", "#", "#", "#", "#"],
    "m": [".....", ".....", "####.", "#.#.#", "#.#.#", "#.#.#", "#.#.#"],
    "n": ["...", "...", "##.", "#.#", "#.#", "#.#", "#.#"],
    "o": ["...", "...", ".#.", "#.#", "#.#", "#.#", ".#."],
    "p": ["...", "...", "##.", "#.#", "#.#", "#.#", "##.", "#..", "#.."],
    "q": ["...", "...", ".##", "#.#", "#.#", "#.#", ".##", "..#", "..#"],
    "r": ["...", "...", "#.#", "##.", "#..", "#..", "#.."],
    "s": ["...", "...", ".##", "#..", ".#.", "..#", "##."],
    "t": [".#.", ".#.", "###", ".#.", ".#.", ".#.", "..#"],
    "u": ["...", "...", "#.#", "#.#", "#.#", "#.#", ".##"],
    "v": ["...", "...", "#.#", "#.#", "#.#", "#.#", ".#."],
    "w": [".....", ".....", "#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
    "x": ["...", "...", "#.#", "#.#", ".#.", "#.#", "#.#"],
    "y": ["...", "...", "#.#", "#.#", "#.#", "#.#", ".##", "..#", "##."],
    "z": ["...", "...", "###", "..#", ".#.", "#..", "###"],
    "0": ["...", "...", "###", "#.#", "#.#", "#.#", "###"],
    "1": ["..", "..", ".#", "##", ".#", ".#", ".#"],
    "2": ["...", "...", "##.", "..#", ".#.", "#..", "###"],
    "3": ["...", "...", "##.", "..#", ".#.", "..#", "##."],
    "4": ["...", "...", "#.#", "#.#", "###", "..#", "..#"],
    "5": ["...", "...", "###", "#..", "##.", "..#", "##."],
    "6": ["...", "...", ".##", "#..", "###", "#.#", "###"],
    "7": ["...", "...", "###", "..#", ".#.", ".#.", ".#."],
    "8": ["...", "...", "###", "#.#", "###", "#.#", "###"],
    "9": ["...", "...", "###", "#.#", "###", "..#", "##."],
    " ": ["..", "..", "..", "..", "..", "..", ".."],
    ".": [".", ".", ".", ".", ".", ".", "#"],
    ",": [".", ".", ".", ".", ".", ".", "#", "#"],
    "!": ["#", "#", "#", "#", "#", ".", "#"],
    "?": ["##.", "..#", "..#", ".#.", ".#.", "...", ".#."],
    ":": [".", ".", ".", "#", ".", ".", "#"],
    "'": ["#", "#"],
    "-": ["...", "...", "...", "...", "###"],
    "_": ["...", "...", "...", "...", "...", "...", "...", "###"],
    "(": [".#", "#.", "#.", "#.", "#.", "#.", ".#"],
    ")": ["#.", ".#", ".#", ".#", ".#", ".#", "#."],
    "%": ["#.#", "..#", ".#.", ".#.", ".#.", "#..", "#.#"],
    "/": ["..#", "..#", ".#.", ".#.", ".#.", "#..", "#.."],
    "&": [".#.", "#.#", ".#.", "##.", "#.#", "#.#", ".##"],
    "~": ["....", "....", "....", ".#.#", "#.#.", "....", "...."],
    "+": ["...", "...", "...", ".#.", "###", ".#.", "..."],
    ">": ["...", "...", "#..", ".#.", "..#", ".#.", "#.."],
    "A": [".#.", "#.#", "#.#", "###", "#.#", "#.#", "#.#"],
    "B": ["##.", "#.#", "#.#", "##.", "#.#", "#.#", "##."],
    "C": [".##", "#..", "#..", "#..", "#..", "#..", ".##"],
    "D": ["##.", "#.#", "#.#", "#.#", "#.#", "#.#", "##."],
    "E": ["###", "#..", "#..", "##.", "#..", "#..", "###"],
    "F": ["###", "#..", "#..", "##.", "#..", "#..", "#.."],
    "G": [".##", "#..", "#..", "#.#", "#.#", "#.#", ".##"],
    "H": ["#.#", "#.#", "#.#", "###", "#.#", "#.#", "#.#"],
    "I": ["###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
    "J": ["..#", "..#", "..#", "..#", "..#", "#.#", ".#."],
    "K": ["#.#", "#.#", "#.#", "##.", "#.#", "#.#", "#.#"],
    "L": ["#..", "#..", "#..", "#..", "#..", "#..", "###"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#..#", "##.#", "##.#", "#.##", "#.##", "#..#", "#..#"],
    "O": [".#.", "#.#", "#.#", "#.#", "#.#", "#.#", ".#."],
    "P": ["##.", "#.#", "#.#", "##.", "#..", "#..", "#.."],
    "Q": [".#.", "#.#", "#.#", "#.#", "#.#", "##.", ".##"],
    "R": ["##.", "#.#", "#.#", "##.", "#.#", "#.#", "#.#"],
    "S": [".##", "#..", "#..", ".#.", "..#", "..#", "##."],
    "T": ["###", ".#.", ".#.", ".#.", ".#.", ".#.", ".#."],
    "U": ["#.#", "#.#", "#.#", "#.#", "#.#", "#.#", "###"],
    "V": ["#.#", "#.#", "#.#", "#.#", "#.#", ".#.", ".#."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#.#", "#.#", ".#.", ".#.", ".#.", "#.#", "#.#"],
    "Y": ["#.#", "#.#", "#.#", ".#.", ".#.", ".#.", ".#."],
    "Z": ["###", "..#", ".#.", ".#.", "#..", "#..", "###"],
}

ICON_PALETTE = dict(PALETTE)
ICONS = {
    "🎧": [".........", "..hhhhh..", ".h.....h.", "h.......h", "HH.....HH",
           "HH.....HH", "HH.....HH", ".........", "........."],
    "👋": [".o.o.o...", "olololo..", "olllllo.o", "olllllloo", "ollllllo.",
           ".olllllo.", "..ollllo.", "...oooo..", "........."],
    "☕": ["..W..W...", "...W..W..", "oooooo...", "oDDDDooo.", "oMMMMo.o.",
           "oMMMMooo.", "oMMMMo...", ".oooo....", "........."],
    "♪": ["...hh.", "...hhh", "...h.h", "...h..", "...h..", ".hhh..", "hhhh..", ".hh...", "......"],
    "🐚": [".........", "....o....", "...oso...", "..osSso..", ".osSsSso.",
           "osSsSsSso", "oSsSsSsSo", ".ooooooo.", "........."],
    "🫧": [".....xx..", "....xuux.", "....xuux.", ".....xx..", ".xx......",
           "xuux..x..", "xuux.xux.", ".xx...x..", "........."],
    "✨": ["....m....", "....m....", "..mmmmm..", "....m....", "....m..m.", ".m.....mm",
          "mmm.....m", ".m.......", "........."],
    "💭": [".........", "..ooooo..", ".oXXXXXo.", "oXXXXXXXo", ".oXXXXXo.", "..ooooo..",
           "...oo....", "....o....", "........."],
    "🦀": [".........", "C.......C", "CC.....CC", ".C.e.e.C.", "..CCCCC..", ".CCCCCCC.",
           "..CCCCC..", ".Q.Q.Q.Q.", "........."],
    "🐦": [".........", "....RR...", "...RXXR..", "...RXeRm.", ".RRXXXR..", "RXXXXXR..",
           ".RXXXR...", "...m.m...", "........."],
    "🐟": [".........", ".........", "...LLL..L", "..LLLLLLL", ".LeLLLLL.", "..LLLLLLL",
           "...LLL..L", ".........", "........."],
    "🦦": [".........", "..ooooo..", ".obbbbbo.", ".oebbbeo.", ".obllllo.", ".oblnlbo.",
           "..obbbo..", "...ooo...", "........."],
    "🍾": ["....D....", "....G....", "...GuG...", "...GXG...", "...GXG...", "...GuG...",
           "...GGG...", ".........", "........."],
    "🌷": [".........", "...f.f...", "..fFfFf..", "..fFFFf..", "...fFf...", "....K....",
           "..k.K.k..", "...kKk...", "....K...."],
    "🌊": [".........", "...oooo..", "..oxxxxo.", ".oxxoooxo", ".oxo...o.",
           "oxxxo....", "xxxxxxxxx", "xuxxuxxux", "xxxxxxxxx"],
    "☀": ["....m....", ".m..m..m.", "..mmmmm..", ".mmmmmmm.", "mmmmmmmmm",
          ".mmmmmmm.", "..mmmmm..", ".m..m..m.", "....m...."],
    "☁": [".........", "...ooo...", "..oXXXo..", ".ooXXXXo.", "oXXXXXXXo",
          "oXXXXXXXo", ".ooooooo.", ".........", "........."],
    "🌧": ["...ooo...", "..oXXXo..", ".ooXXXXo.", "oXXXXXXXo", ".ooooooo.",
           ".w..w..w.", "w..w..w..", ".w..w..w.", "........."],
    "🍂": [".........", "......LL.", "....LLLL.", "...LLjLL.", "..LLjLL..", ".LLjLL...",
           ".LjLL....", "Dj.......", "........."],
    "🌸": [".........", "...ff....", ".ff.ff...", "fFffFff..", ".ffmff...", "fFffFff..",
           ".ff.ff...", "...ff....", "........."],
    "🌹": ["...MMM...", "..MQMMM..", "..MMQQM..", "..MMMMM..", "...MMM...", "....K....",
           "..k.K.k..", "...kKk...", "....K...."],
    "🌙": ["...mmm...", "..mmm....", ".mmm.....", ".mmm.....", ".mmm.....",
           ".mmm.....", "..mmm....", "...mmmm..", "........."],
    "🎮": [".........", ".........", ".ooooooo.", "oHHHHHHHo", "oHuHHHmHo", "ouuuHmHMo",
           "oHuHHHMHo", "oHHoooHHo", ".oo...oo."],
    "🐢": [".........", ".........", "..4444...", ".433334.5", "43343345e", ".444444..",
           ".5....5..", ".........", "........."],
    "🪼": [".........", "...PPP...", "..PJPJP..", "..JJJJJ..", "..J.J.J..", "...J.J...",
           "..J.J.J..", ".........", "........."],
    "🦆": [".........", "....XX...", "...XXe2..", "X..XX....", "XXXXXX...", ".XXXX....",
           "wwwwwwww.", ".........", "........."],
    "🌿": ["......k..", ".....kK..", "..k..K...", ".kK.kK.k.", "..K.K.kK.", "..KkK.K..",
           "...KKK...", "....K....", "....K...."],
    "🐸": [".........", ".kk...kk.", "kXek.kXek", "kkkkkkkkk", "kkKKKKKkk", ".kkkkkkk.",
           "kk.....kk", ".........", "........."],
    "🐧": ["...qqq...", "..qqXqq..", "..qXeX2..", ".qqXXXqq.", ".qXXXXXq.", ".qXXXXXq.",
           "..qXXXq..", "..2...2..", "........."],
    "🐙": [".........", "..OOOOO..", ".OOOOOOO.", ".OeOOOeO.", ".OOOOOOO.", "..OOOOO..",
           ".V.V.V.V.", "V.V...V.V", "........."],
    "🐋": [".........", "...W.W...", "....W....", "....NNN..", "..NNNNNN.", ".NZNNNNNN",
           "NNNNNNNN.", "wwwwwwwww", "........."],
    "🪨": [".........", ".........", "...rrr...", "..rrrrr..", ".rrrRrrr.", ".rRrrrrR.",
           "rrrrrrrrR", ".RRRRRRR.", "........."],
    "❄": ["....x....", ".x..x..x.", "..x.x.x..", "...xxx...", "xxxxxxxxx",
          "...xxx...", "..x.x.x..", ".x..x..x.", "....x...."],
}

BUBBLE = ["..ooo..", ".oFFFo.", "oFFFFFo", "oFFFFFo", "oFFFFFo", ".oFFFo.", "..ooo.."]
TAIL = ["oFFo", ".oFo", "..oo", "...o"]


def build_ui():
    """Packs glyphs, icons and bubble parts into ui.png with metrics in ui.json."""
    UI_DIR.mkdir(parents=True, exist_ok=True)
    pal = {"#": TEXT, "o": TEXT, "F": BUBBLE_FILL}
    entries = []
    for ch, rows in GLYPHS.items():
        entries.append((ch, rows + ["." * len(rows[0])] * (LINE_HEIGHT - len(rows)), pal))
    for ch, rows in ICONS.items():
        entries.append((ch, rows, ICON_PALETTE))

    columns, cell_w = 16, 10
    rows_needed = (len(entries) + columns - 1) // columns
    sheet = Image.new("RGBA", (columns * cell_w, rows_needed * LINE_HEIGHT + 8), (0, 0, 0, 0))
    glyph_meta = {}
    for k, (ch, rows, palette) in enumerate(entries):
        x, y = (k % columns) * cell_w, (k // columns) * LINE_HEIGHT
        sheet.alpha_composite(to_image(rows, palette), (x, y))
        glyph_meta[ch] = {"x": x, "y": y, "w": len(rows[0])}

    parts_y = rows_needed * LINE_HEIGHT
    sheet.alpha_composite(to_image(BUBBLE, pal), (0, parts_y))
    sheet.alpha_composite(to_image(TAIL, pal), (8, parts_y))
    sheet.save(UI_DIR / "ui.png")

    meta = {
        "lineHeight": LINE_HEIGHT,
        "letterSpacing": 1,
        "glyphs": glyph_meta,
        "bubble": {"x": 0, "y": parts_y, "size": len(BUBBLE), "corner": 3},
        "tail": {"x": 8, "y": parts_y, "w": len(TAIL[0]), "h": len(TAIL)},
        "padding": {"x": 4, "top": 3, "bottom": 2},
    }
    (UI_DIR / "ui.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- water light
# The app recolours the bottom 3 (water) rows of every frame for the time of
# day; daytime keeps the colours above. Palette keys -> new RGB.
WATER_LIGHT = {
    "dawn": {"w": (160, 204, 214), "W": (255, 206, 198), "x": (124, 168, 192)},   # pale misty blue, pink sunrise glints
    "dusk": {"w": (238, 182, 100), "W": (255, 236, 166), "x": (204, 132, 84)},    # golden hour
    "night": {"w": (50, 86, 160), "W": (222, 212, 160), "x": (30, 52, 120)},      # deep blue, moon glints
}


# Mood water (v2.4): while a radio theme that names one plays (theme.json
# "mood"), the pool takes these colours instead of the time of day's.
MOOD_WATER = {
    "velvet": {"w": (126, 46, 80), "W": (246, 204, 116), "x": (88, 30, 62)},   # wine red, gold glints
    "neon": {"w": (206, 88, 168), "W": (124, 236, 240), "x": (98, 66, 172)},   # city-pop pink, cyan glints, violet
}


def hex_rgb(rgb):
    return "%02x%02x%02x" % rgb


def light_water(img, time):
    """Python twin of the app's WaterTint, for previews."""
    swap = {PALETTE[k]: v for k, v in WATER_LIGHT[time].items()}
    img = img.copy()
    px = img.load()
    for y in range(img.height):
        if y % SIZE < SIZE - 3:
            continue
        for x in range(img.width):
            r, g_, b, a = px[x, y]
            if a == 255 and (r, g_, b) in swap:
                px[x, y] = swap[(r, g_, b)] + (255,)
    return img


# ---------------------------------------------------------------- app icon

ICON_TILE = 20  # pixel-art tile: Pibbo (16x16) with a little sky around him
ICON_SKY = (255, 236, 205)
ICON_SKY_LOW = (255, 216, 178)


def icon_tile():
    """Pibbo chilling in his pool, on a rounded tile."""
    n = ICON_TILE
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    px = img.load()
    for r in range(n):
        for c in range(n):
            px[c, r] = (ICON_SKY if r < 9 else ICON_SKY_LOW) + (255,)
    pool = water([["."] * n for _ in range(16)], 1)  # water rows 13-15 of a 16-row strip
    for r in range(13, 16):
        for c in range(n):
            px[c, r + 2] = PALETTE[pool[r][c % SIZE]] + (255,)
    for c in range(n):
        px[c, n - 2] = PALETTE["x"] + (255,)
        px[c, n - 1] = PALETTE["x"] + (255,)
    img.alpha_composite(to_image(frame_chill(0)), (2, 2))
    sun = [(2, 15), (2, 16), (3, 15), (3, 16), (1, 14), (1, 17), (4, 14), (4, 17)]  # 2x2 sun, 4 sparkles
    for r, c in sun:
        px[c, r] = PALETTE["m"] + (255,)
    # rounded corners: clear a 2-pixel staircase at each corner
    for r, c in [(0, 0), (0, 1), (1, 0)]:
        for rr, cc in [(r, c), (r, n - 1 - c), (n - 1 - r, c), (n - 1 - r, n - 1 - c)]:
            px[cc, rr] = (0, 0, 0, 0)
    return img


def build_icon():
    """AppIcon.icns: the tile on Apple's icon grid (824 of 1024 px), crisp."""
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    tile = icon_tile()

    def render(size):
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        cell = max(1, round(size * 824 / 1024 / ICON_TILE))
        art = tile.resize((ICON_TILE * cell, ICON_TILE * cell), Image.NEAREST)
        if art.width > size:  # tiny sizes: fit the whole tile
            art = tile.resize((size, size), Image.NEAREST)
        canvas.alpha_composite(art, ((size - art.width) // 2, (size - art.height) // 2))
        return canvas

    render(1024).save(ICON_DIR / "AppIcon.png")
    if not shutil.which("iconutil"):
        return
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for base_size in (16, 32, 128, 256, 512):
            render(base_size).save(iconset / f"icon_{base_size}x{base_size}.png")
            render(base_size * 2).save(iconset / f"icon_{base_size}x{base_size}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ICON_DIR / "AppIcon.icns")], check=True)


# ---------------------------------------------------------------- skin

def build_skin():
    SKIN_DIR.mkdir(parents=True, exist_ok=True)
    entries = list(STATES.items()) + list(ACTIONS.items()) + list(TRANSITIONS.items())
    visits = {name: fn() for name, fn in VISITORS.items()}
    max_frames = max(max(n for _, (_, n, _) in entries), GARDEN_STAGES, MEADOW_STAGES, VISIT_WRAP)
    visit_rows = {name: -(-len(fn()[0]) // VISIT_WRAP) for name, fn in VISITORS.items()}
    rows = len(entries) + 1 + len(OUTFITS) * len(entries) + DECOR_ROWS + len(PROPS) + 6 + len(WEATHER_EFFECTS) + sum(visit_rows.values()) + len(DRIFT_SEASONS) + len(SEASON_DECOR) + len(SEASON_MEADOW) + 2 * len(SEASON_GREENS) + len(POT_FLOWER_KINDS) + 6
    sheet = Image.new("RGBA", (SIZE * max_frames, SIZE * rows), (0, 0, 0, 0))
    frames = {}
    for row, (name, (fn, n, _)) in enumerate(entries):
        frames[name] = [to_image(fn(i)) for i in range(n)]
        for i, f in enumerate(frames[name]):
            sheet.paste(f, (i * SIZE, row * SIZE))
    garden_row = len(entries)
    garden = [to_image(garden_stage(s)) for s in range(GARDEN_STAGES)]
    for s, f in enumerate(garden):
        sheet.paste(f, (s * SIZE, garden_row * SIZE))

    # Every clip again per outfit; a clip's outfit row = its row + offset.
    outfit_offsets = {}
    for k, (outfit, hat) in enumerate(OUTFITS.items()):
        offset = garden_row + 1 + k * len(entries)
        outfit_offsets[outfit] = offset
        for row, (name, (fn, n, _)) in enumerate(entries):
            for i in range(n):
                grid = fn(i) if name in NO_OUTFIT else wear(fn(i), hat)
                sheet.paste(to_image(grid), (i * SIZE, (row + offset) * SIZE))

    decor_rows, meadow_decor_rows = {}, {}
    row = garden_row + 1 + len(OUTFITS) * len(entries)
    for table, rows_out, prefix in ((DECOR, decor_rows, "decor"), (MEADOW_DECOR, meadow_decor_rows, "meadowDecor")):
        for key, (fn, n, _) in table.items():
            rows_out[key] = row
            row += 1
            frames[f"{prefix}:{key}"] = [to_image(fn(i)) for i in range(n)]
            for i, f in enumerate(frames[f"{prefix}:{key}"]):
                sheet.paste(f, (i * SIZE, rows_out[key] * SIZE))

    prop_rows = {}
    for k, (name, (fn, n, _)) in enumerate(PROPS.items()):
        prop_rows[name] = garden_row + 1 + len(OUTFITS) * len(entries) + DECOR_ROWS + k
        frames[f"prop:{name}"] = [to_image(fn(i)) for i in range(n)]
        for i, f in enumerate(frames[f"prop:{name}"]):
            sheet.paste(f, (i * SIZE, prop_rows[name] * SIZE))
    meadow_row = garden_row + 1 + len(OUTFITS) * len(entries) + DECOR_ROWS + len(PROPS)
    meadow = [to_image(meadow_stage(s)) for s in range(MEADOW_STAGES)]
    for s, f in enumerate(meadow):
        sheet.paste(f, (s * SIZE, meadow_row * SIZE))
    bottle_row = meadow_row + 1
    frames["bottle"] = [to_image(frame_bottle(i)) for i in range(4)]
    for i, f in enumerate(frames["bottle"]):
        sheet.paste(f, (i * SIZE, bottle_row * SIZE))
    frames["meadow"] = meadow
    star_row = bottle_row + 1
    frames["shootingStar"] = [to_image(frame_shooting_star(i)) for i in range(SHOOTING_STAR_FRAMES)]
    for i, f in enumerate(frames["shootingStar"]):
        sheet.paste(f, (i * SIZE, star_row * SIZE))
    snow_row = star_row + 1
    for cell in range(2):
        sheet.paste(to_image(snow_cover(cell)), (cell * SIZE, snow_row * SIZE))
    weather_rows = {}
    for k, (name, (fn, n, _)) in enumerate(WEATHER_EFFECTS.items()):
        weather_rows[name] = snow_row + 1 + k
        frames[f"weather:{name}"] = [to_image(fn(i)) for i in range(n)]
        for i, f in enumerate(frames[f"weather:{name}"]):
            sheet.paste(f, (i * SIZE, weather_rows[name] * SIZE))
    visitor_rows = {}
    next_row = weather_rows[list(WEATHER_EFFECTS)[-1]] + 1
    for name, (grids, _, _) in visits.items():
        visitor_rows[name] = next_row
        next_row += visit_rows[name]
        frames[f"visitor:{name}"] = [to_image(grid) for grid in grids]
        for i, f in enumerate(frames[f"visitor:{name}"]):
            sheet.paste(f, ((i % VISIT_WRAP) * SIZE, (visitor_rows[name] + i // VISIT_WRAP) * SIZE))
    gift_row = next_row
    sheet.paste(to_image(gift_frame()), (0, gift_row * SIZE))
    frames["gift"] = [to_image(gift_frame())]
    rainbow_row = gift_row + 1
    frames["rainbow"] = rainbow_cells()
    for k, cell in enumerate(frames["rainbow"]):
        sheet.paste(cell, (k * SIZE, rainbow_row * SIZE))
    drift_rows = {}
    for k, season in enumerate(DRIFT_SEASONS):
        drift_rows[season] = rainbow_row + 1 + k
        for i in range(2):
            sheet.paste(to_image(frame_drift(season, i)), (i * SIZE, drift_rows[season] * SIZE))
    season_strip_rows = {}
    row = drift_rows[DRIFT_SEASONS[-1]] + 1
    for season, greens in SEASON_GREENS.items():
        season_strip_rows[season] = (row, row + 1)
        frames[f"garden:{season}"] = [to_image(recolor(garden_stage(s), greens)) for s in range(GARDEN_STAGES)]
        frames[f"meadow:{season}"] = [to_image(recolor(meadow_stage(s), greens)) for s in range(MEADOW_STAGES)]
        for s, f in enumerate(frames[f"garden:{season}"]):
            sheet.paste(f, (s * SIZE, row * SIZE))
        for s, f in enumerate(frames[f"meadow:{season}"]):
            sheet.paste(f, (s * SIZE, (row + 1) * SIZE))
        row += 2
    pot_rows = {}
    for kind in POT_FLOWER_KINDS:  # one row each: plain, autumn, winter
        pot_rows[kind] = row
        frames[f"pot:{kind}"] = [to_image(pot_flower(kind))] + [to_image(recolor(pot_flower(kind), SEASON_GREENS[s])) for s in ("autumn", "winter")]
        for i, f in enumerate(frames[f"pot:{kind}"]):
            sheet.paste(f, (i * SIZE, row * SIZE))
        row += 1
    season_rows, season_meadow_rows = {}, {}
    for table, rows_out, prefix in ((SEASON_DECOR, season_rows, "season"), (SEASON_MEADOW, season_meadow_rows, "seasonMeadow")):
        for key, (fn, n, _) in table.items():
            rows_out[key] = row
            row += 1
            frames[f"{prefix}:{key}"] = [to_image(fn(i)) for i in range(n)]
            for i, f in enumerate(frames[f"{prefix}:{key}"]):
                sheet.paste(f, (i * SIZE, rows_out[key] * SIZE))
    aurora_row = row
    for k, cell_frames in enumerate(aurora_cells()):
        frames[f"aurora:{k}"] = cell_frames
        for i, f in enumerate(cell_frames):
            sheet.paste(f, ((i % 8) * SIZE, (aurora_row + 2 * k + i // 8) * SIZE))
    sheet.save(SKIN_DIR / "sprites.png")

    manifest = {
        "id": "com.tidepool.pibbo",
        "name": "pibbo",
        "author": "tidepool",
        "version": "0.2.0",
        "type": "skin",
        "frameSize": SIZE,
        "states": {},
        "actions": {},
        "garden": {"row": garden_row, "stages": GARDEN_STAGES},
        "meadow": {"row": meadow_row, "stages": MEADOW_STAGES},
        "bottle": {"row": bottle_row, "frames": 4, "fps": 2},
        "shootingStar": {"row": star_row, "frames": SHOOTING_STAR_FRAMES, "fps": 10, "loop": False},
        "aurora": [{"row": aurora_row + 2 * k, "frames": AURORA_FRAMES, "fps": 2, "loop": False, "wrap": 8} for k in range(3)],
        "moonGlint": {"glint": hex_rgb(PALETTE["W"]), "water": hex_rgb(PALETTE["w"])},
        "snowCover": {"row": snow_row, "stages": 2},
        "gift": {"row": gift_row, "stages": 1},
        "rainbow": {"row": rainbow_row, "stages": 3},
        "drift": {season: {"row": drift_rows[season], "frames": 2, "fps": 2} for season in DRIFT_SEASONS},
        "visitors": {name: {"row": visitor_rows[name], "frames": len(grids), "fps": fps, "wrap": VISIT_WRAP, "path": path}
                     for name, (grids, path, fps) in visits.items()},
        "weatherEffects": {name: {"row": weather_rows[name], "frames": n, "fps": fps}
                           for name, (_, n, fps) in WEATHER_EFFECTS.items()},
        "outfits": {name: {"offset": offset} for name, offset in outfit_offsets.items()},
        "poses": {name: pose_of(name) for name in list(STATES) + list(ACTIONS) if name not in NO_POSE},
        "transitions": {},
        "water": {time: {hex_rgb(PALETTE[k]): hex_rgb(v) for k, v in colors.items()}
                  for time, colors in WATER_LIGHT.items()},
        "moodWater": {mood: {hex_rgb(PALETTE[k]): hex_rgb(v) for k, v in colors.items()} for mood, colors in MOOD_WATER.items()},
        "props": {name: {"row": prop_rows[name], "frames": n, "fps": fps}
                  for name, (_, n, fps) in PROPS.items()},
        "decor": {key: {"row": decor_rows[key], "frames": n, "fps": fps} for key, (_, n, fps) in DECOR.items()},
        "meadowDecor": {key: {"row": meadow_decor_rows[key], "frames": n, "fps": fps}
                        for key, (_, n, fps) in MEADOW_DECOR.items()},
        "seasonDecor": {key: {"row": season_rows[key], "frames": n, "fps": fps} for key, (_, n, fps) in SEASON_DECOR.items()},
        "seasonMeadow": {key: {"row": season_meadow_rows[key], "frames": n, "fps": fps}
                         for key, (_, n, fps) in SEASON_MEADOW.items()},
        "seasonGarden": {s: {"row": rows[0], "stages": GARDEN_STAGES} for s, rows in season_strip_rows.items()},
        "potFlowers": {kind: {"row": pot_rows[kind], "stages": 3} for kind in POT_FLOWER_KINDS},
        "seasonMeadowStrip": {s: {"row": rows[1], "stages": MEADOW_STAGES} for s, rows in season_strip_rows.items()},
    }
    for row, (name, (_, n, fps)) in enumerate(entries):
        key = "states" if name in STATES else "actions" if name in ACTIONS else "transitions"
        manifest[key][name] = {"row": row, "frames": n, "fps": fps}
        if name in ONE_SHOT or key == "transitions":
            manifest[key][name]["loop"] = False
        if name in CLIP_BEATS:
            manifest[key][name]["beats"] = CLIP_BEATS[name]
    # After a listening move he goes back to the bob with his headphones on:
    # "move>music" beats the general "@up>music" (headphones going on). Held
    # props go back into the water; aliases of rows already drawn, no new art.
    between = manifest["transitions"]
    listening = ["sway", "sing", "drum", "paddle", "fishing", "tea", "read", "game", "levelup", "conduct", "strum", "whistle", *MORE_MOVES]
    for name in listening:
        between[f"{name}>music"] = dict(between.get(f"{name}>@up", between["sway>music"]))
    (SKIN_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

    write_previews(entries, frames, garden, sheet)


def write_previews(entries, frames, garden, sheet):
    """Animated previews at 6x: every clip plus the garden stages, and every
    transition between two sample clips."""
    items = [(name, frames[name], fps) for name, (_, _, fps) in entries if name not in TRANSITIONS]
    items += [(f"flower {s}", [garden[s]], 1) for s in range(GARDEN_STAGES)]
    for name in PROPS:
        items.append((name, [Image.alpha_composite(garden[-1], f) for f in frames[f"prop:{name}"]], PROPS[name][2]))
    write_gif(items, SKIN_DIR / "preview.gif", 24)

    # The meadow filling up over the months (with the bloomed flower and Pibbo).
    strip = Image.new("RGBA", (MEADOW_STAGES * (SIZE * 3 * 4 + 8) + 8, SIZE * 4 + 16), (247, 242, 232, 255))
    for s in range(MEADOW_STAGES):
        scene = Image.new("RGBA", (SIZE * 3, SIZE))
        scene.alpha_composite(frames["meadow"][s], (0, 0))
        if s == 0:  # a bottle drifting in the channel (drawn under the garden, like the app)
            scene.alpha_composite(frames["bottle"][0], (SIZE, 0))
        scene.alpha_composite(garden[-1], (SIZE, 0))
        scene.alpha_composite(frames["chill"][0], (SIZE * 2, 0))
        strip.alpha_composite(scene.resize((SIZE * 3 * 4, SIZE * 4), Image.NEAREST), (8 + s * (SIZE * 3 * 4 + 8), 8))
    strip.save(SKIN_DIR / "preview-meadow.png")

    # Every visit across the whole pool, as the app plays it.
    visitor_gif(frames, garden)
    holiday_gif(frames, garden)
    season_preview(frames, garden)

    # The tide pool through the day: flower + Pibbo, water coloured per time.
    scene = Image.new("RGBA", (SIZE * 2, SIZE))
    scene.alpha_composite(garden[-1], (0, 0))
    scene.alpha_composite(frames["chill"][0], (SIZE, 0))
    scale, pad = 6, 12
    strip = Image.new("RGBA", (4 * (SIZE * 2 * scale + pad) + pad, SIZE * scale + 2 * pad), (247, 242, 232, 255))
    for k, time in enumerate(["dawn", "day", "dusk", "night"]):
        lit = scene if time not in WATER_LIGHT else light_water(scene, time)
        strip.alpha_composite(lit.resize((SIZE * 2 * scale, SIZE * scale), Image.NEAREST), (pad + k * (SIZE * 2 * scale + pad), pad))
    strip.save(SKIN_DIR / "preview-water.png")

    # Each transition as "from, in-between, to", held a beat on both ends.
    sample = {"@up": "chill", "@low": "hidden", "@peek": "peek", "@under": "submerged", "@back": "backfloat"}
    sequences = []
    for key in TRANSITIONS:
        a, b = (sample.get(side, side) for side in key.split(">"))
        clip = [frames[a][0]] * 4 + frames[key] + [frames[b][0]] * (9 - len(frames[key]))
        sequences.append((key.replace("@", ""), clip, TRANSITION_FPS))
    write_gif(sequences, SKIN_DIR / "preview-transitions.gif", 13, tick=1 / TRANSITION_FPS)
    sheet.resize((sheet.width * 8, sheet.height * 8), Image.NEAREST).save(SKIN_DIR / "sprites@8x.png")


def holiday_gif(frames, garden):
    """preview-holidays.gif: each holiday's decor over the whole pool, Pibbo in his hat."""
    scale, ticks = 5, 16
    keys = list(dict.fromkeys(list(DECOR) + list(MEADOW_DECOR)))
    hats = {name: wear(frame_chill(0), hat) for name, hat in OUTFITS.items()}
    night = (40, 44, 66, 255)
    gif = []
    for t in range(ticks):
        row = Image.new("RGBA", (SIZE * 3 * len(keys) + 4 * (len(keys) - 1), SIZE), (247, 242, 232, 255))
        for k, key in enumerate(keys):
            holiday = key.split("@")[0]
            scene = Image.new("RGBA", (SIZE * 3, SIZE), night if key.endswith("@night") else (247, 242, 232, 255))
            scene.alpha_composite(frames["meadow"][-1], (0, 0))
            scene.alpha_composite(garden[-1], (SIZE, 0))
            for prefix, table, x in (("meadowDecor", MEADOW_DECOR, 0), ("decor", DECOR, SIZE)):
                if key in table:
                    clip = frames[f"{prefix}:{key}"]
                    scene.alpha_composite(clip[(t * table[key][2] // 4) % len(clip)], (x, 0))
            scene.alpha_composite(to_image(hats[holiday]), (SIZE * 2, 0))
            row.alpha_composite(scene, (k * (SIZE * 3 + 4), 0))
        gif.append(row.resize((row.width * scale, SIZE * scale), Image.NEAREST).convert("RGB"))
    gif[0].save(SKIN_DIR / "preview-holidays.gif", save_all=True, append_images=gif[1:], duration=250, loop=0)


def visitor_gif(frames, garden):
    """preview-visitors.gif: each visit in turn over the full pool (meadow, flower, Pibbo)."""
    scale = 5
    reaction = {"friend": "friendpaw"}
    gif = []
    durations = []
    for name, fn in VISITORS.items():
        _, path, fps = fn()
        pet = frames[reaction.get(name, "look")]
        for i, sprite in enumerate(frames[f"visitor:{name}"]):
            scene = Image.new("RGBA", (SIZE * 3, SIZE), (247, 242, 232, 255))
            scene.alpha_composite(frames["meadow"][-1], (0, 0))
            if name == "seagullGift" and i == len(frames[f"visitor:{name}"]) - 1:
                scene.alpha_composite(frames["gift"][0], (0, 0))  # and there it stays
            scene.alpha_composite(garden[-1], (SIZE, 0))
            scene.alpha_composite(pet[i % len(pet)], (SIZE * 2, 0))
            layer = Image.new("RGBA", scene.size)
            x = path[i]
            if x < 0:
                sprite = sprite.crop((-x, 0, SIZE, SIZE))
                x = 0
            layer.paste(sprite, (x, 0))
            scene.alpha_composite(layer)
            gif.append(scene.resize((SIZE * 3 * scale, SIZE * scale), Image.NEAREST).convert("RGB"))
            durations.append(int(1000 / fps))
        durations[-1] += 600  # a pause between visitors
    gif[0].save(SKIN_DIR / "preview-visitors.gif", save_all=True, append_images=gif[1:], duration=durations, loop=0)


def season_preview(frames, garden):
    """preview-seasons.png: the full pool in spring, summer (day, night), autumn and winter."""
    scale, pad = 5, 10
    looks = [("spring", "spring", None), ("summer", "summer", None), ("summer@night", "summer@night", "night"),
             ("autumn", "autumn", None), ("winter", "winter", None)]
    w = SIZE * 3 * scale
    strip = Image.new("RGBA", (len(looks) * (w + pad) + pad, SIZE * scale + 2 * pad), (247, 242, 232, 255))
    for k, (flower_key, meadow_key, light) in enumerate(looks):
        scene = Image.new("RGBA", (SIZE * 3, SIZE), (52, 58, 84, 255) if light else (0, 0, 0, 0))
        base = flower_key.split("@")[0]
        scene.alpha_composite(frames.get(f"meadow:{base}", frames["meadow"])[-1], (0, 0))
        scene.alpha_composite(frames[f"seasonMeadow:{meadow_key}"][0], (0, 0))
        scene.alpha_composite(frames.get(f"garden:{base}", garden)[-1], (SIZE, 0))
        scene.alpha_composite(frames[f"season:{flower_key}"][0], (SIZE, 0))
        scene.alpha_composite(frames["chill"][0], (SIZE * 2, 0))
        if light:
            scene = light_water(scene, light)
        strip.alpha_composite(scene.resize((w, SIZE * scale), Image.NEAREST), (pad + k * (w + pad), pad))
    strip.save(SKIN_DIR / "preview-seasons.png")


def write_gif(items, path, ticks, tick=1 / 12):
    scale, pad, label_h, per_row = 6, 12, 22, 7
    cell = SIZE * scale
    n_rows = (len(items) + per_row - 1) // per_row
    width = per_row * (cell + pad) + pad
    height = n_rows * (cell + label_h + pad) + pad
    try:
        font = ImageFont.load_default(size=13)
    except TypeError:
        font = ImageFont.load_default()
    gif_frames = []
    for t in range(ticks):
        canvas = Image.new("RGBA", (width, height), (247, 242, 232, 255))
        d = ImageDraw.Draw(canvas)
        for k, (name, clip, fps) in enumerate(items):
            sprite = clip[int(t * tick * fps) % len(clip)].resize((cell, cell), Image.NEAREST)
            x = pad + (k % per_row) * (cell + pad)
            y = pad + (k // per_row) * (cell + label_h + pad)
            canvas.alpha_composite(sprite, (x, y))
            tw = d.textlength(name, font=font)
            d.text((x + (cell - tw) / 2, y + cell + 4), name, fill=(90, 70, 55), font=font)
        gif_frames.append(canvas.convert("RGB"))
    gif_frames[0].save(path, save_all=True, append_images=gif_frames[1:], duration=int(tick * 1000), loop=0)


# ---------------------------------------------------------------- games (Game time 🎮)
# One sheet for every game: the window frame around the 160x120 playfield,
# the close button, and each game's art keyed "<game id>.<name>" in games.json.

GAME_W, GAME_H = 160, 120          # playfield, art pixels (Games.Playfield)
CHROME_W = GAME_W + 8              # 1 outline + 2 wood + 1 inner outline, each side
TITLE_H = 13                       # outline row + 12 rows of title bar
CHROME_H = TITLE_H + 1 + GAME_H + 4
PLAYFIELD_X, PLAYFIELD_Y = 4, TITLE_H + 1
WOOD = (214, 176, 126)
WOOD_LIGHT = (234, 204, 158)
WOOD_DARK = (176, 136, 94)
HOVER = (207, 234, 247)  # the menu's hover highlight
GAME_WATER_Y = 101       # top of the water in the Shell Catch background


def game_chrome():
    """The frame: a cream title bar like the speech bubbles, driftwood sides,
    a transparent hole for the playfield, rounded outer corners."""
    img = Image.new("RGBA", (CHROME_W, CHROME_H), (0, 0, 0, 0))
    px = img.load()
    for y in range(CHROME_H):
        for x in range(CHROME_W):
            edge = x in (0, CHROME_W - 1) or y in (0, CHROME_H - 1)
            if edge:
                px[x, y] = TEXT + (255,)
            elif y < TITLE_H:
                px[x, y] = BUBBLE_FILL + (255,)
            else:
                shade = WOOD_LIGHT if (x + y) % 7 == 0 else WOOD_DARK if (x * 3 + y) % 11 == 0 else WOOD
                px[x, y] = shade + (255,)
    # inner outline around the playfield, and the hole itself
    for x in range(PLAYFIELD_X - 1, PLAYFIELD_X + GAME_W + 1):
        px[x, PLAYFIELD_Y - 1] = TEXT + (255,)
        px[x, PLAYFIELD_Y + GAME_H] = TEXT + (255,)
    for y in range(PLAYFIELD_Y - 1, PLAYFIELD_Y + GAME_H + 1):
        px[PLAYFIELD_X - 1, y] = TEXT + (255,)
        px[PLAYFIELD_X + GAME_W, y] = TEXT + (255,)
    for y in range(PLAYFIELD_Y, PLAYFIELD_Y + GAME_H):
        for x in range(PLAYFIELD_X, PLAYFIELD_X + GAME_W):
            px[x, y] = (0, 0, 0, 0)
    # rounded outer corners
    w, h = CHROME_W - 1, CHROME_H - 1
    for cx, cy, dx, dy in ((0, 0, 1, 1), (w, 0, -1, 1), (0, h, 1, -1), (w, h, -1, -1)):
        px[cx, cy] = (0, 0, 0, 0)
        px[cx + dx, cy] = (0, 0, 0, 0)
        px[cx, cy + dy] = (0, 0, 0, 0)
        px[cx + dx, cy + dy] = TEXT + (255,)
    return img


CLOSE = [".........", ".o.....o.", "..o...o..", "...o.o...", "....o....",
         "...o.o...", "..o...o..", ".o.....o.", "........."]


def game_close():
    """Close button: normal, then under the pointer."""
    img = Image.new("RGBA", (18, 9), (0, 0, 0, 0))
    img.alpha_composite(to_image(CLOSE, {"o": TEXT, ".": BUBBLE_FILL}), (0, 0))
    img.alpha_composite(to_image(CLOSE, {"o": TEXT, ".": HOVER}), (9, 0))
    return img


def shellcatch_background():
    """A calm afternoon sea: warm sky, two clouds, the water along the bottom."""
    img = Image.new("RGBA", (GAME_W, GAME_H), (0, 0, 0, 255))
    px = img.load()
    sky = [(255, 240, 214), (255, 232, 200), (255, 222, 186), (252, 212, 176)]
    for y in range(GAME_H):
        for x in range(GAME_W):
            if y < GAME_WATER_Y:
                band = min(y * len(sky) // GAME_WATER_Y, len(sky) - 1)
                # dither the band edges a little
                if band + 1 < len(sky) and (y * len(sky)) % GAME_WATER_Y > GAME_WATER_Y - 6 and (x + y) % 2 == 0:
                    band += 1
                px[x, y] = sky[band] + (255,)
            elif y == GAME_WATER_Y:
                px[x, y] = PALETTE["W"] + (255,) if (x // 3) % 4 != 3 else PALETTE["w"] + (255,)
            elif y < GAME_WATER_Y + 7:
                glint = (x * 7 + y * 13) % 23 == 0
                px[x, y] = (PALETTE["W"] if glint else PALETTE["w"]) + (255,)
            else:
                glint = (x * 5 + y * 11) % 29 == 0
                px[x, y] = (PALETTE["w"] if glint else PALETTE["x"]) + (255,)
    cloud = ["....XXX.....", "..XXXXXXX...", ".XXXXXXXXXX.", "XXXXXXXXXXXX"]
    for left, top in ((22, 18), (112, 30)):
        img.alpha_composite(to_image(cloud, {"X": (255, 250, 240)}), (left, top))
    sun = ["..mmm..", ".mmmmm.", "mmmmmmm", "mmmmmmm", "mmmmmmm", ".mmmmm.", "..mmm.."]
    img.alpha_composite(to_image(sun, {"m": (255, 214, 120)}), (126, 20))
    return img


def shellcatch_pibbo(i):
    """Pibbo on his back, bobbing a pixel (16x8; no water: the background has it)."""
    g = [["."] * SIZE for _ in range(8)]
    stamp(g, 1 + [0, 0, 1, 1][i], 0, BACK_BODY)
    return g


# Shell Catch's falling things and effects, 12x12, two frames each (a little
# wobble), keys of PALETTE plus a few of their own.
CATCH_PALETTE = dict(PALETTE, **{
    "J": (236, 160, 200),   # jellyfish
    "j": (200, 116, 170),   # jellyfish dark
    "P": (255, 214, 236),   # jellyfish shine
    "O": (244, 150, 76),    # starfish
    "N": (96, 156, 206),    # little fish
})

CATCH_ART = {
    "shell": [
        [
            "............",
            ".....oo.....",
            "....osso....",
            "...osSsSo...",
            "..osSsSsSo..",
            ".osSsSsSsSo.",
            ".oSsSsSsSso.",
            "oSsSsSsSsSso",
            ".oooooooooo.",
            "....oSSo....",
            ".....oo.....",
            "............",
        ],
    ],
    "starfish": [
        [
            ".....oo.....",
            ".....oOo....",
            "....oOOo....",
            "oooooOOooooo",
            "oOOOOOOOOOOo",
            ".ooOOmOOOoo.",
            "...oOOOOo...",
            "...oOOOOo...",
            "..oOOooOOo..",
            "..oOo..oOo..",
            ".ooo....ooo.",
            "............",
        ],
    ],
    "fish": [
        [
            "............",
            "............",
            "....oooo....",
            "..ooNNNNo..o",
            ".oNNNNNNNooo",
            "oNeNNNNNNNNo",
            "oNNNNNNNNooo",
            ".oyNNNNNo..o",
            "..ooooooo...",
            "............",
            "............",
            "............",
        ],
    ],
    "jelly": [
        [
            "............",
            "...oooooo...",
            "..oJPJJJJo..",
            ".oJPJJJJJJo.",
            ".oJJeJJeJJo.",
            ".ojjjjjjjjo.",
            "..o.j..j.o..",
            "...j.j..j...",
            "..j..j.j....",
            "...j..j..j..",
            "............",
            "............",
        ],
    ],
    "sparkle": [
        [
            "............",
            "............",
            ".....m......",
            ".....m......",
            "...mmXmm....",
            ".....m......",
            ".....m...m..",
            ".........m..",
            "..m....mmXmm",
            ".........m..",
            "............",
            "............",
        ],
        [
            ".....m......",
            "............",
            ".....X......",
            ".m.......m..",
            "............",
            "...m........",
            "........m...",
            "............",
            "..X.........",
            "...........m",
            ".........X..",
            "............",
        ],
    ],
    "splash": [
        [
            "............",
            "............",
            "............",
            "............",
            "............",
            "............",
            "............",
            "............",
            ".....XX.....",
            "....XWWX....",
            "...XX..XX...",
            "............",
        ],
        [
            "............",
            "............",
            "............",
            "............",
            "............",
            ".....X......",
            "..X..X..X...",
            "...X.X.X....",
            "..X.XXX.X...",
            ".XX.....XX..",
            "............",
            "............",
        ],
        [
            "............",
            "............",
            "............",
            "............",
            "..X......X..",
            "............",
            ".X........X.",
            "............",
            "X..........X",
            "............",
            "............",
            "............",
        ],
    ],
    # little stars circling over a dizzy Pibbo's head
    "dizzy": [
        ["............", "............", "............", "............", "............", "............",
         "............", "..m......X..", ".mmm........", "..m....m....", "......mmm...", ".......m...."],
        ["............", "............", "............", "............", "............", "............",
         "............", "....m.......", "...mmm...m..", "....m...mmm.", ".X.......m..", "............"],
        ["............", "............", "............", "............", "............", "............",
         "............", ".......m....", "......mmm...", ".m.....m....", "mmm.....X...", ".m.........."],
        ["............", "............", "............", "............", "............", "............",
         "............", ".........m..", "..X.....mmm.", ".........m..", "..m.........", ".mmm........"],
    ],
}


# Bubble Pop: bubbles 12x12 (a light rim, a glint that shimmers between two
# frames), some carrying a shell or a fish, a rainbow one, and the pop.
BUBBLE_RIM = [
    "....wwww....",
    "..ww....ww..",
    ".w........w.",
    ".w.........w",
    "w..........w",
    "w..........w",
    "w..........w",
    "w..........w",
    ".w........w.",
    ".w........w.",
    "..ww....ww..",
    "....wwww....",
]


def bubble_frames(kind):
    frames = []
    for i in range(2):
        g = [list(row) for row in BUBBLE_RIM]
        if kind == "small":  # a smaller bubble in the same cell
            g = [list("............") for _ in range(12)]
            small = ["..wwww..", ".w....w.", "w......w", "w......w", "w.....uw", "w....u.w", ".w....w.", "..wwww.."]
            for r, row in enumerate(small):
                for c, ch in enumerate(row):
                    if ch != ".":
                        g[r + 2][c + 2] = ch
            g[4][4 + i] = "X"
        else:
            glint = [(2, 3), (3, 2)] if i == 0 else [(2, 4), (3, 3)]
            for r, c in glint:
                g[r][c] = "X"
            for r, c in [(8, 9), (9, 8), (7, 10)]:  # a soft reflection low on the far side
                g[r][c] = "u"
        if kind == "shell":
            for r, row in enumerate(["..o..", ".oso.", "osSso", "ooooo"]):
                for c, ch in enumerate(row):
                    if ch != ".":
                        g[r + 5][c + 4] = ch
        elif kind == "fish":
            for r, row in enumerate([".NNN.N", "NeNNNN", ".NNN.N"]):
                for c, ch in enumerate(row):
                    if ch != ".":
                        g[r + 5][c + 3] = ch
        elif kind == "rainbow":
            colors = ["M", "Y", "m", "k", "h", "F"]
            ring = [(r, c) for r, row in enumerate(BUBBLE_RIM) for c, ch in enumerate(row) if ch == "w"]
            for k, (r, c) in enumerate(sorted(ring, key=lambda p: (p[1], p[0]))):
                g[r][c] = colors[(k // 3 + i) % len(colors)]
        frames.append(["".join(row) for row in g])
    return frames


BUBBLE_POP = [
    ["............", "....w..w....", "..w......w..", "............", ".w........w.", "............",
     "............", ".w........w.", "............", "..w......w..", "....w..w....", "............"],
    ["...w....w...", "............", "w..........w", "............", "............", "............",
     "............", "............", "............", "w..........w", "............", "...w....w..."],
    ["............", "............", "............", "............", ".....X......", "............",
     "...X....X...", "............", "......X.....", "............", "............", "............"],
]


def catch_frames(name):
    if name == "golden":  # the shell in gold, with a glint that winks
        base = CATCH_ART["shell"][0]
        gold = [row.replace("s", "y").replace("S", "Y") for row in base]
        wink = [row for row in gold]
        wink[2] = wink[2][:5] + "X" + wink[2][6:]
        return [to_image(f, CATCH_PALETTE) for f in (gold, wink)]
    frames = CATCH_ART[name]
    if len(frames) == 1:  # a gentle wobble: the second frame shifted a pixel
        base = frames[0]
        frames = [base, ["." + row[:-1] for row in base]]
    return [to_image(f, CATCH_PALETTE) for f in frames]


# ---------------------------------------------------------------- Pibbo's garden (v2.3)
# A little seaside plot with six patches of soil, six kinds of flowers in five
# stages (seed, sprout, leaves, bud, bloom), seed packets, Pibbo on land.

GARDEN_PALETTE = dict(CATCH_PALETTE, **{
    "1": (150, 198, 118),  # grass
    "2": (124, 172, 98),   # grass, darker
    "3": (236, 214, 166),  # sand
    "4": (126, 84, 54),    # soil
    "5": (98, 62, 40),     # soil, darker
    "6": (78, 50, 34),     # wet soil
    "7": (60, 38, 26),     # wet soil, darker
    "8": (156, 120, 196),  # lavender
    "9": (120, 88, 168),   # lavender, darker
    "0": (110, 150, 214),  # bluebell
})

FLOWER_COLORS = {  # kind -> (main, dark, centre)
    "tulip": ("f", "F", "F"),
    "daisy": ("X", "W", "m"),
    "sunflower": ("m", "Y", "D"),
    "lavender": ("8", "9", "8"),
    "poppy": ("M", "Q", "q"),
    "bluebell": ("0", "h", "0"),
    # v2.6
    "rose": ("M", "Q", "Q"),
    "daffodil": ("m", "Y", "Y"),
    "snowdrop": ("W", "z", "k"),
    "cosmos": ("c", "F", "m"),
    "marigold": ("L", "E", "j"),
    "forgetmenot": ("z", "h", "m"),
}


# Garden life (v2.5): must match Games/GardenGame.swift (pond, pads, birdbath).
GARDEN_POND = (72, 110)          # centre of the pond
GARDEN_PADS = [(61, 102), (77, 105)]  # top-left of the frog sitting on each pad (pad drawn under its feet)
GARDEN_BIRDBATH = (104, 102)     # top-left of the birdbath
GARDEN_FROG = [
    [".kk..kk.", "kek..kek", "kkkkkkkk", "kKkkkkKk", "kkKKKKkk", "K.K..K.K"],          # sitting
    [".kk..kk.", "kek..kek", "kkkkkkkk", "kKkkkkKk", "kkuuuukk", "K.KuuK.K"],          # croaking
    [".kk..kk.", "kek..kek", "kkkkkkkk", ".kKkkKk.", "K.k..k.K", "K......K"],          # hopping
]
GARDEN_ROBIN = [
    [".DD....", "meDD...", ".DMDDD.", ".DMMDDD", "..m.m.."],   # sitting on the rim
    [".......", ".DD....", "meDDDD.", ".DMMDDD", "..m.m.."],   # dipping its beak
    ["...D..D", "....DD.", "meDDDD.", ".DMD...", "......."],   # flying, wings up
    [".......", ".......", "meDDDD.", ".DMDD..", "..D..D."],   # flying, wings down
]
GARDEN_SNAIL = [
    ["..LLL..U", ".LEELL.U", ".LELEL.U", ".LLLLLUU", "UUUUUUUU"],
    ["..LLL..U", ".LEELLU.", ".LELELU.", ".LLLLLUU", "UUUUUUU."],
]


GARDEN_SEASON_GREENS = {  # v2.6: grass, tree and bushes by season (summer: as drawn)
    "spring": {},
    "autumn": {"k": "a", "K": "E"},
    "winter": {"k": "i", "K": "I"},
}
WINTER_GRASS = ((214, 222, 214), (196, 206, 200))  # grass under a thin snow


def garden_background(season=None):
    """Sky, a strip of sea, sand, a little fence, the shed, a stone path,
    bushes and wildflowers on the grass. Clouds and glints are sprites (they move).
    v2.6: dressed for the season (blossom, turning leaves, snow)."""
    img = Image.new("RGBA", (GAME_W, GAME_H), (0, 0, 0, 255))
    px = img.load()
    sky = [(214, 236, 248), (200, 228, 244), (188, 220, 240)]
    greens = GARDEN_SEASON_GREENS.get(season, {})

    def leafy(rows):
        return [r.translate(str.maketrans(greens)) for r in rows] if greens else rows
    for y in range(GAME_H):
        for x in range(GAME_W):
            if y < 30:
                c = sky[min(y * 3 // 30, 2)]
            elif y < 39:
                c = PALETTE["W"] if y == 30 and (x // 3) % 4 == 0 else PALETTE["w"] if y < 34 else PALETTE["x"]
            elif y < 44:
                c = GARDEN_PALETTE["3"]
            else:
                c = GARDEN_PALETTE["2"] if (x * 5 + y * 3) % 17 == 0 else GARDEN_PALETTE["1"]
                if season == "winter":
                    c = WINTER_GRASS[1] if (x * 5 + y * 3) % 17 == 0 else WINTER_GRASS[0]
                elif season == "autumn" and (x * 5 + y * 3) % 17 == 0:
                    c = (196, 168, 96)
            px[x, y] = c + (255,)
    # the fence between the sand and the grass
    for x in range(0, GAME_W):
        for y in (45, 48):
            px[x, y] = GARDEN_PALETTE["U"] + (255,)
        px[x, y + 1] = PALETTE["D"] + (255,)
    for x in range(2, GAME_W, 10):
        for y in range(42, 51):
            px[x, y] = GARDEN_PALETTE["U"] + (255,)
            px[x + 1, y] = PALETTE["D"] + (255,)
    # a border of little flowers along the fence
    for i, x in enumerate(range(4, GAME_W - 24, 6)):
        c = "fXm8"[i % 4]
        for (dy, dx, ch) in ((51, 0, "k"), (52, 1, "K"), (50, 1, c), (51, 1, c), (51, 2, c), (52, 0, "k")):
            px[x + dx, dy] = GARDEN_PALETTE[ch] + (255,)
    # a gravel path between the two rows of beds
    for y in range(75, 80):
        for x in range(0, GAME_W):
            edge = y in (75, 79)
            c = "2" if edge and (x % 3 == 0) else "3"
            if not edge and (x * 7 + y * 5) % 13 == 0:
                c = "r"
            px[x, y] = GARDEN_PALETTE[c] + (255,)
    # a little tree on the left
    tree = [
        "....kkkk....",
        "..kkkkKkkk..",
        ".kkKkkkkkKk.",
        "kkkkkkKkkkkk",
        "kKkkMkkkkKkk",
        ".kkkkkkMkkk.",
        "..kkKkkkkk..",
        "....kDDk....",
        ".....DD.....",
        ".....DD.....",
        "....DDDD....",
    ]
    if season == "spring":  # in blossom
        tree = ["".join("f" if ch == "M" or (ch == "k" and (i * 3 + n) % 4 == 0) else ch for i, ch in enumerate(row))
                for n, row in enumerate(tree)]
    elif season == "winter":  # bare branches with snow on them
        tree = ["....X..X....", "..XD.DD.DX..", ".X.D.DD.D.X.", "..D..DD..D..", "...D.DD.D...", "....DDDD....",
                ".....DD.....", "....DDDD....", ".....DD.....", ".....DD.....", "....DDDD...."]
    img.alpha_composite(to_image(leafy(tree), GARDEN_PALETTE), (0, 46))
    # the shed, top right, with a watering can beside it
    shed = [
        ".......MMMM.......",
        ".....MMMMMMMM.....",
        "...MMMMMMMMMMMM...",
        ".MMMMMMMMMMMMMMMM.",
        "MMMMMMMMMMMMMMMMMM",
        ".oUUUUUUUUUUUUUUo.",
        ".oUzzzUUUUUoooUUo.",
        ".oUzXzUUUUUoDDoUo.",
        ".oUzzzUUUUUoDDoUo.",
        ".oUUUUUUUUUoDmoUo.",
        ".oUUUUUUUUUoDDoUo.",
        ".oooooooooooooooo.",
    ]
    if season == "winter":  # snow on the roof
        shed = [r.replace("M", "X") if n < 3 else r for n, r in enumerate(shed)]
    img.alpha_composite(to_image(shed, GARDEN_PALETTE), (141, 37))
    img.alpha_composite(to_image(["..GG.", ".g..g", "gggg.", "gggg."], GARDEN_PALETTE), (134, 45))
    # bushes at the right edge
    bush = ["...kkkk...", ".kkkKkkkk.", "kkkkkkKkkk", "kKkkfkkkkk", "kkkkkkkKkk", ".kkKkkkkk."]
    img.alpha_composite(to_image(leafy(bush), GARDEN_PALETTE), (150, 84))
    img.alpha_composite(to_image(leafy([r.replace("f", "M") for r in bush]), GARDEN_PALETTE), (146, 108))
    # a little pond with two lily pads (v2.5; the frog is a sprite)
    for y in range(GARDEN_POND[1] - 7, GARDEN_POND[1] + 8):
        for x in range(GARDEN_POND[0] - 17, GARDEN_POND[0] + 18):
            d = ((x - GARDEN_POND[0]) / 16) ** 2 + ((y - GARDEN_POND[1]) / 6.5) ** 2
            if d <= 0.8:
                c = "W" if (x * 7 + y * 3) % 19 == 0 else "w" if y < GARDEN_POND[1] + 2 else "x"
                px[x, y] = PALETTE[c] + (255,)
            elif d <= 1.05:
                px[x, y] = GARDEN_PALETTE["r" if (x + y) % 3 else "R"] + (255,)
    for (x, y) in GARDEN_PADS:
        img.alpha_composite(to_image([".KKKKKK.", "KKKkKKKK", ".KKKKKK."], GARDEN_PALETTE), (x, y + 5))
    # a stone birdbath (the robin that visits is a sprite)
    birdbath = [".rrrrrrrrrr.", "rwwwWwwwwwwr", ".RRRRRRRRRR.", "....rRRr....", ".....rR.....",
                ".....rR.....", ".....rR.....", ".....rR.....", "....rrRR....", "...RRRRRR..."]
    img.alpha_composite(to_image(birdbath, GARDEN_PALETTE), GARDEN_BIRDBATH)
    # clusters of wildflowers away from the beds and the path
    for (x, y, c) in ((50, 58, "f"), (98, 56, "X"), (140, 66, "m"), (10, 66, "8"), (50, 86, "X"), (100, 88, "f"),
                      (142, 100, "m"), (98, 112, "8"), (12, 108, "X"), (124, 114, "f"), (12, 88, "m")):
        for dx, dy in ((0, 0), (2, 1), (1, -1)):
            px[x + dx, y + dy] = GARDEN_PALETTE[c] + (255,)
        px[x + 1, y + 1] = GARDEN_PALETTE["K"] + (255,)
    if season == "winter":  # snow along the fence rail and on the posts; the pond iced over
        for x in range(0, GAME_W):
            px[x, 44] = PALETTE["X"] + (255,)
        for x in range(2, GAME_W, 10):
            px[x, 41] = PALETTE["X"] + (255,)
            px[x + 1, 41] = PALETTE["X"] + (255,)
        for y in range(GARDEN_POND[1] - 7, GARDEN_POND[1] + 8):
            for x in range(GARDEN_POND[0] - 17, GARDEN_POND[0] + 18):
                if px[x, y][:3] in (PALETTE["w"], PALETTE["x"], PALETTE["W"]):
                    px[x, y] = ((220, 236, 244) if (x + y) % 9 else (250, 250, 255)) + (255,)
    elif season == "autumn":  # fallen leaves on the grass
        for (x, y) in ((30, 56), (58, 62), (120, 58), (8, 96), (40, 112), (92, 100), (132, 106), (110, 84), (64, 88)):
            px[x, y] = PALETTE["L"] + (255,)
            px[x + 1, y] = PALETTE["a"] + (255,)
            px[x, y + 1] = PALETTE["E"] + (255,)
    return img


def garden_tint(kind):
    """The light of the hour laid over the garden (v2.6): a soft pink with a
    low mist at dawn, gold at dusk, deep blue at night."""
    img = Image.new("RGBA", (GAME_W, GAME_H), (0, 0, 0, 0))
    px = img.load()
    for y in range(GAME_H):
        for x in range(GAME_W):
            if kind == "dawn":
                mist = 60 if 52 <= y <= 70 and (x // 4 + y) % 3 else 0
                px[x, y] = (255, 214, 224, 46 + mist // 2) if not mist else (255, 248, 250, 70)
            elif kind == "dusk":
                px[x, y] = (255, 150, 70, 62 if y < 30 else 48)
            else:
                px[x, y] = (18, 26, 74, 128 if y < 30 else 110)
    return img


def garden_soil(wet):
    """A raised bed: wooden planks round the soil."""
    a, b = ("6", "7") if wet else ("4", "5")
    rows = []
    for r in range(8):
        if r == 0:
            rows.append("U" * 24)
        elif r == 7:
            rows.append("D" * 24)
        else:
            rows.append("D" + "".join(b if (c * 3 + r * 5) % 7 == 0 else a for c in range(22)) + "D")
    return to_image(rows, GARDEN_PALETTE)


def garden_butterfly(color, open_):
    rows = [f"{color}{color}.{color}{color}", f"{color}{color}q{color}{color}", f".{color}q{color}.", "..q.."] if open_ else \
           ["..q..", f".{color}q{color}.", f".{color}q{color}.", "..q.."]
    return to_image(rows, GARDEN_PALETTE)


def garden_plant(kind, stage):
    """16x16; the base sits on the soil at rows 12-13 (drawn 12 px above the soil's top)."""
    main, dark, centre = FLOWER_COLORS[kind]
    g = [["."] * 16 for _ in range(16)]
    if stage == 0:  # a mound with seeds
        put(g, [(13, 5), (13, 6), (13, 7), (13, 8), (13, 9), (13, 10), (12, 6), (12, 7), (12, 8), (12, 9)], "3")  # a little mound
        put(g, [(12, 7), (13, 9)], "D")  # seeds peeking out
        put(g, [(11, 8)], "k")
        return to_image(g, GARDEN_PALETTE)
    tall = 2 if kind == "sunflower" else 0
    top = {1: 10, 2: 7, 3: 5, 4: 4}[stage] - (tall if stage >= 2 else 0)
    put(g, [(r, 8) for r in range(top, 14)], "K")  # stem
    if stage == 1:
        put(g, [(top, 7), (top, 9)], "k")
    else:
        leaf = top + 3
        put(g, [(leaf, 6), (leaf, 7), (leaf + 2, 9), (leaf + 2, 10)], "k")
        put(g, [(leaf + 1, 6), (leaf + 3, 10)], "K")
    if stage == 3:  # a closed bud in the flower's colour
        put(g, [(top - 1, 8), (top - 2, 8)], main)
        put(g, [(top - 1, 7), (top - 1, 9)], "K")
    if stage == 4:
        t = top - 1
        if kind == "tulip":
            stamp(g, t - 3, 6, ["f.f.f", "fffff", "FfffF", ".FfF."])
        elif kind == "daisy":
            stamp(g, t - 3, 6, [".X.X.", "XXmXX", ".XmX.", "X.X.X"])
        elif kind == "sunflower":
            stamp(g, 0, 5, [".mmmmm.", "mmDDDmm", "mDDDDDm", "mmDDDmm", ".mmmmm."])
        elif kind == "lavender":  # three purple spikes
            for c, h in ((8, 5), (6, 3), (10, 3)):
                for r in range(t - h + 1, t + 1):
                    put(g, [(r, c)], "8" if (r + c) % 2 else "9")
            put(g, [(t + 1, 6), (t + 1, 10), (t + 2, 7), (t + 2, 9)], "K")
        elif kind == "poppy":
            stamp(g, t - 3, 6, [".MMM.", "MMqMM", "MqqqM", ".MMM."])
        elif kind == "bluebell":  # the stem arches over, bells hanging from it
            put(g, [(t - 1, 8), (t - 2, 9), (t - 2, 10), (t - 1, 11)], "K")
            for r, c in ((t - 1, 9), (t, 11), (t, 7)):
                stamp(g, r + 1, c - 1, ["000", "0h0"])
        elif kind == "rose":  # a spiral of red petals
            stamp(g, t - 3, 6, [".MMM.", "MQMMM", "MMQQM", ".MMM."])
            put(g, [(t + 1, 9), (t + 2, 10)], "k")
        elif kind == "daffodil":  # yellow petals round an orange trumpet
            stamp(g, t - 3, 6, ["m.m.m", ".mYm.", "mYYYm", ".mmm."])
        elif kind == "snowdrop":  # nodding white bells
            put(g, [(t - 1, 8), (t - 2, 9), (t - 1, 10)], "K")
            stamp(g, t, 9, ["XWX", ".X.", "..."])
            stamp(g, t - 1, 5, [".k.", "XWX", ".X."])
        elif kind == "cosmos":  # a ring of pink petals
            stamp(g, t - 3, 6, ["c.c.c", ".cmc.", "cmmmc", ".cFc."])
        elif kind == "marigold":  # a round orange pompom
            stamp(g, t - 3, 6, [".LEL.", "LELEL", "ELjLE", ".LEL."])
        elif kind == "forgetmenot":  # little sky-blue clusters
            stamp(g, t - 2, 5, [".z...z.", "zmz.zmz", ".z.z.z.", "...zmz.", "....z.."])
    return to_image(g, GARDEN_PALETTE)


def garden_seed_packet(kind):
    main, dark, centre = FLOWER_COLORS[kind]
    rows = ["oooooooooooo", "o" + main * 10 + "o", "o" + dark * 10 + "o", "oXXXXXXXXXXo",
            "oXXXX" + main * 2 + "XXXXo", "oXXX" + main + centre * 2 + main + "XXXo", "oXXXX" + main * 2 + "XXXXo",
            "oXXXXXKXXXXo", "oXXXXkKXXXXo", "oXXXXXKkXXXo", "oXXXXXXXXXXo", "oooooooooooo"]
    return to_image(rows, GARDEN_PALETTE)


def garden_panel(rows=1):
    """The seed picker: a cream panel like the speech bubbles, a title line
    on top (Games/SeedPicker: 6 packets of 14 px per row, 13 px title)."""
    w, h = 6 * 14 + 4, 13 + rows * 14 + 3
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    for y in range(h):
        for x in range(w):
            corner = (x in (0, w - 1) and y in (0, h - 1))
            if corner:
                continue
            edge = x in (0, w - 1) or y in (0, h - 1)
            px[x, y] = (TEXT if edge else BUBBLE_FILL) + (255,)
    for x in range(3, w - 3):  # a soft line under the title
        if x % 2 == 0:
            px[x, 12] = (226, 214, 190, 255)
    return img


GARDEN_ARROWS = [["....o", "...oo", "..ooo", ".oooo", "..ooo", "...oo", "....o"],
                 ["o....", "oo...", "ooo..", "oooo.", "ooo..", "oo...", "o...."]]


def garden_pibbo(i):
    """Pibbo on land: 0-1 idle, 2-3 walking, 4-5 watering, 6 holding a flower."""
    g = base()
    remove_shell(g)
    eyes(g, "closed" if i == 1 else "lazy")
    for r in range(13, 16):
        g[r] = list("................")
    feet = [[(13, 5), (13, 10)], [(13, 5), (13, 10)], [(13, 4), (13, 10)], [(13, 5), (13, 11)]]
    put(g, [(12, c) for c in range(3, 13)], "b")
    put(g, [(12, 2), (12, 13)], "o")
    put(g, feet[i] if i < 4 else feet[0], "p")
    if i in (2, 3):
        g = shift(g, 1) if i == 3 else g
    if i in (4, 5):
        stamp(g, 7, 11, ["..GG.", ".g..g", "gggg.", "gggg."])
        put(g, [(9, 10)], "p")
        put(g, [(8, 15), (10, 15)] if i == 4 else [(9, 15), (11, 15)], "w")
    if i == 6:
        put(g, [(r, 12) for r in range(4, 10)], "K")
        stamp(g, 1, 11, ["f.f", "fmf", ".f."])
        put(g, [(9, 11)], "p")
    return to_image(g, GARDEN_PALETTE)


def garden_pibbo_scarf(i):
    """Winter: Pibbo in the garden with a red scarf (v2.6)."""
    img = garden_pibbo(i)
    px = img.load()
    dy = 1 if i == 3 else 0
    for x in range(4, 12):
        px[x, 8 + dy] = PALETTE["M"] + (255,)
    for y in (9, 10):
        px[11, y + dy] = PALETTE["M"] + (255,)
    px[12, 10 + dy] = PALETTE["Q"] + (255,)
    return img


def garden_items():
    """(name, [frames]) for the garden, in sheet order."""
    items = [("background", [garden_background()]), ("soil", [garden_soil(False), garden_soil(True)]),
             ("panel1", [garden_panel(1)]), ("panel2", [garden_panel(2)]),
             ("arrows", [to_image(a, {"o": TEXT}) for a in GARDEN_ARROWS]), ("pibbo", [garden_pibbo(i) for i in range(7)]),
             ("seeds", [garden_seed_packet(k) for k in FLOWER_COLORS])]
    items += [(kind, [garden_plant(kind, s) for s in range(5)]) for kind in FLOWER_COLORS]
    items += [("rain", [to_image(["w", "w", "W"], GARDEN_PALETTE)]), ("snow", [to_image(["XX", "XX"], GARDEN_PALETTE)])]
    items += [("butterfly", [garden_butterfly("f", True), garden_butterfly("f", False),
                             garden_butterfly("m", True), garden_butterfly("m", False)]),
              ("cloud", [to_image(["...XXX....", ".XXXXXXX..", "XXXXXXXXXX"], {"X": (250, 252, 255)})]),
              ("glint", [to_image([".W.", "WXW", ".W."], GARDEN_PALETTE), to_image(["...", ".W.", "..."], GARDEN_PALETTE)])]
    # garden life (v2.5): a frog on the lily pads, a robin at the birdbath, a snail on the path
    items += [("frog", [to_image(f, GARDEN_PALETTE) for f in GARDEN_FROG]),
              ("robin", [to_image(f, GARDEN_PALETTE) for f in GARDEN_ROBIN]),
              ("snail", [to_image(f, GARDEN_PALETTE) for f in GARDEN_SNAIL]),
              ("ripple", [to_image([".WWWWWW.", "W......W"], GARDEN_PALETTE), to_image(["W.WWWW.W", "........"], GARDEN_PALETTE)])]
    # v2.6: the garden by season and hour
    items += [("backgroundSpring", [garden_background("spring")]), ("backgroundAutumn", [garden_background("autumn")]),
              ("backgroundWinter", [garden_background("winter")]),
              ("tint", [garden_tint(k) for k in ("dawn", "dusk", "night")]),
              ("pibboScarf", [garden_pibbo_scarf(i) for i in range(7)]),
              ("star", [to_image([".X.", "XmX", ".X."], GARDEN_PALETTE), to_image(["...", ".X.", "..."], GARDEN_PALETTE)]),
              ("lantern", [to_image([".Y.Y.", "YoooY", ".oyo.", "Yoyo.", ".ooo.", "Y...Y"], GARDEN_PALETTE),
                           to_image(["..Y..", ".ooo.", "YoyoY", ".oyo.", ".ooo.", "..Y.."], GARDEN_PALETTE)]),
              ("firefly", [to_image(["y"], GARDEN_PALETTE)]),
              ("leaf", [to_image(["LL.", ".La"], PALETTE), to_image([".L.", "LaL"], PALETTE)])]
    return items


# ---- Kelp Hop 🌿 (v2.5): Pibbo swims along and hops over driftwood and kelp

KELP_PIBBO = [
    # swimming, paws paddling (18x11, facing right)
    ["...........oooo...", "..........obbbbo..", ".........obbebblo.", ".........obbblllno", ".........obbcllo..",
     "..oooooooobbbllo..", ".obbbbbbbbbbbbo...", "obbbbbbbbbbbbbo...", "dobbbbbbbbbbbo....", ".dopp.ooooo.ppo...",
     "..W.........W....."],
    ["...........oooo...", "..........obbbbo..", ".........obbebblo.", ".........obbblllno", ".........obbcllo..",
     "..oooooooobbbllo..", ".obbbbbbbbbbbbo...", "obbbbbbbbbbbbbo...", "dobbbbbbbbbbbo....", ".do.ppooooopp.o...",
     "W.........W......."],
    # hopping: stretched out, paws tucked, eyes shut with joy
    ["...........oooo...", "..........obbbbo..", ".........obebebllo", ".........obbblllno", ".........obbcllo..",
     "..oooooooobbbllo..", ".obbbbbbbbbbbbbo..", "dobbbbbbbbbbbbo...", ".oobbbbbbbbbbo....", "...oppooooppo.....",
     ".................."],
]
KELP_LOG = [
    [".oooooooooooooo.", "oUUUUDUUUUUUDUoo", "oUDUUUUUUDUUUoDo", "oUUUUUUDUUUUUoDo", ".oooooooooooooo.", "................"],
    ["................", ".oooooooooooooo.", "oUUUUDUUUUUUDUoo", "oUDUUUUUUDUUUoDo", "oUUUUUUDUUUUUoDo", ".oooooooooooooo."],
]
KELP_CLUMP = [
    ["....k.......", "...kk...k...", "...k...kk...", "..kK...k..k.", "..kK..kK.kk.", "..Kk..kK.k..",
     ".kK..kKk.Kk.", ".kK..Kk..K..", "..K.kK..kK..", "..KkK..kK...", "...KK.kKk...", "...KKkKK....",
     "...KKKKK....", "....KKK....."],
    [".....k......", "....kk..k...", "...kk...kk..", "...kK..kk..k", "..kK..kK..k.", "..Kk.kK..kK.",
     ".kK..Kk..K..", ".kK.kKk.kK..", "..K.kK..kK..", "..KkK..kK...", "...KK.kKk...", "...KKkKK....",
     "...KKKKK....", "....KKK....."],
]
KELP_FOAM = [["WWWW.WW."], ["WW.WWW.."]]


def kelphop_items():
    """name -> frames (images), for Kelp Hop's own art."""
    return [
        ("pibbo", [to_image(f) for f in KELP_PIBBO]),
        ("log", [to_image(f) for f in KELP_LOG]),
        ("kelp", [to_image(f) for f in KELP_CLUMP]),
        ("foam", [to_image(f) for f in KELP_FOAM]),
    ]


# ---- Pebble Stack 🪨 (v2.6): drop pebbles onto a stack on a rock in the sea

PEBBLE_TINTS = [("r", "R", "X"), ((176, 160, 142), (138, 124, 108), (214, 202, 186)), ((150, 160, 170), (112, 120, 132), (196, 204, 212))]
PEBBLE_WIDTHS = list(range(2, 41, 2))  # must match Games/PebbleStack.widths


def pebble_image(width, tint):
    """A flat pebble, 6 rows: rounded ends, a light top edge, a darker underside."""
    main, dark, light = (GARDEN_PALETTE[c] if isinstance(c, str) else c for c in PEBBLE_TINTS[tint])
    img = Image.new("RGBA", (width, 6), (0, 0, 0, 0))
    px = img.load()
    for y in range(6):
        for x in range(width):
            end = min(x, width - 1 - x)
            if width > 3 and end == 0 and y in (0, 5):
                continue  # rounded corners
            if y == 0 or (y == 1 and end == 0):
                c = light
            elif y >= 4:
                c = dark
            else:
                c = dark if (x * 7 + y * 3 + tint) % 11 == 0 else main
            px[x, y] = c + (255,)
    return img


def pebblestack_items():
    """name -> frames: the base rock, a pebble of every width, a puff of dust."""
    base = ["....rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr.....",
            "..rrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrrr..",
            ".rrRrrrrrrrrRrrrrrrrrrrrrrrRrrrrrrrrrrrrrrRrrrrrrrrrRrr.",
            "rrrrrrrrRrrrrrrrrrrRrrrrrrrrrrrrrrRrrrrrrrrrrrrRrrrrrrrr",
            "RRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRRR",
            "wwwwwWwwwwwwwwwwwwwWwwwwwwwwwwwwwwwwwwWwwwwwwwwwwwwwwwww",
            "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"]
    items = [("base", [to_image(base, GARDEN_PALETTE)])]
    items += [(f"pebble{w}", [pebble_image(w, t) for t in range(len(PEBBLE_TINTS))]) for w in PEBBLE_WIDTHS]
    items += [("dust", [to_image(["W......W", ".W....W."], PALETTE), to_image(["W........W", "..........", ".W......W."], PALETTE)])]
    return items


def build_games():
    """games.png + games.json: the game window frame and every game's art."""
    GAMES_DIR.mkdir(parents=True, exist_ok=True)
    chrome = game_chrome()
    close = game_close()
    background = shellcatch_background()
    pibbo = [to_image(shellcatch_pibbo(i)) for i in range(4)]

    width = max(CHROME_W, GAME_W)
    y_close = CHROME_H
    y_bg = y_close + close.height
    y_pibbo = y_bg + GAME_H
    catch = {name: catch_frames(name) for name in list(CATCH_ART) + ["golden"]}
    pop_art = {kind: [to_image(f, CATCH_PALETTE) for f in bubble_frames(kind)]
               for kind in ("bubble", "small", "shell", "fish", "rainbow")}
    pop_art["pop"] = [to_image(f, CATCH_PALETTE) for f in BUBBLE_POP]
    # one 12-px row per item, frames left to right
    y_catch = y_pibbo + 8
    y_pop = y_catch + 12 * len(catch)
    garden = garden_items()
    y_garden = y_pop + 12 * len(pop_art)
    garden_rows = []
    y = y_garden
    for name, frames in garden:
        garden_rows.append((name, frames, y))
        y += frames[0].height
    kelp_rows = []
    for name, frames in kelphop_items():
        kelp_rows.append((name, frames, y))
        y += frames[0].height
    stack_rows = []
    for name, frames in pebblestack_items():
        stack_rows.append((name, frames, y))
        y += frames[0].height
    sheet = Image.new("RGBA", (width, y), (0, 0, 0, 0))
    for name, frames, top in garden_rows + kelp_rows + stack_rows:
        for i, frame in enumerate(frames):
            sheet.alpha_composite(frame, (i * frame.width, top))
    catch_meta = {}
    for row, (name, frames) in enumerate(catch.items()):
        for i, frame in enumerate(frames):
            sheet.alpha_composite(frame, (i * 12, y_catch + row * 12))
        catch_meta[f"shellCatch.{name}"] = {"x": 0, "y": y_catch + row * 12, "w": 12, "h": 12, "frames": len(frames)}
    for row, (name, frames) in enumerate(pop_art.items()):
        for i, frame in enumerate(frames):
            sheet.alpha_composite(frame, (i * 12, y_pop + row * 12))
        catch_meta[f"bubblePop.{name}"] = {"x": 0, "y": y_pop + row * 12, "w": 12, "h": 12, "frames": len(frames)}
    sheet.alpha_composite(chrome, (0, 0))
    sheet.alpha_composite(close, (0, y_close))
    sheet.alpha_composite(background, (0, y_bg))
    for i, frame in enumerate(pibbo):
        sheet.alpha_composite(frame, (i * SIZE, y_pibbo))
    sheet.save(GAMES_DIR / "games.png")

    meta = {
        "chrome": {
            "frame": {"x": 0, "y": 0, "w": CHROME_W, "h": CHROME_H, "frames": 1},
            "playfieldX": PLAYFIELD_X, "playfieldY": PLAYFIELD_Y,
            "titleX": 6, "titleY": 3,
            "close": {"x": 0, "y": y_close, "w": 9, "h": 9, "frames": 2},
            "closeX": CHROME_W - 12, "closeY": 2,
        },
        "items": {
            "shellCatch.background": {"x": 0, "y": y_bg, "w": GAME_W, "h": GAME_H, "frames": 1},
            "shellCatch.pibbo": {"x": 0, "y": y_pibbo, "w": SIZE, "h": 8, "frames": 4},
            # Bubble Pop shares the sea and Pibbo with Shell Catch
            "bubblePop.background": {"x": 0, "y": y_bg, "w": GAME_W, "h": GAME_H, "frames": 1},
            "bubblePop.pibbo": {"x": 0, "y": y_pibbo, "w": SIZE, "h": 8, "frames": 4},
            **catch_meta,
            # Kelp Hop shares the sea and Shell Catch's treats and effects
            "kelpHop.background": {"x": 0, "y": y_bg, "w": GAME_W, "h": GAME_H, "frames": 1},
            **{f"kelpHop.{name}": catch_meta[f"shellCatch.{name}"]
               for name in ("shell", "starfish", "golden", "sparkle", "splash", "dizzy")},
            **{f"kelpHop.{name}": {"x": 0, "y": top, "w": frames[0].width, "h": frames[0].height, "frames": len(frames)}
               for name, frames, top in kelp_rows},
            **{f"garden.{name}": {"x": 0, "y": top, "w": frames[0].width, "h": frames[0].height, "frames": len(frames)}
               for name, frames, top in garden_rows},
            # Pebble Stack shares the sea, Kelp Hop's Pibbo and Shell Catch's effects
            "pebbleStack.background": {"x": 0, "y": y_bg, "w": GAME_W, "h": GAME_H, "frames": 1},
            **{f"pebbleStack.{name}": catch_meta[f"shellCatch.{name}"] for name in ("sparkle", "splash")},
            "pebbleStack.pibbo": next({"x": 0, "y": top, "w": f[0].width, "h": f[0].height, "frames": len(f)}
                                      for name, f, top in kelp_rows if name == "pibbo"),
            **{f"pebbleStack.{name}": {"x": 0, "y": top, "w": frames[0].width, "h": frames[0].height, "frames": len(frames)}
               for name, frames, top in stack_rows},
        },
    }
    (GAMES_DIR / "games.json").write_text(json.dumps(meta, indent=1) + "\n")

    # preview: the window as it looks before a round
    preview = chrome.copy()
    preview.alpha_composite(background, (PLAYFIELD_X, PLAYFIELD_Y))
    preview.alpha_composite(pibbo[0], (PLAYFIELD_X + (GAME_W - SIZE) // 2, PLAYFIELD_Y + 96))
    preview.alpha_composite(close.crop((0, 0, 9, 9)), (CHROME_W - 12, 2))
    for k, name in enumerate(["shell", "starfish", "fish", "jelly"]):
        preview.alpha_composite(catch[name][0], (PLAYFIELD_X + 30 + k * 30, PLAYFIELD_Y + 30 + (k % 2) * 18))
    preview.alpha_composite(catch["dizzy"][0], (PLAYFIELD_X + (GAME_W - SIZE) // 2 + 4, PLAYFIELD_Y + 87))
    preview.resize((CHROME_W * 4, CHROME_H * 4), Image.NEAREST).save(GAMES_DIR / "preview-games.png")

    bubbles = chrome.copy()
    bubbles.alpha_composite(background, (PLAYFIELD_X, PLAYFIELD_Y))
    bubbles.alpha_composite(pibbo[0], (PLAYFIELD_X + (GAME_W - SIZE) // 2, PLAYFIELD_Y + 96))
    for k, (name, x, y) in enumerate([("bubble", 30, 70), ("small", 52, 40), ("shell", 80, 58), ("fish", 110, 30),
                                      ("rainbow", 128, 74), ("bubble", 64, 84), ("pop", 96, 86)]):
        bubbles.alpha_composite(pop_art[name][0 if name != "pop" else 1], (PLAYFIELD_X + x, PLAYFIELD_Y + y))
    bubbles.resize((CHROME_W * 4, CHROME_H * 4), Image.NEAREST).save(GAMES_DIR / "preview-bubblepop.png")

    # Kelp Hop mid-round: a hop over the kelp, a log on its way, treats
    kelp = dict((name, frames) for name, frames, _ in kelp_rows)
    hop = chrome.copy()
    hop.alpha_composite(background, (PLAYFIELD_X, PLAYFIELD_Y))
    for k in range(5):
        hop.alpha_composite(kelp["foam"][k % 2], (PLAYFIELD_X + 6 + k * 32, PLAYFIELD_Y + 103 + (k % 2) * 5))
    hop.alpha_composite(kelp["kelp"][0], (PLAYFIELD_X + 34, PLAYFIELD_Y + 91))
    hop.alpha_composite(kelp["pibbo"][2], (PLAYFIELD_X + 24, PLAYFIELD_Y + 74))
    hop.alpha_composite(catch["starfish"][0], (PLAYFIELD_X + 34, PLAYFIELD_Y + 60))
    hop.alpha_composite(kelp["log"][0], (PLAYFIELD_X + 96, PLAYFIELD_Y + 99))
    hop.alpha_composite(catch["shell"][0], (PLAYFIELD_X + 138, PLAYFIELD_Y + 92))
    hop.alpha_composite(catch["golden"][0], (PLAYFIELD_X + 98, PLAYFIELD_Y + 70))
    hop.resize((CHROME_W * 4, CHROME_H * 4), Image.NEAREST).save(GAMES_DIR / "preview-kelphop.png")

    # Pebble Stack mid-round: a stack on the rock, a pebble sliding above
    stack_art = dict((name, frames) for name, frames, _ in stack_rows)
    peb = chrome.copy()
    peb.alpha_composite(background, (PLAYFIELD_X, PLAYFIELD_Y))
    peb.alpha_composite(stack_art["base"][0], (PLAYFIELD_X + 52, PLAYFIELD_Y + 100))
    for k, (x, w) in enumerate([(60, 40), (62, 38), (62, 38), (66, 32), (66, 32), (70, 28), (68, 28)]):
        peb.alpha_composite(stack_art[f"pebble{w}"][k % 3], (PLAYFIELD_X + x, PLAYFIELD_Y + 94 - k * 6))
    peb.alpha_composite(stack_art["pebble28"][1], (PLAYFIELD_X + 104, PLAYFIELD_Y + 22))
    peb.alpha_composite(kelp["pibbo"][0], (PLAYFIELD_X + 8, PLAYFIELD_Y + 94))
    peb.alpha_composite(catch["sparkle"][0], (PLAYFIELD_X + 76, PLAYFIELD_Y + 46))
    peb.resize((CHROME_W * 4, CHROME_H * 4), Image.NEAREST).save(GAMES_DIR / "preview-pebblestack.png")

    # the garden with something in every stage
    art = dict((name, frames) for name, frames, _ in garden_rows)
    view = chrome.copy()
    view.alpha_composite(art["background"][0], (PLAYFIELD_X, PLAYFIELD_Y))
    plots = [(22, 64), (68, 64), (114, 64), (22, 92), (68, 92), (114, 92)]
    for k, ((px_, py_), kind) in enumerate(zip(plots, FLOWER_COLORS)):
        view.alpha_composite(art["soil"][1 if k % 2 else 0], (PLAYFIELD_X + px_, PLAYFIELD_Y + py_))
        view.alpha_composite(art[kind][4 if k < 4 else k - 3], (PLAYFIELD_X + px_ + 4, PLAYFIELD_Y + py_ - 12))
    view.alpha_composite(art["pibbo"][4], (PLAYFIELD_X + 54, PLAYFIELD_Y + 52))
    view.alpha_composite(art["frog"][1], (PLAYFIELD_X + GARDEN_PADS[0][0], PLAYFIELD_Y + GARDEN_PADS[0][1]))
    view.alpha_composite(art["robin"][0], (PLAYFIELD_X + 103, PLAYFIELD_Y + 97))
    view.alpha_composite(art["snail"][0], (PLAYFIELD_X + 40, PLAYFIELD_Y + 72))
    view.resize((CHROME_W * 4, CHROME_H * 4), Image.NEAREST).save(GAMES_DIR / "preview-garden.png")
    stages = Image.new("RGBA", (5 * 18, len(FLOWER_COLORS) * 18), (150, 198, 118, 255))
    for r, kind in enumerate(FLOWER_COLORS):
        for s in range(5):
            stages.alpha_composite(art[kind][s], (s * 18 + 1, r * 18 + 1))
    stages.resize((stages.width * 5, stages.height * 5), Image.NEAREST).save(GAMES_DIR / "preview-garden-stages.png")


def main():
    build_skin()
    build_ui()
    build_games()
    build_icon()
    print(f"wrote {SKIN_DIR.relative_to(ROOT)}, {UI_DIR.relative_to(ROOT)}, {GAMES_DIR.relative_to(ROOT)} and {ICON_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build the GitHub page: README.md plus every pixel image it shows.

The README is a short "things to find" list: a few words per hint, each
opening to a picture of Pibbo doing the thing, so the page invites exploring
instead of listing features. Keep it short.
Signs, reveals, buttons, labels and dividers are drawn from Tidepool's own
sprites and pixel font, on cream cards so they read in GitHub's light and dark
themes. The clickable hint lines themselves are plain text with an emoji:
GitHub wraps every README image in a link to itself, so an image inside a
<summary> opens the picture instead of the hint. Technical bits that must stay
copyable (build commands, links) are plain Markdown too.

Images are drawn at 6 device pixels per art pixel and shown at half width, so
each art pixel is 3 CSS px: crisp on Retina, and an exact 2:1 downscale
elsewhere.

Outputs: README.md, Marketing/github/page/*.png
Run Tools/generate_sprites.py and Tools/generate_promo.py first if the art
changed (the banner and hero.gif come from generate_promo.py).

Usage:
    python3 Tools/generate_github_page.py

Requires: Python 3.10+, Pillow
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_promo as promo  # noqa: E402  (sprites, pixel font, bubble frame)
import generate_sprites as art  # noqa: E402  (water light, outfits)

ROOT = promo.ROOT
OUT = ROOT / "Marketing/github/page"
REL = "Marketing/github/page"
FILE_SCALE, SHOW_SCALE = 6, 3
FS = promo.FS
BROWN, SOFT, CREAM, FILL = promo.BROWN, promo.SOFT, promo.CREAM, promo.WHITE
NIGHT_SKY = (52, 58, 84)
REPO = "https://github.com/Eric031212/pibbos-tidepool"

# ---------------------------------------------------------------- pixel pieces


def check_glyphs(s):
    for ch in s:
        if ch == "\ufe0f":  # emoji variation selector: drawn as the plain icon
            continue
        if ch not in promo.UI["glyphs"]:
            raise SystemExit(f"no pixel glyph for {ch!r} in {s!r}")


def text(s, color=BROWN, scale=1):
    check_glyphs(s)
    return promo.text(s, color=color, scale=scale)


def card(w, h, fill=FILL, outline=BROWN):
    """A cream card with a 1-pixel outline and clipped corners."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((1, 0, w - 2, h - 1), fill=outline)
    d.rectangle((0, 1, w - 1, h - 2), fill=outline)
    d.rectangle((2, 1, w - 3, h - 2), fill=fill)
    d.rectangle((1, 2, w - 2, h - 3), fill=fill)
    return img


def column(parts, gap=4, align="center"):
    w = max(p.width for p in parts)
    h = sum(p.height for p in parts) + gap * (len(parts) - 1)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for p in parts:
        x = (w - p.width) // 2 if align == "center" else 0
        img.alpha_composite(p, (x, y))
        y += p.height + gap
    return img


def row(parts, gap=4):
    w = sum(p.width for p in parts) + gap * (len(parts) - 1)
    h = max(p.height for p in parts)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    x = 0
    for p in parts:
        img.alpha_composite(p, (x, h - p.height))
        x += p.width + gap
    return img


def padded(content, px=6, py=5, fill=FILL):
    c = card(content.width + 2 * px, content.height + 2 * py, fill=fill)
    c.alpha_composite(content, (px, py))
    return c


# ---------------------------------------------------------------- sprites and scenes

M = promo.MANIFEST
SHEET = promo.SHEET


def cell(row_, frame=0):
    return SHEET.crop((frame * FS, row_ * FS, (frame + 1) * FS, (row_ + 1) * FS))


def clip_row(name):
    return (M["states"].get(name) or M["actions"][name])["row"]


def pet(name, frame=0, outfit=None):
    r = clip_row(name) + (M["outfits"][outfit]["offset"] if outfit else 0)
    return cell(r, frame)


def scene(pet_img, meadow_stage=6, flower_stage=5, extras=(), sky=None, light=None):
    """The pool as in the app: meadow, flower, Pibbo; `extras` are (image, x) overlays."""
    img = Image.new("RGBA", (FS * 3, FS), (sky + (255,)) if sky else (0, 0, 0, 0))
    if meadow_stage is not None:
        img.alpha_composite(cell(M["meadow"]["row"], meadow_stage), (0, 0))
    if flower_stage is not None:
        img.alpha_composite(cell(M["garden"]["row"], flower_stage), (FS, 0))
    for overlay, x in extras:
        img.alpha_composite(overlay, (x, 0))
    img.alpha_composite(pet_img, (FS * 2, 0))
    return art.light_water(img, light) if light else img


def solo(pet_img, sky=None, light=None):
    img = Image.new("RGBA", (FS, FS), (sky + (255,)) if sky else (0, 0, 0, 0))
    img.alpha_composite(pet_img)
    return art.light_water(img, light) if light else img


def big(img, k=2):
    return img.resize((img.width * k, img.height * k), Image.NEAREST)


# ---------------------------------------------------------------- page elements

def save(img, name):
    OUT.mkdir(parents=True, exist_ok=True)
    img.resize((img.width * FILE_SCALE, img.height * FILE_SCALE), Image.NEAREST).save(OUT / f"{name}.png")
    return f'<img src="{REL}/{name}.png" width="{img.width * SHOW_SCALE}" alt="{{alt}}">'


def sign(name, title, icon):
    """A section title: a little Pibbo and the words, same size as the hints."""
    content = row([icon, text(title)], gap=4)
    return save(padded(content, px=5, py=3), name).replace("{alt}", title)


def pill(name, s):
    return save(padded(text(s), px=5, py=3), name).replace("{alt}", s)


def reveal(name, picture, said=None, note=None):
    """What a hint opens to: Pibbo doing the thing, maybe saying something."""
    parts = []
    if said:
        for line in said:
            check_glyphs(line)
        bub = promo.bubble(said)
        both = Image.new("RGBA", (max(bub.width + picture.width // 2, picture.width), bub.height + picture.height - 4), (0, 0, 0, 0))
        both.alpha_composite(picture, (both.width - picture.width, bub.height - 4))
        both.alpha_composite(bub, (max(0, both.width - picture.width // 2 - bub.width + 6), 0))
        parts.append(both)
    else:
        parts.append(picture)
    if note:
        parts.append(text(note, color=SOFT))
    alt = " ".join((said or []) + ([note] if note else []))
    return save(padded(column(parts, gap=5), px=6, py=5), name).replace("{alt}", alt)


# ---------------------------------------------------------------- the field guide

def holiday(name, frame=0):
    extras = []
    for table, x in (("meadowDecor", 0), ("decor", FS)):
        clip = M.get(table, {}).get(name)
        if clip:
            extras.append((cell(clip["row"], frame), x))
    return scene(pet("chill", 0, outfit=name), extras=extras)


GAMES = json.loads((ROOT / "Assets/Games/games.json").read_text())
GAME_SHEET = Image.open(ROOT / "Assets/Games/games.png").convert("RGBA")


def game_item(name, frame=0):
    it = GAMES["items"][f"shellCatch.{name}"]
    x = it["x"] + frame * it["w"]
    return GAME_SHEET.crop((x, it["y"], x + it["w"], it["y"] + it["h"]))


def shell_catch():
    """A corner of Shell Catch: Pibbo on his back, a shell landing, a starfish on its way."""
    left, top, w, h = 52, 62, 56, 50
    bg = GAMES["items"]["shellCatch.background"]
    img = GAME_SHEET.crop((bg["x"] + left, bg["y"] + top, bg["x"] + left + w, bg["y"] + top + h))
    img.alpha_composite(game_item("starfish"), (34, 4))
    img.alpha_composite(game_item("shell"), (22, 22))
    img.alpha_composite(game_item("sparkle"), (24, 12))
    img.alpha_composite(game_item("pibbo"), (20, 96 - top))
    return img


def garden_corner():
    """A corner of Pibbo's garden: two patches, a flower in bloom, Pibbo watering."""
    items = dict(art.garden_items())
    img = items["background"][0].crop((14, 36, 92, 80)).copy()
    for i, (x, kind, stage) in enumerate(((6, "tulip", 4), (52, "sunflower", 3))):
        img.alpha_composite(items["soil"][i], (x, 28))
        img.alpha_composite(items[kind][stage], (x + 4, 16))
    img.alpha_composite(items["pibbo"][4], (32, 16))
    return img


def mood_pool(name, mood, frame):
    """Pibbo in a theme's mood water: the bottom 3 rows recoloured like the app does."""
    img = solo(pet(name, frame)).copy()
    swap = {art.PALETTE[k]: v for k, v in art.MOOD_WATER[mood].items()}
    px = img.load()
    for y in range(FS - 3, FS):
        for x in range(FS):
            if px[x, y][3] == 255 and px[x, y][:3] in swap:
                px[x, y] = swap[px[x, y][:3]] + (255,)
    return img


def autumn():
    """The pool in autumn: orange plants, fallen leaves, an acorn."""
    img = Image.new("RGBA", (FS * 3, FS), (0, 0, 0, 0))
    img.alpha_composite(cell(M["seasonMeadowStrip"]["autumn"]["row"], 6), (0, 0))
    img.alpha_composite(cell(M["seasonMeadow"]["autumn"]["row"]), (0, 0))
    img.alpha_composite(cell(M["seasonGarden"]["autumn"]["row"], 5), (FS, 0))
    img.alpha_composite(cell(M["seasonDecor"]["autumn"]["row"]), (FS, 0))
    img.alpha_composite(pet("leaf"), (FS * 2, 0))
    return img


def aurora_night(frame=6):
    """A clear winter night with the aurora behind everything (v2.6)."""
    img = Image.new("RGBA", (FS * 3, FS), NIGHT_SKY + (255,))
    for k, piece in enumerate(M["aurora"]):
        img.alpha_composite(cell(piece["row"] + frame // 8, frame % 8), (FS * k, 0))
    img.alpha_composite(scene(pet("stargaze", 0)), (0, 0))
    return art.light_water(img, "night")


def pebble_stack():
    """A corner of Pebble Stack: a little stack on its rock, one pebble on its way."""
    left, top, w, h = 40, 58, 80, 52
    bg = GAMES["items"]["pebbleStack.background"]
    img = GAME_SHEET.crop((bg["x"] + left, bg["y"] + top, bg["x"] + left + w, bg["y"] + top + h))

    def item(name, frame=0):
        it = GAMES["items"][f"pebbleStack.{name}"]
        x = it["x"] + frame * it["w"]
        return GAME_SHEET.crop((x, it["y"], x + it["w"], it["y"] + it["h"]))
    img.alpha_composite(item("base"), (52 - left, 100 - top))
    for k, (x, wd) in enumerate([(60, 40), (62, 38), (66, 32), (66, 32)]):
        img.alpha_composite(item(f"pebble{wd}", k % 3), (x - left, 94 - k * 6 - top))
    img.alpha_composite(item("pebble32", 1), (82 - left, 2))
    return img


def hints():
    """(emoji, hint, picture, speech bubble, short note): a few words each."""
    rainbow = [(cell(M["rainbow"]["row"], k), FS * k) for k in range(3)]
    return [
        ("👀", "Hover over the corner.", big(solo(pet("peek"))), None, "he peeks out to say hi"),
        ("☀️", "Say good morning.", big(solo(pet("chill"))), ["Morning! Sunny ☀️"], "he notices when you're back"),
        ("🤏", "Rub him.", big(row([solo(pet(n, k)) for n, k in (("backfloat", 2), ("giggle", 1), ("purr", 1))], gap=1)), None,
         "he doesn't always answer the same way"),
        ("🫧", "Just watch him for a bit.", big(row([solo(pet(n, k)) for n, k in (("juggle", 1), ("blowbubble", 2), ("slurp", 1))], gap=1)),
         None, "he keeps himself busy"),
        ("🤝", "Rest your cursor on him.", big(solo(pet("holdpaw", 1))), None, "otters hold paws"),
        ("👆", "Click him.", big(solo(pet("chill"))), ["Music Time? 🎧", "Game time 🎮", "Dive time 🫧", "Swim away 👋"], None),
        ("🌊", "Ask for the tide.", big(scene(pet("chill"))), ["Tide sounds 🌊"], "the sound of his pool, right now"),
        ("🐚", "Up for a little game?", big(shell_catch()), None, "catch shells, pop bubbles, hop the kelp"),
        ("🪨", "Can you stack them higher?", big(pebble_stack()), None, "otters love a good pebble"),
        ("💦", "Splash, splash, splash.", big(row([solo(pet("flip", k)) for k in (1, 2, 3)], gap=1)), None, "a little secret"),
        ("🎮", "Put on some music. Wait for the retro one.", big(solo(pet("game", 0))), ["GG! ✨"], None),
        ("🎹", "Or the one with the piano.", big(solo(pet("piano", 1))), ["Ta-da! ♪"], None),
        ("🎷", "Catch him in a mood.", big(row([mood_pool("sax", "velvet", 2), mood_pool("neonshades", "neon", 1)], gap=3)), ["Ooh la la 🌹"], "the water gets into it too"),
        ("🎶", "Keep listening.", big(row([solo(pet(n, 1)) for n in ("paddle", "tea", "strum")], gap=1)), None, "every album has its own moves"),
        ("🌧️", "Wait for the rain to stop.", big(scene(pet("admire", 2), extras=rainbow)), None, None),
        ("😴", "Step away for a while.", big(solo(pet("sleep"))), ["💭 🦀"], None),
        ("🌠", "Look up on a clear night.", big(scene(pet("wish", 0), sky=NIGHT_SKY, light="night")), ["Made a wish ✨"], None),
        ("🌌", "And on a clear winter night...", big(aurora_night()), None, "not every night"),
        ("🍾", "Come back in a few days.", big(solo(pet("note", 0))), ["The sea says hi 🌊"], None),
        ("🌱", "Come back in a few months.",
         big(scene(pet("look"), extras=[(promo.visit_frame("crab", 9), 4)])), None, "things grow. neighbours visit."),
        ("🌷", "Visit his garden.", big(garden_corner()), None, "plant, water, pick one for the pool. visit at night too"),
        ("🍂", "Watch the seasons turn.", big(autumn()), None, None),
        ("🐧", "Who comes by in winter?", big(scene(pet("hello", 1), extras=[(promo.visit_frame("penguin", 14), 0)])), None, "bring a scarf"),
        ("🎄", "Come back in December.", big(holiday("christmas")), None, None),
    ]


def guide():
    out = [f'<p>{sign("sign-find", "things to find", pet("peek"))}</p>\n']
    for k, (emoji, question, picture, said, note) in enumerate(hints()):
        body = reveal(f"reveal-{k:02d}", picture, said, note)
        out.append(f"<details><summary>{emoji} {question}</summary>\n<br>{body}\n</details>\n")
    return "\n".join(out)


# ---------------------------------------------------------------- the page

def header():
    download = pill("download", "Download for macOS 🌊")
    return f"""<p align="center">
  <img src="Marketing/github/banner.png" alt="Pibbo's Tidepool: a tiny pixel otter for the corner of your Mac" width="100%">
</p>

<p align="center"><a href="{REPO}/releases/latest">{download}</a></p>

<p align="center">No to-dos, no timers, no chat. Just a little company.<br>
Some things are nicer to find yourself. Peek below if you can't wait 👇</p>
"""


def get_it():
    return f"""<p>{sign("sign-get", "get pibbo", pet("water", 2))}</p>

Download the `.dmg` from the [latest release]({REPO}/releases/latest), drag **Tidepool** into **Applications**, open it. macOS 13+, free and open source.

<details><summary>🔐 macOS blocks the first launch?</summary><br>

It isn't signed with an Apple Developer ID. Once: **System Settings → Privacy & Security** → *"…was blocked"* → **Open Anyway**.
</details>

<details><summary>🔒 Privacy</summary><br>

Weather only: your IP goes to [ipwho.is](https://ipwho.is/) to guess your city, and a rounded (~1 km) spot to [MET Norway](https://api.met.no/). For calls it only checks whether your camera or mic is on; it never sees or hears anything. No accounts, no analytics.
</details>

<details><summary>🛠️ Build it yourself</summary><br>

Needs macOS 13+, Xcode and [XcodeGen](https://github.com/yonaskolb/XcodeGen).

```sh
xcodegen generate
xcodebuild -scheme Tidepool -configuration Release -derivedDataPath build build
open build/Build/Products/Release/Tidepool.app --args --demo
```

`--demo` speeds everything up. More flags, the plan and how it all works: [CLAUDE.md](CLAUDE.md). This page is made by `Tools/generate_github_page.py`.
</details>
"""


def footer():
    return f"""<p align="center">{strip("divider")}</p>

<p align="center"><sub>Weather by MET Norway (CC BY 4.0) · music made with Suno · <a href="CREDITS.md">credits</a> · <a href="LICENSE">GPL-3.0</a> · made with 🐚 and little pixels</sub></p>
"""


def strip(name):
    """A thin strip of pool water: the divider."""
    img = Image.new("RGBA", (120, 3), (0, 0, 0, 0))
    for x in range(120):
        img.putpixel((x, 0), art.PALETTE["W" if x % 5 == 0 else "w"] + (255,))
        img.putpixel((x, 1), art.PALETTE["w"] + (255,))
        img.putpixel((x, 2), art.PALETTE["x" if x % 3 else "w"] + (255,))
    return save(img, name).replace("{alt}", "")


def main():
    for old in OUT.glob("*.png"):
        old.unlink()
    page = "\n".join([
        "<!-- Generated by Tools/generate_github_page.py: edit the script, not this file. -->",
        header(), guide(), get_it(), footer(),
    ])
    (ROOT / "README.md").write_text(page)
    print(f"wrote README.md and {len(list(OUT.glob('*.png')))} images in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

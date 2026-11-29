#!/usr/bin/env python3
"""Draw the mod's block textures (16x16) into its assets: the relic blocks and sea sediment.

    python3 tools/tweaks-mod/art/relic_textures.py

Dark gunmetal plates with a faint teal seam for the hull, dark teal glass with a thin frame for
the windows: the start sub is darker than anything the player can build early on.
"""
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "src/main/resources/assets/packpack_tweaks/textures/block"


def hull() -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            base = 34 + ((x * 7 + y * 13) % 5)  # faint brushed noise
            r, g, b = base - 4, base, base + 8
            if y in (0, 8) or x in (0, 15):  # plate seams
                r, g, b = 22, 26, 32
            if y in (1, 9) and 0 < x < 15:  # light catching the plate edge
                r, g, b = r + 10, g + 12, b + 14
            img.putpixel((x, y), (r, g, b, 255))
    for x, y in ((2, 3), (13, 3), (2, 12), (13, 12)):  # rivets
        img.putpixel((x, y), (70, 78, 88, 255))
        img.putpixel((x + 1, y + 1), (18, 20, 24, 255))
    for x in range(3, 13):  # the teal seam of the old civilisation
        img.putpixel((x, 8), (40, 110, 120, 255))
    return img


def glass() -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                img.putpixel((x, y), (26, 30, 38, 255))  # frame, same metal as the hull
            else:
                img.putpixel((x, y), (30, 90, 100, 110))  # dark teal, see-through
    for i in range(3, 7):  # a soft glint
        img.putpixel((i, i - 1), (150, 210, 220, 140))
    return img


def sediment() -> Image.Image:
    """Grey-brown sand and gravel with the odd pale shell fragment."""
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            n = (x * 37 + y * 61 + x * y * 7) % 11
            base = (132, 122, 104) if n < 6 else (104, 98, 88) if n < 9 else (152, 144, 124)
            img.putpixel((x, y), base + (255,))
    for x, y in ((3, 4), (11, 2), (7, 9), (13, 12), (2, 13)):  # shell fragments
        img.putpixel((x, y), (214, 206, 186, 255))
    for x, y in ((9, 5), (5, 12), (14, 8)):  # darker pebbles
        img.putpixel((x, y), (78, 74, 68, 255))
    return img


def battery(charged: bool) -> Image.Image:
    """The hull plating with a cell window: dark when flat, teal when it has power."""
    img = hull()
    glow = (60, 210, 200, 255) if charged else (24, 40, 44, 255)
    for x in range(5, 11):
        for y in range(4, 12):
            img.putpixel((x, y), (16, 18, 22, 255) if x in (5, 10) or y in (4, 11) else glow)
    for y in (6, 9):
        for x in range(6, 10):
            img.putpixel((x, y), (16, 18, 22, 255))
    return img


def computer() -> Image.Image:
    """The hull plating with a dark screen and a row of indicator lights."""
    img = hull()
    for x in range(2, 14):
        for y in range(2, 10):
            edge = x in (2, 13) or y in (2, 9)
            img.putpixel((x, y), (16, 18, 22, 255) if edge else (20, 50, 56, 255))
    for x, y in ((4, 4), (5, 4), (7, 4), (4, 6), (6, 6), (8, 6), (9, 6)):  # faint text
        img.putpixel((x, y), (60, 150, 150, 255))
    for x, c in ((4, (200, 60, 50)), (7, (200, 170, 60)), (10, (60, 200, 120))):
        img.putpixel((x, 12), c + (255,))
    return img


def power_cell() -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    for y in range(3, 14):
        for x in range(5, 11):
            edge = x in (5, 10) or y in (3, 13)
            img.putpixel((x, y), (184, 104, 64, 255) if edge else (40, 120, 132, 255))
    for x in range(7, 9):
        img.putpixel((x, 2), (150, 150, 160, 255))
    for y in (6, 9):
        for x in range(6, 10):
            img.putpixel((x, y), (120, 70, 44, 255))
    return img


def keycard() -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    for y in range(4, 12):
        for x in range(2, 14):
            edge = x in (2, 13) or y in (4, 11)
            img.putpixel((x, y), (30, 34, 42, 255) if edge else (220, 214, 196, 255))
    for x in range(3, 13):  # the council's teal stripe
        img.putpixel((x, 6), (40, 140, 150, 255))
    for x, y in ((4, 9), (5, 9), (6, 9), (9, 8), (10, 8), (11, 9)):
        img.putpixel((x, y), (90, 90, 96, 255))
    return img


def dome_glass() -> Image.Image:
    """Clear with a thin teal frame, like vanilla glass: a dome's shell is one or two blocks thick
    along its curve, and tinted glass came out as a dark checkerboard where the layers overlap."""
    img = Image.new("RGBA", (16, 16))
    for i in range(16):
        for x, y in ((i, 0), (i, 15), (0, i), (15, i)):
            img.putpixel((x, y), (52, 104, 112, 255))
    for i in range(3, 7):  # the same soft glint as the sub's glass
        img.putpixel((i, i - 1), (170, 220, 228, 255))
        img.putpixel((i + 1, i - 1), (120, 180, 190, 255))
    return img


def airlock() -> Image.Image:
    """The hull plating with a sealed hatch and a teal keycard slot."""
    img = hull()
    seam = (14, 16, 20, 255)
    for y in range(1, 15):
        img.putpixel((2, y), seam)
        img.putpixel((13, y), seam)
    for x in range(2, 14):
        img.putpixel((x, 1), seam)
        img.putpixel((x, 14), seam)
    for y in range(2, 14):
        img.putpixel((8, y), seam)
    for y in range(6, 10):  # the keycard slot
        img.putpixel((11, y), (40, 140, 150, 255))
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    hull().save(OUT / "relic_hull.png")
    glass().save(OUT / "relic_glass.png")
    sediment().save(OUT / "sea_sediment.png")
    battery(False).save(OUT / "relic_battery.png")
    battery(True).save(OUT / "relic_battery_on.png")
    computer().save(OUT / "relic_computer.png")
    dome_glass().save(OUT / "dome_glass.png")
    airlock().save(OUT / "dome_airlock.png")
    items = OUT.parent / "item"
    items.mkdir(exist_ok=True)
    power_cell().save(items / "relic_power_cell.png")
    keycard().save(items / "council_keycard.png")
    print(f"wrote {OUT}")

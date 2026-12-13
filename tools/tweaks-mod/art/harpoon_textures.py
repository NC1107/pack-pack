#!/usr/bin/env python3
"""Draw the harpoon gun's item texture (16x16) and the bolt's entity texture (16x4).

    python3 tools/tweaks-mod/art/harpoon_textures.py

A copper barrel on a dark gunmetal stock, like the diving suit and the relic plating it is carried with.
"""
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "src/main/resources/assets/packpack_tweaks/textures"

COPPER = (184, 115, 72, 255)
COPPER_LIGHT = (222, 156, 108, 255)
COPPER_DARK = (122, 72, 46, 255)
GUNMETAL = (44, 50, 58, 255)
GUNMETAL_LIGHT = (74, 82, 92, 255)
TEAL = (40, 110, 120, 255)
TEAL_DARK = (30, 80, 90, 255)
STEEL = (170, 178, 186, 255)
STEEL_DARK = (96, 104, 112, 255)


def gun() -> Image.Image:
    """A gun pointing up and to the right, so it reads as a weapon in the hand and in the slot."""
    img = Image.new("RGBA", (16, 16))
    for i in range(10):  # the barrel, a diagonal two pixels thick
        x, y = 4 + i, 11 - i
        img.putpixel((x, y), COPPER)
        img.putpixel((x + 1, y), COPPER_LIGHT)
        img.putpixel((x, y + 1), COPPER_DARK)
    for x, y in ((13, 1), (14, 0), (14, 1), (15, 0)):  # the harpoon head waiting in the muzzle
        img.putpixel((x, y), STEEL)
    img.putpixel((13, 2), STEEL_DARK)
    img.putpixel((12, 2), STEEL_DARK)
    for x, y in ((2, 11), (3, 11), (2, 12), (3, 12), (4, 12), (3, 13), (4, 13), (5, 13), (4, 14), (5, 14)):  # the stock
        img.putpixel((x, y), GUNMETAL)
    for x, y in ((2, 11), (3, 12), (4, 13)):
        img.putpixel((x, y), GUNMETAL_LIGHT)
    for x, y in ((7, 8), (8, 7)):  # copper bands around the barrel
        img.putpixel((x, y), COPPER_DARK)
    for x, y in ((6, 11), (7, 11), (7, 12)):  # the spool of line under the barrel
        img.putpixel((x, y), TEAL)
    img.putpixel((6, 12), TEAL_DARK)
    return img


def bolt() -> Image.Image:
    """The bolt side on, tail at the left and the barbed head at the right, for a 1 by 0.2 block quad."""
    img = Image.new("RGBA", (16, 4))
    for x in range(1, 12):  # the shaft
        img.putpixel((x, 1), COPPER)
        img.putpixel((x, 2), COPPER_DARK)
    for x in (0, 1):  # the fins at the tail
        img.putpixel((x, 0), GUNMETAL_LIGHT)
        img.putpixel((x, 3), GUNMETAL_LIGHT)
    for x, y in ((12, 1), (13, 1), (14, 1), (15, 1), (12, 2), (13, 2), (14, 2)):  # the head
        img.putpixel((x, y), STEEL)
    for x, y in ((11, 0), (12, 0), (11, 3), (12, 3)):  # the barbs
        img.putpixel((x, y), STEEL_DARK)
    img.putpixel((15, 2), STEEL_DARK)
    return img


if __name__ == "__main__":
    (ASSETS / "item").mkdir(parents=True, exist_ok=True)
    (ASSETS / "entity").mkdir(parents=True, exist_ok=True)
    gun().save(ASSETS / "item/harpoon_gun.png")
    bolt().save(ASSETS / "entity/harpoon_bolt.png")

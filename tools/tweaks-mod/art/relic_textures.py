#!/usr/bin/env python3
"""Draw the mod's block and item textures (16x16) into its assets: the relic blocks, sea sediment, the fish trap and the items.

    python3 tools/tweaks-mod/art/relic_textures.py

Dark gunmetal plates with a faint teal seam for the hull, clear glass with a thin frame for
the windows: the start sub is darker than anything the player can build early on.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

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


GLASS_FRAME = (78, 92, 104, 255)  # lighter than the hull, so a frame reads as a rib against the sea and not a cage


def glass_pane() -> Image.Image:
    """Cutout, every pixel solid or clear: a launched sub is drawn by Sable without sorting its see-through faces, so a
    translucent pane in front hid the panes behind it. No frame: RelicGlassModel adds it only where a pane ends."""
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for i in range(3, 7):  # a glint
        img.putpixel((i, i - 1), (150, 210, 220, 255))
    return img


def glass() -> Image.Image:
    """The item's icon: one pane with its frame all round."""
    img = glass_pane()
    for y in range(16):
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                img.putpixel((x, y), GLASS_FRAME)
    return img


def glass_frame() -> Image.Image:
    return Image.new("RGBA", (16, 16), GLASS_FRAME)


def council_terminal() -> Image.Image:
    """The terminal's face: a teal screen in a hull frame, lines of requests down it and a gold coin at the foot."""
    img = hull()
    for y in range(16):
        for x in range(16):
            img.putpixel((x, y), (30, 34, 40, 255))
    for y in range(2, 14):
        for x in range(2, 14):
            edge = x in (2, 13) or y in (2, 13)
            img.putpixel((x, y), (20, 52, 58, 255) if edge else (26, 84, 92, 255))
    for row, width in ((4, 9), (6, 7), (8, 8)):
        for x in range(3, 3 + width):
            img.putpixel((x, row), (120, 214, 220, 255))
    coin = [(10, 10), (11, 10), (9, 11), (10, 11), (11, 11), (12, 11), (10, 12), (11, 12)]
    for x, y in coin:
        img.putpixel((x, y), (230, 190, 70, 255))
    img.putpixel((10, 11), (255, 232, 140, 255))
    for x in range(3, 8):
        img.putpixel((x, 11), (60, 150, 160, 255))
    return img


def council_terminal_side() -> Image.Image:
    img = hull()
    for x in range(1, 15):
        img.putpixel((x, 4), (40, 110, 120, 255))
    return img


def council_terminal_top() -> Image.Image:
    return dome_hull()


def propeller_mark() -> Image.Image:
    """A propeller in a dashed ring, glowing cyan on clear: where one of the screw's propellers goes."""
    size = 256
    centre = size / 2
    big = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(big)
    for i in range(12):
        draw.arc([8, 8, size - 8, size - 8], i * 30 + 4, i * 30 + 22, fill=255, width=18)
    for blade in (90, 210, 330):
        tip = [(centre + centre * 0.72 * math.cos(math.radians(blade - 34 + t * 68 / 180)),
                centre + centre * 0.72 * math.sin(math.radians(blade - 34 + t * 68 / 180))) for t in range(0, 181, 10)]
        root = [(centre + 14 * math.cos(math.radians(blade) + side), centre + 14 * math.sin(math.radians(blade) + side))
                for side in (1.5, -1.5)]
        draw.polygon([root[0], *tip, root[1]], fill=140)
    draw.ellipse([centre - 22, centre - 22, centre + 22, centre + 22], fill=255)
    small = big.resize((16, 16), Image.BOX)
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y in range(16):
        for x in range(16):
            v = small.getpixel((x, y))
            if v >= 100:
                img.putpixel((x, y), (140, 245, 255, 255) if v >= 170 else (40, 150, 200, 255))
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


def rich_sediment() -> Image.Image:
    """The sediment texture stained rust-brown and crowded with flecks of the metals it sifts for: copper orange, iron
    red and zinc blue-white. It has to stand out from both sand and gravel through the water's fog, so the flecks are
    clusters, not single pixels."""
    img = sediment()
    for y in range(16):
        for x in range(16):
            r, g, b, a = img.getpixel((x, y))
            img.putpixel((x, y), (min(255, r * 9 // 8 + 8), g * 7 // 8, b * 5 // 8, a))
    copper, iron, zinc = (226, 128, 48), (170, 70, 44), (200, 226, 236)
    clusters = ((1, 1, copper), (9, 2, zinc), (13, 5, iron), (4, 6, copper), (10, 9, copper), (1, 11, iron),
                (6, 12, zinc), (13, 13, copper), (7, 4, iron), (14, 10, zinc))
    for x, y, colour in clusters:
        img.putpixel((x, y), colour + (255,))
        img.putpixel(((x + 1) % 16, y), tuple(c * 7 // 8 for c in colour) + (255,))
        if (x + y) % 2:
            img.putpixel((x, (y + 1) % 16), tuple(c * 3 // 4 for c in colour) + (255,))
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


def diving_lamp() -> Image.Image:
    """A copper lantern with a glowing teal core and a ring to hold it by."""
    img = Image.new("RGBA", (16, 16))
    copper, dark, glow, bright = (184, 104, 64, 255), (120, 70, 44, 255), (90, 220, 214, 255), (220, 255, 245, 255)
    for x in (7, 8):
        img.putpixel((x, 0), dark)
    for x in (6, 9):
        img.putpixel((x, 1), dark)
    for x in range(4, 12):
        img.putpixel((x, 3), copper)
        img.putpixel((x, 13), copper)
    for y in range(4, 13):
        for x in range(4, 12):
            img.putpixel((x, y), dark if x in (4, 11) else glow)
    for y in range(6, 11):
        for x in range(6, 10):
            img.putpixel((x, y), bright)
    for x in range(5, 11):
        img.putpixel((x, 14), dark)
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


def council_plate() -> Image.Image:
    """A dark relic plate with the council's teal stripe and a rivet in each corner."""
    img = Image.new("RGBA", (16, 16))
    outline, plate, light = (24, 30, 38, 255), (62, 74, 86, 255), (96, 112, 124, 255)
    for y in range(3, 13):
        for x in range(2, 14):
            edge = x in (2, 13) or y in (3, 12)
            img.putpixel((x, y), outline if edge else light if y == 4 or x == 3 else plate)
    for x in range(4, 12):
        img.putpixel((x, 7), (40, 140, 150, 255))
        img.putpixel((x, 8), (28, 100, 110, 255))
    for x, y in ((4, 5), (11, 5), (4, 10), (11, 10)):
        img.putpixel((x, y), (150, 160, 168, 255))
    return img


def black_box() -> Image.Image:
    """A wreck's flight recorder: a squat orange case with a pale reflective band, a dark window and the council's teal light."""
    img = Image.new("RGBA", (16, 16))
    outline, body, light, shade = (52, 22, 10, 255), (214, 98, 30, 255), (244, 150, 70, 255), (150, 60, 18, 255)
    for y in range(4, 13):
        for x in range(2, 14):
            edge = x in (2, 13) or y in (4, 12)
            img.putpixel((x, y), outline if edge else light if y == 5 or x == 3 else shade if y == 11 or x == 12 else body)
    for x in range(3, 13):
        img.putpixel((x, 7), (226, 222, 206, 255))
        img.putpixel((x, 8), (196, 192, 176, 255))
    for x in range(5, 11):
        img.putpixel((x, 10), (30, 34, 40, 255))
    img.putpixel((11, 10), (40, 190, 200, 255))
    for x in (6, 9):
        img.putpixel((x, 3), outline)
        img.putpixel((x + 1, 3), outline)
    return img


def fish_oil() -> Image.Image:
    """A terracotta crock of rendered fish oil, stoppered with dried kelp, with an amber run down from the lip:
    fired from the sifter's clay, since there is no glass before the first dome."""
    img = Image.new("RGBA", (16, 16))
    outline, body, light, shade = (66, 34, 22, 255), (170, 92, 56, 255), (206, 128, 82, 255), (122, 62, 38, 255)
    stopper, stopper_light = (58, 72, 40, 255), (88, 104, 58, 255)
    oil, oil_light = (214, 150, 36, 255), (250, 206, 92, 255)
    widths = {4: 2, 5: 3, 6: 4, 7: 5, 8: 5, 9: 5, 10: 5, 11: 5, 12: 4, 13: 3}
    for y, half in widths.items():
        for x in range(8 - half, 8 + half):
            edge = x in (8 - half, 7 + half) or y in (4, 13) or (y == 5 and x in (8 - half, 7 + half))
            colour = outline if edge else light if x < 6 and y < 10 else shade if x > 10 or y > 11 else body
            img.putpixel((x, y), colour)
    for x in range(6, 10):
        img.putpixel((x, 3), outline)
    for y in (1, 2):
        for x in range(7, 9):
            img.putpixel((x, y), stopper_light if x == 7 else stopper)
    for x in range(5, 11):
        img.putpixel((x, 7), shade)
    for x, y in ((9, 4), (10, 5), (10, 6), (11, 7), (11, 8)):
        img.putpixel((x, y), oil)
    img.putpixel((10, 5), oil_light)
    img.putpixel((11, 9), oil_light)
    return img


PP_MARK = ("###.###",
           "#.#.#.#",
           "###.###",
           "#...#..",
           "#...#..")


def pp_coin() -> Image.Image:
    """A gold coin with a raised rim, lit from the top left like the relic items, and PP stamped into its face."""
    img = Image.new("RGBA", (16, 16))
    outline, rim, face, light, shadow = ((96, 62, 14, 255), (206, 150, 40, 255), (240, 196, 72, 255),
                                         (255, 236, 150, 255), (170, 112, 28, 255))
    stamp = (128, 82, 20, 255)
    centre, radius = 7.5, 7.2
    for y in range(16):
        for x in range(16):
            distance = math.hypot(x - centre, y - centre)
            if distance > radius:
                continue
            if distance > radius - 1:
                colour = outline
            elif distance > radius - 2.2:
                colour = light if (x - centre) + (y - centre) < -3 else shadow if (x - centre) + (y - centre) > 3 else rim
            else:
                colour = face
            img.putpixel((x, y), colour)
    for row, line in enumerate(PP_MARK):
        for column, mark in enumerate(line):
            if mark == "#":
                img.putpixel((4 + column, 5 + row), stamp)
                if row == len(PP_MARK) - 1 or PP_MARK[row + 1][column] != "#":
                    img.putpixel((4 + column, 6 + row), light)
    return img


def supply_bag(cloth: tuple, band: tuple) -> Image.Image:
    """A drawstring sack in the tier's colour, stitched shut with a band across the belly and a gold clasp."""
    img = Image.new("RGBA", (16, 16))
    outline = (36, 28, 24, 255)
    dark = tuple(max(0, c - 40) for c in cloth) + (255,)
    light = tuple(min(255, c + 36) for c in cloth) + (255,)
    body = cloth + (255,)
    for y in range(5, 15):
        half = 3 + min(y - 5, 4) if y < 9 else 7 - max(0, y - 12)
        for x in range(8 - half, 8 + half):
            edge = x in (8 - half, 7 + half) or y in (5, 14)
            colour = outline if edge else light if x < 6 and y < 10 else dark if x > 10 or y > 12 else body
            img.putpixel((x, y), colour)
    for x in (6, 7, 8, 9):
        img.putpixel((x, 3), outline)
    for x in (5, 6, 9, 10):
        img.putpixel((x, 2), outline)
    for x in range(6, 10):
        img.putpixel((x, 4), outline)
    for x in range(4, 12):
        img.putpixel((x, 9), band + (255,))
        img.putpixel((x, 10), tuple(max(0, c - 50) for c in band) + (255,))
    for x, y in ((7, 8), (8, 8), (7, 9), (8, 9)):
        img.putpixel((x, y), (240, 196, 72, 255))
    return img


def sonar_module() -> Image.Image:
    """A flat teal board with a dish and three rings of the ping spreading from it."""
    img = Image.new("RGBA", (16, 16))
    for y in range(3, 14):
        for x in range(2, 14):
            edge = x in (2, 13) or y in (3, 13)
            img.putpixel((x, y), (28, 34, 42, 255) if edge else (44, 92, 102, 255))
    for x, y in ((4, 5), (11, 5), (4, 11), (11, 11)):
        img.putpixel((x, y), (150, 160, 170, 255))
    for radius, colour in ((1.5, (230, 255, 250, 255)), (3.2, (120, 230, 222, 255)), (4.8, (70, 170, 170, 255))):
        for y in range(16):
            for x in range(16):
                if abs(math.hypot(x - 7.5, y - 8) - radius) < 0.5 and 3 < y < 13 and 2 < x < 13:
                    img.putpixel((x, y), colour)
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


def dome_hull() -> Image.Image:
    """The tubes' walls and floors: relic plating in the dome glass's teal. The lit seam runs along the top and left edge and the
    shadow along the bottom and right, so a long wall reads as plates with one groove between them, not a grid of boxes, and the
    rivets sit on the plate and not on the seam, so nothing repeats as a mark on a long run."""
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            base = 36 + ((x * 7 + y * 13) % 5)  # the same faint brushed noise as the sub's hull
            r, g, b = base - 14, base + 12, base + 17
            if x == 0 or y == 0:
                r, g, b = 52, 104, 112  # the dome glass's frame colour
            elif x == 15 or y == 15:
                r, g, b = 12, 32, 38
            elif x == 1 or y == 1:
                r, g, b = r + 6, g + 12, b + 12  # light catching the plate edge
            img.putpixel((x, y), (r, g, b, 255))
    for x, y in ((3, 3), (12, 3), (3, 12), (12, 12)):
        img.putpixel((x, y), (96, 150, 158, 255))
        img.putpixel((x + 1, y + 1), (12, 34, 40, 255))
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


def thruster_front(lit: bool) -> Image.Image:
    """The drive's face: a ring around the shaft hole, teal when it has power."""
    img = hull()
    ring = (60, 210, 200, 255) if lit else (30, 70, 76, 255)
    for y in range(16):
        for x in range(16):
            d = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
            if 4.5 <= d < 6.2:
                img.putpixel((x, y), ring)
            elif d < 4.5:
                img.putpixel((x, y), (12, 14, 18, 255))
    return img


def thruster_side() -> Image.Image:
    """Hull plating with cooling fins."""
    img = hull()
    for y in (3, 6, 9, 12):
        for x in range(2, 14):
            img.putpixel((x, y), (14, 16, 20, 255))
    return img


def searchlight_housing() -> Image.Image:
    """Gunmetal casing with a bolted band, a lamp's body on the hull."""
    img = hull()
    for x in range(16):
        img.putpixel((x, 3), (18, 20, 24, 255))
        img.putpixel((x, 12), (18, 20, 24, 255))
        img.putpixel((x, 4), (70, 78, 88, 255))
    for x in (2, 13):
        img.putpixel((x, 8), (70, 78, 88, 255))
    return img


def searchlight_lens(lit: bool) -> Image.Image:
    """A round lens in a dark rim: pale and warm when it is on, a dull grey-teal when it is off."""
    img = Image.new("RGBA", (16, 16), (18, 20, 24, 255))
    for y in range(16):
        for x in range(16):
            d = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
            if d < 3.0:
                img.putpixel((x, y), (255, 250, 220, 255) if lit else (70, 96, 100, 255))
            elif d < 5.6:
                img.putpixel((x, y), (214, 226, 170, 255) if lit else (44, 62, 66, 255))
            elif d < 6.8:
                img.putpixel((x, y), (60, 66, 76, 255))
    return img


def winch_side() -> Image.Image:
    """Hull plating with a bolted frame."""
    img = hull()
    for x in range(16):
        img.putpixel((x, 1), (18, 20, 24, 255))
        img.putpixel((x, 14), (18, 20, 24, 255))
    for x, y in ((3, 7), (12, 7)):
        img.putpixel((x, y), (120, 90, 60, 255))
    return img


def winch_back() -> Image.Image:
    """Plain plating where the winch is bolted to the wall."""
    img = hull()
    for x in range(2, 14):
        img.putpixel((x, 2), (18, 20, 24, 255))
        img.putpixel((x, 13), (18, 20, 24, 255))
    return img


def winch_front(on: bool) -> Image.Image:
    """The drum seen end on: rope wound round a brass hub in a dark frame, its cable running into the hull."""
    img = winch_side()
    rope, rope_dark, brass, dark = (176, 142, 92, 255), (118, 92, 58, 255), (196, 150, 70, 255), (14, 16, 20, 255)
    for y in range(16):
        for x in range(16):
            d = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
            if d < 1.8:
                img.putpixel((x, y), brass)
            elif d < 2.8:
                img.putpixel((x, y), dark)
            elif d < 6.2:
                img.putpixel((x, y), rope if int(d * 1.6) % 2 == 0 else rope_dark)
            elif d < 7.2:
                img.putpixel((x, y), dark)
    pilot = (96, 220, 150, 255) if on else (120, 50, 44, 255)
    for x, y in ((1, 1), (14, 1)):
        img.putpixel((x, y), pilot)
    return img


def thruster_back() -> Image.Image:
    """Hull plating with a grille and the teal intake."""
    img = hull()
    for y in range(4, 12):
        for x in range(4, 12):
            img.putpixel((x, y), (14, 16, 20, 255) if (x + y) % 2 else (36, 110, 118, 255))
    return img


def seal_end() -> Image.Image:
    """Hull plating with a collar around the shaft where it passes through the hull."""
    img = hull()
    for y in range(16):
        for x in range(16):
            d = ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5
            if d < 2.2:
                img.putpixel((x, y), (150, 150, 160, 255))
            elif d < 3.2:
                img.putpixel((x, y), (14, 16, 20, 255))
            elif d < 5.4:
                img.putpixel((x, y), (40, 110, 120, 255))
            elif d < 6.4:
                img.putpixel((x, y), (14, 16, 20, 255))
    return img


def seal_side() -> Image.Image:
    """Hull plating with a sealing band across the middle."""
    img = hull()
    for y in range(5, 11):
        for x in range(16):
            img.putpixel((x, y), (14, 16, 20, 255) if y in (5, 10) else (40, 110, 120, 255))
    return img


def helm(lit: bool) -> Image.Image:
    """The relic computer's dark screen with a depth ring, lit once she is under way."""
    img = computer()
    ring = (60, 210, 200, 255) if lit else (30, 70, 76, 255)
    for y in range(3, 9):
        for x in range(3, 13):
            d = ((x - 7.5) ** 2 + ((y - 5.5) * 1.6) ** 2) ** 0.5
            img.putpixel((x, y), ring if 3.5 <= d < 4.8 else (20, 50, 56, 255))
    return img


def helm_top() -> Image.Image:
    """Hull plating with a wheel of handles."""
    img = hull()
    for i in range(3, 13):
        img.putpixel((i, 7), (120, 90, 60, 255))
        img.putpixel((7, i), (120, 90, 60, 255))
    return img


def door(top: bool) -> Image.Image:
    """Hull plating in a heavier frame: a round port in the top half, a lever handle in the bottom."""
    img = hull()
    frame = (14, 16, 20, 255)
    for i in range(16):
        img.putpixel((0, i), frame)
        img.putpixel((15, i), frame)
        img.putpixel((i, 15 if not top else 0), frame)
    if top:
        for y in range(16):
            for x in range(16):
                d = ((x - 7.5) ** 2 + (y - 8.5) ** 2) ** 0.5
                if d < 3.6:
                    img.putpixel((x, y), (30, 90, 100, 255))
                elif d < 4.6:
                    img.putpixel((x, y), (40, 140, 150, 255))
    else:
        for y in range(3, 8):
            img.putpixel((12, y), (120, 120, 128, 255))
        img.putpixel((11, 3), (120, 120, 128, 255))
    return img


def hatch() -> Image.Image:
    """Hull plating in the door's heavy frame with a handwheel in the middle: the sail's hatches."""
    img = hull()
    frame = (14, 16, 20, 255)
    wheel = (120, 120, 128, 255)
    for i in range(16):
        for edge in ((0, i), (15, i), (i, 0), (i, 15)):
            img.putpixel(edge, frame)
    for y in range(16):
        for x in range(16):
            if 3.5 < ((x - 7.5) ** 2 + (y - 7.5) ** 2) ** 0.5 < 4.6:
                img.putpixel((x, y), wheel)
    for i in range(4, 12):
        img.putpixel((i, 7), wheel)
        img.putpixel((7, i), wheel)
    for x, y in ((7, 7), (8, 8)):
        img.putpixel((x, y), (40, 140, 150, 255))
    return img


def door_item() -> Image.Image:
    img = Image.new("RGBA", (16, 16))
    top, bottom = door(True), door(False)
    for y in range(16):
        for x in range(4, 12):
            src = top if y < 8 else bottom
            img.putpixel((x, y), src.getpixel((x * 2 - 8, (y % 8) * 2)))
    return img


TWINE = (170, 150, 104, 255)
TWINE_KNOT = (112, 92, 58, 255)


def fish_trap() -> Image.Image:
    """The trap's frame: sea-worn wooden slats, grain running along them."""
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            r, g, b = (112, 82, 50) if (x * 3 + y * 7) % 11 else (98, 70, 42)
            if y % 4 == 0:
                r, g, b = r - 26, g - 22, b - 16  # the gap between two slats
            elif y % 4 == 1:
                r, g, b = r + 14, g + 12, b + 8  # the lit edge of a slat
            img.putpixel((x, y), (r, g, b, 255))
    return img


def fish_trap_net() -> Image.Image:
    """Cutout twine mesh, knotted where the strands cross; everything between the strands is open."""
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y in range(16):
        for x in range(16):
            if x % 4 == 1 or y % 4 == 1:
                img.putpixel((x, y), TWINE_KNOT if x % 4 == 1 and y % 4 == 1 else TWINE)
    return img


def fish_trap_funnel() -> Image.Image:
    """An end of the trap: twine strands converging on a ring around the hole a fish swims in through. The ring is
    u 4 to 11, v 5 to 12, around the funnel's tunnel in the block model (x 5 to 11, y 4 to 10)."""
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for corner in ((0, 0), (15, 0), (0, 15), (15, 15)):
        draw.line((corner, (4 if corner[0] == 0 else 11, 5 if corner[1] == 0 else 12)), fill=TWINE)
    for edge, ring in (((7, 3), (7, 5)), ((8, 3), (8, 5)), ((7, 15), (7, 12)), ((8, 15), (8, 12)),
                       ((0, 8), (4, 8)), ((15, 8), (11, 8))):
        draw.line((edge, ring), fill=TWINE)
    draw.rectangle((1, 3, 14, 14), outline=TWINE)
    draw.rectangle((4, 5, 11, 12), outline=TWINE_KNOT)
    return img


def vent_nozzle() -> Image.Image:
    """Dark basalt split by wide glowing seams: the mouth of a black smoker."""
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            base = 24 + ((x * 5 + y * 13) % 7)
            glow = (x * 3 + y * 5) % 11 < 3 or (x + 2 * y) % 13 == 0
            img.putpixel((x, y), (230, 110 + (x * y) % 40, 30, 255) if glow else (base + 6, base, base - 2, 255))
    for y in range(16):
        for x in range(16):
            if img.getpixel((x, y))[0] > 200 and (x + y) % 4 == 0:
                img.putpixel((x, y), (255, 205, 80, 255))
    return img


def sulfur_crust() -> Image.Image:
    """Sulphur yellow crystals crusted over dark basalt, as a black smoker's chimney grows them."""
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            base = 30 + ((x * 7 + y * 11) % 6)
            img.putpixel((x, y), (base + 6, base, base - 2, 255))
    for y in range(16):
        for x in range(16):
            patch = (x * 5 + y * 3 + (x * y) % 5) % 9
            if patch < 6 or (x + 2 * y) % 7 == 0:
                shade = (x * 3 + y * 7) % 4
                img.putpixel((x, y), ((226, 196, 38), (240, 214, 64), (200, 168, 28), (252, 232, 110))[shade] + (255,))
    for x, y in ((2, 3), (9, 1), (13, 6), (5, 10), (11, 13), (1, 14)):
        img.putpixel((x, y), (255, 244, 150, 255))
    return img


def vent_core() -> Image.Image:
    """Black basalt cracked by a glowing seam: the heart of a hydrothermal vent."""
    img = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(16):
            base = 28 + ((x * 11 + y * 7) % 6)
            img.putpixel((x, y), (base + 6, base, base - 2, 255))
    for i in range(16):
        x = (i + (3 if i % 5 < 2 else 0) + (i // 6)) % 16
        for dx, shade in ((0, (255, 168, 48)), (1, (170, 70, 20)), (-1, (170, 70, 20))):
            if 0 <= x + dx < 16:
                img.putpixel((x + dx, i), (*shade, 255))
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    hull().save(OUT / "relic_hull.png")
    glass().save(OUT / "relic_glass.png")
    glass_pane().save(OUT / "relic_glass_pane.png")
    glass_frame().save(OUT / "relic_glass_frame.png")
    propeller_mark().save(OUT / "propeller_mark.png")
    sediment().save(OUT / "sea_sediment.png")
    rich_sediment().save(OUT / "rich_sea_sediment.png")
    vent_core().save(OUT / "vent_core.png")
    vent_nozzle().save(OUT / "vent_nozzle.png")
    sulfur_crust().save(OUT / "sulfur_crust.png")
    fish_trap().save(OUT / "fish_trap.png")
    fish_trap_net().save(OUT / "fish_trap_net.png")
    fish_trap_funnel().save(OUT / "fish_trap_funnel.png")
    battery(False).save(OUT / "relic_battery.png")
    battery(True).save(OUT / "relic_battery_on.png")
    computer().save(OUT / "relic_computer.png")
    dome_glass().save(OUT / "dome_glass.png")
    dome_hull().save(OUT / "dome_hull.png")
    airlock().save(OUT / "dome_airlock.png")
    council_terminal().save(OUT / "council_terminal.png")
    council_terminal_side().save(OUT / "council_terminal_side.png")
    council_terminal_top().save(OUT / "council_terminal_top.png")
    thruster_front(False).save(OUT / "relic_thruster_front.png")
    thruster_front(True).save(OUT / "relic_thruster_front_on.png")
    thruster_side().save(OUT / "relic_thruster_side.png")
    thruster_back().save(OUT / "relic_thruster_back.png")
    seal_end().save(OUT / "relic_shaft_seal_end.png")
    seal_side().save(OUT / "relic_shaft_seal_side.png")
    searchlight_housing().save(OUT / "hull_searchlight_housing.png")
    searchlight_lens(True).save(OUT / "hull_searchlight_lens.png")
    searchlight_lens(False).save(OUT / "hull_searchlight_lens_off.png")
    winch_side().save(OUT / "cargo_winch_side.png")
    winch_back().save(OUT / "cargo_winch_back.png")
    winch_front(True).save(OUT / "cargo_winch_front.png")
    winch_front(False).save(OUT / "cargo_winch_front_off.png")
    helm(False).save(OUT / "relic_helm.png")
    helm(True).save(OUT / "relic_helm_on.png")
    helm_top().save(OUT / "relic_helm_top.png")
    door(True).save(OUT / "relic_door_top.png")
    door(False).save(OUT / "relic_door_bottom.png")
    door_item().save(OUT.parent / "item" / "relic_door.png")
    hatch().save(OUT / "relic_hatch.png")
    items = OUT.parent / "item"
    items.mkdir(exist_ok=True)
    power_cell().save(items / "relic_power_cell.png")
    keycard().save(items / "council_keycard.png")
    pp_coin().save(items / "pp_coin.png")
    council_plate().save(items / "council_plate.png")
    black_box().save(items / "black_box.png")
    fish_oil().save(items / "fish_oil.png")
    diving_lamp().save(items / "diving_lamp.png")
    supply_bag((150, 124, 92), (170, 120, 60)).save(items / "supply_bag_steam.png")
    supply_bag((70, 110, 150), (60, 170, 180)).save(items / "supply_bag_lv.png")
    supply_bag((110, 76, 150), (230, 190, 70)).save(items / "supply_bag_mv.png")
    sonar_module().save(items / "sonar_module.png")
    print(f"wrote {OUT}")

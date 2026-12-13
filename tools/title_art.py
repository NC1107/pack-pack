#!/usr/bin/env python3
"""Draw the title screen's "PACK PACK" logo and its "DEEP SEA EDITION" line into the pack's menu resource pack.

    python3 tools/title_art.py

The letters are drawn the way vanilla's own logo is: square blocks on a grid with a dark extrusion under them and a
black outline around the whole word, so they sit on the title screen like the logo they replace. The logo face is
relic copper with verdigris; the edition line is the teal of that patina, so the two read as one piece.
The noise is seeded, so a rerun draws the same pixels.

Vanilla draws `minecraft.png` (1024x256) at 256x64 GUI pixels and shows its top 176 rows, and `edition.png` (512x64)
at 128x16 and shows its top 56 rows, overlapping the logo's bottom by 7 GUI pixels (28 texture rows). Those offsets
are fixed, so the edition line sits at the bottom of its shown rows and the logo ends EDITION_GAP rows above its outline,
which keeps the two outlines from running into each other.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

REPO = Path(__file__).resolve().parent.parent
TITLE = REPO / "pack" / "global_packs" / "required_resources" / "pack-pack-menu" / "assets" / "minecraft" / "textures" \
    / "gui" / "title"

LOGO_SIZE = (1024, 256)
LOGO_SHOWN_ROWS = 176
EDITION_SIZE = (512, 64)
EDITION_SHOWN_ROWS = 56
# The logo texture row the edition line's top is drawn at: 44 - 7 GUI pixels, at 4 texture rows a GUI pixel.
EDITION_TOP_ROW = (44 - 7) * 4
# Texture rows of clear space between the logo's outline and the edition line's: 2 GUI pixels.
EDITION_GAP = 8

# Each glyph's rows from the top, "/" between rows, "X" a filled grid cell.
BIG = {
    "P": "XXXX./XX.XX/XX.XX/XXXX./XX.../XX...",
    "A": ".XXX./XX.XX/XX.XX/XXXXX/XX.XX/XX.XX",
    "C": ".XXXX/XX.../XX.../XX.../XX.../.XXXX",
    "K": "XX..X/XX.XX/XXXX./XXXX./XX.XX/XX..X",
}
SMALL = {
    "D": "XX./X.X/X.X/X.X/XX.",
    "E": "XXX/X../XX./X../XXX",
    "P": "XX./X.X/XX./X../X..",
    "S": "XXX/X../XXX/..X/XXX",
    "A": "XXX/X.X/XXX/X.X/X.X",
    "I": "XXX/.X./.X./.X./XXX",
    "T": "XXX/.X./.X./.X./.X.",
    "O": "XXX/X.X/X.X/X.X/XXX",
    "N": "X..X/XX.X/X.XX/X..X/X..X",
}
OUTLINE = (10, 12, 14, 255)
SEAM = (110, 56, 32, 255)
RIVET = (84, 40, 24, 255)
RIVET_SHINE = (250, 200, 150, 255)
HIGHLIGHT = (255, 240, 220)

Cell = tuple[int, int]
Rgb = tuple[int, int, int]


@dataclass(frozen=True)
class Style:
    unit: int
    depth: int
    outline: int
    letter_gap: int
    word_gap: int
    face_top: Rgb
    face_bottom: Rgb
    side_top: Rgb
    side_bottom: Rgb
    patina: Rgb | None
    seams: bool


COPPER = Style(unit=18, depth=22, outline=7, letter_gap=1, word_gap=3,
               face_top=(236, 160, 108), face_bottom=(168, 86, 50),
               side_top=(104, 52, 30), side_bottom=(58, 28, 18),
               patina=(78, 168, 150), seams=True)
VERDIGRIS = Style(unit=7, depth=8, outline=4, letter_gap=1, word_gap=3,
                  face_top=(150, 226, 206), face_bottom=(62, 150, 138),
                  side_top=(24, 82, 80), side_bottom=(12, 44, 46),
                  patina=None, seams=False)


@dataclass(frozen=True)
class Layout:
    filled: set[Cell]
    ox: int
    top: int
    bottom: int


def mix(a: Rgb, b: Rgb, t: float) -> Rgb:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b, strict=True))


def cells(text: str, font: dict[str, str], style: Style) -> tuple[set[Cell], int, int]:
    """The filled grid cells of the text, and the grid's width and height."""
    filled: set[Cell] = set()
    x = 0
    height = len(next(iter(font.values())).split("/"))
    for i, char in enumerate(text):
        if char == " ":
            x += style.word_gap - style.letter_gap
            continue
        rows = font[char].split("/")
        filled |= {(x + col, row) for row, line in enumerate(rows) for col, mark in enumerate(line) if mark == "X"}
        x += len(rows[0])
        if i < len(text) - 1:
            x += style.letter_gap
    return filled, x, height


def layout(text: str, font: dict[str, str], style: Style, size: tuple[int, int], shown_rows: int,
           bottom: int | None) -> Layout:
    """Where the word goes: centred in the shown rows, or placed so its outline ends at `bottom`."""
    filled, grid_w, grid_h = cells(text, font, style)
    word_h = grid_h * style.unit + style.depth
    top = (shown_rows - word_h) // 2 if bottom is None else bottom - style.outline - word_h
    if top - style.outline < 0 or top + word_h + style.outline > shown_rows:
        raise ValueError(f"{text!r} does not fit in {shown_rows} rows with its outline ending at {bottom}")
    return Layout(filled, (size[0] - grid_w * style.unit) // 2, top, top + grid_h * style.unit)


def masks(word: Layout, style: Style, size: tuple[int, int]) -> tuple[Image.Image, Image.Image, Image.Image]:
    """The letter faces, the faces with their extrusion, and that with the outline round it."""
    u = style.unit
    face = Image.new("L", size, 0)
    face_draw = ImageDraw.Draw(face)
    for cx, cy in word.filled:
        x0, y0 = word.ox + cx * u, word.top + cy * u
        face_draw.rectangle((x0, y0, x0 + u - 1, y0 + u - 1), fill=255)
    solid = Image.new("L", size, 0)
    for dy in range(style.depth + 1):
        solid.paste(255, (0, dy), face)
    return face, solid, solid.filter(ImageFilter.MaxFilter(2 * style.outline + 1))


def face_colour(x: int, y: int, word: Layout, style: Style, patches: list[tuple[int, int, int]],
                rng: random.Random) -> tuple[int, int, int, int]:
    colour = mix(style.face_top, style.face_bottom, (y - word.top) / max(1, word.bottom - word.top))
    if style.patina and any((x - px) ** 2 + (y - py) ** 2 < r * r for px, py, r in patches):
        colour = mix(colour, style.patina, 0.55 + rng.random() * 0.2)
    grain = rng.randint(-7, 7)
    return (*(max(0, min(255, c + grain)) for c in colour), 255)


def paint(word: Layout, style: Style, size: tuple[int, int], rng: random.Random) -> Image.Image:
    face, solid, silhouette = masks(word, style, size)
    u, depth = style.unit, style.depth
    patches = [(rng.randrange(size[0]), rng.randrange(word.top + u, word.bottom), rng.randint(u // 4, u // 2 + 2))
               for _ in range(70)] if style.patina else []
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    pixels = image.load()
    face_px, solid_px, sil_px = face.load(), solid.load(), silhouette.load()
    for y in range(size[1]):
        for x in (x for x in range(size[0]) if sil_px[x, y]):
            if face_px[x, y]:
                pixels[x, y] = face_colour(x, y, word, style, patches, rng)
            elif solid_px[x, y]:
                above = next((d for d in range(1, depth + 1) if y - d >= 0 and face_px[x, y - d]), depth)
                pixels[x, y] = (*mix(style.side_top, style.side_bottom, above / depth), 255)
            else:
                pixels[x, y] = OUTLINE
    return image


def add_details(image: Image.Image, word: Layout, style: Style, rng: random.Random) -> None:
    """A lit top edge on each block, and for riveted plating the seams between blocks and a few rivets."""
    u = style.unit
    draw = ImageDraw.Draw(image)
    for cx, cy in word.filled:
        x0, y0 = word.ox + cx * u, word.top + cy * u
        if (cx, cy - 1) not in word.filled:
            draw.line((x0, y0, x0 + u - 1, y0), fill=(*mix(style.face_top, HIGHLIGHT, 0.5), 255), width=2)
        if not style.seams:
            continue
        if (cx + 1, cy) in word.filled and rng.random() < 0.45:
            draw.line((x0 + u - 1, y0 + 2, x0 + u - 1, y0 + u - 3), fill=SEAM, width=1)
        if (cx, cy + 1) in word.filled and rng.random() < 0.45:
            draw.line((x0 + 2, y0 + u - 1, x0 + u - 3, y0 + u - 1), fill=SEAM, width=1)
        if rng.random() < 0.1:
            rx, ry = x0 + u // 2, y0 + u // 2
            draw.rectangle((rx - 2, ry - 2, rx + 1, ry + 1), fill=RIVET)
            draw.point((rx - 1, ry - 1), fill=RIVET_SHINE)


def draw_word(text: str, font: dict[str, str], style: Style, size: tuple[int, int], shown_rows: int,
              seed: int, bottom: int | None = None) -> Image.Image:
    rng = random.Random(seed)
    word = layout(text, font, style, size, shown_rows, bottom)
    image = paint(word, style, size, rng)
    add_details(image, word, style, rng)
    return image


def main() -> None:
    TITLE.mkdir(parents=True, exist_ok=True)
    edition = draw_word("DEEP SEA EDITION", SMALL, VERDIGRIS, EDITION_SIZE, EDITION_SHOWN_ROWS, seed=1208,
                        bottom=EDITION_SHOWN_ROWS)
    edition.save(TITLE / "edition.png", optimize=True)
    edition_outline_top = edition.getchannel("A").getbbox()[1]
    logo = draw_word("PACK PACK", BIG, COPPER, LOGO_SIZE, LOGO_SHOWN_ROWS, seed=20261208,
                     bottom=EDITION_TOP_ROW + edition_outline_top - EDITION_GAP)
    logo.save(TITLE / "minecraft.png", optimize=True)
    print(f"wrote {TITLE / 'minecraft.png'} and {TITLE / 'edition.png'}")


if __name__ == "__main__":
    main()

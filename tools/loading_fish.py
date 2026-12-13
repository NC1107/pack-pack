#!/usr/bin/env python3
"""Draw the fish that swims on NeoForge's loading screen in place of its running fox.

    python3 tools/loading_fish.py

The early window draws its fox from a sprite sheet of FRAMES frames stacked top to bottom, each twice as wide as it is
tall, and steps one frame per render tick. The tweaks mod (EarlyWindowFish) uploads this sheet over the fox's texture,
so the fish keeps the fox's place and pace. The frames are small pixel art; the mod samples them with nearest
filtering so the early window's upscale keeps the pixels square.

The fish is the relic sub's colours: a verdigris body, copper fins and tail, the title's near-black outline. Its tail
and fins beat once a loop, it bobs a pixel, and bubbles rise from its mouth. Nothing is random, so a rerun draws the
same pixels.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

REPO = Path(__file__).resolve().parent.parent
SHEET = REPO / "tools" / "tweaks-mod" / "src" / "main" / "resources" / "assets" / "packpack_tweaks" / "textures" / "gui" \
    / "loading_fish.png"

FRAMES = 28
FRAME_SIZE = (64, 32)

OUTLINE = (10, 12, 14, 255)
BACK = (40, 112, 108, 255)
FLANK = (78, 168, 150, 255)
BELLY = (170, 232, 212, 255)
SCALE = (30, 92, 92, 255)
COPPER = (214, 126, 74, 255)
COPPER_DARK = (150, 72, 40, 255)
EYE = (240, 248, 244, 255)
PUPIL = (10, 12, 14, 255)
GILL = (24, 74, 74, 255)
BUBBLE = (190, 240, 236, 230)
BUBBLE_SHINE = (255, 255, 255, 255)

# The body's middle and half axes, and where the tail joins it, in frame pixels.
BODY_X, BODY_Y, BODY_RX, BODY_RY = 36, 15, 14, 7
TAIL_ROOT = 23
TAIL_TIP = 9
BUBBLES = ((0.0, 55), (0.5, 59))


def body_mask(bob: int) -> Image.Image:
    mask = Image.new("L", FRAME_SIZE, 0)
    draw = ImageDraw.Draw(mask)
    y = BODY_Y + bob
    draw.ellipse((BODY_X - BODY_RX, y - BODY_RY, BODY_X + BODY_RX, y + BODY_RY), fill=255)
    return mask


def tail(draw: ImageDraw.ImageDraw, phase: float, bob: int) -> None:
    """A forked fan from the body's back end; its tip swings up and down with the beat."""
    y = BODY_Y + bob
    swing = round(4 * math.sin(phase))
    draw.polygon([(TAIL_ROOT + 3, y - 2), (TAIL_TIP, y - 8 + swing), (TAIL_TIP + 4, y + swing),
                  (TAIL_TIP, y + 8 + swing), (TAIL_ROOT + 3, y + 2)], fill=COPPER)
    draw.line([(TAIL_ROOT + 1, y + swing // 2), (TAIL_TIP + 5, y + swing)], fill=COPPER_DARK)
    draw.line([(TAIL_ROOT + 1, y - 1), (TAIL_TIP + 2, y - 6 + swing)], fill=COPPER_DARK)
    draw.line([(TAIL_ROOT + 1, y + 1), (TAIL_TIP + 2, y + 6 + swing)], fill=COPPER_DARK)


def fins(draw: ImageDraw.ImageDraw, phase: float, bob: int) -> None:
    y = BODY_Y + bob
    lift = round(1.5 * math.sin(phase + math.pi / 2))
    draw.polygon([(30, y - BODY_RY + 1), (36, y - BODY_RY - 4 - lift), (43, y - BODY_RY - 3 - lift),
                  (42, y - BODY_RY + 1)], fill=COPPER)
    draw.polygon([(30, y + BODY_RY - 1), (33, y + BODY_RY + 3 + lift), (37, y + BODY_RY - 1)], fill=COPPER)


def paint_body(image: Image.Image, mask: Image.Image, bob: int) -> None:
    """Back to belly in bands, with a row of darker scales along the back and a gill line."""
    pixels = image.load()
    shape = mask.load()
    top = BODY_Y + bob - BODY_RY
    for x in range(FRAME_SIZE[0]):
        for y in range(FRAME_SIZE[1]):
            if not shape[x, y]:
                continue
            depth = (y - top) / (2 * BODY_RY)
            colour = BACK if depth < 0.3 else FLANK if depth < 0.62 else BELLY
            if depth < 0.5 and (x + 2 * y) % 5 == 0 and x < BODY_X + BODY_RX - 5:
                colour = SCALE
            pixels[x, y] = colour
    draw = ImageDraw.Draw(image)
    gill_x = BODY_X + 4
    draw.arc((gill_x - 4, BODY_Y + bob - 5, gill_x + 2, BODY_Y + bob + 5), 300, 60, fill=GILL)


def eye(draw: ImageDraw.ImageDraw, bob: int) -> None:
    x, y = BODY_X + 10, BODY_Y + bob - 2
    draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill=EYE)
    draw.point((x + 1, y), fill=PUPIL)
    draw.point((x + 1, y - 1), fill=PUPIL)


def bubbles(image: Image.Image, loop: float) -> None:
    """Bubbles leave the mouth and rise to the top of the frame, growing a little, one after another."""
    draw = ImageDraw.Draw(image)
    for offset, x in BUBBLES:
        t = (loop + offset) % 1.0
        y = round(BODY_Y - t * (BODY_Y - 4))
        bx = x + round(math.sin(t * 2 * math.pi * 2))
        if t < 0.45:
            draw.rectangle((bx, y, bx + 1, y + 1), fill=BUBBLE)
            draw.point((bx, y), fill=BUBBLE_SHINE)
        else:
            draw.ellipse((bx - 2, y - 2, bx + 2, y + 2), outline=BUBBLE)
            draw.point((bx - 1, y - 1), fill=BUBBLE_SHINE)


def frame(index: int) -> Image.Image:
    loop = index / FRAMES
    phase = 2 * math.pi * loop
    bob = round(math.sin(phase))
    fish = Image.new("RGBA", FRAME_SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(fish)
    tail(draw, phase, bob)
    fins(draw, phase, bob)
    mask = body_mask(bob)
    paint_body(fish, mask, bob)
    eye(draw, bob)
    outline = fish.getchannel("A").point(lambda a: 255 if a else 0).filter(ImageFilter.MaxFilter(3))
    out = Image.new("RGBA", FRAME_SIZE, (0, 0, 0, 0))
    out.paste(OUTLINE, (0, 0), outline)
    out.alpha_composite(fish)
    bubbles(out, loop)
    return out


def sheet() -> Image.Image:
    image = Image.new("RGBA", (FRAME_SIZE[0], FRAME_SIZE[1] * FRAMES), (0, 0, 0, 0))
    for index in range(FRAMES):
        image.paste(frame(index), (0, index * FRAME_SIZE[1]))
    return image


def main() -> None:
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    sheet().save(SHEET, optimize=True)
    print(f"wrote {SHEET}")


if __name__ == "__main__":
    main()

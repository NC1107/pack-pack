"""Contact sheets: many frames of a run on a few pictures, each with its label, so a person or an agent sees them all."""

from __future__ import annotations

from pathlib import Path

COLUMNS, ROWS = 4, 5
CELL = (480, 270)
LABEL_HEIGHT = 18


def contact_sheets(frames: list[tuple[str, Path]], folder: Path, columns: int = COLUMNS, rows: int = ROWS) -> list[Path]:
    from PIL import Image, ImageDraw
    folder.mkdir(parents=True, exist_ok=True)
    per_sheet, sheets = columns * rows, []
    for first in range(0, len(frames), per_sheet):
        part = frames[first:first + per_sheet]
        used_rows = -(-len(part) // columns)
        picture = Image.new("RGB", (columns * CELL[0], used_rows * (CELL[1] + LABEL_HEIGHT)), "black")
        draw = ImageDraw.Draw(picture)
        for i, (label, path) in enumerate(part):
            x, y = i % columns * CELL[0], i // columns * (CELL[1] + LABEL_HEIGHT)
            with Image.open(path) as frame:
                picture.paste(frame.convert("RGB").resize(CELL), (x, y + LABEL_HEIGHT))
            draw.text((x + 4, y + 3), label, fill="white")
        sheets.append(folder / f"sheet-{len(sheets) + 1:02d}.jpg")
        picture.save(sheets[-1], quality=88)
    return sheets

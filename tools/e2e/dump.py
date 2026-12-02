"""What an UNKNOWN diagnosis leaves behind: the last samples, and a picture of the keel over both floors.

terrain_track.png plots, against the distance the ship travelled, its keel (blue), the floor's top face as
the mod read it (red) and as the oracle read it (green). Where blue meets a floor line, the hull touched
it; where red and green part, the two sources disagree. It is drawn with numpy and zlib, so the engine
still needs no plotting package.
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

import numpy as np

from e2e.diagnose import Diagnosis

WIDTH, HEIGHT, MARGIN = 800, 300, 10
BACKGROUND = (255, 255, 255)
SERIES = {"keel": (40, 90, 200), "mod_surface": (200, 50, 40), "oracle_surface": (40, 150, 60)}


def write_dump(diagnosis: Diagnosis, directory: Path) -> list[Path]:
    """Write last_samples.jsonl and terrain_track.png for a diagnosis that carries them; return what was written."""
    written = []
    directory.mkdir(parents=True, exist_ok=True)
    if diagnosis.dump:
        samples = directory / "last_samples.jsonl"
        samples.write_text("".join(json.dumps(s) + "\n" for s in diagnosis.dump), encoding="utf-8")
        written.append(samples)
    if diagnosis.track:
        png = directory / "terrain_track.png"
        png.write_bytes(render_track(diagnosis.track))
        written.append(png)
    return written


def track_series(track: list[dict]) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Distance along the track, and each line's height per sample (NaN where a source had nothing)."""
    distance = [0.0]
    for a, b in zip(track, track[1:], strict=False):
        distance.append(distance[-1] + math.hypot(b["x"] - a["x"], b["z"] - a["z"]))

    def height(row: dict, key: str, plus: float = 0.0) -> float:
        return math.nan if row.get(key) is None else row[key] + plus

    lines = {
        "keel": np.array([height(r, "keel") for r in track]),
        "mod_surface": np.array([height(r, "mod_floor", 1.0) for r in track]),
        "oracle_surface": np.array([height(r, "oracle_floor", 1.0) for r in track]),
    }
    return np.array(distance), lines


def render_track(track: list[dict]) -> bytes:
    distance, lines = track_series(track)
    image = np.empty((HEIGHT, WIDTH, 3), np.uint8)
    image[:] = BACKGROUND
    known = np.concatenate([v[~np.isnan(v)] for v in lines.values()])
    if len(track) and known.size:
        low, high = float(known.min()) - 1, float(known.max()) + 1
        span = max(distance[-1], 1e-9)
        xs = MARGIN + (distance / span) * (WIDTH - 2 * MARGIN - 1)
        for name, values in lines.items():
            ys = HEIGHT - 1 - MARGIN - (values - low) / (high - low) * (HEIGHT - 2 * MARGIN - 1)
            for i in range(len(values) - 1):
                if not (math.isnan(ys[i]) or math.isnan(ys[i + 1])):
                    draw_line(image, xs[i], ys[i], xs[i + 1], ys[i + 1], SERIES[name])
            for x, y in zip(xs, ys, strict=True):
                if not math.isnan(y):
                    image[int(round(y)), int(round(x))] = SERIES[name]
    return png_bytes(image)


def draw_line(image: np.ndarray, x0: float, y0: float, x1: float, y1: float, colour: tuple[int, int, int]) -> None:
    steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
    for t in np.linspace(0.0, 1.0, steps + 1):
        image[int(round(y0 + (y1 - y0) * t)), int(round(x0 + (x1 - x0) * t))] = colour


def png_bytes(image: np.ndarray) -> bytes:
    height, width, _ = image.shape
    raw = b"".join(b"\x00" + image[row].tobytes() for row in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")

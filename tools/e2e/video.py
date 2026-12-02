"""The voyage video: repair a screen recording, pick the interesting stretches of it, and cut them together.

The recording is a grab of an X display, which now and then reads a frame while the game is swapping buffers and gets
black. `black_frames` finds those, `repair` rewrites the file with each of them replaced by the frame before it (the
timing is kept), and `plan_cuts` and `cut` turn a long recording into a short one from windows of interest.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

PROBE_WIDTH, PROBE_HEIGHT = 160, 90
# A frame whose top rows are this dark is a torn grab: a game frame in the sea is never as dark as that.
BLACK_MEAN = 2.0
BLACK_ROWS = 40
X264 = ("-c:v", "libx264", "-pix_fmt", "yuv420p")


@dataclass(frozen=True)
class Window:
    """A stretch of the recording worth keeping: seconds from its start, what it shows, and the most of it to keep."""

    start: float
    end: float
    label: str
    keep: float = 1e9

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    label: str

    @property
    def length(self) -> float:
        return self.end - self.start


def black_frames(path: Path) -> tuple[int, list[int]]:
    """The number of frames in a video and the indexes of the ones that are black at the top."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-fps_mode", "passthrough",
                          "-vf", f"scale={PROBE_WIDTH}:{PROBE_HEIGHT},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    frames = np.frombuffer(out, dtype=np.uint8).reshape(-1, PROBE_HEIGHT, PROBE_WIDTH)
    top = frames[:, :BLACK_ROWS].mean(axis=(1, 2))
    return len(frames), [int(i) for i in np.flatnonzero(top < BLACK_MEAN)]


def balanced_sum(terms: list[str]) -> str:
    """The terms added as a balanced tree, because ffmpeg's expression parser recurses once per term of a flat sum."""
    if len(terms) == 1:
        return terms[0]
    middle = len(terms) // 2
    return f"({balanced_sum(terms[:middle])}+{balanced_sum(terms[middle:])})"


def drop_filter(bad: list[int], fps: int) -> str:
    """A filter graph that drops the given frames and fills each gap with the frame before it, keeping the timing."""
    if not bad:
        return f"fps={fps}"
    dropped = balanced_sum([f"eq(n,{n})" for n in bad])
    return f"select='not({dropped})',fps={fps}"


def repair(source: Path, target: Path, fps: int = 25, crf: int = 18) -> dict:
    """Write `target` from `source` with its black frames replaced; returns how many there were."""
    total, bad = black_frames(source)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-vf",
                    drop_filter(bad, fps), *X264, "-preset", "veryfast", "-crf", str(crf), str(target)], check=True)
    return {"frames": total, "black": len(bad)}


def plan_cuts(windows: list[Window], total_s: float, low: float = 60.0, high: float = 105.0, pad: float = 3.0,
              cruise: float = 6.0) -> list[Segment]:
    """The stretches of a recording to keep, in order: every window with `pad` seconds around it, merged, cut back to
    each window's `keep` and then to `high` seconds in all, and padded with cruising stretches from the gaps up to `low`.

    A window's `keep` says how much of it is worth showing (a launch is, a long slow crawl is not); when the total is
    over `high`, every segment is shortened by the same share of what it has beyond its smallest useful length."""
    segments: list[Segment] = []
    for window in sorted(windows, key=lambda w: w.start):
        start = max(0.0, window.start - pad)
        end = min(total_s, start + min(window.length + 2 * pad, window.keep + 2 * pad))
        if segments and start <= segments[-1].end:
            previous = segments[-1]
            segments[-1] = Segment(previous.start, max(previous.end, end), f"{previous.label}, {window.label}")
        else:
            segments.append(Segment(start, end, window.label))
    segments = _fit(segments, high)
    segments = _fill(segments, total_s, low, cruise)
    return _fit(segments, high)


def _fit(segments: list[Segment], high: float) -> list[Segment]:
    total = sum(s.length for s in segments)
    if total <= high or not segments:
        return segments
    floor = 4.0
    spare = sum(max(0.0, s.length - floor) for s in segments)
    if not spare:
        return segments
    share = min(1.0, (total - high) / spare)
    return [Segment(s.start, s.start + s.length - max(0.0, s.length - floor) * share, s.label) for s in segments]


def _fill(segments: list[Segment], total_s: float, low: float, cruise: float) -> list[Segment]:
    """Add `cruise` seconds from the middle of the longest gaps until the total reaches `low`."""
    segments = list(segments)
    while sum(s.length for s in segments) < low:
        gaps = []
        edges = [0.0, *[edge for s in segments for edge in (s.start, s.end)], total_s]
        for a, b in zip(edges[0::2], edges[1::2], strict=True):
            if b - a > cruise + 1.0:
                gaps.append((b - a, a, b))
        if not gaps:
            break
        _, a, b = max(gaps)
        middle = (a + b) / 2
        segments.append(Segment(middle - cruise / 2, middle + cruise / 2, "cruise"))
        segments.sort(key=lambda s: s.start)
    return segments


def cut(source: Path, segments: list[Segment], target: Path, fps: int = 25, crf: int = 20) -> None:
    """Join the segments of `source` into `target`, re-encoded as H.264 at the source's size."""
    parts = "".join(f"[0:v]trim=start={s.start:.3f}:end={s.end:.3f},setpts=PTS-STARTPTS[v{i}];"
                    for i, s in enumerate(segments))
    joined = "".join(f"[v{i}]" for i in range(len(segments)))
    graph = f"{parts}{joined}concat=n={len(segments)}:v=1:a=0,fps={fps}[out]"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-filter_complex", graph,
                    "-map", "[out]", *X264, "-preset", "medium", "-crf", str(crf), "-movflags", "+faststart",
                    str(target)], check=True)


def probe(path: Path) -> dict:
    """Width, height, frame rate, codec and duration of a video's first stream."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate,codec_name,nb_frames:format=duration", "-of", "json",
                          str(path)], capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    numerator, denominator = stream["r_frame_rate"].split("/")
    return {"width": stream["width"], "height": stream["height"], "fps": float(numerator) / float(denominator),
            "codec": stream["codec_name"], "seconds": float(data["format"]["duration"]),
            "frames": int(stream.get("nb_frames") or 0)}

"""Render the inside of a dome to pictures, from a world's region files or from a planned layout, without the game.

    python3 tools/dome_view.py region <region dir> <cx> <cy> <cz> <radius> <out dir> [--door X Y Z]
    python3 tools/dome_view.py plan <plan.json> <out dir>

A plan file is what `DomeCityPreview` (tweaks mod, `./gradlew domeCityPreview`) writes: the blocks the first dome's
city generator puts in a dome, so a layout can be judged before a server is booted, and the same pictures of the
generated world show what the game made of it. Each run writes a map from above, the same map cut away at head height
on the street and on the walkway storey, two cut-away views from opposite corners and a cross section each way through
the middle. The airlock's pier is drawn too, glass and all, out to its door (the lower block `--door` names; a plan
file has it): it is the way into the city.
"""

from __future__ import annotations

import argparse
import colorsys
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import airlock_pier
import world_layers as layers

REPO = Path(__file__).resolve().parent.parent
CLIENT_JAR = REPO / ".cache/minecraft/versions/1.21.1/1.21.1.jar"
JAR_DIRS = (REPO / "run/server/mods", REPO / ".cache")

# Cut-away maps: everything up to a player's head on the street, and on the city's walkway storey, whose floor is
# three storeys of five over the street (DomeCity.WALK_STOREY), so the bridges and what they land on show.
STREET_CUT = 3
WALKWAY_CUT = 3 * 5 + 3
# Never drawn: what a player looks through.
SEE_THROUGH = {"minecraft:air", "minecraft:cave_air", "minecraft:light", "minecraft:void_air", "minecraft:barrier",
               "minecraft:structure_void"}
SHELL = {"packpack_tweaks:dome_glass"}
FIXED = {
    "minecraft:water": (52, 92, 190), "minecraft:lava": (220, 110, 20),
    "packpack_tweaks:dome_glass": (120, 170, 190), "packpack_tweaks:dome_hull": (70, 80, 90),
    "packpack_tweaks:dome_airlock": (230, 200, 60), "packpack_tweaks:council_terminal": (240, 60, 200),
    "minecraft:grass_block": (96, 150, 60), "minecraft:short_grass": (100, 160, 60), "minecraft:tall_grass": (100, 160, 60),
    "minecraft:moss_carpet": (90, 120, 50), "minecraft:moss_block": (90, 120, 50),
    "minecraft:oak_leaves": (70, 120, 40), "minecraft:spruce_leaves": (50, 90, 50), "minecraft:birch_leaves": (110, 150, 70),
    "minecraft:jungle_leaves": (60, 130, 40), "minecraft:azalea_leaves": (90, 130, 50), "minecraft:vine": (60, 110, 40),
    "minecraft:chest": (160, 110, 40), "minecraft:barrel": (130, 95, 55),
}


class Colours:
    """The average colour of a block's texture, from the jars of the pack, else a stable colour of its own."""

    def __init__(self) -> None:
        self.jars: dict[str, zipfile.ZipFile] = {}
        paths = [CLIENT_JAR] if CLIENT_JAR.is_file() else []
        for folder in JAR_DIRS:
            if folder.is_dir():
                paths += sorted(folder.rglob("*.jar"))
        for path in paths:
            try:
                jar = zipfile.ZipFile(path)
            except (zipfile.BadZipFile, OSError):
                continue
            for name in jar.namelist():
                if name.startswith("assets/") and "/textures/block/" in name:
                    namespace = name.split("/")[1]
                    self.jars.setdefault(namespace, jar)
                    break
        self.cache: dict[str, tuple[int, int, int]] = dict(FIXED)

    def texture(self, namespace: str, name: str) -> tuple[int, int, int] | None:
        jar = self.jars.get(namespace)
        if jar is None:
            return None
        try:
            data = jar.read(f"assets/{namespace}/textures/block/{name}.png")
        except KeyError:
            return None
        image = Image.open(io.BytesIO(data)).convert("RGBA")
        pixels = np.asarray(image, dtype=np.float64).reshape(-1, 4)
        if image.height > image.width:
            pixels = pixels[: image.width * image.width]
        solid = pixels[pixels[:, 3] > 32]
        if len(solid) == 0:
            return None
        r, g, b = solid[:, :3].mean(axis=0)
        return int(r), int(g), int(b)

    def __call__(self, block: str) -> tuple[int, int, int]:
        if block in self.cache:
            return self.cache[block]
        namespace, _, name = block.partition(":")
        candidates = [name, name + "_top", name + "_side", name + "_front"]
        for suffix in ("_stairs", "_slab", "_wall", "_fence_gate", "_fence", "_pressure_plate", "_button", "_door",
                       "_trapdoor", "_pane", "_carpet", "_wall_sign", "_sign", "_hanging_sign", "_wall_torch",
                       "_chair", "_table", "_desk", "_counter", "_cupboard", "_drawer", "_shelf", "_bench",
                       "_side_table", "_nightstand", "_couch", "_dining_bench", "_corner_trim", "_pillar_trim",
                       "_stool", "_tall_stool", "_sofa", "_lamp", "_curtain", "_flower_box", "_shutter", "_cushion"):
            if name.endswith(suffix):
                base = name[: -len(suffix)]
                candidates += [base, base + "_planks", base + "s", base + "_block", base + "_top", base.replace("_brick", "_bricks"),
                               base + "_wool", base + "_terracotta"]
        if "brick" in name:
            candidates.append(name.replace("brick", "bricks"))
        colour = None
        for candidate in candidates:
            colour = self.texture(namespace, candidate) or self.texture("minecraft", candidate)
            if colour:
                break
        if colour is None:
            digest = hashlib.sha1(block.encode(), usedforsecurity=False).digest()  # NOSONAR a stable colour per block id, nothing secret
            r, g, b = colorsys.hsv_to_rgb(digest[0] / 255, 0.35, 0.55 + digest[1] / 255 * 0.3)
            colour = (int(r * 255), int(g * 255), int(b * 255))
        self.cache[block] = colour
        return colour


class Volume:
    """A box of blocks: a palette and an array of indices (y, z, x) from a minimum corner."""

    def __init__(self, palette: list[str], ids: np.ndarray, origin: tuple[int, int, int]):
        self.palette = palette
        self.ids = ids
        self.origin = origin

    @staticmethod
    def from_region(region_dir: Path, centre: tuple[int, int, int], radius: int, below: int = 12, margin: int = 2) -> "Volume":
        from region import Region, section_ids

        cx, cy, cz = centre
        x0, z0, y0 = cx - radius - margin, cz - radius - margin, cy - below
        size_x = size_z = 2 * (radius + margin) + 1
        size_y = radius + below + 3
        index: dict[str, int] = {"minecraft:air": 0}
        ids = np.zeros((size_y, size_z, size_x), dtype=np.int32)
        region = Region(region_dir)
        for chunk_x in range(x0 >> 4, ((x0 + size_x - 1) >> 4) + 1):
            for chunk_z in range(z0 >> 4, ((z0 + size_z - 1) >> 4) + 1):
                chunk = region.chunk(chunk_x, chunk_z)
                if chunk is None:
                    continue
                for section in chunk["sections"]:
                    sy = section["Y"] * 16
                    if sy + 15 < y0 or sy > y0 + size_y - 1:
                        continue
                    palette, local = section_ids(section)
                    remap = np.array([index.setdefault(name, len(index)) for name in palette], dtype=np.int32)
                    blocks = remap[local]
                    for ly in range(16):
                        wy = sy + ly - y0
                        if not 0 <= wy < size_y:
                            continue
                        bx0, bz0 = chunk_x * 16 - x0, chunk_z * 16 - z0
                        xs = slice(max(0, bx0), min(size_x, bx0 + 16))
                        zs = slice(max(0, bz0), min(size_z, bz0 + 16))
                        ids[wy, zs, xs] = blocks[ly, zs.start - bz0:zs.stop - bz0, xs.start - bx0:xs.stop - bx0]
        return Volume(list(index), ids, (x0, y0, z0))

    @staticmethod
    def from_plan(path: Path) -> tuple["Volume", dict]:
        data = json.loads(path.read_text())  # NOSONAR a local tool reading the file its user names
        x0, y0, z0 = data["origin"]
        size_x, size_y, size_z = data["size"]
        ids = np.array(data["blocks"], dtype=np.int32).reshape(size_y, size_z, size_x)
        palette = [state.split("[")[0] for state in data["palette"]]
        return Volume(palette, ids, (x0, y0, z0)), data

    def names(self) -> np.ndarray:
        return np.array(self.palette, dtype=object)


def visible_mask(volume: Volume, centre: tuple[int, int, int], radius: float, keep_shell: bool,
                 pier: dict[tuple[int, int, int], str] | None = None) -> np.ndarray:
    """What is drawn: the solid blocks inside the shell, and every block of the airlock's pier, its glass included."""
    names = volume.names()
    air = np.array([name in SEE_THROUGH for name in names])[volume.ids]
    hidden = np.array([name in SEE_THROUGH or (not keep_shell and name in SHELL) for name in names])
    solid = ~hidden[volume.ids]
    x0, y0, z0 = volume.origin
    size_y, size_z, size_x = volume.ids.shape
    ys, zs, xs = np.meshgrid(np.arange(size_y) + y0, np.arange(size_z) + z0, np.arange(size_x) + x0, indexing="ij")
    inside = (xs - centre[0]) ** 2 + (zs - centre[2]) ** 2 + (ys - centre[1]) ** 2 <= (radius + 0.5) ** 2
    mask = solid & inside
    for x, y, z in pier or ():
        at = (y - y0, z - z0, x - x0)
        if all(0 <= i < n for i, n in zip(at, mask.shape, strict=True)):
            mask[at] = not air[at]
    return mask


def shade(colour: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(c * factor))) for c in colour)


def top_map(volume: Volume, mask: np.ndarray, colours: Colours, scale: int = 6, marks: list[tuple[int, int, str]] = ()) -> Image.Image:
    size_y, size_z, size_x = mask.shape
    image = Image.new("RGB", (size_x * scale, size_z * scale), (18, 26, 38))
    draw = ImageDraw.Draw(image)
    has = mask.any(axis=0)
    top = size_y - 1 - np.argmax(mask[::-1], axis=0)
    floor = int(np.median(top[has])) if has.any() else 0
    for z in range(size_z):
        for x in range(size_x):
            if not has[z, x]:
                continue
            y = top[z, x]
            name = volume.palette[volume.ids[y, z, x]]
            light = 0.8 + min(0.6, (y - floor) * 0.012)
            if x > 0 and has[z, x - 1] and top[z, x - 1] > y:
                light *= 0.75
            if z > 0 and has[z - 1, x] and top[z - 1, x] > y:
                light *= 0.8
            draw.rectangle([x * scale, z * scale, x * scale + scale - 1, z * scale + scale - 1], fill=shade(colours(name), light))
    for x, z, label in marks:
        px, pz = (x - volume.origin[0]) * scale, (z - volume.origin[2]) * scale
        draw.ellipse([px - 5, pz - 5, px + 5, pz + 5], outline=(255, 40, 40), width=2)
        draw.text((px + 7, pz - 6), label, fill=(255, 255, 255))
    return image


def iso(volume: Volume, mask: np.ndarray, colours: Colours, turn: int = 0, scale: int = 4, cut: dict | None = None) -> Image.Image:
    """A cut-away isometric view: every exposed face of the visible blocks, back to front. `turn` is the number of
    quarter turns of the dome before it is drawn, so the four corners can be looked from."""
    ids = volume.ids
    if cut is not None:
        mask = mask.copy()
        size_y, size_z, size_x = mask.shape
        if "max_x" in cut:
            mask[:, :, cut["max_x"] - volume.origin[0]:] = False
    ids = np.rot90(ids, turn, axes=(1, 2))
    mask = np.rot90(mask, turn, axes=(1, 2))
    size_y, size_z, size_x = mask.shape
    pad = np.pad(mask, 1)
    top_open = ~pad[2:, 1:-1, 1:-1]
    south_open = ~pad[1:-1, 2:, 1:-1]
    east_open = ~pad[1:-1, 1:-1, 2:]
    hw, hh, vh = scale * 2, scale, scale * 2
    width = (size_x + size_z) * hw + 2 * hw
    height = (size_x + size_z) * hh + size_y * vh + 4 * vh
    image = Image.new("RGB", (width, height), (14, 22, 34))
    draw = ImageDraw.Draw(image)
    ox, oy = size_z * hw + hw, size_y * vh + 2 * vh
    palette_colours = [colours(name) for name in volume.palette]
    order = np.argwhere(mask & (top_open | south_open | east_open))
    # Back to front: far (small x + z) and low first.
    order = order[np.lexsort((order[:, 0], order[:, 1] + order[:, 2]))]
    for y, z, x in order:
        colour = palette_colours[ids[y, z, x]]
        px = ox + (x - z) * hw
        py = oy + (x + z) * hh - y * vh
        if top_open[y, z, x]:
            draw.polygon([(px, py - hh), (px + hw, py), (px, py + hh), (px - hw, py)], fill=shade(colour, 1.05))
        if south_open[y, z, x]:
            draw.polygon([(px - hw, py), (px, py + hh), (px, py + hh + vh), (px - hw, py + vh)], fill=shade(colour, 0.78))
        if east_open[y, z, x]:
            draw.polygon([(px, py + hh), (px + hw, py), (px + hw, py + vh), (px, py + hh + vh)], fill=shade(colour, 0.62))
    return crop(image)


def crop(image: Image.Image, margin: int = 12) -> Image.Image:
    """The picture without the empty background round it."""
    background = Image.new("RGB", image.size, image.getpixel((0, 0)))
    from PIL import ImageChops
    bbox = ImageChops.difference(image, background).getbbox()
    if not bbox:
        return image
    return image.crop((max(0, bbox[0] - margin), max(0, bbox[1] - margin), min(image.width, bbox[2] + margin), min(image.height, bbox[3] + margin)))


def section(volume: Volume, mask: np.ndarray, colours: Colours, along_x: bool, at: int, scale: int = 6) -> Image.Image:
    """A slice through the dome at one x (or z): what stands on the line, seen from the side."""
    size_y, size_z, size_x = mask.shape
    width = size_z if along_x else size_x
    image = Image.new("RGB", (width * scale, size_y * scale), (14, 22, 34))
    draw = ImageDraw.Draw(image)
    for depth in range(0, 6):
        for u in range(width):
            for y in range(size_y):
                index = (y, u, at - volume.origin[0] + depth) if along_x else (y, at - volume.origin[2] + depth, u)
                if not all(0 <= i < s for i, s in zip(index, mask.shape, strict=True)) or not mask[index]:
                    continue
                if depth and any(mask[(y, u, at - volume.origin[0] + d) if along_x else (y, at - volume.origin[2] + d, u)] for d in range(depth)):
                    continue
                colour = shade(colours(volume.palette[volume.ids[index]]), 1.0 - depth * 0.12)
                py = (size_y - 1 - y) * scale
                draw.rectangle([u * scale, py, u * scale + scale - 1, py + scale - 1], fill=colour)
    return image


def pier_cells(centre: tuple[int, int, int], door: tuple[int, int, int] | None) -> dict[tuple[int, int, int], str]:
    """The airlock's pier whose door's lower block is `door`, as Lost Cities builds it."""
    return airlock_pier.cells(door, airlock_pier.out_of((centre[0], centre[2]), door)) if door else {}


def render(volume: Volume, centre: tuple[int, int, int], radius: float, out: Path, marks: list[tuple[int, int, str]],
           prefix: str = "", door: tuple[int, int, int] | None = None) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)  # NOSONAR a local tool writing where its user says
    colours = Colours()
    mask = visible_mask(volume, centre, radius - 0.5, keep_shell=False, pier=pier_cells(centre, door))
    # Only what stands on or over the street: the ground under it is the same everywhere.
    street = centre[1] - volume.origin[1]
    floor_only = mask.copy()
    floor_only[: max(0, street - 1)] = False
    written = []
    street_cut = floor_only.copy()
    street_cut[street + STREET_CUT:] = False
    walkway_cut = floor_only.copy()
    walkway_cut[street + WALKWAY_CUT:] = False
    pictures = {
        "map": top_map(volume, floor_only, colours, marks=marks),
        "map_street": top_map(volume, street_cut, colours, marks=marks),
        "map_walkway": top_map(volume, walkway_cut, colours, marks=marks),
        "iso_a": iso(volume, floor_only, colours, 0),
        "iso_b": iso(volume, floor_only, colours, 2),
        "section_x": section(volume, floor_only, colours, True, centre[0]),
        "section_z": section(volume, floor_only, colours, False, centre[2]),
    }
    for name, picture in pictures.items():
        path = out / f"{prefix}{name}.png"
        picture.save(path)
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="source", required=True)
    region = sub.add_parser("region")
    region.add_argument("region_dir", type=Path)
    region.add_argument("cx", type=int)
    region.add_argument("cy", type=int)
    region.add_argument("cz", type=int)
    region.add_argument("radius", type=int)
    region.add_argument("out", type=Path)
    region.add_argument("--door", type=int, nargs=3, help="the lower block of the airlock's door, to draw its pier")
    plan = sub.add_parser("plan")
    plan.add_argument("plan", type=Path)
    plan.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.source == "region":
        centre = (args.cx, args.cy, args.cz)
        door = tuple(args.door) if args.door else None
        volume = Volume.from_region(args.region_dir, centre, args.radius, margin=layers.AIRLOCK_PIER + 4 if door else 2)
        marks = [(door[0], door[2], "airlock")] if door else []
        paths = render(volume, centre, args.radius, args.out, marks, door=door)
    else:
        volume, data = Volume.from_plan(args.plan)
        centre = tuple(data["centre"])
        # A plan's door is where the pier leaves the glass, one block over the street.
        mouth = data["door"]
        out = airlock_pier.out_of((centre[0], centre[2]), mouth)
        door = (mouth[0] + out[0] * layers.AIRLOCK_PIER, mouth[1] + layers.AIRLOCK_RISE, mouth[2] + out[1] * layers.AIRLOCK_PIER)
        paths = render(volume, centre, data["radius"], args.out, [(door[0], door[2], "airlock")], door=door)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()

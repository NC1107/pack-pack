import numpy as np
import pytest

import build_worldgen as wg
import worldgen_integrity as wi
from region import Region
from worldgen_scan import Start


class FakeRegion(Region):
    """Chunks held in memory, as the dicts the region reader returns."""

    def __init__(self, chunks: dict[tuple[int, int], dict]):
        super().__init__(None)
        self.stored = chunks

    def chunk(self, cx, cz, any_status=False):
        chunk = self.stored.get((cx, cz))
        return chunk if chunk and (any_status or chunk["Status"] == "minecraft:full") else None


def section(sy: int, blocks: dict[tuple[int, int, int], str], default: str = "minecraft:water") -> dict:
    """A section filled with `default` and the blocks at local (x, y, z) in `blocks`."""
    palette = [default, *sorted(set(blocks.values()))]
    ids = np.zeros((16, 16, 16), np.uint64)
    for (x, y, z), name in blocks.items():
        ids[y, z, x] = palette.index(name)
    bits = max(4, (len(palette) - 1).bit_length())
    flat = ids.reshape(-1)
    words = [sum(int(flat[w * (64 // bits) + i]) << (i * bits) for i in range(64 // bits) if w * (64 // bits) + i < 4096)
            for w in range((4096 + 64 // bits - 1) // (64 // bits))]
    words = [w - (1 << 64) if w >= 1 << 63 else w for w in words]
    return {"Y": sy, "block_states": {"palette": [{"Name": n} for n in palette], "data": words}}


def chunk(status: str, sections: list[dict], block_entities=(), structures=None) -> dict:
    return {"Status": f"minecraft:{status}", "sections": sections, "block_entities": list(block_entities),
            "structures": {"starts": structures or {}}}


def entity(entity_id: str, x: int, y: int, z: int) -> dict:
    return {"id": entity_id, "x": x, "y": y, "z": z}


def test_corridors_follow_the_dome_grid():
    assert wi.TUBE_SPACING == 1024 and wi.TUBE_ORIGIN == (640, 128)
    # The live world's temple on the tube from dome (640, 128) north: x 640..656, z -432..-411.
    assert wi.crosses_tube(Start("temple", (40, -27), (640, -432, 656, -411)))
    # A structure just west of the column, or between two rows, is clear of every tube.
    assert not wi.crosses_tube(Start("ruin", (30, -27), (600, -432, 639, -411)))
    assert wi.crosses_tube(Start("ruin", (30, -27), (600, -432, 640, -411)))
    assert not wi.crosses_tube(Start("ruin", (50, -27), (700, -432, 900, -300)))
    assert wi.crosses_tube(Start("long ship", (44, 8), (700, 100, 900, 130)))
    # Wide enough to straddle the next corridor too.
    assert wi.crosses_tube(Start("big", (50, 20), (656, 200, 1700, 300)))


@pytest.mark.parametrize("edge", [640 + 15, 640 + 1024 + 15, 640 - 1024 + 15])
def test_a_corridor_is_sixteen_blocks_wide(edge):
    assert wi.overlaps_corridor(edge, edge, 640)
    assert not wi.overlaps_corridor(edge + 1, edge + 1, 640)


def test_tube_crossings_name_the_structure():
    starts = [Start("minecraft:ocean_ruin_cold", (40, -34), (640, -544, 645, -538)),
              Start("minecraft:shipwreck", (60, -34), (960, -544, 975, -538))]
    assert len(wi.tube_crossings(starts)) == 1 and "ocean_ruin_cold" in wi.tube_crossings(starts)[0]


def test_stale_block_entities_are_found_in_chunks_of_any_status():
    blocks = {(1, 1, 1): "minecraft:spawner", (2, 1, 1): "minecraft:water", (3, 1, 1): "minecraft:suspicious_sand",
              (4, 1, 1): "minecraft:suspicious_sand", (5, 1, 1): "minecraft:air"}
    entities = [entity("minecraft:mob_spawner", 1, 1, 1), entity("minecraft:mob_spawner", 2, 1, 1),
                entity("minecraft:brushable_block", 3, 1, 1), entity("minecraft:brushable_block", 4, 1, 1),
                entity("minecraft:conduit", 5, 1, 1)]
    blocks[(4, 1, 1)] = "minecraft:water"
    for status in ("light", "full"):
        region = FakeRegion({(0, 0): chunk(status, [section(0, blocks)], entities)})
        stale = wi.stale_block_entities(region, [(0, 0)])
        assert [(e.id, e.pos, e.block) for e in stale] == [
            ("minecraft:mob_spawner", (2, 1, 1), "water"), ("minecraft:brushable_block", (4, 1, 1), "water"),
            ("minecraft:conduit", (5, 1, 1), "air")]
        assert stale[0].status == status


def test_a_block_entity_under_another_block_that_holds_entities_is_stale():
    region = FakeRegion({(0, 0): chunk("full", [section(0, {(1, 1, 1): "minecraft:white_stained_glass"})],
                                      [entity("minecraft:mob_spawner", 1, 1, 1)])})
    assert [e.block for e in wi.stale_block_entities(region, [(0, 0)])] == ["white_stained_glass"]


def test_a_chunk_before_the_features_step_holds_nothing_to_judge():
    region = FakeRegion({(0, 0): chunk("noise", [section(0, {})], [entity("minecraft:mob_spawner", 1, 1, 1)])})
    assert wi.stale_block_entities(region, [(0, 0)]) == []


def structure(piece: tuple[int, int, int, int, int, int], sid: str = "underwater_village:temple") -> dict:
    return {sid: {"id": sid, "ChunkX": 0, "ChunkZ": 0, "Children": [{"id": "piece", "BB": list(piece)}]}}


def test_air_in_a_structure_counts_outside_the_tube_and_the_domes_only():
    # A 3 by 3 by 1 layer of air at x 8..10, z 0..2, y 5 in a flooded chunk.
    air = {(x, 5, z): "minecraft:air" for x in range(8, 11) for z in range(0, 3)}
    region = FakeRegion({(0, 0): chunk("full", [section(0, air)], structures=structure((0, 0, 0, 15, 15, 15)))})
    starts = wi.all_starts(region, [(0, 0)])
    assert wi.structure_air(region, starts, [])["underwater_village:temple"] == 9
    dome = {"present": True, "centre": [9.5, 1.5], "radius": 20}
    assert wi.structure_air(region, starts, [dome]) == {}
    absent = {"present": False, "centre": [9.5, 1.5], "radius": 20}
    assert wi.structure_air(region, starts, [absent])["underwater_village:temple"] == 9


def test_air_in_the_bore_of_a_tube_is_not_the_structures():
    x0 = wi.TUBE_ORIGIN[0]
    air = {(x, 5, z): "minecraft:air" for x in range(0, 16) for z in range(0, 16)}
    region = FakeRegion({(x0 // 16, 0): chunk("full", [section(0, air)],
                                              structures=structure((x0, 0, 0, x0 + 15, 15, 15)))})
    assert wi.structure_air(region, wi.all_starts(region, [(x0 // 16, 0)]), []) == {}


def test_air_above_the_sea_and_in_unbuilt_chunks_is_not_counted():
    air = {(x, 5, 1): "minecraft:air" for x in range(8, 11)}
    pieces = structure((0, 0, 0, 15, wi.SEA_LEVEL + 40, 15))
    region = FakeRegion({(0, 0): chunk("noise", [section(0, air)], structures=pieces)})
    assert wi.structure_air(region, wi.all_starts(region, [(0, 0)]), []) == {}
    region = FakeRegion({(0, 0): chunk("full", [section(0, air), section(wi.SEA_LEVEL // 16 + 1, {}, "minecraft:air")],
                                      structures=pieces)})
    assert wi.structure_air(region, wi.all_starts(region, [(0, 0)]), [])["underwater_village:temple"] == 3


def test_the_grid_matches_what_build_worldgen_configures():
    assert wi.SEA_LEVEL == wg.SEA_LEVEL


def test_every_chunk_in_the_region_files_is_listed(tmp_path):
    header = bytearray(8192)
    for index in (0, 33, 1023):
        header[4 * index:4 * index + 3] = (2).to_bytes(3, "big")
    (tmp_path / "r.-1.2.mca").write_bytes(bytes(header))
    assert Region(tmp_path).present_chunks() == [(-32, 64), (-31, 65), (-1, 95)]

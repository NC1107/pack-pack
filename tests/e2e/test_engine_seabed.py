import numpy as np

from e2e import seabed
from e2e.terrain import Heightfield
from region import biome_at


def tops_of(rows: list[str]) -> dict[tuple[int, int], str]:
    names = {"g": seabed.GRAVEL, "s": seabed.SAND}
    return {(x, z): names[c] for z, row in enumerate(rows) for x, c in enumerate(row) if c in names}


def test_patches_join_side_to_side_and_corner_to_corner():
    found = seabed.patches(tops_of(["gg.s.g",
                                    "..gs.g",
                                    "ssss.."]))
    assert sorted(p.size for p in found) == [2, 3]


def test_two_runs_with_a_gap_are_two_patches():
    assert len(seabed.patches(tops_of(["gg.gg"]))) == 2


def test_a_patch_knows_its_centre():
    (patch,) = seabed.patches(tops_of(["ggg"]))
    assert patch.centre == (1.0, 0.0)


def test_chunk_count_of_nine_by_nine_chunks():
    assert seabed.chunk_count((-64, -64, 80, 80)) == 81


def test_a_covered_column_is_found_by_what_is_above_its_gravel():
    field = Heightfield(np.full((3, 1), 10, np.int16), 0, 0)
    (patch,) = seabed.patches({(0, 0): seabed.GRAVEL, (1, 0): seabed.GRAVEL, (2, 0): seabed.GRAVEL})
    solid_at = {(1, 11, 0)}
    assert seabed.buried(field, [patch], lambda x, y, z: (x, y, z) not in solid_at) == [(1, 0)]


def test_a_gravel_column_is_as_deep_as_its_run_of_gravel_from_the_top():
    field = Heightfield(np.array([[10], [10], [10]], np.int16), 0, 0)
    (patch,) = seabed.patches({(0, 0): seabed.GRAVEL, (1, 0): seabed.GRAVEL, (2, 0): seabed.GRAVEL})
    layers = {(0, 0): 4, (1, 0): 1, (2, 0): 9}

    def block_at(x, y, z):
        return seabed.GRAVEL if 10 - y < layers[(x, z)] else seabed.SAND

    assert seabed.depths(field, [patch], block_at) == [4, 1, 8]


def test_the_cover_comes_from_the_biome_lists_of_the_worldgen():
    assert seabed.cover_of("minecraft:warm_ocean") == "sand"
    assert seabed.cover_of("minecraft:ocean") == "mixed"
    assert seabed.cover_of("minecraft:cold_ocean") == "gravel"
    assert seabed.cover_of("minecraft:plains") is None and seabed.cover_of(None) is None


def test_chunks_are_counted_by_the_cover_most_of_their_columns_have():
    cover = {(x, z): ("sand" if x < 16 else "gravel") for x in range(32) for z in range(16)}
    assert seabed.chunks_with_cover(cover, ("sand", "mixed")) == 1


def chunk_with_biomes(palette: list[str], data: list[int] | None, section_y: int = -1) -> dict:
    biomes = {"palette": palette} | ({"data": data} if data is not None else {})
    return {"sections": [{"Y": section_y, "biomes": biomes}]}


def test_a_section_with_one_biome_needs_no_data():
    assert biome_at(chunk_with_biomes(["minecraft:cold_ocean"], None), 5, -14, 9) == "minecraft:cold_ocean"


def test_a_section_with_two_biomes_reads_the_cell_of_the_position():
    cell = (((-14) & 15) >> 2) * 16 + ((9 & 15) >> 2) * 4 + ((5 & 15) >> 2)
    chunk = chunk_with_biomes(["minecraft:ocean", "minecraft:warm_ocean"], [1 << cell])
    assert biome_at(chunk, 5, -14, 9) == "minecraft:warm_ocean"
    assert biome_at(chunk, 9, -14, 9) == "minecraft:ocean"


def test_a_missing_section_has_no_biome():
    assert biome_at(chunk_with_biomes(["minecraft:ocean"], None), 0, 100, 0) is None

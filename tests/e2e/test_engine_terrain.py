import os

import numpy as np
import pytest

from e2e import terrain
from e2e.terrain import NO_DATA, Heightfield

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def test_soft_blocks_are_what_a_hull_sails_through():
    soft = ["minecraft:water", "minecraft:kelp_plant", "minecraft:seagrass", "minecraft:tall_seagrass",
            "minecraft:tube_coral", "minecraft:dead_horn_coral_fan", "minecraft:fire_coral_wall_fan",
            "minecraft:bubble_column", "minecraft:light", "hybrid_aquatic:delesseria_plant", "hybrid_aquatic:harp_sponge",
            "hybrid_aquatic:ping_pong_sponge"]
    hard = ["minecraft:gravel", "minecraft:tube_coral_block", "minecraft:sea_lantern", "minecraft:grass_block",
            "minecraft:stone_brick_slab", "packpack_tweaks:relic_hull", "hybrid_aquatic:oyster_block",
            "minecraft:sea_pickle", "hybrid_aquatic:tube_sponge"]
    assert all(terrain.is_soft(b) for b in soft)
    assert not any(terrain.is_soft(b) for b in hard)


def test_the_committed_soft_list_is_sorted_namespaced_and_read_whole():
    ids = terrain.read_soft(terrain.SOFT_FILE)
    assert ids == sorted(set(ids)) and all(":" in i for i in ids)
    assert terrain.SOFT_FILE.read_text() == terrain.render_soft(ids)


def test_a_block_is_matched_by_its_namespaced_id_with_properties_dropped(tmp_path, monkeypatch):
    listed = tmp_path / "soft_blocks.json"
    listed.write_text(terrain.render_soft(["minecraft:water", "mod:kelp", "other:kelp"]))
    monkeypatch.setattr(terrain, "SOFT_FILE", listed)
    terrain.soft_blocks.cache_clear()
    try:
        assert terrain.is_soft("minecraft:water[level=0]") and terrain.is_soft("water")
        assert terrain.is_soft("mod:kelp") and terrain.is_soft("other:kelp")
        assert not terrain.is_soft("kelp") and not terrain.is_soft("minecraft:kelp") and not terrain.is_soft("mod:water")
    finally:
        terrain.soft_blocks.cache_clear()


def test_a_missing_or_malformed_soft_list_says_how_to_make_it(tmp_path, monkeypatch):
    monkeypatch.setattr(terrain, "SOFT_FILE", tmp_path / "none.json")
    terrain.soft_blocks.cache_clear()
    try:
        with pytest.raises(terrain.SoftListMissing, match="soft-blocks --update"):
            terrain.is_soft("minecraft:water")
    finally:
        terrain.soft_blocks.cache_clear()
    bad = tmp_path / "bad.json"
    bad.write_text('["water"]')
    with pytest.raises(ValueError, match="namespaced"):
        terrain.read_soft(bad)


def test_the_mismatch_report_names_the_added_and_removed_ids():
    added, removed = terrain.diff_soft(["a:x", "a:y", "b:z"], ["a:x", "b:w"])
    assert (added, removed) == (["a:y", "b:z"], ["b:w"])
    report = terrain.soft_report(added, removed)
    assert "2 now soft: a:y, b:z" in report and "1 no longer soft: b:w" in report
    assert terrain.soft_report([], []) == ""
    many = terrain.soft_report([f"m:b{i}" for i in range(20)], [])
    assert "(+8 more)" in many and "m:b11" in many and "m:b12" not in many


def test_rendering_a_soft_list_is_sorted_unique_and_stable():
    text = terrain.render_soft(["b:b", "a:a", "b:b"])
    assert text == '[\n  "a:a",\n  "b:b"\n]\n'
    assert terrain.render_soft([]) == "[]\n"


def test_the_soft_digest_follows_the_committed_file(tmp_path, monkeypatch):
    first = terrain.soft_digest()
    other = tmp_path / "soft_blocks.json"
    other.write_text("[]\n")
    monkeypatch.setattr(terrain, "SOFT_FILE", other)
    assert terrain.soft_digest() != first


def section(y: int, layers: dict[int, str], default: str = "minecraft:water") -> dict:
    """A chunk section holding one block type per layer (y within the section)."""
    palette = [default, *sorted(set(layers.values()))]
    bits = 4
    ids = np.zeros((16, 16, 16), np.uint64)
    for ly, name in layers.items():
        ids[ly] = palette.index(name)
    flat = ids.reshape(-1).astype(np.uint64)
    words = np.zeros(4096 // 16, np.uint64)
    for i in range(16):
        words |= flat[i::16] << np.uint64(i * bits)
    return {"Y": y, "block_states": {"palette": [{"Name": n} for n in palette], "data": [int(w) for w in words]}}


def test_a_column_top_ignores_plants_above_the_ground():
    chunk = {"sections": [section(0, {0: "minecraft:gravel", 1: "minecraft:gravel", 2: "minecraft:kelp_plant",
                                      3: "minecraft:kelp_plant", 4: "minecraft:tube_coral"})]}
    tops, ids = terrain.chunk_tops(chunk, 0, 0, names=(names := {}))
    assert set(tops.ravel()) == {1}
    assert {n for n, i in names.items() if i == ids[0, 0]} == {"minecraft:gravel"}


def test_masked_blocks_do_not_count_and_columns_with_nothing_are_unknown():
    chunk = {"sections": [section(0, {0: "minecraft:gravel", 1: "minecraft:relic"})]}
    tops, _ = terrain.chunk_tops(chunk, 2, 3, mask={(2 * 16 + 5, 1, 3 * 16 + 7)})
    assert tops[7, 5] == 0 and tops[0, 0] == 1
    empty = {"sections": [section(0, {}, default="minecraft:water")]}
    assert (terrain.chunk_tops(empty, 0, 0)[0] == NO_DATA).all()


def test_sections_above_the_limit_are_not_read():
    chunk = {"sections": [section(0, {0: "minecraft:gravel"}), section(10, {0: "minecraft:stone"})]}
    assert terrain.chunk_tops(chunk, 0, 0, y_max=150)[0].max() == 0
    assert terrain.chunk_tops(chunk, 0, 0, y_max=200)[0].max() == 160


def test_surface_is_the_upper_face_and_unknown_is_nan():
    field = Heightfield(np.array([[0, 5], [NO_DATA, 7]], np.int16), 10, 20)
    surface = field.surface([10.4, 10.4, 11.9, 11.0, 9.0], [20.2, 21.9, 20.0, 21.5, 20.0])
    assert surface[:2].tolist() == [1.0, 6.0]
    assert np.isnan(surface[2:]).tolist() == [True, False, True]
    assert field.top(11, 21) == 7 and field.top(0, 0) == NO_DATA


def test_flattened_replaces_only_the_box():
    field = Heightfield(np.full((10, 10), 9, np.int16), 0, 0)
    flat = field.flattened((2, 3, 5, 6), -14)
    assert (flat.tops[2:5, 3:6] == -14).all() and flat.tops.sum() == 9 * 100 - 23 * 9
    assert (field.tops == 9).all()


def test_the_real_ridge_slice_loads_with_its_origin():
    field = Heightfield.load(__import__("pathlib").Path(FIXTURES) / "ridge_slice.npy")
    assert field.bounds == (20, -30, 261, 30)
    assert -16 <= field.top(60, 0) <= -14 and field.top(150, 0) > 0


def test_cache_key_changes_when_a_region_file_is_rewritten(tmp_path):
    region = tmp_path / "region"
    region.mkdir()
    (region / "r.0.0.mca").write_bytes(b"a")
    bounds = (0, 0, 64, 64)
    first = terrain.cache_key(region, bounds, frozenset(), 150)
    assert first == terrain.cache_key(region, bounds, frozenset(), 150)
    os.utime(region / "r.0.0.mca", ns=(1, 1))
    assert terrain.cache_key(region, bounds, frozenset(), 150) != first
    assert terrain.cache_key(region, bounds, frozenset({(1, 2, 3)}), 150) != first


def test_floor_heightfield_reuses_its_cache(tmp_path, monkeypatch):
    region = tmp_path / "region"
    region.mkdir()
    (region / "r.0.0.mca").write_bytes(b"a")
    reads = []

    class FakeRegion:
        def __init__(self, path):
            pass

        def chunk(self, cx, cz):
            reads.append((cx, cz))
            return {"sections": [section(0, {0: "minecraft:gravel"})]}

    monkeypatch.setattr(terrain, "Region", FakeRegion)
    first = terrain.floor_heightfield(region, (0, 0, 32, 16), cache_dir=tmp_path / "cache")
    assert len(reads) == 2 and first.tops.shape == (32, 16) and (first.tops == 0).all()
    again = terrain.floor_heightfield(region, (0, 0, 32, 16), cache_dir=tmp_path / "cache")
    assert len(reads) == 2 and again.block(3, 3) == "minecraft:gravel"


def test_start_sub_mask_lies_in_the_world_around_spawn():
    mask = terrain.start_sub_mask()
    assert mask and all(-40 < x < 40 and -14 <= y < 20 and -40 < z < 40 for x, y, z in mask)


def test_a_chunk_that_no_region_file_holds_is_missing(tmp_path):
    assert terrain.missing_chunks(tmp_path, {(5, 0), (6, 0)}) == [(5, 0), (6, 0)]
    assert terrain.missing_chunks(tmp_path, set()) == []

from pathlib import Path

import pytest

from e2e import airlock, spawn_check


def section(y: int, cells: list[tuple[int, int, int]]) -> dict:
    """A chunk section of air with the council airlock door at the given (x, y, z) cells inside it, in 4 bit palette form."""
    words = [0] * 256
    for x, cy, z in cells:
        index = cy * 256 + z * 16 + x
        words[index // 16] |= 1 << ((index % 16) * 4)
    signed = [w - (1 << 64) if w >= 1 << 63 else w for w in words]
    return {"Y": y, "block_states": {"palette": [{"Name": "minecraft:air"}, {"Name": airlock.DOME_AIRLOCK}], "data": signed}}


class FakeRegion:
    def __init__(self, chunks: dict):
        self.chunks = chunks

    def chunk(self, cx: int, cz: int):
        return self.chunks.get((cx, cz))


def test_a_door_is_found_by_its_world_position_below_zero_too(monkeypatch):
    chunks = {(35, 8): {"sections": [section(-1, [(14, 14, 4), (14, 15, 4)]), section(0, [])]}, (35, 9): {"sections": []}}
    monkeypatch.setattr(airlock, "Region", lambda path: FakeRegion(chunks))
    blocks = airlock.door_blocks(Path("."), (560, 120, 600, 150))
    assert blocks == [(35 * 16 + 14, -16 + 14, 8 * 16 + 4), (35 * 16 + 14, -16 + 15, 8 * 16 + 4)]
    assert airlock.lowest_door(blocks) == (574, -2, 132)


def test_one_block_or_two_doors_are_not_a_door():
    assert airlock.lowest_door([(1, 2, 3)]) is None
    assert airlock.lowest_door([(1, 2, 3), (1, 3, 3), (9, 2, 3), (9, 3, 3)]) is None
    assert airlock.lowest_door([(1, 2, 3), (2, 3, 3)]) is None
    assert airlock.lowest_door([(1, 5, 3), (1, 6, 3)]) == (1, 5, 3)


def test_the_storage_reply_is_read_as_a_cell():
    assert airlock.parse_cell("Storage packpack:start has the following contents: [I; 575, -12, 127]") == (575, -12, 127)
    assert airlock.parse_cell("Found no elements matching first_airlock") is None
    live = "stored [I; 1, 2, 3], computed [I; 4, 5, 6], compass none"
    assert (airlock.labelled(live, "stored"), airlock.labelled(live, "computed"), airlock.labelled(live, "compass")) == ((1, 2, 3), (4, 5, 6), None)


KEEP_SPAWN = "function packpack:keep_spawn with storage packpack:start"


def fake_pack(tmp_path: Path, monkeypatch, placed: str | None = None) -> Path:
    pack = tmp_path / "checkout"
    (pack / "config").mkdir(parents=True)
    (pack / "kubejs").mkdir()
    functions = pack / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    functions.mkdir(parents=True)
    (functions / "place_new_player.mcfunction").write_text(placed or f"$tp @s 0.5 $(y) 0.5\n{KEEP_SPAWN}\ntag @s add packpack_started\n")
    (functions / "keep_spawn.mcfunction").write_text("$setworldspawn $(x) $(y) $(z)\n")
    (functions / "start_tick.mcfunction").write_text("execute as @a[tag=!packpack_started] run function packpack:place_new_player with storage packpack:start\n")
    (functions / "start.mcfunction").write_text("gamerule spawnRadius 0\n")
    (pack / "mods").mkdir()
    (pack / "mods" / "lostcities-1.21-8.4.8-packpack.jar").write_bytes(b"new")
    (pack / "mods" / "packpack-tweaks-1.0.0.jar").write_bytes(b"tweaks")
    monkeypatch.setattr(spawn_check, "PACK_DIR", pack)
    return pack


def test_the_spawn_check_runs_a_copy_that_does_not_set_the_spawn_for_the_new_player(tmp_path, monkeypatch):
    fake_pack(tmp_path, monkeypatch)
    out = spawn_check.variant_pack(tmp_path / "variant", spawn_check.SpawnOptions())
    functions = out / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    assert KEEP_SPAWN not in (functions / "place_new_player.mcfunction").read_text()
    assert "tag @s add packpack_started" in (functions / "place_new_player.mcfunction").read_text()
    assert (functions / "start.mcfunction").read_text() == "gamerule spawnRadius 0\n"
    assert (out / "mods" / "lostcities-1.21-8.4.8-packpack.jar").read_bytes() == b"new"


def variant_functions(tmp_path: Path, monkeypatch, placed: str, helper: str = "$setworldspawn $(x) $(y) $(z)\n") -> Path:
    pack = fake_pack(tmp_path, monkeypatch, placed)
    functions = pack / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    (functions / "keep_spawn.mcfunction").write_text(helper)
    out = spawn_check.variant_pack(tmp_path / "variant", spawn_check.SpawnOptions())
    return out / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"


def test_a_renamed_spawn_helper_is_still_taken_out_by_what_it_does(tmp_path, monkeypatch):
    placed = "tag @s add packpack_started\nfunction packpack:reset_spawn\nschedule function packpack:refresh 5t\n"
    pack = fake_pack(tmp_path, monkeypatch, placed)
    functions = pack / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    (functions / "reset_spawn.mcfunction").write_text("function packpack:inner\n")
    (functions / "inner.mcfunction").write_text("execute in minecraft:overworld run setworldspawn 0 -9 0\n")
    (functions / "refresh.mcfunction").write_text("say refreshed\n")
    out = spawn_check.variant_pack(tmp_path / "variant", spawn_check.SpawnOptions())
    kept = (out / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function" / "place_new_player.mcfunction").read_text()
    assert kept == "tag @s add packpack_started\nschedule function packpack:refresh 5t\n"


def test_a_place_new_player_that_no_longer_sets_the_spawn_is_left_as_it_is(tmp_path, monkeypatch):
    placed = "$tp @s 0.5 $(y) 0.5\ntag @s add packpack_started\n"
    functions = variant_functions(tmp_path, monkeypatch, placed)
    assert (functions / "place_new_player.mcfunction").read_text() == placed


def test_the_spawn_check_fails_instead_of_passing_on_a_datapack_it_cannot_judge(tmp_path, monkeypatch):
    with pytest.raises(spawn_check.SpawnCheckError, match="calls packpack:gone"):
        variant_functions(tmp_path / "a", monkeypatch, "tag @s add packpack_started\nfunction packpack:gone\n")
    with pytest.raises(spawn_check.SpawnCheckError, match="cannot follow '#packpack:spawn'"):
        variant_functions(tmp_path / "b", monkeypatch, "tag @s add packpack_started\nfunction #packpack:spawn\n")
    with pytest.raises(spawn_check.SpawnCheckError, match="no longer tags"):
        variant_functions(tmp_path / "c", monkeypatch, f"{KEEP_SPAWN}\n")
    pack = fake_pack(tmp_path / "d", monkeypatch)
    functions = pack / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    (functions / "start_tick.mcfunction").write_text("say nobody is placed\n")
    with pytest.raises(spawn_check.SpawnCheckError, match="start_tick"):
        spawn_check.variant_pack(tmp_path / "variant-d", spawn_check.SpawnOptions())
    (functions / "place_new_player.mcfunction").unlink()
    with pytest.raises(spawn_check.SpawnCheckError, match="no place_new_player"):
        spawn_check.variant_pack(tmp_path / "variant-e", spawn_check.SpawnOptions())


def test_the_negative_control_puts_the_old_jar_and_the_old_load_function_back(tmp_path, monkeypatch):
    pack = fake_pack(tmp_path, monkeypatch)
    old = tmp_path / "old" / "lostcities-1.21-8.4.8-packpack.jar"
    old.parent.mkdir()
    old.write_bytes(b"old")
    out = spawn_check.variant_pack(tmp_path / "control", spawn_check.SpawnOptions(lost_cities_jar=old, load_resets_spawn=True))
    functions = out / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    assert (functions / "start.mcfunction").read_text().endswith(spawn_check.LOAD_RESETS_SPAWN + "\n")
    assert (out / "mods" / "lostcities-1.21-8.4.8-packpack.jar").read_bytes() == b"old"
    assert (out / "mods" / "packpack-tweaks-1.0.0.jar").read_bytes() == b"tweaks"
    assert (pack / "mods" / "lostcities-1.21-8.4.8-packpack.jar").read_bytes() == b"new", "the checkout is only read"


def test_the_search_rectangle_holds_the_first_domes_whole_door_box():
    xs, zs = airlock.door_box()
    x0, z0, x1, z1 = airlock.SEARCH
    assert x0 <= xs[0] and xs[-1] <= x1 and z0 <= zs[0] and zs[-1] <= z1


@pytest.mark.parametrize("dx, dz, point", [
    (0, -300, "north"), (300, -300, "north-east"), (300, 0, "east"), (300, 300, "south-east"),
    (0, 300, "south"), (-300, 300, "south-west"), (-300, 0, "west"), (-300, -300, "north-west"),
    (38, -100, "north"), (42, -100, "north-east"), (100, -42, "north-east"), (100, -38, "east"),
    (100, 38, "east"), (100, 42, "south-east"), (42, 100, "south-east"), (38, 100, "south"),
    (-38, 100, "south"), (-42, 100, "south-west"), (-100, 42, "south-west"), (-100, 38, "west"),
    (-100, -38, "west"), (-100, -42, "north-west"), (-42, -100, "north-west"), (-38, -100, "north"),
])
def test_the_expected_point_is_the_one_the_tweaks_mod_names(dx, dz, point):
    """The same cases as StartLogTest.java, so the live check and the mod cannot drift apart on a boundary."""
    assert airlock.expected_point((1000, 2000), (1000 + dx, -12, 2000 + dz)) == point


def test_the_log_line_is_read_with_its_direction_or_as_the_compass_only_wording():
    page = r"{raw: '{\"text\":\"The nearest dome lies to the south-east, a long way out. The relic computer prints a compass\"}'}"
    assert airlock.logged_point(page) == "south-east"
    assert airlock.logged_point("The nearest dome is a long way out. The relic") == ""
    assert airlock.logged_point("Day 1. Left the dome at first light.") is None


def test_the_crate_roll_reads_item_ids_and_flags_logs_but_not_driftwood():
    reply = 'Block has the following data: [{Slot: 0b, count: 12, id: "hybrid_aquatic:driftwood_log"}, {Slot: 1b, count: 2, id: "minecraft:oak_log"}, {Slot: 2b, id: "minecraft:oak_sapling"}]'
    items = airlock.ITEM_ID.findall(reply)
    assert items == ["hybrid_aquatic:driftwood_log", "minecraft:oak_log", "minecraft:oak_sapling"]
    assert airlock.logs_among(items) == ["minecraft:oak_log"]


def test_every_fishing_crate_of_the_pack_is_rolled():
    tables = airlock.crate_tables()
    assert len(tables) == 9 and "hybrid_aquatic:gameplay/oak_crate_treasure" in tables

from pathlib import Path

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


def fake_pack(tmp_path: Path, monkeypatch) -> Path:
    pack = tmp_path / "checkout"
    (pack / "config").mkdir(parents=True)
    (pack / "kubejs").mkdir()
    functions = pack / "datapacks" / "pack-pack-worldgen" / "data" / "packpack" / "function"
    functions.mkdir(parents=True)
    (functions / "place_new_player.mcfunction").write_text(f"$tp @s 0.5 $(y) 0.5\n{spawn_check.KEEP_SPAWN}\ntag @s add packpack_started\n")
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
    assert spawn_check.KEEP_SPAWN not in (functions / "place_new_player.mcfunction").read_text()
    assert "tag @s add packpack_started" in (functions / "place_new_player.mcfunction").read_text()
    assert (functions / "start.mcfunction").read_text() == "gamerule spawnRadius 0\n"
    assert (out / "mods" / "lostcities-1.21-8.4.8-packpack.jar").read_bytes() == b"new"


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

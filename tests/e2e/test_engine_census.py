import pytest

from e2e import census
from e2e.census import State, parse_state


def test_a_block_string_is_read_as_the_build_writes_it():
    assert parse_state("minecraft:lever[face=wall,facing=south,powered=false]") == State(
        "minecraft:lever", (("face", "wall"), ("facing", "south"), ("powered", "false")))
    assert parse_state("stone") == State("minecraft:stone")
    assert parse_state("create_submarine:command_sub[facing=west]{TargetDepth:194,SpeedMode:2}").props == (("facing", "west"),)
    with pytest.raises(ValueError):
        parse_state("[]")


def test_a_state_matches_when_every_property_it_names_agrees():
    want = parse_state("minecraft:lever[face=wall,powered=false]")
    assert want.matches(parse_state("minecraft:lever[face=wall,facing=south,powered=false]"))
    assert not want.matches(parse_state("minecraft:lever[face=floor,powered=false]"))
    assert not want.matches(parse_state("minecraft:stone"))


def test_any_air_is_air():
    assert parse_state("minecraft:air").matches(State("minecraft:cave_air"))
    assert not parse_state("minecraft:air").matches(State("minecraft:water"))


def test_a_link_is_lit_by_its_lever_and_that_is_not_a_difference():
    want = parse_state("create:redstone_link[facing=north,powered=false,receiver=false]")
    assert want.matches(parse_state("create:redstone_link[facing=north,powered=true,receiver=false]"))
    assert not want.matches(parse_state("create:redstone_link[facing=north,powered=true,receiver=true]"))


def test_lootr_may_have_swapped_the_barrel():
    assert parse_state("minecraft:barrel[facing=up]").matches(State("lootr:lootr_barrel", (("facing", "up"),)))
    assert not parse_state("minecraft:chest").matches(State("lootr:lootr_barrel"))


class FakeWorld:
    def __init__(self, states, default=None, unloaded=()):
        self.states, self.default, self.unloaded = states, default or State("minecraft:water"), set(unloaded)

    def state(self, x, y, z):
        if (x, y, z) in self.unloaded:
            return None
        return self.states.get((x, y, z), self.default)


BUILD = {(0, 0, 0): "packpack_tweaks:relic_hull", (1, 0, 0): "minecraft:air", (2, 0, 0): "minecraft:lever[powered=false]"}


def test_a_world_that_is_the_build_is_clean():
    world = FakeWorld({(10, 5, 0): State("packpack_tweaks:relic_hull"), (11, 5, 0): State("minecraft:air"),
                       (12, 5, 0): State("minecraft:lever", (("powered", "false"),))})
    found = census.take(world, BUILD, (10, 5, 0))
    assert found.ok and found.expected == 3


def test_a_wrong_block_a_missing_chunk_and_a_stray_mod_block_are_each_found():
    world = FakeWorld({(10, 5, 0): State("minecraft:stone"), (12, 5, 0): State("minecraft:lever", (("powered", "false"),)),
                       (13, 5, 0): State("create:shaft")}, unloaded=[(11, 5, 0)])
    found = census.take(world, BUILD, (10, 5, 0))
    assert not found.ok
    assert "is minecraft:stone" in found.wrong[0]
    assert found.unloaded == 1
    assert found.strays["create:shaft"] == 1
    assert "stray mod blocks" in found.summary()


def test_the_sea_floor_the_crash_lists_is_not_a_stray_but_the_same_block_elsewhere_is():
    world = FakeWorld({(10, 5, 0): State("packpack_tweaks:relic_hull"), (11, 5, 0): State("minecraft:air"),
                       (12, 5, 0): State("minecraft:lever", (("powered", "false"),)),
                       (13, 5, 0): State("packpack_tweaks:sea_sediment"), (14, 5, 0): State("packpack_tweaks:sea_sediment")})
    found = census.take(world, BUILD, (10, 5, 0), margin=2, terrain={(3, 0, 0): "packpack_tweaks:sea_sediment"})
    assert found.strays == {"packpack_tweaks:sea_sediment": 1}


def test_the_palette_of_a_section_is_unpacked_with_its_properties():
    section = {"block_states": {"palette": [{"Name": "minecraft:water"},
                                           {"Name": "minecraft:lever", "Properties": {"powered": "true"}}],
                                "data": [1 << 4] + [0] * 255}}
    palette, ids = census.palette_and_ids(section)
    assert palette[1] == State("minecraft:lever", (("powered", "true"),))
    assert int(ids[0, 0, 1]) == 1 and int(ids[0, 0, 0]) == 0


def test_a_read_is_repeated_until_the_world_is_ready(tmp_path, monkeypatch):
    calls = []
    results = iter([False, False, True])
    monkeypatch.setattr(census.time, "sleep", lambda s: None)
    census.read_settled(lambda: calls.append("flush"), tmp_path, lambda blocks: next(results), timeout=5)
    assert calls == ["flush"] * 3

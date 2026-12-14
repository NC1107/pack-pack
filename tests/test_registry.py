"""What the pack's own files name, against the game's registry (tests/fixtures/registry.json, from `/packpack items dump`).

The fixture is rewritten by `python3 tools/e2e_run.py recipes --update`, which boots a server; the same references are
checked against a live boot in the mod update branch's checks and every night."""

from __future__ import annotations

import json

import pack_registry
import world_layers

REGISTRY = pack_registry.read_fixture()
RULE_HEIGHT_KEYS = ("minheight", "maxheight")


def test_the_fixture_is_a_real_dump():
    assert len(REGISTRY["items"]) > 1000 and len(REGISTRY["entities"]) > 50 and len(REGISTRY["advancements"]) > 100
    for kind in pack_registry.KINDS:
        assert REGISTRY[kind] == sorted(set(REGISTRY[kind])), f"{kind} is not sorted and unique"
    assert pack_registry.render(REGISTRY) == pack_registry.FIXTURE.read_text(encoding="utf-8")


def test_every_item_mob_and_advancement_the_quest_book_names_is_registered():
    absent = pack_registry.missing(pack_registry.quest_references(), REGISTRY)
    assert not absent, pack_registry.report(absent)


def test_every_mob_an_in_control_rule_names_is_registered():
    for name, mobs in pack_registry.incontrol_mobs().items():
        absent = pack_registry.missing({"entities": mobs}, REGISTRY)
        assert not absent, f"{name}: {pack_registry.report(absent)}"


def test_a_missing_id_is_named_by_its_kind():
    refs = {"items": {"minecraft:stone", "x:gone"}, "entities": {"x:mob"}, "advancements": set()}
    assert pack_registry.missing(refs, {"items": ["minecraft:stone"], "entities": [], "advancements": []}) == [
        "item x:gone", "entity x:mob"]


def height_values() -> dict[int, str]:
    """The y values world_layers.py names, by constant: the sea level, the world's bottom and every layer ending in _Y."""
    names = [name for name in dir(world_layers) if name in ("SEA_LEVEL", "MIN_Y") or name.endswith("_Y")]
    return {getattr(world_layers, name): name for name in names if isinstance(getattr(world_layers, name), int)}


def rule_heights() -> list[tuple[str, str, int]]:
    found = []
    for path in sorted(pack_registry.INCONTROL.glob("*.json")):
        for rule in json.loads(path.read_text(encoding="utf-8")):
            for container in (rule, rule.get("conditions", {})):
                found += [(path.name, key, container[key]) for key in RULE_HEIGHT_KEYS if key in container]
    return found


def test_the_rules_have_heights_to_check():
    assert rule_heights()


def test_every_height_in_an_in_control_rule_is_a_layer_of_the_world():
    # minheight is the lowest block a rule applies at, maxheight the highest: a rule for "below the trench top" starts one
    # block under it, so a layer's own y and the block on either side of it are the layer.
    layers = height_values()
    stray = [f"{name} {key} {value}" for name, key, value in rule_heights()
             if not any(value + offset in layers for offset in (-1, 0, 1))]
    assert not stray, (f"in-control heights that are no layer of tools/world_layers.py ({', '.join(sorted(map(str, layers.values())))}), "
                       f"within one block: {stray}")

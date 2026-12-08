import re
from pathlib import Path

import build_worldgen as wg

ROOT = Path(__file__).resolve().parents[1]
TWEAKS = ROOT / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack"


def test_school_size_factor_is_the_one_the_tweaks_mod_multiplies_by():
    java = (TWEAKS / "SchoolingFish.java").read_text()
    assert int(re.search(r"SCHOOL_SIZE_FACTOR = (\d+);", java).group(1)) == wg.SCHOOL_SIZE_FACTOR


def test_schooling_fish_spawn_groups_grow_and_other_fish_keep_theirs():
    herring = {"type": "hybrid_aquatic:herring", "weight": 5, "minCount": 4, "maxCount": 12}
    octopus = {"type": "hybrid_aquatic:octopus", "weight": 6, "minCount": 1, "maxCount": 1}
    grown = wg.bigger_school(herring)
    assert (grown["minCount"], grown["maxCount"], grown["weight"]) == (4 * wg.SCHOOL_SIZE_FACTOR, 12 * wg.SCHOOL_SIZE_FACTOR, 5)
    assert wg.bigger_school(octopus) == octopus


def test_every_hybrid_aquatic_schooling_fish_the_mixin_scales_is_in_the_tag():
    mixin = (TWEAKS / "mixin/HapiSpawnClusterMixin.java").read_text()
    classes = re.findall(r"aquatic\.entity\.fish\.(\w+)Entity", mixin)
    names = {re.sub(r"(?<!^)(?=[A-Z])", "_", c).lower() for c in classes}
    assert names == set(wg.HAPI_SCHOOLING_FISH)


def boids_included_entities() -> list[str]:
    config = (ROOT / "pack/config/boids.json5").read_text()
    block = re.search(r"includedEntities: \[(.*?)\]", config, re.S)
    assert block, "boids.json5 has no includedEntities list"
    # Boids parses each entry with ResourceLocation.tryParse, so a bare name would mean minecraft:<name> and match
    # nothing; a lenient JSON reader can turn a trailing comma into a null entry.
    assert not re.search(r",\s*$", block[1]), "a trailing comma in includedEntities can read as a null entry"
    return re.findall(r'"([^"]+)"', block[1])


def test_boids_flocks_every_hybrid_aquatic_schooling_fish_by_its_full_id():
    included = boids_included_entities()
    assert set(included) == {f"hybrid_aquatic:{name}" for name in wg.HAPI_SCHOOLING_FISH}

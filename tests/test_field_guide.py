"""The field guide's three tabs against the world they describe: where the lists come from, that every entry can be had,
and that nothing in them holds up the story."""

import itertools
import json
import math
import re
from collections import Counter

import build_quests as bq
import build_worldgen
import pytest
from chapter1 import analysis
from chapter1 import recipes as rc
from field_guide import guide

ROOT = bq.ROOT
COMMITTED = bq.QUESTS


@pytest.fixture(scope="module")
def book() -> bq.FieldGuide:
    return bq.field_guide()


@pytest.fixture(scope="module")
def kitchen() -> guide.Kitchen:
    return guide.Kitchen(rc.read_entries(analysis.SNAPSHOT))


def chapter(name: str) -> bq.Chapter:
    return next(c for c in bq.chapters() if c.name == name)


# ---- where the lists come from -------------------------------------------------------------------------------------


def test_the_world_data_is_a_real_server_dump():
    world = guide.world()
    assert set(world) == {"biomes", "structures", "entities", "foods", "item_tags"}
    assert len(world["biomes"]) == 9 and all(b.startswith("minecraft:") and "ocean" in b for b in world["biomes"])
    assert "minecraft:cod" in world["foods"] and "minecraft:cod" in world["item_tags"]["minecraft:fishes"]


def test_the_catch_data_reads_every_source_the_pack_has():
    data = guide.catch()
    assert {e["file"].split("/")[1] for e in data["tide_fish"]} == {"tide", "minecraft", "hybrid_aquatic"}
    assert "minecraft:cod" in data["fish_trap"]
    assert data["aquaculture_fish"] and data["entity_drops"]["minecraft:cod"] == ["minecraft:bone_meal", "minecraft:cod"]


def test_aquaculture_copies_of_sea_fish_come_up_as_the_sea_fish():
    """PR #180 folds Aquaculture's cod, salmon, herring and tuna into the sea's own: the copies never reach the book."""
    rolled = {e["item"] for e in guide.catch()["aquaculture_fish"]}
    assert not rolled & {"aquaculture:atlantic_cod", "aquaculture:pink_salmon", "aquaculture:atlantic_herring",
                         "aquaculture:tuna"}
    fish = {f.item for f in bq.field_guide().fish}
    assert not fish & {"aquaculture:atlantic_cod", "aquaculture:pink_salmon", "aquaculture:atlantic_herring",
                       "aquaculture:tuna"}


def test_a_fish_dropped_from_the_data_drops_out_of_the_catalogue(monkeypatch, kitchen):
    entries = [e for e in guide.catch()["tide_fish"] if e["fish"] != "tide:sailfish"]
    drops = {k: [i for i in v if i != "tide:sailfish"] for k, v in guide.catch()["entity_drops"].items()}
    monkeypatch.setattr(guide, "catch", lambda: {**json.loads(guide.CATCH.read_text()), "tide_fish": entries,
                                                 "entity_drops": drops})
    assert "tide:sailfish" not in guide.catches(kitchen.closure.items)


# ---- obtainability ---------------------------------------------------------------------------------------------------


def test_every_listed_fish_is_a_fish_and_comes_some_way(book, kitchen):
    fish_items = guide.fish_items()
    assert len(book.fish) > 60
    tide = {e["fish"] for e in guide.catch()["tide_fish"] if guide.tide_bites(e)}
    trap = set(guide.catch()["fish_trap"])
    aquaculture = {e["item"] for e in guide.catch()["aquaculture_fish"] if guide.aquaculture_bites(e)}
    harpooned = {item for entity in guide.spawned(water_only=True) if guide.huntable(entity)
                 for item in guide.catch()["entity_drops"].get(entity, [])}
    for fish in book.fish:
        assert fish.item in fish_items, fish.item
        assert fish.ways, fish.item
        sources = {"line": tide | aquaculture, "trap": trap, "harpoon": harpooned}
        assert all(fish.item in sources[way] for way in fish.ways), (fish.item, fish.ways)
    for tool in (*guide.TIDE_RODS[:1], guide.FISH_TRAP, guide.HARPOON, guide.AQUACULTURE_RODS[0]):
        assert kitchen.closure.can_make(tool), tool


@pytest.mark.parametrize("item, why", [
    ("tide:midas_fish", "needs luck 5"),
    ("tide:bluegill", "fresh water only"),
    ("tide:echo_snapper", "deep dark or an ancient city"),
    ("tide:windbass", "trial chambers"),
    ("aquaculture:arapaima", "jungle rivers"),
    ("tide:ember_koi", "lava"),
])
def test_fish_this_world_cannot_give_are_left_out(book, item, why):
    assert item not in {f.item for f in book.fish}, why


def test_a_merged_tide_fish_does_not_bite_on_its_own():
    merged = next(e for e in guide.catch()["tide_fish"] if e["fish"] == "hybrid_aquatic:tuna")
    assert merged["parent"] == "tide:tuna" and not guide.tide_bites(merged)


def test_bite_conditions_against_this_sea():
    cold = "minecraft:cold_ocean"
    tags = guide.biome_tags()[cold]
    floor, surface = guide.water_span()
    assert guide.tide_condition({"type": "tide:saltwater"}, cold, tags)
    assert not guide.tide_condition({"type": "tide:freshwater"}, cold, tags)
    assert guide.tide_condition({"type": "tide:below", "y": floor + 1}, cold, tags)
    assert not guide.tide_condition({"type": "tide:below", "y": floor}, cold, tags)
    assert not guide.tide_condition({"type": "tide:luck", "min": 5}, cold, tags)
    assert not guide.tide_condition({"type": "tide:some_new_condition"}, cold, tags)
    assert guide.tide_condition({"type": "tide:found_in_structures", "structures": ["minecraft:monument"]}, cold, tags)
    assert surface == 186


def test_the_catalogue_groups_by_where_a_fish_bites(book):
    groups = {f.item: f.group for f in book.fish}
    assert groups["minecraft:cod"] == guide.OPEN
    assert groups["tide:abyss_angler"] == guide.DEEP
    assert groups["tide:neptune_koi"] == guide.RARE
    assert all(f.ways == ("harpoon",) for f in book.fish if f.group == guide.HARPOONED)


def test_trophies_are_the_big_creatures_of_this_sea(book):
    entities = guide.world()["entities"]
    names = {t.entity for t in book.trophies}
    assert {"hybrid_aquatic:great_white_shark", "hybrid_aquatic:whale_shark", "hybrid_aquatic:orca",
            "hybrid_aquatic:manta_ray", "hybrid_aquatic:karkinos"} <= names
    spawned = guide.spawned(water_only=True)
    for trophy in book.trophies:
        assert trophy.entity in spawned and not entities[trophy.entity]["huntable"]
        assert entities[trophy.entity]["category"] != "hybrid_aquatic:jelly"
    assert not {e for e in names if "jelly" in e}


def test_every_dish_and_the_food_book_can_be_made_from_the_sea(book, kitchen):
    assert book.dishes and all(d.split(":")[0] in guide.RECIPE_NAMESPACES for d in book.dishes)
    assert all(kitchen.closure.can_make(d) for d in book.dishes)
    assert kitchen.closure.can_make(guide.FOOD_BOOK)
    assert "minecraft:cooked_cod" in book.sea_dishes and book.sea_dishes < set(book.dishes)
    assert "minecraft:bread" in book.dishes and "minecraft:bread" not in book.sea_dishes


def test_the_snapshot_holds_every_chain_the_field_guide_counts(kitchen):
    """The snapshot is what the book is built from offline, so it has to give the same answers as the live dump did."""
    ids = {e["id"] for e in rc.read_entries(analysis.SNAPSHOT)}
    assert {e["id"] for e in kitchen.relevant(kitchen.book_targets())} <= ids
    assert "packpack:food_book_from_kelp" in ids


# ---- Spice of Life ---------------------------------------------------------------------------------------------------


def test_the_heart_milestones_are_reachable_with_ocean_food(book):
    marks = guide.milestones(book.food_count)
    assert marks == sorted(set(marks)) and len(marks) == guide.MILESTONES
    assert marks[-1] <= min(book.food_count, guide.TRACK_COUNT)
    config = json.loads(bq.SOLONION_CONFIG.read_text())
    assert config == guide.solonion_config(book.food_count)
    assert [b["threshold"] for b in config["benefits"]] == marks
    assert all("max_health" in b["benefit"] for b in config["benefits"])
    assert config["disableDiversityCalculations"] and not config["trackedFoodDiversityDecay"]


def test_the_recipes_tab_says_new_foods_give_hearts(book):
    recipes = chapter("field_guide_recipes")
    assert "hearts" in " ".join(recipes.subtitle)
    intro = next(q for q in recipes.quests if q.key == "food_book")
    assert "New foods give hearts" in intro.description[0]
    assert all(str(m) in intro.description[0] for m in guide.milestones(book.food_count))


# ---- the book ------------------------------------------------------------------------------------------------------


def test_the_field_guide_never_blocks_the_story():
    story = {q.key for q in bq.CHAPTER1}
    for name in ("field_guide_fish", "field_guide_trophies", "field_guide_recipes"):
        quests = chapter(name).quests
        keys = {q.key for q in quests}
        assert not any(q.optional for q in quests), "an all-optional chapter completes with its first quest"
        assert all(set(q.after) <= keys for q in quests)
        assert not any(set(q.after) & story for q in quests)
    assert not any(q.key.startswith(("fish/", "trophy/", "dish/")) for q in bq.CHAPTER1)
    assert all(set(q.after) <= story for q in bq.CHAPTER1)


def test_every_field_guide_quest_but_the_bonus_is_open_from_the_start():
    for name in ("field_guide_fish", "field_guide_trophies", "field_guide_recipes"):
        bonus, *rest = chapter(name).quests
        assert bonus.key == "complete" and set(bonus.after) == {q.key for q in rest} and bonus.hide_lines
        assert not any(q.after for q in rest)


def entries(name: str, prefix: str) -> list[bq.Quest]:
    return [q for q in chapter(name).quests if q.key.startswith(prefix)]


def test_each_tab_lists_what_the_field_guide_found(book):
    assert {q.tasks[0][1] for q in entries("field_guide_fish", "fish/")} == {f.item for f in book.fish}
    assert sorted(q.tasks[0] for q in entries("field_guide_trophies", "trophy/")) == [("kill", t.entity, 1) for t in book.trophies]
    assert {q.tasks[0][1] for q in entries("field_guide_recipes", "dish/")} == set(book.dishes)


def test_each_trophy_shows_the_creature_and_not_a_coin(book):
    """The spawn egg's texture is the creature itself (Nick, 2026-12-08: every trophy showed the same generic icon)."""
    icons = {q.key: q.icon for q in entries("field_guide_trophies", "trophy/")}
    assert all(icon.endswith("_spawn_egg") for icon in icons.values()), icons
    assert icons["trophy/hybrid_aquatic:orca"] == "hybrid_aquatic:orca_spawn_egg"
    assert len(set(icons.values())) == len(icons)


def box(x: float, y: float, width: float, height: float) -> tuple[float, float, float, float]:
    return x - width / 2, y - height / 2, x + width / 2, y + height / 2


def apart(a: tuple[float, ...], b: tuple[float, ...], gap: float) -> bool:
    return a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1]


def test_the_tabs_are_clusters_with_a_header_each_and_nothing_overlaps():
    for name in ("field_guide_fish", "field_guide_trophies", "field_guide_recipes"):
        tab = chapter(name)
        icons = [i for i in tab.images if not i.text]
        labels = [i for i in tab.images if i.text]
        titled = [q.title for q in tab.quests if q.title]
        assert len(icons) >= 2
        assert [i.hover[0] for i in icons] + titled == [i.hover[0] for i in labels]
        assert not any(q.key.startswith("group/") or not q.tasks for q in tab.quests), "a header must never be ticked off"
        for a, b in itertools.combinations(tab.quests, 2):
            assert math.dist((a.x, a.y), (b.x, b.y)) >= 1.2, (name, a.key, b.key)
        for quest in tab.quests:
            for image in tab.images:
                assert apart(box(quest.x, quest.y, 1, 1), box(image.x, image.y, image.width, image.height), 0.05), (
                    name, quest.key, image.hover[0])
        for a, b in itertools.combinations(labels, 2):
            assert apart(box(a.x, a.y, a.width, a.height), box(b.x, b.y, b.width, b.height), 0.1), (name, a.hover, b.hover)
        rows = Counter(round(q.y, 1) for q in tab.quests)
        assert max(rows.values()) <= 4, f"{name} is laid out in rows again"


def test_the_tabs_own_quests_head_the_chart_each_under_its_title():
    """They used to sit alone off the clusters at the top left and read as a stray (2026-12-08 verifier run)."""
    for name in ("field_guide_fish", "field_guide_trophies", "field_guide_recipes"):
        tab = chapter(name)
        own = [q for q in tab.quests if q.title]
        members = [q for q in tab.quests if not q.title]
        assert own[0].key == "complete" and len(own) == (2 if name == "field_guide_recipes" else 1)
        assert len({q.y for q in own}) == 1 and own[0].y < min(i.y for i in tab.images if i not in labels_of(tab, own))
        left, right = min(q.x for q in members), max(q.x for q in members)
        centre = sum(q.x for q in own) / len(own)
        assert abs(centre - (left + right) / 2) < (right - left) / 4, name
        for quest in own:
            assert any(i.text and i.hover == (quest.title,) and i.x == quest.x and i.y < quest.y for i in tab.images)


def labels_of(tab: bq.Chapter, quests: list[bq.Quest]) -> list[bq.Image]:
    return [i for i in tab.images if i.text and i.hover[0] in {q.title for q in quests}]


def test_fish_sit_in_their_group_cluster():
    icons = [i for i in chapter("field_guide_fish").images if not i.text]
    by_item = {f.item: f.group for f in bq.field_guide().fish}
    for quest in entries("field_guide_fish", "fish/"):
        nearest = min(icons, key=lambda i: math.dist((i.x, i.y), (quest.x, quest.y)))
        assert nearest.hover[0] == bq.FISH_CLUSTERS[by_item[quest.tasks[0][1]]].title, quest.key


def test_the_written_chapter_carries_the_cluster_images():
    written = (bq.QUESTS / "chapters" / "field_guide_trophies.snbt").read_text()
    assert 'image: "hybrid_aquatic:textures/item/shark_tooth.png"' in written
    assert "text_on_image: true" in written and 'hover: ["Sharks"]' in written


def test_the_layout_is_the_same_every_build():
    """The committed tab came from an earlier build: a fresh one lays it out the same."""
    written = (bq.QUESTS / "chapters" / "field_guide_fish.snbt").read_text()
    assert written == bq.chapter_snbt(next(c for c in bq.chapters() if c.name == "field_guide_fish"), 1)


# ---- the dome garden -------------------------------------------------------------------------------------------------


def test_the_dome_seed_bank_is_what_the_garden_grows():
    seeds = {seed for seed, _ in build_worldgen.DOME_SEED_BANK}
    assert seeds == set(guide.HARVESTS)
    assert set(build_worldgen.DOME_SEED_BANK) <= set(build_worldgen.DOME_CACHE)
    table = json.loads((build_worldgen.DATAPACK / "data/packpack/loot_table/chests/dome_cache.json").read_text())
    assert seeds <= {pool["entries"][0]["name"] for pool in table["pools"]}


def test_crops_need_a_hoe_and_the_seed(kitchen):
    assert dict(guide.world_gifts({"minecraft:wheat_seeds"})) == {}
    gifts = guide.world_gifts({"minecraft:wheat_seeds", "minecraft:wooden_hoe"})
    assert ("minecraft:wheat_seeds", "minecraft:wheat") in gifts and ("minecraft:wooden_hoe", "minecraft:wheat") in gifts
    assert not guide.world_gifts({"minecraft:wheat_seeds", "minecraft:wooden_hoe"}, garden=False)
    assert kitchen.closure.can_make("minecraft:bread") and kitchen.closure.can_make("farmersdelight:cabbage_rolls")


def test_rewards_are_pp_coins_with_a_bonus_per_tab():
    for name, tab in (("field_guide_fish", "fish"), ("field_guide_trophies", "trophies"), ("field_guide_recipes", "recipes")):
        bonus, *rest = chapter(name).quests
        assert bonus.coins == bq.TAB_BONUS[tab]
        assert all(q.coins > 0 and q.xp == 0 for q in rest)
    written = (bq.QUESTS / "chapters" / "field_guide_fish.snbt").read_text()
    assert f'item: {{ count: {bq.FISH_COINS}, id: "{bq.COIN}" }}' in written


def test_chapter_1_moves_into_the_storyline_folder_with_its_ids():
    """Progress is stored by chapter and quest id: moving the chapter into a group changes neither."""
    chapters = {c.name: c for c in bq.chapters()}
    assert chapters["chapter_1"].group == bq.STORYLINE and chapters["chapter_1"].quests == bq.CHAPTER1 + bq.STEAM + bq.COUNCIL
    assert {c.group for n, c in chapters.items() if n != "chapter_1"} == {bq.COMPLETIONIST}
    assert bq.object_id("chapter_1") == "0570BE01E562FB30"
    written = (bq.QUESTS / "chapters" / "chapter_1.snbt").read_text()
    assert f'group: "{bq.group_id(bq.STORYLINE)}"' in written and 'id: "0570BE01E562FB30"' in written
    groups = (bq.QUESTS / "chapter_groups.snbt").read_text()
    assert all(f'title: "{t}"' in groups and bq.group_id(t) in groups for t in bq.CHAPTER_GROUPS)


def test_the_written_book_is_the_generator_output(tmp_path, monkeypatch):
    monkeypatch.setattr(bq, "QUESTS", tmp_path / "quests")
    monkeypatch.setattr(bq, "SOLONION_CONFIG", tmp_path / "solonion.json")
    bq.main()
    for path in sorted((tmp_path / "quests").rglob("*.snbt")):
        assert path.read_text() == (COMMITTED / path.relative_to(tmp_path / "quests")).read_text(), path.name
    assert (tmp_path / "solonion.json").read_text() == (ROOT / "pack/config/solonion.json").read_text()
    ids = re.findall(r'\bid: "([0-9A-F]{16})"', "".join(p.read_text() for p in (tmp_path / "quests").rglob("*.snbt")))
    assert len(ids) == len(set(ids)) and all(int(i, 16) < 1 << 63 for i in ids)


# ---- fun facts -------------------------------------------------------------------------------------------------------


def test_every_fish_and_trophy_has_a_fact_or_a_flavour_line(book):
    facts = guide.facts()
    for fish in book.fish:
        assert fish.item in facts["fish"], fish.item
    for trophy in book.trophies:
        assert trophy.entity in facts["creatures"], trophy.entity


@pytest.mark.parametrize("item", ["minecraft:cod", "hybrid_aquatic:herring", "hybrid_aquatic:anglerfish",
                                  "tide:anchovy", "tide:swordfish", "aquaculture:pollock"])
def test_real_species_carry_a_real_fact(item):
    assert guide.facts()["fish"][item]["real"]


@pytest.mark.parametrize("item", ["tide:cave_crawler", "tide:luminescent_jellyfish", "tide:neptune_koi"])
def test_invented_fish_get_flavour_instead(item):
    assert not guide.facts()["fish"][item]["real"]


def test_facts_read_plainly():
    for kind in guide.facts().values():
        for name, fact in kind.items():
            text = fact["text"]
            assert "—" not in text and "–" not in text, name
            assert len(re.findall(r"[.!?](?:\s|$)", text)) == 1, name


def test_the_fish_quests_open_with_their_fact(book):
    facts = guide.facts()["fish"]
    for quest in entries("field_guide_fish", "fish/"):
        assert quest.description[0] == facts[quest.tasks[0][1]]["text"]


def test_a_chapter_is_only_complete_when_its_required_quests_are():
    """FTB Quests counts a chapter as 100% when it has no required quest, so a chapter of nothing but optional quests
    announced "chapter complete" after its first fish."""
    for each in bq.chapters():
        required = [q for q in each.quests if not q.optional]
        assert required, f"{each.name} is complete from the start"
    for name in ("field_guide_fish", "field_guide_trophies", "field_guide_recipes"):
        quests = chapter(name).quests
        bonus = next(q for q in quests if q.key == "complete")
        assert set(bonus.after) == {q.key for q in quests if q is not bonus}, "the bonus waits for every other quest"

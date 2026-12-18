"""Chapter 1's quest book against the things it describes: wrecks, sift chances, domes and the helm."""

import itertools
import json
import math
import re
from pathlib import Path

import build_quests as bq
import build_worldgen as wg
import pytest
import start_sub
import world_layers
import wrecks
from e2e import airlock, helmsim, route

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "pack/kubejs/server_scripts"
HELM = json.loads((ROOT / "tools/tweaks-mod/src/main/resources/packpack/helm_constants.json").read_text())
QUESTS = {q.key: q for q in bq.CHAPTER1}

# Quest ids are hashed from the key, so these stay put for worlds that already hold progress.
LEGACY_IDS = {
    "suit": "AD402DF8A770B8BE", "air": "03F5F725C00E8CA5", "kelp": "40BC90ED63EB9E60", "salvage": "AD8DD96E25D91D9C",
    "sediment": "9F44F229946C285E", "andesite": "8CB226B63D94E9F6", "alloy": "AFD9EC30CB840A15",
    "dredge": "34A963B56FDB52AD", "zinc": "9F145AF68BEBADC8", "cell": "A92561B7223B918E",
    "keycard": "BA4298BCF71C2458", "thruster": "3AEEADEC87A536D2", "launch": "69C256244DE84789",
    "dome": "9D67DAADD871F608", "plating": "0CE50F13FC9906C3",
}


def text(key: str) -> str:
    return " ".join(bq.plain(line) for line in QUESTS[key].description)


def numbers(key: str) -> set[int]:
    return {int(n) for n in re.findall(r"\d+", text(key))}


def wreck(name: str) -> wrecks.Wreck:
    return next(w for w in wrecks.WRECKS if w.name == name)


def sifting_recipes() -> dict[str, tuple[str, str, dict[str, tuple[int, float]]]]:
    """recipe -> (input, mesh, item -> (count, chance)) of every sifting recipe, read line by line from the script."""
    recipes: dict[str, tuple[str, str, dict[str, tuple[int, float]]]] = {}
    current: dict[str, tuple[int, float]] = {}
    for line in (SCRIPTS / "sediment.js").read_text().splitlines():
        named = re.search(r"^\s*sift\('packpack:([^']+)', '([^']+)', '([^']+)'", line)
        if named:
            current = {}
            recipes[named.group(1)] = (named.group(2), named.group(3), current)
        found = re.search(r"id: '([^']+)'(?:, count: (\d+))?, chance: ([\d.]+)", line)
        if found:
            current[found.group(1)] = (int(found.group(2) or 1), float(found.group(3)))
    return recipes


def sediment_chances(recipe: str = "sift_sediment") -> dict[str, tuple[int, float]]:
    return sifting_recipes()[recipe][2]


def at_least(trials: int, chance: float, needed: int) -> float:
    """Probability of `needed` or more successes in `trials` sifts."""
    return sum(math.comb(trials, k) * chance**k * (1 - chance) ** (trials - k) for k in range(needed, trials + 1))


def percent(item: str) -> int:
    return round(sediment_chances()[item][1] * 100)


def cell_zinc() -> int:
    script = (SCRIPTS / "relic_power_cell.js").read_text()
    pattern = re.search(r"\[\s*((?:'[^']*',?\s*)+)\]", script).group(1)
    return pattern.count("Z")


def test_the_quest_graph_has_no_loops_and_no_missing_quests():
    bq.check_graph(bq.CHAPTER1)
    keys = [q.key for q in bq.CHAPTER1]
    assert len(set(keys)) == len(keys)
    with pytest.raises(SystemExit):
        bq.check_graph((
            bq.Quest("a", "A", (), 0, 0, "minecraft:stone", (), after=("b",)),
            bq.Quest("b", "B", (), 0, 0, "minecraft:stone", (), after=("a",)),
        ))
    with pytest.raises(SystemExit):
        bq.check_graph((bq.Quest("a", "A", (), 0, 0, "minecraft:stone", (), after=("nope",)),))


def test_the_quest_graph_follows_the_chapter_design():
    edges = {
        "suit": {"wake"}, "air": {"suit"}, "kelp": {"suit"}, "salvage": {"suit"}, "alloy": {"salvage"},
        "dredge": {"alloy", "sediment"}, "zinc": {"dredge"}, "cell": {"zinc"}, "keycard": {"cell"},
        "dome": {"keycard", "helmsman"}, "tools": {"kelp"}, "sediment": {"tools"}, "andesite": {"dredge"},
        "fish_trap": {"kelp"}, "thruster": {"salvage"}, "screw": {"iron"}, "helmsman": {"launch"},
    }
    for key, expected in edges.items():
        assert set(QUESTS[key].after) == expected, key
    assert {"thruster", "dredge", "andesite"} <= set(QUESTS["iron"].after)
    assert {"screw", "cell"} <= set(QUESTS["launch"].after)

    def ancestors(key: str) -> set[str]:
        return set(QUESTS[key].after).union(*(ancestors(a) for a in QUESTS[key].after))

    assert {"launch", "helmsman", "keycard"} <= ancestors("dome")
    assert not QUESTS["launch"].optional
    assert QUESTS["fish_trap"].optional
    assert not any("fish_trap" in QUESTS[key].after for key in QUESTS)


def test_existing_quest_ids_do_not_move():
    """Only the top bit goes: FTB Quests re-rolls an id at or above 2^63 on every load, so those never held progress."""
    for key, expected in LEGACY_IDS.items():
        assert bq.object_id("chapter_1", key) == f"{int(expected, 16) & bq.ID_MASK:016X}"


def test_every_id_in_the_quest_files_is_one_ftb_quests_keeps():
    """Found by the milestones run: the server rewrote every id with the top bit set (30 of 62) with a random one."""
    written = bq.QUESTS / "chapters" / "chapter_1.snbt"
    if written.exists():
        ids = re.findall(r'\bid: "([0-9A-F]{16})"', written.read_text())
        assert ids and all(int(i, 16) < 1 << 63 for i in ids)
    assert all(int(bq.object_id("chapter_1", q.key), 16) < 1 << 63 for q in bq.CHAPTER1)


def test_every_advancement_a_quest_waits_on_exists_with_a_done_criterion():
    used = {task[1] for q in bq.CHAPTER1 for task in q.tasks if task[0] == "advancement"}
    assert {"packpack:chapter1/launch", "packpack:chapter1/helmsman", "packpack:chapter1/air"} <= used
    for advancement in used:
        name = advancement.removeprefix("packpack:chapter1/")
        assert name in wg.CHAPTER1_ADVANCEMENTS, advancement
        assert "done" in wg.CHAPTER1_ADVANCEMENTS[name][4]
    for name in ("launch", "helmsman", "voyage", "dock", "dome"):
        assert wg.CHAPTER1_ADVANCEMENTS[name][4]["done"] == {"trigger": "minecraft:impossible"}
    parents = {parent for *_, parent, _ in wg.CHAPTER1_ADVANCEMENTS.values() if parent}
    assert parents <= set(wg.CHAPTER1_ADVANCEMENTS)


def test_the_helmsman_distance_matches_its_advancement():
    assert f"{bq.HELMSMAN_BLOCKS} blocks" in wg.CHAPTER1_ADVANCEMENTS["helmsman"][2]
    assert 256 in numbers("helmsman")


def test_the_sifter_sifts_what_the_quests_say():
    chances = sediment_chances()
    assert chances["minecraft:raw_iron"] == (1, 0.2)
    assert chances["minecraft:iron_nugget"] == (1, 0.5)
    assert "create:crushed_raw_iron" not in chances
    assert {percent(item) for item in chances} <= numbers("dredge")
    several = {count for count, _ in bq.sift_results().values() if count > 1}
    assert several == {2} and "copper nuggets (40%, 2 at a time)" in text("dredge")
    brass = sediment_chances("sift_sediment_brass")
    better = {round(brass[item][1] * 100) for item in ("minecraft:raw_iron", "create:zinc_nugget")}
    assert numbers("dredge") == {percent(item) for item in chances} | several | better | {bq.stack_sift_seconds(), bq.STACK}


def test_the_string_mesh_sifts_at_the_odds_the_fan_washed_at():
    """Chapter 1's grind stays what it was when sediment was washed under a fan (0.5, 0.2, 2 x 0.4, 0.12, 0.25, 0.1)."""
    chances = sediment_chances()
    del chances["gtceu:tiny_tin_dust"], chances["gtceu:tiny_sulfur_dust"]
    assert chances == {"minecraft:iron_nugget": (1, 0.5), "minecraft:raw_iron": (1, 0.2), "create:copper_nugget": (2, 0.4),
                       "create:zinc_nugget": (1, 0.12), "minecraft:clay_ball": (1, 0.25), "minecraft:flint": (1, 0.1)}
    assert sifting_recipes()["sift_sediment"][:2] == ("packpack_tweaks:sea_sediment", "createsifter:string_mesh")


def test_rich_sediment_sifts_for_more_than_packed_but_never_makes_a_new_ingot_path():
    for tier in ("", "_brass", "_advanced_brass"):
        packed, rich = sediment_chances(f"sift_sediment{tier}"), sediment_chances(f"sift_rich_sediment{tier}")
        assert rich.keys() == packed.keys()
        for item in ("minecraft:iron_nugget", "minecraft:raw_iron", "create:copper_nugget", "create:zinc_nugget"):
            assert packed[item][0] == rich[item][0]
            assert 1.15 <= rich[item][1] / packed[item][1] <= 1.6, (tier, item)
        for item in ("minecraft:clay_ball", "minecraft:flint"):
            assert rich[item] == packed[item]
        assert "create:crushed_raw_iron" not in rich and "minecraft:iron_ingot" not in rich
    assert bq.sift_results("sift_rich_sediment")["create:zinc_nugget"][1] > bq.sift_results()["create:zinc_nugget"][1]


def test_each_mesh_tier_sifts_more_of_every_metal_than_the_one_before():
    tiers = [sediment_chances(f"sift_sediment{tier}") for tier in ("", "_brass", "_advanced_brass")]
    for lower, higher in itertools.pairwise(tiers):
        assert lower.keys() <= higher.keys()
        for item in ("minecraft:iron_nugget", "minecraft:raw_iron", "create:copper_nugget", "create:zinc_nugget"):
            assert higher[item][0] * higher[item][1] > lower[item][0] * lower[item][1], item
    assert "minecraft:gold_nugget" in tiers[1] and "minecraft:redstone" in tiers[2]
    meshes = {mesh for _, mesh, _ in sifting_recipes().values()}
    assert meshes == {"createsifter:string_mesh", "createsifter:brass_mesh", "createsifter:advanced_brass_mesh"}


def test_the_sifting_mods_own_recipes_and_idle_meshes_are_removed():
    """Its defaults sift plain gravel for zinc and iron, which would make the open floor a mine and skip the sediment."""
    script = (SCRIPTS / "sediment.js").read_text()
    assert "event.remove({ id: /^createsifter:sifting\\// })" in script
    for mesh in ("andesite_mesh", "sturdy_mesh", "advanced_sturdy_mesh"):
        assert f"event.remove({{ id: 'createsifter:crafting/{mesh}' }})" in script
    assert "create:splashing" not in script


def test_the_sediment_quest_tells_of_the_rich_patches_near_wrecks():
    quest = text("sediment")
    assert "rich sea sediment" in quest.lower() and "wrecks and ruins" in quest and "shovel" in quest


def test_the_sifter_quest_quotes_a_stack_and_the_place_in_the_sub():
    # Agents read "about 140 washes" as 140 separate jobs and gave up, so the text gives the time for a whole stack.
    assert bq.sifter_ticks_per_item(bq.CRANK_RPM) == 10
    assert bq.stack_sift_seconds() == 32
    assert "about 32 seconds for 64" in text("dredge")
    assert "inside the sub" in text("dredge") and "west of the crafting table" in text("dredge")
    assert "place the hand crank in the gap" in text("dredge")
    assert QUESTS["dredge"].tasks == (bq.item("createsifter:sifter"),)


def test_zinc_sifts_are_enough_for_the_battery_and_the_screw():
    nuggets = cell_zinc() * 9
    expected = math.ceil(nuggets / sediment_chances()["create:zinc_nugget"][1])
    assert numbers("zinc") == {percent("create:zinc_nugget"), 100, 9, cell_zinc(), expected, 200, 3, 4}
    assert "150-200 sifts" in text("zinc")
    assert "3 or 4 stacks" in text("zinc")
    assert at_least(200, 0.12, nuggets) >= 0.9
    raw_needed = iron_budget()["raw"]
    assert at_least(200, 0.2, raw_needed) >= 0.9


def iron_budget() -> dict[str, int]:
    """The screw's iron worked out from the recipe dump: propeller 4 plates, industrial block 1 ingot per 2."""
    spare = dict(wreck("supply_skiff").loot)["create:propeller"]
    crafted = 9 - spare
    sheets = crafted * 4
    block_ingots = -(-9 // 2)
    ingots = sheets + block_ingots + 1  # the stonecutter
    salvaged = dict(wreck("survey_sub").loot)["minecraft:iron_ingot"]
    raw = ingots - salvaged
    # 1 raw iron in 5 sifts: the expected count is exact integer arithmetic.
    return {"crafted": crafted, "sheets": sheets, "block_ingots": block_ingots, "ingots": ingots, "salvaged": salvaged,
            "raw": raw, "sifts": -(-raw * 5 // 1), "by_hand": 6 + 2 * sheets + block_ingots + 1}


def alloy_budget(crafted: int) -> dict[str, int]:
    """One alloy per crafted propeller, and 2 alloy for every 8 of the shafts the survey sub lacks. Before that the
    sifter's casing and crank take 2, the power cell 1, and the press's depot and its casing 2."""
    shafts_short = 9 - dict(wreck("survey_sub").loot)["create:shaft"]
    alloy = crafted + 2 * -(-shafts_short // 8)
    before = 2 + 1 + 2
    held = sum(dict(w.loot).get("create:andesite_alloy", 0) for w in wrecks.WRECKS)
    to_make = alloy + before - held
    return {"shafts_short": shafts_short, "alloy": alloy, "alloy_before": before, "alloy_salvaged": held, "alloy_to_make": to_make,
            "andesite": 2 * to_make, "alloy_nuggets": 2 * to_make}


def test_the_iron_budget_in_the_text_is_the_arithmetic():
    iron = iron_budget()
    assert iron == {"crafted": 7, "sheets": 28, "block_ingots": 5, "ingots": 34, "salvaged": 9, "raw": 25, "sifts": 125,
                    "by_hand": 68}
    alloy = alloy_budget(iron["crafted"])
    assert alloy == {"shafts_short": 5, "alloy": 9, "alloy_before": 5, "alloy_salvaged": 4, "alloy_to_make": 10, "andesite": 20,
                     "alloy_nuggets": 20}
    assert bq.iron_budget() == {**iron, **alloy, "by_hand_raw": iron["by_hand"] - iron["salvaged"]}
    assert numbers("iron") == {bq.SCREW_PROPELLERS, 2, iron["crafted"], iron["sheets"], iron["ingots"], iron["raw"],
                               iron["sifts"], iron["by_hand"], alloy["alloy_salvaged"], alloy["alloy_to_make"]}
    assert 1.8 <= iron["by_hand"] / iron["ingots"] <= 2.2
    assert "twice the iron" in text("iron")
    assert "andesite" in text("iron") and "stone branch" in text("iron")


def test_the_iron_quest_is_ticked_because_pressing_and_crafting_use_its_items_up():
    """An item task only sees what the player holds at once: 32 sheets are never all in the pack, and a
    placed press is not in it at all, so both are checkmarks the text explains."""
    tasks = QUESTS["iron"].tasks
    assert [task[0] for task in tasks] == ["checkmark", "checkmark"]
    assert "press" in tasks[0][1] and f"{iron_budget()['sheets']} iron sheets" in tasks[1][1]
    assert "Tick the first box" in text("iron")
    written = (bq.QUESTS / "chapters" / "chapter_1.snbt")
    if written.exists():
        assert 'title: "I have the mechanical press"' in written.read_text()


def test_the_screw_quest_is_ticked_because_propellers_leave_the_pack_as_they_are_mounted():
    """Mounting a propeller takes it out of the inventory, so a player who mounts each as it is crafted never holds
    nine at once: an item task would never complete, and launch waits behind it."""
    tasks = QUESTS["screw"].tasks
    assert [task[0] for task in tasks] == ["checkmark"]
    assert f"all {bq.SCREW_PROPELLERS} propellers" in tasks[0][1]
    assert "Tick the box" in text("screw")
    assert "screw" in QUESTS["launch"].after
    written = (bq.QUESTS / "chapters" / "chapter_1.snbt")
    if written.exists():
        assert f'title: "I have mounted all {bq.SCREW_PROPELLERS} propellers on the transom"' in written.read_text()


def test_the_dome_text_says_to_hold_the_keycard():
    """The door takes the card from either hand but not from the pack, and says so when it is carried."""
    assert "Hold the keycard in your hand" in text("dome")


def test_sift_counts_round_once_on_exact_fractions():
    assert bq.sifts_for("minecraft:raw_iron", 28) == 140
    assert bq.sifts_for("create:zinc_nugget", 18) == 150
    assert bq.sifts_for("minecraft:raw_iron", 29) == 145
    assert bq.sifts_for("create:zinc_nugget", 19) == 159


def test_the_wrecks_hold_what_the_iron_budget_counts_on():
    assert dict(wreck("survey_sub").loot)["create:mechanical_press"] == 1
    assert dict(wreck("survey_sub").loot)["minecraft:iron_ingot"] == 9
    assert dict(wreck("supply_skiff").loot)["create:propeller"] == 2
    for w in wrecks.WRECKS:
        assert len(w.loot) <= 27, f"{w.name} barrel overflows"


def test_the_salvage_text_matches_the_wrecks():
    expected = set()
    for w in wrecks.WRECKS:
        expected |= {abs(w.x), abs(w.z), 5 * round(math.hypot(w.x, w.z) / 5)}
        expected |= {count for _, count in w.loot if count > 1}
        assert f"({w.x}, {w.z})" in text("salvage")
    assert numbers("salvage") == expected


def test_the_salvage_text_says_the_wrecks_are_crushed():
    assert "crushed and split by the pressure" in text("salvage")


def test_no_text_the_player_reads_carries_the_first_airlocks_position():
    """The airlock depends on the seed: the tweaks mod works it out from Lost Cities, and the compass and the helm's
    readout carry it. The log and the quests say so and give no coordinate, bearing or distance for it."""
    pages = " ".join(start_sub.LOG_PAGES)
    for words in (pages, text("dome"), text("wake"), text("keycard")):
        assert not re.search(r"\bx -?\d|\bz -?\d|bearing -?\d|bearing about|degrees|about \d+ blocks from your sub", words), words
    assert "Council Bearing" in text("dome") and "compass" in text("dome")
    assert numbers("dome") == {bq.HOLD_SAFE_DEPTH, bq.SUIT_DEPTH, bq.DOME_DEPTH, bq.DOCK_RANGE}


def test_the_first_airlock_is_only_ever_inside_the_first_domes_box():
    """The routes end at the benchmark seed's door, and a run flies them to the stored door of its own seed instead."""
    xs, zs = airlock.door_box()
    assert (567, 114) in {(x, z) for x in xs for z in zs}, "the benchmark seed's door, at the end of its pier"
    assert (567, 114) in {(x, z) for x in xs for z in zs}, "seed 5512634387803135143's door, at the end of its pier"
    for name in ("straight", "east", "south"):
        assert route.named_route(name).points[-1] == (567 - route.AIRLOCK_STANDOFF, 114), name


def test_the_floor_checked_for_a_route_covers_the_last_stretch_to_any_seeds_door():
    """The preflight floor is generated for the routes as written, and the check for a seed's own door must find the
    hull's whole footprint on it, whichever door in the box that is."""
    xs, zs = airlock.door_box()
    hull = max(helmsim.Hull().bow, helmsim.Hull().stern, helmsim.Hull().beam)
    for name in ("straight", "east", "south"):
        spec = route.named_route(name)
        x0, z0, x1, z1 = route.route_bounds(spec)
        for door in ((xs[0], zs[0]), (xs[-1], zs[0]), (xs[0], zs[-1]), (xs[-1], zs[-1])):
            ended = route.to_airlock(spec, door)
            assert ended.points[:-1] == spec.points[:-1]
            end_x, end_z = ended.points[-1]
            assert end_x == door[0] - route.AIRLOCK_STANDOFF and end_z == door[1]
            assert x0 + hull <= end_x <= x1 - hull and z0 + hull <= end_z <= z1 - hull, f"{name} to {door}"


def test_the_keycard_cooldown_and_compass_are_in_the_text():
    assert numbers("keycard") == {bq.KEYCARD_COOLDOWN_TICKS // 20}
    assert "Council Bearing" in text("keycard") and "Council Bearing" in text("dome")


def test_the_cell_quest_matches_the_recipe_script():
    zinc = cell_zinc()
    assert not numbers("cell")
    assert QUESTS["zinc"].tasks == (("item", "create:zinc_ingot", zinc),)


def test_the_helmsman_text_names_every_control():
    for lever in ("FOLLOW", "GOVERNOR"):
        assert lever in text("helmsman")
    assert "levers beside the seat" in text("helmsman")
    for key in ("W", "S", "A", "D", "Space", "Left Shift"):
        assert re.search(rf"\b{key}\b", text("helmsman")), key
    assert "GOVERNOR is on" in text("helmsman") and "own risk" in text("helmsman")
    assert numbers("helmsman") == {HELM["depth"]["clearance_default"], HELM["depth"]["surface_y"] - HELM["depth"]["ceiling_y"],
                                   256}
    assert numbers("screw") == {9, 3, round(HELM["plant"]["cruise_mps"])}
    assert str(round(HELM["plant"]["cruise_mps"])) in text("screw")


def test_the_helmsman_text_names_the_wheel_and_not_the_typewriter():
    assert "ship's wheel in front of the seat" in text("helmsman")
    assert "typewriter" not in text("helmsman").lower()


def test_the_screw_text_has_no_hull_cutting_advice():
    for key in ("screw", "launch", "thruster"):
        assert "encased shaft" not in text(key).lower()
    assert "seals" in text("screw")


def test_the_thruster_can_turn_the_sifter_first():
    assert "turn the sifter" in text("thruster")
    assert "thruster" in text("dredge")


def test_the_kelp_quest_quotes_the_harpoon_recipe_the_script_holds():
    script = (SCRIPTS / "harpoon_gun.js").read_text()
    pattern = re.search(r"\[\s*((?:'[^']*',?\s*)+)\]", script).group(1)
    assert (pattern.count("C"), pattern.count("N"), pattern.count("R")) == (bq.HARPOON_COPPER, bq.HARPOON_NUGGETS, 1)
    assert "harpoon gun" in text("kelp")


def test_the_harpoon_tooltip_quotes_the_recipe_and_the_anvil_repair():
    lang = json.loads((ROOT / "tools/tweaks-mod/src/main/resources/assets/packpack_tweaks/lang/en_us.json").read_text())
    craft = lang["item.packpack_tweaks.harpoon_gun.tooltip.craft"]
    assert f"{bq.HARPOON_COPPER} copper ingots" in craft
    assert f"{bq.HARPOON_NUGGETS} iron nuggets" in craft
    assert "1 redstone" in craft
    assert "anvil" in lang["item.packpack_tweaks.harpoon_gun.tooltip.repair"]


def test_the_kelp_quest_names_the_barrel_fuel_the_start_sub_holds():
    assert numbers("kelp") == {bq.START_FUEL_BLOCKS, bq.BARREL_KELP_BLOCKS, bq.BARREL_DRIED_KELP, bq.BARREL_COD,
                               bq.START_FUEL_BLOCKS + bq.BARREL_KELP_BLOCKS, bq.KELP_PER_BLOCK, bq.HARPOON_COPPER, bq.HARPOON_NUGGETS}
    assert "Fuel in the Barrel" == QUESTS["kelp"].title
    placed = start_sub.blocks()
    held = {}
    for cell, items in start_sub.container_contents().items():
        for _, item, count in items:
            held[(placed[cell].split("[")[0], item.split("[")[0])] = count
    assert held[("minecraft:furnace", "minecraft:dried_kelp_block")] == bq.START_FUEL_BLOCKS
    assert held[("minecraft:barrel", "minecraft:dried_kelp_block")] == bq.BARREL_KELP_BLOCKS
    assert held[("minecraft:barrel", "minecraft:dried_kelp")] == bq.BARREL_DRIED_KELP
    assert held[("minecraft:barrel", "minecraft:cooked_cod")] == bq.BARREL_COD


def fish_trap_ingredients() -> dict[str, int]:
    """item -> how many of it the fish trap's recipe takes, read from the script's pattern and key."""
    script = (SCRIPTS / "fish_trap.js").read_text()
    pattern = "".join(re.findall(r"'([A-Z]{3})'", script))
    key = dict(re.findall(r"(\w): '([a-z_:]+)'", script))
    return {item: pattern.count(letter) for letter, item in key.items()}


def test_the_fish_trap_quest_is_the_traps_own_numbers():
    ingredients = fish_trap_ingredients()
    assert ingredients == {"minecraft:kelp": 4, "minecraft:oak_planks": 4, "minecraft:iron_nugget": 1}
    constants = json.loads((ROOT / "tools/tweaks-mod/src/main/resources/packpack/fish_trap_constants.json").read_text())
    minutes = lambda one_in: round(one_in * constants["attempt_ticks"] / 1200)  # noqa: E731
    assert numbers("fish_trap") == {minutes(constants["baited_one_in"]), minutes(constants["unbaited_one_in"]),
                                    constants["crowd_radius"]}
    assert QUESTS["fish_trap"].tasks == (bq.item("packpack_tweaks:fish_trap"),)
    assert "Kelp in the first slot is bait" in text("fish_trap")
    assert constants["baited_one_in"] < constants["unbaited_one_in"]


def test_the_quests_that_leave_recipes_to_the_recipe_viewer_carry_no_numbers():
    assert numbers("wake") == {200}
    assert not numbers("sediment") and not numbers("andesite") and not numbers("alloy")
    assert not numbers("suit") and not numbers("launch")
    assert numbers("plating") == {bq.HULL_RATING}


BOOK = bq.CHAPTER1 + bq.STEAM + bq.COUNCIL


def test_every_page_of_quest_text_fits_the_panel_and_the_first_page_reads_at_a_glance():
    for q in BOOK:
        pages = bq.pages(q.description)
        assert all(sum(len(line) + 1 for line in page) <= bq.PAGE_CHARS for page in pages), q.key
        assert all(pages), f"{q.key} has an empty page"
        assert 2 <= len(pages[0]) <= bq.FIRST_PAGE_LINES or len(pages[0]) == 1 and len(pages) == 1, q.key
        assert all(len(line) <= 170 for page in pages for line in page), q.key


def test_every_quest_states_its_goal_in_a_short_subtitle():
    for q in BOOK:
        assert q.subtitle and len(q.subtitle) <= 60 and q.subtitle == q.subtitle.strip() and "&" not in q.subtitle, q.key
        assert f"subtitle: {bq.snbt_string(q.subtitle)}" in bq.quest_snbt("chapter_1", q)


def test_colour_codes_are_the_book_vocabulary_and_every_span_is_closed():
    allowed = {code[1] for code in bq.COLOURS.values()} | {"r"}
    for q in BOOK:
        for line in q.description:
            if line == bq.PAGEBREAK:
                continue
            codes = re.findall(r"&(.)", line)
            assert set(codes) <= allowed, (q.key, line)
            assert "&" not in bq.plain(line), (q.key, line)
            assert codes.count("r") == len(codes) - codes.count("r"), (q.key, line)


def test_quest_text_follows_the_house_style():
    for q in BOOK:
        for line in (q.title, q.subtitle, *(bq.plain(d) for d in q.description)):
            assert "—" not in line and "–" not in line, q.key
            assert line == line.strip() and "  " not in line, q.key


def test_every_ocean_floor_is_sand_with_gravel_patches(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_seabed_cover()

    def read(path):
        return json.loads((tmp_path / path).read_text())

    modifier = read("data/packpack/neoforge/biome_modifier/seabed.json")
    assert set(modifier["biomes"]) == {f"minecraft:{b}" for biomes in wg.SEABED_COVER.values() for b in biomes}
    assert "packpack:seabed_gravel_patch" in modifier["features"]
    placed = read("data/packpack/worldgen/placed_feature/seabed_gravel_patch.json")
    kinds = {p["type"]: p for p in placed["placement"]}
    assert kinds["minecraft:block_predicate_filter"]["predicate"]["fluids"] == "minecraft:water"
    # A disk is radius 2 to 5, about 45 columns: past 2 a chunk they join into a gravel floor with sand holes.
    assert kinds["minecraft:count"]["count"] == 2
    assert not (tmp_path / "data/packpack/worldgen/configured_feature/seabed_gravel.json").exists()


def test_seabed_gravel_is_deep_enough_to_dig_in_the_built_datapack(tmp_path, monkeypatch):
    monkeypatch.setattr(wg, "DATAPACK", tmp_path)
    wg.write_seabed_cover()
    name = "seabed_gravel_patch"
    built = json.loads((tmp_path / f"data/packpack/worldgen/configured_feature/{name}.json").read_text())
    committed = json.loads((wg.REPO / f"pack/datapacks/pack-pack-worldgen/data/packpack/worldgen/configured_feature/{name}.json").read_text())
    assert built["config"]["half_height"] >= 3, f"{name} leaves sand under the first gravel blocks"
    assert committed == built, f"{name} in the datapack is stale, run tools/build_worldgen.py"


def test_the_cell_quest_says_where_the_battery_is():
    # A fitter agent spent three minutes searching both decks: the battery sits beside the computer, at the back of the bridge.
    import start_sub
    names = start_sub.named_blocks()
    battery, computer, seat = names["battery"], names["computer"], names["seat"]
    assert sum(abs(a - b) for a, b in zip(battery, computer, strict=True)) == 1
    assert battery[2] < 0 and battery[0] < seat[0], "port side, aft of the seat"
    assert "beside the relic computer at the back of the bridge, on the port side" in text("cell")


def test_the_spare_suit_is_the_kit_suit_once_and_open_from_the_start():
    """Nick died with the suit in his hotbar and his grave lay where only a suit reaches: one spare, claimed once."""
    quest = QUESTS["lost_at_depth"]
    kit = [item.split("[")[0] for item in start_sub.STARTER_KIT]
    assert quest.optional and not quest.after, "visible and claimable from the first minute"
    assert [r.split("{")[0] for r in quest.rewards] == [*kit[:4], *kit[4:6], "create:copper_backtank"]
    assert f'"create:banktank_air": {world_layers.BACKTANK_AIR}' in quest.rewards[-1], "the backtank comes full, like the kit's"
    assert "armour slots" in text("lost_at_depth") and "once" in text("lost_at_depth")
    written = bq.quest_snbt("chapter_1", quest)
    assert written.count('type: "item"') == 7 and "repeatable" not in written
    tank = f'{{"create:banktank_air": {world_layers.BACKTANK_AIR}}}'
    assert f'item: {{ components: {tank}, count: 1, id: "create:copper_backtank" }}' in written


def test_suit_up_waits_for_the_suit_to_be_worn():
    assert QUESTS["suit"].tasks == (bq.advancement("packpack:chapter1/suited"),)
    worn = wg.CHAPTER1_ADVANCEMENTS["suited"][4]["done"]["conditions"]["player"][0]["predicate"]["equipment"]
    assert [worn[slot]["items"] for slot in ("head", "chest", "legs", "feet")] == list(bq.SUIT)
    assert list(bq.SUIT) == [item.split("[")[0] for item in start_sub.STARTER_KIT[:4]]
    assert "armour slots" in text("suit") and "hatch" not in text("suit")

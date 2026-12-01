#!/usr/bin/env python3
"""Write the FTB Quests book (pack/config/ftbquests/quests) from the chapter definitions below.

Quest and task ids are hashed from their names, so they stay the same across runs and quest
progress in existing worlds keeps pointing at the right quests.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUESTS = ROOT / "pack/config/ftbquests/quests"


@dataclass(frozen=True)
class Quest:
    key: str
    title: str
    description: tuple[str, ...]
    x: float
    y: float
    icon: str
    tasks: tuple[tuple, ...]
    after: tuple[str, ...] = ()
    optional: bool = False
    xp: int = 25
    shape: str = ""
    extra: dict = field(default_factory=dict)


def item(item_id: str, count: int = 1) -> tuple:
    return ("item", item_id, count)


def advancement(advancement_id: str) -> tuple:
    return ("advancement", advancement_id)


def checkmark() -> tuple:
    return ("checkmark",)


CHAPTER1 = (
    Quest("suit", "Suit Up", (
        "Your sub lies on the floor two hundred metres down. Read the expedition log on the bridge.",
        "",
        "The diving suit and the backtank are in the chest by the bunks. Wear all of it outside: the water crushes anyone without it this deep.",
    ), 0, 0, "create:copper_diving_helmet", (item("create:copper_diving_helmet"),), shape="hexagon"),
    Quest("air", "Air", (
        "The hand pump by the bunks still works. Hold the crank and it fills the spare tank standing on it, a couple of minutes for a full one.",
        "Above the waterline the air burns, so there is no breathing up there.",
    ), 2, 0, "create:hand_crank", (checkmark(),), after=("suit",)),
    Quest("kelp", "Kelp Wood", (
        "No trees grow down here. Smelt kelp in the sub's furnace, pack nine dried kelp into a block, and a block crafts into four planks.",
        "A placed dried kelp block also stands in for a stripped log when you make Create casings.",
    ), 0, 2, "minecraft:dried_kelp_block", (item("minecraft:dried_kelp_block", 4),), after=("suit",)),
    Quest("salvage", "Salvage", (
        "Three subs went down near yours, each with a sea lantern still burning:",
        "a supply skiff about 70 blocks east (64, 24), a survey sub about 115 north (40, -110), and a council courier about 140 west (-120, 70).",
        "Their barrels hold the parts you can't make yet: a propeller, iron, copper and redstone. The courier's stern still holds its drive.",
    ), 2, 2, "minecraft:barrel", (item("create:propeller"),), after=("suit",)),
    Quest("sediment", "Sea Sediment", (
        "There is no stone on the sea floor either. Two sand and two gravel pack into two sea sediment, and sediment smelts into stone.",
    ), 0, 4, "packpack_tweaks:sea_sediment", (item("packpack_tweaks:sea_sediment", 8),), after=("kelp",)),
    Quest("andesite", "Andesite", (
        "Stone, gravel and a clay ball make two andesite: the start of everything Create.",
    ), 0, 6, "minecraft:andesite", (item("minecraft:andesite", 4),), after=("sediment",)),
    Quest("alloy", "Andesite Alloy", (
        "Andesite with iron nuggets from the salvage makes andesite alloy. Shafts, cogwheels and the hand crank all start here.",
        "For a casing, place a dried kelp block and use the alloy on it.",
    ), 2, 6, "create:andesite_alloy", (item("create:andesite_alloy", 4),), after=("andesite", "salvage")),
    Quest("dredge", "The Dredge", (
        "An encased fan blowing through water washes what it passes over, and it works fine at the bottom of the sea.",
        "Drop sea sediment in front of a fan turned by the hand crank: iron and copper nuggets most of the time, zinc now and then, clay and flint.",
    ), 4, 6, "create:encased_fan", (item("create:encased_fan"),), after=("alloy",), xp=50),
    Quest("zinc", "Zinc", (
        "Zinc only turns up in about one wash in eight. Two ingots are what the battery needs, so it's time to keep the fan busy.",
    ), 6, 6, "create:zinc_ingot", (item("create:zinc_ingot", 2),), after=("dredge",)),
    Quest("cell", "Relic Power Cell", (
        "The sub's relic battery is flat. Around noon a little light reaches the floor and it wakes, but the charge won't hold.",
        "Copper and zinc around an andesite alloy core make a new cell. Use it on the battery and it holds a charge day and night.",
    ), 6, 4, "packpack_tweaks:relic_power_cell", (item("packpack_tweaks:relic_power_cell"),), after=("zinc",), xp=50),
    Quest("keycard", "Council Records", (
        "With steady power the relic computer on the bridge can finish decrypting the council records.",
        "It prints a keycard: dome access, east.",
    ), 6, 2, "packpack_tweaks:council_keycard", (advancement("packpack:chapter1/keycard"),), after=("cell",), xp=100),
    Quest("thruster", "The Courier's Drive", (
        "The council courier's stern still holds a relic thruster. Mine it out and bring it home.",
        "It turns a shaft while it gets a redstone signal, so set it next to the repaired battery or wire it to a lever.",
    ), 4, 2, "packpack_tweaks:relic_thruster", (item("packpack_tweaks:relic_thruster"),), after=("salvage",), optional=True),
    Quest("propellers", "Propellers", (
        "A submarine propeller is an industrial iron block, a propeller and a shaft. Nine in a 3 by 3 behind the hull, turned by the thruster, cruise at about three blocks a second.",
        "Bring the shaft through the hull as an encased shaft so the hull stays sealed, and keep everything within the sub's footprint.",
    ), 4, 0, "create_submarine:submarine_propeller", (item("create_submarine:submarine_propeller"),), after=("thruster", "dredge"), optional=True),
    Quest("launch", "Under Way", (
        "With the battery repaired and the thruster aboard, the relic helm on the bridge frees her from the bottom.",
        "The escape pod stays behind as your respawn until you reach a dome. You can walk there too, she's just faster and dry.",
    ), 6, 0, "packpack_tweaks:relic_helm", (advancement("packpack:chapter1/launch"),), after=("propellers", "cell"), optional=True, xp=100),
    Quest("dome", "Under Glass", (
        "The nearest dome lies east, six or seven hundred blocks out. Its airlock faces your sub, under a sea lantern.",
        "The keycard cycles you through without letting the sea in.",
    ), 8, 2, "packpack_tweaks:dome_airlock", (advancement("packpack:chapter1/dome"),), after=("keycard",), xp=200, shape="hexagon"),
    Quest("plating", "Hull Plating", (
        "Every dome's airlock tube holds a cache of relic plating, glass and a door: the plating your sub is made of, and the way to make her bigger.",
    ), 10, 2, "packpack_tweaks:relic_hull", (item("packpack_tweaks:relic_hull", 8),), after=("dome",)),
)


def object_id(*parts: str) -> str:
    return hashlib.sha256("/".join(("pack-pack", *parts)).encode()).hexdigest()[:16].upper()


def snbt_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def task_snbt(chapter: str, quest: Quest, index: int, task: tuple) -> str:
    task_id = object_id(chapter, quest.key, "task", str(index))
    if task[0] == "item":
        _, item_id, count = task
        count_line = f"\n\t\t\t\tcount: {count}L" if count > 1 else ""
        return (f'{{\n\t\t\t\tid: "{task_id}"\n\t\t\t\titem: {{ count: 1, id: "{item_id}" }}{count_line}\n'
                f'\t\t\t\ttype: "item"\n\t\t\t}}')
    if task[0] == "advancement":
        return (f'{{\n\t\t\t\tadvancement: "{task[1]}"\n\t\t\t\tcriterion: ""\n\t\t\t\tid: "{task_id}"\n'
                f'\t\t\t\ttype: "advancement"\n\t\t\t}}')
    return f'{{\n\t\t\t\tid: "{task_id}"\n\t\t\t\ttype: "checkmark"\n\t\t\t}}'


def quest_snbt(chapter: str, quest: Quest) -> str:
    lines = ["\t\t{"]
    if quest.after:
        lines.append("\t\t\tdependencies: [" + ", ".join(f'"{object_id(chapter, a)}"' for a in quest.after) + "]")
    lines.append("\t\t\tdescription: [" + " ".join(snbt_string(d) for d in quest.description) + "]")
    lines.append(f'\t\t\ticon: {{ count: 1, id: "{quest.icon}" }}')
    lines.append(f'\t\t\tid: "{object_id(chapter, quest.key)}"')
    if quest.optional:
        lines.append("\t\t\toptional: true")
    lines.append(f'\t\t\trewards: [{{\n\t\t\t\tid: "{object_id(chapter, quest.key, "reward")}"\n'
                 f'\t\t\t\ttype: "xp"\n\t\t\t\txp: {quest.xp}\n\t\t\t}}]')
    if quest.shape:
        lines.append(f'\t\t\tshape: "{quest.shape}"')
    lines.append("\t\t\ttasks: [" + ", ".join(task_snbt(chapter, quest, i, t) for i, t in enumerate(quest.tasks)) + "]")
    lines.append(f"\t\t\ttitle: {snbt_string(quest.title)}")
    lines.append(f"\t\t\tx: {quest.x:.1f}d")
    lines.append(f"\t\t\ty: {quest.y:.1f}d")
    lines.append("\t\t}")
    return "\n".join(lines)


def chapter_snbt(name: str, title: str, icon: str, quests: tuple[Quest, ...], order: int) -> str:
    keys = {q.key for q in quests}
    for q in quests:
        missing = set(q.after) - keys
        if missing:
            raise SystemExit(f"quest {q.key} depends on unknown {sorted(missing)}")
    body = "\n".join(quest_snbt(name, q) for q in quests)
    return (f'{{\n\tdefault_hide_dependency_lines: false\n\tdefault_quest_shape: ""\n\tfilename: "{name}"\n'
            f'\tgroup: ""\n\ticon: {{ count: 1, id: "{icon}" }}\n\tid: "{object_id(name)}"\n\torder_index: {order}\n'
            f'\tquest_links: [ ]\n\tquests: [\n{body}\n\t]\n\ttitle: {snbt_string(title)}\n}}\n')


DATA = """{
\tdefault_autoclaim_rewards: "disabled"
\tdefault_consume_items: false
\tdefault_quest_shape: "circle"
\tdefault_reward_team: false
\tdetection_delay: 20
\tdisable_gui: false
\tdrop_book_on_death: false
\tgrid_scale: 0.5d
\ticon: { count: 1, id: "packpack_tweaks:relic_computer" }
\tpause_game: false
\tprogression_mode: "flexible"
\tshow_lock_icons: true
\ttitle: "pack-pack"
\tversion: 13
}
"""


def main() -> None:
    (QUESTS / "chapters").mkdir(parents=True, exist_ok=True)
    (QUESTS / "data.snbt").write_text(DATA)
    (QUESTS / "chapter_groups.snbt").write_text("{\n\tchapter_groups: [ ]\n}\n")
    (QUESTS / "chapters" / "chapter_1.snbt").write_text(
        chapter_snbt("chapter_1", "Chapter 1: Lost Below", "packpack_tweaks:relic_computer", CHAPTER1, 0))
    print(f"{len(CHAPTER1)} quests: {QUESTS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

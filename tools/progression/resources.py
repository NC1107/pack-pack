"""The base resources the solver reduces everything to, and where this world gives each one.

A resource with at least one source of status HAVE is supplied today. A VERIFY source is one the pack should give by
its configuration but nobody has seen in a running world. PROPOSED sources are designs, kept next to the resource they
would fill so the document and the tests read the same table. A resource with only candidates is a GAP.
"""

from __future__ import annotations

from dataclasses import dataclass

HAVE, VERIFY, PROPOSED = "have", "verify", "proposed"
ONE_SHOT, TRICKLE, STEADY, PLENTIFUL = "one-shot", "trickle", "steady", "plentiful"
SEDIMENT = "pack/kubejs/server_scripts/sediment.js"
STEAM = "pack/kubejs/server_scripts/steam_age.js"
VENTS = "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentLayout.java"
COUNCIL = "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/CouncilRules.java"
WORLDGEN = "tools/build_worldgen.py"
NO_ORES = "pack/kubejs/server_scripts/no_ore_veins.js"
FISH_METAL = "pack/kubejs/server_scripts/fish_metal.js"
PLAN = "docs/plan.md"


@dataclass(frozen=True)
class Source:
    how: str
    status: str
    renewable: bool
    rate: str
    cites: tuple[str, ...] = ()


@dataclass(frozen=True)
class Resource:
    node: str
    label: str
    sources: tuple[Source, ...] = ()
    price: float = 1.0
    unit: str = "dust"

    def supplied(self) -> bool:
        return any(s.status == HAVE for s in self.sources)

    def status(self) -> str:
        if self.supplied():
            return "supplied"
        return "verify" if any(s.status == VERIFY for s in self.sources) else "GAP"


def have(how: str, rate: str, *cites: str, renewable: bool = True) -> Source:
    return Source(how, HAVE, renewable, rate, cites)


def verify(how: str, rate: str, *cites: str, renewable: bool = True) -> Source:
    return Source(how, VERIFY, renewable, rate, cites)


def proposed(how: str, rate: str, *cites: str, renewable: bool = True) -> Source:
    return Source(how, PROPOSED, renewable, rate, cites)


SIFTED = "sifted from sea sediment (sand and gravel dug anywhere)"
VENT_ORE = "mined from a vent field's basalt ore outcrops"
# A candidate costs three times a supplied resource, so the solver walks the world's own chemistry before it reaches for one.
CANDIDATE_PRICE = 3.0


def mineral(name: str, how: str, rate: str = TRICKLE, *, label: str | None = None) -> Resource:
    return Resource(f"i:gtceu:{name}_dust", label or name.replace("_", " "), (proposed(how, rate, PLAN),), CANDIDATE_PRICE)


WORLD: tuple[Resource, ...] = (
    Resource("i:gtceu:iron_dust", "iron", (
        have(SIFTED + ", plus wreck and city salvage and fish nuggets", STEADY, SEDIMENT, FISH_METAL, WORLDGEN),)),
    Resource("i:gtceu:copper_dust", "copper", (have(SIFTED + ", plus city loot", STEADY, SEDIMENT, WORLDGEN),)),
    Resource("i:gtceu:zinc_dust", "zinc", (have(SIFTED, TRICKLE, SEDIMENT),)),
    Resource("i:gtceu:tin_dust", "tin", (
        have("hammered or ground from sea sediment on the steam machines", TRICKLE, STEAM),
        have("smelted from vent cassiterite", STEADY, VENTS))),
    Resource("i:gtceu:gold_dust", "gold", (have(SIFTED + " on the brass meshes (5 to 13 percent a sift), city loot nuggets", TRICKLE, SEDIMENT, WORLDGEN),)),
    Resource("i:gtceu:sulfur_dust", "sulfur", (
        have("sulfur crusts on the vent chimneys' flanks (a field's 14 crusts give 56 dust, a return after a long absence 40)", STEADY, VENTS),
        have(SIFTED + " (tiny dust)", TRICKLE, SEDIMENT))),
    Resource("i:minecraft:redstone", "redstone", (have(SIFTED + " on the advanced brass mesh, city loot", TRICKLE, SEDIMENT, WORLDGEN),), unit="item"),
    Resource("i:minecraft:kelp", "kelp", (have("grows on every sea floor", PLENTIFUL, STEAM),), unit="item"),
    Resource("i:minecraft:sand", "sand", (have("dug from the floor", PLENTIFUL, SEDIMENT),), unit="item"),
    Resource("i:minecraft:gravel", "gravel", (have("dug from the floor", PLENTIFUL, SEDIMENT),), unit="item"),
    Resource("i:minecraft:cobblestone", "cobblestone", (have("stone dug from the floor", PLENTIFUL, SEDIMENT),), unit="item"),
    Resource("i:minecraft:stone", "stone", (have("stone dug from the floor", PLENTIFUL, SEDIMENT),), unit="item"),
    Resource("i:minecraft:andesite", "andesite", (have("andesite from the floor's stone blobs, or crafted from sediment", PLENTIFUL, SEDIMENT),), unit="item"),
    Resource("i:minecraft:diorite", "diorite", (verify("vanilla diorite blobs under the floor; no pack datapack removes them", PLENTIFUL, WORLDGEN),), unit="item"),
    Resource("i:minecraft:granite", "granite", (verify("vanilla granite blobs under the floor; no pack datapack removes them", PLENTIFUL, WORLDGEN),), unit="item"),
    Resource("i:minecraft:clay_ball", "clay", (have(SIFTED, TRICKLE, SEDIMENT),), unit="item"),
    Resource("i:minecraft:flint", "flint", (have(SIFTED, TRICKLE, SEDIMENT),), unit="item"),
    Resource("i:gtceu:raw_cassiterite", "raw cassiterite", (have(VENT_ORE, STEADY, VENTS),), unit="item"),
    Resource("i:gtceu:raw_galena", "raw galena", (have(VENT_ORE, STEADY, VENTS),), unit="item"),
    Resource("i:gtceu:raw_sphalerite", "raw sphalerite", (have(VENT_ORE, TRICKLE, VENTS),), unit="item"),
    Resource("i:gtceu:raw_pyrite", "raw pyrite", (have(VENT_ORE, STEADY, VENTS),), unit="item"),
    Resource("i:gtceu:nickel_dust", "nickel", (
        have("raw garnierite from a vent field's basalt ore (6 to 9 blocks), about 2.9 dust each: macerated, centrifuged and electrolysed", STEADY, VENTS),
        have("the macerator's 14 percent byproduct on raw iron and its crushed ore, about 0.28 a raw iron", TRICKLE, SEDIMENT))),
    Resource("i:gtceu:silver_dust", "silver", (
        have("a byproduct of vent galena: the thermal centrifuge gives 33 percent and the refined ore's macerator 14, about 0.9 dust per raw galena",
             STEADY, VENTS),)),
    Resource("i:minecraft:diamond", "diamond", (have("vent diamond ore", ONE_SHOT, VENTS, renewable=False),), unit="item"),
    Resource("f:minecraft:water", "water", (have("the sea", PLENTIFUL),), unit="bucket"),
    Resource("f:minecraft:flowing_water", "flowing water", (have("the sea", PLENTIFUL),), unit="bucket"),
    Resource("f:gtceu:salt_water", "salt water", (
        verify("GregTech's bedrock fluid veins: salt water is about 60 percent of the veins under this world's oceans (50 to 99 mB a second, "
               "one in about 1.6 regions of 3 by 3 chunks, 4 seeds, tools/e2e/veinprobe.py), but the cheapest fluid drilling rig is MV and its recipe "
               "wants vanadium steel gears, so no rig can be built from what the world supplies yet", STEADY, NO_ORES),), unit="bucket"),
    Resource("f:gtceu:oil", "oil", (verify("bedrock fluid vein, ocean biomes add weight; drilling rig", STEADY, NO_ORES),), unit="bucket"),
    Resource("f:gtceu:natural_gas", "natural gas", (verify("bedrock fluid vein, about 6 percent of the veins here (100 to 174 mB a second, the nearest 265 to 686 blocks from the start); same MV rig as salt water", STEADY, NO_ORES),), unit="bucket"),
    Resource("f:gtceu:raw_oil", "raw oil", (verify("bedrock fluid vein; drilling rig", STEADY, NO_ORES),), unit="bucket"),
)

CANDIDATES: tuple[Resource, ...] = (
    mineral("salt", "evaporate seawater in a steam or LV machine (no recipe yet), or electrolyse brine", STEADY),
    mineral("bauxite", "a deep-trench sand layer or an Abyss vein", TRICKLE),
    mineral("rutile", "a trench sand layer (black sand), vent crusts", TRICKLE),
    mineral("ilmenite", "a trench sand layer (black sand)", TRICKLE),
    mineral("chromite", "ultramafic vent chimneys", TRICKLE),
    mineral("pyrolusite", "manganese nodules on the abyssal plain", TRICKLE, label="pyrolusite (manganese)"),
    mineral("scheelite", "an Abyss vein, or a requisition ware", TRICKLE),
    mineral("magnetite", "iron-rich vent mounds", TRICKLE),
    mineral("graphite", "burned kelp char under pressure, or a vent seam", TRICKLE),
    mineral("lepidolite", "an Abyss vein", ONE_SHOT, label="lepidolite (lithium)"),
    mineral("spodumene", "an Abyss vein", ONE_SHOT, label="spodumene (lithium)"),
    mineral("cobaltite", "an Abyss vein", ONE_SHOT, label="cobaltite (cobalt)"),
    mineral("molybdenite", "a vent crust", TRICKLE, label="molybdenite (molybdenum)"),
    mineral("vanadium_magnetite", "an Abyss vein", ONE_SHOT, label="vanadium magnetite"),
    mineral("cooperite", "an Abyss vein", ONE_SHOT, label="cooperite (platinum group)"),
    mineral("platinum", "an Abyss vein", ONE_SHOT),
    mineral("osmium", "an Abyss vein", ONE_SHOT),
    mineral("iridium", "an Abyss vein", ONE_SHOT),
    mineral("palladium", "an Abyss vein", ONE_SHOT),
    mineral("rhodium", "an Abyss vein", ONE_SHOT),
    mineral("ruthenium", "an Abyss vein", ONE_SHOT),
    mineral("cadmium", "a sphalerite byproduct", TRICKLE),
    mineral("barite", "a vent crust", TRICKLE),
    mineral("apatite", "guano and fish bone", TRICKLE),
    mineral("lapis", "a trench sand layer", TRICKLE),
    mineral("tetrahedrite", "a vent chimney", TRICKLE),
    mineral("bornite", "a vent chimney", TRICKLE),
    mineral("sodalite", "a trench sand layer", TRICKLE),
    mineral("calcite", "shell and coral rubble", STEADY),
)


# The materials GregTech expects to be mined, from the crushed ores of the recipe dump: every one is a candidate that
# nothing in this world gives. Aluminium (the next tier's metal) and lead (smelted from vent galena) are left out so
# the solver has to walk the chemistry for them.
ORE_LINE = (
    "almandine", "alunite", "amethyst", "apatite", "asbestos", "barite", "basaltic_mineral_sand", "bastnasite", "bauxite",
    "bentonite", "beryllium", "blue_topaz", "bornite", "calcite", "cassiterite_sand", "certus_quartz", "chalcocite",
    "chalcopyrite", "chromite", "cinnabar", "cobalt", "cobaltite", "cooperite", "diamond", "diatomite", "electrotine",
    "emerald", "fullers_earth", "garnet_sand", "garnierite", "glauconite_sand", "goethite", "granitic_mineral_sand",
    "graphite", "green_sapphire", "grossular", "gypsum", "hematite", "ilmenite", "kyanite", "lapis", "lazurite",
    "lepidolite", "lithium", "magnesite", "magnetite", "malachite", "mica", "molybdenite", "molybdenum", "monazite",
    "naquadah", "neodymium", "nether_quartz", "nickel", "oilsands", "olivine", "opal", "palladium", "pentlandite",
    "pitchblende", "platinum", "pollucite", "powellite", "pyrochlore", "pyrolusite", "pyrope", "quartzite", "realgar",
    "red_garnet", "rock_salt", "ruby", "salt", "saltpeter", "sapphire", "scheelite", "silver", "soapstone", "sodalite",
    "spessartine", "spodumene", "stibnite", "talc", "tantalite", "thorium", "topaz", "tricalcium_phosphate", "trona",
    "tungstate", "uraninite", "vanadium_magnetite", "wulfenite", "yellow_garnet", "yellow_limonite", "zeolite",
)
# Gems are scarcer than the mineral they are the clear crystal of, so the solver turns to bauxite before sapphire.
GEMS = ("amethyst", "blue_topaz", "diamond", "emerald", "green_sapphire", "opal", "ruby", "sapphire", "topaz")
GEM_PRICE = 6.0
GENERIC_CANDIDATE = "an ore-line mineral GregTech expects mined; this world has no design for it yet"


def candidates() -> tuple[Resource, ...]:
    """The hand-written candidates, then every other ore-line mineral as a bare candidate."""
    named = {r.node for r in CANDIDATES} | {r.node for r in WORLD}
    bare = tuple(Resource(f"i:gtceu:{name}_dust", name.replace("_", " "), (proposed(GENERIC_CANDIDATE, TRICKLE),),
                          GEM_PRICE if name in GEMS else CANDIDATE_PRICE)
                 for name in ORE_LINE if f"i:gtceu:{name}_dust" not in named)
    return CANDIDATES + bare


def everything() -> dict[str, Resource]:
    return {r.node: r for r in (*WORLD, *candidates(), *dyes())}


DYES = ("white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray", "light_gray", "cyan", "purple", "blue",
        "brown", "green", "red", "black")
DYE_SOURCES = proposed("bone meal from fish, squid ink, kelp and coral pigments, or flowers in a dome garden", STEADY)


def dyes() -> tuple[Resource, ...]:
    return tuple(Resource(f"i:minecraft:{c}_dye", f"{c.replace('_', ' ')} dye", (DYE_SOURCES,), CANDIDATE_PRICE, "item") for c in DYES)


def prices() -> dict[str, float]:
    return {node: r.price for node, r in everything().items()}



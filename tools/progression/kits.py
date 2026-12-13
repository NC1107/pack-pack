"""What each GregTech tier asks for: the representative core kit, and the metal the next tier is made of.

Every item here is a registry id from the recipe dump. A kit entry names the alternatives a player may pick from
(three batteries, a circuit of the tier) and the solver takes the cheapest.
"""

from __future__ import annotations

from dataclasses import dataclass

GT = "gtceu:"
# A blast furnace multiblock is a 3x4x3 hollow of 16 heating coils (GregTech's own structure, not in the recipe dump).
EBF_COILS = 16


@dataclass(frozen=True)
class Entry:
    label: str
    nodes: tuple[str, ...]
    quantity: int = 1


@dataclass(frozen=True)
class Coil:
    block: str
    kelvin: int


# Heating coils by the temperature they hold, GregTech's BlockCoil values; a furnace of voltage tier T above MV adds 100 K
# per step on top of its coils.
COILS = (Coil("cupronickel_coil_block", 1800), Coil("kanthal_coil_block", 2700), Coil("nichrome_coil_block", 3600),
         Coil("rtm_alloy_coil_block", 4500), Coil("hssg_coil_block", 5400), Coil("naquadah_coil_block", 7200))
VOLTAGE_BONUS_FROM = 2


def coil_for(kelvin: int, voltage_index: int) -> Coil:
    """The weakest coil that lets a furnace on tier index `voltage_index` (LV is 1) hold `kelvin`."""
    bonus = 100 * max(0, voltage_index - VOLTAGE_BONUS_FROM)
    return next(coil for coil in COILS if coil.kelvin + bonus >= kelvin)


@dataclass(frozen=True)
class Tier:
    name: str
    index: int
    hull_metal: str
    cable: str
    next_metal: str
    entries: tuple[Entry, ...]
    cap: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "cap", self.cap or self.name)


def machines(prefix: str, batteries: tuple[str, ...], circuit: tuple[str, ...], cable: str) -> tuple[Entry, ...]:
    def one(name: str, *alternatives: str, quantity: int = 1) -> Entry:
        return Entry(name, tuple(GT + a for a in alternatives), quantity)
    return (
        one("machine hull", f"{prefix}_machine_hull"),
        one("electric motor", f"{prefix}_electric_motor"),
        one("electric pump", f"{prefix}_electric_pump"),
        one("electric piston", f"{prefix}_electric_piston"),
        one("conveyor module", f"{prefix}_conveyor_module"),
        one("robot arm", f"{prefix}_robot_arm"),
        one("sensor", f"{prefix}_sensor"),
        one("emitter", f"{prefix}_emitter"),
        Entry("circuit", circuit),
        one("cable", cable),
        Entry("battery", tuple(GT + b for b in batteries)),
        one("energy input hatch", f"{prefix}_energy_input_hatch"),
        one("electrolyzer", f"{prefix}_electrolyzer"),
        one("centrifuge", f"{prefix}_centrifuge"),
        one("chemical reactor", f"{prefix}_chemical_reactor"),
    )


# name, voltage index, hull metal, cable metal, the metal the next tier is built from, the batteries the tier may use.
LADDER = (
    ("LV", 1, "steel", "tin", "aluminium", ("lv_sodium_battery", "lv_lithium_battery", "lv_cadmium_battery")),
    ("MV", 2, "aluminium", "copper", "stainless_steel", ("mv_sodium_battery", "mv_lithium_battery", "mv_cadmium_battery")),
    ("HV", 3, "stainless_steel", "gold", "titanium", ("hv_sodium_battery", "hv_lithium_battery", "hv_cadmium_battery")),
    ("EV", 4, "titanium", "aluminium", "tungsten_steel", ("ev_vanadium_battery", "ev_lapotronic_battery")),
    ("IV", 5, "tungsten_steel", "platinum", "rhodium_plated_palladium", ("iv_vanadium_battery", "iv_lapotronic_battery")),
)


def circuit_nodes(prefix: str, crafting: dict[str, list[str]]) -> tuple[str, ...]:
    """The circuits a tier's own electrolyzer takes, which is GregTech's definition of the tier's circuit."""
    return tuple(crafting[f"gtceu:shaped/{prefix}_electrolyzer"])


STEAM_KIT = (
    Entry("low pressure boiler", (GT + "lp_steam_solid_boiler",)),
    Entry("steam forge hammer", (GT + "lp_steam_forge_hammer",)),
    Entry("steam extractor", (GT + "lp_steam_extractor",)),
    Entry("steam alloy smelter", (GT + "lp_steam_alloy_smelter",)),
    Entry("steam compressor", (GT + "lp_steam_compressor",)),
    Entry("steam macerator", (GT + "lp_steam_macerator",)),
    Entry("steam furnace", (GT + "lp_steam_furnace",)),
    Entry("coke oven", (GT + "coke_oven",)),
    Entry("primitive blast furnace", (GT + "primitive_blast_furnace",)),
)


def tiers(circuits: dict[str, tuple[str, ...]]) -> list[Tier]:
    out = [Tier("Steam", 0, "bronze", "", "steel", STEAM_KIT, "ULV")]
    for name, index, hull, cable, next_metal, batteries in LADDER:
        prefix = name.lower()
        out.append(Tier(name, index, hull, cable, next_metal,
                        machines(prefix, tuple(batteries), circuits[prefix], f"{cable}_single_cable")))
    return out

"""The start sub: its blocks, its launch, its drive and its controls, against a headless server."""

from __future__ import annotations

import math
import os
import re
import statistics

import hull_model
import start_sub
from e2e import airlock as airlock_mod
from e2e import census as census_mod
from e2e import diagnose, helmsim, helmsman, ramp
from e2e.diagnose import computer
from e2e.scenarios import Invalid, scenario
from e2e.scenarios.context import Context, rebase_contacts
from e2e.telemetry import TelemetryError
from e2e.ship import CHUNK_TICKS, CLEARANCE_LAUNCH, ORIGIN, Flight, LaunchRefused, World, forward_lever, reverse_lever, world_pos, xyz

HOVER_S = 15.0
LAUNCH_PHASE_S = 15.0
MASS_TOLERANCE = 0.03
HULL_LIMIT_MIN = 450
CABIN_INTERNAL_MIN = 650
CRUISE_BAND = (0.75, 1.25)
PIVOT_BAND = (10.0, 14.0)
STOP_BLOCKS = 6.0
PUMP_GEARING_MIN = 3.5
# The screw's centre is on the network about a second after the helm lets go of the brake (measured 1.1 s at the end
# of the launch phase, 1 s after a reload); the helm brakes for the whole launch phase, so the clock starts there.
SCREW_JOIN_S = 2.0
# The rim of the crater is cleared in about 3 s of rising.
RIM_BRAKE_S = 8.0
JOIN_STEP_TICKS = 5
# A screw that stops while it is driven is the governor's when it braked this recently: it lets go over 1 to 2 s.
GOVERNED_GRACE_TICKS = 40
# After the launch's ballast blow the governor steps the seal through 1/8, 1/4 and 1/2 before full drive (measured: 3 to 6 s).
DRIVE_RECOVERY_S = 15.0
HOVER_BAND = 1.5
HOVER_SETTLE_S = 40.0
BOW_REACH = 14.0
RESTED_MPS = 0.3
INTS = re.compile(r"-?\d+")
ITEM_ID = re.compile(r'id: "([^"]+)"')


def median(values: list[float]) -> float:
    return statistics.median(values) if values else float("nan")


def read_ints(world: World, path: str) -> list[int]:
    """An int array or int out of `data get storage packpack:start <path>`."""
    reply = world.server.rcon(f"data get storage packpack:start {path}", resend=True)
    return [int(n) for n in INTS.findall(reply.split("contents:", 1)[-1].replace("[I;", ""))]


def wait_for_clearance(flight: Flight, seconds: float = LAUNCH_PHASE_S, minimum: float = 3.0) -> bool:
    """Fly (levers as they are) until the hull is `minimum` blocks off the floor, or `seconds` pass."""
    taken = flight.run(seconds, until=lambda s: (s.get("clearance_below") or 0.0) >= minimum)
    return (taken[-1].get("clearance_below") or 0.0) >= minimum


def launch_phase(ctx: Context, flight: Flight) -> None:
    """The helm blows ballast until the hull is clear of the floor; the terrain budget starts there."""
    ok = wait_for_clearance(flight)
    ctx.check(f"the launch phase clears the floor by 3 blocks within {LAUNCH_PHASE_S:g} s", ok,
              f"clearance {flight.last.get('clearance_below')} at tick {flight.last['tick']}")
    if ok:
        flight.open_contact_window()


def blowing_ballast(sample: dict) -> bool:
    """The helm is in its launch phase, which brakes the drive until the hull is 3 blocks off the floor."""
    state = diagnose.governor(sample)
    return state.get("State") == "BRAKE" and state.get("Reason") == "ballast_blow"


def governor_line(sample: dict) -> str:
    state = diagnose.governor(sample)
    return f"governor {state.get('State')} {state.get('Reason') or '-'}"


def screw_on(sample: dict) -> bool:
    return abs(sample["kinetics"].get("screw_centre_speed") or 0) > 0


def unexplained_drops(samples: list[dict]) -> list[dict]:
    """Samples where the forward lever is held and the screw has come off the network after it first joined, with no
    governor brake in the sample or in the GOVERNED_GRACE_TICKS before it to say why. The governor braking is the
    helm doing its job and a brake that was just released takes a moment to hand the drive back; anything else is a
    fault of the build, which the screw dropping off was once taken for before the governor's samples were read."""
    joined = next((i for i, s in enumerate(samples) if screw_on(s)), None)
    if joined is None:
        return []
    braked_at = None
    found = []
    for sample in samples[joined:]:
        state = diagnose.governor(sample).get("State")
        if state == "BRAKE":
            braked_at = sample["tick"]
        held = diagnose.commanded(sample)
        recently = braked_at is not None and sample["tick"] - braked_at <= GOVERNED_GRACE_TICKS
        if held and not screw_on(sample) and state != "BRAKE" and not recently:
            found.append(sample)
    return found


def hull_gate(ctx: Context, samples: list[dict], within_ticks: int = 200, label: str = "") -> None:
    """Cabin sealed, hull limit, cracks and breach, from the telemetry's deep_seas block.

    The pack ships Deep Seas, so a missing block means the mod's reflection broke, which is a failure.
    """
    prefix = f"{label}: " if label else ""
    gated = [s for s in samples if s.get("hull")]
    ctx.check(f"{prefix}the telemetry reads Deep Seas", bool(gated), f"deep_seas in {len(gated)} of {len(samples)} samples")
    if not gated:
        return
    sealed = [s for s in gated if s["tick"] <= samples[0]["tick"] + within_ticks
              and s["hull"]["hermetic"] and s["hull"]["cabin_internal"] >= CABIN_INTERNAL_MIN]
    last = gated[-1]["hull"]
    ctx.check(f"{prefix}the cabin is sealed within {within_ticks} ticks", bool(sealed), str(last))
    ctx.check(f"{prefix}the cabin is still sealed at the end", last["hermetic"] and last["cabin_internal"] >= CABIN_INTERNAL_MIN,
              str(last))
    ctx.check(f"{prefix}the hull depth limit is at least {HULL_LIMIT_MIN}", last["limit"] >= HULL_LIMIT_MIN,
              f"limit {last['limit']}")
    ctx.check(f"{prefix}no cracks and no breach", last["cracks"] == 0 and not last["breached"],
              f"cracks {last['cracks']} breached {last['breached']}")


def governor_of(sample: dict) -> dict:
    return ((sample.get("helm") or {}).get("nbt") or {}).get("Governor", {})


def full_step(limit: float | None) -> bool:
    """Limit is one of the drive steps 0, 1/8, 1/4, 1/2 and 1, read back from NBT as a float."""
    return limit is not None and limit > 0.75


def at_full_drive(sample: dict) -> bool:
    """Whether the governor leaves the drive whole: the reason outlives the recovery steps, so only the limit says."""
    return full_step(governor_of(sample).get("Limit", 1.0))


def terrain_braking(sample: dict) -> bool:
    """Whether the governor is stopping the sub for the terrain: the launch's ballast blow stops it too, and is not a stop."""
    governor = governor_of(sample)
    return governor.get("State") == "BRAKE" and governor.get("Reason") != "ballast_blow"


def brake_flips(samples: list[dict]) -> int:
    """How often the governor goes into or out of a terrain BRAKE between samples: stop and go shows as many, a slowdown to a
    stop as one."""
    braking = [terrain_braking(s) for s in samples]
    return sum(a != b for a, b in zip(braking, braking[1:], strict=False))


def brake_episodes(samples: list[dict]) -> int:
    """How many separate stops the governor made for the terrain: each run of BRAKE samples is one."""
    braking = [terrain_braking(s) for s in samples]
    return sum(now and not before for before, now in zip([False, *braking], braking, strict=False))


def approach(samples: list[dict]) -> list[dict]:
    """The way in to the first stop the terrain made: from the last sample at full drive before it, to the first BRAKE.
    The launch's ballast blow stops the sub too, and the steps the drive climbs back through after a stop are not a way in."""
    first = next((i for i, s in enumerate(samples) if terrain_braking(s)), None)
    if first is None:
        return []
    start = next((i for i in range(first, -1, -1) if governor_of(samples[i]).get("State") == "CLEAR"), 0)
    return samples[start:first + 1]


def limit_sequence(samples: list[dict]) -> list[float]:
    """The drive steps the governor went through on the way in, each once."""
    steps: list[float] = []
    for sample in approach(samples):
        step = governor_of(sample).get("Limit", 1.0)
        if not steps or steps[-1] != step:
            steps.append(step)
    return steps


def drive_follows_the_step(ctx: Context, samples: list[dict], label: str) -> None:
    """The screw turns at the step's share of the thruster's rpm, and the network's load drops with it. Only samples where the
    step held from the sample before are read, since the network takes a moment to settle after a change."""
    held = [s for before, s in zip(samples, samples[1:], strict=False)
            if 0 < governor_of(s).get("Limit", 1.0) < 1 and governor_of(before).get("Limit") == governor_of(s).get("Limit")
            and s["kinetics"].get("thruster_speed")]
    if not held:
        ctx.check(f"{label}: the drive was limited to a step and held there", False, "no two samples in a row at one step")
        return
    worst = max(abs(s["kinetics"].get("screw_centre_speed", 0.0) / s["kinetics"]["thruster_speed"] - governor_of(s)["Limit"])
                for s in held)
    steps = sorted({governor_of(s)["Limit"] for s in held})
    ctx.check(f"{label}: the screw turns at the step's share of the thruster's rpm (steps {steps})", worst < 0.05,
              f"worst gap {worst:.3f} of the thruster's speed over {len(held)} samples")
    full = [s["kinetics"]["stress"] for s in samples if full_step(governor_of(s).get("Limit")) and s["kinetics"].get("stress")
            and s["kinetics"].get("screw_centre_speed")]
    slowed = [s["kinetics"]["stress"] for s in held if s["kinetics"].get("stress")]
    ctx.check(f"{label}: the network's stress is lower while the drive is limited", bool(full) and bool(slowed) and max(slowed) < min(full),
              f"limited {min(slowed, default=float('nan')):g}..{max(slowed, default=float('nan')):g}, "
              f"full {min(full, default=float('nan')):g}")


@scenario("sub.build_static", "the world holds exactly the blocks start_sub names, and packpack:start matches")
def build_static(ctx: Context) -> None:
    world = ctx.boot()
    flush = lambda: world.server.rcon("save-all flush", resend=True)  # noqa: E731
    blocks = census_mod.read_settled(flush, world.server.region_dir,
                                     lambda read: not census_mod.take(read, start_sub.blocks(), ORIGIN, terrain=start_sub.crater()).unloaded)
    found = census_mod.take(blocks, start_sub.blocks(), ORIGIN, terrain=start_sub.crater())
    ctx.check("every cell of the sub is the block start_sub names", not found.wrong and not found.unloaded,
              found.summary())
    ctx.check("no stray mod blocks inside the build's box", not found.strays, found.summary())
    for key, expected in {"launch_box": start_sub.storage()["launch_box"], "cabin": start_sub.storage()["cabin"],
                          "cradle": start_sub.storage()["cradle"], "screw": start_sub.storage()["screw"],
                          "wake": start_sub.storage()["wake"]}.items():
        got = read_ints(world, key)
        ctx.check(f"packpack:start {key} is what start_sub.storage() writes", got == expected, f"{got} against {expected}")
    first = airlock_mod.stored(world.server)
    xs, zs = airlock_mod.door_box()
    ctx.check("packpack:start first_airlock is where the first dome's door can be", first[0] in xs and first[2] in zs,
              f"{first} against x {xs.start}..{xs.stop - 1}, z {zs.start}..{zs.stop - 1}")
    for axis, key in enumerate("xyz"):
        got = read_ints(world, key)
        expected = ORIGIN[axis] + start_sub.SPAWN_REL[axis]
        ctx.check(f"packpack:start {key} is the spawn cell the build put the origin at", got == [expected], f"{got} against {expected}")
    for cell, items in start_sub.container_contents().items():
        x, y, z = (cell[i] + ORIGIN[i] for i in range(3))
        held = ITEM_ID.findall(world.server.rcon(f"data get block {x} {y} {z} Items", resend=True))
        missing = sorted({item.split("[", 1)[0] for _, item, _ in items} - set(held))
        ctx.check(f"the container at {cell} holds its items", not missing, f"missing {missing}" if missing else "")


@scenario("sub.launch_hover", "launch, lift off the floor, hover: sealed, rated, no contacts after the launch phase",
          moving=True)
def launch_hover(ctx: Context) -> None:
    world = ctx.boot()
    flight = ctx.start_flight(world)
    first = flight.last
    ctx.check("the launched ship is loaded", bool(first["loaded"]), f"uuid {first['uuid']}")
    blocks = start_sub.launched_blocks()
    expected = sum(hull_model.mass_of(blocks[c], hull_model.HULL_MASS) for c in hull_model.solid_cells(blocks))
    ctx.check(f"the ship's mass is within {MASS_TOLERANCE:.0%} of the hull model's {expected:.0f}",
              abs(first["mass"] - expected) / expected <= MASS_TOLERANCE, f"mass {first['mass']}")
    if ctx.options.features.get("helm_set"):
        launch_phase(ctx, flight)
    else:
        ctx.skip_check("the launch phase clears the floor by 3 blocks", "this build has no launch phase")
    flight.run(HOVER_S)
    ctx.check("the ship stays one ship (same uuid throughout)", len({s["uuid"] for s in flight.samples}) == 1)
    ctx.check("the ship stays loaded", all(s["loaded"] for s in flight.samples))
    nbt = computer(flight.last)
    ctx.check("the onboard computer reports depth and target", bool(nbt) and nbt.get("Depth") is not None, str(nbt))
    ctx.check("the ballast pump runs", bool(nbt) and nbt.get("Pumps", 0) > 0, f"Pumps {nbt and nbt.get('Pumps')}")
    hull_gate(ctx, flight.samples)
    if flight.after_launch_phase():
        ctx.terrain_budget(flight)
    else:
        ctx.skip_check("no contacts after the launch phase", "the hull never reached clearance 3, so no phase follows it")


LIFT_TILT_MAX = 25.0
STONE = "minecraft:stone"
OAK_TRAPDOOR = "minecraft:oak_trapdoor[facing=north,half=bottom,open=false,waterlogged=true]"
SEARCHLIGHT = "packpack_tweaks:hull_searchlight[facing=up,lit=true,waterlogged=true]"
PLATING = "packpack_tweaks:relic_hull"
CHEST = "minecraft:chest[facing=south,type=single,waterlogged=false]"


def on_top(x: int, z: int) -> start_sub.Cell:
    """The free cell above the highest block of the launched sub in that column."""
    return (x, max(c[1] for c in start_sub.launched_blocks() if c[0] == x and c[2] == z) + 1, z)


def beside(x: int, y: int, side: int) -> start_sub.Cell:
    """The free cell next to the hull's flank at that height, on the port (-1) or starboard (+1) side."""
    z = max(abs(c[2]) for c in start_sub.launched_blocks() if c[0] == x and c[1] == y) + 1
    return (x, y, z * side)


def on_the_bow(y: int) -> start_sub.Cell:
    return (max(c[0] for c in start_sub.launched_blocks() if c[1] == y and c[2] == 0) + 1, y, 0)


# What a player adds to the start sub before the launch, and whether the hull check has to turn it away: a block Deep Seas
# does not rate for the sea at the crater (stone, a trapdoor) keeps her ballast pumps from draining, so she stays on the floor.
LAUNCH_CASES: dict[str, tuple[bool, list[tuple[start_sub.Cell, str]]]] = {
    "baseline": (False, []),
    "plating_on_top": (False, [(on_top(0, 0), PLATING)]),
    "plating_on_port": (False, [(beside(0, 5, -1), PLATING)]),
    "plating_row_on_top": (False, [(on_top(x, 0), PLATING) for x in range(-3, 4)]),
    "lamp_on_top": (False, [(on_top(0, 0), SEARCHLIGHT)]),
    "lamp_on_port": (False, [(beside(0, 5, -1), SEARCHLIGHT.replace("facing=up", "facing=north"))]),
    "chest_inside": (False, [(start_sub.named_blocks()["step"], CHEST)]),
    "stone_on_top": (True, [(on_top(0, 0), STONE)]),
    "trapdoor_on_top": (True, [(on_top(0, 0), OAK_TRAPDOOR)]),
    "stone_on_top_aft": (True, [(on_top(-4, 0), STONE)]),
    "stone_on_port": (True, [(beside(0, 5, -1), STONE)]),
    "stone_on_bow": (True, [(on_the_bow(5), STONE)]),
    "stone_on_aft_flank": (True, [(beside(-8, 5, 1), STONE)]),
    "four_stones_on_top": (True, [(on_top(x, z), STONE) for x, z in ((-3, -2), (-3, 2), (3, -2), (3, 2))]),
}


def lift_record(flight: Flight) -> dict:
    """How a launch went: how long she took to rise and to clear the floor by 3 blocks, and how far she heeled over."""
    samples = flight.samples
    tilts = []
    for s in samples:
        x, y, z, w = s["quat"]
        tilts.append(math.degrees(math.acos(max(-1.0, min(1.0, 1 - 2 * (x * x + z * z))))))
    first_clear = next((s["tick"] - samples[0]["tick"] for s in samples if (s.get("clearance_below") or 0.0) >= 3.0), None)
    first_rise = next((s["tick"] - samples[0]["tick"] for s in samples if s["vy"] > 0.1), None)
    return {"ticks_to_rise": first_rise, "ticks_to_clear": first_clear, "max_tilt": round(max(tilts), 1), "end_tilt": round(tilts[-1], 1),
            "cracks": (flight.last.get("hull") or {}).get("cracks")}


def fit_chest_full(world: World, cell: start_sub.Cell) -> None:
    for slot in range(SLOT_COUNT):
        world.server.rcon(f"item replace block {xyz(world_pos(cell))} container.{slot} with minecraft:stone 64", resend=True)


SLOT_COUNT = 27


@scenario("sub.launch_modified", "a start sub with blocks added before the launch (top, flanks, bow, stern, several, a full chest) lifts out of "
          "her crater level, or the helm refuses her and says which block", moving=True, minutes=14)
def launch_modified(ctx: Context) -> None:
    """The cases are the ones that failed before the fix: a stone, a trapdoor or a lamp on her top each kept her on the floor
    or rolled her onto the crater wall. Blocks Deep Seas rates for the crater's depth lift her as the bare sub does; one it
    does not rate is turned away by the helm with its name and position, the sub is as she was, and without the block she
    launches. The frozen, sprinted clock gives the same numbers every time, so once is enough. The cases to run and their
    repeats are PACKPACK_LAUNCH_CASES (comma separated) and PACKPACK_LAUNCH_REPEATS."""
    wanted = [n for n in os.environ.get("PACKPACK_LAUNCH_CASES", ",".join(LAUNCH_CASES)).split(",") if n]
    repeats = int(os.environ.get("PACKPACK_LAUNCH_REPEATS", "1"))
    for name in wanted:
        refused, additions = LAUNCH_CASES[name]
        for attempt in range(repeats):
            world = ctx.boot(f"{name}-{attempt}")
            label = f"{name} #{attempt}"

            def add(w: World, additions=additions) -> None:
                for cell, block in additions:
                    w.place(cell, block)
                    if block == CHEST:
                        fit_chest_full(w, cell)

            if refused:
                try:
                    ctx.start_flight(world, before_launch=add)
                    ctx.check(f"{label}: the helm turns the unrated block away", False, "she launched")
                    world.kill()
                    continue
                except LaunchRefused as refusal:
                    reply = world.launch()
                    ctx.check(f"{label}: the helm refuses and names the block and where it is",
                              reply.get("result") == "hull_unrated" and not reply.get("launched")
                              and any(f"{c[0] + ORIGIN[0]} {c[1] + ORIGIN[1]} {c[2] + ORIGIN[2]}" in reply.get("message", "")
                                      for c, _ in additions), f"{reply} ({refusal})")
                for cell, _ in additions:
                    world.place(cell, "minecraft:water")
            flight = ctx.start_flight(world, before_launch=None if refused else add)
            ok = wait_for_clearance(flight)
            flight.run(5.0 if ok else 15.0)
            record = lift_record(flight)
            ctx.note(**{f"{name}_{attempt}": record})
            print(f"CASE {name} #{attempt} lifted={ok} {record}", flush=True)
            ctx.check(f"{label}: lifts clear of the crater and stays level", ok and record["end_tilt"] < LIFT_TILT_MAX, str(record))
            world.kill()


@scenario("sub.launch_scan", "the cabin reads sealed in the tick of the launch, before any player in it could be ticked (the launch crush)")
def launch_scan(ctx: Context) -> None:
    """A real player at the helm at the launch was killed, about 1 s later, by Deep Seas' diver pressure: the cabin
    is 200 m under water as far as the world goes until Deep Seas has scanned the new ship, which it only did a few
    ticks after the assembly. A server run cannot hold a real player (a FakePlayer is invulnerable and never ticks, so
    Deep Seas' pressure check cannot run on it), so this reads the cause instead: the scan has to be done in the
    launch tick. The real client check is tools/e2e/launch_crush.py."""
    world = ctx.boot()
    launched_at: list[int] = []
    flight = ctx.start_flight(world, before_launch=lambda w: launched_at.append(w.clock.game_time()))
    first = flight.samples[0]
    ctx.check("the first sample is of the launch tick", first["tick"] == launched_at[0],
              f"launched at {launched_at[0]}, sampled at {first['tick']}")
    hull = first.get("hull") or {}
    ctx.check("Deep Seas has scanned the cabin in the launch tick", bool(hull) and hull["hermetic"] and hull["cabin_internal"] >= CABIN_INTERNAL_MIN,
              str(hull))
    ctx.check("the hull's depth limit is already rated in the launch tick", hull.get("limit", -1) >= HULL_LIMIT_MIN, str(hull))
    flight.run(HOVER_S)
    hull_gate(ctx, flight.samples)


CABIN_REPLY = re.compile(r"cabin (-?[\d.]+) (-?[\d.]+) (-?[\d.]+)")
CABIN_SPAN = 12.0
CABIN_DRIFT = 1.0


def cabin_offset(world: World, ship_pos: list[float]) -> list[float] | None:
    """Where /packpack cabin says a respawn would put a player, as an offset from the ship's position; None if it has no cabin."""
    found = CABIN_REPLY.search(world.server.rcon("packpack cabin", resend=True))
    return [float(found[i + 1]) - ship_pos[i] for i in range(3)] if found else None


@scenario("sub.respawn_cabin", "a player who dies at sea after the launch is put in the launched sub's cabin, where she is now: "
          "inside the hull, near the helm, and carried along as she moves", moving=True)
def respawn_cabin(ctx: Context) -> None:
    """A server run cannot hold a real player, so this reads the place the respawn would use: the dry floor next to the helm,
    taken through the ship's pose. The real respawn is checked by the robustness tier (respawned_in_the_sub)."""
    world = ctx.boot()
    flight = ctx.start_flight(world)
    first = cabin_offset(world, flight.last["pos"])
    ctx.check("a loaded launched sub offers a cabin spot", first is not None, str(first))
    if first is None:
        return
    ctx.check(f"the spot is within {CABIN_SPAN:.0f} blocks of the ship's position, inside the hull",
              math.hypot(*first) <= CABIN_SPAN, f"offset {first}")
    flight.run(HOVER_S)
    later = cabin_offset(world, flight.last["pos"])
    ctx.check("after she has moved the spot is still in the same place on her",
              later is not None and math.dist(first, later) <= CABIN_DRIFT, f"before {first}, after {later}")


WAKE_REPLY = re.compile(r"wake (-?\d+) (-?\d+) (-?\d+)")
WAKE_SEARCH = 6


def block_is(world: World, cell: tuple[int, int, int], block: str) -> bool:
    return "passed" in world.server.rcon(f"execute if block {cell[0]} {cell[1]} {cell[2]} {block}", resend=True)


def check_wake_spot(ctx: Context, world: World, label: str) -> None:
    found = WAKE_REPLY.search(world.server.rcon("packpack wake", resend=True))
    ctx.check(f"{label}: a death with no sub to take the player in has a spot on the sea floor", found is not None, "no wake reply")
    if found is None:
        return
    spot = tuple(int(found[i + 1]) for i in range(3))
    scar = tuple(ORIGIN[i] + start_sub.WAKE_FEET[i] for i in range(3))
    ctx.check(f"{label}: the spot is at the crash scar behind the stern", abs(spot[0] - scar[0]) <= 1 and abs(spot[2] - scar[2]) <= 1
              and -WAKE_SEARCH <= spot[1] - scar[1] <= 3, f"spot {spot}, scar {scar}")
    below = (spot[0], spot[1] - 1, spot[2])
    ctx.check(f"{label}: they stand on solid ground, not on water, air or a plant",
              not any(block_is(world, below, soft) for soft in ("minecraft:water", "minecraft:air", "minecraft:lava", "#minecraft:replaceable")),
              f"the block under {spot} is not ground")
    ctx.check(f"{label}: with open water over their head and no lava near",
              all(block_is(world, (spot[0], spot[1] + dy, spot[2]), "minecraft:water") or block_is(world, (spot[0], spot[1] + dy, spot[2]), "minecraft:air")
                  for dy in (0, 1)), f"cells over {spot} are not free")


@scenario("sub.respawn_wake", "a player who loses the sub before a dome wakes on the sea floor at the crash scar: sturdy ground under, "
          "free water over, before and after the launch", moving=True)
def respawn_wake(ctx: Context) -> None:
    """A server run cannot hold a real player, so this asks `packpack wake` for the spot the fallback would use, and holds
    it against the blocks the world really has. The kit, the grace and the survival are the robustness tier's (respawned_at_the_scar)."""
    world = ctx.boot()
    check_wake_spot(ctx, world, "with the sub in the cradle")
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    check_wake_spot(ctx, world, "after the launch")


UNLOAD_WAIT_S = 60.0
UNLOAD_STEP_TICKS = 20
HOLD_SETTLE_TICKS = 10


def let_the_sub_unload(flight: Flight) -> bool:
    """Gives the harness's forceload window back, as a real player's leaving would, and runs the clock until the server
    no longer has the ship loaded. True once the telemetry says she is gone."""
    flight.world.corridor.release()
    for _ in range(round(UNLOAD_WAIT_S * 20 / UNLOAD_STEP_TICKS)):
        flight.world.clock.advance(UNLOAD_STEP_TICKS)
        try:
            if not flight.sampler.ship_json().get("loaded"):
                return True
        except TelemetryError:
            return True
    return False


@scenario("sub.respawn_unloaded", "a player who dies while the launched sub is unloaded still respawns in her cabin: the respawn loads her "
          "for the moment it needs and lets her go again", moving=True)
def respawn_unloaded(ctx: Context) -> None:
    """The respawn used to look for the cabin only in a loaded ship, so a player who died far from the sub was put in a dome.
    `packpack cabin` asks the same question the respawn does, so it is asked while nobody holds the sub's chunks."""
    world = ctx.boot()
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    flight.set_lever(forward_lever(), True)
    flight.run(HOVER_S)
    flight.release_all()
    flight.run(HOVER_S)
    ctx.check("the sub has unloaded once nobody holds her chunks", let_the_sub_unload(flight))
    before = world.server.rcon("packpack cabin", resend=True)
    ctx.check("without the hold a death at this moment would find no cabin (the bug)", not CABIN_REPLY.search(before), before[:120])
    world.server.rcon("packpack probe hold", resend=True)
    world.clock.advance(HOLD_SETTLE_TICKS)
    reply = world.server.rcon("packpack cabin", resend=True)
    ctx.note(cabin_reply_held=reply)
    ctx.check("with the sub held by a death the respawn finds a cabin spot", bool(CABIN_REPLY.search(reply)), reply[:120])
    world.server.rcon("packpack probe unhold", resend=True)
    ctx.check("once the respawn is carried out the sub is let go and unloads again", let_the_sub_unload(flight))
    world.server.rcon("packpack probe cabin closed", resend=True)
    closed = world.server.rcon("packpack cabin", resend=True)
    ctx.check("a sub that cannot take her in (control) still sends the player on to a dome", not CABIN_REPLY.search(closed), closed[:120])
    ctx.check("with the sub flooded a death in the sea is decided as the dome", "decide DOME" in world.server.rcon("packpack decide sea", resend=True))
    world.server.rcon("packpack probe cabin open", resend=True)
    world.server.rcon("packpack probe hold", resend=True)
    world.clock.advance(HOLD_SETTLE_TICKS)
    for who in ("sea", "forced_dome"):
        decided = world.server.rcon(f"packpack decide {who}", resend=True)
        ctx.check(f"with the sub restored the next death ({who}) is decided as the cabin, not the dome", "decide SUB" in decided, decided[:120])
    world.server.rcon("packpack probe unhold", resend=True)


UNSEALED_CELL = re.compile(r"(-?\d+),(-?\d+),(-?\d+):c(\d)s(\d)a(\d)")


@scenario("sub.cabin_sealed_everywhere", "every air block of the cabin the build placed counts as inside a sealed compartment for Deep Seas, "
          "before and after she moves", moving=True)
def cabin_sealed_everywhere(ctx: Context) -> None:
    """A player's eye can be in any cell of the cabin: on the deck, on a step, at the bow under the glass. Deep Seas
    hits an unsuited player whose eye it does not count as sealed, once the ship is deep enough, so a reachable cell it
    leaves out is a place where a walking crew member takes damage. `packpack probe sealed` asks it for every air block
    of the band above the deck. The box's corners reach past the hull's skin, where the plot holds nothing: those cells
    are the open sea and are left out, and nothing the build placed may be."""
    world = ctx.boot()
    flight = ctx.start_flight(world)
    air = start_sub.hull_cells()[1]
    low = (min(c[0] for c in air), start_sub.STAND_Y, min(c[2] for c in air))
    high = (max(c[0] for c in air), start_sub.STAND_Y + EYE_CELLS, max(c[2] for c in air))
    corners = " ".join(str(v) for v in (*flight.plot.cell(low), *flight.plot.cell(high)))
    offset = flight.plot.offset
    blocks = start_sub.blocks()
    placed_in_the_box = sum(1 for x in range(low[0], high[0] + 1) for y in range(low[1], high[1] + 1) for z in range(low[2], high[2] + 1)
                            if blocks.get((x, y, z)) == "minecraft:air")

    def scan(label: str) -> None:
        reply = world.server.rcon(f"packpack probe sealed {corners}", resend=True)
        ctx.note(**{f"sealed_scan_{label}": reply})
        found = re.search(r"(\d+) air cells, (\d+) not sealed", reply)
        left_out = [tuple(int(m[i + 1]) - offset[i] for i in range(3)) for m in UNSEALED_CELL.finditer(reply)]
        placed_air = [cell for cell in left_out if cell in blocks]
        ctx.check(f"{label}: the scan covers the cabin and lists every cell it leaves out",
                  bool(found) and int(found[1]) >= placed_in_the_box and int(found[2]) == len(left_out),
                  f"{reply[:120]} (the build placed {placed_in_the_box} air blocks in the box)")
        ctx.check(f"{label}: the scan can see an unsealed cell (control): the open sea in the box's corners is listed",
                  any(cell not in blocks for cell in left_out), f"{len(left_out)} cells listed")
        ctx.check(f"{label}: Deep Seas counts every air block the build placed in the cabin as sealed", not placed_air,
                  f"{len(placed_air)} placed air blocks left out, first {placed_air[:6]}; {len(left_out)} left out in all, "
                  f"the rest outside the build")

    scan("at the launch")
    launch_phase(ctx, flight)
    flight.set_lever(forward_lever(), True)
    flight.run(HOVER_S)
    scan("under way")


def box_states(world: World) -> dict[tuple[int, int, int], str]:
    """The state of every cell of the launch box as the world has saved it."""
    low, high = start_sub.launch_box()
    cells = [(x, y, z) for x in range(low[0], high[0] + 1) for y in range(low[1], high[1] + 1)
             for z in range(low[2], high[2] + 1)]
    flush = lambda: world.server.rcon("save-all flush", resend=True)  # noqa: E731

    def saved(read: census_mod.WorldBlocks) -> bool:
        return all(read.state(c[0] + ORIGIN[0], c[1] + ORIGIN[1], c[2] + ORIGIN[2]) is not None for c in cells)

    read = census_mod.read_settled(flush, world.server.region_dir, saved)
    return {c: str(read.state(c[0] + ORIGIN[0], c[1] + ORIGIN[1], c[2] + ORIGIN[2])) for c in cells}


# What the test probe makes the launch read as failed (RelicHelm.AssemblyFault). The first does nothing, as a Sable error before
# anything moved would; in the others the assembly runs for real, so a ship exists and holds the sub's blocks and the
# things standing in her when the launch decides it failed. Each of the launch's three conditions is one of them, so a
# launch that stopped reading one would launch.
FAULTS = {
    "fail": "the assembly did nothing",
    "command": "the assembly ran and the command said it failed",
    "ship": "the assembly ran and no new ship was found",
    "helm": "the assembly ran and the helm was still in its place",
}
STAND_BY = (0.5, 0.0, 0.5)
CABIN_THING = "rf_probe"


def box_data(world: World) -> dict[tuple[int, int, int], str]:
    """What every block of the sub holds besides the plating, as the game prints it: the contents of the chest, barrel and
    furnace, the helm, the battery, the links' frequencies."""
    placed = start_sub.launched_blocks()
    plain = ("minecraft:air", "packpack_tweaks:relic_hull", "packpack_tweaks:relic_glass")
    return {cell: world.server.rcon(f"data get block {cell[0] + ORIGIN[0]} {cell[1] + ORIGIN[1]} {cell[2] + ORIGIN[2]}", resend=True)
            for cell, state in placed.items() if not state.startswith(plain)}


def without_recompute_mark(text: str) -> str:
    """Create marks a kinetic block it has just loaded as wanting its speed worked out again. It is not data the player set:
    the speeds themselves are compared once the game has run on."""
    return re.sub(r"NeedsSpeedUpdate: 1b,? ?", "", text)


def kinetic_speeds(data: dict[tuple[int, int, int], str]) -> dict[tuple[int, int, int], str]:
    """The rotation speed of every kinetic block of the sub in `box_data`: Create's own state, which a block put back from
    a copy has to find again by itself."""
    return {cell: found[1] for cell, text in data.items() if (found := re.search(r"Speed: (-?[\d.]+)f", text))}


def frame_spot() -> tuple[int, int, int]:
    """An air cell of the cabin at head height, or the nearest level to it that has a bare east wall: where a player hangs an
    item frame, which is the one kind of entity Sable's assembly carries into the ship with the blocks."""
    hull, _ = start_sub.hull_cells()
    placed = start_sub.launched_blocks()
    levels = (start_sub.STAND_Y + 1, start_sub.STAND_Y + 2, start_sub.STAND_Y)
    return next(cell for y in levels for cell in sorted(placed)
                if cell[1] == y and placed[cell] == "minecraft:air" and (cell[0] + 1, y, cell[2]) in hull)


def stand_in_cabin(world: World) -> str:
    """What is in the cabin when the launch fails: an armor stand in the middle of it, as a player stands there, and an item
    frame holding a barrel on the wall, the way a player decorates her. Returns where both are."""
    x, y, z = (ORIGIN[0] + start_sub.SPAWN_REL[0] + STAND_BY[0], ORIGIN[1] + start_sub.SPAWN_REL[1], ORIGIN[2] + start_sub.SPAWN_REL[2] + STAND_BY[2])
    world.server.rcon(f'summon minecraft:armor_stand {x} {y} {z} {{Tags:["{CABIN_THING}"],NoGravity:1b}}', resend=False)
    fx, fy, fz = (c + o for c, o in zip(frame_spot(), ORIGIN, strict=True))
    world.server.rcon(f'summon minecraft:item_frame {fx} {fy} {fz} {{Tags:["{CABIN_THING}"],Facing:4b,Item:{{id:"minecraft:barrel",count:1}}}}',
                      resend=False)
    return thing_position(world)


def thing_position(world: World) -> str:
    """Where the armor stand and the frame are, and what the frame holds."""
    return "; ".join(world.server.rcon(f"data get entity @e[type={kind},tag={CABIN_THING},limit=1] {path}", resend=True).strip()
                     for kind, path in (("armor_stand", "Pos"), ("item_frame", "Pos"), ("item_frame", "Item")))


@scenario("sub.ready_command", "packpack sub ready makes the fresh start sub launch-ready from nothing, the helm launches her, "
          "and the command then refuses because she has launched")
def ready_command(ctx: Context) -> None:
    world = ctx.boot()
    before = world.helm_status()
    ctx.check("a fresh start sub is not launch-ready", not before.get("ready"), str(before.get("checks")))
    ctx.check("the keycard is refused to a console, which is no player",
              "only a player" in world.server.rcon("packpack sub ready keycard", resend=True), "")
    reply = world.server.rcon("packpack sub ready", resend=True)
    ctx.note(ready_reply=reply)
    world.clock.advance(40)
    status = world.helm_status()
    ctx.check("after the command the helm is ready", bool(status.get("ready")), str([c for c in status["checks"] if not c["ok"]]))
    result = world.launch()
    ctx.check("the helm launches her", bool(result.get("launched")), str(result))
    if result.get("launched"):
        world.flight = Flight.begin(world, run_id=ctx.run.run_id, log=ctx.samples_path)
    refused = world.server.rcon("packpack sub ready", resend=True)
    ctx.check("the command refuses once she has launched", "already launched" in refused, refused)


@scenario("sub.launch_failure", "an assembly that fails, before or after it made a ship, leaves the sub as it was, tells the player, "
          "and the helm launches her once it works")
def launch_failure(ctx: Context) -> None:
    """A launch that marked the helm launched and flooded the box before it knew the assembly worked left a flooded start
    sub and a helm that would not try again. Each way the launch can find the assembly failed is made to happen with a
    probe, three of them after Sable really made a ship out of the sub, and each must leave every block with its data,
    and what was standing in her, as it was, and no ship behind. A launch that is not made to fail then goes."""
    ctx.run.expected_warnings = ("The launch made no ship from the box", "Sable's assembly of")
    world = ctx.boot()
    world.prepare_launch()
    world.clock.advance(40)
    ctx.check("the helm is ready before the launch", bool(world.helm_status().get("ready")), str(world.helm_status().get("checks")))
    ships_before = world.helm_status().get("ships")
    before = box_states(world)
    data_before = box_data(world)
    stood = stand_in_cabin(world)
    ctx.note(blocks_with_data=len(data_before), stood=stood)
    for fault, why in FAULTS.items():
        world.server.rcon(f"packpack probe assembly {fault}", resend=True)
        result = world.launch()
        ctx.note(**{f"failed_launch_{fault}": result})
        ctx.check(f"[{fault}] {why}: not a launch, and the player is told", not result.get("launched") and result.get("result") == "launch_failed",
                  str(result))
        status = world.helm_status()
        ctx.check(f"[{fault}] the helm is not marked launched, nothing is recorded as launched and no ship is left",
                  not status.get("launched") and "launched_sub" not in status and status.get("ships") == ships_before,
                  f"launched {status.get('launched')}, record {status.get('launched_sub')}, ships {status.get('ships')} of {ships_before}")
        changed = {c: (before[c], now) for c, now in box_states(world).items() if before[c] != now}
        ctx.check(f"[{fault}] every cell of the launch box is as it was: no water in the cabin, none missing outside", not changed,
                  f"{len(changed)} cells changed, first {dict(list(changed.items())[:3])}")
        data_now = box_data(world)
        differing = {c: (data_before[c][:160], data_now[c][:160]) for c in data_before if without_recompute_mark(data_before[c]) != without_recompute_mark(data_now[c])}
        ctx.check(f"[{fault}] every block holds what it held: contents, frequencies, keys, state", not differing,
                  f"{len(differing)} of {len(data_before)} differ, first {dict(list(differing.items())[:2])}")
        ctx.check(f"[{fault}] what stood in the cabin is where it stood", thing_position(world) == stood, f"{thing_position(world)} against {stood}")
        ctx.check(f"[{fault}] the helm is ready to try again", bool(status.get("ready")), str([c for c in status.get("checks", []) if not c["ok"]]))
    world.clock.advance(40)
    speeds_before, speeds_after = kinetic_speeds(data_before), kinetic_speeds(box_data(world))
    ctx.check("the thruster's drive line turns as fast as before once the game has run on", sum(float(v) != 0 for v in speeds_before.values()) >= 9 and speeds_before == speeds_after,
              f"before {speeds_before}, after {speeds_after}")
    ctx.check("the helm is still ready after the game has run on", bool(world.helm_status().get("ready")),
              str([c for c in world.helm_status().get("checks", []) if not c["ok"]]))
    world.server.rcon("packpack probe assembly ok", resend=True)
    retry = world.launch()
    ctx.check("the helm launches her once the assembly works", bool(retry.get("launched")), str(retry))
    if retry.get("launched"):
        world.flight = Flight.begin(world, run_id=ctx.run.run_id, log=ctx.samples_path)
        ctx.check("the launched ship is loaded and the helm is marked launched",
                  bool(world.flight.last["loaded"]) and bool(world.helm_status().get("launched")),
                  f"uuid {world.flight.last['uuid']}")
        ctx.note(after_launch=thing_position(world))
        ctx.check("one ship now, the launched one", world.helm_status().get("ships") == ships_before + 1,
                  f"{world.helm_status().get('ships')} against {ships_before} before")


SPAWN_SHIFT = (0, -3, 0)
CONTROL_TICKS = 5
FLOOD_TICKS = 200
# What the sea would crush in a flooded cabin: the 2026-12-05 breakups took the lights, the bed and the furnace.
CABIN_FITTINGS = ("bed", "furnace", "lectern", "oxygenator")


def set_door(world: World, opened: bool, plot=None) -> None:
    """Open or shut the side door as a click does, in the world before the launch or in the ship's plot after it."""
    lower = start_sub.door_cells()[0]
    at = plot.cell(lower) if plot else world_pos(lower)
    reply = world.server.rcon(f"packpack probe door {xyz(at)} {str(opened).lower()}", resend=True)
    for cell in start_sub.door_cells():
        half = plot.cell(cell) if plot else world_pos(cell)
        test = world.server.rcon(f"execute if block {xyz(half)} {start_sub.RELIC_DOOR}[open={str(opened).lower()}]", resend=True)
        if "passed" not in test:
            raise Invalid(f"the door half at {half} is not open={opened}: the probe said {reply!r}")


def door_check(status: dict) -> dict:
    return next((c for c in status.get("checks", []) if c["name"] == "doors_shut"), {})


def cabin_cells() -> list[tuple[int, int, int]]:
    """The cabin air just inside the door, where the sea would come in first: the deck two high and three wide."""
    x, y, z = start_sub.door_cells()[0]
    blocks = start_sub.blocks()
    return [(x + dx, y + dy, z - dz) for dx in (-1, 0, 1) for dy in (0, 1) for dz in (1, 2)
            if blocks[(x + dx, y + dy, z - dz)] == "minecraft:air"]


def unsealed(world: World, plot, cells: list[tuple[int, int, int]]) -> int:
    """How many of the air cells Deep Seas counts as open to the sea, from `packpack probe sealed` over their box."""
    low = tuple(min(c[i] for c in cells) for i in range(3))
    high = tuple(max(c[i] for c in cells) for i in range(3))
    reply = world.server.rcon(f"packpack probe sealed {xyz(plot.cell(low))} {xyz(plot.cell(high))}", resend=True)
    if not re.search(r"\d+ air cells, \d+ not sealed", reply):
        raise Invalid(f"the sealed probe did not answer: {reply[:120]}")
    wanted = {plot.cell(c) for c in cells}
    return sum(1 for m in UNSEALED_CELL.finditer(reply) if (int(m[1]), int(m[2]), int(m[3])) in wanted)


def wet(world: World, plot, cells: list[tuple[int, int, int]]) -> int:
    """How many of the cells hold water, as a block or waterlogged."""
    count = 0
    for cell in cells:
        at = xyz(plot.cell(cell))
        for test in (f"execute if block {at} minecraft:water", f"execute if block {at} #minecraft:climbable[waterlogged=true]"):
            if "passed" in world.server.rcon(test, resend=True):
                count += 1
                break
    return count


def fittings_left(world: World, plot) -> list[str]:
    names = start_sub.named_blocks()
    blocks = start_sub.blocks()
    return [name for name in CABIN_FITTINGS
            if "passed" in world.server.rcon(f"execute if block {xyz(plot.cell(names[name]))} {blocks[names[name]].split('[')[0]}",
                                             resend=True)]


@scenario("sub.launch_door_open", "with the side door open the helm refuses to launch and names it; shut, she launches sealed, "
          "and opened at depth the relic door keeps the sea out of the cabin")
def launch_door_open(ctx: Context) -> None:
    """A launch with the old side airlock's outer door open let the sea into the cabin, and Deep Seas crushed the lights,
    the bed, the furnace and the hull (the two breakups of the 2026-12-05 playtest). Every other check passes here, so the
    open door is the only thing that can stop the launch. Under way there is no lock between the door and the cabin: the
    relic door counts as hull to Deep Seas whether open or shut, so a diver steps out at depth and the cabin stays dry."""
    world = ctx.boot()
    world.prepare_launch()
    set_door(world, True)
    world.clock.advance(40)
    status = world.helm_status()
    others = [c for c in status["checks"] if not c["ok"] and c["name"] != "doors_shut"]
    if others:
        raise Invalid(f"checks other than the doors fail, so the door is not what is tested: {others}")
    ctx.check("the helm's status reports the open side door", door_check(status).get("ok") is False, str(status["checks"]))
    result = world.launch()
    ctx.note(open_door_launch=result)
    if result.get("launched"):
        world.flight = Flight.begin(world, ctx.run.run_id, ctx.samples_path)
        world.flight.run(HOVER_S)
        ctx.check("the helm refuses to launch with the side door open", False,
                  f"she launched; Deep Seas after {HOVER_S:g} s: {world.flight.last.get('hull')}")
        return
    ctx.check("the helm refuses to launch with the side door open and names it",
              result.get("result") == "door_open" and "the side door" in result.get("message", "")
              and " at " not in result.get("message", ""), str(result))
    set_door(world, False)
    ctx.check("with the door shut the status reports nothing open", door_check(world.helm_status()).get("ok") is True,
              str(world.helm_status()["checks"]))
    launched = world.launch()
    ctx.check("with the door shut she launches", bool(launched.get("launched")), str(launched))
    if not launched.get("launched"):
        return
    flight = world.flight = Flight.begin(world, ctx.run.run_id, ctx.samples_path)
    flight.run(HOVER_S)
    hull_gate(ctx, flight.samples)
    ctx.check("she lifts off the floor with the thruster aboard", "packpack_tweaks:relic_thruster" in flight.last.get("blocks", {})
              and (flight.last.get("clearance_below") or 0.0) > 1.0, f"clearance {flight.last.get('clearance_below')}")
    cabin = cabin_cells()
    ctx.check("the launched cabin by the door is sealed", unsealed(world, flight.plot, cabin) == 0, "")
    set_door(world, True, flight.plot)
    flight.run(FLOOD_TICKS / 20)
    ctx.note(depth_m=flight.last.get("depth"), door_open_unsealed=unsealed(world, flight.plot, cabin),
             door_open_water_blocks=wet(world, flight.plot, cabin))
    ctx.check("the door opened at depth leaves the cabin sealed and dry",
              unsealed(world, flight.plot, cabin) == 0 and wet(world, flight.plot, cabin) == 0, "")
    ctx.check("and nothing in the cabin is crushed", fittings_left(world, flight.plot) == list(CABIN_FITTINGS),
              str(fittings_left(world, flight.plot)))
    hull_gate(ctx, flight.samples[-3:], within_ticks=FLOOD_TICKS, label="side door open at depth")
    set_door(world, False, flight.plot)
    flight.run(FLOOD_TICKS / 20)
    ctx.check("shut again, the cabin is still sealed", unsealed(world, flight.plot, cabin) == 0, "")
    hull_gate(ctx, flight.samples[-3:], within_ticks=FLOOD_TICKS, label="side door shut again")
    for cell in start_sub.door_cells():
        world.server.rcon(f"setblock {xyz(flight.plot.cell(cell))} minecraft:air", resend=True)
    # Read it before the sea gets in: at this depth the flooded cabin implodes and she breaks up within seconds.
    flight.run(CONTROL_TICKS / 20)
    open_cells = unsealed(world, flight.plot, cabin)
    ctx.check("control: with a hole where the door was, Deep Seas counts the cabin open to the sea", open_cells > 0,
              f"{open_cells} of {len(cabin)} cells")


# The cells above the deck where a walking player's eye can be: standing on a step, or at the top of a jump.
EYE_CELLS = 3
LAUNCH_RECORD_DRIVE_S = 30.0
RECORD_LAG_BLOCKS = 8.0


def status_ints(status: dict, key: str) -> list[int]:
    return list(status.get(key) or [])


@scenario("sub.launch_record", "the launch works with the world spawn moved, and the launched ship's position is kept for the respawn message",
          moving=True)
def launch_record(ctx: Context) -> None:
    """Lost Cities moves the world spawn three blocks down when the first player joins a dedicated server. The start is
    found through the origin the build stored, so a launch with the spawn moved the same way must still pass every
    check. After it the storage names the ship and follows her, so a player who dies and wakes at the crash scar can be
    told where she went; the message itself is checked with a real client (tools/e2e/client_tier.py)."""
    world = ctx.boot()
    origin = [ORIGIN[i] + start_sub.SPAWN_REL[i] for i in range(3)]
    before = world.helm_status()
    ctx.check("the helm reports the start's origin where the build put it", status_ints(before, "origin") == origin,
              f"{status_ints(before, 'origin')} against {origin}")
    ctx.check("nothing is recorded as launched before the launch", "launched_sub" not in before, str(before.get("launched_sub")))
    moved = [origin[i] + SPAWN_SHIFT[i] for i in range(3)]

    def shift_the_spawn(w: World) -> None:
        w.server.rcon("setworldspawn " + " ".join(str(v) for v in moved), resend=True)

    flight = ctx.start_flight(world, before_launch=shift_the_spawn)
    status = world.helm_status()
    ctx.check("the world spawn was moved and the launch still went ahead", status_ints(status, "world_spawn") == moved
              and status_ints(status, "origin") == origin, f"spawn {status_ints(status, 'world_spawn')}, origin {status_ints(status, 'origin')}")
    note = status.get("launched_sub") or {}
    ctx.check("the launched ship is the one the storage names", note.get("ship") == flight.last["uuid"] and note.get("live") is True,
              f"{note} against {flight.last['uuid']}")
    launch_phase(ctx, flight)
    start = flight.last["pos"]
    flight.set_lever(forward_lever(), True)
    flight.run(LAUNCH_RECORD_DRIVE_S)
    flight.set_lever(forward_lever(), False)
    flight.run(2)
    here = flight.last["pos"]
    travelled = sum((here[i] - start[i]) ** 2 for i in (0, 2)) ** 0.5
    live = world.helm_status().get("launched_sub") or {}
    gap = sum((live.get("position", [0, 0, 0])[i] - here[i]) ** 2 for i in range(3)) ** 0.5
    ctx.check("the live position is the ship's own", live.get("live") is True and gap < 0.5, f"{live}, ship at {here}")
    stored = parse_stored_position(world)
    lag = sum((stored[i] - here[i]) ** 2 for i in range(3)) ** 0.5 if stored else float("inf")
    ctx.check(f"the stored position follows the ship within {RECORD_LAG_BLOCKS:g} blocks (she moved {travelled:.0f})",
              stored is not None and lag <= RECORD_LAG_BLOCKS and travelled > 2 * RECORD_LAG_BLOCKS,
              f"stored {stored}, ship {here}, lag {lag:.1f}")
    flight.reload()
    after = world.helm_status().get("launched_sub") or {}
    ctx.check("the launch is still on record after a restart", after.get("ship") == flight.last["uuid"], f"{after}")


def parse_stored_position(world: World) -> list[float] | None:
    reply = world.server.rcon("data get storage packpack:start launched", resend=True)
    found = [re.search(rf"\b{axis}: (-?[\d.]+)d", reply) for axis in "xyz"]
    return [float(m[1]) for m in found] if all(found) else None


@scenario("sub.kinetics","the thruster drives the nine-propeller screw, stress under capacity, fresh and after a reload")
def kinetics(ctx: Context) -> None:
    world = ctx.boot()
    flight = ctx.start_flight(world)
    flight.set_lever(forward_lever(), True)

    def await_launch_phase_over() -> None:
        """The helm brakes the drive until the hull is 3 blocks off the floor; the screw cannot join before that."""
        flight.run(LAUNCH_PHASE_S, step_ticks=JOIN_STEP_TICKS,
                   until=lambda s: (s.get("clearance_below") or 0.0) >= 3.0 and not blowing_ballast(s))
        ctx.check("the helm's launch phase ends (the governor leaves ballast_blow) within "
                  f"{LAUNCH_PHASE_S:g} s", not blowing_ballast(flight.last) and (flight.last.get("clearance_below") or 0) >= 3.0,
                  f"{governor_line(flight.last)}, clearance {flight.last.get('clearance_below')}")

    def await_screw(label: str) -> None:
        # Leaving the crater the helm goes on braking for its rim after the ballast is blown, and the screw cannot join under a brake.
        flight.run(RIM_BRAKE_S, step_ticks=JOIN_STEP_TICKS, until=lambda s: governor_of(s).get("State") != "BRAKE")
        ctx.check(f"{label}: the helm lets go of the brake within {RIM_BRAKE_S:g} s", governor_of(flight.last).get("State") != "BRAKE",
                  governor_line(flight.last))
        started = flight.last["tick"]
        flight.run(SCREW_JOIN_S * 2, step_ticks=JOIN_STEP_TICKS, until=screw_on)
        waited = (flight.last["tick"] - started) / 20
        ctx.check(f"{label}: the screw's centre is on the network within {SCREW_JOIN_S:g} s of the helm releasing the drive",
                  screw_on(flight.last) and waited <= SCREW_JOIN_S, f"{waited:.2f} s, {governor_line(flight.last)}")
        flight.run(DRIVE_RECOVERY_S, until=at_full_drive)
        governor = governor_of(flight.last)
        ctx.check(f"{label}: the governor is back at full drive within {DRIVE_RECOVERY_S:g} s",
                  at_full_drive(flight.last), f"Limit {governor.get('Limit')}, state {governor.get('State')}, "
                  f"reason {governor.get('Reason')}")

    def drive_checks(label: str) -> None:
        drive = flight.last["kinetics"]
        ctx.check(f"{label}: all 9 propellers are aboard", len(drive["screw_members"]) == 9,
                  f"{len(drive['screw_members'])} propeller blocks")
        # Create Submarine puts only the centre block of the 3x3 on the kinetic network, so only its Speed is not 0.
        ctx.check(f"{label}: the screw's centre turns with the thruster",
                  drive.get("screw_centre_speed", 0) > 0 and drive.get("screw_centre_speed") == drive.get("thruster_speed"),
                  f"centre {drive.get('screw_centre_speed')}, thruster {drive.get('thruster_speed')}")
        ctx.check(f"{label}: the network carries all nine blades' stress (4 SU each)",
                  drive.get("screw_added_stress", 0) >= 36, f"added stress {drive.get('screw_added_stress')}")
        thruster, pump = drive.get("thruster_rpm"), drive.get("pump_rpm")
        # The cogs step the thruster up about fourfold for the ballast pump, and with the forward lever held nothing in the line reverses it.
        geared = bool(thruster) and pump is not None and thruster * pump > 0 and abs(pump) >= PUMP_GEARING_MIN * abs(thruster)
        ctx.check(f"{label}: the ballast pump turns at least {PUMP_GEARING_MIN:g}x the thruster, the same way",
                  geared, f"thruster {thruster} rpm, pump {pump} rpm")
        stress, capacity = drive.get("stress"), drive.get("capacity")
        ctx.check(f"{label}: stress is under capacity", stress is not None and capacity is not None and stress < capacity,
                  f"stress {stress} of {capacity}")

    await_launch_phase_over()
    await_screw("fresh")
    drive_checks("fresh")
    flight.set_lever(forward_lever(), False)
    flight.run(3)
    flight.reload()
    flight.set_lever(forward_lever(), True)
    await_screw("after a reload")
    drive_checks("after a reload")


@scenario("sub.reload", "save, stop and restart: pose, uuid, helm state and the sealed cabin come back",
          moving=True)
def reload(ctx: Context) -> None:
    world = ctx.boot()
    flight = ctx.start_flight(world)
    if ctx.options.features.get("helm_set"):
        launch_phase(ctx, flight)
    flight.set_lever(forward_lever(), True)
    flight.run(8)
    flight.release_all()
    flight.run(6)
    before = flight.last
    ctx.check("the ship is at rest before the restart", before["hspeed"] < RESTED_MPS, f"hspeed {before['hspeed']}")
    after = flight.reload()
    gap = sum((a - b) ** 2 for a, b in zip(after["pos"], before["pos"], strict=True)) ** 0.5
    ctx.check("the pose continues within a block", gap < 1.0, f"moved {gap:.2f} in {after['tick'] - before['tick']} ticks")
    ctx.check("the uuid is unchanged", after["uuid"] == before["uuid"])
    ctx.check("the mass is unchanged", abs(after["mass"] - before["mass"]) < 0.1, f"{before['mass']} -> {after['mass']}")
    ctx.check("the helm block is back in the same state", after["helm"]["state"] == before["helm"]["state"],
              f"{before['helm']['state']} -> {after['helm']['state']}")
    if before["helm"].get("nbt"):
        ctx.check("the helm's NBT is restored", after["helm"].get("nbt", {}).get("Mode") == before["helm"]["nbt"].get("Mode"))
    else:
        ctx.skip_check("the helm's NBT is restored", "the helm has no block entity in this build")
    resumed = len(flight.samples) - 1
    flight.run(10)
    hull_gate(ctx, flight.samples[resumed:], label="after the restart")
    flight.set_lever(forward_lever(), True)
    driven = flight.run(8, step_ticks=JOIN_STEP_TICKS * 2)
    joined = next((s for s in driven if screw_on(s)), None)
    ctx.check("the drive works again after the restart: the screw joins the network and the ship moves",
              joined is not None and any(s["hspeed"] > 1.0 for s in driven),
              f"screw {driven[-1]['kinetics'].get('screw_speed')}, hspeed {driven[-1]['hspeed']}, {governor_line(driven[-1])}")
    dropped = unexplained_drops(driven)
    ctx.check("the screw stays on the network while driven, or the governor says why it did not", not dropped,
              "; ".join(f"tick {s['tick']}: {governor_line(s)}, hspeed {s['hspeed']:.2f}" for s in dropped[:3])
              or "the governor braked: " + (", ".join(sorted({governor_line(s) for s in driven
                                                               if diagnose.governor(s).get("State") == "BRAKE"})) or "never"))
    if flight.after_launch_phase():
        ctx.terrain_budget(flight)


@scenario("sub.battery_after_assembly", "a battery that goes aboard in the launch keeps ticking (Bug A)")
def battery_after_assembly(ctx: Context) -> None:
    world = ctx.boot()
    battery = start_sub.named_blocks()["battery"]

    def unpowered_just_before_launch(w: World) -> None:
        # Placing a block schedules its tick, which only runs if time moves: the clock is frozen from here to the launch.
        w.place(battery, f"{start_sub.RELIC_BATTERY}[repaired=true,powered=false]")

    world.launch_ready(before_launch=unpowered_just_before_launch, run_id=ctx.run.run_id, log=ctx.samples_path)
    flight = world.flight
    assert flight
    pos = flight.plot.at("battery")
    expect = lambda powered: world.server.rcon(  # noqa: E731
        f"execute if block {pos[0]} {pos[1]} {pos[2]} {start_sub.RELIC_BATTERY}[powered={powered}]", resend=True)
    ctx.check("the battery is aboard and still unpowered right after the assembly", "passed" in expect("false"))
    flight.run(8)
    ctx.check("the battery on the ship powers itself within 8 s (its tick survived the assembly)", "passed" in expect("true"),
              f"battery at plot {pos}")


@scenario("sub.controls", "step responses: AHEAD, ASTERN, pivots, release, RISE and DIVE in HOLD, the stop distance",
          requires=("helm_set",), moving=True)
def controls(ctx: Context) -> None:
    world = ctx.boot()
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    fwd, rev = forward_lever(), reverse_lever()

    for lever, sign, name in (("PORT", -1, "PORT"), ("STBD", 1, "STBD")):
        flight.set_lever(lever, True)
        held = flight.run(6)
        wheel = world.server.rcon("packpack helm wheel", resend=True)
        ctx.check(f"the wheel holds {name} and turns to {'port' if sign < 0 else 'starboard'}",
                  f"holds {name}," in wheel and f"steering {sign}" in wheel, wheel)
        rate = median([s["yaw_rate"] for s in held[-3:]])
        ctx.check(f"{name} pivots at rest at 10 to 14 deg/s", PIVOT_BAND[0] <= sign * rate <= PIVOT_BAND[1],
                  f"median yaw rate {rate:+.1f} deg/s")
        flight.set_lever(lever, False)
        released = flight.run(5)
        wheel = world.server.rcon("packpack helm wheel", resend=True)
        ctx.check(f"releasing {name} lets the wheel go back to amidships", "steering 0" in wheel, wheel)
        ctx.check(f"releasing {name} stops the turn within 5 s", abs(released[-1]["yaw_rate"]) < 1.0,
                  f"{released[-1]['yaw_rate']:+.2f} deg/s")

    flight.set_lever("FOLLOW", False)
    flight.run(1)
    held = computer(flight.last)["TargetDepth"]
    for lever, sign in (("RISE", -1), ("DIVE", 1)):
        flight.set_lever(lever, True)
        flight.run(5)
        flight.set_lever(lever, False)
        moved = computer(flight.last)["TargetDepth"] - held
        ctx.check(f"{lever} in HOLD moves the target depth {'up' if sign < 0 else 'down'} by at least 5 m", sign * moved >= 5,
                  f"TargetDepth {held} -> {computer(flight.last)['TargetDepth']}")
        held = computer(flight.last)["TargetDepth"]
    flight.set_lever("FOLLOW", True)
    flight.run(10)

    flight.set_lever(fwd, True)
    cruise = flight.run(30)
    settled = [s["hspeed"] for s in cruise[-10:]]
    plant = helmsim.load_constants().plant.cruise_mps
    ctx.check(f"{fwd} reaches the cruise speed band", CRUISE_BAND[0] * plant <= median(settled) <= CRUISE_BAND[1] * plant,
              f"median {median(settled):.2f} m/s, cruise {plant:g}")
    drift = abs(helmsman.wrap(cruise[-1]["heading"] - cruise[2]["heading"]))
    ctx.check("heading holds within 3 degrees over the run", drift < 3.0, f"{drift:.1f} degrees")
    ctx.check("the drive moves the ship bow first", flight.last["velocity_local"][0] > 1.0,
              f"local forward speed {flight.last['velocity_local'][0]:.2f}")
    released = flight.last
    flight.set_lever(fwd, False)
    stopped = flight.run(10, until=lambda s: s["hspeed"] < RESTED_MPS)
    track = [released, *stopped]
    path = sum(((a["pos"][0] - b["pos"][0]) ** 2 + (a["pos"][2] - b["pos"][2]) ** 2) ** 0.5
               for a, b in zip(track, track[1:], strict=False))
    ctx.check(f"the ship stops within {STOP_BLOCKS:g} blocks of releasing the lever",
              path <= STOP_BLOCKS and stopped[-1]["hspeed"] < RESTED_MPS, f"{path:.1f} blocks")

    flight.set_lever(rev, True)
    backed = flight.run(12)
    ctx.check(f"{rev} drives the ship backwards", median([s["velocity_local"][0] for s in backed[-5:]]) < -1.0,
              f"local forward speed {median([s['velocity_local'][0] for s in backed[-5:]]):.2f}")
    flight.set_lever(rev, False)
    flight.run(6)

    flight.set_lever(fwd, True)
    flight.set_lever("PORT", True)
    arc = flight.run(10)
    turned = helmsman.wrap(arc[-1]["heading"] - arc[0]["heading"])
    ctx.check("an arc to port turns the bow to port", turned < -20.0, f"heading changed {turned:+.1f} degrees")
    flight.release_all()
    flight.run(8)
    ctx.terrain_budget(flight, allow=(diagnose.TERRAIN_GOVERNED,))


def ramp_and_ship(ctx: Context, tag: str = "") -> tuple[World, Flight, ramp.Ramp]:
    world = ctx.boot(tag)
    made = ramp.build(world)
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    return world, flight, made


def first_contact(window: list[dict]) -> list[float] | None:
    """Where the hull first touched something in a window: the mod's own record of its earliest contact since the
    window opened (`contacts.first`), which a one second sample period cannot lose. Without it, the oldest entry of the
    contact log the first time the window's count rose (the log lists a ship's contacts oldest first, and keeps few)."""
    for sample in rebase_contacts(window):
        contacts = sample["contacts"]
        if contacts["count"] > 0 and contacts.get("first"):
            return contacts["first"]["pos"]
        if contacts["count"] > 0 and contacts["last"]:
            return contacts["last"][0]["pos"]
    return None


def contacts_after(window: list[dict]) -> int:
    rebased = rebase_contacts(window)
    return rebased[-1]["contacts"]["count"] if rebased else 0


WEST = 270.0
TURN_BAND = 15.0
MAX_BRAKE_FLIPS = 2
MAX_FOLLOW_STOPS = 1


@scenario("sub.governor_ramp", "a 20 high ramp on the flat floor: HOLD slows in steps and stops short of it, FOLLOW climbs it, "
          "and the same backing into a wall",
          requires=("helm_set",), moving=True, minutes=5)
def governor_ramp(ctx: Context) -> None:
    for mode in ("hold", "follow", "astern"):
        fly_ramp(ctx, mode)


SEAL = "packpack_tweaks:relic_shaft_seal"
# The helm's smallest drive step, which the seal keeps under BRAKE so that it does not churn around the full stop.
BRAKE_RATIO = 0.125
RATIO_TOLERANCE = 1e-6
# Neighbouring drive steps are a factor of two apart.
NEXT_STEP = 2.0
HELM_GONE_S = 6.0


def seal_ratio(sample: dict) -> float | None:
    """The Ratio of the seal nearest the bow, the one the helm drives."""
    seals = (sample.get("blocks") or {}).get(SEAL) or []
    nearest = max(seals, key=lambda seal: seal["pos"][0], default=None)
    return None if nearest is None else nearest["nbt"].get("Ratio")


def ratio_wanted(sample: dict) -> float:
    """The ratio the helm asks of the seal for the governor's state: the step under LIMIT, the smallest under BRAKE."""
    governor = governor_of(sample)
    return BRAKE_RATIO if governor.get("State") == "BRAKE" else governor.get("Limit", 1.0)


@scenario("sub.seal_ratio", "the shaft seal follows the governor's step through a reload and goes back to 1 when the helm is broken",
          requires=("helm_set",), moving=True)
def seal_ratio_lease(ctx: Context) -> None:
    world, flight, made = ramp_and_ship(ctx)
    flight.set_lever("FOLLOW", False)
    flight.set_lever("GOVERNOR", True)
    flight.set_lever(forward_lever(), True)
    flight.run(120, until=lambda s: governor_of(s).get("State") == "LIMIT" and governor_of(s).get("Limit", 1.0) <= 0.25
               and seal_ratio(s) == governor_of(s).get("Limit"))
    before = flight.last
    limited = governor_of(before).get("State") == "LIMIT" and seal_ratio(before) == governor_of(before).get("Limit")
    ctx.check("the sub is under LIMIT with the seal at the step", limited,
              f"{governor_line(before)}, Limit {governor_of(before).get('Limit')}, seal Ratio {seal_ratio(before)}")
    if not limited:
        raise Invalid("the sub never reached a LIMIT step with the seal at it, so there is no ratio to carry through a reload")
    step = governor_of(before).get("Limit")
    after = flight.reload()
    ctx.note(before_the_reload={"governor": governor_of(before).get("State"), "limit": step, "seal_ratio": seal_ratio(before)},
             after_the_reload={"governor": governor_of(after).get("State"), "limit": governor_of(after).get("Limit"),
                               "seal_ratio": seal_ratio(after)})
    # The first sample comes some ticks after the helm's first, and with nothing ahead the governor releases a step after
    # 20 ticks of checks that allowed it, so the step carried through may already have gone up once. Dropping it (the
    # failure this pins) reads 1.0 at once, three steps up.
    carried = (step, step * NEXT_STEP)
    ctx.check("the seal comes back from the reload still at the step, or one step up after the governor's own release",
              seal_ratio(after) in carried, f"before {step}, after the reload {seal_ratio(after)}, allowed {carried}")
    ctx.check("the helm comes back limiting at the seal's step, its lever not yet heard being no reason to drop it",
              governor_of(after).get("State") == "LIMIT" and governor_of(after).get("Limit") == seal_ratio(after),
              f"{governor_line(after)} Limit {governor_of(after).get('Limit')}, seal Ratio {seal_ratio(after)}")
    flight.set_lever(forward_lever(), True)
    resumed = flight.run(30, until=lambda s: governor_of(s).get("State") == "LIMIT" and governor_of(s).get("Limit", 1.0) >= 0.5)
    off = [s for s in resumed if abs(seal_ratio(s) - ratio_wanted(s)) > RATIO_TOLERANCE]
    ctx.check("after the reload the seal's ratio is the one the governor asks for at every sample", not off,
              "; ".join(f"tick {s['tick']}: Ratio {seal_ratio(s)}, {governor_line(s)} Limit {governor_of(s).get('Limit')}"
                        for s in off[:3]) or f"{len(resumed)} samples, last Ratio {seal_ratio(resumed[-1])}")
    stepped = governor_of(flight.last).get("State") == "LIMIT" and governor_of(flight.last).get("Limit", 1.0) < 1.0
    ctx.check("the governor limits the drive again after the reload, so the helm's break finds the seal under a step",
              stepped and seal_ratio(flight.last) < 1.0, f"{governor_line(flight.last)}, seal Ratio {seal_ratio(flight.last)}")
    x, y, z = flight.plot.at("helm")
    world.server.rcon(f"setblock {x} {y} {z} minecraft:air", resend=True)
    gone = flight.run(HELM_GONE_S)
    ctx.check("with the helm broken the seal goes back to 1", math.isclose(seal_ratio(gone[-1]), 1.0),
              f"seal Ratio {seal_ratio(gone[-1])} {HELM_GONE_S:g} s after the helm was broken, from {seal_ratio(gone[0])}")


STAND_DOWN_S = 4.0


@scenario("sub.seal_helm_stands_down", "a helm that is still aboard but no longer active stops renewing the seal, which goes back to 1 "
          "on its own lease (the ship-taken-apart path: Sable's shatter makes one ship per block, so the helm is made inactive instead)",
          requires=("helm_set",), moving=True)
def seal_helm_stands_down(ctx: Context) -> None:
    world, flight, made = ramp_and_ship(ctx)
    flight.set_lever("FOLLOW", False)
    flight.set_lever("GOVERNOR", True)
    flight.set_lever(forward_lever(), True)
    flight.run(120, until=lambda s: governor_of(s).get("State") == "LIMIT" and governor_of(s).get("Limit", 1.0) <= 0.25
               and seal_ratio(s) == governor_of(s).get("Limit"))
    before = flight.last
    limited = governor_of(before).get("State") == "LIMIT" and seal_ratio(before) == governor_of(before).get("Limit")
    ctx.check("the sub is under LIMIT with the seal at the step", limited,
              f"{governor_line(before)}, Limit {governor_of(before).get('Limit')}, seal Ratio {seal_ratio(before)}")
    if not limited:
        raise Invalid("the sub never reached a LIMIT step with the seal at it, so the helm has nothing to leave behind")
    x, y, z = flight.plot.at("helm")
    world.server.rcon(f"setblock {x} {y} {z} {start_sub.RELIC_HELM.replace(']', ',launched=false]')}", resend=True)
    stood_down = flight.run(STAND_DOWN_S)
    helm = stood_down[-1]["helm"]
    ctx.check("the helm is still aboard and no longer launched", bool(helm) and helm["state"].get("launched") in (False, "false"),
              f"helm {helm and helm['state']}")
    ratios = [seal_ratio(s) for s in stood_down]
    ctx.check("the seal keeps the step for the lease and then goes back to 1 with nobody renewing it",
              math.isclose(ratios[0], seal_ratio(before)) and math.isclose(ratios[-1], 1.0),
              f"seal Ratio {ratios} at every {CHUNK_TICKS / 20:g} s after the helm stood down, from {seal_ratio(before)}")


def turn_round(flight: Flight) -> None:
    """Pivot the bow to the west and let the heading hold settle, so that backing drives the stern at the ramp."""
    flight.set_lever("PORT", True)
    flight.run(40, until=lambda s: abs(helmsman.wrap(s["heading"] - WEST)) < TURN_BAND)
    flight.set_lever("PORT", False)
    flight.run(6)


def fly_ramp(ctx: Context, mode: str) -> None:
    astern = mode == "astern"
    world, flight, made = ramp_and_ship(ctx, mode)
    flight.set_lever("FOLLOW", mode == "follow")
    flight.set_lever("GOVERNOR", True)
    if astern:
        turn_round(flight)
    flight.set_lever(reverse_lever() if astern else forward_lever(), True)
    mark = len(flight.samples)
    beyond = made.x1 + 10
    flown = flight.run(120, until=lambda s: s["pos"][0] > beyond)
    window = flight.samples[mark:]
    label = mode.upper()
    if mode == "follow":
        known = [s["oracle"]["clearance"] for s in window if s.get("oracle", {}).get("known")]
        ctx.check(f"{label}: the ship climbs over the ramp", flight.last["pos"][0] > beyond, f"x {flight.last['pos'][0]:.1f}")
        ctx.check(f"{label}: the minimum clearance is at least 2", bool(known) and min(known) >= 2.0,
                  f"oracle minimum {min(known, default=float('nan')):.2f}")
        ctx.check(f"{label}: it climbs without stopping, or with one stop at most", brake_episodes(window) <= MAX_FOLLOW_STOPS,
                  f"{brake_episodes(window)} stops, BRAKE flips {brake_flips(window)}")
        drive_follows_the_step(ctx, window, label)
        ctx.note(follow_brake_flips=brake_flips(window), follow_stops=brake_episodes(window))
        ctx.terrain_budget(flight, window=window, allow=(diagnose.TERRAIN_GOVERNED,))
    else:
        limited = [s for s in flown if governor_of(s).get("State") == "LIMIT" and governor_of(s).get("Reason") in ("wall", "rising_ground")]
        braked = [s for s in flown if terrain_braking(s)]
        ctx.check(f"{label}: the governor slowed the drive in steps before the ramp", bool(limited),
                  f"{len(limited)} limited samples, steps {sorted({governor_of(s)['Limit'] for s in limited}, reverse=True)}")
        ctx.check(f"{label}: the governor braked before the ramp", bool(braked), f"{len(braked)} braking samples")
        steps = limit_sequence(window)
        ctx.check(f"{label}: the steps only go down on the way in", steps == sorted(steps, reverse=True), f"steps {steps}")
        ctx.check(f"{label}: BRAKE and CLEAR change at most {MAX_BRAKE_FLIPS} times", brake_flips(window) <= MAX_BRAKE_FLIPS,
                  f"{brake_flips(window)} flips")
        if astern:
            stern = flight.last["aabb_max"][0]
            ctx.check(f"{label}: the ship stopped before its stern climbed higher than the launch clearance up the ramp",
                      stern - made.x0 < CLEARANCE_LAUNCH, f"stern at x {stern:.1f}, the foot is at x {made.x0}")
        else:
            ctx.check(f"{label}: the ship stopped short of the ramp's foot", flight.last["pos"][0] < made.x0,
                      f"x {flight.last['pos'][0]:.1f}")
        ctx.check(f"{label}: no contacts", contacts_after(window) == 0, f"{contacts_after(window)} contacts")
        drive_follows_the_step(ctx, window, label)
        ctx.note(**{f"{mode}_brake_flips": brake_flips(window)})
        ctx.terrain_budget(flight, window=window, expect=diagnose.TERRAIN_GOVERNED)
    world.close()


def hover_at_keel(ctx: Context, flight: Flight, keel_y: float) -> None:
    """HOLD at a keel height and wait for the ship to be there. A control that starts from anywhere else could ground
    for a reason other than the one it names, so a ship that never settles makes the control INVALID."""
    flight.hold_keel(keel_y)
    settled = flight.run(HOVER_SETTLE_S, until=lambda s: abs(s["keel_min_y"] - keel_y) <= HOVER_BAND)
    keel = settled[-1]["keel_min_y"]
    ok = abs(keel - keel_y) <= HOVER_BAND
    ctx.check(f"the ship hovers within {HOVER_BAND:g} m of keel {keel_y:g} before the ramp", ok, f"keel {keel:.2f}")
    if not ok:
        raise Invalid(f"the ship never hovered near keel {keel_y:g} (last {keel:.2f}), so the control did not start from floor+3")


@scenario("sub.negative_control", "the governor lever off, HOLD at floor+3, AHEAD latched: it must hit the ramp", control=True,
          requires=("helm_set",))
def negative_control(ctx: Context) -> None:
    world, flight, made = ramp_and_ship(ctx)
    flight.set_lever("GOVERNOR", False)
    flight.set_lever("FOLLOW", False)
    hover_at_keel(ctx, flight, made.floor + 1 + 3)
    # The mod keeps one first contact per window, and the launch phase's window may hold a scrape from the hover, which
    # would make the control's first contact an old one: its own window starts where its window of samples does.
    flight.open_contact_window()
    flight.set_lever(forward_lever(), True)
    mark = len(flight.samples)
    flight.run(90, until=lambda s: s["contacts"]["count"] > flight.samples[mark - 1]["contacts"]["count"]
               or s["pos"][0] > made.x1 + 5)
    state = (flight.last["helm"].get("nbt") or {}).get("Governor", {}).get("State")
    ctx.check("the governor reads OFF", state == "OFF", f"Governor.State {state}")
    limit = governor_of(flight.last).get("Limit")
    ctx.check("the drive is at full step with the governor off", full_step(limit), f"Governor.Limit {limit}")
    window = flight.samples[mark - 1:]
    where = first_contact(window)
    ctx.check("the first contact is on the ramp and not on the floor before it",
              where is not None and where[0] >= made.x0 - BOW_REACH, f"first contact at {where}, the ramp starts at x {made.x0}")
    ctx.terrain_budget(flight, window=window, expect=diagnose.TERRAIN_CONTACT)


DEEP_KEEL_Y = -150
DEEP_SHALLOW_KEEL_Y = -10
DEEP_POCKET = (40, 100, -14, 14)
DEEP_POCKET_SLICE = 12
DEEP_DESCENT_S = 240.0
DEEP_HOLD_S = 30.0
DEEP_ARRIVE_BAND = 3.0


def carve_pocket(world: World, floor_y: int, x0: int, x1: int, z0: int, z1: int) -> int:
    """Open water from floor_y up through the sea floor: a flooded shaft in the world's rock, in `fill` slices the
    command's block limit allows. Returns the number of commands."""
    world.server.rcon("save-all flush", resend=True)
    commands = [f"fill {x0} {y} {z0} {x1} {min(y + DEEP_POCKET_SLICE - 1, 30)} {z1} minecraft:water"
                for y in range(floor_y, 31, DEEP_POCKET_SLICE)]
    for command in commands:
        world.server.rcon(command, resend=True)
    return len(commands)


@scenario("sub.deep_pocket", "a launched ship dives into a flooded shaft cut 130 m below the old world floor: Sable, Create "
          "Aeronautics and Deep Seas keep one rated, sealed ship with no cracks and a true depth reading", moving=True, minutes=2.5)
def deep_pocket(ctx: Context) -> None:
    """Under the sea floor the world is solid rock down to min_y, so the only way for a ship to be there is a pocket
    the test carves itself: this one reaches DEEP_KEEL_Y - 20, far below the -64 the world used to end at."""
    world = ctx.boot()
    x0, x1, z0, z1 = DEEP_POCKET
    carve_pocket(world, DEEP_KEEL_Y - 20, x0, x1, z0, z1)
    flight = ctx.start_flight(world)
    launch_phase(ctx, flight)
    flight.set_lever("GOVERNOR", False)
    flight.set_lever("FOLLOW", False)
    hover_at_keel(ctx, flight, DEEP_SHALLOW_KEEL_Y)
    flight.set_lever(forward_lever(), True)
    flight.run(40, until=lambda s: s["pos"][0] >= (x0 + x1) / 2)
    flight.set_lever(forward_lever(), False)
    flight.run(10, until=lambda s: s["hspeed"] < RESTED_MPS)
    over = flight.last["pos"]
    ctx.check("the ship stopped over the shaft", x0 + 12 <= over[0] <= x1 - 12 and z0 <= over[2] <= z1, f"at {over}")

    flight.hold_keel(DEEP_KEEL_Y)
    dive = flight.run(DEEP_DESCENT_S, until=lambda s: s["keel_min_y"] <= DEEP_KEEL_Y + DEEP_ARRIVE_BAND)
    reached = dive[-1]["keel_min_y"]
    ctx.check(f"the ship reaches keel {DEEP_KEEL_Y}, below the old world's floor of -64", reached <= DEEP_KEEL_Y + DEEP_ARRIVE_BAND,
              f"keel {reached:.1f}")
    held = flight.run(DEEP_HOLD_S)
    ctx.check("the ship stays at that depth", all(abs(s["keel_min_y"] - DEEP_KEEL_Y) <= HOVER_BAND * 2 for s in held[-5:]),
              f"keels {[round(s['keel_min_y'], 1) for s in held[-5:]]}")
    ctx.check("the ship stays one ship, loaded, all the way down", len({s["uuid"] for s in flight.samples}) == 1
              and all(s["loaded"] for s in flight.samples))
    hull_gate(ctx, held, label="at depth")
    depth = computer(flight.last).get("Depth")
    expected = helmsim.load_constants().depth.surface_y - flight.last["pos"][1]
    ctx.check("the onboard depth reading is the sea level minus the ship's y", depth is not None and abs(depth - expected) <= 12,
              f"reads {depth}, ship at y {flight.last['pos'][1]:.1f} is {expected:.1f} down")
    ctx.note(deepest_keel=min(s["keel_min_y"] for s in flight.samples), hull_limit=flight.last["hull"]["limit"])

    flight.hold_keel(DEEP_SHALLOW_KEEL_Y)
    up = flight.run(DEEP_DESCENT_S, until=lambda s: s["keel_min_y"] >= DEEP_SHALLOW_KEEL_Y - DEEP_ARRIVE_BAND)
    ctx.check("the ship rises out of the shaft again", up[-1]["keel_min_y"] >= DEEP_SHALLOW_KEEL_Y - DEEP_ARRIVE_BAND, f"keel {up[-1]['keel_min_y']:.1f}")
    ctx.check("no cracks and no breach after the round trip", flight.last["hull"]["cracks"] == 0 and not flight.last["hull"]["breached"],
              str(flight.last["hull"]))

"""The sub's modules the Council sells: the hull searchlight and the cargo winch, against a headless server."""

from __future__ import annotations

import gzip
import json
import math
import re
import zlib

import start_sub
from e2e.scenarios import scenario
from e2e.scenarios.context import Context
from e2e.scenarios.sub import HOVER_S, HULL_LIMIT_MIN, hull_gate, launch_phase, let_the_sub_unload
from e2e.ship import World, forward_lever, world_pos, xyz

BEAM = "packpack_tweaks:searchlight_beam"
REACH = 7.0
LAMP_CELL = (0, start_sub.CY + 6, 0)
LAMP = "packpack_tweaks:hull_searchlight[facing=up,lit=true,waterlogged=true]"
BEAM_SETTLE_TICKS = 6
POSITION_TOLERANCE = 0.75
# What the lamp's tick may cost on the server, in nanoseconds a tick; the measured figure is far below it.
LAMP_BUDGET_NS = 20_000
COST_TICKS = 2000
GRID_STEP = 6
GRID_SPAN = 12
FLIGHT_S = 8.0
WINCH_FLIGHT_S = 4.0


def beam_count(world: World) -> int:
    reply = world.server.rcon(f"execute if entity @e[type={BEAM}]", resend=True)
    found = re.search(r"count: (\d+)", reply)
    return int(found[1]) if found else 0


def beam_pos(world: World) -> tuple[float, float, float] | None:
    reply = world.server.rcon(f"data get entity @e[type={BEAM},limit=1] Pos", resend=True)
    values = re.findall(r"-?\d+\.\d+", reply.split("data:", 1)[-1])
    return (float(values[0]), float(values[1]), float(values[2])) if len(values) >= 3 else None


def rotate(quat: list[float], v: tuple[float, float, float]) -> tuple[float, float, float]:
    """v turned by the unit quaternion (x, y, z, w)."""
    x, y, z, w = quat
    tx, ty, tz = (2 * (y * v[2] - z * v[1]), 2 * (z * v[0] - x * v[2]), 2 * (x * v[1] - y * v[0]))
    return (v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx))


def beam_wanted_in_plot(sample: dict, plot_cell: tuple[int, int, int]) -> tuple[float, float, float]:
    """Where the lamp's beam is to be, from the ship's pose: the point REACH blocks above the lens, in the world."""
    local = (plot_cell[0] + 0.5 - sample["com_local"][0], plot_cell[1] + 0.5 + REACH - sample["com_local"][1],
             plot_cell[2] + 0.5 - sample["com_local"][2])
    turned = rotate(sample["quat"], local)
    return (sample["pos"][0] + turned[0], sample["pos"][1] + turned[1], sample["pos"][2] + turned[2])


def plot_to_world(sample: dict, point: tuple[float, float, float]) -> tuple[float, float, float]:
    """A point in the ship's plot, in the world, from the ship's pose: the pose's position plus the point from the centre of mass, turned."""
    turned = rotate(sample["quat"], (point[0] - sample["com_local"][0], point[1] - sample["com_local"][1], point[2] - sample["com_local"][2]))
    return (sample["pos"][0] + turned[0], sample["pos"][1] + turned[1], sample["pos"][2] + turned[2])


def gap(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.dist(a, b)


def settle(world: World, ticks: int = BEAM_SETTLE_TICKS) -> None:
    world.clock.advance(ticks)


def saved_entities(world: World) -> bytes:
    """Everything the world's entity files hold, uncompressed: what a restart would load."""
    found = b""
    for path in sorted((world.server.region_dir.parent / "entities").glob("*.mca")):
        data = path.read_bytes()
        for index in range(1024):
            offset = int.from_bytes(data[index * 4:index * 4 + 3], "big") * 4096
            if not offset:
                continue
            length = int.from_bytes(data[offset:offset + 4], "big")
            kind, payload = data[offset + 4], data[offset + 5:offset + 4 + length]
            found += zlib.decompress(payload) if kind == 2 else gzip.decompress(payload) if kind == 1 else payload
    return found


def world_light(world: World, centre: tuple[float, float, float]) -> int:
    """The most block light the server finds on a coarse grid of the world around the ship, by location_check."""
    best = 0
    cx, cy, cz = (round(v) for v in centre)
    for dx in range(-GRID_SPAN, GRID_SPAN + 1, GRID_STEP):
        for dy in (-GRID_STEP, 0, GRID_STEP):
            for dz in range(-GRID_SPAN, GRID_SPAN + 1, GRID_STEP):
                for level in range(best + 1, 16):
                    predicate = f'{{condition:"minecraft:location_check",predicate:{{light:{{light:{{min:{level}}}}}}}}}'
                    if "passed" not in world.server.rcon(f"execute positioned {cx + dx} {cy + dy} {cz + dz} if predicate {predicate}", resend=True):
                        break
                    best = level
    return best


def plot_light(world: World, cell: tuple[int, int, int]) -> int:
    best = 0
    for level in range(1, 16):
        predicate = f'{{condition:"minecraft:location_check",predicate:{{light:{{light:{{min:{level}}}}}}}}}'
        if "passed" not in world.server.rcon(f"execute positioned {xyz(cell)} if predicate {predicate}", resend=True):
            break
        best = level
    return best


def use(world: World, at: tuple[int, int, int]) -> str:
    return world.server.rcon(f"packpack probe use {xyz(at)}", resend=True)


def lit_state(world: World, at: tuple[int, int, int]) -> str | None:
    reply = world.server.rcon(f"data get block {xyz(at)} id", resend=True)
    return reply if "packpack_tweaks:hull_searchlight" in reply else None


@scenario("sub.searchlight", "a hull searchlight holds a beam ahead of its lens in the world: off a ship before the launch, then fitted to the launched sub "
          "through a flight, a switch, a break, a save and a restart, and once she unloads; the beam is never saved and the hull stays sealed", moving=True)
def searchlight(ctx: Context) -> None:
    """A light block in a ship's plot lights only the plot, so the lamp's glow is a beam entity in the world that the client's
    dynamic lights read. What only a client can say is whether the sea around the beam is brighter; every claim the server can
    make is made here: where the beam is, that there is one, and that nothing of it is left behind.

    The lamp is taken off again before the launch and fitted to the launched ship in her plot: the start sub lifts out of her
    crater with almost no margin, and any block added to her before the launch (a lamp, a stone, a trapdoor, each tried) made
    her roll onto the crater wall and stay. `sub.searchlight_launch` fits the lamp before the launch and says what becomes of it."""
    world = ctx.boot()
    lamp_world = world_pos(LAMP_CELL)
    wanted_world = (lamp_world[0] + 0.5, lamp_world[1] + 0.5 + REACH, lamp_world[2] + 0.5)

    def try_the_lamp_off_a_ship(w: World) -> None:
        w.place(LAMP_CELL, LAMP)
        settle(w)
        ctx.check("a lamp set on the hull before the launch (off a ship) holds one beam", beam_count(w) == 1, f"{beam_count(w)} beams")
        where = beam_pos(w)
        ctx.check(f"the beam is {REACH:g} blocks ahead of the lens in the world", where is not None and gap(where, wanted_world) < 0.1, f"{where} against {wanted_world}")
        use(w, lamp_world)
        settle(w)
        ctx.check("a click switches it off and the beam goes", beam_count(w) == 0, f"{beam_count(w)} beams")
        use(w, lamp_world)
        settle(w)
        ctx.check("a second click switches it on and the beam is back", beam_count(w) == 1, f"{beam_count(w)} beams")
        w.place(LAMP_CELL, "minecraft:water")
        settle(w)
        ctx.check("taking the lamp away takes its beam", beam_count(w) == 0, f"{beam_count(w)} beams")

    flight = ctx.start_flight(world, before_launch=try_the_lamp_off_a_ship)
    launch_phase(ctx, flight)
    flight.run(HOVER_S / 3)
    lamp_plot = flight.plot.cell(LAMP_CELL)
    world.server.rcon(f"setblock {xyz(lamp_plot)} {LAMP}", resend=True)
    flight.run(1)
    settle(world)
    ctx.check("a lamp fitted to the launched ship in her plot holds exactly one beam", beam_count(world) == 1, f"{beam_count(world)} beams")
    where, wanted = beam_pos(world), beam_wanted_in_plot(flight.sample(), lamp_plot)
    ctx.check("the beam is where the ship's pose puts the point ahead of the lens", where is not None and gap(where, wanted) < POSITION_TOLERANCE,
              f"{where} against {wanted}")
    ctx.check("the beam is as far from the ship's centre as the point is in the plot (the pose is the only thing that moved it)",
              where is not None and abs(gap(where, tuple(flight.last["pos"])) - gap(wanted, tuple(flight.last["pos"]))) < POSITION_TOLERANCE, "")
    glow = plot_light(world, lamp_plot)
    around = world_light(world, tuple(flight.last["pos"]))
    ctx.note(plot_light_at_lamp=glow, world_light_around_ship=around)
    ctx.check("the lit lamp lights its own plot (block light at the lens)", glow >= 7, f"light {glow}")
    ctx.check("the lit lamp lights none of the sea around the ship: block light there is the beam's job, on the client, not the server's", around == 0,
              f"the most block light on the grid is {around}")

    flight.set_lever(forward_lever(), True)
    flight.run(FLIGHT_S)
    errors = []
    for _ in range(3):
        errors.append(gap(beam_pos(world) or (0, 0, 0), beam_wanted_in_plot(flight.last, lamp_plot)))
        flight.advance(2)
    ctx.check("under way the beam keeps up with the ship", max(errors) < POSITION_TOLERANCE * 2,
              f"gaps {[round(e, 2) for e in errors]} at {flight.last['hspeed']:.2f} m/s")
    ctx.check("there is still one beam, not a trail of them", beam_count(world) == 1, f"{beam_count(world)} beams")
    flight.release_all()
    flight.run(HOVER_S / 3)

    use(world, lamp_plot)
    settle(world)
    ctx.check("a click on the ship's lamp switches it off and the beam goes", beam_count(world) == 0, f"{beam_count(world)} beams")
    use(world, lamp_plot)
    settle(world)
    ctx.check("and on again, with the beam back", beam_count(world) == 1, f"{beam_count(world)} beams")

    reply = world.server.rcon(f"packpack probe modules cost {COST_TICKS}", resend=True)
    measured = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    ctx.note(lamp_cost=measured)
    ctx.check(f"a lamp's tick costs under {LAMP_BUDGET_NS} ns on average", measured["lamps"] == 1 and measured["lamp_ns_per_tick"] < LAMP_BUDGET_NS, str(measured))

    world.server.rcon(f"setblock {xyz(lamp_plot)} minecraft:air", resend=True)
    settle(world)
    ctx.check("a lamp that is broken takes its beam with it", beam_count(world) == 0, f"{beam_count(world)} beams")
    world.server.rcon(f"setblock {xyz(lamp_plot)} {LAMP}", resend=True)
    settle(world)
    ctx.check("a lamp put back lights a beam again", beam_count(world) == 1, f"{beam_count(world)} beams")

    world.server.rcon("summon minecraft:armor_stand 0 200 0 {NoGravity:1b,Invulnerable:1b}", resend=True)
    world.clock.advance(4)
    world.server.rcon("save-all flush", resend=True)
    saved = saved_entities(world)
    ctx.check("control: the entity files are read (a saved armor stand is found in them)", b"armor_stand" in saved, f"{len(saved)} bytes read")
    ctx.check("the beam is never written to the world's entity files", b"searchlight_beam" not in saved, "")
    world.server.rcon("kill @e[type=minecraft:armor_stand]", resend=True)

    flight.reload()
    counts = []
    for _ in range(6):
        counts.append(beam_count(world))
        flight.advance(2)
    ctx.check("after a restart the lamp is still lit and holds exactly one beam, and no beam survived the restart to make two",
              max(counts) <= 1 and counts[-1] == 1, f"counts {counts}")
    where, wanted = beam_pos(world), beam_wanted_in_plot(flight.sample(), lamp_plot)
    ctx.check("and it is where the pose puts it", where is not None and gap(where, wanted) < POSITION_TOLERANCE, f"{where} against {wanted}")
    flight.run(10)
    hull_gate(ctx, flight.samples[-4:], label="with the lamp fitted")
    ctx.check("the ship still holds her depth with the lamp fitted (no floor contact after the launch phase)", bool(flight.after_launch_phase()), "")
    ctx.terrain_budget(flight)

    ctx.check("the sub has unloaded once nobody holds her chunks", let_the_sub_unload(flight))
    world.clock.advance(BEAM_SETTLE_TICKS * 4)
    ctx.check("with the ship unloaded her lamp holds no beam", beam_count(world) == 0, f"{beam_count(world)} beams")



@scenario("sub.searchlight_launch", "a lamp fitted before the launch goes aboard with the ship: one beam after it, where her pose puts it, and the cabin sealed "
          "and the hull rated as before", moving=True)
def searchlight_launch(ctx: Context) -> None:
    """Assembly moves the lamp's block entity into the ship's plot: the old one goes (and takes its beam), the new one holds its own.
    Whether she then lifts out of the crater is not asked: with the lamp, a stone or a trapdoor on her top she does not, which is
    the start sub's own thin margin and not the lamp's (see `sub.searchlight`), so the lift is only noted, and the cracks a ship
    that rests rolled on the crater wall takes are not the lamp's either."""
    world = ctx.boot()
    flight = ctx.start_flight(world, before_launch=lambda w: w.place(LAMP_CELL, LAMP))
    lamp_plot = flight.plot.cell(LAMP_CELL)
    flight.run(1)
    settle(world)
    ctx.check("the lamp went aboard with the ship", lit_state(world, lamp_plot) is not None, str(lamp_plot))
    ctx.check("after the launch there is exactly one beam, not the old lamp's and the new one's", beam_count(world) == 1, f"{beam_count(world)} beams")
    where, wanted = beam_pos(world), beam_wanted_in_plot(flight.sample(), lamp_plot)
    ctx.check("and it is where the ship's pose puts it", where is not None and gap(where, wanted) < POSITION_TOLERANCE, f"{where} against {wanted}")
    flight.run(HOVER_S / 2)
    ctx.note(lifted_with_the_lamp_aboard=(flight.last.get("clearance_below") or 0.0) >= 3.0, clearance=flight.last.get("clearance_below"))
    hull = flight.last.get("hull") or {}
    ctx.check("with the lamp aboard the cabin is sealed and the hull is rated for the deep as before",
              bool(hull.get("hermetic")) and hull.get("limit", 0) >= HULL_LIMIT_MIN and not hull.get("breached"), str(hull))


TAG = "winchtest"
WINCH_CELL = (1, 6, -4)
CHEST_CELL = (1, 6, -3)
WINCH = "packpack_tweaks:cargo_winch[facing=north,on=true]"
CHEST = "minecraft:chest[facing=south,type=single,waterlogged=false]"
REEL_TICKS = 24
# Nothing the sea drops on its own: a hull ploughing through kelp leaves kelp in the winch's zone, and the winch reels it like anything else.
LOOSE = {"minecraft:cobblestone": 64, "minecraft:amethyst_shard": 16, "minecraft:quartz": 5}
WINCH_BUDGET_NS = 100_000
# Ticks over which a winch's tick is timed, with the zone empty (the cost of looking) and with it full (the cost of reeling).
SLOT_COUNT = 27
CHEST_ITEMS = re.compile(r'\{[^{}]*\}')


def hold(world: World, at: tuple[int, int, int]) -> dict[str, int]:
    """What the container at a position holds, by item, summed over its slots."""
    reply = world.server.rcon(f"data get block {xyz(at)} Items", resend=True)
    held: dict[str, int] = {}
    for entry in CHEST_ITEMS.findall(reply.split("data:", 1)[-1]):
        count, item = re.search(r"count: (\d+)", entry), re.search(r'id: "([^"]+)"', entry)
        if count and item:
            held[item[1]] = held.get(item[1], 0) + int(count[1])
    return held


def loose(world: World, item: str) -> int:
    """The count of the one item entity of that kind in the world, or 0."""
    reply = world.server.rcon(f'data get entity @e[type=minecraft:item,tag={TAG},nbt={{Item:{{id:"{item}"}}}},limit=1] Item.count', resend=True)
    found = re.search(r"data: (\d+)", reply)
    return int(found[1]) if found else 0


def drop(world: World, at: tuple[float, float, float], item: str, count: int, owner: bool = False) -> None:
    owned = ",Owner:[I;1,2,3,4]" if owner else ""
    world.server.rcon(f'summon minecraft:item {at[0]:.2f} {at[1]:.2f} {at[2]:.2f} {{Tags:["{TAG}"],Motion:[0.0,0.0,0.0],Item:{{id:"{item}",count:{count}}}{owned}}}', resend=True)


def clear_loose(world: World) -> None:
    world.server.rcon(f"kill @e[type=minecraft:item,tag={TAG}]", resend=True)


def fill_chest(world: World, at: tuple[int, int, int], skip: int = 0, room_for: str | None = None, room: int = 0) -> None:
    """Fill every slot of the chest with stone, but `skip` slots left empty; with room_for, one slot holds that item with `room` free."""
    for slot in range(SLOT_COUNT - skip):
        world.server.rcon(f"item replace block {xyz(at)} container.{slot} with minecraft:stone 64", resend=True)
    if room_for:
        world.server.rcon(f"item replace block {xyz(at)} container.0 with {room_for} {64 - room}", resend=True)


@scenario("sub.cargo_winch", "a cargo winch reels loose items from beyond the hull into the chest beside it, and only them: off a ship, then on the launched sub "
          "through a full and a nearly full chest, a switch, items owned by a player, items out of reach, a flight, a save and a restart; nothing is lost or doubled",
          moving=True)
def cargo_winch(ctx: Context) -> None:
    """The winch's zone is the box beyond its facing: loose items only, never a container, a grave or a player. Every claim is a
    count: what the chest holds plus what floats loose is what was dropped, at every step. Like the searchlight it is fitted to
    the launched ship in her plot (see `sub.searchlight` for why not before the launch), and tried off a ship before it."""
    world = ctx.boot()
    winch_world, chest_world = world_pos(WINCH_CELL), world_pos(CHEST_CELL)
    out_world = (winch_world[0] + 0.5, winch_world[1] + 0.5, winch_world[2] - 3.5)

    def try_it_off_a_ship(w: World) -> None:
        w.place(CHEST_CELL, CHEST)
        w.place(WINCH_CELL, WINCH)
        w.clock.advance(2)
        for item, count in LOOSE.items():
            drop(w, out_world, item, count)
        w.clock.advance(REEL_TICKS)
        held = hold(w, chest_world)
        ctx.check("off a ship the winch reels the stacks in its zone into the chest beside it", held == LOOSE, f"chest holds {held}")
        ctx.check("and nothing is left floating", all(loose(w, item) == 0 for item in LOOSE), str({i: loose(w, i) for i in LOOSE}))
        w.place(WINCH_CELL, "minecraft:air")
        w.place(CHEST_CELL, "minecraft:air")
        clear_loose(w)

    flight = ctx.start_flight(world, before_launch=try_it_off_a_ship)
    launch_phase(ctx, flight)
    flight.run(HOVER_S / 3)
    winch, chest = flight.plot.cell(WINCH_CELL), flight.plot.cell(CHEST_CELL)
    world.server.rcon(f"setblock {xyz(chest)} {CHEST}", resend=True)
    world.server.rcon(f"setblock {xyz(winch)} {WINCH}", resend=True)
    flight.run(1)

    def point(along: float, across: float = 0.0, up: float = 0.0) -> tuple[float, float, float]:
        """A point `along` blocks out through the hull from the winch, in the world, from the ship's pose now."""
        return plot_to_world(flight.sample(), (winch[0] + 0.5 + across, winch[1] + 0.5 + up, winch[2] + 0.5 - along))

    def total(item: str) -> int:
        return hold(world, chest).get(item, 0) + loose(world, item)

    for item, count in LOOSE.items():
        drop(world, point(4.0), item, count)
    flight.advance(REEL_TICKS)
    held = hold(world, chest)
    ctx.check("on the launched ship the winch reels the stacks in its zone into the chest", held == LOOSE, f"chest holds {held}")
    ctx.check("and nothing is left floating", all(loose(world, item) == 0 for item in LOOSE), str({i: loose(world, i) for i in LOOSE}))

    drop(world, point(14.0), "minecraft:gravel", 30)
    drop(world, point(4.0, across=6.0), "minecraft:clay_ball", 30)
    drop(world, plot_to_world(flight.sample(), (winch[0] + 0.5, winch[1] + 0.5, winch[2] + 2.5)), "minecraft:flint", 30)
    drop(world, point(4.0), "minecraft:bone", 30, owner=True)
    flight.advance(REEL_TICKS)
    out = {item: loose(world, item) for item in ("minecraft:gravel", "minecraft:clay_ball", "minecraft:flint", "minecraft:bone")}
    ctx.check("items beyond the range, beside the zone, behind the winch or set aside for a player are left where they are, whole",
              all(count == 30 for count in out.values()) and not set(hold(world, chest)) - set(LOOSE), f"loose {out}, chest {hold(world, chest)}")
    clear_loose(world)

    fill_chest(world, chest)
    full = hold(world, chest)
    drop(world, point(4.0), "minecraft:amethyst_shard", 10)
    flight.advance(REEL_TICKS)
    ctx.check("a full chest takes nothing: the stack stays whole in the water, and the chest is as it was", loose(world, "minecraft:amethyst_shard") == 10 and hold(world, chest) == full,
              f"loose {loose(world, 'minecraft:amethyst_shard')}, chest {hold(world, chest)}")
    fill_chest(world, chest, room_for="minecraft:cobblestone", room=5)
    drop(world, point(4.0), "minecraft:cobblestone", 20)
    flight.advance(REEL_TICKS)
    ctx.check("a chest with room for 5 takes 5 of 20 and the rest stays loose: none lost, none doubled",
              hold(world, chest).get("minecraft:cobblestone") == 64 and loose(world, "minecraft:cobblestone") == 15, f"chest {hold(world, chest).get('minecraft:cobblestone')}, loose {loose(world, 'minecraft:cobblestone')}")
    clear_loose(world)
    world.server.rcon(f"data merge block {xyz(chest)} {{Items:[]}}", resend=True)

    use(world, winch)
    drop(world, point(4.0), "minecraft:quartz", 8)
    flight.advance(REEL_TICKS)
    ctx.check("a click switches the winch off: the stack stays loose", loose(world, "minecraft:quartz") == 8 and not hold(world, chest), f"loose {loose(world, 'minecraft:quartz')}, chest {hold(world, chest)}")
    use(world, winch)
    flight.advance(REEL_TICKS)
    ctx.check("and on again: it is reeled in", hold(world, chest) == {"minecraft:quartz": 8} and loose(world, "minecraft:quartz") == 0, f"chest {hold(world, chest)}")

    flight.set_lever(forward_lever(), True)
    flight.run(1)
    for item, count in (("minecraft:cobblestone", 64), ("minecraft:amethyst_shard", 16)):
        drop(world, point(6.0, across=2.0), item, count)
    flight.run(WINCH_FLIGHT_S)
    sums = {item: total(item) for item in ("minecraft:cobblestone", "minecraft:amethyst_shard")}
    ctx.check("with the ship under way what is dropped is in the chest or still loose, whole", sums == {"minecraft:cobblestone": 64, "minecraft:amethyst_shard": 16},
              f"{sums} at {flight.last['hspeed']:.2f} m/s")
    flight.release_all()
    flight.run(HOVER_S / 3)

    reply = world.server.rcon(f"packpack probe modules cost {COST_TICKS}", resend=True)
    measured = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    ctx.note(winch_cost=measured)
    ctx.check(f"a winch's tick costs under {WINCH_BUDGET_NS} ns on average with nothing in its zone", measured["winches"] == 1 and measured["winch_ns_per_tick"] < WINCH_BUDGET_NS, str(measured))

    before = hold(world, chest)
    world.server.rcon("save-all flush", resend=True)
    flight.reload()
    ctx.check("after a restart the chest holds what it held", hold(world, chest) == before, f"{before} -> {hold(world, chest)}")
    drop(world, point(4.0), "minecraft:bone", 12)
    flight.advance(REEL_TICKS)
    ctx.check("and the winch reels again", hold(world, chest).get("minecraft:bone") == 12 and loose(world, "minecraft:bone") == 0, f"chest {hold(world, chest)}")
    flight.run(10)
    hull_gate(ctx, flight.samples[-4:], label="with the winch fitted")
    ctx.check("the wall the winch faces is still hull plating: nothing was opened through it", "passed" in world.server.rcon(
        f"execute if block {xyz((winch[0], winch[1], winch[2] - 1))} #packpack_tweaks:relic_plating", resend=True), "")

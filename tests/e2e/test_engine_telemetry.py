import json
from pathlib import Path

import numpy as np
import pytest

from e2e import oracle, telemetry
from e2e.plot import PlotMap
from e2e.terrain import Heightfield

CIGAR = json.loads((Path(__file__).parent / "fixtures" / "ship_launched_cigar.json").read_text())


class FakeServer:
    """Answers the commands the sampler sends from a ship telemetry sample."""

    def __init__(self, ship, sable_offset=0.0, sable_mass=None, receivers=(0, 0)):
        self.ship, self.sable_offset, self.sable_mass = ship, sable_offset, sable_mass
        self.receivers = dict(zip(("receiver_ahead", "receiver_astern"), receivers, strict=True))
        self.sent = []
        self.plot = PlotMap.from_sample(ship)

    def rcon(self, command, resend=None):
        self.sent.append(command)
        if command.startswith("packpack ship json"):
            return "ship " + json.dumps(self.ship)
        if command == "sable info @e":
            x, y, z = self.ship["pos"]
            mass = self.ship["mass"] if self.sable_mass is None else self.sable_mass
            return (f"Found 1 sub-levels:\n{self.ship['uuid']}:\n    Position: {x + self.sable_offset} {y} {z}\n"
                    f"    Orientation: 0.0 0.0 0.0 1.0\n    Mass: {mass}\n    Linear Velocity: 0.0 0.0 0.0\n"
                    "    Angular Velocity: 0.0 0.0 0.0\n")
        if command.startswith("data get block"):
            for name, power in self.receivers.items():
                if command == self.plot.data_get(name):
                    return f"has the following block data: {{Receive: {power}, ReceivedChanged: 0b}}"
        raise AssertionError(command)


class FlatFloor:
    def __init__(self, floor_y):
        self.floor_y, self.refreshes, self.field = floor_y, 0, None

    def ensure(self, x, z, bounds=None, held=None):
        self.refreshes += 1
        self.field = Heightfield(np.full((400, 400), self.floor_y, np.int16), int(x) - 200, int(z) - 200)
        return self.field


def sampler(server, **kwargs):
    s = telemetry.Sampler(server, run_id="run-1", boot_id="boot-1", plot=server.plot, **kwargs)
    s.command = {"ahead": True, "astern": False}
    return s


def test_a_sample_is_the_mods_json_with_the_harnesses_blocks_added():
    ship = dict(CIGAR)
    s = sampler(FakeServer(ship))
    taken = s.take()
    assert taken["run_id"] == "run-1" and taken["boot_id"] == "boot-1" and taken["command"]["ahead"] is True
    assert taken["sable"]["mass"] == ship["mass"]
    assert s.samples == [taken] and not s.schema_errors and not s.sable_mismatches


def test_a_sample_that_breaks_the_schema_is_recorded_not_raised():
    broken = dict(CIGAR)
    del broken["hspeed"]
    s = sampler(FakeServer(broken))
    s.take()
    assert any("hspeed" in error for error in s.schema_errors)


def test_sable_disagreeing_about_pose_or_mass_is_recorded():
    s = sampler(FakeServer(dict(CIGAR), sable_offset=0.5))
    s.take()
    assert any("0.500 from the mod's pose" in m for m in s.sable_mismatches)
    s = sampler(FakeServer(dict(CIGAR), sable_mass=900.0))
    s.take()
    assert any("mass" in m for m in s.sable_mismatches)


def test_the_drive_line_is_read_from_the_kinetic_blocks_and_the_receivers():
    s = sampler(FakeServer(dict(CIGAR), receivers=(0, 3)))
    drive = s.take()["kinetics"]
    assert drive["thruster_seated"] is True
    assert drive["gearshift"] == "REVERSE"
    assert len(drive["screw_members"]) == 9
    both = sampler(FakeServer(dict(CIGAR), receivers=(2, 2))).take()["kinetics"]
    neither = sampler(FakeServer(dict(CIGAR), receivers=(0, 0))).take()["kinetics"]
    assert both["gearshift"] == neither["gearshift"] == "NEUTRAL"
    assert sampler(FakeServer(dict(CIGAR), receivers=(1, 0))).take()["kinetics"]["gearshift"] == "FORWARD"


def test_only_the_centre_of_the_screw_is_on_the_network():
    ship = json.loads(json.dumps(CIGAR))
    plot = PlotMap.from_sample(ship)
    centre = plot.at("screw_centre")
    for block in ship["blocks"]["create_submarine:submarine_propeller"]:
        if tuple(block["pos"]) == centre:
            block["nbt"] = {"Speed": -64.0, "Network": {"AddedStress": 36.0, "Capacity": 32768.0, "Stress": 2560.0}}
    drive = sampler(FakeServer(ship)).take()["kinetics"]
    assert drive["screw_centre_speed"] == 64.0 and drive["screw_added_stress"] == 36.0
    assert drive["stress"] == 2560.0 and drive["capacity"] == 32768.0


def test_the_hull_gate_comes_from_the_deep_seas_block_when_the_mod_prints_one():
    ship = dict(CIGAR)
    assert sampler(FakeServer(ship)).take()["hull"] == {"limit": 400, "hermetic": True, "cabin_internal": ship["deep_seas"]["cabin_internal"],
                                                        "cracks": 0, "breached": False}
    ship["deep_seas"] = dict(ship["deep_seas"], cabin_sealed=False, hermetic=True)
    assert sampler(FakeServer(ship)).take()["hull"]["hermetic"] is False
    ship["deep_seas"] = None
    assert "hull" not in sampler(FakeServer(ship)).take()


def test_the_oracle_is_annotated_on_every_sample_and_agrees_with_the_mod():
    ship = dict(CIGAR)
    floor = ship["floor_below"]
    server = FakeServer(ship)
    s = sampler(server, oracle_floor=FlatFloor(floor), shape=oracle.hull_shape())
    first = s.take()
    second = s.take()
    assert first["oracle"]["known"] and second["oracle"]["swept_clearance"] is not None
    assert abs(first["oracle"]["clearance"] - ship["clearance_below"]) < 1.0


def test_samples_are_appended_to_the_log(tmp_path):
    s = sampler(FakeServer(dict(CIGAR)), log=tmp_path / "samples.jsonl")
    s.take()
    s.take()
    lines = (tmp_path / "samples.jsonl").read_text().splitlines()
    assert len(lines) == 2 and json.loads(lines[0])["run_id"] == "run-1"


def test_a_reply_without_json_is_an_error():
    with pytest.raises(telemetry.TelemetryError):
        telemetry.parse_json("no loaded ship matches nearest")


def test_the_oracle_floor_refreshes_only_when_the_ship_nears_its_edge():
    class Server:
        region_dir = Path("/nonexistent")

        def rcon(self, command, resend=None):
            return "Saved the game"

    floor = telemetry.OracleFloor(Server(), radius=100)
    floor.field = Heightfield(np.zeros((200, 200), np.int16), -100, -100)
    assert floor.covers(0, 0) and not floor.covers(90, 0)
    assert floor.ensure(0, 0) is floor.field


class SavingServer:
    """A server whose save of chunk (5, 0) fails the first `failures` times: it only writes a chunk that was changed."""

    region_dir = Path("/nonexistent")

    def __init__(self, failures):
        self.failures, self.sent, self.changed, self.on_disk = failures, [], False, False

    def rcon(self, command, resend=None):
        self.sent.append(command)
        if command.startswith("setblock 88 319 8 minecraft:barrier"):
            self.changed = True
        if command == "save-all flush" and self.changed:
            self.changed = False
            if self.failures:
                self.failures -= 1
            else:
                self.on_disk = True
        return "ok"


def floor_with(server, monkeypatch):
    monkeypatch.setattr(telemetry, "missing_chunks", lambda _dir, held: [] if server.on_disk else sorted(held))
    monkeypatch.setattr(telemetry, "floor_heightfield", lambda *a, **k: Heightfield(np.zeros((1, 1), np.int16), 0, 0))
    monkeypatch.setattr(telemetry, "occupancy", lambda *a, **k: None)
    monkeypatch.setattr(telemetry, "start_sub_mask", lambda: frozenset())
    return telemetry.OracleFloor(server)


def test_the_oracle_floor_saves_a_chunk_the_server_failed_to_write_before_it_reads(monkeypatch):
    # CI suite 20261202-200323, sub.controls: "Failed to save chunk 5,0" left the chunk off disk, and 11 samples with the
    # hull over it had oracle.known false, so the terrain verdict was unresolved.
    server = SavingServer(failures=1)
    floor = floor_with(server, monkeypatch)
    floor.refresh(60, 0, (64, 0, 112, 16), {(5, 0)})
    assert server.on_disk and floor.unsaved == []
    assert server.sent.count("setblock 88 319 8 minecraft:air") == 2


def test_the_oracle_floor_says_which_chunks_stayed_unsaved_instead_of_guessing(monkeypatch):
    server = SavingServer(failures=99)
    floor = floor_with(server, monkeypatch)
    floor.refresh(60, 0, (64, 0, 112, 16), {(5, 0)})
    assert floor.unsaved == [(5, 0)]
    assert server.sent.count("setblock 88 319 8 minecraft:barrier") == telemetry.RESAVE_ATTEMPTS


def test_the_oracle_floor_touches_nothing_when_every_held_chunk_is_on_disk(monkeypatch):
    server = SavingServer(failures=0)
    server.on_disk = True
    floor_with(server, monkeypatch).refresh(60, 0, (64, 0, 112, 16), {(5, 0)})
    assert not [c for c in server.sent if c.startswith("setblock")]


def test_the_pump_and_the_thruster_are_read_signed_so_the_gearing_can_be_checked():
    ship = json.loads(json.dumps(CIGAR))
    ship["blocks"]["create_submarine:pump_controller"][0]["nbt"]["Speed"] = -192.0
    ship["blocks"]["packpack_tweaks:relic_thruster"][0]["nbt"]["Speed"] = -48.0
    drive = sampler(FakeServer(ship)).take()["kinetics"]
    assert drive["pump_rpm"] == -192.0 and drive["thruster_rpm"] == -48.0 and drive["thruster_speed"] == 48.0


def test_the_clock_block_holds_only_what_the_harness_measures():
    class Clock:
        def is_frozen(self):
            return True

    assert sampler(FakeServer(dict(CIGAR)), clock=Clock()).take()["clock"] == {"frozen": True}

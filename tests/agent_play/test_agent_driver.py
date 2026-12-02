from agent_play import driver


class Recorder:
    def __init__(self):
        self.calls = []

    def goto(self, **kw):
        self.calls.append(("goto", kw))
        return {"ok": True, "goto": {"ok": True, "code": "reached", "message": ""}}

    def use_block(self, **kw):
        self.calls.append(("use_block", kw))
        return {"ok": True}

    def harness_read(self, command):
        return "ok"

    def setup(self, name):
        self.calls.append(("setup", name))

    def cell_world(self, cell):
        return (cell[0] + 100, cell[1], cell[2])


def test_the_direct_harness_maps_cells_and_forwards_tools_reads_and_setup():
    session = Recorder()
    harness = driver.DirectHarness(session)
    assert harness.world((1, 2, 3)) == (101, 2, 3)
    assert harness.call("use_block", x=1, y=2, z=3) == {"ok": True}
    assert harness.read("list") == "ok"
    harness.setup("power_cell")
    assert session.calls == [("use_block", {"x": 1, "y": 2, "z": 3}), ("setup", "power_cell")]


def test_a_cabin_step_goes_to_a_block_centre_in_world_coordinates_through_the_harness():
    session = Recorder()
    driver.CabinPlayer(driver.DirectHarness(session)).go_to("lectern")
    name, args = session.calls[0]
    assert name == "goto" and args["x"] % 1 == 0.5 and args["z"] % 1 == 0.5 and args["x"] >= 100

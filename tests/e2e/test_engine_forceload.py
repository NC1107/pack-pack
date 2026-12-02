import pytest

from e2e import forceload


def covered(rects):
    return {(x, z) for x0, z0, x1, z1 in rects for x in range(x0, x1 + 1) for z in range(z0, z1 + 1)}


def test_the_window_runs_along_the_heading_and_keeps_its_width():
    chunks = forceload.window((0.0, 0.0), (1.0, 0.0), behind=32, ahead=96, half_width=15)
    xs = {x for x, _ in chunks}
    zs = {z for _, z in chunks}
    assert min(xs) == -3 and max(xs) == 6
    assert zs == {-1, 0}


def test_the_window_follows_a_diagonal_heading():
    chunks = forceload.window((100.0, 100.0), (1.0, 1.0), behind=0, ahead=100, half_width=8)
    assert (6, 6) in chunks and (10, 10) in chunks
    assert (10, 6) not in chunks


def test_a_zero_heading_defaults_to_the_bow():
    assert forceload.window((0.0, 0.0), (0.0, 0.0), 16, 16, 8) == forceload.window((0.0, 0.0), (1.0, 0.0), 16, 16, 8)


@pytest.mark.parametrize("shape", [
    {(0, 0)},
    {(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (2, 1)},
    {(0, 0), (2, 0), (3, 0), (5, 1), (6, 1), (0, 2)},
    {(x, z) for x in range(-3, 4) for z in range(-2, 3)} - {(0, 0)},
])
def test_rectangles_cover_exactly_the_chunks_asked_for(shape):
    rects = forceload.rectangles(shape)
    assert covered(rects) == shape
    cells = sum((x1 - x0 + 1) * (z1 - z0 + 1) for x0, z0, x1, z1 in rects)
    assert cells == len(shape), "no chunk is covered twice"


def test_a_rectangle_becomes_a_forceload_command_in_blocks():
    assert forceload.command("add", (-1, 2, 0, 3)) == "forceload add -16 32 15 63"


class FakeServer:
    def __init__(self):
        self.sent = []
        self.loaded = set()

    def rcon(self, command, resend=None):
        self.sent.append((command, resend))
        if command.startswith("execute if loaded"):
            x, z = int(command.split()[3]), int(command.split()[5])
            return "Test passed" if (x // 16, z // 16) in self.loaded else "Test failed"
        verb, x0, z0, x1, z1 = command.split()[1:]
        chunks = {(x, z) for x in range(int(x0) // 16, int(x1) // 16 + 1) for z in range(int(z0) // 16, int(z1) // 16 + 1)}
        self.loaded = self.loaded | chunks if verb == "add" else self.loaded - chunks
        return "ok"


def test_the_corridor_moves_with_the_ship_and_gives_back_what_it_took():
    server = FakeServer()
    corridor = forceload.Corridor(server, behind=16, ahead=48, half_width=16)
    corridor.follow((0.0, 0.0, 0.0), (1.0, 0.0))
    first = set(corridor.held)
    assert first == server.loaded and (0, 0) in first
    corridor.follow((200.0, 0.0, 0.0), (1.0, 0.0))
    assert (0, 0) not in corridor.held and (13, 0) in corridor.held
    assert corridor.held == server.loaded, "what the corridor thinks it holds is what the server holds"
    corridor.release()
    assert not corridor.held and not server.loaded


def test_every_forceload_command_may_be_sent_again():
    server = FakeServer()
    forceload.Corridor(server).follow((0.0, 0.0, 0.0), (0.0, 1.0))
    assert server.sent and all(resend is True for _, resend in server.sent)


def test_a_chunk_that_never_loads_is_an_error():
    class Stuck(FakeServer):
        def rcon(self, command, resend=None):
            return "Test failed" if command.startswith("execute") else "ok"

    with pytest.raises(TimeoutError):
        forceload.Corridor(Stuck()).wait_loaded({(0, 0)}, timeout=0.05)


def test_a_frozen_game_is_nudged_until_the_chunks_load():
    class Nudge:
        def __init__(self, server):
            self.server, self.calls = server, 0

        def advance(self, ticks):
            self.calls += 1
            self.server.loaded = {(0, 0)} if self.calls >= 2 else set()

    server = FakeServer()
    clock = Nudge(server)
    forceload.Corridor(server).wait_loaded({(0, 0)}, clock=clock)
    assert clock.calls == 2

import pytest

from e2e.clock import Clock, ClockError
from e2e.rcon import RconError


class FakeServer:
    """A frozen game that sprints the way Minecraft does with Sable: `tick sprint N` moves N + 1 ticks, except the
    first one after a freeze, which moves N, and its completion is only a console line."""

    def __init__(self, sprint_extra=1, stays_frozen=True, drop_sprint_reply=False):
        self.time = 100
        self.frozen = False
        self.fresh = False
        self.log = ""
        self.sprint_extra = sprint_extra
        self.stays_frozen = stays_frozen
        self.drop_sprint_reply = drop_sprint_reply
        self.proc = None
        self.warmed = 0
        self.sent = []

    def mark(self):
        return len(self.log)

    def log_since(self, mark):
        return self.log[mark:]

    def warm_rcon(self):
        self.warmed += 1

    def rcon(self, command, resend=None):
        self.sent.append(command)
        if command == "tick freeze":
            self.frozen, self.fresh = True, True
            return "The game is frozen"
        if command == "tick unfreeze":
            self.frozen = False
            return "The game is running normally"
        if command == "tick query":
            return "The game is frozen\n" if self.frozen else "The game is running normally\n"
        if command == "time query gametime":
            return f"The time is {self.time}"
        if command.startswith("tick sprint "):
            n = int(command.split()[2])
            self.time += n if self.fresh else n + self.sprint_extra
            self.fresh = False
            if not self.stays_frozen:
                self.frozen = False
            self.log += "[Server thread/INFO]: Sprint completed with 5000 ticks per second\n"
            if self.drop_sprint_reply:
                self.drop_sprint_reply = False
                raise RconError("the server closed the RCON connection")
            return "The game is sprinting\n"
        raise AssertionError(command)


def test_advance_moves_exactly_the_requested_ticks_after_priming():
    server = FakeServer()
    clock = Clock(server)
    clock.freeze()
    start = clock.game_time()
    assert clock.advance(20) == start + 1 + 20, "the priming sprint moves one tick, then 20 as asked"
    assert clock.advance(7) == start + 1 + 20 + 7
    assert clock.advance(2) == start + 1 + 20 + 7 + 2
    assert "tick sprint 6" in server.sent and "tick sprint 19" in server.sent, "T ticks sends T - 1"


def test_a_new_freeze_primes_again():
    server = FakeServer()
    clock = Clock(server)
    clock.freeze()
    clock.advance(10)
    clock.unfreeze()
    clock.freeze()
    before = clock.game_time()
    assert clock.advance(10) - before == 11


def test_a_sprint_that_moves_the_wrong_number_of_ticks_is_an_error():
    server = FakeServer(sprint_extra=3)
    clock = Clock(server)
    clock.freeze()
    clock.primed = True
    with pytest.raises(ClockError, match="moved the game time"):
        clock.advance(5)


def test_a_game_left_running_after_a_sprint_is_an_error():
    server = FakeServer(stays_frozen=False)
    clock = Clock(server)
    clock.freeze()
    with pytest.raises(ClockError, match="not frozen"):
        clock.advance(5)


def test_a_dropped_reply_is_settled_by_the_console_and_the_game_time():
    server = FakeServer(drop_sprint_reply=True)
    clock = Clock(server)
    clock.freeze()
    clock.advance(5)
    server.drop_sprint_reply = True
    assert clock.advance(5) > 0
    assert server.warmed >= 1


def test_a_sprint_shorter_than_two_ticks_is_refused():
    with pytest.raises(ValueError):
        Clock(FakeServer()).advance(1)


def test_waiting_for_a_sprint_that_never_completes_times_out():
    server = FakeServer()
    clock = Clock(server)
    with pytest.raises(ClockError, match="Sprint completed"):
        clock.wait_sprint_done(server.mark(), timeout=0.05)


def test_advance_seconds_covers_the_time_in_chunks():
    server = FakeServer()
    clock = Clock(server)
    clock.freeze()
    start = clock.game_time()
    clock.advance_seconds(2.5, chunk_ticks=20)
    assert clock.game_time() - start == 1 + 50

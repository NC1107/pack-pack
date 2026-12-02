import pytest

import wrecks
from e2e import ship


class FakeServer:
    """Answers the storage queries the way the server does: built (1b) or not there yet."""

    def __init__(self, built: set[str]):
        self.built = built
        self.asked: list[str] = []

    def rcon(self, command: str, resend: bool | None = None) -> str:
        self.asked.append(command)
        return "has value 1b" if command in self.built else "Found no elements matching built"


def world_with(server: FakeServer) -> ship.World:
    world = object.__new__(ship.World)
    world.server = server
    return world


def test_the_world_is_not_ready_until_every_wreck_is_built(monkeypatch):
    monkeypatch.setattr(ship.time, "sleep", lambda seconds: None)
    queries = [query for _, query in ship.BUILDS]
    server = FakeServer(set(queries[:-1]))
    with pytest.raises(TimeoutError, match=wrecks.WRECKS[-1].title):
        world_with(server).wait_built(timeout=0.0)


def test_a_world_with_everything_built_is_ready_after_one_question_each():
    server = FakeServer({query for _, query in ship.BUILDS})
    world_with(server).wait_built()
    assert server.asked == [query for _, query in ship.BUILDS]
    assert len(ship.BUILDS) == 1 + len(wrecks.WRECKS)

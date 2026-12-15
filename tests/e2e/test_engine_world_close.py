"""Closing a world whose server a scenario already killed must not talk to it: sub.launch_modified kills 28 servers and then
closes every one, and each release of the forceload window waited out its reconnects, so the run sat for hours after its last check."""

from __future__ import annotations

from types import SimpleNamespace

from e2e.ship import World


class Recorder:
    def __init__(self, proc):
        self.calls: list[str] = []
        self.proc = proc

    def stop(self):
        self.calls.append("stop")


def world_with(proc):
    world = World.__new__(World)
    server = Recorder(proc)
    world.server = server
    world.corridor = SimpleNamespace(release=lambda: server.calls.append("release"))
    return world, server


def test_a_killed_server_is_not_asked_to_release_its_forceloads():
    world, server = world_with(SimpleNamespace(poll=lambda: -9))
    world.close()
    assert server.calls == ["stop"]


def test_a_running_server_releases_its_forceloads_before_it_stops():
    world, server = world_with(SimpleNamespace(poll=lambda: None))
    world.close()
    assert server.calls == ["release", "stop"]

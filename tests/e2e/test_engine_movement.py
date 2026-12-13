import math

import pytest

from e2e import client_tier
from e2e.client_tier import Tier, yaw_pitch


class FakeWalker:
    """A player who moves 0.5 blocks along their yaw for every position read while the forward key is down, and stops
    at a wall at x = `wall` if there is one."""

    def __init__(self, wall: float | None = None):
        self.pos, self.yaw, self.held, self.wall = [0.0, 64.0, 0.0], 0.0, set(), wall
        self.looks: list[tuple[float, float]] = []

    def key_down(self, key: str) -> None:
        self.held.add(key)

    def key_up(self, key: str) -> None:
        self.held.discard(key)

    def position(self) -> tuple[float, float, float]:
        if "w" in self.held:
            self.pos[0] -= 0.5 * math.sin(math.radians(self.yaw))
            self.pos[2] += 0.5 * math.cos(math.radians(self.yaw))
            if self.wall is not None:
                self.pos[0] = max(self.pos[0], self.wall)
        return tuple(self.pos)


@pytest.fixture
def walker(monkeypatch):
    monkeypatch.setattr(client_tier, "WALK_POLL_S", 0.0)
    monkeypatch.setattr(client_tier.time, "sleep", lambda s: None)

    def make(**kwargs) -> tuple[Tier, FakeWalker]:
        fake = FakeWalker(**kwargs)
        tier = object.__new__(Tier)
        tier.game = fake
        tier.player_position = fake.position
        tier.rotation = lambda: (fake.yaw, 0.0)

        def look(yaw, pitch, tolerance=0.7, tries=6):
            fake.looks.append((yaw, pitch))
            fake.yaw = yaw
            return yaw, pitch

        tier.look = look
        return tier, fake
    return make


def test_yaw_pitch_counts_like_minecraft():
    assert yaw_pitch((0, 0, 0), (0, 0, 5)) == (0.0, -0.0)
    assert round(yaw_pitch((0, 0, 0), (-5, 0, 0))[0]) == 90
    assert round(yaw_pitch((0, 0, 0), (0, 5, 5))[1]) == -45


def test_walk_to_turns_towards_the_point_and_lets_go_of_the_key_there(walker):
    tier, fake = walker()
    assert tier.walk_to(-6.0, 6.0)
    assert math.hypot(fake.pos[0] + 6, fake.pos[2] - 6) <= 0.6
    assert round(fake.looks[0][0]) == 45 and not fake.held


def test_walk_to_gives_up_against_a_wall(walker, monkeypatch):
    clock = iter(range(0, 10_000))
    monkeypatch.setattr(client_tier.time, "monotonic", lambda: next(clock) * 0.5)
    tier, fake = walker(wall=-2.0)
    assert not tier.walk_to(-10.0, 0.0, timeout=60.0)
    assert not fake.held and fake.pos[0] == -2.0


def test_face_block_aims_at_the_middle_of_the_block(walker):
    tier, fake = walker()
    tier.face_block((0, 64, 3))
    yaw, pitch = fake.looks[-1]
    assert yaw == pytest.approx(yaw_pitch((0, 64 + client_tier.EYE_HEIGHT, 0), (0.5, 64.5, 3.5))[0])
    assert pitch > 0, "the block's middle is below the eye"

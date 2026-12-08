from e2e import client, fish_census
from e2e.client_tier import PLAYER


class FakeTier:
    """Answers the census's RCON like a server whose scoreboard reads 3, and keeps every command."""

    def __init__(self):
        self.commands: list[str] = []

    def rcon(self, command: str, resend: bool | None = None) -> str:
        self.commands.append(command)
        if command.startswith("scoreboard players get"):
            return f"{command.split()[3]} has 3 [{fish_census.OBJECTIVE}]"
        if "data get entity" in command:
            return "Cod has the following entity data: [1.0d, 70.0d, 2.0d]"
        if command == "tick query":
            return "Average time per tick: 6.5ms"
        return ""

    def player_position(self) -> tuple[float, float, float]:
        return (0.0, 60.0, 0.0)


def test_every_count_in_range_is_measured_from_the_player_not_the_console():
    # RCON runs at the world spawn, so a bare distance selector counted the fish around the spawn on the floor
    # while the player stood 70 or 120 blocks up, and read the open water as empty.
    tier = FakeTier()
    fish_census.sample(tier, ["minecraft:cod"], floor_y=-10.0)
    ranged = [c for c in tier.commands if "distance=" in c]
    assert ranged
    assert all(c.startswith(f"execute at {PLAYER} ") or c.startswith(f"execute as {PLAYER} at @s ") for c in ranged), ranged


def test_a_sample_counts_fish_by_height_around_the_player_and_what_is_loaded():
    row = fish_census.sample(FakeTier(), ["minecraft:cod"], floor_y=-10.0)
    assert row["fish"] == 3
    assert row["bands"] == {"below": 0, "level": 1, "above": 0}
    assert row["height_over_origin"] == {"min": 80, "median": 80, "max": 80}
    assert row["mspt"] == 6.5
    assert row["schooling_loaded"] == 3 and row["entities_loaded"] == 3


def test_the_stations_are_the_floor_and_the_column_over_it():
    got = fish_census.stations((100.0, -12.0, 50.0))
    assert list(got) == ["floor", "plus_35", "plus_70", "plus_120"]
    assert got["floor"] == (116.0, -9.0, 50.0)
    assert [round(at[1] + 12) for label, at in got.items() if label != "floor"] == [35, 70, 120]


def test_bands_split_at_the_level_band():
    band = fish_census.LEVEL_BAND
    assert fish_census.bands([50 - band - 1, 50 - band, 50 + band, 50 + band + 1], 50.0) == {"below": 1, "level": 2, "above": 1}


def test_a_station_needs_its_minimum_on_average():
    rows = [{"fish": fish_census.MIN_FISH_IN_RANGE - 5}, {"fish": fish_census.MIN_FISH_IN_RANGE + 5}]
    assert fish_census.mean_fish(rows) == fish_census.MIN_FISH_IN_RANGE
    assert fish_census.mean_fish([]) == 0.0
    level = [{"bands": {"level": fish_census.MIN_FISH_LEVEL + 2}}, {"bands": {"level": fish_census.MIN_FISH_LEVEL - 2}}]
    assert fish_census.mean_level(level) == fish_census.MIN_FISH_LEVEL


def test_a_worktree_uses_the_main_checkouts_installed_client(tmp_path):
    here, main = tmp_path / "worktree" / ".cache", tmp_path / "main" / ".cache"
    (main / "minecraft" / "versions").mkdir(parents=True)
    assert client.installed_client((here, main)) == main / "minecraft"
    (here / "minecraft" / "versions").mkdir(parents=True)
    assert client.installed_client((here, main)) == here / "minecraft"

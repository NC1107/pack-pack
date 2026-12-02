"""The harness only starts its corridor once the pack's world setup is done, because a wreck that finishes later
removes the forceload of a chunk the corridor shares."""

from e2e import ship


class Replies:
    def __init__(self, built: str, wrecks: str):
        self.replies = {ship.BUILT: built, ship.WRECKS: wrecks}

    def rcon(self, command, resend=None):
        return self.replies[command]


def world(built: str, wrecks: str) -> ship.World:
    w = ship.World.__new__(ship.World)
    w.server = Replies(built, wrecks)
    return w


BUILT = "Storage packpack:start has the following contents: 1b"


def test_setup_waits_for_every_wreck_after_the_start_sub():
    assert not world("Found no element matching the path built", "{}").setup_done()
    assert not world(BUILT, "{queued: 1b, supply_skiff: 1b}").setup_done()
    assert not world(BUILT, "{queued: 1b, supply_skiff: 1b, survey_sub: 1b}").setup_done()
    assert world(BUILT, "Storage packpack:wrecks has the following contents: "
                        "{council_courier: 1b, queued: 1b, supply_skiff: 1b, survey_sub: 1b}").setup_done()

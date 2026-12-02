"""The launch crush check reads the server's log; these are the lines of a real unfixed launch and a real fixed one."""

from e2e import launch_crush

# A launch without the fix, as the server logged it (trimmed): the player is in water at once, the lethal hit lands on the
# next pressure check, and the scan only comes after.
UNFIXED = """\
[18:25:49.700] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE launch tick=1370 lag=0ms x 0 stall=0ms
[18:25:49.760] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=1 ms=55 player=Helmsman health=20.0 tickCount=989 inWater=true sealedEye=false sealedFeet=false wetCell=water lastUpdate=0 scanActive=false
[18:25:49.928] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE damage dt=2 type=create_submarine.crushed amount=3.4028235E38 player=Helmsman health=20.0
[18:25:49.928] [Server thread/INFO] [net.minecraft.server.MinecraftServer/]: Helmsman was flattened by the crushing weight of the abyss
[18:25:49.930] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=2 ms=105 player=Helmsman health=0.0 tickCount=990 inWater=true sealedEye=false sealedFeet=false wetCell=water lastUpdate=0 scanActive=false
[18:25:50.100] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=3 ms=160 player=Helmsman health=0.0 tickCount=991 inWater=true sealedEye=false sealedFeet=false wetCell=water lastUpdate=0 scanActive=true
[18:25:50.119] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=4 ms=179 player=Helmsman health=0.0 tickCount=992 inWater=false sealedEye=true sealedFeet=true wetCell=water lastUpdate=1374 scanActive=false
"""

# The same launch with the scan held up for 1.5 s and the fix on: the early scan gives up after its budget, and the grace
# holds off the hit that would have been lethal.
HELD = """\
[18:35:42.000] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=1 ms=22 player=Helmsman health=20.0 tickCount=1062 inWater=true sealedEye=false sealedFeet=false wetCell=water lastUpdate=0 scanActive=false
[18:35:42.220] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE damage dt=4 type=create_submarine.crushed amount=3.4028235E38 player=Helmsman health=20.0
[18:35:42.220] [Server thread/INFO] [dev.nc1107.packpack.LaunchGuard/]: Held off create_submarine:crushed damage to Helmsman aboard ship 3e980956-1f91-4371-839b-2946617cccae, 3 ticks after it appeared, until Deep Seas has scanned it
[18:35:42.870] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=4 ms=870 player=Helmsman health=20.0 tickCount=1065 inWater=true sealedEye=false sealedFeet=false wetCell=water lastUpdate=0 scanActive=true
[18:35:43.700] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=25 ms=1515 player=Helmsman health=20.0 tickCount=1086 inWater=false sealedEye=true sealedFeet=true wetCell=water lastUpdate=2240 scanActive=false
"""

PRIMED = """\
[18:33:50.100] [Server thread/INFO] [dev.nc1107.packpack.LaunchGuard/]: Deep Seas compartments of ship aa0a925d-9ebf-4688-aecb-63d15d28c25e scanned 0 ticks after it appeared, in 6 ms
[18:33:50.150] [Server thread/INFO] [dev.nc1107.packpack.LaunchProbe/]: PPPROBE dt=1 ms=40 player=Helmsman health=20.0 tickCount=700 inWater=false sealedEye=true sealedFeet=true wetCell=water lastUpdate=2230 scanActive=false
"""


def test_an_unfixed_launch_reads_as_a_death_with_a_lethal_hit_and_a_short_window():
    outcome = launch_crush.summarize(UNFIXED)
    assert outcome.died
    assert (outcome.damage_attempts, outcome.lethal_attempts, outcome.held_off) == (1, 1, 0)
    assert outcome.ticks_in_water == 3
    assert outcome.first_sealed == (4, 179)
    assert outcome.scanned_after is None


def test_a_held_off_launch_reads_as_no_death_with_the_lethal_hit_counted_and_held():
    outcome = launch_crush.summarize(HELD)
    assert not outcome.died
    assert (outcome.damage_attempts, outcome.lethal_attempts, outcome.held_off) == (1, 1, 1)
    assert outcome.ticks_in_water == 2
    assert outcome.first_sealed == (25, 1515)


def test_a_primed_launch_has_no_window_at_all():
    outcome = launch_crush.summarize(PRIMED)
    assert not outcome.died
    assert outcome.damage_attempts == 0
    assert outcome.ticks_in_water == 0
    assert outcome.scanned_after == (0, 6)
    assert outcome.first_sealed == (1, 40)


def test_an_empty_log_is_not_a_death():
    assert launch_crush.summarize("") == launch_crush.Outcome()


def test_the_aim_points_at_the_helm():
    yaw, pitch = launch_crush.look_at((9.5, -7.38, 0.5), launch_crush.HELM_AIM)
    assert abs(abs(yaw) - 180.0) < 0.01, "north, towards -z"
    assert 29.0 < pitch < 29.5, "and down at the helm"

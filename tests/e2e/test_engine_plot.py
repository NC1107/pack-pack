import json
from pathlib import Path

import pytest

import start_sub
from e2e.plot import ORDER_KEYS, PlotError, PlotMap

CIGAR = json.loads((Path(__file__).parent / "fixtures" / "ship_launched_cigar.json").read_text())


def test_the_plot_is_the_build_shifted_by_the_helms_position():
    plot = PlotMap.from_sample(CIGAR)
    helm = start_sub.named_blocks()["helm"]
    assert plot.at("helm") == tuple(CIGAR["helm"]["pos"])
    assert plot.offset == tuple(CIGAR["helm"]["pos"][i] - helm[i] for i in range(3))
    assert plot.at("command_sub") == tuple(CIGAR["blocks"]["create_submarine:command_sub"][0]["pos"])


def test_a_plot_that_is_not_the_build_shifted_is_an_error_and_not_a_wrong_lever():
    moved = json.loads(json.dumps(CIGAR))
    moved["blocks"]["create_submarine:command_sub"][0]["pos"][0] += 1
    with pytest.raises(PlotError, match="not the build shifted"):
        PlotMap.from_sample(moved)


def test_an_unloaded_ship_has_no_plot():
    with pytest.raises(PlotError):
        PlotMap.from_sample({"loaded": False})


def test_a_lever_is_set_in_plot_space_with_its_own_block_state():
    plot = PlotMap.from_sample(CIGAR)
    x, y, z = plot.at("lever_follow")
    assert plot.order_command("FOLLOW", True) == f"setblock {x} {y} {z} minecraft:lever[face=floor,facing=east,powered=true]"
    assert plot.order_command("follow", False).endswith("powered=false]")


def test_a_movement_order_presses_the_typewriters_key():
    plot = PlotMap.from_sample(CIGAR)
    assert plot.order_command("AHEAD", True) == "packpack helm key press W"
    assert plot.order_command("dive", False) == "packpack helm key release LSHIFT"
    assert set(ORDER_KEYS) == set(start_sub.TYPEWRITER_KEYS)


def test_every_lever_has_a_powered_state_to_flip():
    plot = PlotMap.from_sample(CIGAR)
    for name in start_sub.TELEGRAPH:
        assert "powered=true" in plot.lever_block(name, True)
        assert "powered=false" in plot.lever_block(name, False)


def test_data_commands_address_the_blocks_by_name():
    plot = PlotMap.from_sample(CIGAR)
    x, y, z = plot.at("command_sub")
    assert plot.data_get("command_sub") == f"data get block {x} {y} {z}"
    assert plot.data_merge("command_sub", "{TargetDepth:190}") == f"data merge block {x} {y} {z} {{TargetDepth:190}}"

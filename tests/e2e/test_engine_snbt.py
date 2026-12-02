from e2e import snbt


def test_a_number_drops_its_type_suffix():
    assert snbt.number("20.0f") == 20.0
    assert snbt.number(" -3.5d ") == -3.5
    assert snbt.number("1b") == 1.0
    assert snbt.number("minecraft:stone") is None


def test_numbers_read_a_list_or_a_single_value_from_a_data_get_reply():
    reply = "Helmsman has the following entity data: [90.0f, -12.5f]"
    assert snbt.numbers(reply) == [90.0, -12.5]
    assert snbt.numbers("Helmsman has the following entity data: [0.5d, -9.0d, 0.5d]") == [0.5, -9.0, 0.5]
    assert snbt.numbers("Helmsman has the following entity data: 20.0f") == [20.0]


def test_flags_are_the_keys_set_to_1b():
    reply = "Storage packpack:wrecks has the following contents: {council_courier: 1b, queued: 0b, supply_skiff: 1b}"
    assert snbt.flags(reply) == {"council_courier", "supply_skiff"}
    assert snbt.flags("Storage packpack:wrecks has the following contents: {}") == set()


def test_a_long_reply_without_separators_is_read_in_one_pass():
    assert snbt.numbers("data: " + "9" * 100_000) == [float("9" * 100_000)]
    assert snbt.flags("{" + "a" * 100_000 + "}") == set()

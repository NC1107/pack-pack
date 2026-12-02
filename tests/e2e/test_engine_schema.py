"""The telemetry schema is pinned to what the mod really prints: its golden sample, and the helm contract."""

import json

import ship_samples as ss
from e2e import helmsim
from e2e.result import REPO
from e2e.schema import load_schema, validate

GOLDEN = REPO / "tools" / "tweaks-mod" / "src" / "test" / "resources" / "ship_v1_sample.json"


def golden() -> dict:
    return json.loads(GOLDEN.read_text("utf-8"))


def test_the_mods_golden_sample_conforms_including_its_extra_fields():
    sample = golden()
    assert validate(sample, load_schema()) == []
    loaded = load_schema()["oneOf"][0]["required"]
    assert list(sample) == loaded, "the golden sample is ShipJson.KEYS in order, which the schema lists"


def test_an_unloaded_ship_line_conforms():
    line = {"schema": "packpack-ship/1", "tick": 5, "uuid": "u", "loaded": False, "forceloaded": True}
    assert validate(line, load_schema()) == []
    assert validate({**line, "loaded": True}, load_schema()), "a loaded line needs every field"


def test_a_recorded_and_annotated_sample_conforms():
    assert validate({**golden(), "run_id": "r", "wall_ms": 1, "boot_id": "b"}, load_schema()) == []
    assert validate(ss.sample(), load_schema()) == []


def test_the_helm_nbt_contract():
    schema = load_schema()
    helm = {"pos": [1, 2, 3], "state": {"facing": "south"},
            "nbt": {"Mode": "FOLLOW", "Target": 190.0, "Clearance": 5.0, "HoldDepth": 150.0, "HeadingHold": 102.0,
                    "Writes": 3, "DistanceUnderWay": 40.5,
                    "Governor": {"State": "LIMIT", "Reason": "rising_ground", "Limit": 0.25,
                                 "Obstacle": [374, 44, 85]}}}
    assert validate({**golden(), "helm": helm}, schema) == []
    wrong = {**helm, "nbt": {**helm["nbt"], "Governor": {"State": "braking"}}}
    assert validate({**golden(), "helm": wrong}, schema)
    governor = schema["$defs"]["helm_nbt"]["properties"]["Governor"]["properties"]
    assert [r for r in governor["Reason"]["enum"] if r] == list(helmsim.REASONS)
    assert set(governor["State"]["enum"]) == {"CLEAR", "LIMIT", "BRAKE", "OFF"}
    assert set(governor["Limit"]["enum"]) == set(helmsim.STEPS)
    assert validate({**golden(), "helm": {**helm, "nbt": {**helm["nbt"], "Governor": {"State": "LIMIT", "Limit": 0.3}}}}, schema)


def test_a_broken_line_is_reported():
    sample = golden()
    del sample["floor_below"]
    sample["bumpers"] = [1.0]
    errors = validate(sample, load_schema())
    assert any("floor_below" in e for e in errors) and any("bumpers" in e for e in errors)

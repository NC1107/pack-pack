"""tools/world_layers.py is the one place the world's layers are written down.

Three things keep it so: the generated files are what the module says (`regen.py --check` also compares them), every
consumer file takes its layers from the module instead of writing the number again, and no other tool source quietly
grows a height of its own."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import world_layers as layers

REPO = Path(__file__).resolve().parents[1]
WAIVER = "layers: ok"
GENERATED_HEADER = "GENERATED from tools/world_layers.py"


def code_lines_java(text: str) -> list[tuple[int, str]]:
    """The lines of a Java source (or the added lines of a patch) with comments and strings blanked out."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    kept = []
    for number, line in enumerate(text.split("\n"), 1):
        if WAIVER in line:
            continue
        line = re.sub(r"//.*", "", line)
        kept.append((number, re.sub(r'"(?:[^"\\]|\\.)*"', '""', line)))
    return kept


def section_of(relative: str, text: str) -> str:
    start = layers.SECTIONS.get(relative)
    return text if start is None else text[text.index(start):]


def literals_java(path: Path, wanted: frozenset[int], relative: str) -> list[tuple[int, int]]:
    text = section_of(relative, path.read_text("utf-8"))
    if path.suffix == ".patch":
        text = "\n".join(line[1:] if line.startswith("+") and not line.startswith("+++") else "" for line in text.split("\n"))
    return [(number, int(m.group(1))) for number, line in code_lines_java(text)
            for m in re.finditer(r"(?<![\w.])(-?\d+)(?![\w.])", line) if int(m.group(1)) in wanted]


def literals_python(path: Path, wanted: frozenset[int]) -> list[tuple[int, int]]:
    text = path.read_text("utf-8")
    waived = {n for n, line in enumerate(text.split("\n"), 1) if WAIVER in line}
    found = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float) and not isinstance(node.value, bool):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) \
                and isinstance(node.operand.value, int | float):
            value = -node.operand.value
        else:
            continue
        if value == int(value) and int(value) in wanted and node.lineno not in waived:
            found.append((node.lineno, int(value)))
    return found


def literals(relative: str, wanted: frozenset[int]) -> list[tuple[int, int]]:
    path = REPO / relative
    return literals_python(path, wanted) if path.suffix == ".py" else literals_java(path, wanted, relative)


def test_every_generated_file_is_what_the_module_says():
    for path, text in layers.outputs().items():
        assert path.read_text("utf-8") == text, f"{path.relative_to(REPO)} is stale: run python3 tools/regen.py"


def test_the_generated_files_are_the_manifests_and_say_so():
    assert {p.relative_to(REPO).as_posix() for p in layers.outputs()} == set(layers.GENERATED)
    for relative in layers.GENERATED:
        if relative.endswith(".java"):
            assert GENERATED_HEADER in (REPO / relative).read_text("utf-8"), relative


def test_the_consumers_exist_and_none_is_generated():
    for relative in layers.CONSUMERS:
        assert (REPO / relative).is_file(), relative
        assert relative not in layers.GENERATED


def test_no_consumer_writes_a_layer_value_again():
    found = {relative: hits for relative in layers.CONSUMERS if (hits := literals(relative, layers.LITERAL_VALUES))}
    assert not found, ("a layer written down outside tools/world_layers.py (use the module or WorldLayers/Layers, or end "
                       f"the line with `{WAIVER} <why>`): {found}")


def test_no_rating_consumer_writes_a_depth_rating_again():
    found = {relative: hits for relative in layers.RATING_CONSUMERS if (hits := literals(relative, layers.RATING_VALUES))}
    assert not found, f"a depth rating written down outside tools/world_layers.py: {found}"


def test_no_other_tool_source_holds_a_height_of_its_own():
    allowed = {*layers.CONSUMERS, *layers.GENERATED, *layers.UNRELATED, "tools/world_layers.py"}
    found = {}
    for pattern in ("tools/**/*.py", "tools/**/*.java"):
        for path in sorted(REPO.glob(pattern)):
            relative = path.relative_to(REPO).as_posix()
            if relative in allowed or "/build/" in relative or "/src/test/" in relative or ".gradle" in relative:
                continue
            if hits := literals(relative, layers.HEIGHT_VALUES):
                found[relative] = hits
    assert not found, f"a height written down in a file that is not a listed consumer (add it to CONSUMERS, or UNRELATED with a reason): {found}"


def test_the_readme_layers_block_is_current():
    readme = (REPO / "README.md").read_text("utf-8")
    block = layers.BLOCK.search(readme)
    assert block and block.group(2) == layers.layers_table()


def test_the_derived_layers_agree_with_the_hand_written_ones():
    assert layers.START_FLOOR_Y == layers.SEABED_Y + layers.DOME_RAISE
    assert layers.DOME_FLOOR_Y - layers.BASIN_SEABED_Y == layers.DOME_RAISE
    assert layers.MIN_Y <= layers.SEA_FLOOR_MIN_Y and layers.NOISE_SEA_LEVEL < layers.DOME_FLOOR_Y
    assert layers.VENT_FLOOR_Y >= layers.MIN_Y + layers.SAND_DEPTH
    assert layers.DOME_GRID == layers.VENT_CELL, "the vent grid is the dome grid shifted by half a cell"
    assert (layers.VENT_ORIGIN[0] - layers.DOME_ORIGIN[0], layers.VENT_ORIGIN[1] - layers.DOME_ORIGIN[1]) == (
        layers.DOME_GRID // 2, layers.DOME_GRID // 2 + layers.DOME_ORIGIN[1] - layers.DOME_ORIGIN[1])

"""How fast a vent core grows ore back is written in VentFields.java and said in the README, the quest book and the core's
tooltip. VentRegrowthTest (JUnit) pins the Java constants; this holds the prose to them."""

from __future__ import annotations

import re
from pathlib import Path

import build_quests as bq
import vent_sites

REPO = Path(__file__).resolve().parents[1]
TICKS_PER_DAY = 24000
PHRASES = {1: "one ore a day", 2: "one ore half an in-game day", 4: "one ore a quarter of an in-game day",
           8: "one ore an eighth of an in-game day"}


def java_constant(name: str) -> int:
    source = (REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentFields.java").read_text(encoding="utf-8")
    return int(re.search(rf"\b{name} = (\d+);", source).group(1))


def test_the_readme_says_how_often_the_core_grows_an_ore_back():
    grow = java_constant("GROW_TICKS")
    assert TICKS_PER_DAY % grow == 0, "GROW_TICKS is not a whole fraction of a day, so the README's wording needs rewriting"
    sentence = re.search(r"The ore does not run out:[^\n]*", (REPO / "README.md").read_text(encoding="utf-8")).group(0)
    assert PHRASES[TICKS_PER_DAY // grow] in sentence, f"README says {sentence!r} but a core grows one ore every {grow} ticks"


def test_the_quest_book_quotes_the_minutes_the_core_takes():
    grow = java_constant("GROW_TICKS")
    assert vent_sites.GROW_MINUTES == grow // 1200
    text = " ".join(" ".join(bq.plain(line) for line in q.description) for chapter in bq.chapters() for q in chapter.quests)
    assert f"one ore grows back every {bq.NUMBER_WORDS[vent_sites.GROW_MINUTES]} minutes" in text


def test_the_tooltip_takes_its_minutes_from_the_constant():
    source = (REPO / "tools/tweaks-mod/src/main/java/dev/nc1107/packpack/VentFields.java").read_text(encoding="utf-8")
    assert "GROW_TICKS / 1200" in source
    lang = (REPO / "tools/tweaks-mod/src/main/resources/assets/packpack_tweaks/lang/en_us.json").read_text(encoding="utf-8")
    assert "Grows ore back into its field's ore spots, one every %s minutes" in lang

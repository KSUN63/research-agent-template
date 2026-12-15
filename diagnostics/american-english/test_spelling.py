"""Tests of the spelling converter: prose changes, code and paths do not."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from spelling import WORD_MAP, SpellingConverter  # noqa: E402

CONVERTER = SpellingConverter(WORD_MAP)


def convert(text: str) -> str:
    return CONVERTER.convert_text(text)[0]


def test_prose_words_change_and_keep_their_capitals() -> None:
    assert convert("The licence and its Behaviour; COLOUR.\n") == "The license and its Behavior; COLOR.\n"


def test_hyphenated_compounds_change_only_the_british_part() -> None:
    assert convert("licence-restricted data\n") == "license-restricted data\n"


def test_inline_code_jinja_urls_and_link_targets_stay() -> None:
    line = "Run `--decision generalise` {{ licence }} https://x.org/colour [a](docs/behaviour.md) licence\n"
    expected = "Run `--decision generalise` {{ licence }} https://x.org/colour [a](docs/behaviour.md) license\n"
    assert convert(line) == expected


def test_fenced_code_blocks_stay() -> None:
    text = "colour\n```bash\necho colour\n```\ncolour\n"
    assert convert(text) == "color\n```bash\necho colour\n```\ncolor\n"


def test_generated_blocks_stay() -> None:
    text = "colour\n<!-- generated:verdict -->\nbehaviour\n<!-- /generated -->\ncolour\n"
    assert convert(text) == "color\n<!-- generated:verdict -->\nbehaviour\n<!-- /generated -->\ncolor\n"


def test_american_words_and_plural_analyses_stay() -> None:
    text = "Exploratory analyses; otherwise revises promises.\n"
    assert convert(text) == text


def test_words_inside_longer_words_stay() -> None:
    assert convert("colourless recentred\n") == "colourless recentred\n"


def test_counts_each_replacement() -> None:
    _, changes = CONVERTER.convert_text("colour colour judgement\n")
    assert changes == {"colour": 2, "judgement": 1}

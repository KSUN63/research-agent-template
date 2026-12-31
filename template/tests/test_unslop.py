"""Tests of tools/unslop.py, the writing check that is recommended before a page is read."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tools_python import PYTHON

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from unslop import Checker, preserved  # noqa: E402


def rules(text: str, severity: str = "error") -> list[str]:
    """Return the rule of each finding of one severity in *text*."""
    return [f.rule for f in Checker().check(text) if f.severity == severity]


def run(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    command = [PYTHON, str(ROOT / "tools" / "unslop.py"), *args]
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("We leverage the cluster to score molecules.", "a gesture instead of a claim"),
        ("This is a seamless workflow for docking.", "a gesture instead of a claim"),
        ("It is worth noting that the energy fell.", "padding that delays the point"),
        ("In today's rapidly evolving field, models grow.", "padding that delays the point"),
        ("It's not just a script, it's a platform.", "a denial set up to be answered"),
        ("The model is not only fast but accurate.", "a denial set up to be answered"),
    ],
)
def test_each_rule_finds_its_habit(text: str, rule: str) -> None:
    assert rules(text) == [rule]


def test_a_sentence_over_forty_words_is_an_error_and_forty_is_not() -> None:
    forty = " ".join(["word"] * 40) + "."
    assert rules(forty) == []
    assert rules(forty.replace(".", " more.")) == ["a sentence of 41 words"]


def test_sentences_end_inside_bold_and_at_table_cells() -> None:
    twenty = " ".join(["word"] * 25)
    assert rules(f"**{twenty}.** The {twenty}.") == []
    assert rules(f"| {twenty} | {twenty} |") == []


def test_warnings_do_not_fail_but_are_reported() -> None:
    text = "The result is very clear — and robust — and the comprehensive, powerful test agrees."
    assert rules(text) == []
    warned = rules(text, "warning")
    assert "a word that weakens or inflates" in warned
    assert "2 dashes in one sentence" in warned
    assert "3 padding words within 200 words" in warned


def test_code_links_and_terms_of_the_field_are_not_findings() -> None:
    text = (
        "Run `leverage --seamless` and read https://example.org/delve. "
        "The test harness locks the file, and the second process waits to unlock it."
    )
    assert Checker().check(text) == []


def test_preserved_lists_each_number_code_span_and_link_that_a_rewrite_lost() -> None:
    before = "We ran 1,024 conformers with `xtb` (see https://example.org/run), 3.5% failed."
    assert preserved(before, before) == []
    after = "We ran many conformers with a fast method, and a few failed."
    assert preserved(before, after) == [
        "the number 1,024",
        "the number 3.5%",
        "the code span `xtb`",
        "the link https://example.org/run",
    ]


def test_check_exits_1_on_an_error_and_0_on_warnings_only(tmp_path: Path) -> None:
    (tmp_path / "bad.md").write_text("We delve into the data.\n")
    (tmp_path / "fine.md").write_text("The data are very clean.\n")
    bad = run("check", "bad.md", cwd=tmp_path)
    assert bad.returncode == 1
    assert "ERROR bad.md:1 a gesture instead of a claim: delve" in bad.stdout
    assert run("check", "fine.md", cwd=tmp_path).returncode == 0


def test_check_reads_only_the_text_that_a_reader_sees_in_html(tmp_path: Path) -> None:
    page = (
        "<html><head><title>Delve</title><style>.leverage{}</style></head><body>"
        "<p>The ranking held.</p><script>const delve = 1;</script>"
        "<p>We leverage it.</p></body></html>"
    )
    (tmp_path / "page.html").write_text(page)
    checked = run("check", "page.html", cwd=tmp_path)
    assert checked.returncode == 1
    assert checked.stdout.count("ERROR") == 1 and "leverage" in checked.stdout


def test_compare_fails_when_the_rewrite_loses_a_fact(tmp_path: Path) -> None:
    (tmp_path / "before.md").write_text("The error fell from 2.1 to 1.4 kcal/mol.\n")
    (tmp_path / "kept.md").write_text("The error fell to 1.4 kcal/mol, down from 2.1.\n")
    (tmp_path / "lost.md").write_text("The error fell.\n")
    assert run("compare", "before.md", "kept.md", cwd=tmp_path).returncode == 0
    lost = run("compare", "before.md", "lost.md", cwd=tmp_path)
    assert lost.returncode == 1 and "LOST lost.md no longer holds the number 2.1" in lost.stdout


def test_an_unreadable_file_is_exit_2(tmp_path: Path) -> None:
    assert run("check", "missing.md", cwd=tmp_path).returncode == 2

"""Tests of the two entries files: which entries count, and what shows when one is changed.

``docs/plan/approvals.jsonl`` holds what the user approved and ``docs/plan/task-log.jsonl``
what agents decided inside approved tasks (``tools/approvals.py``). Both only grow. These
tests change, remove and reorder entries as a careless or a dishonest edit would, and check
that the tools then count nothing of the file and that the check names the loss.

Nothing in the files proves who wrote an entry, and no test here claims that it does.
``tests/test_hooks.py`` covers the question prompt, which is where the user's entries come
from, and ``tests/test_tools.py`` covers the commands that an agent can run.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approvals  # noqa: E402

USER = "A. Author"
ROW = {"what": "row", "lock": "0" * 16}


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "plan").mkdir(parents=True)
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / ".gitattributes").write_text(
        f"{approvals.FILE} merge=union\n{approvals.LOG} merge=union\n"
    )
    git(tmp_path, "add", ".gitattributes")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def held(repo: Path, file: str = approvals.FILE) -> approvals.Entries:
    """Return the file as a tool reads it now."""
    return approvals.Entries(repo, file)


def add(repo: Path, *items: approvals.Item, file: str = approvals.FILE) -> approvals.Entry:
    return held(repo, file).append(list(items), USER)


def lines(repo: Path, file: str = approvals.FILE) -> list[str]:
    return (repo / file).read_text().splitlines()


def put(repo: Path, entries: list[str], file: str = approvals.FILE) -> approvals.Entries:
    """Write *entries* as the whole file, and return what a tool then reads."""
    (repo / file).write_text("\n".join(entries) + "\n")
    return held(repo, file)


def test_an_entry_states_when_by_whom_what_and_the_entries_before_it(repo: Path) -> None:
    first = add(repo, {"what": "plan"}, {**ROW, "row": 1})
    second = add(repo, {**ROW, "row": 2})
    stored = [json.loads(line) for line in lines(repo)]
    assert [entry["by"] for entry in stored] == [USER, USER]
    assert stored[0]["prev"] == [] and stored[1]["prev"] == [first.id]
    assert [item["what"] for item in stored[0]["items"]] == ["plan", "row"]
    file = held(repo)
    assert [entry.id for entry in file.entries] == [first.id, second.id]
    assert file.latest("row", row=2) is not None and file.latest("row", row=3) is None
    assert file.heads() == [second.id] and not file.problems()


def test_the_format_keeps_the_place_of_a_signature(repo: Path) -> None:
    """A later version can sign an entry without a second format: the two fields exist."""
    add(repo, {"what": "plan"})
    stored = json.loads(lines(repo)[0])
    assert sorted(stored) == ["at", "by", "items", "key", "prev", "signature"]
    assert stored["key"] == "" and stored["signature"] == ""
    signed = {**stored, "signature": "abc"}
    file = put(repo, [json.dumps(signed)])
    assert len(file.entries) == 1, "the signature is no part of what the id covers"
    assert file.entries[0].id == held(put(repo, [json.dumps(stored)]).root).entries[0].id


@pytest.mark.adversarial
def test_an_entry_needs_items_and_a_name(repo: Path) -> None:
    for items, by in (([], USER), ([{"what": "plan"}], " ")):
        with pytest.raises(approvals.ApprovalError):
            held(repo).append(items, by)
    assert not (repo / approvals.FILE).exists()


@pytest.mark.adversarial
def test_a_changed_entry_takes_the_entries_after_it_with_it(repo: Path) -> None:
    """Each entry names the ones before it, so a changed line breaks every later one."""
    add(repo, {"what": "plan"}, {**ROW, "row": 1})
    for number in range(2, 6):
        add(repo, {**ROW, "row": number})
    before = lines(repo)
    changed = json.loads(before[2])
    changed["items"][0]["row"] = 999
    file = put(repo, [*before[:2], json.dumps(changed), *before[3:]])
    assert file.latest("row", row=3) is None, "the entry that was changed is gone"
    assert file.latest("row", row=4) is None and file.latest("row", row=5) is None
    assert len(file.problems()) == 2, "the tool names the lines that do not count"
    assert len(put(repo, before).entries) == 5

    reordered = put(repo, [before[1], before[0], *before[2:]])
    assert reordered.latest("row", row=2) is None and reordered.problems()
    assert put(repo, [*before, "not an entry"]).problems()


@pytest.mark.adversarial
def test_a_file_that_lost_a_committed_entry_counts_for_nothing(repo: Path) -> None:
    """Git holds the entries of the last commit, so a removed or rewritten line shows."""
    add(repo, {"what": "plan"}, {**ROW, "row": 1})
    add(repo, {**ROW, "row": 2})
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    before = lines(repo)

    shortened = put(repo, before[:-1])
    assert not shortened.entries and shortened.damage and shortened.latest("plan") is None
    with pytest.raises(approvals.ApprovalError):
        shortened.append([{"what": "plan"}], USER)

    (repo / approvals.FILE).unlink()
    assert not held(repo).entries and held(repo).damage, "a deleted file lost every entry"

    anew = held(put(repo, []).root)
    (repo / approvals.FILE).write_text("")
    draft = approvals.Entry("2026-01-01T00:00:00Z", USER, ({"what": "plan"},), ())
    anew = put(repo, [draft.text()])
    assert not anew.entries and anew.damage, "a file written anew is not the committed one"

    assert len(put(repo, before).entries) == 2, "the committed file counts again when it is back"
    assert held(repo).lost(before, before[:-1]), "the check compares two commits the same way"
    assert not held(repo).lost(before, [*before, draft.text()])


def test_entries_of_two_merged_branches_count_and_the_next_entry_names_both(repo: Path) -> None:
    """The file merges as a union of lines, so two worktrees can each add an entry."""
    add(repo, {"what": "plan"})
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    git(repo, "checkout", "-qb", "side")
    add(repo, {**ROW, "row": 701})
    git(repo, "commit", "-qam", "side")
    git(repo, "checkout", "-q", "main")
    add(repo, {**ROW, "row": 702})
    git(repo, "commit", "-qam", "main")
    git(repo, "merge", "-q", "--no-edit", "side")
    file = held(repo)
    assert file.latest("row", row=701) is not None and file.latest("row", row=702) is not None
    merged = add(repo, {**ROW, "row": 703})
    assert len(merged.prev) == 2 and not held(repo).problems()
    assert [entry.id for entry in held(repo).added_since("HEAD")] == [merged.id]


def test_an_exception_counts_for_the_change_that_brings_it(repo: Path) -> None:
    add(repo, {"what": "plan"})
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    paths = ["tests/", "docs/plan/frozen/x.yaml"]
    add(repo, {"what": approvals.EXCEPTION, "paths": paths, "reason": "r"})
    allowed = approvals.exceptions_since(repo, "HEAD")
    assert approvals.excepted("tests/test_a.py", allowed)
    assert approvals.excepted("docs/plan/frozen/x.yaml", allowed)
    assert not approvals.excepted("docs/plan/frozen/y.yaml", allowed)
    assert approvals.exceptions_since(repo, "HEAD", within="") == set(), "it is not staged"
    git(repo, "add", approvals.FILE)
    assert approvals.exceptions_since(repo, "HEAD", within="") == allowed
    git(repo, "commit", "-qm", "the exception")
    assert approvals.exceptions_since(repo, "HEAD") == set(), "the commit used it up"


def test_the_log_of_the_tasks_is_a_second_file_with_the_same_rules(repo: Path) -> None:
    drop = {"what": "drop", "task": 1, "row": 4, "reason": "r"}
    held(repo, approvals.LOG).append([drop], approvals.TOOL)
    assert approvals.log(repo).latest("drop", row=4) is not None
    assert approvals.of(repo).latest("drop") is None, "an entry of the log approves nothing"
    assert json.loads(lines(repo, approvals.LOG)[0])["by"] == approvals.TOOL
    git(repo, "add", approvals.LOG)
    git(repo, "commit", "-qm", "the log")
    (repo / approvals.LOG).write_text("")
    assert approvals.log(repo).damage and not approvals.log(repo).entries

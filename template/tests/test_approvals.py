"""Tests of the file of signed approvals: what counts, and what an agent cannot make count.

An approval is an entry of ``docs/plan/approvals.jsonl`` that the user signed with a key of
their own (``tools/approvals.py``). These tests write entries as an agent could, with a key of
its own, with a copied signature, or over the committed file, and check that none counts.
"""

import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approvals  # noqa: E402

PASSPHRASE = "a passphrase that only the user knows"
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


def new_key(folder: Path, name: str, passphrase: str = "") -> approvals.Signer:
    path = folder / name
    made = ["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", name, "-f", str(path)]
    subprocess.run(made, check=True, capture_output=True)
    return approvals.Signer(path)


@pytest.fixture(scope="module")
def keys(tmp_path_factory: pytest.TempPathFactory) -> dict[str, approvals.Signer]:
    """The key of the user, a key that an agent made, and a key with a passphrase."""
    folder = tmp_path_factory.mktemp("keys")
    return {
        "user": new_key(folder, "user"),
        "agent": new_key(folder, "agent"),
        "second": new_key(folder, "second"),
        "locked": new_key(folder, "locked", PASSPHRASE),
    }


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "docs" / "plan").mkdir(parents=True)
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / ".gitattributes").write_text(f"{approvals.FILE} merge=union\n")
    git(tmp_path, "add", ".gitattributes")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


@pytest.fixture
def held(repo: Path, keys: dict[str, approvals.Signer]) -> approvals.Approvals:
    """A file that the user began, with the plan and row 1 approved."""
    file = approvals.Approvals(repo)
    file.sign([{"what": "plan"}, {**ROW, "row": 1}], by="A. Author", signer=keys["user"])
    return file


def lines(repo: Path) -> list[str]:
    return (repo / approvals.FILE).read_text().splitlines()


def put(repo: Path, entries: list[str]) -> approvals.Approvals:
    """Write *entries* as the whole file, and return what a tool then reads."""
    (repo / approvals.FILE).write_text("\n".join(entries) + "\n")
    return approvals.Approvals(repo)


def forged(
    file: approvals.Approvals,
    signer: approvals.Signer,
    items: tuple[approvals.Item, ...],
    key: str = "",
    signature: str = "",
) -> str:
    """Return the line of an entry that *signer* signed, or that carries *signature*."""
    at, by, prev = "2026-01-01T00:00:00Z", "A. Author", tuple(file.heads())
    draft = approvals.Entry(at, by, key or signer.public, items, prev, "", "")
    signed = signature or signer.sign(draft.message)
    return approvals.Entry(at, by, draft.key, items, prev, signed, "").text()


def test_the_first_signature_names_its_key_and_later_entries_take_its_name(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    held.sign([{**ROW, "row": 2}], signer=keys["user"])
    file = approvals.Approvals(repo)
    assert [entry.by for entry in file.entries] == ["A. Author", "A. Author"]
    assert file.approvers() == {keys["user"].public: "A. Author"}
    assert file.latest("row", row=1) is not None and file.latest("row", row=3) is None
    assert file.latest("plan") is not None and not file.problems()
    assert [item["row"] for _, item in file.find("row")] == [2, 1], "the newest comes first"


def test_a_long_file_is_read_with_one_verification(
    repo: Path,
    held: approvals.Approvals,
    keys: dict[str, approvals.Signer],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each entry names the ones before it, so the newest signature covers the whole file."""
    for number in range(2, 30):
        held.sign([{**ROW, "row": number}], signer=keys["user"])
    calls: list[str] = []
    real = approvals.verifies

    def counted(entry: approvals.Entry) -> bool:
        calls.append(entry.id)
        return real(entry)

    monkeypatch.setattr(approvals, "verifies", counted)
    assert len(approvals.Approvals(repo).entries) == 29 and len(calls) == 1


@pytest.mark.adversarial
def test_a_changed_entry_and_the_entries_after_it_do_not_count(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    for number in range(2, 6):
        held.sign([{**ROW, "row": number}], signer=keys["user"])
    before = lines(repo)
    changed = json.loads(before[2])
    changed["items"][0]["row"] = 999
    file = put(repo, [*before[:2], json.dumps(changed), *before[3:]])
    assert len(file.entries) == 2 and file.latest("row", row=999) is None
    assert file.problems(), "the tool says that entries do not count"
    assert len(put(repo, before).entries) == 5


@pytest.mark.adversarial
def test_an_entry_that_an_agent_signs_with_its_own_key_does_not_count(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    """The agent's entry names its own key as an approver, and no approver signed that."""
    agent = keys["agent"]
    items = ({"what": "approver", "key": agent.public, "name": "A. Author"}, {**ROW, "row": 500})
    file = put(repo, [*lines(repo), forged(held, agent, items)])
    assert len(file.entries) == 1 and file.latest("row", row=500) is None
    assert agent.public not in file.approvers() and file.problems()
    with pytest.raises(approvals.ApprovalError, match="not the key of an approver"):
        approvals.Approvals(repo).sign([{**ROW, "row": 501}], signer=agent)


@pytest.mark.adversarial
def test_the_users_key_with_another_signature_does_not_count(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    user, agent = keys["user"], keys["agent"]
    before = lines(repo)
    item = ({**ROW, "row": 501},)
    foreign = forged(held, agent, item, key=user.public)
    assert put(repo, [*before, foreign]).latest("row", row=501) is None
    copied = forged(held, agent, item, key=user.public, signature=held.entries[0].signature)
    assert put(repo, [*before, copied]).latest("row", row=501) is None


@pytest.mark.adversarial
def test_a_file_written_anew_over_a_committed_one_does_not_count(
    repo: Path,
    held: approvals.Approvals,
    keys: dict[str, approvals.Signer],
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Git holds the entries of the last commit, and a file that lost one of them is refused."""
    held.sign([{**ROW, "row": 2}], signer=keys["user"])
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    before = lines(repo)

    (repo / approvals.FILE).unlink()
    with pytest.raises(approvals.ApprovalError):
        approvals.Approvals(repo).sign([{"what": "plan"}], by="A. Author", signer=keys["agent"])

    other = tmp_path_factory.mktemp("forge")
    (other / "docs" / "plan").mkdir(parents=True)
    git(other, "init", "-q")
    approvals.Approvals(other).sign([{"what": "plan"}], by="A. Author", signer=keys["agent"])
    anew = put(repo, lines(other))
    assert not anew.entries and anew.damage and anew.latest("plan") is None

    shortened = put(repo, before[:-1])
    assert not shortened.entries and shortened.damage, "a committed entry is missing"
    assert len(put(repo, before).entries) == 2, "the committed file counts again when it is back"


@pytest.mark.adversarial
def test_the_users_key_refuses_a_file_that_another_key_began(
    repo: Path, keys: dict[str, approvals.Signer]
) -> None:
    """Before the first commit an agent can begin the file, and the user's signature shows it."""
    approvals.Approvals(repo).sign([{"what": "plan"}], by="A. Author", signer=keys["agent"])
    with pytest.raises(approvals.ApprovalError, match="not the key of an approver"):
        approvals.Approvals(repo).sign([{"what": "plan"}], signer=keys["user"])


@pytest.mark.adversarial
def test_a_key_without_a_passphrase_signs_only_where_the_tests_say_so(
    repo: Path, keys: dict[str, approvals.Signer], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every program of the machine can read such a key, an agent included."""
    monkeypatch.delenv(approvals.UNPROTECTED_ENV)
    with pytest.raises(approvals.ApprovalError, match="has no passphrase"):
        approvals.Approvals(repo).sign([{"what": "plan"}], by="A. Author", signer=keys["user"])
    assert not (repo / approvals.FILE).exists()


@pytest.mark.adversarial
def test_a_protected_key_signs_only_with_its_passphrase(
    repo: Path,
    keys: dict[str, approvals.Signer],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Without a terminal nobody can type it, and a guess does not sign."""
    locked = keys["locked"]
    assert locked.protected() and not keys["user"].protected()
    monkeypatch.delenv(approvals.UNPROTECTED_ENV)
    monkeypatch.delenv("SSH_ASKPASS", raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    file = approvals.Approvals(repo)
    with pytest.raises(approvals.ApprovalError, match="no terminal"):
        file.sign([{"what": "plan"}], by="A. Author", signer=locked)

    folder = tmp_path_factory.mktemp("askpass")
    for name, said in (("wrong.sh", "a guess"), ("right.sh", PASSPHRASE)):
        script = folder / name
        script.write_text(f"#!/bin/sh\necho '{said}'\n")
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("SSH_ASKPASS_REQUIRE", "force")
    monkeypatch.setenv("SSH_ASKPASS", str(folder / "wrong.sh"))
    with pytest.raises(approvals.ApprovalError, match="did not sign"):
        file.sign([{"what": "plan"}], by="A. Author", signer=locked)
    assert not (repo / approvals.FILE).exists()
    monkeypatch.setenv("SSH_ASKPASS", str(folder / "right.sh"))
    file.sign([{"what": "plan"}], by="A. Author", signer=locked)
    assert approvals.Approvals(repo).latest("plan") is not None


def test_a_key_that_an_approver_added_signs_entries_that_count(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    second = keys["second"]
    added = {"what": "approver", "key": second.public, "name": "B. Reader"}
    held.sign([added], signer=keys["user"])
    approvals.Approvals(repo).sign([{**ROW, "row": 600}], signer=second)
    entry = next(entry for entry, _ in approvals.Approvals(repo).find("row", row=600))
    assert entry.by == "B. Reader"


def test_entries_of_two_merged_branches_count_and_the_next_entry_names_both(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    """The file merges as a union of lines, so two worktrees can each hold a signature."""
    user = keys["user"]
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    git(repo, "checkout", "-qb", "side")
    approvals.Approvals(repo).sign([{**ROW, "row": 701}], signer=user)
    git(repo, "commit", "-qam", "side")
    git(repo, "checkout", "-q", "main")
    approvals.Approvals(repo).sign([{**ROW, "row": 702}], signer=user)
    git(repo, "commit", "-qam", "main")
    git(repo, "merge", "-q", "--no-edit", "side")
    file = approvals.Approvals(repo)
    assert file.latest("row", row=701) is not None and file.latest("row", row=702) is not None
    merged = file.sign([{**ROW, "row": 703}], signer=user)
    assert len(merged.prev) == 2 and not approvals.Approvals(repo).problems()
    assert [entry.id for entry in approvals.Approvals(repo).added_since("HEAD")] == [merged.id]


def test_a_signed_exception_counts_for_the_change_that_brings_it(
    repo: Path, held: approvals.Approvals, keys: dict[str, approvals.Signer]
) -> None:
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    item = {
        "what": approvals.EXCEPTION,
        "paths": ["tests/", "docs/plan/frozen/x.yaml"],
        "reason": "r",
    }
    approvals.Approvals(repo).sign([item], signer=keys["user"])
    allowed = approvals.exceptions_since(repo, "HEAD")
    assert approvals.excepted("tests/test_a.py", allowed)
    assert approvals.excepted("docs/plan/frozen/x.yaml", allowed)
    assert not approvals.excepted("docs/plan/frozen/y.yaml", allowed)
    assert approvals.exceptions_since(repo, "HEAD", within="") == set(), "it is not staged"
    git(repo, "add", approvals.FILE)
    assert approvals.exceptions_since(repo, "HEAD", within="") == allowed
    git(repo, "commit", "-qm", "the exception")
    assert approvals.exceptions_since(repo, "HEAD") == set(), "the commit used it up"

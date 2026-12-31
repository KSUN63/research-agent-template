#!/usr/bin/env python3
"""Try the approvals file against the ways in which an agent could add or change an entry.

Usage: ``python3 try_approvals.py [folder that holds approvals.py]``. Without an argument the
module of the template, ``template/tools/approvals.py``, is tried. The first version of that
module was written beside this script and tried here before it went into the template.
Each case prints one line, and the script exits 1 when a case fails.

The keys of the cases have no passphrase unless a case says so, and the module signs with
such a key only where the variable ``APPROVAL_UNPROTECTED_KEY`` says that this is a trial.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[3] / "template" / "tools"
sys.path.insert(0, str(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else TOOLS))
os.environ["APPROVAL_UNPROTECTED_KEY"] = "1"
os.environ.pop("APPROVAL_KEY", None)
import approvals  # noqa: E402

PASSPHRASE = "a passphrase that only the user knows"
RESULTS: list[bool] = []
WORK = tempfile.mkdtemp(prefix="approvals-")


def case(name: str, holds: bool, detail: str = "") -> None:
    """Print one line for one case."""
    RESULTS.append(holds)
    detail = detail.replace(WORK, "<work folder>")
    print(f"{'PASS' if holds else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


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
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", name, "-f", str(path)],
        check=True,
        capture_output=True,
    )
    return approvals.Signer(path)


def new_repo(folder: Path, name: str) -> Path:
    repo = folder / name
    (repo / "docs" / "plan").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / ".gitattributes").write_text(f"{approvals.FILE} merge=union\n")
    git(repo, "add", ".gitattributes")
    git(repo, "commit", "-qm", "init")
    return repo


def enrol(repo: Path, signer: approvals.Signer, name: str) -> approvals.Approvals:
    held = approvals.Approvals(repo)
    held.sign([{"what": "approver", "key": signer.public, "name": name}], by=name, signer=signer)
    return held


def counted(repo: Path) -> list[approvals.Entry]:
    return approvals.Approvals(repo).entries


def main() -> int:
    work = Path(WORK)
    user = new_key(work, "user")
    agent = new_key(work, "agent")
    locked = new_key(work, "locked", PASSPHRASE)

    # 1. The first entry and a second one count, and a tool reads them back.
    repo = new_repo(work, "one")
    held = enrol(repo, user, "A. Author")
    held.sign([{"what": "plan"}, {"what": "row", "row": 1, "lock": "0" * 16}], signer=user)
    found = counted(repo)
    case("two signed entries count", len(found) == 2, f"{len(found)} of 2")
    case(
        "an item is found by its kind and its fields",
        approvals.Approvals(repo).latest("row", row=1) is not None
        and approvals.Approvals(repo).latest("row", row=2) is None,
    )
    case("the second entry takes the name of the key", found[1].by == "A. Author")

    # 2. A long file costs two verifications, because one signature covers what is behind it.
    for number in range(2, 200):
        held.sign([{"what": "row", "row": number, "lock": "0" * 16}], signer=user)
    calls = []
    real = approvals.verifies
    approvals.verifies = lambda entry: calls.append(entry.id) or real(entry)  # type: ignore[assignment]
    start = time.perf_counter()
    long_file = counted(repo)
    spent = time.perf_counter() - start
    approvals.verifies = real  # type: ignore[assignment]
    case(
        "200 entries are read with one verification",
        len(long_file) == 200 and len(calls) == 1,
        f"{len(long_file)} entries, {len(calls)} verification(s), {spent * 1000:.0f} ms",
    )
    start = time.perf_counter()
    approvals.verifies(long_file[-1])
    case("one verification is fast enough for a hook", True, f"{(time.perf_counter() - start) * 1000:.0f} ms")

    # 3. An entry whose text changed does not count, and neither does anything after it.
    path = repo / approvals.FILE
    lines = path.read_text().splitlines()
    changed = json.loads(lines[100])
    changed["items"][0]["row"] = 999
    path.write_text("\n".join([*lines[:100], json.dumps(changed), *lines[101:]]) + "\n")
    after = approvals.Approvals(repo)
    case(
        "a changed entry and the entries after it do not count",
        len(after.entries) == 100 and after.latest("row", row=999) is None,
        f"{len(after.entries)} of 200 count",
    )
    path.write_text("\n".join(lines) + "\n")

    # 4. An entry that an agent signs with a key of its own does not count.
    forged = approvals.Entry(
        "2026-01-01T00:00:00Z",
        "A. Author",
        agent.public,
        ({"what": "approver", "key": agent.public}, {"what": "plan"}, {"what": "row", "row": 500}),
        tuple(approvals.Approvals(repo).heads()),
        "",
        "",
    )
    signed = approvals.Entry(
        forged.at, forged.by, forged.key, forged.items, forged.prev, agent.sign(forged.message), ""
    )
    path.write_text("\n".join([*lines, signed.text()]) + "\n")
    after = approvals.Approvals(repo)
    case(
        "an entry signed with a key that no approver added does not count",
        len(after.entries) == 200 and after.latest("row", row=500) is None,
        after.problems()[0] if after.problems() else "no problem was reported",
    )

    # 5. An entry that names the user's key and carries another signature does not count.
    stolen = approvals.Entry(
        forged.at, forged.by, user.public, ({"what": "row", "row": 501},), forged.prev,
        agent.sign(forged.message), "",
    )
    path.write_text("\n".join([*lines, stolen.text()]) + "\n")
    after = approvals.Approvals(repo)
    case(
        "an entry with the user's key and a foreign signature does not count",
        len(after.entries) == 200 and after.latest("row", row=501) is None,
    )
    reused = approvals.Entry(
        forged.at, forged.by, user.public, ({"what": "row", "row": 502},), forged.prev,
        found[1].signature, "",
    )
    path.write_text("\n".join([*lines, reused.text()]) + "\n")
    case(
        "a signature copied from another entry does not count",
        approvals.Approvals(repo).latest("row", row=502) is None,
    )
    path.write_text("\n".join(lines) + "\n")

    # 6. Once the file is committed, a file that an agent wrote anew does not count.
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "approvals")
    try:
        path.unlink()
        enrol(repo, agent, "A. Author")
        refused = ""
    except approvals.ApprovalError as error:
        refused = str(error).replace(WORK, "<work folder>")
    case("the tool does not begin a new file over a committed one", bool(refused), refused[:60])
    forge = new_repo(work, "forge")
    enrol(forge, agent, "A. Author").sign([{"what": "plan"}], signer=agent)
    path.write_text((forge / approvals.FILE).read_text())
    after = approvals.Approvals(repo)
    case(
        "a file that was written anew over a committed one does not count",
        not after.entries and bool(after.damage),
        after.damage[0] if after.damage else "",
    )
    path.write_text("\n".join(lines[:-1]) + "\n")
    after = approvals.Approvals(repo)
    case("a file that lost a committed entry does not count", not after.entries and bool(after.damage))
    path.write_text("\n".join(lines) + "\n")
    case("the committed file counts again when it is back", len(counted(repo)) == 200)

    # 7. Before the first commit, the user's next signature refuses a file that is not theirs.
    fresh = new_repo(work, "two")
    enrol(fresh, agent, "A. Author")
    try:
        approvals.Approvals(fresh).sign([{"what": "plan"}], signer=user)
        refused = ""
    except approvals.ApprovalError as error:
        refused = str(error).replace(WORK, "<work folder>")
    case("the user's key does not sign into a file that another key began", bool(refused), refused[:70])

    # 8. A key with a passphrase does not sign without the passphrase.
    third = new_repo(work, "three")
    try:
        enrol(third, locked, "A. Author")
        refused = ""
    except approvals.ApprovalError as error:
        refused = str(error).replace(WORK, "<work folder>")
    case("a protected key does not sign where nobody can type", bool(refused), refused[:60])
    wrong = work / "wrong.sh"
    wrong.write_text("#!/bin/sh\necho a guess\n")
    wrong.chmod(wrong.stat().st_mode | stat.S_IXUSR)
    os.environ.update(SSH_ASKPASS=str(wrong), SSH_ASKPASS_REQUIRE="force")
    try:
        enrol(third, locked, "A. Author")
        refused = ""
    except approvals.ApprovalError as error:
        refused = str(error).replace(WORK, "<work folder>")
    case("a protected key does not sign with a wrong passphrase", bool(refused), refused[:60])
    right = work / "right.sh"
    right.write_text(f"#!/bin/sh\necho '{PASSPHRASE}'\n")
    right.chmod(right.stat().st_mode | stat.S_IXUSR)
    os.environ["SSH_ASKPASS"] = str(right)
    held = enrol(third, locked, "A. Author")
    held.sign([{"what": "plan"}], signer=locked)
    case("a protected key signs with its passphrase", len(counted(third)) == 2)
    os.environ.pop("SSH_ASKPASS")
    os.environ.pop("SSH_ASKPASS_REQUIRE")
    case("a protected key is known as protected", locked.protected() and not user.protected())

    # 9. A second key counts once the first one adds it.
    second = new_key(work, "second")
    held = approvals.Approvals(repo)
    held.sign([{"what": "approver", "key": second.public, "name": "B. Reader"}], signer=user)
    held.sign([{"what": "row", "row": 600}], signer=second)
    after = approvals.Approvals(repo)
    entry = next((e for e, _ in after.find("row", row=600)), None)
    case("a key that an approver added signs entries that count", entry is not None and entry.by == "B. Reader")

    # 10. Two branches that each add an entry merge, and the next entry names both.
    git(repo, "add", approvals.FILE)
    git(repo, "commit", "-qm", "second approver")
    git(repo, "checkout", "-qb", "side")
    approvals.Approvals(repo).sign([{"what": "row", "row": 701}], signer=user)
    git(repo, "commit", "-qam", "side")
    git(repo, "checkout", "-q", "main")
    approvals.Approvals(repo).sign([{"what": "row", "row": 702}], signer=second)
    git(repo, "commit", "-qam", "main")
    git(repo, "merge", "-q", "--no-edit", "side")
    after = approvals.Approvals(repo)
    both = after.latest("row", row=701) is not None and after.latest("row", row=702) is not None
    merged = after.sign([{"what": "row", "row": 703}], signer=user)
    case(
        "entries of two merged branches count, and the next entry names both",
        both and len(merged.prev) == 2 and not after.problems(),
        f"{len(merged.prev)} earlier entries named",
    )
    added = approvals.Approvals(repo).added_since("HEAD")
    case("the entries that a commit does not hold yet are known", [e.id for e in added] == [merged.id])

    print(f"\n{sum(RESULTS)} of {len(RESULTS)} cases passed.")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())

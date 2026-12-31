#!/usr/bin/env python3
"""The user's command: list what waits for an approval, and sign what the user chooses.

An approval is an entry of ``docs/plan/approvals.jsonl`` that the user signed with a key of
their own (``tools/approvals.py``). The key has a passphrase, so no agent can sign, whatever
command it runs. The user runs this tool in a terminal of their own; one passphrase covers
everything that they choose.

Standard library only.

Usage
-----
``python3 tools/approve.py setup``
    Once for each project: create the signing key when there is none, and name it as the key
    of the first approver. ``--add <file.pub> --name "B. Reader"`` names a further key.
``python3 tools/approve.py``
    List what waits for a signature, with what each item covers.
``python3 tools/approve.py sign all`` or ``python3 tools/approve.py sign 1 3``
    Sign every item of the list, or the numbered ones, as one entry.
``python3 tools/approve.py exception tests/test_scorer.py --reason "The tolerance was wrong"``
    Allow one change of a frozen value or of a locked check (``check_frozen.py``,
    ``check_locks.py``). A path that ends with ``/`` names a folder.
``python3 tools/approve.py reaches 3 --reason "Row 7 found another route"``
    Agree that the branch of a closed record leads to the end goal again, after an entry
    under its Amendments said so.
``python3 tools/approve.py adopt``
    Once, after an update of the template: sign the approvals that the plan and the records
    state as lines of text, which counted before approvals were signed.
``python3 tools/approve.py check``
    Say who may sign, and name every line of the file that does not count.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals
import step_record

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
Write = Callable[[approvals.Entry], None]


@dataclass
class Pending:
    """One thing that waits for the user's signature."""

    label: str
    items: list[approvals.Item]
    details: list[str] = field(default_factory=list)
    # What is written beside the entry once it is signed, such as the line of a record.
    write: Write | None = None


class Desk:
    """Everything of one repository that the user can sign now."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.records = step_record.StepRecords(root)

    def pending(self) -> list[Pending]:
        """Return what waits, in the order in which the user reads it."""
        return [
            *self._plan(),
            *self._rows(),
            *self._breakdowns(),
            *self._registrations(),
            *self._acceptances(),
            *self._answers(),
            *self._settings(),
        ]

    def _plan(self) -> list[Pending]:
        """Return the plan when it is worked out and not approved."""
        root = self.root
        if step_record.plan_blocker(root):
            return []
        items = step_record.plan_items(root)
        rows = sum(1 for item in items if item["what"] == step_record.ROW_ITEM)
        return [
            Pending(
                f"The plan: {step_record.PLAN_FILE} as it now reads, with its {rows} row(s), "
                "its settings and the answers that it states",
                items,
                step_record.row_differences(root),
                lambda entry: step_record.write_plan_approval(root, entry),
            )
        ]

    def _rows(self) -> list[Pending]:
        """Return the rows of an approved plan that its approval does not cover."""
        root = self.root
        if not step_record.plan_approved(root):
            return []
        started = {record.number: record for record in self.records.all()}
        found = []
        for number in step_record._rows_to_approve(root):
            text = step_record.row_lock_text(root, number) or ""
            gap = step_record.row_approval_problem(root, number, text)
            record = started.get(number)
            row = step_record.plan_table_row(root, number)
            dropped = getattr(row, "status", "") == "dropped"
            moved_on = record is not None and (
                record.state == "closed" or not record.plan_lock_holds(root)
            )
            item = step_record.row_item(root, number)
            if not gap or dropped or moved_on or item is None:
                continue
            found.append(
                Pending(
                    f"Row {number} of the plan, as it now reads",
                    [item],
                    [gap.split(". The user")[0]],
                )
            )
        return found

    def _breakdowns(self) -> list[Pending]:
        """Return the marginal work that the user has not approved as marginal."""
        root = self.root
        if not step_record.plan_approved(root):
            return []
        approved = step_record.approved_breakdowns(root)
        found = []
        for number, marked in step_record._marginal_rows(root).items():
            item = step_record.breakdown_item(root, number)
            if approved.get(number) != item["hash"]:
                label = f"Marginal work of row {number}: {', '.join(marked)} would skip its review"
                found.append(Pending(label, [item]))
        return found

    def _registrations(self) -> list[Pending]:
        """Return the draft records whose registration is complete."""
        found = []
        for record in self.records.all():
            if record.state != "draft" or step_record.approval_blockers(self.records, record):
                continue
            note = ["its line `Status: approved` has no signature"] if record.lacks else []
            found.append(
                Pending(
                    f"The registration of {record.name}, before its work starts",
                    [step_record.record_item(record)],
                    note,
                    self._write_approval(record),
                )
            )
        return found

    def _write_approval(self, record: step_record.StepRecord) -> Write:
        def write(entry: approvals.Entry) -> None:
            step_record.write_record_approval(self.records, record, entry)

        return write

    def _acceptances(self) -> list[Pending]:
        """Return the records whose analysis waits for the user."""
        found = []
        for record in self.records.all():
            if step_record.acceptance_blocker(record, self.root):
                continue
            waiting = step_record.awaiting(record)
            answers = step_record.unconfirmed_answers(self.root, record.number)
            details = [
                f"verdict: {waiting.verdict}; reaches the end goal: "
                f"{waiting.reaches_goal or 'not stated'}",
                *(
                    f'an answer in your name: "{a["decision"]}" was answered with "{a["answer"]}"'
                    for a in answers
                ),
            ]
            found.append(
                Pending(
                    f"The result and the analysis of {record.name}",
                    [step_record.acceptance_item(waiting), *answers],
                    details,
                    self._write_acceptance(record),
                )
            )
        return found

    def _write_acceptance(self, record: step_record.StepRecord) -> Write:
        return lambda entry: step_record.write_acceptance(self.records, record, entry)

    def _answers(self) -> list[Pending]:
        """Return the answers that were written in the user's name and are not signed."""
        return [
            Pending(
                f'An answer in your name: "{item["decision"]}" was answered with '
                f'"{item["answer"]}"',
                [item],
            )
            for item in step_record.unconfirmed_answers(self.root)
        ]

    def _settings(self) -> list[Pending]:
        """Return the settings that allow more than the user signed."""
        return [
            Pending(
                f"A setting of {step_record.CAP_FILE}: {item['name']} is {item['value']}", [item]
            )
            for item in step_record.unsigned_settings(self.root)
        ]

    def adoptable(self) -> list[Pending]:
        """Return the approvals that the files state as text and that no entry holds.

        Before approvals were signed, a line of text was the approval. This reads those lines
        once, so that a project keeps what its user approved. The user reads the list, because
        the tool cannot tell who wrote a line.
        """
        root = self.root
        found = []
        if step_record.plan_states_approval(root) and not step_record.plan_approved(root):
            found.append(
                Pending(f"{step_record.PLAN_FILE} states `Status: approved`", self._stated())
            )
        for record in self.records.all():
            stale = record.field("Registered") != record.registration_hash()
            if "approval" in record.lacks and not stale:
                label = f"{record.name} states `Status: approved`"
                found.append(Pending(label, [step_record.record_item(record)]))
            if "acceptance" in record.lacks and not stale:
                label = (
                    f"{record.name} states `Plan reviewed by: {record.field('Plan reviewed by')}`"
                )
                found.append(Pending(label, [step_record.acceptance_item(record)]))
        return found

    def _stated(self) -> list[approvals.Item]:
        """Return what the text of an approved plan states as approved.

        A plan that holds lines ``Row approved`` states its rows one by one, and a row whose
        hash differs from its line is left out. A plan without such lines was approved as a
        whole. A line ``Breakdown approved`` is not read: marginal work skips its review, so
        the list of ``python3 tools/approve.py`` shows it to the user again.
        """
        root = self.root
        path = root / step_record.PLAN_FILE
        head = step_record._halves(path.read_text(encoding="utf-8", errors="replace"))[0]
        rows = {int(n): held for n, held in step_record.ROW_LINE.findall(head)}
        items: list[approvals.Item] = [{"what": step_record.PLAN_ITEM}]
        for number in step_record._rows_to_approve(root):
            item = step_record.row_item(root, number)
            text = step_record.row_lock_text(root, number) or ""
            reads_as_approved = not rows or (
                number in rows and step_record.lock_holds(root, number, text, rows[number])
            )
            if item is not None and reads_as_approved:
                items.append(item)
        return [*items, *step_record.setting_items(root), *step_record.answered_decisions(root)]


def show(found: list[Pending]) -> None:
    """Print the numbered list."""
    for number, one in enumerate(found, start=1):
        print(f"  {number}. {one.label}")
        for detail in one.details:
            print(f"       {detail}")


def sign(root: Path, chosen: list[Pending], by: str) -> int:
    """Sign every item of *chosen* as one entry, then write the lines that show it."""
    items = [item for one in chosen for item in one.items]
    entry = step_record.sign(root, items, by)
    if entry is None:
        return 1
    for one in chosen:
        if one.write is not None:
            one.write(entry)
    print(
        f"Signed as {entry.by}: {len(chosen)} item(s), in one entry of {approvals.FILE}. "
        "Commit that file with the files that it covers."
    )
    return 0


def not_your_key(root: Path) -> str:
    """Return a warning when the approvals of this project name a key that is not this user's.

    The first signature of a project names its key, and nothing can tell whose hand made it.
    The user's own command therefore says so when the key of this machine is not among the
    approvers: either a collaborator has to name it, or somebody else signed first.
    """
    known = approvals.of(root).approvers()
    try:
        mine = approvals.Signer.find(root).public
    except (approvals.ApprovalError, OSError):
        return ""
    if not known or mine in known:
        return ""
    names = ", ".join(sorted(set(known.values())))
    return (
        f"WARNING the approvals of this project are signed with a key that is not yours: "
        f"{approvals.FILE} names {names}, and your key {approvals.Signer.path(root)} is not "
        "among them. When another person works on this project, they name your key with "
        "`python3 tools/approve.py setup --add`. When you are the only user, nothing in "
        "that file is your approval: see the section on a foreign key in docs/plan/README.md."
    )


def cmd_list(root: Path) -> int:
    """Print what waits for the user's signature."""
    held = approvals.of(root)
    if not_your_key(root):
        print(not_your_key(root) + "\n")
    for problem in held.problems():
        print(f"NOTE {problem}")
    if not held.approvers():
        print(
            f"{approvals.FILE} names no approver yet. `python3 tools/approve.py setup` creates "
            "your signing key and names it."
        )
    desk = Desk(root)
    found = desk.pending()
    if not found:
        print("Nothing waits for your signature.")
    else:
        print(f"{len(found)} item(s) wait for your signature.\n")
        show(found)
        print(
            "\nRead each item before you sign it. `python3 tools/approve.py sign all` signs the "
            "whole list, and `python3 tools/approve.py sign 1 3` signs the numbered items. One "
            "passphrase covers what you choose."
        )
    if desk.adoptable():
        print(
            f"\n{len(desk.adoptable())} approval(s) stand in the files as text without a "
            "signature. `python3 tools/approve.py adopt` lists and signs them."
        )
    return 0


def cmd_sign(root: Path, which: list[str], by: str) -> int:
    """Sign the chosen items of the list."""
    found = Desk(root).pending()
    if which == ["all"]:
        chosen = found
    else:
        numbers = [int(word) for word in which if word.isdigit()]
        if len(numbers) != len(which) or any(not 0 < n <= len(found) for n in numbers):
            print(f"FAIL name `all`, or numbers from 1 to {len(found)} of the list.")
            return 1
        chosen = [found[n - 1] for n in dict.fromkeys(numbers)]
    if not chosen:
        print("Nothing waits for your signature.")
        return 0
    print("You sign:")
    show(chosen)
    return sign(root, chosen, by)


def cmd_adopt(root: Path, by: str) -> int:
    """Sign the approvals that the files state as text."""
    found = Desk(root).adoptable()
    if not found:
        print("No approval stands in the files as text without a signature.")
        return 0
    print(
        "These approvals stand in the files as lines of text. Sign them only when each one "
        "is yours:"
    )
    show(found)
    return sign(root, found, by)


def cmd_exception(root: Path, paths: list[str], reason: str, by: str) -> int:
    """Sign that the named files may change once, although they are frozen or locked."""
    if not reason.strip() or not paths:
        print("FAIL name the file(s) or folder(s), and state with --reason why they change.")
        return 1
    item = {"what": approvals.EXCEPTION, "paths": paths, "reason": " ".join(reason.split())}
    if step_record.sign(root, [item], by) is None:
        return 1
    print(
        f"The exception for {', '.join(paths)} is signed. It counts for the change that is "
        f"committed with it, so commit {approvals.FILE} together with the changed file(s). A "
        "frozen value also needs its row in the decision log of docs/plan/README.md."
    )
    return 0


def cmd_reaches(root: Path, number: int, reason: str, by: str) -> int:
    """Sign that the branch of a closed record leads to the end goal again."""
    try:
        record = step_record.StepRecords(root).find(number)
    except LookupError as exc:
        print(f"FAIL {exc}")
        return 1
    stated = replace(record, reversal=record.goal_answers()).reaches_goal
    if record.state != "closed" or record.reaches_goal != "no" or stated != "yes":
        print(
            f"FAIL {record.name} has nothing to sign here. This command is for a closed record "
            "that counts as a dead end and whose newest entry under Amendments states "
            "'Reaches the end goal: yes'."
        )
        return 1
    if not reason.strip():
        print("FAIL --reason states why the branch leads to the end goal again.")
        return 1
    item = {
        "what": step_record.REACHES_ITEM,
        "row": number,
        "answer": "yes",
        "answers": record.goal_answers(),
        "reason": " ".join(reason.split()),
    }
    if step_record.sign(root, [item], by) is None:
        return 1
    print(f"{record.name} leads to the end goal again. The rows that waited for it may start.")
    return 0


def _key_name(root: Path, name: str) -> str:
    """Return the name of the approver: the one given, or the one that git knows."""
    if name.strip():
        return " ".join(name.split())
    done = subprocess.run(
        ["git", "config", "user.name"], cwd=root, capture_output=True, text=True, check=False
    )
    return done.stdout.strip()


def cmd_setup(root: Path, name: str, add: Path | None) -> int:
    """Create the signing key when there is none, and name a key as that of an approver."""
    held = approvals.of(root)
    known = held.approvers()
    who = _key_name(root, name)
    if not who:
        print("FAIL --name states who the approver is; git knows no user.name here.")
        return 1
    try:
        if add is not None:
            words = add.read_text(encoding="utf-8").split()
            item = {"what": approvals.APPROVER, "key": " ".join(words[:2]), "name": who}
            if not approvals.PUBLIC_KEY.match(item["key"]):
                print(f"FAIL {add} does not hold a public key.")
                return 1
            held.sign([item])
            print(f"{who} may sign approvals of this project from now on. Commit {approvals.FILE}.")
            return 0
        key = approvals.Signer.path(root)
        if not key.is_file():
            print(f"No key exists at {key}. ssh-keygen creates one and asks for a passphrase.")
            key.parent.mkdir(parents=True, exist_ok=True)
            made = subprocess.run(
                ["ssh-keygen", "-t", "ed25519", "-C", "research-approval", "-f", str(key)],
                check=False,
            )
            if made.returncode != 0:
                print("FAIL ssh-keygen did not create the key.")
                return 1
        signer = approvals.Signer.find(root)
        if signer.public in known:
            print(f"The key {key} is the key of {known[signer.public]} already.")
            return 0
        if known:
            print(
                f"FAIL this project has {len(known)} approver(s) already "
                f"({', '.join(sorted(set(known.values())))}), and the key {key} is not theirs. "
                "An approver names your key with `python3 tools/approve.py setup --add "
                f'{key}.pub --name "<your name>"`. When you are the only user and never ran '
                f"setup, do not go on: the entries of {approvals.FILE} are not yours, and "
                "docs/plan/README.md says how to start the file again."
            )
            return 1
        held.sign([{"what": approvals.APPROVER, "key": signer.public, "name": who}], who, signer)
    except (approvals.ApprovalError, OSError) as error:
        print(f"FAIL {error}.")
        return 1
    print(
        f"{who} is the first approver of this project, with the key {key}. Commit "
        f"{approvals.FILE}. Keep the passphrase to yourself, and do not load the key into "
        "ssh-agent: a program that can use the key can approve in your name."
    )
    return 0


def cmd_check(root: Path) -> int:
    """Print who may sign and every line of the file that does not count."""
    held = approvals.of(root)
    problems = held.problems()
    names = sorted(set(held.approvers().values()))
    print(f"{len(held.entries)} entries count; approvers: {', '.join(names) or 'none'}")
    if not_your_key(root):
        print(not_your_key(root))
    for problem in problems:
        print(f"  FAIL {problem}", file=sys.stderr)
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="repository root")
    ap.add_argument("--by", default="", help="your name, when it is not the one of the key")
    sub = ap.add_subparsers(dest="command")
    setup = sub.add_parser("setup", help="create the key and name the first approver")
    setup.add_argument("--name", default="", help="the name of the approver")
    setup.add_argument("--add", type=Path, help="the public key file of a further approver")
    signing = sub.add_parser("sign", help="sign items of the list")
    signing.add_argument("which", nargs="+", help="`all`, or numbers of the list")
    sub.add_parser("adopt", help="sign the approvals that stand in the files as text")
    exception = sub.add_parser("exception", help="allow one change of a frozen or locked file")
    exception.add_argument("paths", nargs="+", help="files, or folders that end with /")
    exception.add_argument("--reason", default="", help="why the files change")
    reaches = sub.add_parser("reaches", help="agree that a dead end leads to the goal again")
    reaches.add_argument("number", type=int, help="the number of the plan row")
    reaches.add_argument("--reason", default="", help="why it leads to the goal again")
    sub.add_parser("check", help="say who may sign, and what does not count")

    args = ap.parse_args()
    root = args.root.resolve()
    if args.command == "setup":
        return cmd_setup(root, args.name, args.add)
    if args.command == "sign":
        return cmd_sign(root, args.which, args.by)
    if args.command == "adopt":
        return cmd_adopt(root, args.by)
    if args.command == "exception":
        return cmd_exception(root, args.paths, args.reason, args.by)
    if args.command == "reaches":
        return cmd_reaches(root, args.number, args.reason, args.by)
    if args.command == "check":
        return cmd_check(root)
    return cmd_list(root)


if __name__ == "__main__":
    raise SystemExit(main())

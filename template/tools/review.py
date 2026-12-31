#!/usr/bin/env python3
"""Reviews: the brief that a reviewer receives, and the record that it files itself.

A review counts when the agent that reviewed filed it (``docs/rules/working-method.md`` 4.4).
The author of the work starts the reviewer with the one sentence that ``prompt`` prints, and
adds nothing to it. The reviewer runs ``brief``, which prints what it reviews from the files
of the project, and ends with ``file``, which writes the record of the review and its receipt
(``tools/proof.py``). The author answers each finding below the reviewer's text and does not
change that text: a record whose upper part differs from what was filed no longer counts.

Standard library only, because the tools run under the system ``python3``.

Usage, by the author of the work
--------------------------------
``python3 tools/review.py prompt``
    Print the prompt for the agent ``independent-reviewer``. The guard refuses any other.
``python3 tools/review.py status``
    Say which reviews are filed for the present state of the work.

Usage, by the reviewer
----------------------
``python3 tools/review.py brief``
    Print what to review: the end goal, the done-condition, the locked registration, the
    files and their state.
``python3 tools/review.py file --state <hash> <<'REVIEW'`` ... ``REVIEW``
    File the findings, each on a line that starts with CRITICAL, MAJOR or MINOR, or the line
    ``No findings``, and the section ``What was tried``. Only the reviewer's own call counts.

Usage, by pre-commit and CI
---------------------------
``python3 tools/review.py check [--base REF]``
    Check the format of the receipts, and with ``--base`` that none present at REF is gone.
"""

from __future__ import annotations

import argparse
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import plan_steps
import proof
import step_record

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
REVIEWS = Path("docs") / "reviews"
STATE_HOOK = Path(".claude") / "hooks" / "stop_gate.py"
SEVERITIES = ("CRITICAL", "MAJOR", "MINOR")
FINDING = re.compile(rf"^[\s>*#\d.)-]*\**({'|'.join(SEVERITIES)})\b", re.MULTILINE)
NO_FINDINGS = re.compile(r"^[\s>*#-]*\**No findings\b", re.MULTILINE | re.IGNORECASE)
TRIED = re.compile(r"^#+[ \t]*What was tried[ \t]*\n(.*?)(?=^#+ |\Z)", re.M | re.S | re.I)
PROMPT = (
    "Review the work in {folder}. Run `cd {quoted} && python3 tools/review.py brief` first: "
    "it prints your brief."
)
PROMPT_FOLDER = re.compile(r"^Review the work in (.+?)\. Run `cd ")


class ReviewError(Exception):
    """A review cannot be briefed or filed as asked."""


@dataclass(frozen=True)
class Work:
    """The work that a review is of: its state, its files and where it lies."""

    root: Path
    state: str
    files: tuple[str, ...]

    @classmethod
    def read(cls, root: Path) -> Work:
        """Return the present work of the checkout *root*, as the Stop gate states it.

        The hook that stands beside this tool computes the state, so a reviewer that runs the
        tool of a checkout is given the state by the code of that checkout.

        Raises
        ------
        ReviewError
            There is nothing to review, or the state cannot be computed.
        """
        try:
            done = subprocess.run(
                [sys.executable, str(DEFAULT_ROOT / STATE_HOOK), "--state"],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ReviewError(f"the state of the work could not be computed: {exc}") from exc
        found = re.search(r"^reviewed-state: ([0-9a-f]{16})$", done.stdout, re.MULTILINE)
        if done.returncode != 0 or found is None:
            raise ReviewError((done.stderr or done.stdout).strip() or "there is no work to review")
        files = [line[2:] for line in done.stdout.splitlines() if line.startswith("  ")]
        return cls(root, found.group(1), tuple(files))


class Review:
    """The reviews of the work in one checkout."""

    def __init__(self, root: Path) -> None:
        self.root = proof.checkout(root)

    def prompt(self) -> str:
        """Return the only prompt with which a reviewer of this checkout may be started."""
        return prompt_for(self.root)

    def _ticket(self) -> tuple[str, str, int | None]:
        """Return the label and the done-condition of the ticket that works here, and its row."""
        import tickets

        held = tickets.Tickets(self.root)
        mine = [t for t in held.all() if t.folder.resolve() == self.root]
        if not mine:
            return "", "", None
        line = held.planned(held.plan(), mine[0].id)
        done = f"{line.step}. Done when: {line.done_when}" if line is not None else ""
        return mine[0].label, done, mine[0].row

    def _registrations(self, row: int | None) -> list[str]:
        """Return the locked registration of *row*, or of each record in work when it is None."""
        records = step_record.StepRecords(self.root)
        try:
            found = [records.find(row)] if row is not None else records.in_work()
        except LookupError:
            found = []
        return [
            f"From {step_record.FOLDER}/{record.name}:\n\n{record.section('Registration').strip()}"
            for record in found
            if record.approved
        ]

    def brief(self) -> str:
        """Return what the reviewer is given. It holds nothing that the author wrote for it."""
        work = Work.read(self.root)
        label, done, row = self._ticket()
        tests = [name for name in work.files if name.startswith("tests/")]
        parts = [
            f"You review {label or 'the changed work'} in {self.root}, state {work.state}. "
            f"Start each command with `cd {shlex.quote(str(self.root))} &&`.",
            f"The end goal of the project: {plan_steps.end_goal(self.root) or 'not stated'}",
            f"The work: {done}" if done else "",
            f"The {len(work.files)} files of this state:\n"
            + "\n".join(f"  {name}" for name in work.files),
            "Its tests: " + (", ".join(tests) or "none among these files"),
            "The contracts of the endpoints are in contracts/capabilities.json.",
            *self._registrations(row),
            "Follow .claude/agents/independent-reviewer.md. The author of the work gave you no "
            "reasons, and you ask for none.",
            "When you are done, file the review yourself. No other record of it counts, and "
            "the author cannot file it for you:\n\n"
            f"cd {shlex.quote(str(self.root))} && python3 tools/review.py file "
            f"--state {work.state} <<'REVIEW'\n"
            "<each finding on a line that starts with CRITICAL, MAJOR or MINOR, with its "
            "location,\n why it matters and the input that shows it; or the line: No findings>\n\n"
            "## What was tried\n\n<every input that you ran and every check that you made>\n"
            "REVIEW\n\n"
            "Keep the quotes around the first REVIEW, so that the shell changes nothing in "
            "your text. If the command says that the work changed, look at the change and "
            "file again with the state that it names.",
        ]
        return "\n\n".join(part for part in parts if part)

    def file(self, state: str, findings: str) -> str:
        """Write the record and the receipt of one review, and return what to tell the author.

        Raises
        ------
        ReviewError
            The findings lack a part, or the work is no longer in *state*.
        proof.ProofError
            The call is not the reviewer's own.
        """
        who = proof.Filing(self.root).take("review", findings)
        counts = self._counts(findings)
        work = Work.read(self.root)
        if work.state != state:
            raise ReviewError(
                f"the work changed while it was reviewed: it was in state {state} and is now "
                f"in state {work.state}. Look at what changed, and file again with "
                f"`--state {work.state}`"
            )
        receipts = proof.Receipts(self.root)
        earlier = len({r["agent_id"] for r in receipts.reviews(state)})
        name = f"review-{state}{f'-{earlier + 1}' if earlier else ''}.md"
        record = REVIEWS / name
        text = self._record(work, who, findings)
        (self.root / record).parent.mkdir(parents=True, exist_ok=True)
        (self.root / record).write_text(text, encoding="utf-8")
        receipts.add(
            "review",
            who,
            state=state,
            record=record.as_posix(),
            record_sha256=proof.digest(proof.reviewer_part(text)),
            findings=counts,
        )
        told = ", ".join(f"{n} {key}" for key, n in counts.items() if n) or "no findings"
        return (
            f"Filed as {record} with a receipt in {proof.RECEIPTS}: {told}. Tell the author "
            "the name of the record. The author answers each finding below your text and "
            "commits both files."
        )

    @staticmethod
    def _counts(findings: str) -> dict[str, int]:
        """Return how many findings of each severity the text holds, after checking its parts."""
        tried = TRIED.search(findings)
        if tried is None or not tried.group(1).strip():
            raise ReviewError(
                "the review holds no section `## What was tried` with the inputs that were run "
                "and the checks that were made. A verdict without it shows nothing (4.4)"
            )
        body = findings[: tried.start()]
        found = FINDING.findall(body)
        if not found and not NO_FINDINGS.search(body):
            raise ReviewError(
                "the review holds no line that starts with CRITICAL, MAJOR or MINOR, and no "
                "line `No findings`"
            )
        return {key.lower(): found.count(key) for key in SEVERITIES}

    def _record(self, work: Work, who: dict[str, str], findings: str) -> str:
        """Return the text of the review record: the reviewer's part, then room for answers."""
        files = "\n".join(f"- `{name}`" for name in work.files)
        return (
            f"# Review of state {work.state}, {date.today().isoformat()}\n\n"
            f"reviewed-state: {work.state}\n"
            f"reviewed-by: {who['agent_id'] or 'an agent without an id'} ({who['agent_type']})\n\n"
            "The reviewer filed this text with `tools/review.py file`. It is not edited: a "
            "record whose text above the answers differs from the filed one no longer counts.\n\n"
            f"## Files\n\n{files}\n\n## Findings, as the reviewer filed them\n\n"
            f"{findings.strip()}\n\n{proof.ANSWERS}\n\n"
            "<!-- One answer for each finding: fixed in <commit>, accepted because <reason>, "
            "or queued as Q<n>. -->\n"
        )

    def status(self) -> str:
        """Return which reviews are filed for the present state, in one or more sentences."""
        work = Work.read(self.root)
        found = proof.Receipts(self.root).reviews(work.state)
        if not found:
            return (
                f"No review is filed for state {work.state} ({len(work.files)} files). Start "
                f"the agent `independent-reviewer` with exactly this prompt:\n\n{self.prompt()}"
            )
        lines = [
            f"{r['record']}, by {r['agent_id'] or 'an agent without an id'}: "
            + (", ".join(f"{n} {key}" for key, n in r["findings"].items() if n) or "no findings")
            for r in found
        ]
        return f"Filed for state {work.state}:\n  " + "\n  ".join(lines)


def prompt_for(root: Path) -> str:
    """Return the prompt that starts a reviewer of the checkout *root*."""
    return PROMPT.format(folder=root, quoted=shlex.quote(str(root)))


def prompt_problem(prompt: str) -> str:
    """Return why *prompt* is not the one that ``prompt`` prints, or ``""``.

    ``guard_proof.py`` asks this before a reviewer starts, so that the author of the work
    cannot tell the reviewer what to find or where to look.
    """
    said = " ".join(prompt.split())
    named = PROMPT_FOLDER.match(said)
    if named is None or not Path(named.group(1)).is_dir():
        return "it does not open with `Review the work in <the checkout>.`"
    try:
        root = proof.checkout(Path(named.group(1)))
    except proof.ProofError as exc:
        return str(exc)
    return "" if said == prompt_for(root) else "it holds other text than the printed prompt"


def _check(root: Path, base: str) -> int:
    receipts = proof.Receipts(root)
    problems = receipts.problems()
    removed = receipts.removed_since(base) if base else None
    problems += [removed] if removed else []
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print(f"{proof.RECEIPTS}: {len(receipts.all())} receipts, format correct.")
    return 0


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=None, help="default: this checkout")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prompt", help="the prompt that starts a reviewer")
    sub.add_parser("brief", help="what the reviewer reviews")
    sub.add_parser("status", help="the reviews that are filed for the present state")
    filing = sub.add_parser("file", help="file a review; only the reviewer's own call counts")
    filing.add_argument("--state", required=True, help="the state that the brief names")
    sub.add_parser("check", help="check the receipts").add_argument("--base", default="")
    args: dict[str, Any] = vars(parser.parse_args())
    try:
        if args["command"] == "check":
            return _check(args["root"] or DEFAULT_ROOT, args["base"])
        review = Review(args["root"] or Path.cwd())
        if args["command"] == "file":
            print(review.file(args["state"], sys.stdin.read()))
        else:
            print(getattr(review, args["command"])())
    except (ReviewError, proof.ProofError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

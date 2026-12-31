#!/usr/bin/env python3
"""Reported values: each number of a step record is computed again, not by its author.

The Result of a step record states its numbers in one table, under the heading
``### Reported values``::

    | Name | What it is | Value | Command | Reads |
    | --- | --- | --- | --- | --- |
    | rmse | The held-out error | 0.412 | `python3 src/error.py runs/R3/out.csv` | `runs/R3` |

``check`` runs each command in the checkout and compares the number that it prints with the
reported one, to the digits that the record states. The command prints either one number, or
lines of the form ``name = number``. ``Reads`` names the recorded output that the command
reads; when a run of ``memory/runs.jsonl`` holds a checksum of that file, the file must still
have it. A record that reports no number says so in one line, ``Reported values: none``,
which the person who accepts the record reads.

For a reportable row a second agent, ``result-verifier``, computes each value in its own way
from the files under ``Reads`` and files its numbers with ``file``. It receives the locked
registration and never the reported value. ``tools/tickets.py end`` and
``tools/step_record.py accept`` refuse a record whose numbers do not agree
(``docs/rules/working-method.md`` 4.4).

What this cannot show: that the recorded output itself is right.

Standard library only, because the tools run under the system ``python3``.

Usage
-----
``python3 tools/recompute.py check 3``
    Run the commands of row 3 again and compare. Exits 1 with each difference.
``python3 tools/recompute.py prompt 3``
    Print the prompt for the agent ``result-verifier``. The guard refuses any other.
``python3 tools/recompute.py brief 3``
    Print what the verifier computes, and from which files.
``python3 tools/recompute.py file 3 --value "rmse=0.41" --how "..."``
    File the numbers of the verifier. Only the verifier's own call counts.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import plan_steps
import proof
import runs
import step_record

HEADING = re.compile(r"^#{3,}[ \t]*Reported values[ \t]*$", re.MULTILINE | re.IGNORECASE)
NONE = re.compile(r"^Reported values:[ \t]*none\b", re.MULTILINE | re.IGNORECASE)
COLUMNS = ("name", "what it is", "value", "command", "reads")
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
A_NUMBER = re.compile(rf"(?<![\w.]){NUMBER}(?![\w]|\.\d)")
OPERATORS = {"|", "||", "&&", ";", "&", ">", ">>", "<", "2>", "2>&1"}
TIMEOUT = 600  # seconds for one command of the table
PROMPT = (
    "Compute the reported values of row {row} in {folder}. Run `cd {quoted} && python3 "
    "tools/recompute.py brief {row}` first: it prints your brief."
)
PROMPT_PARTS = re.compile(r"^Compute the reported values of row (\d+) in (.+?)\. Run `cd ")


class RecomputeError(Exception):
    """The reported values cannot be read, or a filing is not valid."""


def agrees(reported: Decimal, other: Decimal) -> bool:
    """Return whether *other* rounds to *reported* at the last digit that the record states."""
    exponent = reported.as_tuple().exponent
    half = Decimal(1).scaleb(exponent if isinstance(exponent, int) else 0) / 2
    return abs(other - reported) <= half


def number(text: str) -> Decimal | None:
    """Return the first number in *text*, or ``None``."""
    found = A_NUMBER.search(text)
    try:
        return Decimal(found.group(0)) if found else None
    except InvalidOperation:
        return None


@dataclass(frozen=True)
class Value:
    """One line of the table: a number, the command that prints it and the files it reads."""

    name: str
    what: str
    stated: str
    command: str
    reads: tuple[str, ...]

    @property
    def reported(self) -> Decimal | None:
        """Return the reported number, without its unit."""
        return number(self.stated)

    def printed(self, output: str) -> tuple[Decimal | None, str]:
        """Return the number that *output* holds for this value, or the reason it holds none."""
        named = re.findall(
            rf"(?<![\w]){re.escape(self.name)}[\"']?[ \t]*[:=][ \t]*({NUMBER})", output
        )
        if named:
            return Decimal(named[-1]), ""
        every = A_NUMBER.findall(output)
        if len(every) == 1:
            return Decimal(every[0]), ""
        return None, (
            f"its command printed {len(every)} numbers and no line `{self.name} = <number>`, "
            "so the tool cannot tell which one is meant"
        )


class Reported:
    """The reported values of the step record of one row, in one checkout."""

    def __init__(self, root: Path, row: int) -> None:
        self.root = proof.checkout(root)
        self.row = row
        try:
            self.record = step_record.StepRecords(self.root).find(row)
        except LookupError as exc:
            raise RecomputeError(str(exc)) from exc

    @property
    def where(self) -> str:
        """Return the path of the record, for a message."""
        return f"{step_record.FOLDER}/{self.record.name}"

    def values(self) -> list[Value]:
        """Return the lines of the table; an empty list for a record that reports no number.

        Raises
        ------
        RecomputeError
            The Result holds neither the table nor the line that it reports none, or a line
            of the table cannot be read.
        """
        result = re.sub(r"<!--.*?-->", "", self.record.section("Result"), flags=re.DOTALL)
        heading = HEADING.search(result)
        if heading is None:
            if NONE.search(result):
                others = [line for line in result.splitlines() if not NONE.match(line)]
                if not "".join(others).strip():
                    raise RecomputeError(
                        f"the Result of {self.where} holds only the line `Reported values: "
                        "none`. That line says that the result reports no number, and it is "
                        "not a result"
                    )
                return []
            raise RecomputeError(
                f"the Result of {self.where} holds no table under `### Reported values` and no "
                "line `Reported values: none`. Each number that the record reports stands in "
                "that table with the command that prints it (working-method.md 4.4)"
            )
        lines = [ln for ln in result[heading.end() :].split("\n#", 1)[0].splitlines() if "|" in ln]
        header = [cell.strip().lower() for cell in plan_steps.cells(lines[0])] if lines else []
        if tuple(header) != COLUMNS:
            raise RecomputeError(
                f"the table `Reported values` of {self.where} has not the columns "
                + " | ".join(COLUMNS)
            )
        found = [self._value(plan_steps.cells(line)) for line in lines[2:]]
        if not found:
            raise RecomputeError(f"the table `Reported values` of {self.where} holds no line")
        return found

    def _value(self, cells: list[str]) -> Value:
        """Return one line of the table as a value, after checking that it can be run."""
        if len(cells) != len(COLUMNS):
            raise RecomputeError(f"a line of `Reported values` in {self.where} has not 5 cells")
        name, what, stated, command, reads = (cell.strip().strip("`").strip() for cell in cells)
        files = tuple(part.strip().strip("`") for part in reads.split(",") if part.strip(" `—-"))
        value = Value(name, what, stated, command, files)
        if not name or value.reported is None:
            raise RecomputeError(
                f"the line '{name}' of `Reported values` in {self.where} states no number"
            )
        try:
            words = shlex.split(command)
        except ValueError as exc:
            raise RecomputeError(f"the command of '{name}' cannot be read: {exc}") from exc
        if not words or OPERATORS & set(words):
            raise RecomputeError(
                f"the command of '{name}' in {self.where} is empty or uses a pipe, a redirect "
                "or a second command, and the tool starts one program without a shell. Put "
                "the steps into a script and name the script"
            )
        return value

    def _run(self, value: Value) -> str:
        """Return why the command of *value* does not print the reported number, or ``""``."""
        try:
            done = subprocess.run(
                shlex.split(value.command),
                cwd=self.root,
                capture_output=True,
                text=True,
                check=False,
                timeout=TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"its command could not run: {exc}"
        if done.returncode != 0:
            tail = (done.stderr or done.stdout).strip()[-300:]
            return f"its command exits {done.returncode}: {tail}"
        printed, problem = value.printed(done.stdout)
        reported = value.reported
        if printed is None or reported is None:
            return problem
        if not agrees(reported, printed):
            return f"the record reports {value.stated}, and its command prints {printed}"
        return ""

    def _runs(self) -> list[runs.Run]:
        """Return the runs that ``memory/runs.jsonl`` holds.

        Raises
        ------
        RecomputeError
            The run record cannot be read.
        """
        try:
            return runs.RunLog(self.root).runs()
        except runs.RunsError as exc:
            raise RecomputeError(str(exc)) from exc

    def _checksums(self) -> dict[str, str]:
        """Return the checksum that the run record holds for each evidence file."""
        return {run.evidence: run.evidence_sha256 for run in self._runs() if run.evidence_sha256}

    def read_sums(self, value: Value) -> dict[str, str]:
        """Return the present checksum of each file that *value* reads; ``""`` for a missing one."""
        sums = {}
        for name in value.reads:
            path = self.root / name
            sums[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
        return sums

    def _files(self, value: Value) -> list[str]:
        """Return what is wrong with the files that *value* reads."""
        recorded = self._checksums()
        found = []
        for name, now in self.read_sums(value).items():
            if not now:
                found.append(f"it reads {name}, which does not exist here")
            elif recorded.get(name, now) != now:
                found.append(f"{name} differs from the file that `runs.py finish` recorded")
        return found

    def problems(self, verifier: bool | None = None) -> list[str]:
        """Return why the numbers of the record are not shown to hold, or none.

        A setup record reports its done-condition and is not asked. *verifier* says whether a
        second agent must have filed each number; by default a reportable row needs it.
        """
        if self.record.kind == "setup":
            return []
        try:
            values = self.values()
        except RecomputeError as exc:
            return [str(exc)]
        found = []
        for value in values:
            reasons = [*self._files(value)]
            reasons += [self._run(value)] if not reasons else []
            found += [f"'{value.name}' of {self.where}: {r}" for r in reasons if r]
        needs = self.record.kind == "reportable" if verifier is None else verifier
        if needs and values and not found:
            found += self._unverified(values)
        return found

    def _unverified(self, values: list[Value]) -> list[str]:
        """Return each value that no verifier computed to the same number from the same files."""
        receipts = proof.Receipts(self.root).results(self.row, self.record.registration_hash())
        found = []
        for value in values:
            sums, reported = self.read_sums(value), value.reported
            said = [
                Decimal(r["values"][value.name])
                for r in receipts
                if value.name in r["values"]
                and all(r["reads"].get(name) == now for name, now in sums.items())
            ]
            if reported is not None and any(agrees(reported, other) for other in said):
                continue
            seen = "no `result-verifier` has computed it from the present files"
            if said:
                seen = f"a verifier computed {said[-1]}, and the record reports {value.stated}"
            found.append(f"'{value.name}' of {self.where}: {seen}")
        if found:
            found.append(
                "A reportable row needs each number from a second agent: start `result-verifier` "
                f"with the prompt of `python3 tools/recompute.py prompt {self.row}`. When the "
                "two numbers differ, find out which is wrong before anything is changed"
            )
        return found

    # -- the second agent ---------------------------------------------------------------

    def brief(self) -> str:
        """Return what the verifier is given: the registration and the files, never a number."""
        values = self.values()
        if not values:
            raise RecomputeError(f"{self.where} reports no number, so there is nothing to compute")
        ran = [
            f"  {run.id} ({run.state}): {run.result or run.purpose}"
            + (f" Evidence: {run.evidence}." if run.evidence else "")
            for run in self._runs()
            if run.step == self.row
        ]
        lines = [
            f"  {v.name}: {v.what or 'not described'}. Files: {', '.join(v.reads) or 'not stated'}"
            for v in values
        ]
        quoted = shlex.quote(str(self.root))
        given = " ".join(f'--value "{v.name}=<number>"' for v in values)
        parts = [
            f"You compute the reported values of row {self.row} in {self.root} a second time. "
            f"Start each command with `cd {quoted} &&`.",
            "The locked registration of the row:\n\n" + self.record.section("Registration").strip(),
            "The values, and the recorded output that each is computed from:\n" + "\n".join(lines),
            ("The runs of the row:\n" + "\n".join(ran)) if ran else "",
            f"Do not open {self.where}, docs/reports/ or docs/plan/handoffs/: they hold the "
            "author's numbers, and a number that you have seen is not computed a second time. "
            "Do not use the author's analysis code for the last step. Read the files and "
            "compute each value in your own way.",
            "File your numbers yourself, with as many digits as you can stand behind. No other "
            "record of them counts:\n\n"
            f"cd {quoted} && python3 tools/recompute.py file {self.row} {given} "
            '--how "<one sentence on how you computed them>"',
            "The command tells you nothing about the author's numbers. Your last message says "
            "what you computed and what you could not.",
        ]
        return "\n\n".join(part for part in parts if part)

    def file(self, given: list[str], how: str) -> str:
        """Write the receipt of the verifier's numbers and return what to say.

        Raises
        ------
        RecomputeError
            A value is not of the form ``name=number`` or is not in the table.
        proof.ProofError
            The call is not the verifier's own.
        """
        who = proof.Filing(self.root).take("result", proof.result_content(self.row, given))
        values = {v.name: v for v in self.values()}
        filed: dict[str, str] = {}
        for item in given:
            name, _, text = item.partition("=")
            if name.strip() not in values or not re.fullmatch(NUMBER, text.strip()):
                raise RecomputeError(
                    f"{item!r} is not `<name>=<number>` for a name of the table: "
                    + ", ".join(values)
                )
            filed[name.strip()] = text.strip()
        if not how.strip():
            raise RecomputeError("--how states in one sentence how the numbers were computed")
        reads: dict[str, str] = {}
        for name in filed:
            reads.update(self.read_sums(values[name]))
        proof.Receipts(self.root).add(
            "result",
            who,
            row=self.row,
            registration=self.record.registration_hash(),
            values=filed,
            reads=reads,
            how=" ".join(how.split()),
        )
        return (
            f"Filed {len(filed)} value(s) of row {self.row} in {proof.RECEIPTS}. The tool "
            "compares them with the record when the row ends."
        )


def prompt_for(root: Path, row: int) -> str:
    """Return the prompt that starts a verifier of *row* in the checkout *root*."""
    return PROMPT.format(row=row, folder=root, quoted=shlex.quote(str(root)))


def prompt_problem(prompt: str) -> str:
    """Return why *prompt* is not the one that ``prompt`` prints, or ``""``."""
    said = " ".join(prompt.split())
    named = PROMPT_PARTS.match(said)
    if named is None or not Path(named.group(2)).is_dir():
        return "it does not open with `Compute the reported values of row <n> in <the checkout>.`"
    try:
        root = proof.checkout(Path(named.group(2)))
    except proof.ProofError as exc:
        return str(exc)
    same = said == prompt_for(root, int(named.group(1)))
    return "" if same else "it holds other text than the printed prompt"


def main() -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=None, help="default: this checkout")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("check", "run the commands again and compare"),
        ("prompt", "the prompt that starts a verifier"),
        ("brief", "what the verifier computes"),
        ("file", "file the verifier's numbers; only its own call counts"),
    ):
        sub.add_parser(name, help=text).add_argument("row", type=int)
    filing = sub.choices["file"]
    filing.add_argument("--value", action="append", default=[], required=True)
    filing.add_argument("--how", required=True)
    args = parser.parse_args()
    try:
        reported = Reported(args.root or Path.cwd(), args.row)
        if args.command == "prompt":
            print(prompt_for(reported.root, args.row))
        elif args.command == "brief":
            print(reported.brief())
        elif args.command == "file":
            print(reported.file(args.value, args.how))
        else:
            problems = reported.problems()
            if problems:
                print("FAIL " + "\n  ".join(problems), file=sys.stderr)
                return 1
            count = len(reported.values()) if reported.record.kind != "setup" else 0
            print(f"{reported.where}: {count} reported value(s) hold.")
    except (RecomputeError, proof.ProofError) as exc:
        print(f"FAIL {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

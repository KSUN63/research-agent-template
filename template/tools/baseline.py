#!/usr/bin/env python3
"""Hold lint, format and type findings to a committed baseline that may only fall.

A folder that adopts the template usually has findings that the plain checks refuse, so CI
would fail on the first push and keep failing until every finding is fixed. This tool lets
CI pass from the first push without hiding anything: ``.baseline.json`` counts the findings
that existed when it was recorded, per file and per code, and a check fails on any count
that differs from it. A new finding fails. A count that falls also fails, until ``update``
writes the lower count back, so the baseline never holds room for a finding to return.
Known failing tests are held in the same file by ``tests/known_failures.py``.

Each gate reads the JSON output of its tool, never the text meant for people, because a
parser of text can count zero findings without notice when a new tool version changes the
wording. A tool that exits with a failure and lists no finding is refused for the same
reason. When ``.baseline.json`` is absent every count is zero, and the gates refuse every
finding, as the plain checks do.

Run it with the project interpreter, which has ruff and mypy: ``uv run python tools/baseline.py``.

Usage
-----
``uv run python tools/baseline.py check [paths ...] [--only lint,format,types]``
    Compare the findings with the baseline. With paths, compare only those files; pre-commit
    passes the staged files. Used by CI and pre-commit.
``uv run python tools/baseline.py update``
    Write back the counts that fell. Refuses, and writes nothing, when any count rose.
``uv run python tools/baseline.py init [--failing-tests <file>]``
    Record the first baseline. Refuses when ``.baseline.json`` exists. The file of failing
    tests is written by ``pytest --known-failures-out <file>``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
BASELINE_NAME = ".baseline.json"
SECTIONS = ("lint", "format", "types", "tests")
UPDATE_HINT = "Run `uv run python tools/baseline.py update` and commit .baseline.json."

Counts = dict[str, dict[str, int]]


class BaselineError(Exception):
    """A tool could not be read, or ``.baseline.json`` is malformed."""


@dataclass(frozen=True)
class Finding:
    """One finding of one tool, at a path relative to the repository root."""

    path: str
    code: str
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.code} {self.message}"


def count(findings: list[Finding]) -> Counts:
    """Count the findings per file and per code."""
    counts: Counts = {}
    for finding in findings:
        per_file = counts.setdefault(finding.path, {})
        per_file[finding.code] = per_file.get(finding.code, 0) + 1
    return counts


class Gate:
    """One checking tool whose JSON output is counted against the baseline."""

    name = ""
    takes_paths = True

    def __init__(self, root: Path) -> None:
        self.root = root

    def command(self, paths: list[str]) -> list[str]:
        """Return the command that prints the findings as JSON."""
        raise NotImplementedError

    def parse(self, stdout: str) -> list[Finding]:
        """Read the findings from the tool's JSON output."""
        raise NotImplementedError

    def relative(self, path: str) -> str:
        """Return ``path`` relative to the repository root, with forward slashes."""
        absolute = os.path.abspath(os.path.join(self.root, path))
        return Path(os.path.relpath(absolute, self.root)).as_posix()

    def run(self, paths: list[str]) -> list[Finding]:
        """Run the tool and return its findings.

        Raises
        ------
        BaselineError
            When the tool does not run, prints output that is not the expected JSON, or
            exits with a status that disagrees with the findings it listed.
        """
        command = self.command(paths if self.takes_paths else [])
        try:
            done = subprocess.run(
                command, cwd=self.root, capture_output=True, text=True, check=False
            )
        except OSError as error:
            raise BaselineError(f"{self.name}: {command[0]} could not run: {error}") from error
        detail = (done.stderr or done.stdout).strip()[:800]
        if done.returncode not in (0, 1):
            raise BaselineError(
                f"{self.name}: `{' '.join(command[2:])}` exited {done.returncode}, so its "
                f"findings are unknown. Is it installed in this interpreter?\n{detail}"
            )
        findings = self.parse(done.stdout)
        if done.returncode == 1 and not findings:
            raise BaselineError(
                f"{self.name}: the tool reported a failure and listed no finding. Its output "
                f"format may have changed, so nothing was counted.\n{detail}"
            )
        if done.returncode == 0 and findings:
            raise BaselineError(
                f"{self.name}: the tool reported success and listed {len(findings)} findings"
            )
        return findings


class RuffLint(Gate):
    """``ruff check``, counted per file and per rule code."""

    name = "lint"

    def command(self, paths: list[str]) -> list[str]:
        """Return the ruff command; ``--no-fix`` keeps a project's ``fix = true`` inert."""
        options = ["--no-fix", "--output-format", "json", "--force-exclude"]
        return [sys.executable, "-m", "ruff", "check", *options, *(paths or ["."])]

    def parse(self, stdout: str) -> list[Finding]:
        """Read ruff's JSON list of diagnostics."""
        items = load_json_list(self.name, stdout)
        return [
            Finding(
                self.relative(str(item["filename"])),
                str(item.get("code") or item.get("name") or "none"),
                int((item.get("location") or {}).get("row") or 0),
                str(item.get("message", "")),
            )
            for item in items
        ]


class RuffFormat(RuffLint):
    """``ruff format --check``, counted once per file that would be reformatted."""

    name = "format"

    def command(self, paths: list[str]) -> list[str]:
        """Return the ruff format command, which has JSON output from ruff 0.14."""
        options = ["--check", "--output-format", "json", "--force-exclude"]
        return [sys.executable, "-m", "ruff", "format", *options, *(paths or ["."])]

    def parse(self, stdout: str) -> list[Finding]:
        """Keep one finding per file, because the number of hunks depends on the version."""
        first: dict[str, Finding] = {}
        for finding in super().parse(stdout):
            first.setdefault(finding.path, Finding(finding.path, "unformatted", 0, "unformatted"))
        return list(first.values())


class Mypy(Gate):
    """``mypy`` over the files that its configuration names, counted per error code."""

    name = "types"
    takes_paths = False

    def command(self, paths: list[str]) -> list[str]:
        """Return the mypy command with one JSON object per line (mypy 1.11 and later)."""
        return [sys.executable, "-m", "mypy", "--output", "json"]

    def parse(self, stdout: str) -> list[Finding]:
        """Read one JSON object per line, and count errors only; notes explain errors."""
        findings: list[Finding] = []
        for number, line in enumerate(stdout.splitlines(), 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as error:
                raise BaselineError(
                    f"types: line {number} of mypy's output is not JSON: {line[:200]}"
                ) from error
            if not isinstance(item, dict) or "file" not in item:
                raise BaselineError(f"types: line {number} of mypy's output has no file")
            if item.get("severity") == "error":
                findings.append(
                    Finding(
                        self.relative(str(item["file"])),
                        str(item.get("code") or "none"),
                        int(item.get("line") or 0),
                        str(item.get("message", "")),
                    )
                )
        return findings


GATES: dict[str, type[Gate]] = {"lint": RuffLint, "format": RuffFormat, "types": Mypy}


def load_json_list(name: str, stdout: str) -> list[dict[str, Any]]:
    """Parse a JSON list of objects, or raise with the gate's name."""
    try:
        items = json.loads(stdout or "[]")
    except json.JSONDecodeError as error:
        raise BaselineError(f"{name}: the output is not JSON: {stdout[:200]}") from error
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise BaselineError(f"{name}: the output is not a JSON list of findings")
    if not all("filename" in item for item in items):
        raise BaselineError(f"{name}: a finding in the output has no filename")
    return items


class Baseline:
    """The committed file ``.baseline.json``: counts per gate, and known failing tests."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.counts: dict[str, Counts] = {gate: {} for gate in GATES}
        self.tests: dict[str, str] = {}
        if path.exists():
            self._read()

    def _read(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise BaselineError(f"{self.path.name} cannot be read: {error}") from error
        if not isinstance(data, dict):
            raise BaselineError(f"{self.path.name} must hold a JSON object")
        unknown = sorted(set(data) - set(SECTIONS))
        if unknown:
            raise BaselineError(f"{self.path.name} has unknown sections: {', '.join(unknown)}")
        for gate in GATES:
            self.counts[gate] = self._read_counts(gate, data.get(gate, {}))
        tests = data.get("tests", {})
        if not isinstance(tests, dict) or not all(
            isinstance(reason, str) and reason.strip() for reason in tests.values()
        ):
            raise BaselineError(f"{self.path.name}: each known failing test needs a reason")
        self.tests = tests

    def _read_counts(self, gate: str, section: object) -> Counts:
        if not isinstance(section, dict):
            raise BaselineError(f"{self.path.name}: section {gate} must be an object")
        for path, codes in section.items():
            if not isinstance(codes, dict) or not codes:
                raise BaselineError(f"{self.path.name}: {gate} {path} lists no code")
            if not all(type(n) is int and n > 0 for n in codes.values()):
                raise BaselineError(f"{self.path.name}: {gate} {path} has a count below one")
        return {str(path): dict(codes) for path, codes in section.items()}

    def save(self) -> None:
        """Write the file with sorted keys, so that its diff shows only what changed."""
        data: dict[str, object] = {gate: self.counts[gate] for gate in GATES}
        data["tests"] = self.tests
        text = json.dumps(data, indent=2, sort_keys=True)
        self.path.write_text(text + "\n", encoding="utf-8")


@dataclass
class Comparison:
    """The difference between the counted findings and the baseline of one gate."""

    gate: str
    rises: list[tuple[str, str, int, int]]
    falls: list[tuple[str, str, int, int]]


def in_scope(path: str, scope: set[str]) -> bool:
    """Return whether ``path`` is a file of ``scope`` or lies in one of its folders."""
    return any(s in (".", path) or path.startswith(s.rstrip("/") + "/") for s in scope)


def compare(gate: str, base: Counts, now: Counts, paths: set[str] | None) -> Comparison:
    """Compare two counts, over ``paths`` only when it is given."""
    keys = {(p, c) for counts in (base, now) for p, codes in counts.items() for c in codes}
    if paths is not None:
        keys = {(p, c) for p, c in keys if in_scope(p, paths)}
    rises: list[tuple[str, str, int, int]] = []
    falls: list[tuple[str, str, int, int]] = []
    for path, code in sorted(keys):
        old = base.get(path, {}).get(code, 0)
        new = now.get(path, {}).get(code, 0)
        if new > old:
            rises.append((path, code, old, new))
        elif new < old:
            falls.append((path, code, old, new))
    return Comparison(gate, rises, falls)


class BaselineTool:
    """The commands ``check``, ``update`` and ``init``."""

    def __init__(self, root: Path, gates: list[str]) -> None:
        self.root = root
        self.gates = gates
        self.baseline = Baseline(root / BASELINE_NAME)

    def findings(self, paths: list[str]) -> dict[str, list[Finding]]:
        """Run every selected gate."""
        return {gate: GATES[gate](self.root).run(paths) for gate in self.gates}

    def check(self, paths: list[str]) -> int:
        """Print each difference from the baseline; return 1 when there is one."""
        scope = {Path(os.path.relpath(self.root / p, self.root)).as_posix() for p in paths}
        failed = False
        for gate, found in self.findings(paths).items():
            result = compare(gate, self.baseline.counts[gate], count(found), scope or None)
            listed = sum(n for codes in self.baseline.counts[gate].values() for n in codes.values())
            print(f"{gate}: {len(found)} findings, {listed} in the baseline")
            for path, code, old, new in result.rises:
                failed = True
                print(f"  FAIL {path} {code}: {new}, baseline {old}", file=sys.stderr)
                for finding in found:
                    if finding.path == path and finding.code == code:
                        print(f"    {finding}", file=sys.stderr)
            for path, code, old, new in result.falls:
                failed = True
                print(
                    f"  FAIL {path} {code}: fell from {old} to {new}. {UPDATE_HINT}",
                    file=sys.stderr,
                )
        return 1 if failed else 0

    def update(self) -> int:
        """Write back the counts that fell; refuse when any count rose."""
        if not self.baseline.path.exists():
            print(f"FAIL {BASELINE_NAME} does not exist; record it with `init`", file=sys.stderr)
            return 1
        results: dict[str, tuple[Comparison, list[Finding]]] = {}
        for gate, found in self.findings([]).items():
            results[gate] = (compare(gate, self.baseline.counts[gate], count(found), None), found)
        rises = [(gate, r) for gate, (result, _) in results.items() for r in result.rises]
        for gate, (path, code, old, new) in rises:
            print(f"  FAIL {gate} {path} {code}: rose from {old} to {new}", file=sys.stderr)
        if rises:
            print("Nothing was written: the baseline only falls. Fix the new findings.")
            return 1
        fell = 0
        for gate, (result, found) in results.items():
            fell += len(result.falls)
            self.baseline.counts[gate] = count(found)
        self.baseline.save()
        print(f"{fell} counts fell and were written to {BASELINE_NAME}")
        return 0

    def init(self, failing_tests: Path | None) -> int:
        """Record the first baseline."""
        if self.baseline.path.exists():
            print(
                f"FAIL {BASELINE_NAME} exists. A baseline is recorded once; `update` lowers it.",
                file=sys.stderr,
            )
            return 1
        for gate, found in self.findings([]).items():
            self.baseline.counts[gate] = count(found)
            print(f"{gate}: {len(found)} findings in {len(count(found))} files recorded")
        if failing_tests is not None:
            today = datetime.date.today().isoformat()
            reason = f"failing when the baseline was recorded on {today}; cause not-verified"
            self.baseline.tests = {node: reason for node in read_failing_tests(failing_tests)}
            print(f"tests: {len(self.baseline.tests)} known failing tests recorded")
        self.baseline.save()
        return 0


def read_failing_tests(path: Path) -> list[str]:
    """Read the node ids that ``pytest --known-failures-out`` wrote."""
    try:
        nodes = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BaselineError(f"{path} cannot be read: {error}") from error
    if not isinstance(nodes, list) or not all(isinstance(n, str) and "::" in n for n in nodes):
        raise BaselineError(f"{path} must hold a JSON list of pytest node ids")
    return sorted(set(nodes))


def main() -> int:
    """Parse the command line and run one command."""
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--only", default=",".join(GATES), help="comma-separated gates")
    sub = ap.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="compare the findings with the baseline")
    check.add_argument("paths", nargs="*")
    sub.add_parser("update", help="write back the counts that fell")
    init = sub.add_parser("init", help="record the first baseline")
    init.add_argument("--failing-tests", type=Path)
    args = ap.parse_args()

    gates = [g.strip() for g in args.only.split(",") if g.strip()]
    unknown = [g for g in gates if g not in GATES]
    if unknown or not gates:
        ap.error(f"--only takes {', '.join(GATES)}; got {args.only!r}")
    try:
        tool = BaselineTool(args.root.resolve(), gates)
        if args.command == "check":
            return tool.check(args.paths)
        if args.command == "update":
            return tool.update()
        return tool.init(args.failing_tests)
    except BaselineError as error:
        print(f"FAIL {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

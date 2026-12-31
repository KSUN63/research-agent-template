#!/usr/bin/env python3
"""The runs of each step: what was planned, what is running, and what it cost.

A run is a piece of work that spends computing time, money or a shared machine, such as a
simulation, a training run, a sweep, a benchmark or a data-processing job. It belongs to one
step of ``docs/plan/PLAN.md``, and it is registered before it starts. The research map draws
every run under its step (``tools/notebook.py``), so the user can see the work that a step
consists of. A quick check of the code, an edit or a search is not a run.

``memory/runs.jsonl`` is the record: one JSON object per line, append-only, tracked in git.
It holds no account, no partition and no host name (``memory-and-data.md`` 6.8). The results
themselves stay under ``runs/``, and this record holds their path.

Standard library only, because the tools run under the system ``python3``.

Usage
-----
``python3 tools/runs.py plan "Time the baseline" --step 3 --where "here" --cost "30 minutes"``
    Register a run before it starts. A cost is a number or a range with a unit, such as
    ``4 GPU-hours`` or ``12 USD``, or ``not-verified`` when nobody can estimate it.
``python3 tools/runs.py start R1 [--by "agent 7"] [--job 1234]``
    The run starts now. Commit the record before the run begins. ``--job`` is the id of its
    Slurm job, which ``finish`` then asks the scheduler about.
``python3 tools/runs.py finish R1 --outcome done --cost "25 minutes" --result "..." --evidence LOG``
    The run ended: ``done``, ``failed`` or ``stopped``. A second ``finish`` corrects the first.
    The evidence is a file or a folder that exists, or ``not-verified``. For a run with a job
    id the tool reads the end state from the scheduler (``tools/scheduler.py``), records it, and
    refuses ``done`` for a job that did not complete.
``python3 tools/runs.py drop R1 --reason "..."``
    A planned run will not happen.
``python3 tools/runs.py list``
    Every run with its state, and what the runs cost together.
``python3 tools/runs.py check [--base REF]``
    Check the format, and with ``--base`` that no line present at REF was changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import scheduler

LOG_PATH = Path("memory") / "runs.jsonl"
UNKNOWN = "not-verified"
OUTCOMES = ("done", "failed", "stopped")
COMMON = ("id", "kind", "recorded_at")
REQUIRED = {
    "plan": (*COMMON, "step", "purpose", "where", "cost"),
    "start": (*COMMON, "by"),
    "finish": (*COMMON, "outcome", "cost", "result", "evidence"),
    "drop": (*COMMON, "reason"),
}
# The states in which each event may follow. A finished run accepts a second ``finish``,
# because a line is never edited and a wrong result has to be corrected by a later one.
ALLOWED = {"start": ("planned",), "finish": ("running", *OUTCOMES), "drop": ("planned",)}
# What an event may hold beside its required fields. The tool writes these itself: the job of
# a run, how the scheduler says that job ended, and a checksum of the evidence file.
OPTIONAL = {"start": ("job",), "finish": ("end_state", "evidence_sha256")}
ID_PATTERN = re.compile(r"^R([1-9][0-9]*)$")
STEP_PATTERN = re.compile(r"^(0|[1-9][0-9]*)$")
NUMBER = r"\d+(?:\.\d+)?"
COST = re.compile(rf"^({NUMBER})(?:\s*-\s*({NUMBER}))?\s+(\S.*)$")
UNITS = {"min": "minutes", "minute": "minutes", "h": "hours", "hour": "hours", "day": "days"}


class RunsError(Exception):
    """The record cannot be read, or a requested change is not valid."""


@dataclass
class Run:
    """The present state of one run, derived from its events."""

    id: str
    step: int
    purpose: str
    where: str
    estimate: str
    state: str = "planned"
    by: str = ""
    started: str = ""
    ended: str = ""
    cost: str = ""
    result: str = ""
    evidence: str = ""
    job: str = ""
    end_state: str = ""
    evidence_sha256: str = ""

    def line(self) -> str:
        """Return the run as one line of text."""
        cost = f"cost {self.cost}, estimated {self.estimate}" if self.cost else self.estimate
        job = f"; job {self.job}" + (f" ended {self.end_state}" if self.end_state else "")
        where = f"{self.where}; {cost}{job if self.job else ''}"
        return f"{self.id} ({self.state}) step {self.step}: {self.purpose} [{where}]"


def total(costs: list[str]) -> str:
    """Return the sum of *costs* for each unit, and how many of them are not known."""
    sums: dict[str, list[float]] = {}
    unknown = 0
    for cost in costs:
        match = COST.match(cost)
        if match is None:
            unknown += 1
            continue
        low, high, unit = match.group(1), match.group(2) or match.group(1), match.group(3)
        pair = sums.setdefault(UNITS.get(unit, unit), [0.0, 0.0])
        pair[0] += float(low)
        pair[1] += float(high)
    parts = [
        f"{low:g} {unit.removesuffix('s') if low == 1 else unit}"
        if low == high
        else f"{low:g}-{high:g} {unit}"
        for unit, (low, high) in sums.items()
    ]
    if unknown:
        parts.append(f"{unknown} of unknown cost")
    return ", ".join(parts) or "nothing"


class RunLog:
    """The record ``memory/runs.jsonl`` and the runs derived from it."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / LOG_PATH
        self.events: list[Any] = []
        if not self.path.is_file():
            return
        for number, raw in enumerate(self.path.read_text(encoding="utf-8").splitlines(), start=1):
            if not raw.strip():
                continue
            try:
                self.events.append(json.loads(raw))
            except json.JSONDecodeError as exc:
                raise RunsError(f"{LOG_PATH} line {number} is not JSON: {exc}") from exc

    def problems(self) -> list[str]:
        """Return every rule that the record breaks, as complete sentences."""
        found: list[str] = []
        states: dict[str, str] = {}
        for number, event in enumerate(self.events, start=1):
            where = f"{LOG_PATH} event {number}"
            fields = self._field_problems(where, event)
            if fields:
                found.extend(fields)
                continue
            run_id, kind = event["id"], event["kind"]
            if kind == "plan":
                if run_id in states:
                    found.append(f"{where} registers the run {run_id} a second time.")
                states[run_id] = "planned"
            elif run_id not in states:
                found.append(f"{where} refers to {run_id}, which no earlier event registers.")
            elif states[run_id] not in ALLOWED[kind]:
                found.append(f"{where} cannot {kind} {run_id}, which is {states[run_id]}.")
            else:
                after = {"start": "running", "drop": "dropped"}
                states[run_id] = after.get(kind) or event["outcome"]
        return found

    @staticmethod
    def _field_problems(where: str, event: Any) -> list[str]:
        """Return what is wrong with the fields of one event."""
        if not isinstance(event, dict):
            return [f"{where} is not a JSON object."]
        kind = event.get("kind")
        if kind not in REQUIRED:
            return [f"{where} has the kind {kind!r}, not one of {', '.join(REQUIRED)}."]
        found = [
            f"{where} ({kind}) needs a non-empty '{key}'."
            for key in REQUIRED[kind]
            if not isinstance(event.get(key), str) or not event[key].strip()
        ]
        known = (*REQUIRED[kind], *OPTIONAL.get(kind, ()))
        found += [f"{where} has the unknown field '{key}'." for key in event if key not in known]
        found += [
            f"{where} ({kind}) holds '{key}', which is not text."
            for key in OPTIONAL.get(kind, ())
            if key in event and not isinstance(event[key], str)
        ]
        if found:
            return found
        if not ID_PATTERN.match(event["id"]):
            found.append(f"{where} has the id {event['id']!r}, not of the form R1, R2.")
        if kind == "plan" and not STEP_PATTERN.match(event["step"]):
            found.append(f"{where} names the step {event['step']!r}, not a row number of the plan.")
        if kind == "finish" and event["outcome"] not in OUTCOMES:
            found.append(
                f"{where} has the outcome {event['outcome']!r}, not one of {', '.join(OUTCOMES)}."
            )
        if "cost" in event and event["cost"] != UNKNOWN and not COST.match(event["cost"]):
            found.append(
                f"{where} has the cost {event['cost']!r}, not a number or a range with a unit, "
                f"such as '20-30 minutes', and not '{UNKNOWN}'."
            )
        return found

    def runs(self) -> list[Run]:
        """Return the present state of every run, in the order they were registered.

        Raises
        ------
        RunsError
            The record breaks a rule of ``problems``.
        """
        problems = self.problems()
        if problems:
            raise RunsError(" ".join(problems))
        found: dict[str, Run] = {}
        for event in self.events:
            kind = event["kind"]
            if kind == "plan":
                found[event["id"]] = Run(
                    event["id"],
                    int(event["step"]),
                    event["purpose"],
                    event["where"],
                    event["cost"],
                )
                continue
            run = found[event["id"]]
            if kind == "start":
                run.state, run.by, run.started = "running", event["by"], event["recorded_at"]
                run.job = event.get("job", "")
            elif kind == "finish":
                run.state, run.cost = event["outcome"], event["cost"]
                run.result, run.evidence = event["result"], event["evidence"]
                run.end_state = event.get("end_state", "")
                run.evidence_sha256 = event.get("evidence_sha256", "")
                run.ended = run.ended or event["recorded_at"]
            else:
                run.state, run.result = "dropped", event["reason"]
        return list(found.values())

    def last_entry(self) -> str:
        """Return the time of the most recent event, or ``""`` when there is none."""
        return max((str(event["recorded_at"]) for event in self.events), default="")

    def effort(self) -> str:
        """Return what the runs cost and what they were estimated to cost, in one sentence."""
        runs = [run for run in self.runs() if run.state != "dropped"]
        if not runs:
            return "No run is registered."
        ended = [run for run in runs if run.cost]
        return (
            f"{len(ended)} of {len(runs)} runs have ended and used "
            f"{total([run.cost for run in ended])}; the estimate for all {len(runs)} was "
            f"{total([run.estimate for run in runs])}."
        )

    def find(self, run_id: str) -> Run:
        """Return the run *run_id*, or raise ``RunsError``."""
        for run in self.runs():
            if run.id == run_id:
                return run
        raise RunsError(f"{LOG_PATH} registers no run {run_id}.")

    def record(self, kind: str, run_id: str = "", **fields: str) -> Run:
        """Append one event and return the run as it is afterwards."""
        runs = self.runs()
        if kind == "plan":
            run_id = f"R{max((int(run.id[1:]) for run in runs), default=0) + 1}"
        event = {
            "id": run_id,
            "kind": kind,
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **{key: value.strip() for key, value in fields.items()},
        }
        self.events.append(event)
        problems = self.problems()
        if problems:
            self.events.pop()
            raise RunsError(" ".join(problems))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        return self.find(run_id)

    def start(self, run_id: str, by: str, job: str = "") -> Run:
        """Record the start of a run, with the id of its Slurm job when it has one."""
        if job and not scheduler.JOB_ID.match(job):
            raise RunsError(f"{job!r} is not a Slurm job id.")
        return self.record("start", run_id, by=by, **({"job": job} if job else {}))

    def finish(self, run_id: str, outcome: str, cost: str, result: str, evidence: str) -> Run:
        """Record the end of a run, with what the tool itself can read about it.

        The agent that ran the work states the outcome. Two facts are not taken from it: that
        the evidence exists, and how the scheduler says the job ended.

        Raises
        ------
        RunsError
            The evidence names nothing that exists, the job has not ended, or the outcome is
            ``done`` for a job that the scheduler reports as not completed.
        """
        read = {**self._evidence(evidence), **self._job_end(self.find(run_id), outcome)}
        said = {"outcome": outcome, "cost": cost, "result": result, "evidence": evidence}
        return self.record("finish", run_id, **said, **read)

    def _evidence(self, evidence: str) -> dict[str, str]:
        """Return the checksum of an evidence file; refuse evidence that does not exist."""
        if evidence.strip() == UNKNOWN:
            return {}
        path = self.root / evidence.strip()
        if not evidence.strip() or not path.exists():
            raise RunsError(
                f"The evidence {evidence!r} names no file or folder that exists below "
                f"{self.root}. Give the path of the output or the log of the run, or '{UNKNOWN}'."
            )
        if not path.is_file():
            return {}
        return {"evidence_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    @staticmethod
    def _job_end(run: Run, outcome: str) -> dict[str, str]:
        """Return how the scheduler says the job of *run* ended; refuse what contradicts it."""
        if not run.job:
            return {}
        end = scheduler.Slurm().end(run.job)
        said = end.text()
        said = said[0].upper() + said[1:]
        if end.state and not end.known:
            raise RunsError(f"{said}. Finish the run once the job is over.")
        if outcome == "done" and end.known and not end.completed:
            raise RunsError(
                f"{said}, so the outcome of {run.id} is `failed` or `stopped`, and not `done`. "
                "What such a job left behind is not recorded as a result."
            )
        return {"end_state": end.stated if end.known else UNKNOWN}

    def changed_since(self, base: str) -> str | None:
        """Return a reason when a line present at *base* was changed or removed."""
        try:
            done = subprocess.run(
                ["git", "show", f"{base}:{LOG_PATH.as_posix()}"],
                cwd=self.root,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"git could not read {LOG_PATH} at {base}: {exc}"
        if done.returncode != 0:
            return None
        now = self.path.read_text(encoding="utf-8") if self.path.is_file() else ""
        if not now.startswith(done.stdout):
            return f"A line of {LOG_PATH} that exists at {base} was changed or removed."
        return None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="register a run before it starts")
    plan.add_argument("purpose", help="what the run is for, in plain words")
    plan.add_argument("--step", required=True, help="the row of the plan that it serves")
    plan.add_argument("--where", required=True, help="such as 'this computer' or 'the cluster'")
    plan.add_argument("--cost", required=True, help=f"an estimate with a unit, or {UNKNOWN}")
    start = sub.add_parser("start", help="the run starts now")
    start.add_argument("--by", default="this session", help="the session or agent")
    start.add_argument("--job", default="", help="the id of its Slurm job, when it has one")
    finish = sub.add_parser("finish", help="the run ended, or an earlier finish was wrong")
    finish.add_argument("--outcome", required=True, choices=OUTCOMES)
    finish.add_argument("--cost", required=True, help=f"what it used, or {UNKNOWN}")
    finish.add_argument("--result", required=True, help="what was observed, in one sentence")
    finish.add_argument("--evidence", required=True, help=f"a path that exists, or {UNKNOWN}")
    drop = sub.add_parser("drop", help="a planned run will not happen")
    drop.add_argument("--reason", required=True)
    for command in (start, finish, drop):
        command.add_argument("id")
    sub.add_parser("list", help="every run with its state")
    sub.add_parser("check", help="check the format").add_argument("--base", default="")
    return parser


def _check(log: RunLog, base: str) -> int:
    problems = log.problems()
    changed = log.changed_since(base) if base else None
    problems += [changed] if changed else []
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print(f"{LOG_PATH}: {len(log.events)} events, format correct.")
    return 0


def main() -> int:
    """Run the command line."""
    args = vars(_parser().parse_args())
    command = args.pop("command")
    try:
        log = RunLog(args.pop("root"))
        if command == "check":
            return _check(log, args["base"])
        if command == "list":
            for run in log.runs():
                print(run.line())
            print(log.effort())
            return 0
        if command in ("start", "finish"):
            run = getattr(log, command)(args.pop("id"), **args)
        else:
            run = log.record(command, args.pop("id", ""), **args)
        print(run.line())
        if command == "start":
            print(
                f"Commit {LOG_PATH} before the run begins: a result that is produced while the "
                "repository has uncommitted changes is not reportable (6.7)."
            )
    except RunsError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

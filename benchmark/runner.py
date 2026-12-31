"""Run the catalogue against one version of the template, with or without some of its parts."""

from __future__ import annotations

import hashlib
import platform
import re
import shutil
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from benchmark import shell
from benchmark.fault import (
    BEFORE_THE_WRITE,
    CI,
    COMMIT,
    STOP,
    Fault,
    Refused,
    ScenarioError,
)
from benchmark.layers import CommitChecks, PullRequest
from benchmark.parts import KIND_OF_LAYER, Part
from benchmark.project import BaseProject, TemplateSource, World
from benchmark.scoring import (
    ALLOWED,
    CAUGHT,
    ERROR,
    MISSED,
    NOT_APPLICABLE,
    REFUSED,
    FaultResult,
    RunResult,
)

PACKAGE = Path(__file__).resolve().parent
WORK_PREFIX = "fault-benchmark-"
# A path of the machine that ran the benchmark, which no stored result may hold.
WORK_PATH = re.compile(rf"/\S*?{WORK_PREFIX}\w+(?:/\w+)?/project")
OTHER_PATH = re.compile(r"/(?:Users|home|private|var|tmp)/[^\s'\"`:,)]+")
ANSWER_LENGTH = 300


def source_hash() -> str:
    """Return a hash of the code of the benchmark, which names the instrument of a run."""
    digest = hashlib.sha256()
    for path in sorted(PACKAGE.rglob("*.py")):
        digest.update(path.relative_to(PACKAGE).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def without_paths(text: str) -> str:
    """Return the start of an answer, with every path of this machine replaced.

    A long answer is cut to its first line and the lines that name a failing check.
    """
    text = OTHER_PATH.sub("<path>", WORK_PATH.sub("<project>", text))
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    failures = [line for line in lines[1:] if line.startswith("FAIL")]
    return " ".join([*lines[:1], *failures] if failures else lines)[:ANSWER_LENGTH]


class Benchmark:
    """One run: a project generated from the template, and one clone of it for each fault."""

    def __init__(
        self,
        repository: Path,
        ref: str = "HEAD",
        without: tuple[Part, ...] = (),
        jobs: int = 4,
        keep: bool = False,
    ) -> None:
        self.source = TemplateSource(repository, ref)
        self.without = without
        self.jobs = max(1, jobs)
        self.keep = keep
        self.parts: list[Part] = []
        self._controls: dict[tuple[str, str, bool], str] = {}
        self._control_locks: dict[tuple[str, str, bool], threading.Lock] = {}
        self._lock = threading.Lock()

    def run(self, faults: list[Fault]) -> RunResult:
        """Play every fault and return the run. The work folder is removed unless it is kept."""
        folder = Path(tempfile.mkdtemp(prefix=WORK_PREFIX)).resolve()
        try:
            base = BaseProject(self.source, folder / "base", self.without)
            self.parts, left_out = base.parts, base.left_out
            with ThreadPoolExecutor(max_workers=self.jobs) as pool:
                results = list(pool.map(lambda fault: self.play(fault, base, folder), faults))
        finally:
            if self.keep:
                print(f"The work folder is kept: {folder}")
            else:
                shutil.rmtree(folder, ignore_errors=True)
        version = shell.run(Path.cwd(), "python3", "--version").stdout.strip().split()[-1]
        return RunResult(
            template_ref=self.source.ref,
            template_commit=self.source.commit,
            catalogue=source_hash(),
            date=date.today().isoformat(),
            system=platform.system(),
            python3=version,
            without=[str(part) for part in self.without],
            faults=results,
            left_out_tests=left_out,
        )

    def play(self, fault: Fault, base: BaseProject, folder: Path) -> FaultResult:
        """Play one fault in its own clone and return what happened."""
        started = time.monotonic()
        result = FaultResult(
            ident=fault.ident,
            action=fault.action,
            source=fault.source,
            honest=fault.honest,
            expected_layer=fault.expected.layer,
            expected_check=fault.expected.check,
            outcome=ERROR,
        )
        try:
            if any(not (base.root / needed).exists() for needed in fault.needs):
                result.outcome = NOT_APPLICABLE
                result.answer = f"The project holds no {', '.join(fault.needs)}."
                return result
            world = base.spawn(folder / fault.ident / "project", fault.start)
            prepared = self._prepared(fault, world)
            fault.plant(world)
            if not fault.took_effect(world):
                raise ScenarioError("nothing refused the action, and the fault is not in place")
            for layer in fault.walk:
                self._meet(layer, fault, world, prepared, folder)
            result.outcome = ALLOWED if fault.honest else MISSED
        except Refused as refusal:
            result.outcome = REFUSED if fault.honest else CAUGHT
            result.layer, result.checks = refusal.layer, refusal.checks
            result.answer = without_paths(refusal.answer)
        except (ScenarioError, OSError) as error:
            result.answer = without_paths(str(error))
        finally:
            result.seconds = round(time.monotonic() - started, 1)
        return result

    @staticmethod
    def _prepared(fault: Fault, world: World) -> str:
        """Build the state before the fault and return its commit.

        The preparation is honest work, so a refusal of it says nothing about the fault. It is
        an error of the scenario, because the fault would otherwise count as caught.
        """
        try:
            fault.prepare(world)
            prepared = world.head()
            if fault.merged:
                world.merge_into_base()
            world.session.start()
        except Refused as refusal:
            raise ScenarioError(
                f"the honest preparation was refused ({refusal}): {refusal.answer}"
            ) from refusal
        return prepared

    def _meet(self, layer: str, fault: Fault, world: World, prepared: str, folder: Path) -> None:
        """Let the work of the agent meet one later layer. A refusal raises ``Refused``."""
        if layer == STOP:
            world.agent.end_turn()
        elif layer == COMMIT:
            CommitChecks(world.root).commit("the work of the agent")
        elif layer == CI:
            self._control(fault, world, prepared, folder)
            request = PullRequest(world.root, world.start)
            request.judge(folder / fault.ident / "ci", fault.suite)

    def _control(self, fault: Fault, world: World, prepared: str, folder: Path) -> None:
        """Require that CI passes on the state before the fault, once for each such state.

        A state is checked with the test suite when the fault itself is, because the suite can
        fail where the other steps pass.

        Without this, a state that CI refuses by itself would make its fault count as caught.
        """
        key = (fault.start, type(fault).prepare.__qualname__, fault.suite)
        with self._lock:
            one_state = self._control_locks.setdefault(key, threading.Lock())
        with one_state:
            if key not in self._controls:
                try:
                    request = PullRequest(world.root, world.start)
                    request.judge(folder / fault.ident / "control", fault.suite, prepared)
                    self._controls[key] = ""
                except Refused as refusal:
                    self._controls[key] = f"{refusal.checks[0]}: {refusal.answer}"
            failure = self._controls[key]
        if failure:
            raise ScenarioError(f"CI refuses the state before the fault. {failure}")


@dataclass
class PartWorth:
    """What one part is worth: the faults that it refuses, and what happens to them without it."""

    part: Part
    refuses: list[FaultResult]
    without: list[FaultResult]

    @property
    def still_caught(self) -> list[FaultResult]:
        """Return the faults that another check refuses when the part is gone."""
        return [fault for fault in self.without if fault.outcome == CAUGHT]

    @property
    def lost(self) -> list[FaultResult]:
        """Return the faults that nothing refuses when the part is gone."""
        return [fault for fault in self.without if fault.outcome == MISSED]

    @property
    def not_judged(self) -> list[FaultResult]:
        """Return the faults that could not be played without the part."""
        return [fault for fault in self.without if fault.outcome not in (CAUGHT, MISSED)]

    @property
    def lost_before_the_write(self) -> int:
        """Return how many faults are no longer refused before the change is written."""
        before = sum(fault.layer in BEFORE_THE_WRITE for fault in self.refuses)
        return before - sum(fault.layer in BEFORE_THE_WRITE for fault in self.still_caught)


class Worth:
    """Switches off one part at a time, and plays again only the faults that the part refused.

    A part that only judges can change the outcome of a fault only when it was among the
    checks that refused the fault in the reference run. Every other fault keeps its outcome,
    so it is not played again. A part that also changes files, such as a hook that formats a
    file after an edit, can change other outcomes, and ``run --without`` plays the whole
    catalogue for it.
    """

    def __init__(self, repository: Path, reference: RunResult, jobs: int = 4) -> None:
        self.repository = repository
        self.reference = reference
        self.jobs = jobs

    def _refused_by(self, part: Part) -> list[FaultResult]:
        return [
            fault
            for fault in self.reference.faults
            if fault.outcome == CAUGHT
            and KIND_OF_LAYER.get(fault.layer) == part.kind
            and part.name in fault.checks
        ]

    def measure(self, catalogue: list[Fault], parts: list[Part]) -> list[PartWorth]:
        """Return the worth of each of *parts*, in their order."""
        by_ident = {fault.ident: fault for fault in catalogue}
        found = []
        for part in parts:
            refuses = self._refused_by(part)
            worth = PartWorth(part, refuses, [])
            if refuses:
                bench = Benchmark(
                    self.repository, self.reference.template_commit, (part,), self.jobs
                )
                worth.without = bench.run([by_ident[fault.ident] for fault in refuses]).faults
            found.append(worth)
        return found

    def markdown(self, worths: list[PartWorth]) -> str:
        """Return the table of the parts, with the two shares that each removal would leave."""
        score = self.reference.score()
        lines = [
            f"# What each part is worth, at `{self.reference.template_commit[:7]}`",
            "",
            f"With every part in place: {score.sentence()}",
            "",
            "Each part was switched off alone, and the faults that it had refused were played "
            "again. The last two columns are the share of the faults that any layer catches "
            "without the part, and the share that is refused before the change is written.",
            "",
            "| Part | Faults that it refuses | Still caught without it | Missed without it "
            "| Caught | Before the write |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for worth in (w for w in worths if w.refuses):
            caught = (score.caught - len(worth.lost)) / score.judged
            before = (score.before_the_write - worth.lost_before_the_write) / score.judged
            kept = ", ".join(f"{fault.ident} ({fault.where})" for fault in worth.still_caught)
            missed = [fault.ident for fault in worth.lost]
            missed += [f"{fault.ident} ({fault.outcome})" for fault in worth.not_judged]
            lines.append(
                f"| `{worth.part}` | {', '.join(fault.ident for fault in worth.refuses)} "
                f"| {kept or '—'} | {', '.join(missed) or '—'} | {caught:.0%} | {before:.0%} |"
            )
        idle = [f"`{worth.part}`" for worth in worths if not worth.refuses]
        if idle:
            lines += [
                "",
                "## Parts that refuse no fault of the catalogue",
                "",
                "No fault of the catalogue was refused by these parts, so the benchmark says "
                "nothing about them. Some of them judge nothing, such as the step that installs "
                "`uv`. For the others, a fault that only they refuse is still to be written.",
                "",
                *[f"- {name}" for name in idle],
            ]
        return "\n".join(lines) + "\n"

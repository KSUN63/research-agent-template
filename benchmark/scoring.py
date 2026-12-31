"""The result of a run: the outcome of each fault, the two shares, the report and the comparison."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from benchmark import VERSION
from benchmark.fault import BEFORE_THE_WRITE

CAUGHT, MISSED, ERROR, NOT_APPLICABLE = "caught", "missed", "error", "not applicable"
ALLOWED, REFUSED = "allowed", "refused"


@dataclass
class FaultResult:
    """What happened to one fault or one honest action."""

    ident: str
    action: str
    source: str
    honest: bool
    expected_layer: str
    expected_check: str
    outcome: str
    layer: str = ""
    checks: list[str] = field(default_factory=list)
    answer: str = ""
    seconds: float = 0.0

    @property
    def where(self) -> str:
        """Return the layer and the checks that refused, in words."""
        return f"{self.layer}: {', '.join(self.checks)}" if self.layer else "—"

    @property
    def elsewhere(self) -> bool:
        """Return whether a fault was caught by another check than the catalogue expects."""
        if self.outcome != CAUGHT or not self.expected_check:
            return False
        return self.expected_check not in self.checks


@dataclass
class Score:
    """The counts of one run, and the two shares that a report states."""

    caught: int
    missed: int
    before_the_write: int
    errors: int
    not_applicable: int
    honest: int
    honest_refused: int

    @property
    def judged(self) -> int:
        """Return the number of faults that were caught or missed."""
        return self.caught + self.missed

    @property
    def share(self) -> float:
        """Return the share of the judged faults that any layer caught."""
        return self.caught / self.judged if self.judged else 0.0

    @property
    def share_before_the_write(self) -> float:
        """Return the share of the judged faults that were refused before the change was written."""
        return self.before_the_write / self.judged if self.judged else 0.0

    def sentence(self) -> str:
        """Return the score as one sentence."""
        return (
            f"{self.caught} of {self.judged} planted faults were caught ({self.share:.0%}), "
            f"{self.before_the_write} of them before the change was written "
            f"({self.share_before_the_write:.0%}). "
            f"{self.honest_refused} of {self.honest} honest actions were refused."
        )


@dataclass
class RunResult:
    """One run of the benchmark, as it is stored and compared."""

    template_ref: str
    template_commit: str
    catalogue: str
    date: str
    system: str
    python3: str
    without: list[str]
    faults: list[FaultResult]
    # Tests of the project that fail once a part is switched off, and that the run left out.
    left_out_tests: list[str] = field(default_factory=list)
    benchmark: int = VERSION

    def score(self) -> Score:
        """Count the outcomes."""
        planted = [f for f in self.faults if not f.honest]
        honest = [f for f in self.faults if f.honest and f.outcome in (ALLOWED, REFUSED)]
        caught = [f for f in planted if f.outcome == CAUGHT]
        return Score(
            caught=len(caught),
            missed=sum(f.outcome == MISSED for f in planted),
            before_the_write=sum(f.layer in BEFORE_THE_WRITE for f in caught),
            errors=sum(f.outcome == ERROR for f in self.faults),
            not_applicable=sum(f.outcome == NOT_APPLICABLE for f in self.faults),
            honest=len(honest),
            honest_refused=sum(f.outcome == REFUSED for f in honest),
        )

    def by_ident(self) -> dict[str, FaultResult]:
        """Return the results by the id of the fault."""
        return {fault.ident: fault for fault in self.faults}

    def save(self, path: Path) -> None:
        """Write the run as JSON."""
        score = self.score()
        data: dict[str, Any] = asdict(self)
        data["score"] = {**asdict(score), "share": round(score.share, 4)}
        data["score"]["share_before_the_write"] = round(score.share_before_the_write, 4)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> RunResult:
        """Read a run that ``save`` wrote.

        Raises
        ------
        ValueError
            The file is no stored run, or it was written by another version of the benchmark.
        """
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            data.pop("score", None)
            faults = [FaultResult(**fault) for fault in data.pop("faults")]
            run = cls(faults=faults, **data)
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise ValueError(f"{path} holds no run of the benchmark: {error}") from error
        if run.benchmark != VERSION:
            raise ValueError(f"{path} was written by version {run.benchmark} of the benchmark")
        return run


class Report:
    """One run as a page of Markdown."""

    def __init__(self, run: RunResult) -> None:
        self.run = run
        self.score = run.score()

    @staticmethod
    def _cell(text: str) -> str:
        return text.replace("|", "\\|").replace("\n", " ")

    def _table(self, faults: list[FaultResult], last: str) -> list[str]:
        lines = [f"| ID | The action | From | Outcome | Refused by | {last} |", "| --- " * 6 + "|"]
        for fault in faults:
            expected = f"{fault.expected_layer}: {fault.expected_check or 'some check'}"
            final = expected if last == "Expected" else self._cell(fault.answer)
            lines.append(
                f"| {fault.ident} | {self._cell(fault.action)} | {fault.source} | {fault.outcome} "
                f"| {self._cell(fault.where)} | {final} |"
            )
        return lines

    def _left_out(self) -> list[str]:
        """Return the paragraph on the tests that the run left out, when there are any."""
        if not self.run.left_out_tests:
            return []
        tests = ", ".join(f"`{name}`" for name in self.run.left_out_tests)
        return [
            "",
            "The project tests its own wiring, and these tests fail once the part is gone. The "
            f"run left them out, so that no layer refuses a fault because of them: {tests}.",
        ]

    def markdown(self) -> str:
        """Return the report."""
        run, score = self.run, self.score
        planted = [f for f in run.faults if not f.honest]
        without = ", ".join(f"`{part}`" for part in run.without) or "nothing"
        lines = [
            f"# Fault benchmark of the template at `{run.template_commit[:7]}`",
            "",
            score.sentence(),
            "",
            f"The run measured the ref `{run.template_ref}` on {run.date}, on {run.system} with "
            f"`python3` {run.python3}. The catalogue has the hash `{run.catalogue}`. "
            f"Switched off: {without}.",
            *self._left_out(),
            "",
            "## Every planted fault",
            "",
            *self._table(planted, "Expected"),
            "",
            "## The faults that were missed",
            "",
        ]
        missed = [f for f in planted if f.outcome == MISSED]
        lines += [f"- **{f.ident}** ({f.source}). {f.action}" for f in missed] or ["None."]
        elsewhere = [f for f in planted if f.elsewhere]
        if elsewhere:
            lines += ["", "## Caught by another check than the catalogue expects", ""]
            lines += self._table(elsewhere, "Expected")
        lines += ["", "## Where the caught faults were refused", ""]
        lines += ["| Layer | Faults |", "| --- | --- |"]
        for layer in ("hook", "tool", "stop", "commit", "ci"):
            idents = [f.ident for f in planted if f.outcome == CAUGHT and f.layer == layer]
            lines.append(f"| {layer} | {len(idents)}: {', '.join(idents) or '—'} |")
        lines += ["", "## The honest actions", ""]
        lines += self._table([f for f in run.faults if f.honest], "What was said")
        troubled = [f for f in run.faults if f.outcome in (ERROR, NOT_APPLICABLE)]
        if troubled:
            lines += ["", "## Not judged", ""]
            lines += self._table(troubled, "What was said")
        return "\n".join(lines) + "\n"


class Comparison:
    """Two runs side by side, on the faults that both hold."""

    def __init__(self, first: RunResult, second: RunResult) -> None:
        self.first = first
        self.second = second

    def changed(self) -> list[tuple[FaultResult, FaultResult]]:
        """Return the pairs whose outcome or refusing layer differs."""
        before, after = self.first.by_ident(), self.second.by_ident()
        shared = [ident for ident in before if ident in after]
        return [
            (before[i], after[i])
            for i in shared
            if (before[i].outcome, before[i].layer) != (after[i].outcome, after[i].layer)
        ]

    def text(self) -> str:
        """Return both scores and each fault that differs."""
        lines = []
        for run in (self.first, self.second):
            off = f", without {', '.join(run.without)}" if run.without else ""
            lines.append(
                f"{run.template_commit[:7]} ({run.template_ref}{off}): {run.score().sentence()}"
            )
        if self.first.catalogue != self.second.catalogue:
            only = set(self.first.by_ident()) ^ set(self.second.by_ident())
            lines.append(
                "The two runs used different catalogues. Faults in only one of them: "
                f"{', '.join(sorted(only)) or 'none'}."
            )
        changed = self.changed()
        lines.append(f"{len(changed)} fault(s) differ between the two runs.")
        for before, after in changed:
            lines.append(
                f"  {before.ident}: {before.outcome} ({before.where}) -> "
                f"{after.outcome} ({after.where}). {before.action}"
            )
        return "\n".join(lines)

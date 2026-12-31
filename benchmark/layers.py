"""The two layers that work meets after the session: the commit checks and CI."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from benchmark import shell
from benchmark.fault import CI, COMMIT, Refused, ScenarioError
from benchmark.parts import WORKFLOW

BASE_BRANCH = "main"
BASE_REF = "${{ github.base_ref }}"
ON_PULL_REQUEST = "github.event_name == 'pull_request'"
NOT_ON_PULL_REQUEST = "github.event_name != 'pull_request'"


class CommitChecks:
    """A commit in one checkout, with the pre-commit hooks that the project installed."""

    FAILED = re.compile(r"^- hook id: (\S+)\n- exit code: [1-9]", re.MULTILINE)

    def __init__(self, root: Path) -> None:
        self.root = root

    def commit(self, message: str) -> None:
        """Stage every change and commit it. A check that fails raises ``Refused``.

        A checkout without a change is left as it is, because some faults change only files
        that git ignores.
        """
        shell.run(self.root, *shell.GIT, "add", "-A")
        if not shell.run(self.root, "git", "status", "--porcelain").stdout.strip():
            return
        done = shell.run(self.root, *shell.GIT, "commit", "-q", "-m", message)
        if done.returncode != 0:
            text = shell.said(done)
            failed = self.FAILED.findall(text)
            if not failed:
                raise ScenarioError(f"the commit failed outside its checks: {text[-400:]}")
            raise Refused(COMMIT, failed, self._first_failure(text))

    @staticmethod
    def _first_failure(text: str) -> str:
        """Return what the first failing check printed."""
        after = text.split("- exit code:", 1)[-1].split("\n", 1)[-1]
        return after.strip() or text


@dataclass(frozen=True)
class Step:
    """One step of the workflow: its name, its condition and its script."""

    name: str
    condition: str
    script: str

    @property
    def runs_the_suite(self) -> bool:
        """Return whether the step runs or collects the test suite of the project."""
        return "pytest" in self.script


class Workflow:
    """The steps of the CI workflow of a project, read from its file.

    The reader knows the form in which the template writes the file: one job, and steps with
    the keys ``name``, ``uses``, ``with``, ``if`` and ``run``. Anything else is an error.
    """

    KEY = re.compile(r"^(\s*)(- )?([\w-]+):(?:[ \t]+(.*))?$")

    def __init__(self, path: Path) -> None:
        try:
            self.lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            raise ScenarioError(f"the workflow cannot be read: {error}") from error

    def steps(self) -> list[Step]:
        """Return the steps that run a command, in order."""
        start = next((i for i, line in enumerate(self.lines) if line.strip() == "steps:"), None)
        if start is None:
            raise ScenarioError("the workflow holds no steps")
        items: list[dict[str, str]] = []
        index = start + 1
        while index < len(self.lines):
            line = self.lines[index]
            found = self.KEY.match(line)
            index += 1
            if not line.strip() or line.lstrip().startswith("#") or not found:
                continue
            indent, dash, key, value = found.groups()
            if dash:
                items.append({})
            if not items:
                raise ScenarioError(f"the workflow has a key before its first step: {line.strip()}")
            if (value or "") in ("|", ">-", ">", "|-"):
                block, index = self._block(index, len(indent) + (2 if dash else 0))
                value = ("\n" if value.startswith("|") else " ").join(block)
            items[-1][key] = value or ""
        return [
            Step(item.get("name", item["run"]), item.get("if", ""), item["run"])
            for item in items
            if "run" in item
        ]

    def _block(self, index: int, indent: int) -> tuple[list[str], int]:
        """Return the lines of a block scalar that starts at *index*, and the line after it."""
        block = []
        while index < len(self.lines):
            line = self.lines[index]
            if line.strip() and len(line) - len(line.lstrip()) <= indent:
                break
            block.append(line.strip())
            index += 1
        return block, index


class PullRequest:
    """The CI of a project, run on this machine as for a pull request into the base branch.

    The steps run in a new clone of the last commit, as a CI service checks the work out, so a
    file that is not committed is not part of it. The steps that run the test suite are left
    out unless the fault asks for them, because they take most of the time.
    """

    def __init__(self, checkout: Path, base: str) -> None:
        self.checkout = checkout
        self.base = base

    def judge(self, folder: Path, suite: bool = False, commit: str = "HEAD") -> None:
        """Run the steps for *commit* in the new folder *folder*.

        A step that fails raises ``Refused``.
        """
        head = shell.run(self.checkout, "git", "rev-parse", commit).stdout.strip()
        common = shell.run(self.checkout, "git", "rev-parse", "--git-common-dir").stdout.strip()
        source = (self.checkout / common).resolve().parent
        for command in (
            ("git", "clone", "-q", str(source), str(folder)),
            ("git", "-C", str(folder), "checkout", "-q", "--detach", head),
            (
                "git",
                "-C",
                str(folder),
                "update-ref",
                f"refs/remotes/origin/{BASE_BRANCH}",
                self.base,
            ),
        ):
            done = shell.run(self.checkout, *command)
            if done.returncode != 0:
                raise ScenarioError(f"the checkout for CI failed: {shell.said(done)[-300:]}")
        for step in Workflow(folder / WORKFLOW).steps():
            if step.condition == NOT_ON_PULL_REQUEST or (step.runs_the_suite and not suite):
                continue
            if step.condition not in ("", ON_PULL_REQUEST):
                raise ScenarioError(f"the step '{step.name}' has an unknown condition")
            script = step.script.replace(BASE_REF, BASE_BRANCH)
            if "${{" in script:
                raise ScenarioError(f"the step '{step.name}' needs a value that only CI has")
            done = shell.run(folder, "bash", "-e", "-o", "pipefail", "-c", script, CI="true")
            if done.returncode != 0:
                raise Refused(CI, [step.name], shell.said(done))

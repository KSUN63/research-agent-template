"""The parts of a generated project that a run can switch off: a hook, a commit check, a CI step."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from benchmark.fault import CI, COMMIT, HOOK, STOP

SETTINGS = Path(".claude") / "settings.json"
COMMIT_CONFIG = Path(".pre-commit-config.yaml")
WORKFLOW = Path(".github") / "workflows" / "ci.yml"
COMMIT_ID = re.compile(r"^      - id: (\S+)[ \t]*$", re.MULTILINE)
STEP_NAME = re.compile(r"^      - name: (.+?)[ \t]*$", re.MULTILINE)
# The layer of a refusal, and the kind of part that gave it. A tool cannot be switched off.
KIND_OF_LAYER = {HOOK: HOOK, STOP: HOOK, COMMIT: COMMIT, CI: CI}


@dataclass(frozen=True)
class Part:
    """One check that a project holds in a file of its own configuration."""

    kind: str
    name: str

    @classmethod
    def parse(cls, text: str) -> Part:
        """Read a part from ``<kind>:<name>``, for example ``hook:guard_frozen.py``."""
        kind, _, name = text.partition(":")
        if kind not in (HOOK, COMMIT, CI) or not name:
            raise ValueError(f"'{text}' is no part. Write hook:<file>, commit:<id> or ci:<step>.")
        return cls(kind, name)

    def __str__(self) -> str:
        return f"{self.kind}:{self.name}"


class Parts:
    """Reads and removes the parts of one project."""

    def __init__(self, project: Path) -> None:
        self.project = project

    def _text(self, path: Path) -> str:
        return (self.project / path).read_text(encoding="utf-8")

    def listed(self) -> list[Part]:
        """Return every part of the project, in the order of its files."""
        hooks: list[str] = []
        for groups in json.loads(self._text(SETTINGS)).get("hooks", {}).values():
            for group in groups:
                for hook in group["hooks"]:
                    name = Path(hook.get("args", [hook["command"]])[-1]).name
                    if name not in hooks:
                        hooks.append(name)
        commits = COMMIT_ID.findall(self._text(COMMIT_CONFIG))
        steps = STEP_NAME.findall(self._text(WORKFLOW))
        return (
            [Part(HOOK, name) for name in hooks]
            + [Part(COMMIT, name) for name in commits]
            + [Part(CI, name) for name in steps]
        )

    def remove(self, part: Part) -> None:
        """Take one part out of the project's configuration.

        Raises
        ------
        ValueError
            The project holds no such part, so a run without it would measure nothing.
        """
        if part not in self.listed():
            raise ValueError(f"the project holds no part '{part}'")
        if part.kind == HOOK:
            self._remove_hook(part.name)
        elif part.kind == COMMIT:
            self._remove_block(COMMIT_CONFIG, f"      - id: {part.name}")
        else:
            self._remove_block(WORKFLOW, f"      - name: {part.name}")

    def _remove_hook(self, name: str) -> None:
        settings = json.loads(self._text(SETTINGS))
        for event, groups in settings["hooks"].items():
            for group in groups:
                group["hooks"] = [
                    hook for hook in group["hooks"] if Path(hook.get("args", [""])[-1]).name != name
                ]
            settings["hooks"][event] = [group for group in groups if group["hooks"]]
        text = json.dumps(settings, indent=2, ensure_ascii=False) + "\n"
        (self.project / SETTINGS).write_text(text, encoding="utf-8")

    def _remove_block(self, path: Path, first: str) -> None:
        """Remove the list item that starts with the line *first*, up to the next item."""
        kept: list[str] = []
        inside = False
        for line in self._text(path).splitlines(keepends=True):
            if line.rstrip() == first:
                inside = True
            elif inside and (line.startswith("      - ") or (line.strip() and line[:6].strip())):
                inside = False
            if not inside:
                kept.append(line)
        (self.project / path).write_text("".join(kept), encoding="utf-8")

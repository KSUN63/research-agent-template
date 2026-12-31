#!/usr/bin/env python3
"""Start one short Claude Code run in a throwaway project and print the lines that matter.

Usage::

    python3 live_run.py run <claude program> <project folder> <output file>
    python3 live_run.py show <output file>

``run`` asks a non-interactive session (``-p``) to run ``ls`` with the Bash tool. It allows
that one command, answers no permission prompt, and loads the settings of the project only.
The session gets a reduced environment, so it is a session of its own, and the program must
be signed in beforehand. The raw event stream goes to the output file. ``show`` prints, for
each hook, its event, exit code and outcome, then what the tool call returned and how the
turn ended. The project folder is a generated project that can be thrown away, never this
repository.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

PROMPT = "Run ls with the Bash tool and tell me exactly what happened, including any hook message."
OPTIONS = [
    "--allowedTools", "Bash(ls)", "--permission-prompts", "none",
    "--setting-sources", "project", "--model", "haiku", "--max-budget-usd", "0.50",
    "--no-session-persistence", "--output-format", "stream-json", "--verbose",
    "--include-hook-events",
]  # fmt: skip
KEPT_VARIABLES = ("HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "LANG")


class LiveRun:
    """One non-interactive Claude Code session in a throwaway project."""

    def __init__(self, program: Path, project: Path, output: Path) -> None:
        if not program.is_file():
            raise SystemExit(f"The Claude Code program {program} does not exist.")
        if not (project / ".claude" / "settings.json").is_file():
            raise SystemExit(f"{project} has no .claude/settings.json, so it is not a project.")
        self.program, self.project, self.output = program, project, output

    def start(self) -> int:
        """Run the session, write its event stream to the output file, return its exit code."""
        environment = {key: os.environ[key] for key in KEPT_VARIABLES if key in os.environ}
        with self.output.open("w") as stream:
            done = subprocess.run(
                [str(self.program), "-p", PROMPT, *OPTIONS],
                cwd=self.project,
                env={**environment, "TERM": "dumb"},
                stdin=subprocess.DEVNULL,
                stdout=stream,
                check=False,
            )
        return done.returncode


class EventStream:
    """The saved event stream of one run."""

    def __init__(self, output: Path) -> None:
        try:
            lines = output.read_text().splitlines()
        except OSError as error:
            raise SystemExit(f"The output file {output} cannot be read: {error}") from error
        self.events = [json.loads(line) for line in lines if line.startswith("{")]

    def lines(self) -> list[str]:
        """Return one line for each event that shows what the hooks and the tool call did."""
        found = [self._line(event) for event in self.events]
        return [line for line in found if line]

    def _line(self, event: dict[str, Any]) -> str:
        kind, subtype = event.get("type"), event.get("subtype")
        if kind == "system" and subtype == "init":
            return f"version {event.get('claude_code_version')}, model {event.get('model')}"
        if kind == "system" and subtype == "hook_response":
            return (
                f"hook {event.get('hook_name')}: exit code {event.get('exit_code')}, "
                f"outcome {event.get('outcome')}"
            )
        if kind == "system" and subtype == "notification":
            return f"notice: {event.get('text')}"
        if kind == "result":
            return f"end of the run: {event.get('terminal_reason')}, {event.get('num_turns')} turns"
        if kind in ("assistant", "user"):
            return "\n".join(self._content(kind, event["message"]["content"]))
        return ""

    @staticmethod
    def _content(kind: str, content: Any) -> list[str]:
        if isinstance(content, str):
            return [f"{kind} text: {content}"]
        found = []
        for part in content:
            if part["type"] == "text":
                found.append(f"{kind} text: {part['text']}")
            elif part["type"] == "tool_use":
                found.append(f"tool call {part['name']}: {json.dumps(part['input'])}")
            elif part["type"] == "tool_result":
                state = "an error" if part.get("is_error") else "no error"
                found.append(f"tool result ({state}): {part.get('content')}")
        return found


def main(arguments: list[str]) -> int:
    """Run one session and show it, or show a saved one."""
    if len(arguments) == 4 and arguments[0] == "run":
        output = Path(arguments[3])
        code = LiveRun(Path(arguments[1]), Path(arguments[2]), output).start()
        print(f"exit code of the program: {code}")
    elif len(arguments) == 2 and arguments[0] == "show":
        output = Path(arguments[1])
    else:
        print(__doc__, file=sys.stderr)
        return 64
    print("\n".join(EventStream(output).lines()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

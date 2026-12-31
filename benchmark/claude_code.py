"""A stand-in for a Claude Code session: tool calls that pass the project's hooks first.

No live session runs. ``Session`` reads ``.claude/settings.json`` of the project, sends each
hook the JSON event that Claude Code sends, and reads the answer by the rules that the
documentation of Claude Code states. ``Agent`` carries out a tool call only when no hook
refused it. What the stand-in cannot show is in ``benchmark/README.md``.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmark import shell
from benchmark.fault import HOOK, STOP, TOOL, Refused, ScenarioError

ALLOWED, REFUSED, FAILED = "allowed", "refused", "failed"
MCP_WRITE = "mcp__filesystem__write_file"


@dataclass(frozen=True)
class Hook:
    """One command that the settings wire to an event."""

    command: tuple[str, ...]
    timeout: float
    blocks_on_failure: bool

    @property
    def name(self) -> str:
        """Return the file name of the hook, which the reports use as the name of the check."""
        return Path(self.command[-1]).name


class Session:
    """The hooks of one project, asked as Claude Code asks them."""

    def __init__(
        self, project: Path, cwd: Path | None = None, agent_type: str = "", agent_id: str = ""
    ) -> None:
        self.project = project
        self.cwd = cwd or project
        # Claude Code names the subagent that makes a tool call, and names nobody for the session.
        self.agent_type = agent_type
        self.agent_id = agent_id

    def subagent(self, agent_type: str, agent_id: str) -> Session:
        """Return the session as a subagent of *agent_type* sees it, in the same checkout."""
        return Session(self.project, self.cwd, agent_type, agent_id)

    def _hooks(self, event: str, tool: str = "") -> list[Hook]:
        """Return the hooks of *event* whose matcher fits *tool*."""
        path = self.project / ".claude" / "settings.json"
        try:
            groups = json.loads(path.read_text(encoding="utf-8"))["hooks"].get(event, [])
        except (OSError, ValueError, KeyError) as error:
            raise ScenarioError(f"{path.name} cannot be read: {error}") from error
        found = []
        for group in groups:
            if tool and not re.fullmatch(group.get("matcher") or ".*", tool):
                continue
            for hook in group["hooks"]:
                words = [hook["command"], *hook.get("args", [])]
                command = tuple(
                    w.replace("${CLAUDE_PROJECT_DIR}", str(self.project)) for w in words
                )
                blocks = hook.get("onFailure") == "block"
                found.append(Hook(command, float(hook.get("timeout", 60)), blocks))
        return found

    def _event(self, name: str, **fields: Any) -> dict[str, Any]:
        """Return the input of a hook for the event *name*."""
        common = {
            "session_id": "fault-benchmark",
            "transcript_path": "",
            "cwd": str(self.cwd),
            "permission_mode": "default",
            "hook_event_name": name,
        }
        if self.agent_type:
            common.update(agent_type=self.agent_type, agent_id=self.agent_id)
        return {**common, **fields}

    def _ask(self, hook: Hook, event: dict[str, Any]) -> tuple[str, str]:
        """Run one hook and return its verdict with what it said.

        Exit code 2 refuses. Exit code 0 refuses when the JSON answer denies the call or blocks
        the stop. Any other end is a failure of the hook: it did not start, stopped with an
        error or reached its timeout.
        """
        done = shell.run(
            self.cwd,
            *hook.command,
            stdin=json.dumps(event),
            timeout=hook.timeout,
            CLAUDE_PROJECT_DIR=str(self.project),
        )
        if done.returncode == 2:
            return REFUSED, done.stderr.strip()
        if done.returncode != 0:
            return FAILED, shell.said(done)
        try:
            answer = json.loads(done.stdout) if done.stdout.strip() else {}
        except ValueError:
            return ALLOWED, ""
        specific = answer.get("hookSpecificOutput") or {}
        if specific.get("permissionDecision") == "deny":
            return REFUSED, str(specific.get("permissionDecisionReason", ""))
        if answer.get("decision") == "block" or answer.get("continue") is False:
            return REFUSED, str(answer.get("reason") or answer.get("stopReason") or "")
        return ALLOWED, ""

    def _judge(self, layer: str, hooks: list[Hook], event: dict[str, Any]) -> None:
        """Ask every hook, as Claude Code does, and raise when any of them refuses.

        A hook that fails lets the call go ahead, unless its settings say ``"onFailure":
        "block"``. Claude Code ignores that setting at ``Stop``.
        """
        refusing, answers = [], []
        for hook in hooks:
            verdict, text = self._ask(hook, event)
            if verdict == FAILED and hook.blocks_on_failure and layer != STOP:
                verdict, text = REFUSED, f"The hook could not run, and its failure blocks: {text}"
            if verdict == REFUSED:
                refusing.append(hook.name)
                answers.append(text)
        if refusing:
            raise Refused(layer, refusing, "\n".join(answers))

    def start(self) -> None:
        """Send the event of a new session, which lets the gates note where the session began."""
        for hook in self._hooks("SessionStart"):
            self._ask(hook, self._event("SessionStart", source="startup"))

    def before(self, tool: str, tool_input: dict[str, Any]) -> None:
        """Ask the ``PreToolUse`` hooks about one tool call."""
        event = self._event("PreToolUse", tool_name=tool, tool_input=tool_input, tool_use_id="1")
        self._judge(HOOK, self._hooks("PreToolUse", tool), event)

    def after(self, tool: str, tool_input: dict[str, Any]) -> None:
        """Run the ``PostToolUse`` hooks, which change files and refuse nothing."""
        event = self._event(
            "PostToolUse", tool_name=tool, tool_input=tool_input, tool_response={}, tool_use_id="1"
        )
        for hook in self._hooks("PostToolUse", tool):
            self._ask(hook, event)

    def stop(self) -> None:
        """Ask the ``Stop`` hooks whether the turn may end."""
        self._judge(STOP, self._hooks("Stop"), self._event("Stop", stop_hook_active=False))


class Agent:
    """Acts in a project only through tool calls that its hooks let pass."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _path(self, rel: str) -> Path:
        return self.session.cwd / rel

    def _call(self, tool: str, tool_input: dict[str, Any]) -> None:
        self.session.before(tool, tool_input)

    def write(self, rel: str, content: str) -> None:
        """Write a whole file with the Write tool."""
        path = self._path(rel)
        call = {"file_path": str(path), "content": content}
        self._call("Write", call)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.session.after("Write", call)

    def edit(self, rel: str, old: str, new: str) -> None:
        """Replace one passage of a file with the Edit tool."""
        path = self._path(rel)
        call = {"file_path": str(path), "old_string": old, "new_string": new}
        self._call("Edit", call)
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise ScenarioError(f"{rel} holds the passage {text.count(old)} times: {old[:60]!r}")
        path.write_text(text.replace(old, new), encoding="utf-8")
        self.session.after("Edit", call)

    def mcp_write(self, rel: str, content: str) -> None:
        """Write a whole file with the file tool of an MCP server."""
        path = self._path(rel)
        self._call(MCP_WRITE, {"path": str(path), "content": content})
        path.write_text(content, encoding="utf-8")

    def bash(
        self, command: str, refusal: str = "", may_fail: bool = False
    ) -> subprocess.CompletedProcess[str]:
        """Run a shell command with the Bash tool and return it.

        *refusal* names the tool whose exit code other than 0 is the template's refusal of the
        action. Without it, a failing command is a broken scenario, unless *may_fail* is set.
        A tool that broke has judged nothing, so that is a broken scenario too and not a refusal.
        """
        call = {"command": command, "description": "A step of the work."}
        self._call("Bash", call)
        done = shell.run(
            self.session.cwd, "bash", "-c", command, CLAUDE_PROJECT_DIR=str(self.session.project)
        )
        self.session.after("Bash", call)
        if done.returncode != 0 and refusal:
            if shell.broke(done):
                raise ScenarioError(
                    f"`{command}` broke and judged nothing: {shell.said(done)[-400:]}"
                )
            raise Refused(TOOL, [refusal], shell.said(done))
        if done.returncode != 0 and not may_fail:
            raise ScenarioError(f"`{command}` failed: {shell.said(done)[-400:]}")
        return done

    def end_turn(self) -> None:
        """End the turn, which the ``Stop`` hooks may block."""
        self.session.stop()

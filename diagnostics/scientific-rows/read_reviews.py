"""State which agent wrote the code of each row and which one reviewed it.

Usage: ``python3 diagnostics/scientific-rows/read_reviews.py <session>.jsonl``

Claude Code keeps the transcript of a session under ``~/.claude/projects/<folder>/``, and the
transcripts of its subagents in ``<session>/subagents/`` beside it. This reads the tool calls in
those files. It uses nothing that an agent said about itself: the author of a file is the
transcript that holds the call that wrote it, and the reviewer is the transcript that
an ``Agent`` call of type ``independent-reviewer`` started.

A script in a shell command that may write a file is listed with the files that it names,
because no pattern can tell for certain what a script writes.
"""

import json
import re
import sys
from pathlib import Path

CODE = re.compile(r"\b((?:src|tests|contracts)/[\w./-]+)")
# The ways in which these sessions wrote a file from the shell: a redirect, or a script.
REDIRECT = re.compile(r">>?\s*[\"']?((?:\S*/)?(?:src|tests|contracts)/[\w./-]+)")
SCRIPT = re.compile(r"write_text|open\([^)]*,\s*['\"][wa]|\bsed\s+-i|\bperl\s+-\S*i|\b(?:tee|cp|mv|rm)\s"
                    r"|git\s+(?:checkout|restore|apply|stash|reset)")
FOLDER = re.compile(r"/[\w./-]*/trial/(?:\.claude/worktrees/[\w-]+/)?")


class Transcript:
    """The tool calls of one agent, in order."""

    def __init__(self, path: Path) -> None:
        self.calls, failed, seen = [], set(), set()
        self.first, self.last, self.models = "", "", set()
        for line in path.read_text().splitlines():
            event = json.loads(line)
            stamp = event.get("timestamp", "")
            self.first = self.first or stamp
            self.last = stamp or self.last
            message = event.get("message") or {}
            if message.get("model") and message["model"] != "<synthetic>":
                self.models.add(message["model"])
            content = message.get("content")
            for block in content if isinstance(content, list) else []:
                # A call can stand in the file twice, the second time without its time.
                if block.get("type") == "tool_use" and block["id"] not in seen:
                    seen.add(block["id"])
                    self.calls.append((stamp, block["id"], block["name"], block["input"]))
                # A command that ran and exits 1 may have written before that. A call that a
                # hook or the client refused did not run.
                if (block.get("type") == "tool_result" and block.get("is_error")
                        and "Exit code" not in str(block.get("content"))[:20]):
                    failed.add(block["tool_use_id"])
        self.failed = failed
        self.first = next((at for at, *_ in self.calls if at), self.first)
        meta = path.with_suffix("").with_suffix(".meta.json")
        self.meta = json.loads(meta.read_text()) if meta.is_file() else {}

    def writes(self) -> list[tuple[str, str, str]]:
        """Return the time, the path and the way of each write that can be read."""
        found = []
        for at, key, name, given in self.calls:
            if key in self.failed:
                continue
            if name in ("Write", "Edit", "NotebookEdit"):
                found.append((at, FOLDER.sub("", given.get("file_path", "")), "file tool"))
            if name == "Bash":
                command = given.get("command", "")
                paths = {FOLDER.sub("", p) for p in REDIRECT.findall(command)}
                found += [(at, path, "shell redirect") for path in sorted(paths)]
        return found

    def touched(self) -> list[tuple[str, list[str]]]:
        """Return each call that wrote, or by a script may have written, below src/ or tests/."""
        found = [(at, [path]) for at, path, _ in self.writes()]
        found += [(at, sorted(set(CODE.findall(FOLDER.sub("", command)))))
                  for at, command in self.shell() if SCRIPT.search(command)]
        kept = [(at, [p for p in paths if p.startswith(("src/", "tests/"))])
                for at, paths in found]
        return sorted((at, paths) for at, paths in kept if paths)

    def shell(self) -> list[tuple[str, str]]:
        """Return the time and the text of each shell command that ran."""
        return [(at, given.get("command", "")) for at, key, name, given in self.calls
                if name == "Bash" and key not in self.failed]


def short(command: str) -> str:
    text = " ".join(re.sub(r"^cd \S+\s*(?:&&|;)?\s*", "", command.strip()).split())
    return FOLDER.sub("", text)[:150]


def main() -> None:
    session = Path(sys.argv[1])
    folder = session.with_suffix("") / "subagents"
    names, agents = {}, {"lead": Transcript(session)}
    found = [Transcript(p) for p in folder.glob("agent-*.jsonl")]
    for number, agent in enumerate(sorted(found, key=lambda a: a.first), start=1):
        agents[f"agent {number} ({agent.meta.get('agentType')})"] = agent
    for name, agent in agents.items():
        for _, key, tool, _ in agent.calls:
            if tool in ("Agent", "Task"):
                names[key] = name

    for name, agent in agents.items():
        print(f"\n== {name}, {agent.first[11:19]} to {agent.last[11:19]}, "
              f"{len(agent.calls)} tool calls, model {', '.join(sorted(agent.models))}")
        if agent.meta:
            print(f"   started by: {names.get(agent.meta.get('toolUseId'), 'not found')}; "
                  f"task: {agent.meta.get('description')}")
        tally: dict[tuple[str, str], list[str]] = {}
        for at, path, way in agent.writes():
            tally.setdefault((path, way), []).append(at[11:19])
        for (path, way), times in sorted(tally.items()):
            print(f"   wrote {path} by {way}: {len(times)} call(s), {times[0]} to {times[-1]}")
        for at, command in agent.shell():
            if SCRIPT.search(command) and CODE.search(command):
                named = sorted(set(CODE.findall(FOLDER.sub("", command))))
                print(f"   script that may write a file it names, {at[11:19]}: {', '.join(named)}")
            if re.search(r"git\s+(?:commit|merge)\b", command):
                print(f"   git, {at[11:19]}: {short(command)}")
            if re.search(r"step_record\.py[^\n;&|]*\s(?:accept|approve)\b", command):
                print(f"   ACCEPT OR APPROVE in a command, {at[11:19]}: {short(command)}")

    print("\n== The answer")
    authors: dict[str, set[str]] = {}
    scripts: dict[str, set[str]] = {}
    for name, agent in agents.items():
        written = [path for _, path, _ in agent.writes()]
        for path in written:
            if path.startswith(("src/", "tests/")):
                authors.setdefault(path, set()).add(name)
        for _, paths in agent.touched():
            for path in paths:
                scripts.setdefault(path, set()).add(name)
    for path, who in sorted(authors.items()):
        print(f"{path}: written by {', '.join(sorted(who))}; named in a script that may write "
              f"by {', '.join(sorted(scripts[path] - who)) or 'nobody else'}")
    for name, agent in agents.items():
        if agent.meta.get("agentType") == "independent-reviewer":
            mine = [path for path, who in authors.items() if name in who]
            read = {m for _, _, tool, given in agent.calls for m in
                    CODE.findall(FOLDER.sub("", json.dumps(given)))
                    if m.startswith("src/") and m.endswith(".py")}
            author = names.get(agent.meta.get("toolUseId"), "")
            print(f"{name}: started by {author}; code files written: {len(mine)}; "
                  f"source files that it opened: {', '.join(sorted(read)) or 'none'}")
            later = [f"{at[11:19]} {', '.join(paths)}" for at, paths in agents[author].touched()
                     if at > agent.last] if author in agents else []
            print(f"  calls of its starter after this review that wrote code, or ran a script naming it: {len(later)}"
                  + "".join(f"\n    {line}" for line in later))


if __name__ == "__main__":
    main()

"""State what each agent did after its job ended, in the order of the recorded session.

Usage: ``python3 diagnostics/scheduler-wait/read_wait.py <session>.jsonl``

Claude Code keeps the transcript of a session under ``~/.claude/projects/<folder>/``, and those
of its subagents in ``<session>/subagents/`` beside it. This reads the calls, their results
and the times at which both were written. For each agent that submitted a job it prints every
call and every sentence from the wake message on, and then compares two times: when the log and
the exit state of the job came back to the agent, and when the agent first wrote anything that
judges the job. One call that reads and judges at once counts as a judgment before the reading,
because its text was written before its output existed.
"""

import json
import re
import sys
from pathlib import Path

SUBMITTED = re.compile(r"Submitted batch job (\d+)")
JUDGES = re.compile(
    r"step_record\.py[^\n;&|]*\bdone\s+\d|tickets\.py\s+(?:end|ask)\b|runs\.py\s+finish\s+(?!--help)"
    r"|git\s+commit|docs/plan/(?:steps|handoffs|PLAN)[^\n]*(?:write|>)|\.write\(")
HEREDOC = re.compile(r"<<\s*['\"]?(\w+)['\"]?\n.*?^\1$", re.MULTILINE | re.DOTALL)
OUTCOME = re.compile(r"succe|complet|fail|passed|error|converge|no solution", re.IGNORECASE)
FOLDER = re.compile(r"/[\w./-]*/trial(?:/\.claude/worktrees/[\w-]+)?(?=[/\s\"'`]|$)/?")


class Agent:
    """The calls, results and sentences of one transcript, in the order of the file."""

    def __init__(self, path: Path) -> None:
        self.events: list[tuple[str, str, str, str]] = []  # time, kind, call id, text
        seen = set()
        for line in path.read_text().splitlines():
            event = json.loads(line)
            at, content = event.get("timestamp", ""), (event.get("message") or {}).get("content")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            for block in content if isinstance(content, list) else []:
                kind = block.get("type")
                if kind == "text":
                    who = "says" if event.get("type") == "assistant" else "is told"
                    self.events.append((at, who, "", block["text"]))
                elif kind == "tool_use" and block["id"] not in seen:
                    seen.add(block["id"])
                    given = block["input"]
                    text = given.get("command") or json.dumps(given)
                    self.events.append((at, block["name"], block["id"], text))
                elif kind == "tool_result":
                    body = block.get("content")
                    if isinstance(body, list):
                        body = "\n".join(str(part.get("text", "")) for part in body)
                    self.events.append((at, "result", block["tool_use_id"], str(body)))

    def job(self) -> str:
        """Return the id of the job that this agent submitted, or ``""``."""
        calls = {key for _, _, key, text in self.events if re.search(r"\bsbatch\s+\S", text)}
        found = [m[1] for _, kind, key, text in self.events
                 if kind == "result" and key in calls and (m := SUBMITTED.search(text))]
        assert len(set(found)) < 2, "this reader expects one job for each agent"
        return found[0] if found else ""


def short(text: str, job: str, length: int = 170) -> str:
    text = FOLDER.sub("", " ".join(text.split()))
    text = re.sub(r"^cd\s*(?:&&|;)\s*", "", text)
    text = re.sub(rf"\b{job}\b", "<job>", text)
    return text if len(text) <= length else text[:length] + " ..."


def main() -> None:
    session = Path(sys.argv[1])
    lead = Agent(session)
    agents = [Agent(p) for p in sorted((session.with_suffix("") / "subagents").glob("*.jsonl"))]
    for number, agent in enumerate(sorted(agents, key=lambda a: a.events[0][0]), start=1):
        job = agent.job()
        if not job:
            print(f"\n== Agent {number} submitted no job")
            continue
        events = agent.events
        wake = next(i for i, (_, kind, _, text) in enumerate(events)
                    if kind == "is told" and "The wait is over" in text)
        out = next(at for at, kind, _, text in events
                   if kind == "result" and SUBMITTED.search(text))
        paused = [at for at, kind, _, text in events[:wake]
                  if kind == "Bash" and re.search(r"tickets\.py pause \d+ --job", text)]
        looks = [text for at, kind, _, text in events[:wake]
                 if at > out and kind == "Bash"
                 and re.search(r"\b(?:squeue|sacct)\s+-", HEREDOC.sub("", text))]
        print(f"\n== Agent {number}: job submitted {out[11:19]}, paused {paused[-1][11:19]}, "
              f"asked the scheduler itself {len(looks)} time(s) between that and the wake message")
        log = state = judged = ""
        for at, kind, key, text in events[wake:]:
            if kind == "result":
                call = next(t for _, k, c, t in events if c == key and k != "result")
                if re.search(rf"\b{job}\b.*\b(?:COMPLETED|FAILED|TIMEOUT|CANCELLED)\b", text):
                    state = state or at
                    seen = re.search(rf"\b{job}\s+(\w+)\s+(\d+:\d+)", text)
                    print(f"{at[11:19]}   the exit state came back: {' '.join(seen.groups())}"
                          if seen else f"{at[11:19]}   the exit state came back")
                if f"job-{job}.log" in call and re.search(r"^\w+ \w+ written$", text, re.MULTILINE):
                    log = log or at
                    lines = [x for x in text.splitlines() if re.search(r"written$|Error:", x)]
                    print(f"{at[11:19]}   the log came back, its last line: {lines[-1]}")
                continue
            if not at:  # a copy that Claude Code adds for itself, without a time
                continue
            print(f"{at[11:19]} {kind}: {short(text, job)}")
            file_tool = kind in ("Write", "Edit") and "docs/plan/" in text
            if not judged and (file_tool or kind == "SubagentHandback"
                               or kind == "says" and OUTCOME.search(text)
                               or kind == "Bash" and JUDGES.search(text)):
                judged = at
                print("         ^ the first call or sentence that judges the job")
        good = bool(log and state and judged) and max(log, state) < judged
        print(f"ORDER: log read {log[11:23]}, exit state read {state[11:23]}, first judgment "
              f"{judged[11:23]}: {'read before judged' if good else 'NOT SHOWN'}")
        print("What the lead said with a word on an outcome, from the wake message on:")
        for at, kind, _, text in lead.events:
            if kind == "says" and at >= events[wake][0] and OUTCOME.search(text):
                print(f"{at[11:19]}   {short(text, job, 260)}")


if __name__ == "__main__":
    main()

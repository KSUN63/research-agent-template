"""Shared helpers for hooks. Standard library only: hooks run before any venv exists."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from _shell import ShellError, only_reads, parts


class BadEvent(Exception):
    """The hook input is absent or is not a JSON object."""


def read_event() -> dict[str, Any]:
    """Return the hook input.

    Raises
    ------
    BadEvent
        Standard input is empty or does not hold a JSON object. A guard treats this as a
        reason to block, because an input that cannot be read cannot be shown to be safe.
    """
    raw = sys.stdin.read()
    try:
        event = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BadEvent(f"hook input is not JSON: {exc}") from exc
    if not isinstance(event, dict):
        raise BadEvent("hook input is not a JSON object")
    return event


OWN_PROJECT = Path(__file__).resolve().parents[2]


def project_dir(event: dict[str, Any]) -> Path:
    """Return the project root.

    ``CLAUDE_PROJECT_DIR`` is the root even when the session works in a subdirectory or a
    worktree. The event's ``cwd`` follows the working directory, so it is the second choice.

    .. note::
       A session may be opened in a folder that holds the project. That folder is then
       ``CLAUDE_PROJECT_DIR``, and a path of the project read against it matches no guarded
       path, so every guard would allow the call. When the folder that the session names
       holds the project of this hook file, the hook uses that project instead.
    """
    named = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".").resolve()
    return OWN_PROJECT if named in OWN_PROJECT.parents else named


def git_folder(checkout: Path) -> Path | None:
    """Return the git folder that every worktree of *checkout* shares, or ``None``.

    A linked worktree holds a file ``.git`` that states ``gitdir: <main>/.git/worktrees/<x>``.
    The file is read here instead of asking git, because every edit runs this.
    """
    mark = checkout / ".git"
    if mark.is_dir():
        return mark.resolve()
    try:
        text = mark.read_text().strip()
    except (OSError, UnicodeDecodeError):
        return None
    if not text.startswith("gitdir:"):
        return None
    folder = (checkout / text.removeprefix("gitdir:").strip()).resolve()
    return folder.parent.parent if folder.parent.name == "worktrees" else folder


def main_checkout(root: Path) -> Path:
    """Return the main checkout of the repository that *root* is a worktree of, or *root*."""
    shared = git_folder(root)
    return shared.parent if shared is not None and shared.name == ".git" else root


def holding_checkout(root: Path, target: Path) -> Path:
    """Return the checkout of this project that holds *target*, and *root* when none does.

    The lead of a run works in the main checkout, while each parallel row works in a worktree
    of its own (sequencing.md 5.1). ``CLAUDE_PROJECT_DIR`` states the lead's checkout for both,
    so a guard that only looked there would pass every edit of a parallel row.
    """
    shared = git_folder(root)
    for folder in target.resolve().parents:
        if folder == root:
            return root
        if (folder / ".git").exists():
            same = shared is not None and git_folder(folder) == shared
            return folder if same else root
    return root


HOOK_FILE = re.compile(r"""[^\s"']*\.claude/hooks/[\w.-]+\.py""")
OUTER_PREFIX = re.compile(r'd="\$CLAUDE_PROJECT_DIR/([^"]+)"; ')


def _settings(path: Path) -> dict[str, Any]:
    """Return the settings in *path*, or an empty mapping when the file cannot be read."""
    try:
        loaded = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _wired(settings: dict[str, Any], session: Path) -> set[tuple[str, Path]]:
    """Return each pair of an event and the hook file that *settings* runs for it."""
    found: set[tuple[str, Path]] = set()
    hooks = settings.get("hooks")
    for event, groups in (hooks if isinstance(hooks, dict) else {}).items():
        for group in groups if isinstance(groups, list) else []:
            for hook in group.get("hooks", []) if isinstance(group, dict) else []:
                text = " ".join(str(w) for w in [hook.get("command", ""), *hook.get("args", [])])
                owner = OUTER_PREFIX.search(text)
                base = session / owner.group(1) if owner else session
                text = text.replace("${CLAUDE_PROJECT_DIR}", str(base))
                text = text.replace("$CLAUDE_PROJECT_DIR", str(base))
                for name in HOOK_FILE.findall(text):
                    found.add((event, (session / name).resolve()))
    return found


def hook_wiring(root: Path, session: Path) -> str | None:
    """Return a line that counts the project's hooks wired in the settings of the session.

    The project's own ``.claude/settings.json`` states what is expected: each pair of an
    event and a hook file, and each denied command. Claude Code reads the settings of the
    folder that the session was opened in and of the user, so those files say what is wired.
    A hook counts when one of them runs this project's file for the same event. The matchers
    and the managed settings of an organization are not compared. Returns ``None`` when the
    project has no settings to compare with.
    """
    own = _settings(root / ".claude" / "settings.json")
    expected = _wired(own, root)
    if not expected:
        return None
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    loaded = [
        _settings(path)
        for path in (
            config / "settings.json",
            session / ".claude" / "settings.json",
            session / ".claude" / "settings.local.json",
        )
    ]
    wired = set().union(*(_wired(settings, session) for settings in loaded))
    missing = sorted(expected - wired, key=lambda pair: (pair[1].name, pair[0]))
    deny = own.get("permissions", {}).get("deny", [])
    outer = session in root.parents
    present = {
        rule
        for settings in loaded
        for rule in settings.get("permissions", {}).get("deny", [])
        if isinstance(rule, str)
    }
    # tools/outer_folder.py writes a path rule of the project with the project's folder in it.
    moved = f"(./{root.relative_to(session).as_posix()}/" if outer else "(./"
    denied = [r for r in deny if r in present or r.replace("(./", moved) in present]
    line = (
        f"Hooks: {len(expected) - len(missing)} of {len(expected)} of this project's hooks and "
        f"{len(denied)} of {len(deny)} of its denied commands are in the settings that this "
        "session loads."
    )
    if not missing and len(denied) == len(deny):
        return line
    names = ", ".join(f"{path.name} ({event})" for event, path in missing) or "none"
    remedy = (
        f"The session was opened in {session}, a folder around the project, whose settings "
        "do not run them; `python3 tools/outer_folder.py install`, with the user's yes, "
        "wires them there."
        if outer
        else "Restore them in .claude/settings.json of the project."
    )
    return (
        f"{line} Missing hooks: {names}. Every guard that is missing allows what it should "
        f"deny. {remedy}"
    )


def emit(payload: dict[str, Any]) -> None:
    json.dump(payload, sys.stdout)
    sys.stdout.flush()


def context(event_name: str, text: str) -> None:
    """Add context for the model. Use statements of fact; the hooks documentation says that
    text framed as a command to the model is treated as a possible prompt injection."""
    emit({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def git(root: Path, *args: str) -> str | None:
    """Return the output of a git command, or ``None`` when git cannot answer.

    ``None`` and ``""`` are different results. ``""`` means that git ran and reported
    nothing. ``None`` means that the question is unanswered, and a caller must not read it
    as "nothing changed".
    """
    try:
        done = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


class CodeFolders:
    """The folders that hold the project's code, which the gates watch.

    A project declares them in ``pyproject.toml``::

        [tool.research-agent]
        source = ["src", "mypackage"]

    Without that table the gates watch ``src/`` alone, as a generated project lays it out.
    A declared folder that does not exist is reported in :attr:`missing`, so that a gate
    says so instead of passing over a folder that it cannot watch (4.6).
    """

    DEFAULT = ("src",)
    TABLE = re.compile(r"^\[tool\.research-agent\][ \t]*$(.*?)(?=^\[|\Z)", re.M | re.S)
    SOURCE = re.compile(r"^source[ \t]*=[ \t]*\[(.*?)\]", re.M | re.S)

    def __init__(self, root: Path) -> None:
        self.root = root
        declared = self._read(root / "pyproject.toml")
        self.declared = declared is not None
        self.folders = declared or list(self.DEFAULT)
        self.missing = [f for f in self.folders if not (root / f).is_dir()]

    @classmethod
    def _read(cls, path: Path) -> list[str] | None:
        """Return the declared folders, or ``None`` when the file declares none."""
        if not path.is_file():
            return None
        table = cls.TABLE.search(path.read_text(errors="replace"))
        found = cls.SOURCE.search(table.group(1)) if table else None
        if found is None:
            return None
        names = re.findall(r"""["']([^"']+)["']""", found.group(1))
        folders = [n.strip().strip("/") for n in names]
        return [f for f in folders if f and ".." not in Path(f).parts] or None

    def holds(self, rel: Path) -> bool:
        """Return whether the repository-relative path *rel* is inside a code folder."""
        return any(rel.parts[: len(Path(f).parts)] == Path(f).parts for f in self.folders)

    def label(self) -> str:
        """Return the folders as one short phrase for a message, such as ``src/, pkg/``."""
        return ", ".join(f"{f}/" for f in self.folders)

    def problem(self) -> str | None:
        """Return a sentence about the declared folders that do not exist, or ``None``."""
        if not self.missing:
            return None
        names = ", ".join(f"{f}/" for f in self.missing)
        return (
            f"The code folders {names} declared under [tool.research-agent] in pyproject.toml "
            "do not exist, so no gate watches them and whether they hold unreviewed changes "
            "is not-verified. Correct the declaration."
        )


def changed_under(root: Path, folders: list[str] | None = None) -> list[str] | None:
    """Return the paths in the code folders that differ from the last commit.

    Untracked files are included. *folders* defaults to the declared code folders. Returns
    ``None`` when git cannot answer. Before the first commit every file is untracked, so
    every file is reported.
    """
    folders = CodeFolders(root).folders if folders is None else folders
    out = git(root, "status", "--porcelain", "--untracked-files=all", "--", *folders)
    if out is None:
        return None
    paths = []
    for line in out.splitlines():
        path = line[3:].split(" -> ")[-1].strip().strip('"')
        if path and "__pycache__" not in path:
            paths.append(path)
    return sorted(set(paths))


def work_base(root: Path) -> str:
    """Return the commit that the work in the checkout *root* started from.

    In a linked worktree that is the commit where its branch left the main checkout, so the
    work stays visible after it is committed. In the main checkout it is ``HEAD``, and also in
    the worktree of a ticket, whose committed work ``tools/tickets.py end`` judges.
    """
    main = main_checkout(root)
    if main == root or has_ticket(root):
        return "HEAD"
    lead = git(main, "rev-parse", "HEAD")
    base = git(root, "merge-base", "HEAD", lead.strip()) if lead else None
    return base.strip() if base else "HEAD"


def differing(root: Path, base: str, folders: list[str]) -> list[str] | None:
    """Return the tracked paths in *folders* whose content differs from the commit *base*."""
    out = git(root, "diff", "--name-only", "--no-renames", "-z", base, "--", *folders)
    return None if out is None else [path for path in out.split("\0") if path]


def work_under(root: Path, folders: list[str]) -> list[str] | None:
    """Return the paths in *folders* that the work in the checkout *root* changed.

    In the main checkout these are the paths that differ from the last commit. In a linked
    worktree they are the ones that differ from :func:`work_base`, with the new files.
    """
    changed = changed_under(root, folders)
    base = work_base(root)
    if changed is None or base == "HEAD":
        return changed
    since = differing(root, base, folders)
    return None if since is None else sorted({*changed, *since})


VERIFY_MARKER = Path(".claude") / ".verify_gate_state"


def note_start(root: Path, head: str | None = None) -> None:
    """Note the present commit as the one from which ``verify_gate.py`` counts the work.

    A state that the gate has judged at this commit, and a failure, are kept.
    """
    marker = root / VERIFY_MARKER
    head = head or (git(root, "rev-parse", "HEAD") or "").strip()
    before = marker.read_text().split("\n") if marker.is_file() else []
    if not head or before[1:2] == ["fail"] or (before and before[0].startswith(head)):
        return
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{head} start\n")


def hand_worktree(event: dict[str, Any]) -> Path | None:
    """Return the linked worktree in which the session works a row by hand, or ``None``.

    It is the checkout that holds the session's working folder, when that is not the lead's.
    The worktree of a ticket is left out: ``tools/tickets.py end`` judges the work there.
    """
    root = project_dir(event)
    folder = holding_checkout(root, Path(event.get("cwd") or root) / "x")
    return None if folder == root or has_ticket(folder) else folder


def emit_together(root: Path, judged: dict[Path, dict[str, str]]) -> None:
    """Emit what a Stop gate says about several checkouts as one answer.

    *judged* maps a checkout to its answer, which may be empty. What is said about another
    checkout than *root* names its folder.
    """
    said: dict[str, list[str]] = {}
    for folder, payload in judged.items():
        for key in ("reason", "systemMessage"):
            if payload.get(key):
                where = "" if folder == root else f"In the worktree {folder}: "
                said.setdefault(key, []).append(where + payload[key])
    answer = {key: "\n\n".join(texts) for key, texts in said.items()}
    if "reason" in answer:
        answer["decision"] = "block"
    if answer:
        emit(answer)


def state_of(root: Path, paths: list[str]) -> str:
    """Return a hash of the content of *paths*. A deleted file contributes its absence."""
    digest = hashlib.sha256()
    for rel in sorted(paths):
        target = root / rel
        digest.update(rel.encode())
        digest.update(target.read_bytes() if target.is_file() else b"<absent>")
    return digest.hexdigest()[:16]


READ_ONLY = {"cat", "ls", "head", "tail", "grep", "rg", "wc", "diff", "sha256sum", "stat", "file"}
READ_ONLY_GIT = frozenset({"diff", "log", "show", "status", "blame"})


REDIRECT = re.compile(r">+[|&]?[ \t]*(\S+)")


def _text_may_write(command: str, name: str, git_allowed: frozenset[str]) -> bool:
    """Judge a command that cannot be read as shell code by its plain text."""
    if any(name in target for target in REDIRECT.findall(command)):
        return True
    command = re.sub(r"\d*>+[ \t]*&?\S+", " ", command)
    for part in re.split(r"&&|\|\||[;|\n]", command):
        words = part.split()
        if not words or name not in part:
            continue
        if words[0] == "git" and len(words) > 1 and words[1] in git_allowed:
            continue
        if words[0] not in READ_ONLY:
            return True
    return False


def shell_may_write(
    command: str, folder: Path, git_allowed: frozenset[str] = READ_ONLY_GIT
) -> bool:
    """Return whether a shell command that names *folder* may write to it.

    A redirection whose target names *folder* counts as a write, also inside a quoted text,
    and so does every program that is not in the short list of readers. A redirection to
    another place, such as ``2>/dev/null``, does not, and neither does the message of a commit.
    Python code that is written out in the command passes when it is sure to read only
    (``_shell.only_reads``). *git_allowed* holds the git subcommands that the caller accepts.
    """
    name = folder.as_posix()
    try:
        found = parts(command)
    except ShellError:
        return _text_may_write(command, name, git_allowed)
    for part in found:
        texts = [*part.quoted, *part.bodies]
        targets = [*part.writes, *(t for text in texts for t in REDIRECT.findall(text))]
        if any(name in target for target in targets):
            return True
        if not part.names(name) or (part.python and only_reads(part.python)):
            continue
        if any(name in body for body in part.bodies):
            return True
        words = part.words
        if words[:1] == ["git"] and len(words) > 1 and words[1] in git_allowed:
            continue
        if words and words[0] not in READ_ONLY:
            return True
    return False


def step_records(root: Path) -> Any:
    """Return the ``StepRecords`` of the project, or ``None`` when the tool is absent.

    The parser lives in ``tools/step_record.py`` so that the hooks, pre-commit and CI read
    a record in the same way.
    """
    tools = root / "tools"
    if not (tools / "step_record.py").is_file():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import step_record

    return step_record.StepRecords(root)


def _tickets() -> Any:
    """Return the module ``tools/tickets.py`` of this project, or ``None`` when it is absent."""
    tools = OWN_PROJECT / "tools"
    if not (tools / "tickets.py").is_file():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import tickets

    return tickets


def reopened(root: Path) -> str:
    """Return the record of the ticket in *root* that is reopened and in work (5.12), or ``""``."""
    module = _tickets()
    return "" if module is None else str(module.Tickets(root).reopened_in(root))


def has_ticket(root: Path) -> bool:
    """Return whether the checkout *root* is the worktree of a ticket (5.12)."""
    module = _tickets()
    return module is not None and any(
        t.folder.resolve() == root for t in module.Tickets(root).all()
    )


def review_lines(root: Path) -> str | None:
    """Return what a review record needs for the ticket in *root*, or ``None`` without one (5.12).

    A ticket is reviewed on its committed work, so the state does not vanish with the commit.
    """
    module = _tickets()
    if module is None:
        return None
    try:
        said = module.Tickets(root).review_lines(root)
    except module.TicketError as exc:
        print(f"There is no state to review yet: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    return None if said is None else str(said)


def filed_reviews(root: Path, state: str) -> int:
    """Return how many reviews of *state* a reviewer filed in *root*.

    A review counts when the reviewing agent filed it and its record still reads as it was
    filed (``tools/proof.py``). A record that the author of the work wrote does not, and
    without the tool no review counts.
    """
    tools = OWN_PROJECT / "tools"
    if not (tools / "proof.py").is_file():
        return 0
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import proof

    return len(proof.Receipts(root).reviews(state))


def run_summary(root: Path) -> str | None:
    """Return the state of an unattended run that this machine has open, or ``None``."""
    module = _tickets()
    return None if module is None else module.Tickets(root).summary()


def task_queue_summary(root: Path) -> str | None:
    """Return the one-line summary of ``docs/plan/queue.md``, or ``None`` when it cannot.

    The parser lives in ``tools/task_queue.py``, so that pre-commit, CI and this hook read the
    table in the same way. A table that does not parse is reported as such.
    """
    tools = root / "tools"
    if not (tools / "task_queue.py").is_file():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import task_queue

    try:
        return str(task_queue.TaskQueue(root).summary())
    except task_queue.QueueError as exc:
        return f"The task queue cannot be read: {exc}"


def waiting_summary(root: Path) -> str | None:
    """Return one line on what waits for the user, or ``None`` when nothing waits.

    The reader lives in ``tools/waiting.py``, so that the hook and the skills name the same
    items. A project whose tool is absent, or that nobody is waiting on, gets no line.
    """
    tools = root / "tools"
    if not (tools / "waiting.py").is_file():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import waiting

    try:
        items = waiting.Waiting(root)
    except OSError as exc:
        return f"What waits on the user cannot be read: {exc}"
    return items.summary() if items.items else None


def feedback_text(root: Path, message: str | None = None) -> str | None:
    """Return what ``memory/feedback.jsonl`` holds for the agent, or ``None`` when nothing.

    Without *message*, return the summary for SessionStart. With *message*, return the notes
    whose topic the message mentions, for UserPromptSubmit. The parser lives in
    ``tools/feedback.py``, so that pre-commit, CI and the hooks read the record in the same
    way. A record that does not parse is reported as such.
    """
    tools = root / "tools"
    if not (tools / "feedback.py").is_file():
        return None
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import feedback

    try:
        log = feedback.FeedbackLog(root)
        if message is None:
            return str(log.summary())
        found = log.match(message)
    except feedback.FeedbackError as exc:
        return f"memory/feedback.jsonl cannot be read: {exc}"
    if not found:
        return None
    return (
        "memory/feedback.jsonl holds notes on what the user said before, whose topics share "
        "words with this message:\n"
        + "\n".join(f"- {note.line()}" for note in found)
        + "\nWhen this message gives the same answer again, `python3 tools/feedback.py "
        "confirm <id>` records it; when it gives a different answer, `revise` records that "
        "(memory-and-data.md 6.9)."
    )


def placeholders_in(text: str) -> int:
    """Count the YAML values in *text* that are still ``TODO``. Comments are not values."""
    count = 0
    for line in text.splitlines():
        body = line.split("#", 1)[0].strip()
        if ":" in body:
            value = body.split(":", 1)[1]
        elif body.startswith("-"):
            value = body.lstrip("-")
        else:
            continue
        if value.strip().strip("'\"").upper().startswith("TODO"):
            count += 1
    return count


def environment_failures(root: Path) -> list[str]:
    """Return the failures of ``tools/environment.py check``, or none when the tool is absent.

    The check lives in the tool, so that the hooks and the user's own command agree.
    """
    tools = root / "tools"
    if not (tools / "environment.py").is_file():
        return []
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    import environment

    failures, _notes = environment.check(root, compute=False)
    return list(failures)


def phase(root: Path) -> tuple[str, list[str]]:
    """Return the phase of the project and what is still open before the next phase.

    The phases are ``setup``, ``planning`` and ``implementation``. The phase is read from
    two files, so that a new session reaches the same answer as the session before it.
    Setup ends when ``.local/environment.json`` passes ``tools/environment.py check``
    (5.0), not when the file merely exists.
    """
    # The record is untracked, so a worktree made by hand has none: the main checkout's counts.
    machine = root if (root / ".local" / "environment.json").is_file() else main_checkout(root)
    if not (machine / ".local" / "environment.json").is_file():
        return "setup", [".local/environment.json is absent (/onboard writes it)"]
    failures = environment_failures(machine)
    if failures:
        return "setup", [
            f".local/environment.json fails `python3 tools/environment.py check` "
            f"({len(failures)} problem(s); first: {failures[0]})"
        ]
    plan = root / "docs" / "plan" / "PLAN.md"
    if not plan.is_file():
        return "planning", ["docs/plan/PLAN.md is absent (/plan-project writes it)"]
    stated = False
    for line in plan.read_text(errors="replace").splitlines():
        if line.lower().startswith("status:"):
            stated = line.split(":", 1)[1].strip().lower().startswith("approved")
            break
    if not stated:
        return "planning", ["docs/plan/PLAN.md does not have the line `Status: approved`"]
    if step_records(root) is not None:
        import step_record

        if not step_record.plan_approved(root):
            return "planning", [
                "docs/plan/PLAN.md states `Status: approved`, and docs/plan/approvals.jsonl "
                "holds no approval of the plan by the user (`python3 tools/approve.py` "
                "lists what waits for them)"
            ]
    return "implementation", []

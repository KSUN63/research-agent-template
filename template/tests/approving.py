"""Approve, in the tests, as the user does.

A fixture writes a plan or a step record with `Status: approved`, as an approval would leave
it. The line alone approves nothing (``tools/approvals.py``), so the fixture then calls
``adopt``, which records what the files state as entries of the user. These helpers call the
function that the hook of the question prompt and the terminal command call once the user
has answered.
"""

import contextlib
import io
import os
import pty
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approve  # noqa: E402
import step_record  # noqa: E402

USER = "A. Author"


def _approve(repo: Path, found: list[approve.Pending], by: str) -> str:
    """Record the user's approval of *found*; return the list as the tool shows it."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        approve.show(found)
        assert not found or approve.record(repo, found, by) is not None, said.getvalue()
    return said.getvalue()


def adopt(repo: Path, by: str = USER) -> str:
    """Approve everything that the files of *repo* state as text; return what was listed."""
    return _approve(repo, approve.Desk(repo).adoptable(), by)


def sign_record(repo: Path, name: str, by: str = USER) -> None:
    """Approve the registration of the step record *name* as it now reads, as the user does.

    The line `Registered` gets the hash of the registration, as the approval writes it.
    """
    path = repo / step_record.FOLDER / name
    record = step_record.StepRecord.read(path)
    record = record.with_field("Registered", record.registration_hash())
    path.write_text(record.text)
    with contextlib.redirect_stdout(io.StringIO()):
        item = step_record.record_item(record)
        assert step_record.record_decision(repo, [item], by) is not None


def sign_all(repo: Path, by: str = USER) -> str:
    """Approve everything that waits for the user in *repo*; return what was listed."""
    return _approve(repo, approve.Desk(repo).pending(), by)


def allow(repo: Path, *paths: str, reason: str = "The template was updated") -> None:
    """Ask for a change of *paths* outside every task, as an agent does, and approve it."""
    import tasks

    with contextlib.redirect_stdout(io.StringIO()):
        tasks.of(repo).note(list(paths), reason, task=0)
    asked = [p for p in approve.Desk(repo).pending() if p.items[0].get("what") == "exception"]
    assert asked, "the request of the change waits for the user"
    _approve(repo, asked, USER)


@contextlib.contextmanager
def typing_yes() -> Iterator[None]:
    """Answer ``yes`` for the user where a test calls a command of the user as a function."""
    asks = step_record.typed_yes
    step_record.typed_yes = lambda what: True
    try:
        yield
    finally:
        step_record.typed_yes = asks


def as_user(
    command: list[str], cwd: Path, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run *command* on a terminal of its own and type ``yes``, as the user does.

    The commands that approve in the user's name refuse to run without a terminal, so a test
    of what the user does gives them one.
    """
    master, slave = pty.openpty()
    try:
        os.write(master, b"yes\n")
        done = subprocess.run(
            command, cwd=cwd, stdin=slave, capture_output=True, text=True, check=False, env=env
        )
    finally:
        os.close(master)
        os.close(slave)
    return done


def is_users(args: tuple[str, ...] | list[str]) -> bool:
    """Return whether *args* name a command that approves in the user's name."""
    words = set(args)
    step = any("step_record.py" in word for word in args) and words & {"approve", "accept"}
    desk = any("approve.py" in word for word in args) and words & {"sign", "adopt"}
    return bool(step or desk)

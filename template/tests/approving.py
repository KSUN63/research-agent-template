"""Sign, in the tests, the approvals that a fixture wrote as lines of text.

A fixture writes a plan or a step record with `Status: approved`, as a person's command would
leave it. The line alone approves nothing (``tools/approvals.py``), so the fixture then calls
``adopt``, which signs what the files state with the key of the tests.
"""

import contextlib
import io
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import approve  # noqa: E402
import step_record  # noqa: E402

USER = "A. Author"


def adopt(repo: Path, by: str = USER) -> str:
    """Sign every approval that the files of *repo* state as text; return what the tool said."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        done = approve.cmd_adopt(repo, by)
    assert done == 0, said.getvalue()
    return said.getvalue()


def sign_record(repo: Path, name: str, by: str = USER) -> None:
    """Sign the registration of the step record *name* as it now reads, as the user does.

    The line `Registered` gets the hash of the registration, as the user's command writes it.
    """
    path = repo / step_record.FOLDER / name
    record = step_record.StepRecord.read(path)
    record = record.with_field("Registered", record.registration_hash())
    path.write_text(record.text)
    with contextlib.redirect_stdout(io.StringIO()):
        assert step_record.sign(repo, [step_record.record_item(record)], by) is not None


def sign_all(repo: Path, by: str = USER) -> str:
    """Sign everything that waits for the user in *repo*; return what the tool said."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        done = approve.cmd_sign(repo, ["all"], by)
    assert done == 0, said.getvalue()
    return said.getvalue()

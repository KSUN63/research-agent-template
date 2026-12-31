import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

TESTS = Path(__file__).parent
ROOT = TESTS.parent
sys.path.insert(0, str(TESTS))  # makes `battery` importable from every test module

from known_failures import KnownFailures  # noqa: E402
from subset_count import SubsetCount  # noqa: E402


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add the option of the known failing tests (``.baseline.json``)."""
    KnownFailures.add_option(parser)


def pytest_configure(config: pytest.Config) -> None:
    """Hold the known failing tests, and show how many tests a marker expression selected.

    ``.baseline.json`` lists the known failing tests, which run as strict expected failures.
    """
    config.pluginmanager.register(KnownFailures(config), "known-failures")
    config.pluginmanager.register(SubsetCount(config), "subset-count")


@pytest.fixture(scope="session", autouse=True)
def approval_key(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A signing key for the approvals that the tests make (``tools/approvals.py``).

    The key has no passphrase, so that a test can sign without a person, and the variable
    ``APPROVAL_UNPROTECTED_KEY`` says so to the tools. A test of what an agent can do takes
    the two variables away again, because an agent has neither the user's key nor that excuse.
    """
    key = tmp_path_factory.mktemp("approval-key") / "key"
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "tests", "-f", str(key)],
        check=True,
        capture_output=True,
    )
    before = {name: os.environ.get(name) for name in ("APPROVAL_KEY", "APPROVAL_UNPROTECTED_KEY")}
    os.environ.update(APPROVAL_KEY=str(key), APPROVAL_UNPROTECTED_KEY="1")
    yield key
    for name, value in before.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


@pytest.fixture
def repo_root() -> Path:
    """The root of this repository."""
    return ROOT


@pytest.fixture
def local_data() -> Path:
    """The folder of untracked test inputs.

    A test that uses this fixture carries ``@pytest.mark.local_data``. When the folder holds
    no data file the test fails. It does not skip, because a skip is read as a pass.
    """
    folder = TESTS / "data_local"
    if not any(p.is_file() and p.name != "README.md" for p in folder.rglob("*")):
        pytest.fail(
            f"{folder} holds no data file. data/manifest.jsonl lists the files and their "
            'sources. Deselect these tests with -m "not local_data".'
        )
    return folder

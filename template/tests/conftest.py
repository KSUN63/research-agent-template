import sys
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

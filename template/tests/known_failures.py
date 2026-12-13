"""Known failing tests, held to their node ids as strict expected failures.

A folder that adopts the template may have tests that fail before any new work starts. The
section ``tests`` of ``.baseline.json`` lists each one by its pytest node id with a reason,
and this plugin marks exactly those tests ``xfail(strict=True)``. Every other test must
pass, a listed test that starts to pass fails the run until its entry is removed, and a
listed test that no longer exists fails the run, so the list can only shrink.

``tests/conftest.py`` registers the plugin. A project whose tests live outside ``tests/``
registers it in a ``conftest.py`` at the repository root instead.

``pytest --known-failures-out <file>`` writes the node ids of the tests that failed in the
run to ``<file>``, for ``tools/baseline.py init --failing-tests <file>``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

BASELINE_NAME = ".baseline.json"


class KnownFailures:
    """The pytest plugin that applies the list of known failing tests."""

    OPTION = "--known-failures-out"

    def __init__(self, config: pytest.Config) -> None:
        self.root = config.rootpath
        self.out: str | None = config.getoption(self.OPTION)
        self.known = self.read(self.root / BASELINE_NAME)
        self.failed: set[str] = set()

    @classmethod
    def add_option(cls, parser: pytest.Parser) -> None:
        """Add the option that writes the failing node ids."""
        parser.addoption(
            cls.OPTION,
            metavar="FILE",
            default=None,
            help="write the node ids of the failing tests to FILE, for tools/baseline.py init",
        )

    @staticmethod
    def read(path: Path) -> dict[str, str]:
        """Read the known failing tests; an absent file lists none.

        Raises
        ------
        pytest.UsageError
            When the file cannot be read or an entry has no reason.
        """
        if not path.exists():
            return {}
        try:
            tests = json.loads(path.read_text(encoding="utf-8")).get("tests", {})
        except (OSError, ValueError, AttributeError) as error:
            raise pytest.UsageError(f"{path.name} cannot be read: {error}") from error
        if not isinstance(tests, dict) or not all(
            isinstance(reason, str) and reason.strip() for reason in tests.values()
        ):
            raise pytest.UsageError(f"{path.name}: each known failing test needs a reason")
        return tests

    @pytest.hookimpl(tryfirst=True)
    def pytest_collection_modifyitems(self, items: list[pytest.Item]) -> None:
        """Mark the listed tests, and refuse a listed test that no longer exists."""
        collected = {item.nodeid for item in items}
        files = {node.split("::")[0] for node in collected}
        missing = [
            node
            for node in sorted(self.known)
            if node not in collected
            and (node.split("::")[0] in files or not (self.root / node.split("::")[0]).exists())
        ]
        if missing:
            raise pytest.UsageError(
                f"{BASELINE_NAME} lists tests that no longer exist; remove them: "
                + ", ".join(missing)
            )
        for item in items:
            reason = self.known.get(item.nodeid)
            if reason is not None:
                item.add_marker(
                    pytest.mark.xfail(
                        strict=True,
                        reason=f"known failure in {BASELINE_NAME}: {reason}. "
                        "When it passes, remove its entry",
                    )
                )

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Remember each test that failed, in any phase."""
        if report.failed:
            self.failed.add(report.nodeid)

    def pytest_sessionfinish(self) -> None:
        """Write the failing node ids when the option asks for them."""
        if self.out:
            text = json.dumps(sorted(self.failed), indent=2)
            Path(self.out).write_text(text + "\n", encoding="utf-8")

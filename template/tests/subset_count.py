"""Show how many tests a marker expression selected of those collected.

CI runs the CI-safe subset, ``-m "not compute and not local_data"`` (``sequencing.md`` 5.2).
When no test carries either marker, that subset is the whole suite, and a run of it looks the
same as a run of a subset. This plugin prints both counts, so that the reader can see it.

With ``-n`` the run is split over worker processes. Each worker collects the whole suite and
counts it, and only the process that prints the summary has no counts of its own. The worker
hands its counts over at the end of its session, and the one that prints keeps the largest
pair, because every worker counted the same suite.
"""

from __future__ import annotations

import pytest


class SubsetCount:
    """Count the tests that a marker expression deselected, and print both counts."""

    def __init__(self, config: pytest.Config) -> None:
        self.expression = str(config.getoption("markexpr", "") or "")
        self.deselected = 0
        self.selected = 0

    def pytest_deselected(self, items: list[pytest.Item]) -> None:
        """Add the tests that a selection left out."""
        self.deselected += len(items)

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Keep the number of tests that will run."""
        self.selected = len(session.items)

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        """Hand this worker's counts to the process that prints the summary."""
        output = getattr(session.config, "workeroutput", None)
        if output is not None:
            output["subset_count"] = (self.selected, self.deselected)

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node: object, error: object) -> None:
        """Take the counts of a worker that has finished, when ``-n`` split the run."""
        counts = getattr(node, "workeroutput", {}).get("subset_count")
        if counts:
            self.selected = max(self.selected, int(counts[0]))
            self.deselected = max(self.deselected, int(counts[1]))

    def pytest_terminal_summary(self, terminalreporter: pytest.TerminalReporter) -> None:
        """Print both counts when a marker expression chose the tests."""
        if not self.expression:
            return
        collected = self.selected + self.deselected
        line = f"-m {self.expression!r} selected {self.selected} of {collected} collected tests"
        if collected and not self.deselected:
            line += (
                "; the subset is the whole suite, because no collected test carries a marker "
                "that the expression leaves out"
            )
        terminalreporter.write_line(line + ".")

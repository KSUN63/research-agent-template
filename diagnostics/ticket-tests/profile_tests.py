"""A pytest plugin that shows which processes and copies the time of a test file goes into.

Usage, in a generated project whose environment is built::

    PYTHONPATH=<this folder> uv run pytest tests/test_tickets.py -q -p profile_tests

It times every ``subprocess.run`` and every ``shutil.copytree`` that the tests start, sorts
them by what they ran and by the phase of the test, and prints one line for each kind. With
``-n`` each worker counts its own calls, and the process that prints adds them up. The time is
the time of the worker processes added together, and not the wall clock.

With ``PROFILE_EACH=<seconds>`` in the environment it also prints, as they end, the calls that
took at least that long. That shows the order of a few long commands, without ``-n``.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest


def kind_of(command: object) -> str:
    """Return a short name for a command: ``git commit``, ``tickets.py start``, ``stop_gate.py``."""
    if not isinstance(command, list) or not command:
        return "other"
    words = [str(word) for word in command]
    if words[0] == "git":
        rest = iter(words[1:])
        for word in rest:
            if word == "-c":
                next(rest, None)
            elif not word.startswith("-"):
                return f"git {word}"
        return "git"
    script = next((Path(word).name for word in words if word.endswith(".py")), "")
    if script == "tickets.py":
        after = words[[Path(word).name for word in words].index(script) + 1 :]
        return f"tickets.py {after[0]}" if after else script
    return script or Path(words[0]).name


class Profile:
    """The seconds and the number of calls of each kind, in each phase of the tests."""

    def __init__(self) -> None:
        self.phase = "outside"
        self.calls: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])
        self.each = float(os.environ.get("PROFILE_EACH") or "inf")
        self.inside: set[str] = set()  # copytree calls itself for each folder

    def timed(self, call: Callable[..., Any], name: Callable[..., str]) -> Callable[..., Any]:
        """Return *call* with its time added to the kind that *name* gives it."""

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            what = name(*args, **kwargs)
            if what in self.inside:
                return call(*args, **kwargs)
            self.inside.add(what)
            began = time.perf_counter()
            try:
                return call(*args, **kwargs)
            finally:
                self.inside.discard(what)
                took = time.perf_counter() - began
                kept = self.calls[f"{self.phase}|{what}"]
                kept[0] += 1
                kept[1] += took
                if took >= self.each:
                    print(f"{took:7.1f} s  {what}", file=sys.__stderr__, flush=True)

        return wrapped

    def _during(self, phase: str) -> Iterator[None]:
        self.phase = phase
        began = time.perf_counter()
        yield
        kept = self.calls[f"{phase}|all of it"]
        kept[0] += 1
        kept[1] += time.perf_counter() - began
        self.phase = "outside"

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_setup(self) -> Iterator[None]:
        """Count what the fixtures of a test start."""
        yield from self._during("setup")

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self) -> Iterator[None]:
        """Count what the test itself starts."""
        yield from self._during("call")

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_teardown(self) -> Iterator[None]:
        """Count what the cleaning up starts."""
        yield from self._during("teardown")

    def pytest_sessionfinish(self, session: pytest.Session) -> None:
        """Hand the counts of a worker to the process that prints."""
        output = getattr(session.config, "workeroutput", None)
        if output is not None:
            output["profile"] = {name: list(kept) for name, kept in self.calls.items()}

    @pytest.hookimpl(optionalhook=True)
    def pytest_testnodedown(self, node: object, error: object) -> None:
        """Add the counts of a worker that has finished."""
        for name, (count, seconds) in getattr(node, "workeroutput", {}).get("profile", {}).items():
            self.calls[name][0] += count
            self.calls[name][1] += seconds

    def pytest_terminal_summary(self, terminalreporter: Any) -> None:
        """Print one line for each kind, the slowest first."""
        write = terminalreporter.write_line
        write(f"{'phase':9} {'calls':>6} {'seconds':>8} {'each':>9}  what")
        for name, (count, seconds) in sorted(self.calls.items(), key=lambda kept: -kept[1][1]):
            phase, what = name.split("|", 1)
            if count:
                each = f"{1000 * seconds / count:6.0f} ms"
                write(f"{phase:9} {count:6.0f} {seconds:8.1f} {each:>9}  {what}")


def pytest_configure(config: pytest.Config) -> None:
    """Start counting before the first test is collected."""
    profile = Profile()
    subprocess.run = profile.timed(subprocess.run, lambda *a, **k: kind_of(a[0] if a else None))
    shutil.copytree = profile.timed(shutil.copytree, lambda *a, **k: "copytree")
    config.pluginmanager.register(profile, "profile-of-tests")

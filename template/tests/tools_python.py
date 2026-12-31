"""The interpreter that starts the hooks and the tools in the tests.

Claude Code starts each hook as ``python3``, and the guides start the tools in the same way.
That is the interpreter of the machine, which can be older than the interpreter of the
project, so the hooks and the tools must run under it. ``TOOLS_PYTHON`` names such an
interpreter, and the tests then start every hook and every tool under it::

    TOOLS_PYTHON=/usr/bin/python3 uv run pytest

Without the variable, the hooks and the tools start under the interpreter of the tests.
``tools/baseline.py`` is the exception: it needs ruff and mypy, so it always runs under the
interpreter of the project.
"""

import os
import sys

PYTHON = os.environ.get("TOOLS_PYTHON") or sys.executable

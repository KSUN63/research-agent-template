"""Build the research map for each trial project and check the page.

Writes each page to out/<name>.html (untracked) and prints, for each project, the node
count, the cited paths not found, and whether the page script parses under node.
"""

from __future__ import annotations

import re
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent.parent / "template" / "tools" / "notebook.py"
TRIALS = Path(os.environ.get("TRIALS_DIR", "trials"))  # the folder that holds the trials
PROJECTS = ("new-project", "existing-folder", "sar-explore-port")


def script_parses(page: str, scratch: Path) -> str:
    """Return whether node parses the inline script of *page*."""
    if shutil.which("node") is None:
        return "not-verified (no node)"
    body = re.findall(r"<script>(.*?)</script>", page, flags=re.DOTALL)[-1]
    path = scratch / "page.js"
    path.write_text(body)
    done = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
    return "parses" if done.returncode == 0 else f"FAILS: {done.stderr.strip()[:200]}"


def main() -> int:
    """Build and report each map; exit 1 when a build or a parse fails."""
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    failed = 0
    for name in PROJECTS:
        root = TRIALS / name
        if not root.is_dir():
            print(f"{name}: not-verified (folder absent)")
            continue
        # The tool imports step_record.py from its own folder, so the template's copy is used.
        page_path = out / f"{name}.html"
        build = subprocess.run(
            [sys.executable, str(TOOL), "--root", str(root), "build", "--out", str(page_path)],
            capture_output=True,
            text=True,
        )
        check = subprocess.run(
            [sys.executable, str(TOOL), "--root", str(root), "check"],
            capture_output=True,
            text=True,
        )
        parse = script_parses(page_path.read_text(), out) if build.returncode == 0 else "no page"
        failed += build.returncode != 0 or not parse.startswith(("parses", "not-verified"))
        print(f"{name}: build exit {build.returncode}; {build.stdout.strip() or build.stderr.strip()}")
        print(f"  check exit {check.returncode}: {check.stderr.strip() or 'no missing path'}")
        print(f"  page script: {parse}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

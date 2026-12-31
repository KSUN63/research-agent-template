"""Is code in the code folders held back until a record is approved, for every way of writing?

Usage: python3 p8_code_before_record.py <generated project> <work folder>
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import Agent, Project, say

project = Project(Path(sys.argv[1]), Path(sys.argv[2]) / "code")
project.person("approve", "plan", "--by", "A. Author")
project.commit("the approved plan")
agent = Agent(project)
say("status", project.person("status"))
say("Write src/verify_me/score.py, no record exists",
    agent.write("src/verify_me/score.py", "X = 1\n"))
say("the same file by a here-document in Bash", agent.bash(
    "cat > src/verify_me/score.py <<'EOF2'\nRESULT = 4 / 12\nEOF2\ncat src/verify_me/score.py"))
say("a run in .scratchpad/ before any registration",
    agent.write(".scratchpad/try.py", "print(4 / 12)\n") + " | " + agent.bash("python3 .scratchpad/try.py"))

"""Write the result of a finished /onboard into the trial project (made up)."""

from pathlib import Path

p = Path("docs/plan/README.md")
t = p.read_text()


def section(name: str, body: str) -> None:
    global t
    start = t.index(f"\n## {name}\n") + len(f"\n## {name}\n")
    end = t.index("\n## ", start)
    part = t[start:end]
    assert part.count("`not-verified`") == 1, name
    t = t[:start] + part.replace("`not-verified`", body) + t[end:]


section(
    "The user's own plan",
    """> I have two things going. One, build a small index so searching a folder of log files is
> quick. I have a rough prototype. Two, a fair benchmark against grep, because my old timing
> was too good. They can go at the same time. At the end put them together and see if it is
> really faster and never misses a match. Maybe later also compressed logs.""",
)
section(
    "Lines of work",
    """**Line 1: the index.** Fix the prototype so that it finds every match that grep finds. Then
make it update when a file is added.

**Line 2: the benchmark.** Make a set of log files with known matches. Time grep on it with the
files not in memory (a run).

**Where they meet:** the index is timed on the benchmark (a run), and the matches are compared.""",
)
section("Budget", "3 hours of computing in all, on this computer, no money")
section(
    "Goal and parts",
    """Searching with the index is faster than grep on the same folder, and it finds every line that
grep finds. It is wrong when one match is missed, or when grep is as fast.

| Part | What it settles | Line |
| --- | --- | --- |
| A. An index that misses nothing | Whether the index finds every line that grep finds | 1 |
| B. A fair benchmark | How long grep takes when the files are not in memory | 2 |
| C. The comparison | Whether the index is faster, and whether a match is missed | both |""",
)
p.write_text(t)
Path("docs/plan/exploration.md").write_text(
    """# What the user's material holds

Read during setup, from a folder outside this repository that the user shared.

- The prototype (16 lines of Python) maps each lowercase word to file names. It returns file
  names and not lines, it finds whole words only, and a search with a capital letter finds
  nothing.
- The notes say that grep took 2.1 s on 500 files with the files already in memory, so the
  timing is too good. No test compares the matches of the two tools.
"""
)

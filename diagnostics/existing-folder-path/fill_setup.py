"""Write what setup records on the new route for an existing folder (made up).

Usage: ``python3 fill_setup.py talk`` writes what `/onboard` part 1 steps 1 to 4 record and
the map that step 3 draws while the user talks, before anything in the folder is read.
``python3 fill_setup.py filled`` writes what `/adopt` records and the map that step 9 draws
again with what the reading found. The user was unsure about one step, which is marked
"To revisit" on both maps.
"""

import sys
from pathlib import Path

GLANCE_HEAD = "| Row | In plain words | Why it is needed | How it helps | Needed or optional |\n"
GLANCE_HEAD += "| --- | --- | --- | --- | --- |\n"
STEPS_HEAD = "| # | Step | Done when | Tier | Tests | Resource | Status | Branch / PR | Blocked by |\n"
STEPS_HEAD += "| --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
ROW_1_STEP = (
    "| 1 | CI runs the CI-safe subset and fails on a broken commit | `docs/plan/ci.md` records "
    "the red run and the green run | load-bearing | the workflow itself | none | open | — |"
)
ROW_2_STEP = (
    "| 2 | One unit runs from input to ledger row, all other parts stubbed | `not-verified` | "
    "standard | `not-verified` | `not-verified` | open | — | 1 |"
)
ROW_1 = (
    "| 1 | Make the automatic checks catch a broken change | Without them, a mistake can enter "
    "the main version and go unnoticed | Every later result is checked the same way, so a "
    "number can be trusted | needed |"
)


def step(n: int, text: str, blocked: str, tier: str = "standard") -> str:
    """Return one row of the Steps table of an outline."""
    return (
        f"| {n} | {text} | `not-verified` | {tier} | `not-verified` | `not-verified` | open | — "
        f"| {blocked} |"
    )


def replace_between(text: str, start: str, end: str, body: str) -> str:
    """Replace what lies between two markers, keeping the markers."""
    i = text.index(start) + len(start)
    return text[:i] + body + text[text.index(end, i) :]


def write_outline(glance: str, rows: list[str], overview: str, steps: list[str]) -> None:
    """Write an outline of the path into the plan, as /onboard step 3 or 9 does."""
    plan = Path("docs/plan/PLAN.md")
    p = plan.read_text()
    p = p.replace("Status: draft", "Status: outline", 1)
    p = replace_between(p, "TL;DR:", "\n## Overview", " " + glance + "\n\n" + GLANCE_HEAD + "\n".join(rows) + "\n")
    p = replace_between(p, "| Part | What it settles | Rows |\n| --- | --- | --- |\n", "\n## End goal", overview)
    p = replace_between(p, STEPS_HEAD, "\n\nRow 1 states", "\n".join(steps))
    plan.write_text(p)


def section(text: str, name: str, body: str) -> str:
    """Replace the one `not-verified` marker of a section of the plan's README."""
    start = text.index(f"\n## {name}\n") + len(f"\n## {name}\n")
    end = text.index("\n## ", start)
    part = text[start:end]
    assert part.count("`not-verified`") == 1, name
    return text[:start] + part.replace("`not-verified`", body) + text[end:]


def talk() -> None:
    """Steps 1 to 4 of /onboard: the user's plan, its lines of work, the budget, the map."""
    readme = Path("docs/plan/README.md")
    t = readme.read_text()
    t = section(
        t,
        "The user's own plan",
        """> The old roadmap was about a bigger model and a web page. What I really need first is a
> fair test: hold out whole scaffolds, because a random split lets similar molecules leak.
> Then see whether the model beats a baseline with one descriptor. Maybe a graph model
> after that, I am not sure it is worth it. The web page can wait.""",
    )
    t = section(
        t,
        "Lines of work",
        """One line, because each step needs the result of the one before it.

1. Split the public data by scaffold, so that no test molecule shares a scaffold with a
   training molecule.
2. Train the model and the one-descriptor baseline on that split, and compare them (a run).
3. To revisit: a graph model. The user is unsure it is worth it. The comparison of step 2
   settles it: it is tried only if the model does not clearly beat the baseline.""",
    )
    t = t.replace("Limit: `not-verified`", "Limit: 2 hours of computing on this computer, no money")
    readme.write_text(t)
    write_outline(
        "First we make the automatic checks catch a broken change. Then we split the data so "
        "that the test molecules are unlike the training ones, and see whether the model beats "
        "a simple baseline there.",
        [
            ROW_1,
            "| 2 | Build the smallest working version, from one input to one recorded result | It "
            "shows that the whole path works before any part is made larger | Each later step "
            "adds to a version that already runs | needed |",
            "| 3 | Split the data so that no test molecule shares a scaffold with a training "
            "molecule | A random split lets similar molecules leak into the test | The comparison "
            "then measures prediction on new scaffolds | needed |",
            "| 4 | Train the model and a one-descriptor baseline on that split and compare them | "
            "This is the test of the end goal | It shows whether the model beats the baseline | "
            "needed |",
            "| 5 | To revisit: try a graph model, only if the model does not clearly beat the "
            "baseline | The user is not sure it is worth the time | It could rescue the goal if "
            "the simple model falls short | optional |",
        ],
        "| Shared first steps | A broken commit fails CI, and one unit runs end to end | 1, 2 |\n"
        "| The line of work | Whether a model beats the baseline on new scaffolds | 3, 4, 5 |\n",
        [
            ROW_1_STEP + " — |",
            ROW_2_STEP,
            step(3, "Split the data by scaffold", "2"),
            step(4, "Train the model and the baseline on the split and compare them (a run)", "3", "load-bearing"),
            step(5, "Only if row 4 shows no clear gain: try a graph model (a run)", "4"),
        ],
    )


def filled() -> None:
    """What /adopt records, and the map that /onboard step 9 draws again."""
    readme = Path("docs/plan/README.md")
    readme.write_text(
        section(
            readme.read_text(),
            "Goal and parts",
            """A model trained on public solubility data predicts the solubility of unseen scaffolds better
than a one-descriptor baseline. It is wrong when the baseline is as good on the held-out
scaffolds.

| Part | What it settles |
| --- | --- |
| A. A fair test | Whether the test molecules are unlike the training molecules |
| B. The comparison | Whether the model beats the baseline on the held-out scaffolds |""",
        )
    )
    Path("docs/plan/adoption.md").write_text(
        """# Adoption of the existing folder

## Read and not read

Read: everything; the folder is small.

## The confirmed path, filled in

| Step of the user's path | What the folder already has | Evidence | State |
| --- | --- | --- | --- |
| Split by scaffold | Nothing | `git grep -n scaffold` finds no match | missing |
| Train and compare | Three descriptors that can be reused, one of which miscounts fused rings (fix chosen first); a cross-validation result on a random split, which cannot be reused because the split lets similar molecules leak | `solpred/features.py`, `results/cv.csv` | partly there |
| To revisit: a graph model | Nothing; the reading does not settle it, so the result of step 2 does | — | missing |

## The goal as found

Not stated in the folder.

## The roadmap as found

| Item | Source | State |
| --- | --- | --- |
| Descriptors from SMILES | `ROADMAP.md` | done (`solpred/features.py`) |
| Random forest with 5-fold cross-validation | `ROADMAP.md` | open; reported in `results/cv.csv`, not reproduced |
| Web page | `ROADMAP.md` | open |
| 200 more descriptors | `ROADMAP.md` | open |

## Open items and their destination

| Item | Destination | Decided by |
| --- | --- | --- |
| Random forest with cross-validation | Part B, row 4, on the scaffold split | the user |
| Web page | task queue | the user |
| 200 more descriptors | task queue | the user |
"""
    )
    write_outline(
        "First we tidy the folder and make the automatic checks pass on it. Then we split the "
        "data so that the test molecules are unlike the training ones, and see whether the "
        "model beats a simple baseline there.",
        [
            "| 0 | Tidy the folder and make the automatic checks pass on what is there today | "
            "Every later step reads these documents and runs these checks | Later steps start "
            "from a clean, checked folder | needed |",
            ROW_1,
            "| 2 | Fix the ring count, which the old code gets wrong for fused rings | Every "
            "later result uses this number | The model and the baseline then start from a "
            "correct input | needed |",
            "| 3 | Build the smallest working version, from one input to one recorded result, "
            "reusing the descriptors that already exist | It shows that the whole path works "
            "before any part is made larger | Each later step adds to a version that already "
            "runs | needed |",
            "| 4 | Split the data so that no test molecule shares a scaffold with a training "
            "molecule. Nothing for this exists yet | A random split lets similar molecules leak "
            "into the test | The comparison then measures prediction on new scaffolds | needed |",
            "| 5 | Train the model and a one-descriptor baseline on that split and compare them. "
            "An earlier result used a random split and is not reused | This is the test of the "
            "end goal | It shows whether the model beats the baseline | needed |",
            "| 6 | To revisit: try a graph model, only if the model does not clearly beat the "
            "baseline. Nothing for this exists yet | The user is not sure it is worth the time | "
            "It could rescue the goal if the simple model falls short | optional |",
        ],
        "| Shared first steps | The folder is tidy, a broken commit fails CI, the chosen fix is "
        "made, and one unit runs end to end | 0, 1, 2, 3 |\n"
        "| A. A fair test | The test molecules are unlike the training molecules | 4 |\n"
        "| B. The comparison | Whether the model beats the baseline on held-out scaffolds | 5, 6 |\n",
        [
            step(0, "Archive superseded documents, make CI pass against a baseline, install pre-commit", "—"),
            ROW_1_STEP + " 0 |",
            step(2, "Fix the ring count for fused rings", "1"),
            ROW_2_STEP.replace("| 2 |", "| 3 |", 1).replace("| 1 |", "| 2 |"),
            step(4, "Split the data by scaffold", "3"),
            step(5, "Train the model and the baseline on the split and compare them (a run)", "4", "load-bearing"),
            step(6, "Only if row 5 shows no clear gain: try a graph model (a run)", "5"),
        ],
    )


{"talk": talk, "filled": filled}[sys.argv[1]]()

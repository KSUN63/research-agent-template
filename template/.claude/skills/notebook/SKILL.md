---
name: notebook
description: Build the research map - the plan, the runs of each step, the step records and the attempts as one clickable HTML page in which each node shows its question, its conclusion and the facts behind it - with its subpage, the plan at a glance (the end goal, its parts and every row as a mind map), and publish both as one private Artifact where that tool exists. Use when /onboard draws the path, after /plan-project and /reevaluate, when the user asks where the project stands, and before a report or slides are written from the records.
allowed-tools: Read, Bash
---

# The research map

The map is a view of the repository. Each row of `docs/plan/PLAN.md` is a node, colored by
its status, and by the verdict of its step record once a person has accepted that record. A
row that the plan marks closed while its record is still in work is shown in work, and the
label under each row says what the plan and the record each state. Each run of
`memory/runs.jsonl` hangs below the step that it serves, colored by its state (6.12), and a
box at the top states what is happening now: what is running, in work, planned and waiting
for the user. The page shows the state at the last build. The hook `update_map.py` builds both
pages again after each change of a file that they show, once the map exists. Each entry of
`memory/attempts.jsonl` hangs below the step that it belongs to, and the end goal closes the
map. Clicking a node shows what was expected, the conclusion, the facts and the
files and commits that hold the evidence. The page holds nothing that the files do not, so a
correction is made in the record and the page is built again. The page is never edited by
hand.

The map has a subpage, **the plan at a glance** (`docs/notebook/plan.html`), which
`tools/plan_map.py` builds from the end goal in `CLAUDE.md` and the Overview, Steps and Open
decisions tables of `docs/plan/PLAN.md`. It shows the end goal, the parts of the goal and
every row under the part that it serves, colored by status and by the verdict of its step
record, and it lists what waits on the user. The research map links to it, and it links back.

## 1. Build and check

```bash
python3 tools/plan_map.py build      # writes docs/notebook/plan.html, or refuses
python3 tools/notebook.py build      # writes docs/notebook/index.html, linked to plan.html
python3 tools/notebook.py check      # lists what the map cannot show and missing cited paths
```

Build the plan page first, because the research map links to it only when it exists. When
`plan_map.py` refuses, it deletes the earlier `plan.html` and names every reason, and the
research map is then built without the link. Give the user those reasons in the same message
as the link, and publish the research map alone. Remove `plan.html` from the Artifact rather
than leave an earlier copy there. A map that leaves out a row, or shows it as further along
than the plan says, misleads the user who reads it before approving. Do not change the
plan to make the page build. In an implementation session the fix is a planning session
(`sequencing.md` 5.0), because only a planning session changes the plan rows; after an update
of the template, the reason often says that the Overview is still the template's example.

The research map reads the plan and the step records as the plan page does
(`tools/plan_steps.py`). It still builds when a row or a record cannot be shown, because it is
the page that is published when the plan page is refused. It draws no node for a row or a
record that one of those reasons concerns, and it names the reason in a box at the top of
the page. Give the user each of those reasons with the link, in the same words. A table line
inside an HTML comment or a code fence is not a row, as Markdown does not show it either.

A cited path that does not exist is a defect of the record or of the attempt entry that
cites it. Name each one to the user with the node that cites it. Do not edit a locked
registration or an attempt entry to fix it: a record gets a dated amendment, and an attempt
gets a new entry with `supersedes` (6.2).

## 2. Publish

Before each publish, running the script check of `/unslop` on both pages is recommended:
`python3 tools/unslop.py check docs/notebook/index.html docs/notebook/plan.html`. It is a
guideline and never stops a publish. The fresh-eyes pass is optional; use it when a large
part of the text changed since the last publish. While `/onboard` is still in its
conversation, before its step 4 is done, skip that pass, because it starts an agent. The
pages are generated, so fix a finding that is worth fixing in the file that the text comes
from, such as `## At a glance` or a step record's result, and build again.
A finding in a locked registration is not edited; name it to the user instead.

Where a tool that publishes Claude Artifacts is available, publish both pages as the files
of one private Artifact: `docs/notebook/index.html` as `index.html` and
`docs/notebook/plan.html` as `plan.html`. Give the user the link, and after a planning
session the link to `plan.html` within it. Publish from the files on disk when the tool can,
so that the two pages travel together. The links inside the research map's panel point at
repository files, so they work only in the copy that is opened from the repository folder.

- **One Artifact per project and account.** The first publish writes the Artifact's slug to
  the untracked file `.local/notebook.json` as `{"artifact": "<slug>"}`, because the slug
  belongs to one account. A later build republishes that slug instead of creating another.
- **Keep the published copy current.** The hook cannot publish. At the end of a turn that
  changed the map, it asks for the new version to be published. Publish it then, and do not wait
  for the user to ask. During a long turn, also publish when a run starts or ends and when a step
  changes its state.
- **Comments.** The user can comment on any node of the published page. A comment does not
  wake a local session, so read the comments with the Artifact tools when the user says
  that they left some, and before each new build. A comment that corrects a fact is
  fixed in its source: a dated amendment of the step record, or a new attempt entry with
  `supersedes`. Then build and republish. A comment that proposes work goes to the task
  queue (3.7), and a comment about how to work is a feedback note (6.9). Answer each comment
  with what was done and where.
- **Comments on the plan page.** A comment on a row or a part of `plan.html` is about the
  plan. While the plan is a draft, revise it in the planning session and build again. Once
  it is approved, a change of a row goes under **Proposed steps** and waits for a planning
  session (5.8). A comment never approves the plan: the user approves it in the question
  prompt of `/plan-project`.

Elsewhere, give the user the path `docs/notebook/index.html` to open in a browser.

## 3. Commit

The pages are committed with the step or the plan revision that changed their sources, by
explicit path, with the record of a run, in the closing commit of `/ship-slice` or with the
approved plan. A page
rebuilt without a change of its sources is not committed.

## Turning the map into a report or slides

Write a report or slides from the records that the map shows, not from the page:
`docs/templates/report.md` gives the sections, and every number cites the step record, the
attempt id or the run that holds it. The map gives the order of the story: the end goal,
then each step with its verdict, then what changed in the plan because of it.

## Done when

The command `python3 tools/plan_map.py build` exits 0, or each reason that it lists has been
named to the user and the Artifact holds no `plan.html`. The command
`python3 tools/notebook.py check` exits 0, or each reason and path that it lists has been
named to the user. The user has the link or the paths of the pages.

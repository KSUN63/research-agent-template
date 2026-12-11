---
name: notebook
description: Build the research map - the plan, the step records and the attempts as one clickable HTML page in which each node shows its question, its conclusion and the facts behind it - and publish it as a private Artifact where that tool exists. Use after /reevaluate, when the user asks where the project stands, and before a report or slides are written from the records.
allowed-tools: Read, Bash
---

# The research map

The map is a view of the repository. Each row of `docs/plan/PLAN.md` is a node, coloured by
its state and the verdict of its step record; each entry of `memory/attempts.jsonl` hangs
below the step that it belongs to; the end goal closes the map. Clicking a node shows what
was expected, the conclusion, the facts and the files and commits that hold the evidence.
The page holds nothing that the files do not, so a correction is made in the record and the
page is built again. The page is never edited by hand.

## 1. Build and check

```bash
python3 tools/notebook.py build      # writes docs/notebook/index.html
python3 tools/notebook.py check      # lists cited paths that do not exist
```

A cited path that does not exist is a defect of the record or of the attempt entry that
cites it. Name each one to the user with the node that cites it. Do not edit a locked
registration or an attempt entry to fix it: a record gets a dated amendment, and an attempt
gets a new entry with `supersedes` (6.2).

## 2. Publish

Where a tool that publishes Claude Artifacts is available, publish
`docs/notebook/index.html` as a private Artifact, republishing the same Artifact on later
builds, and give the user the link. The links inside the page point at repository files,
so they work only in the copy that is opened from the repository folder.

Elsewhere, give the user the path `docs/notebook/index.html` to open in a browser.

## 3. Commit

The page is committed with the step that changed its sources, by explicit path, in the
closing commit of `/ship-slice`. A page rebuilt without a change of its sources is not
committed.

## Turning the map into a report or slides

Write a report or slides from the records that the map shows, not from the page:
`docs/templates/report.md` gives the sections, and every number cites the step record, the
attempt id or the run that holds it. The map gives the order of the story: the end goal,
then each step with its verdict, then what changed in the plan because of it.

## Done when

`python3 tools/notebook.py check` exits 0, or each path that it lists has been named to the
user, and the user has the link or the path of the page.

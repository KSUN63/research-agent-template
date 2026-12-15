---
name: adopt
description: Setup for an existing folder that the template was added to. Decide with the user which parts to read when the folder is large, read the code and the documents to rebuild the goal and the roadmap that already exist, have an independent critic comment on what is weak, then agree with the user on the goal, the fixes that come first and the next parts. Use from /onboard when tools/survey_folder.py reports work from before the template.
allowed-tools: Read, Grep, Glob, Bash, Write, Edit, Task, Agent, Skill, WebSearch, WebFetch, AskUserQuestion
---

# Adopting an existing folder

The folder holds the user's work, and that work may already have a goal, a roadmap and
results. A new plan that ignores them repeats work or contradicts it; a plan that copies
them unread inherits whatever in them is broken. This skill rebuilds what exists, has it
criticized, and agrees with the user on what comes next.

This skill writes plans and changes no code. When the reading or the critic finds something
broken, the fix is agreed here and recorded, and a later step of the plan makes it.

The rules of asking and of showing progress in `/onboard` hold here: a question prompt for a
choice, plain text for an open question, one at a time, and no answer taken from the files.
This skill writes only `docs/plan/adoption.md`, `docs/plan/README.md`,
`docs/plan/prior-work.md` and `docs/plan/queue.md`, and the `[tool.research-agent]` table of
`pyproject.toml` (section 5). It changes no other file of the user's, and it runs no
training, no job and no command that writes outside `.scratchpad/`.

## 1. Decide what to read

```bash
python3 tools/survey_folder.py
```

- **The survey says the folder is small enough to read completely**: read all of its code
  and documents in step 2.
- **The survey says the folder is too large**: do not read it end to end. Show the user the
  table of parts and the documents that may hold a goal or a roadmap, and ask one question:
  which parts should be read? Offer two ways in one line each: the parts that the user names,
  or the plan and handover documents first and then only the code that they point to. Read
  only what the user chose, and list every part that was not read under **Not read** in
  `adoption.md`.

## 2. Read, and rebuild the goal and the roadmap

Read in this order, and stop following a thread once it has answered the question in hand.
First read the README and the top-level documents, then the plan, roadmap and handover
documents, and then the entrypoints and the tests. Last, read result files by name and size,
without loading data. For each
claim keep the path and the commit it came from.

Write the draft of `docs/plan/adoption.md` with these sections:

| Section | Content |
| --- | --- |
| Read and not read | The parts that were read, and the parts that were not, with the user's choice |
| The goal as found | The goal in the folder's own words, with its path; whether a result could show it false |
| The roadmap as found | Each item with its source path and its state: done (with the evidence: a commit, a test, a result file), open, abandoned, or `not-verified`. A result that a document reports is "reported", not "reproduced" |
| What looks broken | Tests that fail, scripts that name missing files, documents that contradict the code, each with its evidence |
| What looks superseded | Documents that a later document replaces, and tracked files that nothing reads, each with its evidence: the later document, or a `git grep` that finds no reference |
| Earlier results | The results that later work may depend on, with their files |
| Open items and their destination | Filled in step 4: each open item of the roadmap as found, its source path, and its destination (a part, the queue, or out of scope) with who decided it |
| Critique | Filled in step 3 |
| Agreed with the user | Filled in step 4 |

When the folder has no roadmap, rebuild one from the history
(`git log --reverse --date=short --format='%h %ad %s'`), group the commits into the parts that
the work went through, and mark the section "rebuilt from the history".

Running the folder's own tests shows what is broken better than reading does. Ask the user
before running them, and say how long they are expected to take and whether they need data
or compute.

## 3. An independent critique

Dispatch the `roadmap-critic` agent with the path of the draft, the parts that were read,
and the goal in the user's own words from `/onboard`. Do not give it your reasoning or your
conclusions beyond what the draft states.

Write each of its comments under **Critique**, with your answer: accepted, and what changed
in the draft; or disputed, and the evidence. Run one round. Run a second round only when the
first returned a CRITICAL comment that changed the roadmap; there is no third. Comments that
ask for work the goal does not need go into the task queue.

## 4. Discuss with the user, one topic per message

1. **The goal.** Show the goal as found beside the user's own words and, when they differ or
   cannot be shown false, one proposed wording. The user decides.
2. **What is broken.** List each broken thing with its evidence, the proposed fix and its
   rough size. Ask which fixes come first; a project that is broken is fixed before new work
   starts. Fixes that the user does not choose go into the queue.
3. **The cleanup, row 0.** Every plan of an adopted folder starts with a row 0 that only
   cleans up, before step 1 and before any research row, because every later step reads the
   folder's documents and pushes to its CI. Left for later, the cleanup arrives as unplanned
   requests in the middle of research work. Row 0 has three parts, and it changes no
   behavior of the project's code:

   1. **Archive.** The superseded plans, handoffs and drafts of **What looks superseded**
      move to `docs/archive/`, which `tools/archive.py` indexes with what superseded each
      file. A file that a release manifest, a test or a closed record cites stays in place.
      The tool refuses to move a file while any tracked file outside the planning records
      cites it, and names the citing files.
   2. **CI passes from the first push to the default branch.** The gates fail only on
      findings that the committed baseline `.baseline.json` does not hold. The tool
      `tools/baseline.py` records the lint, format and type findings per file and per code,
      read from each tool's JSON output. Each large file that stays in git is listed by its
      exact path in `.largefiles-allow` with its reason. Each failing test is held to its own
      node id as a strict expected failure (`tests/known_failures.py`). A new
      finding fails the run. A listed test that starts to pass fails the run until its entry
      is removed, and a count that falls fails until `baseline.py update` writes it back;
      `update` refuses a rise. Every other step of the workflow passes as configured or is
      set up in this row. A step that cannot pass without a change to the project's code is
      put to the user as a decision; it is never removed from the workflow without one.
   3. **pre-commit is installed** in this checkout (`uv run pre-commit install`).

   Each recorded finding is a candidate fix. The fixes that the user chooses in topic 2
   come after step 1; the rest stay in the baseline, which falls as later steps fix them.

   Show the user the files to archive with their evidence, the files that stay because
   something cites them, and the counts that the baseline would hold: without
   `.baseline.json`, `uv run python tools/baseline.py check` lists every finding and writes
   nothing. Propose a time budget and this
   done-condition, with `<default branch>` filled in:

   ```bash
   python3 tools/archive.py check \
     && uv run python tools/baseline.py check \
     && python3 tools/check_large_files.py --all \
     && uv run pytest -m "not compute and not local_data" -q \
     && uv run pre-commit run --all-files \
     && grep -q pre-commit "$(git rev-parse --git-path hooks/pre-commit)"
   # after the merge: the latest CI run on <default branch> passed, for example
   gh run list --branch <default branch> --limit 1 --json conclusion --jq '.[0].conclusion'
   ```

   The user decides what row 0 covers: which files move, and which findings are fixed first
   instead of being recorded. A part with nothing to do states that with its evidence, for
   example a passing CI run, and the row keeps its done-condition.
4. **The roadmap and the next parts.** Show what is done and what is open, the critic's main
   comments, and three to six proposed next parts, each one sentence with what it will show
   and the observation that will show it. Ask whether the parts make sense, and revise until
   the user confirms them.

   Then give each **open** item of the roadmap as found a destination, so that none is lost
   between the old plans and the new one: a proposed part, the task queue, or out of scope.
   A finding or a piece of finished work that waits only for a step or a pull request goes
   to the queue. A planned feature is the user's to keep, queue or drop, because it says
   what the project is still trying to become, so ask about each one. An item marked out of
   scope is the user's decision, never the agent's.
5. **Context.** When the next parts implement or compare a method, ask whether the user
   wants a literature search first; when yes, run steps 4 to 6 of part 1 of `/onboard`.

## 5. Record

Complete **Agreed with the user** in `adoption.md`. It holds the goal and the cleanup row 0,
with the files that it archives, the files that stay and what cites them, the findings that
it records, its budget and its done-condition. It also holds the fixes in the chosen order
and the next parts, with the user's name and the date. Copy the goal and the parts under
**Goal and parts** in `docs/plan/README.md`. Add each item that step 4 sent to the queue
with `python3 tools/task_queue.py add`, citing its source path. The skill `/plan-project`
reads these files. The cleanup becomes row 0, the accepted fixes become the first steps
after step 1, and the next parts follow them. Each item sent to a part is cited by the row
that does it.

**The code folders.** The gates review and gate edits only in the folders that
`pyproject.toml` lists under `[tool.research-agent]` as `source`, and in `src/` when it lists
none. A gate does not watch a folder that is not listed. Show the user the folders that hold
the project's code, as the reading found them (the template's own `src/` may hold only its
scaffold), and ask which ones to list. With the user's agreement, write the table:

```toml
[tool.research-agent]
source = ["src", "<the project's package folder>"]
```

The session start then reports a listed folder that does not exist, and a project that
lists none.

When the goal that the user confirmed differs from the sentence under **The end goal** in
`CLAUDE.md`, change that sentence in every copy that exists. Follow what **Changes to the
end goal** in `docs/plan/README.md` states. The SessionStart hook then gives every later
session the confirmed goal.
The commit at the end of `/onboard` carries these files; when the session ends before
then, commit them as the end of `/onboard` states.

## Done when

The file `docs/plan/adoption.md` holds its sections and the user's confirmation, and the
cleanup row 0 is agreed with its done-condition. The file `pyproject.toml` lists the code
folders that the user named, and every part that was not read is listed. Every open item of
the old roadmap has a destination, and every comment of the critic has an answer. Return to part 3 of `/onboard`.

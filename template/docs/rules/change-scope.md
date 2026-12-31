# Change Scope, Pull Requests and Tests

Rule 3. What to implement, how large one change is, what one pull request contains, and what
is tested. Rule 5 states the order of the work; this rule states its size.

## 3.1 — what to implement

- Every change traces to one row of the global plan, and every row traces to the end goal in
  `CLAUDE.md`. A change with no row waits until the row exists.
- Implement the smallest version that meets the done-condition of the step. An option, a
  parameter or an abstraction that no present caller uses is out of scope.
- **The done-condition is a ceiling, not a floor.** The step ends when the command shows the
  result that the row requires. Building past it is a defect of the same kind as stopping
  before it. The step then reaches a size that nobody agreed, so the user cannot review it,
  and the result cannot be read against the expectation that was locked.
- Locate the change before the first edit. List the files, and the functions or sections in
  them, that the done-condition needs, with one line of reason each, in the local plan or in
  the turn. Edit only those. A file that turns out to need a change is added to the list with
  its reason; a file that would merely be better changed goes into the queue (3.7). A small
  task touches few files. A diff that spreads over many files for a small task is a sign of
  over-complication, and it is cut back before review.
- Search before writing: first `python3 tools/memory.py search`, then
  `docs/plan/prior-work.md` (5.9), then the repository, then maintained packages.
- Work found or thought of outside the step goes into the task queue (3.7). It does not
  enter the current diff, and it is not proposed in the conversation.
- A time-boxed exploration is a **spike**. The result of a spike is an entry in
  `memory/attempts.jsonl` (Rule 6). The code of a spike is not merged.

## 3.2 — how much a change matters

The required process depends on the consequence of an error in the change. Each row of the
plan states its **importance** in the Importance column when the work is broken down, and the
user approves it with the plan. The pull request repeats it. A row that states none is
important, and so is one in doubt.

| Importance | Change | Required before merge |
| --- | --- | --- |
| **marginal**, once the user approved the breakdown that says so | An error in it would be seen soon, cost little and reach no result: the style of a plot, a message, a page of documentation, a helper that no result uses | Lint, tests (3.5) and `python3 tools/verify.py --fast`. The step record that the kind asks for, the attempt entry, one pull request. No contract, no battery, no review, no gap table. |
| **important** | Anything else, such as the behavior of one module or one endpoint | An approved step record before the work (5.8). Contract, tests (3.5), battery for an endpoint, one independent review, gap table, attempt entry, the accepted analysis in the step record, one pull request. |
| **important, load-bearing** | A number that the end goal reports; a frozen value; the ledger schema; a check that guards a reported result (a frozen-value check, the validation of a scorer, a hook, a CI workflow, `selftest.py`, a tool in `tools/`) | Everything that important work needs, a second review from a different angle (4.4), a run against real inputs before the word "working" is used, and approval of the pull request by a person. |

A correction that is no row of its own, such as a comment, a docstring, formatting, a typo or
a rename inside one file, is marginal. It needs lint only: no step record and no attempt entry.

**A row is refused as marginal** when it is reportable, when it states no kind, when it is also
marked load-bearing, when its Touches cell states no folder or a path outside the repository, or
when that cell reaches, in any letter case or through `..`,
`docs/plan/frozen/`, `tools/`, `contracts/selftest.py`, `.claude/hooks/`,
`.claude/settings.json` or `.github/workflows/`. Such a row does not start, and neither does a
row whose Importance cell holds any other word. The plan map names the row and is not drawn. The
ledger schema, and a scorer in the code folders, have no path that is the same in every project,
so no tool finds a marginal row that changes one. The plan critic and the user's approval are
the check.

A row may be broken down into tickets (`sequencing.md` 5.12). Each ticket states its own
importance, and the same refusals hold for it. A load-bearing ticket needs a row that says so,
because a person approves the pull request of the row. A marginal row with an important ticket
closes as an important one. An important ticket also states what uses its result and what would be
lost without it, up to the end goal. A marginal one may leave that out.

**The mark `marginal` counts only once the user approved the breakdown that holds it.** Nobody
reviews marginal work, and the agent may merge it, so the user has to have seen which work that
is. The user's approval of the plan covers the marginal work that the plan holds at that moment.
A breakdown that is written or changed later is listed by `python3 tools/approve.py`, and the
user approves it there with everything else that waits for them (`sequencing.md` 5.8).

The approval is an item of `docs/plan/approvals.jsonl` with the row and a hash of the row and
its tickets. The item stops counting as soon as a ticket of that row is added, removed or
changed, or the step, the done-condition, the kind, the importance or the folders of the row
change. Then the user approves again.

**Inside a task that the user approved, the mark counts without a second approval.** The user
approved the task, and an agent decides inside it. The acceptance of the task lists the
marginal work, so the user sees at the endpoint which work nobody reviewed.

**Without that approval the work counts as important, and the run goes on.** It gets the full
check and a review. A run therefore never waits for this approval, and forgetting it costs a review
and not a result. `tickets.py next`, the brief of the ticket and `tickets.py end` say so.
`python3 tools/waiting.py` lists every row that is waiting for it, with the age of each
(`sequencing.md` 5.8). The agent passes that on to the user once.

What the tools cannot prove is who wrote the line. A hook denies an agent the command and the
usual edits, but a script could still write it. The line is in the commit that adds it, with its
name and date, and the user reads it there.

The approval locks the choice. A row that becomes marginal after its record was made breaks
the lock of that record. A row may become important at any time, and its other marginal work then
needs the approval again.

A change is never called marginal to avoid a stage. A stage that does not apply is
recorded as "not applicable" with one line of reason.

A plan that was approved before these lines existed keeps working: its marginal work counts as
important until the user approves the breakdown. A plan written before the Importance column
existed states a Tier instead and keeps working: every row counts as important, and a
load-bearing row stays load-bearing.

### The kind of a row

Each row of the plan also states its **kind**, which the user approves with the plan. The
importance sets how many reviews a change needs. The kind sets whether an expectation is locked
before the work, where the agent stops, and who closes the row (`sequencing.md` 5.8, 5.10).

| Kind | What the row does | Locked expectation | Where the agent stops | Review | Who closes it |
| --- | --- | --- | --- | --- | --- |
| **setup** | Builds what later rows run on: the environment, CI, a data import, a job script | No; the done-condition is the whole expectation | The budget is spent, or a change would touch what the row does not own | Lint. CI is still seen to go red once (4.6) | The agent, with `step_record.py done`, when the done-condition passes |
| **exploratory** | Tries a method, a first metric or a setting, to learn what later rows should do | Yes, through the plan's approval | The budget is spent, or a change would touch what the row does not own. A false assumption is recorded and the run goes on | As its importance requires | The user, by accepting the record |
| **reportable** | Produces a number that the end goal reports, or a check that guards one | Yes | At all three edges of 5.10 | As its importance requires; it is never marginal | The user, by accepting the record |

**A setup row never writes a number that the end goal reports, and it never changes the code
that computes one.** Such code, such as a featurizer, a force-field parameter file or a scoring
function, belongs to an exploratory or reportable row, where it is reviewed. The Importance of a
setup row may read `—`, because its kind fixes its stages. A plan written before the Kind column
existed treats every row as reportable, which is the process that it had.

**The result of a pilot is evidence, not a decision.** A pilot is a small first run, such as a
short simulation, one plate of compounds or a model trained on part of the data. Its result may
change a proposal, with its size stated. By itself it closes no question, drops no approach
and removes no row.

## 3.3 — cutting a task into steps

- The first step of a feature is one unit that runs from input to ledger row, with every
  other part stubbed. Width comes after that unit runs.
- A step is one sentence plus a done-condition. The done-condition is a command and the
  result that the command must show. "The scorer works" is not a done-condition.
  "`uv run pytest tests/test_scorer.py` passes and `route.py --have item_id manifest` lists the scorer"
  is one. A done-condition of several commands runs each one and reports each result. A chain
  joined by `&&` stops at the first failure, so it hides the state of every command after it.
- Every row states its **kind**: setup, exploratory or reportable (3.2). When the kind is in
  doubt, choose the one with more process.
- Every row states its **importance**: marginal, important, or `important, load-bearing`
  (3.2). A cell that reads `—` means important.
- Every row lists in its **Touches** cell the folders that it changes, such as `src/scorer`
  or `.github`, or `none`. Two rows whose folders do not overlap may run at the same time
  once both are ready (`sequencing.md` 5.1). A folder that is in doubt is listed.
- Every exploratory or reportable row states its **registration**, as a `### Row <n>` section
  with five `#### ` parts: Investigation, Assumptions, Expected outcome, What each outcome will
  mean, and Discretion. The user's approval of the plan locks all five, and the step then starts
  without a second approval (`sequencing.md` 5.8).
- Every step carries a **budget** in the `Resource` column of its row: the unit and the
  amount that the step may spend, such as minutes of processor time, node-hours or jobs. The
  budget is what ends an exploration that the done-condition has not ended, and the step
  record repeats it as the first row of its Discretion part (`sequencing.md` 5.10). Where
  the step spends nothing that can be measured, the column reads `none` and the budget row
  states that the done-condition bounds the step.
- Split a step when it changes more than one module boundary, when its done-condition needs
  the word "and" twice, or when it cannot be reviewed in one sitting (3.4).
- Break a step down into **tickets** when it answers one question with one result, and its work
  is too large for one agent or has parts with folders of their own. The step keeps its one
  registration, and the tickets need no approval of their own to start (`sequencing.md` 5.12).
- Order the steps by dependency. A step never depends on a later step.
- A decision that only the user can take is an **Open decision** in the global plan. It is
  not a step, and it is not settled by a default.

## 3.4 — what one pull request contains

One step is one branch and one pull request. A step with several tickets is no exception,
because they join its branch first (`sequencing.md` 5.12), and neither is a parallel row
(`sequencing.md` 5.1). It has its own worktree and branch, and its pull request changes only the
folders of its Touches cell, its own step record and its own cells of the plan. When two such
pull requests both change `PLAN.md`, the later one is rebased onto the earlier and keeps the
cells of both rows.

| Rule | Detail |
| --- | --- |
| One concern | The title needs no "and". |
| Size | At most about 400 changed lines of hand-written code and about 10 files. Generated files, lock files and fixtures do not count. A larger pull request states the reason in its description. |
| Refactoring is separate | A refactoring changes no behavior and no test. A behavior change comes in its own pull request, before or after. |
| Moves are separate | A file move or a rename across files has its own pull request, with no edit of content. |
| Tests travel with code | The tests of a change are in the same pull request as the change. |
| Generated files travel with their source | A contract change includes the regenerated `contracts/capabilities.json`. |
| Excluded | Data files, run outputs, unrelated formatting, the uncommitted work of another person. |
| Draft until green | A pull request is a draft until CI passes on it. |

Branch names are `step/<plan row>-<short-name>`. A commit subject is
`<type>(<scope>): <summary>`, where the type is `feat`, `fix`, `refactor`, `test`, `docs`,
`chore` or `memory`. The body states the reason. A commit of code that passed its tests and
has not run against real inputs ends with the line `Not run: <what>`.

The pull request description follows `.github/pull_request_template.md`. Its section "Not
done, not run" is as important as its section "Changes".

## 3.5 — what to test

Tests assert the behavior that the contract states. They do not assert how the
implementation works.

| What changed | Required tests |
| --- | --- |
| A function with logic | The stated behavior, and one worked instance whose expected value was checked by hand or comes from a cited source. |
| An endpoint | The above, the adversarial battery (4.3), and a test that imports the module alone and calls it with fixtures. |
| A bug | A test that fails before the fix. The pull request states that the test was seen to fail. |
| A parser or a schema at the boundary | Unknown fields are rejected; a valid input survives a round trip. |
| A numeric method | A fixed seed, a stated tolerance, and an invariance property where one is cheap (order of inputs, units, a known symmetry). |
| A pipeline or an orchestration | One run from input to ledger row on the smallest valid case, CI-safe. The real-size run carries `@pytest.mark.compute`. |
| A refactoring | No test changes. The same selection passes before and after. |
| A check (CI, hook, guard, validator) | A demonstration that the check fails on a broken input (4.6). |

Not tested: third-party libraries, private helpers through their internals, and the exact
text of a log line. The reason in an error message is tested, because a caller acts on it.

Where a test runs:

| Marker | Needs | Runs |
| --- | --- | --- |
| none | Nothing outside the repository | CI, on every pull request |
| `compute` | An accelerator, weights, a private dependency or a shared filesystem | The compute node; `docs/plan/ci.md` records where the result lives |
| `local_data` | A file under `tests/data_local/` or `data/` | A machine that holds the data; the test fails when the file is absent |

A test never skips silently. A test that cannot run in a place is deselected there by its
marker, and the gap analysis counts it as not run.

Coverage is reported and is not a target. The gap analysis lists the changed lines that no
test executes.

## 3.6 — where each rule is enforced

A rule that only one tool enforces holds only for the users of that tool.

| Layer | Applies to | Checks |
| --- | --- | --- |
| Claude Code hooks, `.claude/settings.json` | A Claude Code session | Frozen guard, the guard of committed checks, step record guard, the gate on the code folders, the fast verify before stop, lint after edit, map rebuild, review record and analysis before stop, denied `git add -A`, the queue counts and the user's preferences at session start, earlier notes on each message |
| pre-commit, `.pre-commit-config.yaml` | Every commit on a machine where `pre-commit install` ran | Lint, format and the repeated rules against the baseline, a baseline that only falls, locked checks, large files, frozen diff, attempts record, feedback record, step records, run report, task queue, registry |
| CI, `.github/workflows/ci.yml` | Every pull request and every push to the default branch | The pre-commit checks (the frozen diff on a pull request only), the fast verify with the real unit, types against the baseline, import boundaries, tests with the known failures held as strict expected failures |

CI is the authority for the checks that it runs, and pre-commit reports the same failures
sooner. Lint, format, the repeated rules (4.10) and types are compared with `.baseline.json` (`tools/baseline.py`).
A new project has no such file, so every finding fails; an adopted folder records the
findings that it already had once, in its row 0, and the counts may only fall. The Claude Code hooks run only in a Claude Code session; CI does not repeat the
gates or the review record.

### Every check, and its effect

Skills are invoked by the model, which is probabilistic. A rule whose failure is silent and
expensive has a check.

| Layer | Check | Effect |
| --- | --- | --- |
| Claude Code | `SessionStart` | Counts the project's hooks and denied commands that the session's settings hold. States the phase, the end goal, unpinned frozen values, uncommitted files in the code folders (`src/` unless `pyproject.toml` lists others under `[tool.research-agent]`), the recent attempts that did not work, the user's permanent preferences, and the counts of the task queue. After a compaction while a step record is in work, also adds the record's registration, the five most recent attempts that did not work and the open decisions. At the second compaction of the session in that record, states that the session writes the handoff and ends the turn (memory-and-data.md 6.10). States an open run and its tickets (sequencing.md 5.12). Names any text that it cuts to stay under 10,000 characters. |
| Claude Code | `UserPromptSubmit` → `feedback_recall.py` | Adds the notes of `memory/feedback.jsonl` whose topic the user's message mentions. Non-blocking. |
| Claude Code | The four guards below | Judge a file in the checkout that holds it. An agent that works in a worktree meets the plan, the records, the frozen values and the committed checks of that worktree. |
| Claude Code | `PreToolUse` → `guard_frozen.py` | **Denies** a change under `docs/plan/frozen/` by a file tool or a plain shell command. A shell command that names the folder, a heredoc included, passes only when it is a plain reader (`ls`, `cat`, `grep`, `git diff`, …), or Python code in the command (`python3 -c`, or a heredoc) that opens, parses and prints and does nothing else. A script that is called by its path is refused, because the guard does not see what it does. The Read tool and the message of a commit always pass, and a script that must name the folder is written with the Write tool. Blocks on input that it cannot read. **Allows** the change of a frozen file that a task in work names in its column `Frozen`, and names `tools/tasks.py note`, which records the reason (`sequencing.md` 5.8). A shell command names no single file, so it passes when the task names any frozen file, and the check at the commit holds the change to the named ones. A person overrides with `UNFREEZE=1`. |
| Claude Code | `PreToolUse` → `guard_phase.py` | **Denies** an edit in the code folders until setup and planning are complete, and then until a person approved the step record of the step in work. A ticket reopened for a follow-up passes in its own worktree (sequencing.md 5.12). A person overrides with `SKIP_PHASE_GATE=1` or `SKIP_STEP_GATE=1`. Allows input that it cannot read, because it keeps the order of the work and protects no result. |
| Claude Code | `PreToolUse` → `guard_step_record.py` | **Denies** a change to the registration of an approved step record, and a change to the four lines that an approval sets. **Denies** also a line `Status: approved` in the plan, every write to `docs/plan/approvals.jsonl` and to `docs/plan/task-log.jsonl`, and a command that starts the hook `record_approval.py`. **Denies** the user's terminal commands: `step_record.py approve` and `accept`, and `approve.py sign` and `adopt` (`sequencing.md` 5.8). It reads a command as text, so a script that does the same is not denied; the last paragraphs of this section say what then shows. A commit message or a question to the user (`tickets.py ask`) may name such a command. Blocks on input that it cannot read. |
| Claude Code | `PreToolUse` → `guard_checks.py` | **Denies** a change to a committed test, tool, hook or CI file while a row is in work, unless its approved registration names it under `Checks that change` or its task names it under `Checks` (4.10). A new test in a new file is free. A relative path in a shell command is read after the command's `cd`. A redirect counts in every form, also inside a quoted text that a program may run; the message of a commit is text. A ticket reopened for a follow-up keeps the lock (sequencing.md 5.12). Blocks on input that it cannot read. A person overrides with `UNLOCK_CHECKS=1`. |
| Claude Code | `"onFailure": "block"` in `.claude/settings.json` | **Blocks** the call when `guard_frozen.py`, `guard_step_record.py` or `guard_checks.py` cannot start, stops with an error or reaches its timeout, because a guard that did not run has not shown that the call is safe. This needs Claude Code 2.1.295 or later; an older version lets the call go ahead. `guard_phase.py` allows the call, for the reason in its row. Claude Code ignores the setting on `Stop`, so a gate at `Stop` that cannot start does not block. |
| Claude Code | `PostToolUse` → `lint_after_edit.py` | Lints and format-checks an edited file; reports when no ruff was found. |
| Claude Code | `Stop` → `verify_gate.py` | Runs `python3 tools/verify.py --fast` in the implementation phase when the code, the checks or the plan's records changed in the checkout where the session works, also when the change is committed already. **Blocks** once per state that fails, and says so again while it stays. The worktree of a ticket is left to `tickets.py end`. |
| Claude Code | `Stop` → `stop_gate.py` | **Blocks** once per state while changed or new files in the code folders have no review record that holds the hash of that state. Judges the lead's checkout, and the linked worktree in which the session works a row by hand, there with the commits of its branch. A setup row needs none, also after `step_record.py done`. |
| Claude Code | `PreToolUse` and `PostToolUse` → `record_approval.py` | **Denies** a question prompt that offers an approval in other words than the question that `python3 tools/approve.py ask` prints. **Records** the answer `Approve` to that question as an entry of `docs/plan/approvals.jsonl`, and records nothing for an answer with a note, for an answer to an earlier prompt, or when what waits changed while the question was open (`sequencing.md` 5.8). |
| Claude Code | `PostToolUse` and `Stop` → `update_map.py` | Builds the research map again when a file that it shows has changed. At `Stop`, **blocks** once per version while a published map is behind, so that the agent publishes it. |
| Claude Code | `Stop` → `reevaluate_gate.py` | **Blocks** once per state while a step record holds a result without a verdict and a consequence for the plan, or while an attempt was recorded and the open record holds no result. Judges the same checkouts as `stop_gate.py`. Shows the user the command when a record waits for a person. |
| Claude Code | `permissions.deny` | `git add -A`, `git add .`, `git commit -a`, `git push --force`, reading `.env`. |
| Ticket | `tools/tickets.py start` | **Refuses** a row or a ticket that is not ready, past the cap, or overlapping one in work, and a row whose lines under `## Tickets` cannot all be read, or whose important tickets have no chain that reaches the end goal (sequencing.md 5.12). |
| Ticket | `tools/tickets.py end` | **Refuses** to end a ticket while its record, its handoff note or its commit is missing, or while the verify command does not pass in its worktree. That is `python3 tools/verify.py --fast` for a marginal ticket and the full form for any other (sequencing.md 5.12). **Refuses** also a ticket that is not marginal, or whose mark the user has not approved (3.2), without a review record that holds the state of its committed work and names a reviewer who is not its agent; a load-bearing row needs two. A setup row needs none. A ticket inside a row is also refused when it changed the record of the row, and the row while one of its tickets has not ended and joined it. |
| Ticket | `tools/tickets.py join` and `next` | `join` **refuses** a ticket that ended without a review when the approval of its breakdown no longer fits, or when its review does not. `next` lists no such row for the lead to merge (sequencing.md 5.12). |
| Run | `tools/tickets.py goal` | **Refuses** to open a run, or to print its line, while the plan is not approved. |
| Run | `tools/tickets.py check` | **Withholds** `RUN DONE` until `tools/tickets.py verify` has recorded a pass of the full `python3 tools/verify.py` for the present commit of a clean checkout (sequencing.md 5.12). |
| pre-commit | `.pre-commit-config.yaml` | Lint, format and the repeated rules against `.baseline.json`, a baseline that only falls, locked checks, large files and data files, frozen diff, attempts record, feedback record, step records and the approvals file, run report, task queue, contract registry. |
| Plan | `tools/approve.py` | **Lists** no plan whose row names a committed test under `Tests` that its registration does not open (4.10), so such a plan cannot be approved. Shows how each task and each row outside the tasks differs from the last approval. |
| Approval | `tools/approvals.py`, which every tool and hook reads | **Counts** an approval, an acceptance, an exception, a cap or a permission only when `docs/plan/approvals.jsonl` holds its entry. **Counts nothing** of a file that lacks a committed entry. `tools/step_record.py check` fails then, at the commit and in CI (`sequencing.md` 5.8). |
| Approval | `tools/approve.py sign` and `adopt`, `tools/step_record.py approve` and `accept` | **Refuse** to run without a terminal, and ask for a typed `yes`. |
| Task | `tools/tasks.py` and `tools/step_record.py check` | **Refuse** a row of a task that the user has not approved as it now reads, that is stopped, or that is accepted. **Fail** for a dropped row without a logged reason, for a changed file outside the folders of the tasks in work without an entry, and for a `docs/plan/task-log.jsonl` that lost a committed line (`sequencing.md` 5.8). |
| CI | `.github/workflows/ci.yml` | The pre-commit checks (the frozen diff on a pull request only), `tools/verify.py --fast` with the real unit, types against `.baseline.json`, import boundaries, the lock file, and the CI-safe tests, with the known failing tests that `.baseline.json` lists held as strict expected failures. Without that file every finding fails. |

Some things are not enforced, and therefore depend on the author and the reviewer. Nothing
enforces that an attempt entry exists and is true, that the lead dispatches what
`tools/tickets.py next` lists, that a review record reflects a real
review or that the reviewer whom it names exists, that the reason in a comment `# declared
fallback` is good (`tools/baseline.py declared` lists them for the reviewer), or that the submitted job script was copied beside its output. An answer that the lead passed on with `tickets.py answer` counts once the user confirmed it,
and nothing shows before then that the words were the user's.

**Nothing proves that a person gave an approval** (`sequencing.md` 5.8). The hook records the
answer to the question prompt, and the guard denies the commands that it can read. An agent
that sets out to approve in the user's name has four ways left:

- a script that sends the hook an answer that nobody gave;
- a hook of its own that fills in the answer;
- a script that calls the function that writes the entry;
- a script that gives the user's terminal command a terminal.

Each leaves a dated entry in `docs/plan/approvals.jsonl`, and neither that entry
nor an entry of `docs/plan/task-log.jsonl` can be removed afterwards without the check
failing. The user therefore reads the diff of those two files with each pull request. The
entries keep the fields `key` and `signature` empty, so that a signature of the user can be
added later without a change of the format. Nothing enforces that the user read what they
approved.

**Nothing checks that a recorded reason is a good one.** Inside an approved task an agent
drops a row, changes a frozen file or a committed check that the task names, or changes a
file outside the folders, and the tools hold it only to the record. The user judges the reasons when they
accept the task. Nothing enforces either that an agent stops a task whose budget is used up:
the budget is a cell of text, and no tool measures what was spent against it.

An agent that can write files can also change the tools that read the approvals. Such a
change is in the diff, the tools are locked checks (`working-method.md` 4.10), and CI runs
the committed ones. A status cell of the Steps table that an agent sets to `closed` is not
an approval either; the plan map and the report read the records.

Nothing enforces that the agent reads a rule in
`docs/rules/` before the work that it governs; the skills name the sections, and the hooks
cite them when they deny an action.
A registration that is changed before its first commit, by a route that the hook does not
see, is caught only by the hash in the record.

## 3.7 — the task queue

An agent always sees more work than the step needs: a cleaner design, a faster path, a test
that would be nice, a related question. Each such idea, done or proposed at once, makes the
step larger than the plan says it is, and a step that keeps growing is never closed. So the
idea goes into `docs/plan/queue.md` with `tools/task_queue.py add`, and the step continues as
it was planned.

- **What goes in.** Every idea of work that the done-condition of the current step does not
  need, including review findings outside that done-condition and follow-ups that a result
  suggests.
- **When the user hears of it.** Only when the item blocks: the current step cannot reach its
  done-condition without it, or something that worked before is now broken. Such an item is
  added with `--blocks` and raised in the same turn, in one sentence with the evidence.
  Every other item is not mentioned, except as the count that `task_queue.py summary` prints.
- **The assessment at each iteration.** When a step produces its result (`/reevaluate`), when
  a review returns, and before a session ends, the agent reads the open items again and asks
  of each one whether it now blocks the next step. One that does is raised; the others stay.
- **Who decides.** The user, in a planning session: promote an item to a plan row, or drop
  it. An agent never promotes, drops or starts a queued item on its own.

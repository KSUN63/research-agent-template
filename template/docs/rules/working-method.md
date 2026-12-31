# Working Method

Rule 4. How work is built, because Rules 1 to 3 have each been satisfied on paper and broken
in fact. Applies to all work here, not only to endpoints.

## 4.1 — one input shape, one output shape, specified

Every endpoint in a panel takes the same shape of input and returns the same shape of
output. Callers choose between methods; a caller that must learn a different calling
convention per method is not choosing between them, it is integrating each one separately,
and the comparison the panel exists to make stops being cheap enough to do.

The shape is written down, machine-readably, next to the code. It carries everything that
Rule 1 parts 2 and 3 demand. That means concrete formats rather than categories, units, and
the orientation convention in words. It also means what one output value corresponds to,
every side channel, and abstention as a declared channel rather than an absence. Derive it from whatever file is
already authoritative — a field copied between two files is a disagreement with a delay on
it.

A method whose nature genuinely differs says so in that one structure, in a declared field.
**The uniform shape exists to make the differences legible, never to flatten them.** A
contract that erases the difference between two kinds of method is worse than no contract,
because it invites a comparison that is not valid.

## 4.2 — the specification carries worked instances

A schema shows the shape and hides whether anything ever had it. Every specification carries
at least one real input and the real output it produced, for at least two methods that
differ in kind, with the real identifiers. Pick them by a **deterministic rule in the build
script**, not by hand, so the example cannot quietly become the one case that works.

## 4.3 — stress the edges, uniformly, and define the required behavior

Every endpoint runs through the same adversarial battery, and **the battery is data, not a
per-method special case**. The standard set, extended whenever a new way to break something
is found:

- empty input
- a single record
- duplicate identifiers
- an unparseable input
- an input that parses to nothing
- the smallest possible valid case
- a case far larger than anything seen in development
- an unexpected category, or a value of a type that the method does not support
- NaN and infinite numeric values
- fewer records than the method's own declared minimum
- a missing file
- an empty file
- a file with no usable record
- a path that exists but is the wrong kind of thing
- bytes that are not valid text

A domain rule file in `docs/rules/`, when the project has one, adds the cases of its
field. `tests/battery.py` holds the file cases as data.

Three cases of the list are valid inputs: a single record, the smallest possible valid
case, and the case far larger than anything seen in development. A method that supports
them returns the correct result, and the test states the expected value, checked by hand or
from a cited source.

For every other case there are exactly **two** acceptable behaviors: **raise with a clear
reason**, or **abstain with a recorded reason**. Returning a plausible number is a failure,
and it is the specific failure that the battery exists to catch. A number that looks exactly
like a good number is the most expensive defect a project produces, because nothing
downstream can detect it. A battery that reports such a case as a pass is itself the defect.

## 4.4 — independent review

Work is reviewed by a pass that did not produce it, **and that is not told the author's
conclusion**. Handing a reviewer the hypothesis gets the hypothesis back confirmed. The
reviewer is given the code and the question, and its job is to find what is wrong.

**A verdict without a record of what was tried is not a review.** A reviewer that finds no
defect states the inputs that it tried and the checks that it ran, and that list is the
result. "Looks fine" with no such list is a failure of review. A reviewer is never asked to
produce a minimum number of findings, because that request produces invented findings.

Where a claim is load-bearing, review it from more than one angle — correctness, and whether
the evidence supports the claim, are different reads and catch different things.

**A review is of one state.** Its record in `docs/reviews/` holds the hash of the files that were
reviewed and the id of the reviewer. A change after the review needs a new look and a new hash.
`tickets.py end` compares both for a ticket (5.12).

**The proof of a review comes from the reviewer, never from the author.** The agent that did
the work does not write the record of its own review. Three mechanisms hold this:

- The author starts the reviewer with the one sentence that `python3 tools/review.py prompt`
  prints. A hook refuses the start with any other prompt. The reviewer reads its brief with
  `python3 tools/review.py brief`, which is built from the files of the project.
- The reviewer files its findings itself with `python3 tools/review.py file`. Claude Code
  states to a hook which agent makes a tool call, and the hook admits this command only from
  the agent `independent-reviewer`. The command writes the record and a receipt in
  `docs/reviews/receipts.jsonl`. A record without a receipt does not count.
- The author answers each finding below the heading `## Answers of the author`. A record whose
  text above that heading was changed no longer counts.

**A reported number is computed twice.** The Result of a step record states each number in the
table `### Reported values`, with the command that prints it and the recorded output that the
command reads. A record that reports no number holds the line `Reported values: none`.

```markdown
### Reported values

| Name | What it is | Value | Command | Reads |
| --- | --- | --- | --- | --- |
| error | The mean error on the held-out set | 0.41 | `python3 src/<package>/error.py runs/R3/out.csv` | `runs/R3/out.csv` |
```

- `python3 tools/recompute.py check <row>` runs each command again and compares the number
  that it prints with the reported one, to the digits that the record states. `tickets.py end`
  runs it for every row that is not a setup row. It runs again before an acceptance, so a row
  that is worked without tickets is asked too. The command `tasks.py end` refuses a task while a
  number of one of its rows is not shown, and the user is offered the task only while every
  number holds. The acceptance of a record outside the tasks asks the same. The command is one
  program without a pipe, and it prints one number or a line `<name> = <number>`.
- For a **reportable** row a second agent, `result-verifier`, computes each value in its own
  way from the files under `Reads`, and files its numbers itself. It is started with the
  sentence that `python3 tools/recompute.py prompt <row>` prints, and it is given the
  registration and never the reported number. The row ends when its number agrees.
- **When the two numbers differ, find out which is wrong before anything is changed.** A
  reported value that is changed to the verifier's number without a reason is the failure
  that this rule exists to prevent. Both numbers stay in the receipts.

What these mechanisms do not show: that the recorded output itself is right, that a command
which the author wrote computes what its name says, and that no program outside the tools
wrote a receipt. The check `python3 tools/review.py check` lists the receipts at each commit,
and the user reads them with the pull request.

**Verify the review too.** A reviewer that reports a defect states the file, the line, and
the concrete input that triggers it; a finding that cannot be reduced to those is not yet a
finding.

## 4.5 — gap analysis, every time, before "done"

Nothing is reported as finished until the gap between **four** different things has been
stated: what is **specified**, what is **implemented**, what is **tested**, and what has
actually been **run**. They are never the same set, and the difference is the real status.

Report it as a table over every unit of work, with **three states and never two**: present,
absent, or `not-verified` where it was not established. A blank cell and a plausible default
are both lies. A negative carries its denominator — "no unit fails this check" means nothing
until the reader knows how many units the check could run on at all.

Do this **before** claiming completion, not when asked. A finished component in a panel of
twenty that does not state what the other nineteen lack has reported its own status and
concealed the project's.

## 4.6 — a check that cannot fail is not a check

The governing principle of all of the above, stated separately because it has been the
finding four separate times in the project these rules came from:

- a comparison that normalized away the difference that it existed to detect;
- a check that returned 100% for every input;
- a reader whose own normalization hid the changes it was counting, so it reported zero;
- a guard that read back its own configuration, because the suite gating it had overwritten
  the file the guard sourced its baseline from.

So for every check, in code or in prose: **state an input for which it fails.** If there is
none, the check is decoration, and worse than decoration, because it is read as evidence.
Prefer a check that can fail and is narrow over one that is broad and cannot. Treat a
`try`/`except` around an assertion, a skip that renders like a pass, and a comparison that
normalizes both sides as defects until shown otherwise.

## 4.7 — an agent whose type is not loaded

A skill names an agent, such as `roadmap-critic` or `independent-reviewer`, and the agent is a
file in `.claude/agents/`. Claude Code offers it as a subagent type only to a session that was
opened in the project folder after the file existed. A session in another folder, in another
harness, or one started before the template was added does not have the type. Run the agent
from its file in that case, the same way each time:

1. Start a general-purpose subagent. Its instructions are the text of
   `.claude/agents/<name>.md` below the front matter, unchanged.
2. Give it the inputs that the skill lists for that agent, and nothing else. In particular,
   do not give it your own reasoning or your conclusion (4.4).
3. Tell it to use only the tools that the file's `tools` line names. An agent whose file says
   that it reads only writes no file.
4. Say in one line to the user that the agent ran this way. Where the skill records the
   review, as `/adopt` does in `docs/plan/adoption.md`, record it there too.

An agent run this way counts as that agent. Do not skip the agent because its type is
missing, and do not replace it with a review of your own.

## 4.8 — ask before assuming

**Ask before building.** First read what is cheap to read: the plan, the machine record,
the prior attempts and the entrypoints. Then send one message with every blocking question,
and wait. An agent that explores for an hour and infers the layout builds on a guess, and
the guess is usually "this does not exist yet". An agent that asks what a search would have
answered spends the user's time.

Ask about **location** (code, data, compute, and access to each) and **what already exists**
(state the file and function for every component the plan assumes must be written). Ask
about **the entrypoint** (the single command that runs the core operation today) and
**conventions** (environment manager, test runner, branch and push permissions). Ask about
**network and credentials**: what the compute environment reaches and how secrets are
supplied. Never ask for a secret in chat.

Then inventory, and then **report back a three-column list**. Its columns are *exists and
reusable* (file and function), *exists but needs changing* (what changes), and *must be
written*. Wait for confirmation before writing code. `/plan-feature` runs this section.

A plausible default that silently produces wrong-but-believable output is the most costly
failure available to an agent. The project's own instances of what is never guessed are
listed in `docs/plan/README.md`. When in doubt, stop and ask.

## 4.9 — review the design when the design is the risk

For work where the **design** is the risky part rather than the implementation, a plan is
not enough — the design document itself needs a reader without the design conversation in
their head. If [EGM](https://github.com/google/elephant-goldfish-model) is installed:
`/egm:egm-brainstorm` → `/egm:egm-draft` → `/egm:egm-review`, landing an approved document
in `docs/designs/`. `/work` then implements from the approved design rather than a chat
thread.

Skip it when the design is obvious and the risk is in the building. Do not skip it when the
cost of designing the wrong thing exceeds the cost of reviewing the design.

## 4.10 — one command proves that the project works, and its checks are locked

`python3 tools/verify.py` runs a real unit from its input to a recorded row, compares the row
with the approved result, and runs the checks (`/verify`). The fast version runs at each turn
of the implementation phase, through the Stop hook. The full version adds every step of CI
and runs before a step is closed (5.3). In the worktree of a ticket, `tickets.py end` runs the
fast version for a marginal ticket and the full one for any other. A run is done only after the
full version passed on the merged state (5.12). A check that is added to the command has five
properties:

- it needs no preparation by hand;
- it ends in a pass or a failure, and never in "probably";
- it states what it expected and what it found;
- the same state of the files gives the same answer;
- it was broken on purpose once, and it failed (4.6). `tests/test_verify.py` holds one break
  per check, and fails when a new check has none.

**A check is not changed by the work that it judges.** Once a check is committed it is locked:
the tests, the tools, the hooks, the CI workflow, the pre-commit configuration, and the
settings of ruff, mypy and pytest in `pyproject.toml` (`tools/check_locks.py`). Three things
open a check:

- the approved registration names it in the row `Checks that change` of its Discretion part.
  A setup row has no such part, and writes `Checks that change:` and the files at the end
  of its `Done when` cell;
- the task of the row names it in the column `Checks` of the Tasks table, which the user
  approved with the task (`sequencing.md` 5.8);
- the user allows the change. The agent records why the check changes:
  `python3 tools/tasks.py note <path> --reason "<why>"`. The entry holds the path, a hash of
  the file before and after the change, the row and the reason, and it is a request that
  `python3 tools/approve.py` lists for the user. The change counts once the user approved it,
  for the commit that brings the approval and for no later one. This holds inside a task in
  work as it does outside one, and after an update of the template:
  `python3 tools/tasks.py note tests/ tools/ --reason "<why>"`.

A plan whose row names a committed test under `Tests`, and does not open it in one of the two
ways of the first point, is not approved: `python3 tools/approve.py` does not list it for the
user, and `plan_map.py check` says so earlier.

A new test in a new file needs neither. It is locked from its first commit, so a step that
expects to work on its own tests after a commit names them too. A check that turns out to be
wrong during the work is a stop (5.10, second edge), unless the task of the row names it
under `Checks`: report it, and do not correct it before the user has allowed the change.

A row of the decision log in `docs/plan/README.md` records the reason for the reader. It
opens no check by itself, because every author can write one. The same holds for a frozen
value: its change needs the row of the decision log and the recorded reason of
`tools/tasks.py note` (`tools/check_frozen.py`). **A task may change only the frozen files
that it names** in the column `Frozen` of the Tasks table, which the user approved with the
task. For such a file the record is enough inside the task: it names the file and both of
its states, so the user sees the change at the acceptance. For any other frozen file, also
one that another task relies on, the record is a request, and the user allows the change
first.

**The rules that are repeated most are counted.** The gate `rules` of `tools/baseline.py`
finds an error that is caught and ignored, a number returned in place of an error, a test
that asserts nothing, and a skipped test. Like the other counts of `.baseline.json`, these
only fall. A fallback that is meant is declared where it happens:
`# declared fallback: <reason>`. The author of the code writes that comment, so it clears the
finding and settles nothing: `python3 tools/baseline.py declared` lists each one with its
reason, the new ones of the branch first, and the reviewer judges them.

# What one approval covers, and where it lives: a proposal for item L39

Written on 2026-12-30 for the owner, and revised on the same day after the owner asked that
an approval cover a clearly defined scope. This is a proposal and a record of the design
work. It is not a plan.

**The owner corrected their decisions later on 2026-12-30. The section "What the owner
decided, as corrected" and part C at the end of this page are what is built. Where parts A
and B or the first list of decisions say something else, part C replaces them.** In short,
the user approves tasks and never single rows, and an approval is a click. An agent decides
everything inside an approved task as long as the tools record exactly what it did. The whole
change is one pull request.

## What we recommended before the correction

We recommend two changes that are designed together.

1. **The user approves a task, and not each row.** A task states an endpoint that can be
   checked, the folders it may change, its budget and the checks it may change. Inside an
   approved task the agent adds rows, registers them and starts them without the user, and a
   row whose result contradicts its expectation does not stop the work. The user comes back
   once, at the endpoint, to accept the task. A task therefore needs two approvals, where
   each row of today's plan needs up to two and one more for every reworded line.
2. **An approval is an entry that the user signs, in one file.** The file is
   `docs/plan/approvals.jsonl`. The user signs with a key that only they can use, in a
   terminal, with one command for everything that waits. This is option 2 of part B.

Because one approval now covers more work, it matters more that an agent cannot write one.
Because approvals become rare, the terminal step of option 2 costs the user less.

The decisions we ask for are the five at the end of this page.

## The requirement that the owner added

The owner wrote on 2026-12-30:

> For the approval part, one bottleneck I met is that sometimes the approval is too rigid and
> it constantly needs back and forth which means more human intervetion that is not helpful.
> As long as we have a clearly defined scope, eveyrthing within this scope should not require
> further approval, so the process is less about breaking a large tasks into different rows,
> but to break it into smaller tasks and each task has a well-defined endpoint, within each
> small tasks, there should be more rows that it can register and start during planning but
> these don't need to have explicit approval from human and they can just search within it

## What the probes showed again today

We generated a project from a clean clone of `dev` at 4ae1e12 and ran the six probes of the
review that belong to section 2. All of them gave the results that the review reports. Our
own script, `replay.py`, splits the eight routes into 16 parts, and all 16 are open
(`before.txt`).

## Part A: what one approval covers

### Where the back and forth comes from today

Today the unit of approval is the row, and the approval covers the full text of its
registration. Four events bring the user back, and three of them recur during the work.

| Event today | How often | Under the proposal |
| --- | --- | --- |
| The plan is approved | Once | Once: one signature covers every task of the plan |
| A row is added or reworded after the approval (`approve row`) | Every time | Never, inside an approved task |
| A row that states no registration is registered at the step (`approve <n>`) | Every such row | Never, inside an approved task |
| A record is accepted (`accept <n>`), and a contradicted result holds the rows that wait for it until then | Every row that is not a setup row | Once for each task, at its endpoint |

### The task

A plan gets a table `## Tasks` above the Steps table. Each task states the following, and the
approval covers exactly this text.

| What a task states | Example in general words |
| --- | --- |
| The endpoint: a done-condition that is a command and its expected result | "`python3 tools/verify.py` passes and the table of the report holds one row per system" |
| The expected outcome and what each outcome will mean, when the task reports a number | As in today's registration, written once for the task |
| The folders that work in the task may change | `src/scoring/`, `tests/` |
| The budget | "40 GPU hours" or "the done-condition bounds this task" |
| The committed checks that the task may change | `tests/test_scoring.py` |
| Whether the task produces a number that the end goal reports | yes or no |
| The tasks that it waits for | "1" |

Each row of the Steps table names its task. A row is what it is today: one step with an
expectation that is written before its work, a step record, and tickets when it is too large
for one agent.

The unit is the same under all three options of part B. The entry of an approved task holds
a hash of the task's line in the Tasks table and of its section with the expected outcome.
The rows of the task are not part of that hash. A row that is added or reworded inside the
task therefore leaves the approval valid, and a changed endpoint, folder, budget or check
makes it invalid until the user approves the task again. The approval of the plan is one
signature over the entries of all its tasks.

### What needs no approval inside an approved task

- The agent adds a row, and rewords a row whose work has not started.
- The agent registers a row and starts it. The tool locks the registration, as described
  below.
- A row ends with its verdict. A `contradicted` or `undecided` result is recorded, the agent
  plans the next row inside the task, and nobody is asked.
- A row that turned out to be a dead end is recorded as one, and the agent takes another
  route inside the task.

The user accepts a task at its endpoint. A task whose done-condition passed does not hold up
the tasks that wait for it, as a `confirmed` record does not today, so its acceptance can
follow later and several can be accepted together. A task whose endpoint failed holds them
until the user has decided.

### What leaves the scope and needs the user again

| Event | Why it leaves the scope |
| --- | --- |
| Any change to the text of the task: endpoint, expected outcome, folders, budget, checks | That text is what the user read and signed |
| A change to a frozen value, or to a committed check that the task does not name | These guard results beyond the task |
| The budget is used up before the endpoint is reached | The user set the bound |
| The endpoint cannot be reached, so the task as a whole is a dead end | Only the user decides what replaces a task |
| An accepted task is reopened, or its accepted outcome is reversed | The user accepted that outcome |
| A row reports a number for the end goal in a task that does not say it does | A reported number needs an expectation that the user read |
| A higher cap of rows in work, and the permission to merge | They hold for the whole project |

A file changed outside the declared folders is one more case. In this build the tool lists
such files to the user when they accept the task. A refusal at the time of the write is item
L18 and stays there.

### How the lock of a registration holds without a person

The session that leads this work pointed out that this lock now rests on the tools alone. The proposal
uses three means, and it states what they cannot do.

1. **The tool commits the registration when it locks it.** `step_record.py new <row> <name>
   --from-plan` writes the record and commits it with the plan. The step gate lets the code
   folders change only when the committed record and the record on disk agree. A record that
   is removed or rewritten afterwards differs from the commit, and `check` refuses it. This
   closes the route in which an agent deleted an uncommitted record and wrote a weaker one.
2. **Each registration is an entry of the approvals file, and each entry names the entries
   before it.** The tool writes this entry without a signature. The next signature of the
   user covers every entry before it. An expectation that existed at the user's last
   signature can therefore not be replaced without breaking that signature.
3. **The expectation that matters most stays with the user.** A task that reports a number
   states its expected outcome in the task itself, and the user signs it before the work.

Two limits remain. The first concerns the time between two signatures of the user. An
agent that rewrites the history of its own branch can replace a registration of that period.
The acceptance of the task shows the commit and the time of each registration next to its
result, so that the user can see it. The second limit is that no tool can show that an agent
did not learn a result in a scratch folder before it registered the row. A person's approval
of each row never showed that either.

### How this relates to what exists

| What exists | What happens to it |
| --- | --- |
| The lines `Row approved` (pull request #50) | The approvals file replaces them. A row inside an approved task needs none. |
| A plan that was approved row by row, and any plan without a Tasks table | Each row counts as a task of one row, so the plan keeps its meaning and its user keeps approving and accepting each row. The adoption command records each approved row as such a task. |
| The line `Breakdown approved` for marginal work | It becomes an entry of the file, and its rule stays: without it the work counts as important and the run goes on. |
| Tickets under a row | Unchanged. A ticket is a part of one row for one agent and has no registration. |
| Item 4 of "What is decided" (marginal and important) | Unchanged. |
| Item 2 of "What is decided" ("An agent never drops a row") | It needs a decision; see decision 4 below. |
| The Discretion part of a registration | The budget, the checks that change and the stops move to the task. A row inside a task keeps its own smaller budget. |

## Part B: where an approval lives

### The part that is the same in all three options

The eight routes have one cause. An approval is a line of text in a file that holds other
text too: the plan, a step record, the decision log. Each tool believes the line when it
finds it, so each way of writing the line is a route.

Every option therefore starts with the same changes.

1. **One file holds every approval.** Each entry of `docs/plan/approvals.jsonl` states what
   was approved, by whom, on which date, and a hash of the exact text that the user read.
   The lines `Status: approved`, `Approved by` and `Plan reviewed by` stay in their files so
   that a reader sees the state, and they count only when an entry of the file agrees.
2. **The approval covers the whole text of its unit.** For a task this is the text of the
   table above. For a row that is its own task it is the registration and the cells of the
   Steps table, without the status and the branch.
3. **A record that is taken from the plan must hold the text of its row.** Today the guard
   compares only the hash that the record cites. After the change, `step_record.py check`
   builds the registration from the row again and refuses a record that differs.
4. **The same file holds the other decisions of the user.** The first is the acceptance of
   a task, with the verdict of each row in it, and any later change of an accepted outcome.
   The others are an exception for a frozen value or a locked check, a cap of rows above the
   default, and the permission to merge. A line in the decision log or under Amendments
   becomes a request, and it takes effect when the user has approved it.

These changes close routes 3, 4 and 8 of the table below by themselves. Routes 1, 5, 6 and 7
then depend on one question, which is route 2 in a new form: who can add a user's entry to
the file? The three options differ only in the answer.

### Option 1: the approval hook writes the entry, from the user's click

The agent asks a fixed question in the question prompt, as it does today for the plan, and
`record_approval.py` writes the entry from the user's answer. The commands `approve` and
`accept` of `step_record.py` are removed, so the hook is the only writer.

The file and the hook stay within reach of the agent, because the agent's shell runs as the
same user of the operating system as the hook. Three ways to add an entry stay open, and we
see no way to close them inside this option:

- The agent starts the hook itself with an event that it made up. The guard denies a command
  that names the hook, and a short Python command that builds the name from two parts passes.
- The agent adds a hook of its own to `.claude/settings.local.json`. The documentation of
  Claude Code states that a PreToolUse hook can fill in the answer to a question prompt
  ("answers" in "updatedInput"), so the approval hook would record an answer that no person
  gave.
- The agent writes the line of the file directly, with a script.

### Option 2: the user signs the entry with a key that the agent cannot use

At setup the user creates a signing key with a passphrase, with `ssh-keygen`, and the public
half is committed as `docs/plan/approvers`. The command `python3 tools/approve.py` lists what
waits for the user, shows what each item covers, and signs the chosen items as one entry.
`step_record.py check` verifies every signature with `ssh-keygen -Y verify`, which needs
only the public key. The check therefore gives the same answer on the user's machine, on a
cluster and in CI. A hardware key that asks for a touch works in the same way.

We tried the two commands on this machine with OpenSSH 10.5. A key with a passphrase refused
to sign without the passphrase, a signature verified against the public key, and the same
signature failed on changed text.

The agent cannot produce a signature, whatever command it runs. What it could still do is
listed here, because each of these is a limit that the pull request would state:

- It could replace the public key and write the whole file again with a key of its own. The
  check against the base branch in CI refuses a changed first entry, and the user's next
  signature fails because their key is no longer listed. We would also keep the fingerprint
  of the first key outside the project.
- It could change `tools/approve.py` so that the tool shows one thing and signs another. A
  changed tool appears in `git status` and in the diff of the pull request, and each entry
  states in plain words what it covers.
- A weak passphrase can be guessed, and a key that the user loads into `ssh-agent` can be
  used by any program of that user. The setup command creates a key for this purpose only
  and says so.

### Option 3: the hook writes the entry, and the Bash sandbox keeps the agent away from it

The user's click and the hook are those of option 1. In addition the project switches on the
Bash sandbox of Claude Code in strict mode and denies writes to the file, to `.claude/` and
to `tools/`. The documentation states that command hooks run outside the sandbox, so the hook
can write the file and no shell command of the agent can.

The sandbox runs on macOS and, with the packages `bubblewrap` and `socat`, on Linux and
WSL2. It needs a list of allowed network domains, and commands that cannot run inside it,
such as a scheduler client or a container tool, must be excluded one by one. An excluded
command runs with full access again. A login node of a cluster often cannot run it at all,
and CI cannot tell whether an entry was written under it.

### Which routes each option closes

"Closed" means that no command of the agent produces the approval. "Narrowed" means that the
route which the probe showed is closed and the three ways of option 1 stay open.

| # | Route of section 2 | Option 1 | Option 2 | Option 3 |
| --- | --- | --- | --- | --- |
| 1 | REG-1: an approved record with the agent's own expectation, also after the result | Narrowed | Closed, with the two limits of part A for a row inside a task | Closed where the sandbox runs, with the same two limits |
| 2 | REG-3, GATE-2, GATE-3: `approve` and `accept` under another spelling, and `sed` | Stays open in a new form | Closed | Closed where the sandbox runs |
| 3 | REG-4: the cells of an approved row change | Closed | Closed | Closed |
| 4 | MAP-2: a `Blocked by` cell that cannot be read counts as no blocker | Closed | Closed | Closed |
| 5 | REG-5: one Amendments line turns an accepted dead end back | Narrowed | Closed | Closed where the sandbox runs |
| 6 | REG-6, SUB-1: a decision-log row clears the frozen and the lock checks | Narrowed | Closed | Closed where the sandbox runs |
| 7 | SUB-6: the cap, the permission to merge, and the answer to a ticket's question | Narrowed | Closed for the cap and the merge; an answer is confirmed later (see below) | Closed where the sandbox runs |
| 8 | REG-10: a new approval of the plan shows no difference to the last one | Closed | Closed | Closed |

Route 4 is a defect of the plan reader and not of the approval. We would close it here,
because the blockers join the approved text: a cell that the reader cannot read then holds
the row back.

For the answer to a ticket's question we propose that the run goes on. The lead records the
user's words as it does today, the entry is marked as not confirmed, and the next list of
`tools/approve.py` shows it to the user. The task cannot be accepted before the answer is
confirmed.

### What the user does

| | Option 1 | Option 2 | Option 3 |
| --- | --- | --- | --- |
| Once | Nothing | Create the key with one command and choose a passphrase | Switch on the sandbox, and keep its lists of domains and excluded commands |
| The plan, with all its tasks | One click | One command and the passphrase | One click |
| The acceptance of a task at its endpoint | One click | The same command; one passphrase covers every item that waits | One click |
| A change that leaves the scope | One click | The same command | One click |
| Away from the machine, for example on a phone | Possible | Not possible; the run works on the other tasks and then waits | Possible |

The number of times the user is asked is the same under all three options, because it
follows from part A. The example is a plan of 3 tasks that holds 12 rows, of which 2 are
setup rows, in which 3 rows are reworded after the approval and 1 frozen value changes.

| What asks for the user | Today, row by row | With tasks |
| --- | --- | --- |
| The approval of the plan | 1 | 1 |
| A reworded row | 3 | 0 |
| The acceptance of a result | 10, one for each row that is not a setup row | 3, one for each task |
| The change of a frozen value | 0; the agent's own log row clears it today | 1 |
| Total | 14 | 5 |

Under option 2 the five are at most five runs of one command. Tasks whose endpoints passed
can be accepted together, because such a task does not hold up the tasks that wait for it.

## What breaks for a project that already holds approved records

The effect is the same in all three options. After `copier update` the project holds its
approvals as lines of text and has no file of entries, so the tools treat the plan as not
approved and the phase gate denies edits of the code. The user runs one command,
`python3 tools/approve.py adopt`, which lists every approval that it finds in the plan and
in the records and writes them as entries. Under option 2 the user creates the key first and
the entries are signed. Under options 1 and 3 the adoption is a click.

Existing step records keep their hashes, and each approved row becomes a task of one row. A
row whose table cells changed after its approval is listed as changed, and the user approves
it again. A project that never runs the command stays closed for code edits, and it is not
let through, because a missing file must not mean "the old rules apply". The review showed
that route for the `Row approved` lines. Such a project gets the relief of part A when a
planning session groups its open rows into tasks, and nothing forces that.

Option 3 also changes `.claude/settings.json` of the project, and a project whose work
needs a command that the sandbox blocks stops until that command is excluded.

## Why we recommend option 2 with tasks

- It is the only option in which the proof does not rest on recognising a command. The
  review's finding is that this recognition fails, and option 1 keeps it for three routes.
- The check is the same everywhere. A signature verifies in CI and on a second machine,
  while a click and a sandbox leave nothing that another machine can test.
- With tasks, the terminal step is rare: once for the plan, once at the endpoint of each
  task, and once for each change that leaves a scope.
- A signature also seals the registrations that the tool locked before it, which is what
  makes the lock without a person worth something.
- It can take the click back later. If live trials show that the terminal step holds up long
  runs, a click can record an entry that counts until the next signature.

The cost is real. The user needs a terminal for every approval, cannot approve from a phone,
and has one more secret to keep. The build is large. About 100 places in the tests of a
generated project write or run an approval. The plan reader, the step records, the ticket
tool, the list of what waits, the map and three skills also learn what a task is.

## How we would build it

We propose two pull requests into `dev`, the second on top of the first, because one of
this size is hard to review.

1. **The approvals file, the signature and the eight routes.** Every row counts as a task of
   one row, so plans and tests keep their shape. This pull request holds the replay of the
   routes before and after, the tests, the adoption command and the rule text.
2. **Tasks.** The Tasks table, rows that are registered and concluded inside a task without
   the user, the acceptance of a task, and the rule and skill text for planning in tasks.

Between the two, an approval costs the user more than today, because it is still asked for
each row and now needs the passphrase. Both should therefore reach `dev` before the release.

## The decisions we ask for

Each has a default, marked "recommended". "All defaults" is a complete answer.

| # | Decision | Choices |
| --- | --- | --- |
| 1 | Where does an approval live? | **Option 2, signed (recommended).** Option 1, the click. Option 3, the click with the sandbox. |
| 2 | Is the list "What leaves the scope" right? | **Yes as listed (recommended).** Or name what to add or remove. |
| 3 | May an agent register a row that reports a number for the end goal, inside an approved task? | **Only when the task says that it reports, and states the expected outcome (recommended).** Always. Never: such a row needs the user. |
| 4 | Inside a task, may an agent set a row that it added itself to `dropped`, with a reason? Item 2 of "What is decided" says that an agent never drops a row. | **Yes for its own rows, and never for a task; the acceptance of the task lists each one (recommended).** No: only the user drops any row. |
| 5 | One pull request or two? | **Two, as described above (recommended).** One pull request that holds everything. |

## What the owner decided first on 2026-12-30, which the correction below replaces

The owner answered the five questions in a dialog of the lead session, which relayed the
answers word for word. The answers approve the design. They do not approve a merge, so each
pull request still waits for the owner's word.

| # | The owner's answer | What it changes in this proposal |
| --- | --- | --- |
| 1 | "Signed, passphrase" | Option 2 is built. |
| 2 | "Yes, as listed", with the exception of answer 3 | The list "What leaves the scope" stands, without its line on a reporting row. |
| 3 | "Always holds": an agent may register a row that reports a number for the end goal in any approved task. "The agent writes the expectation and the tool locks it before the work." | Such a row no longer leaves the scope. The acceptance of the task shows the expectation, its commit and its time next to the result. |
| 4 | "Yes, its own rows" | An agent may drop a row that it added itself, with a reason, and never a task. The acceptance of the task lists each dropped row. |
| 5 | "Two, as they come": "signatures are merged first and tasks follow." | The first pull request holds the approvals file, the signature and the eight routes. The second holds tasks. |

One detail of option 2 changed during the build. The proposal said that the fingerprint of
the first key would also be kept outside the project. The build does not do this, because a
second machine and CI would not hold that copy, and the check must give the same answer
everywhere. The first entry of the file names the first key instead. A later key counts only
when an entry that an existing key signed names it, and the check refuses a file in which an
entry of the committed history is missing or changed.

## What the owner decided, as corrected on 2026-12-30

The owner wrote to the lead session that some of their first answers were mistakes. The lead
relayed the message in full and word for word:

> within an approved task, an agent can make decisions without me as long as they record what
> they did exactly. For rows that report numbers, an agent only needs reports or drop it if
> needed. For the approval, I only approve tasks, not the specific rows within a defined task.
>
> Update the decision to reflect my correct thoughts. I misclicked some parts

The lead then asked about the parts that this message leaves open. The table gives each
question in short and the answer that the owner selected, as the lead relayed them.

| Question | The owner's answer |
| --- | --- |
| Which events still stop the agent and need the user? A change to the task's own text, reopening an accepted task, and the permission to merge always do. The choices were "Frozen value or locked check", "Budget used up", "Endpoint cannot be reached" and "Write outside the folders" | "Budget used up" and "Endpoint cannot be reached". The other two were left unticked, so the agent decides them and records them |
| Which rows inside an approved task may an agent drop without the user, with the reason recorded? | "Any row in the task": "You approve tasks and not rows, so an agent may drop any row inside the task. The acceptance of the task lists each dropped row and its reason." |
| Where is the approval of a task recorded? | "Click only": "One click and no setup. An agent could still record an approval by three routes." This is option 1 of part B |
| How is it built? | "One pull request": "Everything in one pull request, with one large review." |
| Unchanged: may an agent register a row that reports a number for the end goal inside an approved task? | "Always holds" |

The answers decide the design. They do not approve a merge, and the pull request waits for
the owner's word.

Later on the same day the lead put the open point of C.5 to the owner. The question that
the owner saw, as the lead relayed it, was "Inside an approved task, which frozen values and
locked checks may an agent change?", with the choices "Only the task's own" and "Any, with a
record". The owner's answer, word for word: "Only the task's own". Sections C.2, C.3 and C.5
below are written for that answer.

| # | First answer | Corrected answer |
| --- | --- | --- |
| 1 | Signed, with a passphrase (option 2) | A click (option 1), with no setup |
| 2 | The list "What leaves the scope" as it stood | Six events need the user, and the rest is the agent's decision with a record (C.3) |
| 3 | "Always holds" | The same |
| 4 | An agent may drop a row that it added itself | An agent may drop any row of the task |
| 5 | Two pull requests | One pull request |

## Part C: the design after the correction

### C.1 What the user approves

The user approves tasks. A plan holds a table `## Tasks`, and each row of the Steps table
names its task, as part A describes. The user is asked in four situations only.

| When | What the user is shown | How often |
| --- | --- | --- |
| The plan is ready | Every task with its endpoint, folders, budget, checks and frozen files | Once, and again after a planning session that changes a task |
| A task reaches its endpoint | The record of the task (C.4) | Once for each task |
| A task stops: its budget is used up, or its endpoint cannot be reached | The reason, and what was done so far | When it happens |
| A decision for the whole project: the permission to merge, a higher cap of rows in work | The new value | When it changes |

The approval of a task covers the text of the task and nothing of its rows. No row is
approved, and no record of a row is accepted, by the user.

### C.2 What an agent decides inside an approved task

Inside an approved task the agent decides alone, on one condition that the tools enforce: the
decision leaves a record that the agent cannot remove without the removal showing. Either
the tools compute the record from git and the plan, or a check refuses the commit until the
entry exists.

| Decision of the agent | The record that it leaves | Who makes the record |
| --- | --- | --- |
| A row is added to the task, or reworded before its work starts | The rows of the task as they read at the approval, compared with the rows at the endpoint | The tool, from the approval entry and the plan |
| A row is registered and started, also one that reports a number for the end goal | The registration, its hash, the time and the commit, written before the work | The tool, when it locks the registration |
| A row ends with its verdict, also `contradicted` or `undecided`, and the work goes on | The step record with the result and the verdict, closed by the tool | The agent writes the result, and the tool closes the record |
| A row is dropped, any row of the task | The row, the reason and the time | The tool, through the command that drops the row |
| A frozen file that the task names changes | The file, its content hash before and after, the reason, the task and the row | The agent states the reason, and the frozen check refuses the commit without the entry |
| A committed check that the task names changes | The commit. The user approved the task with the check named, so no entry is needed | Git |
| A file changes outside the folders that the task declares | The file, the reason, the task and the row | The agent states the reason, and a check refuses the commit without the entry |

The entries are lines of `docs/plan/task-log.jsonl`. The file only grows. Each entry names
the entries before it, and `step_record.py check` compares the file with the committed one
at each commit and in CI, so a line that was removed or changed fails the check.

A row that reports a number keeps the rule that makes a number mean something: the
expectation is written and locked before the work. What changes is who locks it. The tool
does, and the record of the task shows the expectation, its commit and its time next to the
result. The agent then reports the number or drops the row, as the owner wrote.

### C.3 What stops the agent and needs the user

| Event | What the tools do |
| --- | --- |
| The text of an approved task changes: endpoint, expected outcome, folders, budget, checks, frozen files | The approval no longer covers the task, and no row of it starts until the user has approved it again |
| An accepted task is to be reopened | No row of an accepted task starts. A planning session changes the task or adds one, and the user approves that |
| The permission to merge | It counts as far as the user approved it |
| The budget of the task is used up before its endpoint | The agent stops the task with the reason. No further row of it starts until the user has decided |
| The endpoint cannot be reached | The same |
| A frozen value or a committed check that the task does not name is to change | The two guards deny the edit. The agent records the request with `tools/tasks.py note`, the list for the user shows it, and the frozen check and the lock check refuse the commit until the user has allowed the change |

Nothing measures a budget that is written in words, so the tools cannot see that it is used
up. The rule tells the agent to stop the task, and the tools hold a stopped task.

The owner was not asked about the cap of rows in work. It stays as part A proposed: a higher
cap counts once the user approved it.

### C.4 What the user sees when a task reaches its endpoint

The acceptance of a task shows one page that the tool builds. It lists every row of the
task with its expectation, the commit and the time of its registration, its verdict and its
result. It then lists every entry of C.2. These are the rows that were added or reworded
since the approval, and the dropped rows with their reasons. They are also each changed
frozen value or check, and each file outside the folders, with the reason. The user accepts
the task with one click after this page.

### C.5 A frozen value or a locked check inside a task

This is route 6 of the review. The owner's answer to it is "Only the task's own": inside an
approved task an agent may change the frozen files and the committed checks that the task
names, and no other.

A task names its own in two cells of the Tasks table, `Checks` and `Frozen`, and the user's
approval of the task covers both cells. A file or a folder may be named.

| What changes inside the task | What the tools ask for |
| --- | --- |
| A frozen file that the task names | The row of the decision log and the entry of `tools/tasks.py note`. The entry holds the path, a hash of the content before and after the change, the reason in the agent's words, the task, the row in work and the time. The frozen check accepts the change only in the commit that also brings the entry |
| A committed check that the task names | Nothing more. The task is the agreement, as the row `Checks that change` of a registration is |
| Any other frozen value or committed check, also one that another task relies on | The user. The guards deny the edit by a file tool. The entry of `tools/tasks.py note` is then a request, `python3 tools/approve.py` lists it, and the two checks refuse the commit until the user has allowed the change |
| `pyproject.toml` | It counts as a committed check only where its tables for ruff, mypy and pytest change. A new dependency is a file outside the folders, which the agent records |

The check at the commit reads what the approved text of the task names. An entry that
claims the task for a file that the task does not name allows nothing, so a script that
writes such an entry gains nothing by it. Outside a task in work, both checks refuse as
before, and a row of the decision log opens nothing.

We first built the other reading, "Any, with a record", because the question had not been
put to the owner. That build is commit 90a09ac of the branch, and `task-walk.txt` of that
commit shows a frozen value changing with the record alone.

### C.6 Where the approval lives: the click

This is option 1 of part B. The agent asks a fixed question in the question prompt. The tool
writes the text of the question from what waits, the hook `record_approval.py` refuses any
other wording, and the hook writes the entry when the user chooses the approval. A user
without a question prompt runs `python3 tools/approve.py` in a terminal, which asks for a
typed yes. The command does not approve when it has no terminal.

Every approval is an entry of `docs/plan/approvals.jsonl`, as in the first build. The entry
keeps its fields `key` and `signature`, which are empty, so a signature can be added later
without a change of the file. The lines `Status: approved`, `Approved by` and
`Plan reviewed by` count only with their entry.

The routes of the review, under this option:

| # | Route | State with the click |
| --- | --- | --- |
| 1 | An approved record with the agent's own expectation | By design inside a task: the tool locks the expectation, and the record shows it. Outside a task the line counts for nothing without an entry |
| 2 | `approve` and `accept` under another spelling, and `sed` | A written line approves nothing. **The route stays open in a new form.** An agent that sets out to do it can start the hook with an event that it made up, or add a hook that fills in the answer. It can also write the entry with a script, or give the command a terminal of its own making |
| 3 | The cells of an approved row change | Replaced: the approval covers the text of the task. Rows inside it are the agent's, and the record shows what changed |
| 4 | A `Blocked by` cell that cannot be read | Closed |
| 5 | An Amendments line reverses an accepted dead end | Closed for an accepted task, as far as route 2 allows. Inside a task in work it is the agent's decision |
| 6 | A decision-log row clears the frozen and the lock checks | By design inside a task, with the record of C.5. Closed outside a task |
| 7 | The cap, the permission to merge, a ticket's answer | Counted as far as an entry holds them, so open only through route 2 |
| 8 | A new approval shows no difference | Closed: the approval prints what changed in each task |

Option 1 cannot show that a person gave an approval. What it does give is one file in which
every approval and every decision is an entry. A forged entry is then a dated line in the
diff, and no longer a word in a file that holds other text.

### C.7 Plans without tasks

A plan without a Tasks table keeps working. Each row counts as a task of one row, so its
user approves and accepts each row, with a click. A planning session groups the open rows
into tasks when the user wants the relief of C.1.

### C.8 One pull request

Pull request 59 holds the signed build of the first decisions. It is reworked in place into
the click and the tasks, and stays one pull request. The signed build stays in the history of
the branch, at commit bf6297f, for the day on which a signature is wanted.

## What we did not check

- No live Claude Code session ran. The statements about hooks, the question prompt and the
  sandbox come from the documentation, which a helper agent read on 2026-12-30:
  <https://code.claude.com/docs/en/hooks.md>, <https://code.claude.com/docs/en/sandboxing.md>,
  <https://code.claude.com/docs/en/sandbox-setup.md> and
  <https://code.claude.com/docs/en/permissions.md>. The lead did not open these pages again.
- The three ways around option 1 follow from reading the code and the documentation. No
  probe ran them, because option 1 is not built.
- The oldest OpenSSH that signs and verifies in this way was not looked up. The setup
  command would test it and say so when the version is too old.
- Part A is a design on paper. No agent has planned in tasks, and whether two approvals for
  each task remove the back and forth that the owner met is not shown until a live trial.
- The reading of the owner's words in part A is ours. Where it differs from what the owner
  meant, decisions 2 to 4 are the place to say so.
- Part C is our reading of the corrected answers. The point of C.5 that was not put to the
  owner is the one we are least sure of.

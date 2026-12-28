# Design: kinds of step, parallel rows, and long runs

> Built, and kept as a record. The plan of this repository is `plan.md`.

This design turns the three strongest lessons of the study in `README.md` into changes to
the template. The user chose to design all three together on December 21, 2026:

- **U1** sets the process of a step by its kind, so that setup work finishes on its own and
  exploratory work runs to completion.
- **U2** runs independent rows of the plan in parallel, each in a fresh session or worktree.
- **U3** keeps the agent able to run long. It combines L1, L5 and U4 of the study: fewer
  rules loaded in every session, a fresh start from the files when a session drifts, and
  ready work that continues while one step waits for the user.

**Decisions.** On December 21, 2026 the user chose the recommended option for C1, C5, C8
and C9 through the question prompt. The other five choices, C2, C3, C4, C6 and C7, follow
their recommendations unless the user changes them before the work starts. The design
therefore stands as written. Kind sits beside the tier, the default cap is three rows, and
the always-loaded text is limited to 150 lines. A first compaction restores the row's
context, and a second one ends the session with a handoff.

Each part below states the mechanism, the choices that are the user's to make, with a
recommendation, and the files that would change. Section 4 lists what stays as it is, and
section 5 gives the order of the work and the trial. Nothing under `template/` changes until
the user has picked the choices. The changes would then go to a branch from `dev`, with one
generality entry per change.

## 1. U1: the kind of a step sets its process

### 1.1 The mechanism

The Steps table of `docs/plan/PLAN.md` gets a column **Kind** with three values. The user
approves the kind of each row with the plan, so the agent cannot move a row into a lighter
kind on its own.

| Kind | What the row does | Expectation locked before the work | Where the agent stops | Review | Who closes it |
| --- | --- | --- | --- | --- | --- |
| **setup** | Builds what later steps run on: the environment, CI, a data import, a job script | No. The done-condition is the whole expectation | When the done-condition command fails after the budget is spent, or a change would touch something the row does not own | None beyond lint. CI must still be seen to go red once (4.6) | The agent, when the done-condition command succeeds. The user gets one line |
| **exploratory** | Tries a method, a first metric or a setting, to learn what later rows should do | Yes, through the plan's approval, as today | Only when the budget is spent or a change would touch something the row does not own. A false assumption is recorded and the run goes on | As its tier requires, which is one independent review for a standard row | The user, by accepting the record |
| **reportable** | Produces a number that the end goal reports, or a check that guards such a number | Yes, as today | At all three edges of 5.10, as today | As the load-bearing tier requires today | The user, by accepting the record |

**Setup rows.** A setup row gets a short record that `tools/step_record.py new <row> <name>
--from-plan` creates from the approved plan. It holds the title, the done-condition, the
budget, the result and the output of the done-condition command, and no registration. The
agent closes it with a new command, `step_record.py done <row>`, which refuses unless the
Result section holds the command's output. A setup row may not write a number that the end
goal reports, and it may not change the code that computes one. Such code, for example a
featurizer or a scoring function, belongs to an exploratory or reportable row, where it is
reviewed. The report that `tools/report.py` writes lists setup rows apart from the
results, so that it cannot present a setup row's output as a finding.

**Exploratory rows.** The registration and its lock stay, because the user values the
approval before budget is spent. The third edge of 5.10 changes for this kind: a false
assumption no longer stops the run. The agent records the assumption as "not held," notes
what it changed in the run, and continues to the end of the budget or the done-condition.
The Result section then opens with a short account of what was tried, what was seen and
what it means for the next rows, so that the user reads one complete story instead of
several partial ones.

**Reportable rows** keep today's process. They are the reason the lock exists, because a
reported number means something only against an expectation fixed before it existed.

**Step 1.** Rule 5.2 stays: step 1 of every plan is tests and CI. Its row becomes a setup
row, and its done-condition still requires a red run on a deliberately broken commit.
`change-scope.md` 3.2 then names as load-bearing only the checks that guard a reported
result, such as a frozen-value check or the validation of a scorer, and no longer the CI
setup itself.

### 1.2 Choices

| # | Question | Options | Recommendation |
| --- | --- | --- | --- |
| C1 | How do kinds relate to tiers? | (a) Kind is a new column. It sets the lock, the stops and who closes the row. The tier stays and sets the number of reviews. (b) Kinds replace tiers. Setup absorbs trivial, exploratory takes standard, and reportable takes load-bearing. (c) Tiers stay, and setup and exploratory work become two exceptions in the rules | (a). Under (b), a module that computes results but reports no number itself, such as a featurizer, would get either no review as setup or the heaviest review as reportable. Two columns keep a standard review for such a module |
| C2 | Does a setup row get a record? | (a) A short record that the agent closes. (b) No record; the phase gate reads the plan row instead | (a). Every gate, the map and the report already read records, so a short record changes the least code |
| C3 | What does an exploratory row do when an assumption fails? | (a) Record it and continue to the end of the budget. (b) Continue unless the agent judges that the rest of the run would be pointless, and then stop | (a). Rule (b) brings back the frequent stops the user reported, because the agent judges the run pointless often |

### 1.3 Files that would change

The rules: `change-scope.md` 3.2 and 3.3, `sequencing.md` 5.2, 5.8 and 5.10, and the stage
table of `CLAUDE.md.jinja`. The skills: `/plan-project` (the Kind column and the critic's
check that kinds are honest), `/work` (the stages per kind), `/reevaluate` (the account
for exploratory rows) and `/register-step`. The files: `docs/plan/PLAN.md` and
`docs/plan/steps/README.md`. The tools: `plan_steps.py` (the column), `step_record.py`
(short records and `done`), `report.py` and `plan_map.py`. The hooks: `stop_gate.py`, which
must not ask for a review record while a setup row is in work, and `guard_phase.py`. The
agent `plan-critic.md` checks that no row whose done-condition reports a number is marked
setup. The tests of each tool and hook change with it.

## 2. U2: independent rows run in parallel

### 2.1 The mechanism

A row is **ready** when every row in its `Blocked by` column is closed, or is awaiting the
acceptance of a `confirmed` result. Two ready rows may run at the same time when the
folders that they change do not overlap. The Steps table gets a column **Touches** that
lists those folders, and the user approves it with the plan.

The lead session dispatches each ready row with its own branch, worktree, step record and
budget, up to a cap that `docs/plan/README.md` states. Each dispatched row receives a brief
written from files: its row of the plan, its registration, the attempts that it cites and
the handoff rules. The parallel sessions do not message each other, do not create
worktrees of their own, and change only the folders in their Touches cell. Each row ends as
its own pull request, as one step ends today (3.4). The lead tracks which rows run where.

Three rules change so that this is allowed:

- `sequencing.md` 5.1 allows parallel rows, which it forbids today. Rule 5.6 keeps the
  parallel work inside one step as it is.
- The limit of one record in work becomes a limit on rows in work, set by the cap, and
  `step_record.py check` refuses two records in work whose Touches cells overlap.
- A record whose verdict is `contradicted` or `undecided` holds up only the rows that list
  it under `Blocked by`. Today it holds up every row. This rule is also what lets U3 keep
  ready work going while the user reads the record.

### 2.2 Choices

| # | Question | Options | Recommendation |
| --- | --- | --- | --- |
| C4 | How does the plan say which rows may run together? | (a) A Touches column of folders, with readiness taken from `Blocked by`. (b) A Parallel group column, in which the user names the rows that may run together | (a). It needs no extra decision from the user, and the tool can check the overlap. Rule (b) is simpler to read but is a decision the user must make for every group |
| C5 | How many rows may run at once? | (a) A cap in `docs/plan/README.md`, three by default. (b) Five by default. (c) No default; `/onboard` asks | (a), with the cap stated beside the budget so that the user sees the cost together. The book's incidents of 101 and 187 parallel processes argue for a small default |
| C6 | How does the lead start a parallel row? | (a) The best way the client offers: a new session where the client has a tool for it, else a subagent in its own worktree, else a brief that the user starts. (b) Always a subagent in its own worktree | (a). A subagent returns within the lead's turn and cannot run for hours, and a separate session keeps its own fresh context. The rule names the result that is required, its own worktree, branch, record and brief, and not one client's tool |

### 2.3 Files that would change

The rules: `sequencing.md` 5.1, 5.6 and 5.8, and `change-scope.md` 3.4 for the branch of a
parallel row. The skills: `/work` (finding ready rows and dispatching them),
`/plan-project` (the Touches column and the cap) and `/ship-slice` (one pull request per
parallel row). The files: `docs/plan/PLAN.md`, `docs/plan/README.md.jinja` and
`docs/plan/steps/README.md`. The tools: `plan_steps.py` (the column), `step_record.py`
(the in-work limit and the overlap check), `report.py`, `plan_map.py` and `notebook.py`
(several rows in work). `guard_phase.py` needs no change, because each worktree holds its
own record in work.

## 3. U3: the agent keeps running

### 3.1 Fewer rules in every session

Today the six rule files and `CLAUDE.md` hold about 1,400 lines, and the writing style
adds about 190. Claude Code loads every file under `.claude/rules/` that has no path
restriction at the start of every session. The proposal moves the rules out of the
folder that loads them, keeps a short `CLAUDE.md`, and lets each skill name the sections
that it needs. The hooks already cite rule numbers in their messages, so a denied action
still points the agent to the section to read.

| # | Question | Options | Recommendation |
| --- | --- | --- | --- |
| C7 | How are the rules loaded? | (a) The rules move to `docs/rules/`, which nothing loads by itself. `CLAUDE.md` keeps the end goal, the never-do list, the stages and an index of the rules. Each skill names the sections to read. (b) The rules stay and get a `paths` restriction where one fits. (c) The rules are only shortened | (a). Most rules concern a kind of work rather than a set of files, so (b) would leave most of them loaded. A test in this repository then fails when the lines that load in every session exceed the limit of C8 |
| C8 | How long may the always-loaded text be? | (a) 150 lines. (b) 100 lines. (c) 50 lines, as in the book | (a) for the first version, because `CLAUDE.md.jinja` holds the end goal and the enforcement table, which every session needs. The test makes it easy to lower later |

### 3.2 A fresh start when a session drifts

Claude Code starts a hook with the source `compact` after it compacts a conversation, and
the template's `session_start.py` treats that event like any other start today. The
proposal uses it.

| # | Question | Options | Recommendation |
| --- | --- | --- | --- |
| C9 | What happens after a compaction? | (a) At the first compaction, the hook adds the registration of the row in work, its attempts and the open questions to the context, and the agent goes on. At the second in the same row, the agent writes the handoff. The lead or the user then starts a fresh session for the row. (b) The agent writes the handoff at the first compaction. (c) Nothing changes, and the rule only asks the agent to restart when it notices drift | (a). The first compaction loses little when the hook restores the row's registration, and the book's worst failures came after several compactions. A rejected approach is also written to `memory/attempts.jsonl` when it is rejected, so that a compaction cannot lose it |

### 3.3 Ready work continues while a step waits

With U2 in place, a step that stops at an edge of 5.10 no longer stops the run. The agent
writes the question under **Open decisions** in the plan, as 5.10 already requires, and
starts or continues the next ready row. At the end of a turn, the agent asks every open
question in one message, so that the user answers them together rather than once every few
minutes. This part needs no choice of its own beyond C4 to C6, and it changes `/work` and
`sequencing.md` 5.10.

### 3.4 Files that would change

All six rule files move, with their links: `CLAUDE.md.jinja`, `docs/GUIDE.md`, the root
`README.md`, every skill and every hook message that names `.claude/rules/`, and the tests
that check those links. `session_start.py` gains the compaction branch, and
`.claude/settings.json` needs no new hook because SessionStart already runs. A new test in
this repository counts the always-loaded lines.

## 4. What stays as it is

The approval of the plan, with its question prompt and `record_approval.py`, stays. So do
the lock of a registration, the frozen-value guard, the attempts record, the run register
and the report, and the review and the lock of reportable rows. The user said that
approving before budget is spent is a good thing, and U1 keeps it for both exploratory and
reportable rows.

## 5. Order of the work and the trial

The parts depend on each other in one direction. U3's ready work needs U2's parallel rows,
and U2's rule on what a verdict holds up is easier to write once U1 names the kinds. So the
work would go in this order, each as its own pull request into `dev`:

1. U3.1, moving the rules and adding the line-count test. It changes no behavior, and it
   makes every later edit smaller to read.
2. U1, the kinds of step.
3. U2 with U3.3, parallel rows and ready work.
4. U3.2, the compaction branch of the SessionStart hook.

Each pull request records its generality entry before the write, as the root `CLAUDE.md`
requires.

### 5.1 The release is v0.1.0

On December 21, 2026 the user asked for this work to be released as v0.1.0 rather than
v0.0.3, because it changes the structure of a generated project. The rules move, the plan
gains two columns, and more than one step may be in work. The release notes must say that a
project updated with `copier update` loses `.claude/rules/` and gains `docs/rules/`, and
that its own edits to the rule files carry over only through the usual merge of the update.
The release itself touches `main` and a tag, so it happens only when the user asks for it
at that time.

### 5.2 A small test project before the release

After the fourth pull request, a small test project runs the new process before the
release. It has two layers.

**A scripted layer in this repository.** A new test generates a project and writes a fixed
plan of five rows into it, then drives the tools without an agent. The plan has a setup row
for CI, a setup row for the data, two exploratory rows that touch different folders and
depend only on the setup rows, and a reportable row that compares the two. The test checks
four things. `step_record.py` lets the two exploratory rows be in work at once and refuses
a third row whose folders overlap. A setup row closes with `done` and without a person.
A `contradicted` verdict on one exploratory row holds up the reportable row and not the
other exploratory row. `report.py` lists the setup rows apart from the results. This layer
runs in CI with the other generation tests.

**A live layer, run once by the user.** The same five rows run with an agent on a small
problem that needs no cluster and no network. One example is the comparison of two simple
group-contribution estimates of a property, such as boiling point, against a fixed table
of ten small molecules. Another is the comparison of two small regression models on a fixed
public toy data set. The live run should show four things:

- The setup rows close without the user.
- The exploratory rows end with complete results and one account each.
- The two exploratory rows run at the same time, each in its own session or worktree.
- The user is asked less often than every few minutes. The run records the times of the
  user's instructions, so that the gaps can be compared with the user's last large project.

The result of both layers goes into `plan.md` before the user decides
on the release.

## 6. Generality

The three parts were judged in section 3 and section 4.7 of `README.md`. In short, setup,
exploration and reportable measurement are stages of quantum chemistry, molecular dynamics,
materials and medicinal chemistry projects, and of machine learning studies. Independent
comparisons, such as two force fields, two docking protocols or two model architectures,
occur in each of them. A shorter always-loaded context and a fresh start after drift help
every domain and harm none. No choice above depends on one project. The default cap of C5
and the line limit of C8 are template defaults that a project can change in its own files.

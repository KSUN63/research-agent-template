# Where an approval lives: three options for item L39

Written on 2026-12-30 for the owner. This is a proposal and a record of the design work. It
is not a plan, and nothing under `template/` changes until the owner has chosen.

## What we recommend

We recommend option 2. An approval becomes an entry in one file, `docs/plan/approvals.jsonl`,
and each entry carries a signature made with a key that only the user can use. The user
approves in a terminal with one command, which lists everything that waits for them, and
types the passphrase of the key once for the whole list.

Option 2 is the only one of the three that meets the aim of L39 on every machine and in CI.
Options 1 and 3 keep the click in the question prompt. Option 1 leaves a route open by which
an agent records an approval by itself, and option 3 depends on the Bash sandbox of Claude
Code, which changes how every command of a project runs.

The decision we ask for is which option to build.

## What the probes showed again today

We generated a project from a clean clone of `dev` at 4ae1e12 and ran the six probes of the
review that belong to section 2. All of them gave the results that the review reports.

- An agent wrote an approved record with its own expectation through the Write tool.
- It accepted a contradicted record with `python3 -m step_record accept`, and it approved a
  draft plan in the same way.
- It wrote `Status: approved` with `sed`.
- It changed the kind and the done-condition of an approved row.
- It turned an accepted dead end back with one Amendments line.
- It cleared the checks on a frozen value and a locked test with a decision-log row of its
  own.

## The part that is the same in all three options

The eight routes have one cause. An approval is a line of text in a file that holds other
text too: the plan, a step record, the decision log. Each tool believes the line when it
finds it, so each way of writing the line is a route.

Every option therefore starts with the same four changes.

1. **One file holds every approval.** Each entry of `docs/plan/approvals.jsonl` states what
   was approved, by whom, on which date, and a hash of the exact text that the user read.
   The lines `Status: approved`, `Row approved`, `Breakdown approved`, `Approved by` and
   `Plan reviewed by` stay in their files so that a reader sees the state, and they count
   only when an entry of the file agrees with them.
2. **The approval of a row covers the whole row.** The hash covers the registration and the
   cells of the Steps table that state the step, the done-condition, the kind, the
   importance, the tests, the budget, the folders and the blockers. The status and the
   branch are left out, because they change during the work.
3. **A record that is taken from the plan must hold the text of its row.** Today the guard
   compares only the hash that the record cites. After the change, `step_record.py check`
   builds the registration from the approved row again and refuses a record that differs.
4. **The same file holds the other decisions of the user.** The first is the acceptance of
   a record, with its verdict and its answer to "Reaches the end goal", and any later change
   of that answer. The others are an exception for a frozen value or a locked check, a cap
   of rows above the default, and the permission to merge. A line in the decision log or
   under Amendments becomes a request, and it takes effect when the user has approved it.

These four changes close routes 3, 4 and 8 of the table below by themselves. Routes 1, 5, 6
and 7 then depend on one question, which is route 2 in a new form: who can add an entry to
the file? The three options differ only in the answer.

## The three options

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

## Which routes each option closes

"Closed" means that no command of the agent produces the approval. "Narrowed" means that the
route which the probe showed is closed and the three ways of option 1 stay open.

| # | Route of section 2 | Option 1 | Option 2 | Option 3 |
| --- | --- | --- | --- | --- |
| 1 | REG-1: an approved record with the agent's own expectation, also after the result | Narrowed | Closed | Closed where the sandbox runs |
| 2 | REG-3, GATE-2, GATE-3: `approve` and `accept` under another spelling, and `sed` | Stays open in a new form | Closed | Closed where the sandbox runs |
| 3 | REG-4: the cells of an approved row change | Closed | Closed | Closed |
| 4 | MAP-2: a `Blocked by` cell that cannot be read counts as no blocker | Closed | Closed | Closed |
| 5 | REG-5: one Amendments line turns an accepted dead end back | Narrowed | Closed | Closed where the sandbox runs |
| 6 | REG-6, SUB-1: a decision-log row clears the frozen and the lock checks | Narrowed | Closed | Closed where the sandbox runs |
| 7 | SUB-6: the cap, the permission to merge, and the answer to a ticket's question | Narrowed | Closed for the cap and the merge; an answer is confirmed later (see below) | Closed where the sandbox runs |
| 8 | REG-10: a new approval of the plan shows no difference to the last one | Closed | Closed | Closed |

Route 4 is a defect of the plan reader and not of the approval. We would close it here,
because the blockers join the approved text of a row: a cell that the reader cannot read
then holds the row back.

For the answer to a ticket's question we propose that the run goes on. The lead records the
user's words as it does today, the entry is marked as not confirmed, and the next list of
`tools/approve.py` shows it to the user. The record of that row cannot be accepted before
the answer is confirmed.

## What the user does for each approval

| | Option 1 | Option 2 | Option 3 |
| --- | --- | --- | --- |
| Once | Nothing | Create the key with one command and choose a passphrase | Switch on the sandbox, and keep its lists of domains and excluded commands |
| The plan | One click | One command and the passphrase | One click |
| A row, a breakdown, the acceptance of a record | One click each; today each is a command in a terminal | The same command; one passphrase covers every item that waits | One click each |
| Away from the machine, for example on a phone | Possible | Not possible; the run waits, as it does today for an acceptance | Possible |

## What breaks for a project that already holds approved records

The effect is the same in all three options. After `copier update` the project holds its
approvals as lines of text and has no file of entries, so the tools treat the plan as not
approved and the phase gate denies edits of the code. The user runs one command,
`python3 tools/approve.py adopt`, which lists every approval that it finds in the plan and
in the records and writes them as entries. Under option 2 the user creates the key first and
the entries are signed. Under options 1 and 3 the adoption is a click.

Existing step records keep their hashes. A row whose table cells changed after its approval
is listed as changed, and the user approves it again. A project that never runs the command
stays closed for code edits, and it is not let through, because a missing file must not mean
"the old rules apply". The review showed that route for the `Row approved` lines.

Option 3 also changes `.claude/settings.json` of the project, and a project whose work
needs a command that the sandbox blocks stops until that command is excluded.

## Why we recommend option 2

- It is the only option in which the proof does not rest on recognising a command. The
  review's finding is that this recognition fails, and option 1 keeps it for three routes.
- The check is the same everywhere. A signature verifies in CI and on a second machine,
  while a click and a sandbox leave nothing that another machine can test.
- The user's effort stays close to today's. The acceptance of a record, the approval of a
  row and the approval of a breakdown are commands in a terminal already. The plan moves
  from a click to that command, and the passphrase is new.
- It can take the click back later. If live trials show that the terminal step holds up long
  runs, a click can record an entry that counts until the next signature. That addition
  uses the same file and the same check, so nothing built now is thrown away.

The cost is real. The user needs a terminal for every approval, cannot approve from a phone,
and has one more secret to keep. The build is also the largest of the three, because about
100 places in the tests of a generated project write or run an approval and each needs a
key for tests.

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

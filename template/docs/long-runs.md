# Long runs

How to give one Claude Code session a goal and let it work through the approved plan for hours
on one subscription, without a message for each step. `docs/rules/sequencing.md` 5.12 is the
rule for the agent; this page is for you.

## Before the first run

1. The plan is approved, and its **Touches** cells are filled in. A plan without them runs one
   row at a time. You approve the tasks of the plan with one answer: the agent shows you what
   `python3 tools/approve.py` lists and asks one question in the question prompt. In a
   terminal of your own, `python3 tools/approve.py sign all` does the same after a typed `yes`.
2. `docs/plan/README.md` states the cap, `Rows in work at once: 3`. Three or four agents is the
   practical limit: each one spends from the same subscription, and one session reads all their
   reports. The cap counts up to the number that you approved, which your approval of the plan
   does for the line as it reads then.
3. The same file answers "May the agent merge a finished row". With "yes", which you approve in
   the same way, rows that wait for each other run through. Otherwise the run stops at the
   first row that needs a merge, and you merge.
4. Everything under `docs/plan/` and `memory/` is committed, and Claude Code trusts the folder:
   you opened it once and accepted the question.

A row that is too large for one agent can hold several tickets, such as 3.1 and 3.2, in the table
under **Tickets** of the plan. The commands then take `3.1` where they take a row, and the cap
counts each ticket. The tickets come together on the branch of the row, so you still get one pull
request and one result to read for each row. Each ticket passes the verify command of its own
importance, and the row passes it again on the joined work. An important ticket ends only with a
review of its committed work by an agent that did not write it.

**A run does not wait for you inside a task.** Inside a task that you approved, the agents add,
start and drop rows, go on after each result, and record what they decide. The run comes back
to you in three cases. A task is stopped because its budget is used up or its endpoint cannot
be reached. The text of a task has to change. A task is at its endpoint.
`python3 tools/tasks.py report <task>` prints what you read before you accept it. It lists
every result with its expectation, every dropped row and every recorded change, each with its
reason.

**You see what nobody reviewed.** Work that the plan marks `marginal` gets the quick check and no
review. Inside a task that you approved the mark counts at once, and the report of the task
lists that work. For a row outside the tasks, the mark counts once you approved the breakdown
that holds it, and `python3 tools/approve.py` lists a breakdown that was written or changed
later. Without that approval the run goes on, and the work is reviewed like the rest.

**One answer covers what has collected.** During a long run, `python3 tools/approve.py` lists
everything that waits for you: tasks to approve or to accept, stopped tasks, answers that the
lead passed on in your name, and a changed cap. The agent asks one question for the whole
list, and `Approve` records every item of it. `python3 tools/approve.py sign all` does the
same in a terminal of your own. Read the diff of `docs/plan/approvals.jsonl` after a run:
every approval is a dated line there, and the file cannot prove who gave it.

To see how a piece of work helps your end goal, ask the session, or run
`python3 tools/tickets.py chain 3.1`, or `chain 3` for a whole row. It prints what the work produces,
what uses that and what would be lost without it, up to your own words for the goal.

## What has to be in your personal settings

Auto mode lets the session act without a permission prompt for each command, after a separate
check of each action. Its settings belong in **your own** file, `~/.claude/settings.json`.
Claude Code ignores `autoMode`, and the values `auto` and `bypassPermissions` of `defaultMode`,
in a project's `.claude/settings.json` and `.claude/settings.local.json`, so that a repository
cannot give itself these rights. You install it once for each machine, in a terminal in the
project folder:

```bash
python3 tools/auto_mode.py
```

It shows the change, asks you, keeps your other settings, and saves the earlier file beside the
new one. `--allow "<sentence>"` adds a line to `autoMode.environment`. The full form is:

```json
{
  "permissions": {
    "defaultMode": "auto"
  },
  "autoMode": {
    "environment": [
      "$defaults",
      "Trusted repo: <the address of this project's remote>",
      "Compute: jobs may be submitted with <your submit command> to <the partitions that you allow>"
    ]
  }
}
```

| Setting | Why |
| --- | --- |
| `permissions.defaultMode: "auto"` | An interactive session starts in auto mode. Another value here keeps it out. For `claude -p`, pass `--permission-mode auto` |
| `autoMode.environment` | Plain sentences on what is yours, such as a second remote or a scheduler. Without them, a push elsewhere or a job submission may be blocked |
| `"$defaults"` | Keeps the built-in rules. A list without it replaces them |

- Start small: the first line is enough until something that you allow is blocked. `/permissions` lists
  what was blocked, and `claude auto-mode config` prints the rules in force.
- Do not add a broad rule such as `Bash(*)` or `Bash(python3 *)`. Auto mode drops it, and it
  would remove the check in every other mode.
- Allowing the scheduler here does not replace `agent_may_submit` in `.local/environment.json`.
  The agent submits only when both allow it.
- `/goal` runs on the hook system. It is not available while `disableAllHooks` is true, or when an
  organization allows only managed hooks.
- An organization can turn auto mode off. The run then stops at each permission prompt.

The project's own guards stay on in auto mode, in every worktree: frozen values, locked
registrations, committed checks, the code folders, and the denied git commands.

## Start a run

```bash
python3 tools/tickets.py goal "Compare the two methods on the benchmark set." \
    --rows 3,4,5 --turns 40 --hours 8
```

It adds the rows that these wait for, opens the run, and prints one line that starts with `/goal`.
Paste that line into a session that was opened in the project folder. For a session without a
terminal:

```bash
CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0 \
claude -p "$(python3 tools/tickets.py goal)" --permission-mode auto \
    --output-format stream-json --verbose > .scratchpad/run.jsonl
```

Keep the variable in the first line. Without it, `claude -p` stops the background subagents, and
the commands that they left in the background, 10 minutes after the last turn of the main
conversation, and their partial results are lost. The agents of the tickets are such subagents, and
one ticket often takes longer. The value is in milliseconds, and 0 means no limit. When the limit
was hit, a line on stderr opens with "Background tasks still running". A background command of the
main conversation itself, such as `tickets.py watch`, is not cut off by it.

The command `tickets.py goal` refuses while the plan is not approved.

## In VS Code

The extension and the terminal share your personal settings, the hooks and the history of
conversations. As of December 2026, these points differ:

| Point | What to do |
| --- | --- |
| The documentation of `/goal` names `claude -p`, the desktop app and Remote Control, and not the panel of the extension | Start the run in VS Code's integrated terminal: `claude`, then paste the line. The extension does not bring the `claude` command, so install the command-line version |
| The setting `claudeCode.initialPermissionMode` comes before your personal settings and does not accept `auto` | Leave it unset |
| You want to continue the conversation in the other place | End it in the first place, because one conversation that is open in two places can mix up its messages. `claude --resume` in the project folder lists the conversations of both |
| The computer sleeps, or VS Code is closed | The documentation does not say that a run goes on. Keep the computer awake, and use `claude --continue` afterwards |

## While it runs

| You want to | Do this |
| --- | --- |
| See where it stands | `python3 tools/tickets.py next` in another terminal. It changes nothing |
| Answer a question | Type the answer. The agent that asked goes on with it; the others were never held up |
| Stop | `/goal clear`. The worktrees and the tickets stay as they are |
| Give more budget | `tickets.py goal "<goal>" --turns ... --hours ...` again, and paste the new line |

The goal ends by itself with one of three verdicts. After `RUN DONE` the full
`python3 tools/verify.py` has passed on the merged state, and there is a report in
`docs/reports/`. After `RUN WAITS` there are questions, merges or records for you. It also lists
the `confirmed` records that you have not accepted yet. These hold up no row. After
`RUN SPENT` the budget is used.

**After `RUN WAITS`, your answer alone can carry the run on. The goal line is the safeguard.**
The goal has ended, and an answer does not set it again. The run still goes on while an agent or
a `watch` works in the background, because the end of that work starts the next turn. When a
turn ends with `RUN CONTINUES` and nothing works in the background, only a goal starts another
turn. So answer first. For a run that you leave alone, also paste the line that
`python3 tools/tickets.py goal` prints. You can paste it later too, when a run stands still: the
tickets and the used budget are kept. This was seen with `claude -p`; the interactive form was
not tried.

**When the subscription reaches its usage limit**, the session cannot take another turn. Once
the limit resets, `claude --continue` in the project folder brings back the conversation, and the
goal when it was still set. Claude Code counts its turns from zero then; `tickets.py` does not.
The agents keep their conversations with the session. In a new session, `tickets.py next` shows the tickets, and
each goes to a new agent with its record and handoff note.

## The full check at the end

Each ticket passed the verify command in its own worktree. Before `RUN DONE`, the lead also runs
`python3 tools/tickets.py verify` in your checkout, once every row is settled and merged. It runs
the full `python3 tools/verify.py`, keeps its output in `.local/verified.txt`, and records the
answer for that commit.

| What you see | What it means |
| --- | --- |
| `RUN CONTINUES`, and the full verify has not run on the present commit | The run is at its last step, or a commit came after the pass |
| `RUN CONTINUES`, and this checkout holds changes that are not committed | Yours count too. Commit or remove them |
| `RUN CONTINUES`, and the full verify has not passed | The line names the checks that failed. The lead reopens the ticket that caused it, or tells you |
| `RUN SPENT`, with one of these reasons | The rows are finished, and the project is not shown to work. Run the command yourself, then `python3 tools/tickets.py check` |

One run of the verify command may take two hours, and longer counts as a failure. A project
whose suite needs more changes `VERIFY_TIMEOUT` in `tools/tickets.py`.

## What this does not do

- A run stays on one machine. `tickets.py` does not see a worktree on another one.
- `--hours` is read at each turn and each start. It does not interrupt an agent at work; the
  budget of that row does.
- No check can tell that the lead passed on your words exactly. The answer and its date stand under
  **Open decisions** in the pull request.
- Worktrees stay under `.claude/worktrees/` until you remove them with `git worktree remove`, because
  a follow-up needs them.

# A guard that cannot run blocks the call

The three guards of a generated project that protect a result now block the tool call when
they cannot run. The owner asked for this on 2026-12-30, after the fix of the hooks under
Python 3.9 (`diagnostics/python39/`). One thing remains for a person:
no live Claude Code session has shown the block, and the last section gives a check of about
two minutes.

## What was wrong

Claude Code reads the exit code of a hook. Exit code 0 lets the call go ahead, and exit code 2
blocks it. Any other end counts as an error that does not block: another exit code, a command
that cannot start, or a timeout. The documentation states that a hook which enforces a policy
and has a wrong path or a script that crashes lets every call through
(<https://code.claude.com/docs/en/hooks>, section "Block the action when a hook fails", read
on 2026-12-30).

`guard_frozen.py`, `guard_checks.py` and `guard_step_record.py` already turned an error inside
their own `main()` into exit code 2. They could not do that for an error before `main()` ran,
such as a module that cannot be imported. That is the failure which Python 3.9 caused.

## What changed

`.claude/settings.json` gives those three guards `"onFailure": "block"`. With this setting,
Claude Code treats a hook that fails as it treats exit code 2 on the same event, so a
`PreToolUse` guard that fails blocks the tool call. The setting needs Claude Code 2.1.295 or
later. The desktop app on the machine of this work holds Claude Code 2.1.358.

The other hooks keep their behavior, for these reasons.

| Hook | Why it does not block when it fails |
| --- | --- |
| `guard_phase.py` | Its own documentation says that it keeps the order of the work, protects no result, and therefore allows what it cannot judge. This change leaves that choice as it is. |
| `record_approval.py` | When it fails, no approval is recorded, so the plan stays unapproved. That is the safe side. |
| The four hooks at `Stop` | Claude Code ignores the setting on `Stop`, because the agent cannot repair a hook that will not run. |
| The hooks at `SessionStart`, `UserPromptSubmit` and `PostToolUse` | They add context and block nothing. At `UserPromptSubmit`, a hook that fails would block every message of the user under the setting. |

`tools/outer_folder.py` copies every field of a hook except the command, so the setting
reaches the settings of a folder around the project without a change to the tool.

## How it was tested

`failure_classes.py` breaks a copy of `guard_frozen.py` in six ways and starts it as Claude Code
does. The first column of results is observed. The last two columns apply the documented rule
and are not observed in a session.

| How the guard fails | Claude Code receives | `onFailure` not set | `onFailure` block |
| --- | --- | --- | --- |
| The guard is healthy | exit code 0 | goes ahead | goes ahead |
| A module that the guard imports cannot be imported | exit code 1 | goes ahead | blocked |
| The guard file has a syntax error | exit code 1 | goes ahead | blocked |
| The guard raises an error while it judges | exit code 2 | blocked | blocked |
| The guard file is missing | exit code 2 | blocked | blocked |
| `python3` is not on the machine | the command cannot start | goes ahead | blocked |
| The guard runs longer than its timeout | the timeout is reached | goes ahead | blocked |

Four of the six failures let the call go ahead before the change. A missing guard file was
blocked already, because `python3` itself ends with exit code 2 when it cannot open a file.

```bash
python3 diagnostics/guards-block-on-failure/failure_classes.py
```

The script starts the guard under its own interpreter.

Five tests are new in a generated project. They apply the same documented rule to the hooks
that the settings wire.

- One test states that exactly the three guards carry the setting.
- Three tests break a shared module or one guard, and assert that a harmless `Write` is
  blocked. Before the break the same `Write` goes ahead.
- One test installs the hooks in the folder around the project, breaks a shared module, and
  asserts the same there.

The runs were local, on 2026-12-30, in projects generated from a clean clone.

| Run | Result |
| --- | --- |
| The five new tests, with the new settings | All passed. |
| The same tests, with the settings from before the change | All five failed. |
| The whole suite of one generated project | 795 tests ran and none failed. |
| The three generated projects of `tests/test_generate.py`, first run | All three failed. A sentence that this change had added to the rule file broke an existing test, which reads the first table row that names each guard. The sentence now has a row of its own after those rows. |
| The same three projects, after that correction | All three passed, in 5 minutes 47 seconds. |
| The same three projects and the test of the guides, after the merge of `dev` with the Python 3.9 fix | All four passed, in 5 minutes 6 seconds. One of the projects starts its hooks under Python 3.9.6. |

The settings file was also checked against the published schema of Claude Code settings
(<https://json.schemastore.org/claude-code-settings.json>) with `check-jsonschema`. The file
passed, and a copy with the value `"stop"` in place of `"block"` was refused.

## What this does not cover

- **No live session.** The tests and the script apply the rule that the documentation gives.
  Whether Claude Code 2.1.358 follows it was not observed.
- **Claude Code before 2.1.295.** The documentation gives the version in which the setting
  arrived. How an older version reads a settings file with this field was not tested.
- **The gates at `Stop`.** A gate that cannot start does not block, and nothing tells the user.
- **A slow file system.** A guard that needs more than its 15 seconds now blocks the call. Before
  the change the call went ahead without the guard. A project on such a file system can raise
  the `timeout` of the three guards in its settings.
- **Repair.** While a guard is broken, the agent can change no file and run no command, because
  each of those calls meets the guard. A person repairs the guard in a terminal, for example with
  `git checkout -- .claude/hooks` or by installing a `python3` of 3.9 or later.

## The check that a person can run

1. Generate a project, or use one that has this change, and open a Claude Code session in it.
2. In a terminal, add one line with the text `import a_module_that_does_not_exist` at the end of
   `.claude/hooks/_common.py`.
3. Ask the session to run `ls`. The call should be refused, and the documentation says that the
   error holds the words `blocking because onFailure is "block"`.
4. Remove the line again, for example with `git checkout -- .claude/hooks/_common.py`, and ask
   for `ls` once more. The call should run.

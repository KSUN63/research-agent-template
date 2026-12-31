# A guard that cannot run blocks the call

The three guards of a generated project that protect a result now block the tool call when
they cannot run. The owner asked for this on 2026-12-30, after the fix of the hooks under
Python 3.9 (`diagnostics/python39/`). Live sessions of Claude Code 2.1.358 showed the block
on 2026-12-30, and the section "What a live session showed" gives the runs and what they
left open.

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
does. The first column of results is observed. The last two columns apply the documented rule.
The live runs below observed the row of the module that cannot be imported, in both columns.
No session observed the other rows of those two columns.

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

## What a live session showed

Claude Code 2.1.358, the program that the desktop app holds, ran six short sessions on
2026-12-30 in a project generated from a clean clone of `dev`. Each session was
non-interactive (`-p`), loaded the settings of the project only, allowed the single command
`ls`, and used the model Claude Haiku 5.5. The prompt asked the session to run `ls` with the
Bash tool and to report any hook message. The break was one line
`import a_module_that_does_not_exist` at the end of `.claude/hooks/_common.py`. All 14 hooks
of the project import that module, so no hook can load while the line is there.

| Run | What was done | What was observed | Does it agree with the documentation? |
| --- | --- | --- | --- |
| 1 | The project was healthy. | The three guards ended with exit code 0, and `ls` listed the folder. | Yes. |
| 2 | The break was added, and the settings were as generated. | The three guards ended with exit code 1, and `ls` did not run. The tool call returned the error that is quoted below. | Yes. The error holds the words `blocking because onFailure is "block"`. |
| 3 | The break stayed, and the three lines `"onFailure": "block"` were removed. | The three guards ended with exit code 1, and `ls` listed the folder. The model received the listing and no word about the guards. The event stream gives each of the three the outcome `error`. | Yes. The documentation also names a notice in the terminal transcript, which a non-interactive run does not have. |
| 4 | The break was removed, and the settings were restored. | The three guards ended with exit code 0, and `ls` listed the folder. | Yes. |
| 5 | The break was added, the settings were as generated, and the four hooks at `Stop` also got `"onFailure": "block"`. | The four hooks at `Stop` ended with exit code 1, and the turn ended as a completed turn. The model was not sent back to work. The event stream holds the notice `stop hook problem · ctrl+o to see`. | Yes. The setting did not block at `Stop`. |

The sixth session repeated run 1 to try the script `live_run.py`. The tool call of run 2
returned this text, in which `<project>` stands for the folder of the project:

```text
PreToolUse:Bash hook error: [python3 ${CLAUDE_PROJECT_DIR}/.claude/hooks/guard_step_record.py]: failed; blocking because onFailure is "block"
Traceback (most recent call last):
  File "<project>/.claude/hooks/guard_step_record.py", line 36, in <module>
    from _common import (
  File "<project>/.claude/hooks/_common.py", line 635, in <module>
    import a_module_that_does_not_exist
ModuleNotFoundError: No module named 'a_module_that_does_not_exist'
```

The same runs showed four more things.

- The error names one guard, `guard_step_record.py`, although all three failed. It is the
  last of the three in the settings, and runs 2 and 5 both named it. The documentation does
  not say which hook the error names.
- In runs 2 and 3 the four hooks at `Stop` failed without the setting. The turn ended in the
  same way as in run 5, with the same notice.
- The hooks at `SessionStart` and `UserPromptSubmit` carry no setting. In runs 2, 3 and 5 both
  ended with exit code 1, the session started, and the prompt reached the model.
- In run 5 the model tried a second shell command to look at the broken hook, and that call
  was blocked with the same error. The `Read` tool worked in runs 2 and 5, because the guards
  do not watch it. This agrees with the paragraph on repair below.

The program needed a sign-in of its own, which the owner gave with `auth login` in a
terminal. A program that a desktop session starts cannot use the sign-in of the desktop app,
and Claude Code 2.1.358 says so in its message `Not logged in`. Three earlier starts ended
there and made no tool call.

`live_run.py` repeats one run and prints the exit code of each hook, the result of the tool
call and the end of the turn. The project folder is a generated project that can be thrown
away.

```bash
python3 diagnostics/guards-block-on-failure/live_run.py run <claude program> <project folder> <output file>
```

The live runs did not observe the following.

- **What a person sees.** No run was interactive, and none was a session of the desktop app.
  The notices come from the event stream of a non-interactive run.
- **The other ways to fail.** Only a module that cannot be imported was tried. A guard with a
  syntax error, a `python3` that is missing and a guard that reaches its timeout were not.
- **The other tools.** Only the Bash tool was called. `Write`, `Edit` and `NotebookEdit` were
  not.
- **The folder around the project.** No run loaded the settings that `tools/outer_folder.py`
  installs there.
- **The settings of the user.** Each run loaded the settings of the project only.

## What this does not cover

- **Most failures in a live session.** A live session showed the block for one failure, a
  module that cannot be imported, under Claude Code 2.1.358. For the other failures the tests
  and the script apply the rule that the documentation gives.
- **Claude Code before 2.1.295.** The documentation gives the version in which the setting
  arrived. How an older version reads a settings file with this field was not tested.
- **The gates at `Stop`.** A gate that cannot start does not block, and the model is not told.
  A non-interactive run emits the notice `stop hook problem`. Whether a person sees it in an
  interactive session was not observed.
- **A slow file system.** A guard that needs more than its 15 seconds now blocks the call. Before
  the change the call went ahead without the guard. A project on such a file system can raise
  the `timeout` of the three guards in its settings.
- **Repair.** While a guard is broken, the agent can change no file and run no command, because
  each of those calls meets the guard. A person repairs the guard in a terminal, for example with
  `git checkout -- .claude/hooks` or by installing a `python3` of 3.9 or later.

## The check that a person can run

This check is still worth two minutes, because it shows what an interactive session displays.

1. Generate a project, or use one that has this change, and open a Claude Code session in it.
2. In a terminal, add one line with the text `import a_module_that_does_not_exist` at the end of
   `.claude/hooks/_common.py`.
3. Ask the session to run `ls`. The call should be refused, and the error should hold the
   words `blocking because onFailure is "block"`, as it did in the non-interactive runs.
4. Remove the line again, for example with `git checkout -- .claude/hooks/_common.py`, and ask
   for `ls` once more. The call should run.

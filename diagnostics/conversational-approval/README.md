# The user approves the plan in the conversation

A user wanted to approve the plan in the conversation. Until now the agent asked, and the user then
had to run a command, because the agent must not write its own approval.

The answer to a question prompt comes from the user. `template/.claude/hooks/record_approval.py`
reads it from the event that Claude Code sends after the prompt, and runs the approval command
itself. The agent asks the question and writes nothing.

## Choices

| Choice | Reason |
| --- | --- |
| Only the question prompt counts, and a typed message does not | The documentation of Claude Code says that the event for a typed message also fires for the messages of subagents and other sessions (read on 2026-12-15) |
| The question has fixed words and names the project's folder | An outer folder can hold several projects, and the hooks of all of them receive each answer |
| A question that offers the approval in another way is refused before it is shown | The user would answer it, and nothing would be recorded |
| An answer with a note, or from a prompt that timed out, is not recorded | The user may have set a condition, or may not have decided |
| In a worktree session, the plan of that worktree is approved | Claude Code may point the hooks at the main checkout, whose plan may be older |
| The plan, the budget and the runs must be the same before and after the question, and the answer must belong to that prompt | A subagent or a second session may change them while the question is open |

## What was tried

`try_approval.py <generated project>` puts two copies of a project into one outer folder and sends
the events of a question prompt to the hooks of the outer folder (2026-12-15).

| The agent asks | The user chooses | Plan of the first project | Plan of the second |
| --- | --- | --- | --- |
| "Is the plan good?" | not shown, because the question is refused | draft | draft |
| The exact question about the first project | Not yet | draft | draft |
| The exact question about the first project | Approve the plan | approved | draft |

The shape of the answer in the events was compared with the question prompts that earlier sessions
of this repository recorded.

## An independent review

An agent that did not write the hook tried to have a plan approved without the user's choice
(2026-12-15). It found five defects and two small ones in the first version. The answer could
approve the plan of another worktree, or count in spite of a note. A question with a wrong folder
name lost the answer without a message. The answer was not tied to one prompt, and an answer that
the agent filled in under another question was not refused. Each of them now has a test in
`template/tests/test_hooks.py`.

The same agent repeated its attempts on the second version. No approval got through without a
deliberately dishonest agent. It found that a worktree session was always refused, and that
questions with words such as "planar" were refused as well. It also found that `uv run` could
start the hook. These are fixed and have tests too. The third version was not reviewed again.

## Limits

- Not run: a real question prompt with the hook.
- The approval is recorded under `user.name` of git. Nobody checks that this is the person who
  answered.
- Two projects in one outer folder whose own folders have the same name, such as `a/study` and
  `b/study`, are approved with the command.
- A session that was opened inside one project and asks about its neighbor loses the answer.
- A step record that needs its own approval, and the acceptance of a result, still use a command.
- The guard denies a command that runs the hook. An agent that edits the hooks themselves is not
  stopped, which was so for the other guards before.

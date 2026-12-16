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
| A question that offers the approval in other words is refused before it is shown | The user would answer it, and nothing would be recorded |
| The plan must be the same before and after the question | A subagent may edit the plan while the question is open |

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

## Limits

- Not run: a real question prompt with the hook.
- The approval is recorded under `user.name` of git. Nobody checks that this is the person who
  answered.
- Two projects in one outer folder whose own folders have the same name, such as `a/study` and
  `b/study`, would share the question.
- A step record that needs its own approval, and the acceptance of a result, still use a command.
- The guard denies a command that runs the hook. An agent that edits the hooks themselves is not
  stopped, which was so for the other guards before.

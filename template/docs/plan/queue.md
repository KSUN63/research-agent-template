# Task queue

Work that an agent found or thought of and that the current step does not need
(`.claude/rules/change-scope.md` 3.7). Writing an item here takes it out of the current
step: it is not done, and it is not proposed to the user in the conversation.

`python3 tools/task_queue.py add "<task>" --found-in "<step, review or session>"` adds an
item. An item that blocks current work is added with `--blocks "<the step or capability>"`;
it is marked `raised`, and the agent tells the user in the same turn. An item blocks when
the current step cannot reach its done-condition without it, or when something that worked
before is now broken. Being useful, cleaner or faster does not make an item blocking.

The user reads the open items in a planning session and decides each one: promote it to a
plan row (`promoted: row <n>`), or drop it (`dropped: <reason>`). Only the user promotes or
drops an item. `python3 tools/task_queue.py check` checks the table in pre-commit and in CI.

| Id | Task | Found in | Blocks | Status |
| --- | --- | --- | --- | --- |

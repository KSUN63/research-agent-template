# Working from the folder that holds the project

A user keeps one outer folder for a task. It holds private context, and the project is a folder
inside it. The user wants to open the session in the outer folder and run the project's skills
from there, and the private files must stay out of the project. This folder records what was
tried before the template is changed.

## The guards do not protect the project from there, and they can

`guards.py` sends the guards of a generated project the events of a session that was opened in
the outer folder (2026-12-15).

| Case | Should be | As it is | Pointed at the project |
| --- | --- | --- | --- |
| Edit code before the plan is approved | denied | allowed | denied |
| The same, with the full path | denied | allowed | denied |
| Change a frozen value | denied | allowed | denied |
| Approve the plan by editing it | denied | allowed | denied |
| Run the approval command | denied | denied | denied |
| Edit a private file beside the project | allowed | allowed | allowed |
| Edit code of another project beside it | allowed | allowed | allowed |

Claude Code sets `CLAUDE_PROJECT_DIR` to the folder where the session was opened. The guards look
for the plan there, find none and allow the edit. A settings file in the outer folder can start
each guard with that variable set to the project, and the guards themselves need no change.

## Not known yet

`probe.sh` opens a real session in an outer folder and records which skills, instructions and
hooks of the project it loads. It was not completed, because the Claude Code program asked for a
sign-in when it was started from a script. The design above does not depend on the answer,
because a settings file in the folder where the session is opened is the normal case.

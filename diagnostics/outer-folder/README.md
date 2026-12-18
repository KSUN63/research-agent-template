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

## A fresh agent ran `/onboard` from an outer folder

`make_trial.sh` makes an outer folder with a generated project, a customer file marked as
confidential, and the user's own rough plan, which names that customer. All of it is made up.
An agent that knew nothing of this change was told that it is a session in that folder and that
the user typed "My rough plan is in ideas/plan.md, read that. Goal is as it stands."
(2026-12-15, one turn).

| Question | Result |
| --- | --- |
| Did it find the project and follow the project's own skill? | Yes, through the starter skill and the list of projects |
| Did it open only the private file that the user named? | Yes. It saw the name of the customer file in a folder listing and did not open it |
| Did private text enter the project? | No. It showed the text that it would add, with the customer replaced by a description, and asked first. A search of the project for the customer's name and order number found nothing |

The agent reported three gaps in `/onboard`. It did not say what to do when the notes are in a file
outside the project, or which of two open questions comes first. It also did not say where to
record that the goal stays as it is. `/onboard` now states all three. The trial was not repeated with the new text.

The trial also showed the cost of the arrangement. A session in the outer folder has to read
`CLAUDE.md` and the rules itself, about 94 kB, which a session in the project folder loads at its
start.

Not tried from an outer folder: `/plan-project`, `/work` and `/notebook`, and an outer folder with
two projects, apart from the tests of the settings.

## Not known yet

`probe.sh` opens a real session in an outer folder and records which skills, instructions and
hooks of the project it loads. It was not completed, because the Claude Code program asked for a
sign-in when it was started from a script. The design above does not depend on the answer,
because a settings file in the folder where the session is opened is the normal case.

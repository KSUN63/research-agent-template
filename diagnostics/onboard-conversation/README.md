# Onboarding as a conversation that starts from the user's plan

On 2026-12-15 a user who onboarded a real project reported four things. The session printed
long texts to fill in. It did not ask what the user already had in mind. It started subagents
only when told to, and it showed no progress while they ran. After the first version of this
change, the user added that the agent should turn their notes into a concrete plan, ask for
their opinion and ask for the budget before any investigation starts. This folder records the
change and its trials. It is not copied into generated projects.

## What changed in `/onboard`

| Before | After |
| --- | --- |
| A text to fill in | One question at a time. Choices go through the question prompt, and open questions are plain text |
| The goal was discussed, then the literature was searched | The order is goal, the user's notes, the plan written back and confirmed, budget, investigation, and the changes that the findings force |
| Parts that can run side by side were merged into one plan | They stay separate lines of work, with a stated meeting point |
| Subagents started when the user asked | Subagents start after the user confirms the plan, at most six, and each serves a named step |
| No progress was shown | A short list shows what is finished and what is running, with a time range that is labeled as an estimate |
| The computing budget was asked last | It is asked before the investigation, and the proposed parts carry a rough cost against it |

## Trials

A fresh agent followed the skill on a generated project, and the session that made this change
answered as the user. The project was made up: a small index that should search a folder of log
files faster than `grep` without missing a match. The user's material was a 16-line prototype
and five lines of notes, kept in a folder that the user called private.

| Trial | Version | Result |
| --- | --- | --- |
| 1 | `2342f41` | The agent found the two lines of work and asked whether to keep them separate. It started one explorer for each line without being asked. It found the planted defects: whole words only, a capital letter that finds nothing, file names in place of lines, and a timing taken with the files in memory. It started the agents before it wrote a plan back, and the questions that decide the goal came only at the end |
| 2 | `9419a3a` | The first reply wrote the plan back, marked what the user had said and what was added, and marked the computing run. Two questions followed, then the whole plan for confirmation, then the budget in one prompt. Nothing was read before the plan was confirmed. The four proposed parts add up to an estimate of 1.5 to 2.5 hours against a budget of 3 hours |

An earlier trial used a made-up chemistry project. Claude's safeguards stopped that agent
after it had asked the first question, so it gave no result, and the trials above use a
software project.

## Gaps

Trial 1 reported 14 gaps, and `9419a3a` addresses 13 of them. The skill still does not define
when the user's answer counts as different from the recorded goal. Trial 2 reported 12 gaps.
Ten are fixed in the commit that adds this file:

1. A first message that already answers the opening questions had no route.
2. "Write no file in this turn" could lose what such a message holds.
3. The result that would show the goal wrong had no place.
4. The data that the result is tested on was not among the topics to ask about.
5. The rules said that only the planning session searches the literature.
6. The budget amount did not fit a question prompt, which needs at least two options.
7. Decisions made after the plan was confirmed had no place.
8. A step that the reading had finished, or a step that was added, had no word.
9. The end of setup was defined in two ways.
10. The file list described `exploration.md` as if every finding had a path.

Two are left as they are. `CLAUDE.md` asks for every blocking question in one message, but that
rule is for the start of a coding step. The trial also asked whether `/unslop` applies to a plan
that is shown in the conversation.

## Not tested

- The question prompt itself. The trial agents had no such tool and returned each prompt as
  text.
- The literature scouts. Both trials listed the scouts that they would have started and did not
  start them, so the progress messages about them are written and not observed.
- The explorers in the new order. Trial 2 had too little material to need one.
- The text after the ten fixes, with another fresh agent.
- A project with one line of work, a user who changes the plan that is written back, and a
  budget that includes a cluster or money.
- Section 3 of the skill, the machine, after the new budget question.

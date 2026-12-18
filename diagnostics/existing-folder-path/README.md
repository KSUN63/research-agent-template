# The path comes from the user first, and an existing folder fills it in

A user tried both setup routes. The empty-project route worked well. On the existing-folder
route, the onboarding was smooth, but the roadmap followed the folder's old content, and setup
ended with a document and no map. The user asked for three things. Setup should start on
both routes with the end goal and a conversation in which the user says how they would
approach it, and the agent should draw the path on the map as they talk. The agents should
start only when the user is happy with the map. When the user is unsure, the agent should
settle on a first version, run the first checks, and come back to the map with what they
found. This folder records the change and its trial. It is not copied into generated
projects.

## The cause, before the change

| What happened | Where |
| --- | --- |
| `/onboard` sent an existing folder to `/adopt` before it asked for the user's own plan, the lines of work and the budget | `onboard/SKILL.md`, "For an existing folder, go to part 2 instead" |
| `/adopt` rebuilt the roadmap from the folder and proposed the next parts from it, so the path followed the old work | `adopt/SKILL.md`, sections 2 and 4 |
| The sections of `docs/plan/README.md` for the user's plan, the lines of work and the budget stayed empty, although `/plan-project` draws the path from them | `adopt/SKILL.md` section 5; `plan-project/SKILL.md` section 1 |
| No map existed before `/plan-project` on either route, because `tools/plan_map.py` draws only from `docs/plan/PLAN.md` | `plan_map.py`, module docstring |

## What changed

| Before | After |
| --- | --- |
| An existing folder skipped the conversation about the user's own plan | Both routes start with the same conversation: the goal, the user's notes, the plan written back as lines of work, and the budget. The folder is read after it |
| The first map came from `/plan-project` | `/onboard` draws the path as an outline map while the user talks, and redraws it after each change until the user is happy. It draws it again with what the reading found |
| An unsure answer had no place | The step stays on the path, marked "To revisit". The first reading aims at it, and the agent brings it back with what was found. A point that only a run can settle becomes an early step of the plan |
| `/adopt` proposed the next parts from the old roadmap | `/adopt` fills in each step of the user's plan with what the folder holds (**The confirmed path, filled in** in `adoption.md`), and changes the plan only where the evidence forces it |
| `/plan-project` drew the path | It starts from the map of setup and checks that it still holds |

Files: the `onboard`, `adopt` and `plan-project` skills, `sequencing.md` 5.0,
`memory-and-data.md` 6.10, the `roadmap-critic` agent, the root `README.md`, `SETUP.md` and
`ONBOARDING.md`. No tool changed: `step_record.py` and `plan_map.py` already handle
`Status: outline`.

## Trial, 2026-12-17

The script `make_trial.sh` makes a made-up existing folder that holds a small solubility
package, a roadmap of four items and one result. It adds the template from a clone of this
branch, as route 2 of the README says. `run.sh` then writes what setup records at two moments, using `fill_setup.py`,
and runs the plan tools after each. `output.txt` holds the output.

| Moment | What is written | What the tools showed |
| --- | --- | --- |
| 1. While the user talks (`/onboard` step 3) | The user's plan, one line of work with a step marked "To revisit", the budget, and an outline of rows 1 to 5. Nothing in the folder is read | The map draws 5 rows in 2 parts. The record, report and prose checks pass |
| 2. After `/adopt` (`/onboard` step 9) | `adoption.md` with the path filled in, the confirmed parts, and the outline with row 0 first and plain lines that say what the folder already has | The map draws 6 rows in 3 parts, with the lines "Nothing for this exists yet" and "reusing the descriptors that already exist". The research map builds. Approval refuses the outline |

The page of moment 2 was opened in a browser. The node of the uncertain step reads
"Optional: To revisit: try a graph model…".

To repeat it:

```bash
git clone --branch <this branch> <this repository> /tmp/clone
bash diagnostics/existing-folder-path/make_trial.sh /tmp/clone /tmp/trial
bash diagnostics/existing-folder-path/run.sh /tmp/trial
```

## Not tested

- The skills themselves have not run in a live Claude Code session on this branch. The trial
  writes by script what the skills tell the agent to write, and checks that the tools accept
  it and draw it. Whether an agent follows the new order, recognizes an unsure user, and
  keeps the path to the user's plan is `not-verified`.
- Earlier work has no node of its own on the map. The plain line of a step says what exists.
- `/reevaluate` already says whether the path still holds after a result. Whether it brings
  back a step marked "To revisit" was not tried.

# The runs of each step on the research map

On 2026-12-15 a user reported that the research map does not show the work that is done. They
asked that every scientific step that needs computing appears on the map, at least as a
sub-step, and that the map shows what is happening now. This folder records the change. It is
not copied into generated projects.

## What changed

| Before | After |
| --- | --- |
| The map drew plan steps, attempts and the goal | It also draws each run under the step that it serves, colored by its state |
| An attempt was recorded only once its outcome was known | A run is registered before it starts, with its purpose, its place and its estimated cost |
| Nothing said what was going on | A box above the map lists what is running, in work, planned and waiting for the user, and what the runs have cost so far |

`template/tools/runs.py` keeps the record `memory/runs.jsonl`. Rule 6.12 says what counts as a
run and when each command is used. `/plan-project` registers the runs that are known when the
plan is written, and `/work` registers the others before they start.

## Files

| File | Content |
| --- | --- |
| `run_checks.py` | Builds three invented projects into `out/` and reports what each map holds |
| `git show v0.0.2:diagnostics/runs-on-the-map/output.txt` | The recorded output of the script, in the tag |
| `out/` | The sample projects of the last run, not tracked by git |

```bash
python3 diagnostics/runs-on-the-map/run_checks.py
```

## What was tested, and what it found

| Test | Result |
| --- | --- |
| A project of 3 steps with a run in each of five states, one of 12 steps and 30 runs, and one without runs | All three build, and the page script parses. The project without runs shows no box and no run |
| The first page in the browser | The list of planned runs filled the screen for 30 runs, the color legend pushed the box down, the names of the runs were cut to about 20 characters, and times were shown in a machine format. All four are fixed |
| The page after the fixes, 1280 pixels wide, light and dark | The two lines of work of the larger project stay apart, and a click on a run in the box selects it on the map and opens its purpose, cost and times |
| Template tests | A run from registration to its end, a corrected end, six refused events, an edited line, a repeated id, a run whose step the plan does not hold, an unreadable record, and a purpose that holds HTML |

## Not tested

- Whether an agent registers every run without being told. Rule 6.12 and the skills ask for it,
  and nothing enforces it.
- The published Artifact, and a comment on a run.
- A phone, and a map of more than 43 nodes.
- A real run on a cluster.

## Known limits

- The page shows the state at the last build. It does not update on its own.
- The map does not compare the cost with the budget of the project.
- The plan page (`plan.html`) and the report of a run do not list the runs.

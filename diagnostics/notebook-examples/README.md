# diagnostics/notebook-examples

Prototype of the research notebook of the v0.0.2 plan (steps C1 to C3), tried on the eight
closed step records of the trial of 2026-12-01 (`diagnostics/v002-trial/`).

| File | Content |
| --- | --- |
| `format.md` | The format of one notebook entry, second version: a summary and eight sections, with the generated blocks marked |
| `notebook.py` | `skeleton`, `refresh`, `check` and `index`. It reads only committed files of the project, imports the project's own `tools/step_record.py`, and writes nothing into the project |
| `render.py`, `page.html` | Render the entries as one HTML page, the view that a `/notebook` skill would publish as a private Artifact |
| `entries/new-project/` | Four entries of the feature-scaling trial, with their index |
| `entries/existing-folder/` | Four entries of the Arrhenius trial, with their index |

## How the entries were written

Two subagents, each started with only a brief and none of the trial's conversation, wrote the
entries from the project files. They ran `skeleton`, filled the places marked `AGENT`, and ran
`check` until it reported 0 problems. They wrote nothing inside the trial projects. Their
reports on the format led to the second version. That version reads the header from the
commit that closed the record, quotes the expectation instead of the whole registration and
adds a summary section. It also generates the assumption table from the record, ignores
citations inside code spans and skips renamed files.

## What `check` covers, and what it does not

| Checked | Not checked |
| --- | --- |
| Each generated block equals what the committed record and git give today | Whether the agent's text is true; a reviewer opens the cited logs |
| Each `[run <row_id>]` exists in a ledger under `runs/` | Citations of log paths or commands; most steps of the trial have no ledger rows |
| No place for the agent's text is left empty | The labels "Deviation:" and "Exploratory:", and the length |

## Open points on the format

- An entry is 2,500 to 3,500 words, above the target of 1,000 to 2,000 words of the agent's
  text for steps with many runs. The summary and the analysis stay short.
- The header gives the closing commit as the code version, but the results usually come from
  earlier commits of the step. A field for "results produced at" is missing.
- "Data named in the record" lists a file that a step names without reading it.
- There is no rule for a number whose only source is the step record or a reviewer's report,
  for withheld results, or for amendments that record the user's decisions.
- The re-evaluation "closer, further or no change" does not fit a step that decides the end
  goal; the format should ask for the answer itself.
- The header and the index show the step's verdict only. The new project's step 4 reads
  "confirmed" while its end goal is false, so a generated "end-goal verdict" row is needed.
- The header has no field for whether the expectation was blind, and no generated check that
  the registration was committed before the first run (git and `run.json` times can give it).
- Numbers in result files such as `comparison.json` cannot be cited in a checked form.
- The format does not say whether an earlier entry may be edited when a later step answers
  its open questions; entries 02 and 03 of the new project were edited this way.

## Commands

```bash
python3 notebook.py skeleton <trials folder>/existing-folder 4 entries/existing-folder
python3 notebook.py refresh <trials folder>/existing-folder entries/existing-folder
python3 notebook.py check <trials folder>/existing-folder entries/existing-folder
uvx --with markdown python render.py out/notebook.html new-project=entries/new-project existing-folder=entries/existing-folder
```

The trial projects are on the machine that ran the trial and have no remote, so `skeleton`,
`refresh` and `check` can be repeated only there. The entries and the page do not depend on
them.

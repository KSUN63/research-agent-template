# Prompts that bring a project up to the shared-report rules

There are three prompts. Choose one by the state of the project, and paste it into a Claude
Code session that is open in that project.

| The project | Prompt |
| --- | --- |
| Was generated from `research-agent-template` with Copier, and has `.copier-answers.yml` | A |
| Was not generated from the template | B |
| Already has the rules, and a session that started before they were added is still running | C |

---

## Prompt A: a project generated from the template

```text
Update this project from its Copier template so that it gets the shared-report rules.

1. Run `git status`. If the tree has uncommitted changes, stop and tell me which files they
   are. Do not stash, commit or discard them.
2. Create a branch named `chore/template-update-report-rules` from the current branch.
3. Run `copier update --defaults --vcs-ref feat/step-records` and keep my earlier answers.
   If Copier reports a conflict, show me each conflict and do not resolve it yourself.
4. Check that these three things now exist:
   - `docs/templates/report.md`, with the end goal line and the headings Summary,
     Assumptions, Findings and Next steps, in that order;
   - section 7, "Shared reports", in `.claude/rules/writing-style.md`;
   - the section "Changes to the end goal" in `docs/plan/README.md`, directly below the end
     goal. Copier does not change a file that the project has already edited, so add this
     section by hand if it is missing. Copy the wording from the template.
5. Tell me what Copier changed in addition to these three files, because the same update
   also brings the skill and hook fixes from the template.
6. Do not rewrite any report that already exists. The rules apply from the next report on.
7. Commit only the files from this update, by explicit path, and do not push.
```

---

## Prompt B: a project that was not generated from the template

```text
From now on, every shared report in this project follows the rules below. A shared report
is any document that you write for people to read or to pass on: a Claude Artifact, a
result write-up or a status report. A step record, a project summary or a reply in the
conversation is not a shared report.

Before you change any file, ask me which files to change. Give me concrete options based
on what this project already has, for example its `CLAUDE.md` or a rule file in
`.claude/rules/`. Then do the following on a new branch:

1. Find the statement of the end goal of the project. It is usually in `CLAUDE.md` or
   `README.md`. If there is none, or if two places state it differently, stop and ask me
   for the wording. Do not write a goal yourself.

2. Create `docs/templates/report.md`, or the same file in the folder where this project
   keeps its documents, with exactly this content:

   ---- start of report.md ----
   # Title: the main finding as a short label

   Date, author, and the step or plan row that this report covers.

   **End goal:** <!-- Copy the end goal from CLAUDE.md, word for word, as it stands today. -->

   <!--
   Copy this file for every shared report: a Claude Artifact, a result write-up, or a status
   report. Keep the four headings and their order. Write in plain English. Delete these
   comments before you share the report.
   -->

   ## Summary

   <!--
   Two to four sentences that a reader can use without reading further:
   - the question that the work answered;
   - the answer, with the main number and its comparison;
   - what the answer means for the end goal: closer, further, or no change;
   - the decision or approval that you ask of the reader, if there is one.
   -->

   ## Assumptions

   <!--
   One bullet per assumption that the findings depend on. For each assumption, state:
   - the assumption itself;
   - where it comes from: a fixed setting, a plan or step document, a source, or your own
     judgement;
   - what changes in the findings if it is false.
   Mark every estimate as an estimate.
   -->

   ## Findings

   <!--
   One bullet or short paragraph per finding. For each finding, state:
   - the number, its unit, and what it is compared with;
   - the source: a run ID, a query, a document, or a file path;
   - how certain it is, and what was not tested.
   Report a negative or unexpected result in the same way as a positive one.
   Start a finding with "Exploratory:" when its analysis is not in the approved plan. An
   exploratory finding can lead to a proposed step. It does not count as a test of an
   expectation.
   -->

   ## Next steps

   <!--
   Start with the re-evaluation against the end goal, in two to four sentences:
   - whether the end goal still holds as it is written, and whether the findings suggest a
     change to it;
   - whether the plan still leads to the end goal, or which part of the plan should change;
   - whether an assumption above was shown to be false.
   Write a proposed change to the plan as a proposal. Only the user changes the end goal or
   the plan.

   Then one bullet per step. For each step, state:
   - the action;
   - who does it;
   - the date, or the event that starts it;
   - the decision or the result that it depends on.
   -->
   ---- end of report.md ----

3. Add a section named "Shared reports" to the writing rules of this project, in the file
   that I choose. The section states these rules in plain English:
   - Write a shared report in plain English.
   - Start every shared report with the end goal, copied word for word as it stands on the
     date of the report.
   - Use the structure of the report template: Summary, Assumptions, Findings and Next
     steps, in that order. Next steps starts with the re-evaluation of the end goal, the
     plan and the assumptions.
   - A finding is exploratory when its analysis is not in the approved plan. Start it with
     "Exploratory:". It can lead to a proposed step, and it does not count as a test of an
     expectation.
   - A reader who reads only the Summary knows the answer and what is asked of them. A
     section with no content keeps its heading and says "None.".
   - The structure does not apply to a step record, a project summary or a reply in the
     conversation.
   Point to this section from `CLAUDE.md`, in one line, if the section is in another file.

4. Add a section named "Changes to the end goal" directly below the end goal, in the file
   that holds the plan or in `CLAUDE.md` if the project has no plan file. The section says:
   only the user changes the end goal; one commit changes every copy of the goal and adds
   one row to the table; a report that was written before a change states the old goal,
   and the next report says in its re-evaluation that the goal changed. Below that text,
   state the current wording and today's date as the starting point. Then add an empty
   table with these columns: Date, Previous wording, New wording, Reason (with the finding
   or document that caused it), Approved by.

5. Do not rewrite any report that already exists. The rules apply from the next report on.

6. Show me the diff. Commit only these files, by explicit path, and do not push.
```

---

## Prompt C: a running session in a project that already has the rules

```text
This project now has rules for shared reports. Read section 7, "Shared reports", in
`.claude/rules/writing-style.md`, the template `docs/templates/report.md`, and the section
"Changes to the end goal" in `docs/plan/README.md`. Follow them from your next shared
report on: a Claude Artifact, a result write-up or a status report. Do not rewrite reports
that you already wrote. Then tell me in two sentences whether the work that you are doing
now leads to a report, and which of its findings would carry the label "Exploratory:".
```

---

## What these prompts do not cover

- No check enforces that every copy of the end goal says the same thing, or that a change
  to the goal adds a row to the log. Both depend on the author and the reviewer.
- Whether an agent follows the rules in a live session has not been tested.
- Prompt A uses the branch `feat/step-records`. After that branch is merged into `main` and
  tagged as a release, use `--vcs-ref` with the tag instead.

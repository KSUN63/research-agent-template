# Reports

The report that a run of the plan hands to the user, one file per run, named
`<date>-run.md`. `.claude/rules/sequencing.md` 5.11 states the rule, and `tools/report.py`
writes the file.

A report here is **generated, never written by hand**. Every sentence of it comes from a
step record, a plan row or the task queue, so it cannot disagree with them. Editing a file
in this folder makes it disagree with the records it was derived from: write the correction
into the record, and generate the report again.

```bash
python3 tools/report.py check   # would the report state anything untrue?
python3 tools/report.py write
```

`docs/templates/report.md` stays the format for a short status report that a person writes
to other people. Such a report links to the runs here rather than repeating them.

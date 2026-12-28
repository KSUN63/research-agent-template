# diagnostics/report-template

The shared report rule (section 7 of `writing-style.md`), `docs/templates/report.md` and the
log of changes to the end goal were tested here before they were merged into `template/`.

| File | Content |
| --- | --- |
| `check_generation.py` | Generates one project per domain from the working tree with Copier. It checks that the report template has the end goal line, the four headings in order, the exploratory label and the re-evaluation. It checks that the writing-style rule has section 7, refers to the template and defines the exploratory label. It also checks that `docs/plan/README.md` holds the log of changes to the end goal below the goal, which `CLAUDE.md` refers to. A negative control first runs the same checks on a project with nine planted defects. |
| `git show v0.0.2:diagnostics/report-template/output.txt` | The recorded output of the script, in the tag. |

```bash
uvx --with copier python diagnostics/report-template/check_generation.py
```

The run covers what Copier generates. It does not cover whether an agent follows the rules
when it writes a report or changes the goal inside a Claude Code session; that is
`not-verified`. No check enforces that the three copies of the end goal agree.

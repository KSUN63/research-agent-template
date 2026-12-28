# diagnostics/step-records

The step record feature was tested here before it was merged into `template/`.

| File | Content |
| --- | --- |
| `run_lifecycle.py` | Generates a project from the working tree with Copier and walks one step through its whole life: registration, approval, work, a result that contradicts the expectation, analysis, acceptance, closure. It runs each hook as Claude Code runs it and prints every decision. |
| `git show v0.0.2:diagnostics/step-records/output.txt` | The recorded output of the script, in the tag. |

```bash
uvx --with copier python diagnostics/step-records/run_lifecycle.py
```

The run covers the order of the hooks and the commands against each other. It does not cover
the skills, and it does not cover the hooks inside a live Claude Code session; both are
`not-verified`. The unit tests of each hook and each command are in
`template/tests/test_hooks.py` and `template/tests/test_tools.py`.

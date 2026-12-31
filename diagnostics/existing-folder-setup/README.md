# Trial of SETUP-EXISTING.md on a made-up folder

`SETUP-EXISTING.md` lets a user paste one line into an agent to add the template to a folder
that already holds work. This folder tries its steps 3, 5 and 6 on a small made-up project
that has its own `README.md`, `.gitignore`, `pyproject.toml`, `CLAUDE.md` and one code file.

```bash
git clone -q . <scratch>/template-clean
bash diagnostics/existing-folder-setup/try_setup.sh <empty scratch folder> <scratch>/template-clean
```

Use a clean clone as the template source. A local checkout that holds linked worktrees under
`.claude/worktrees/` makes Copier fail, because it reads them as submodules with no URL.

## Result of 2026-12-17

The output is in the tag `v0.0.2`
(`git show v0.0.2:diagnostics/existing-folder-setup/output.txt`).

| Check | Result |
| --- | --- |
| Step 3: repository, clean tree, no `.copier-answers.yml`, new branch | passed |
| Step 5: `copier copy --defaults --overwrite` with the answers file | exit 0 |
| Files of the user that Copier changed | `.gitignore`, `CLAUDE.md`, `README.md`, `pyproject.toml` |
| The user's code file | unchanged |
| Step 6: `git checkout HEAD -- README.md` puts the user's file back | passed |
| Step 6: `git show HEAD:CLAUDE.md` gives the old text to append | passed |

The first run found an error in the instructions: the field is `general`, not
`general-research-software`. It was fixed before this run.

Not tried here: the merge of `pyproject.toml`, `uv sync`, the commit, pre-commit, and the
whole file run by an agent in a live session.

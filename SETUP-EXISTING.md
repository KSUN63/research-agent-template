# Adapting an existing project: instructions for the agent

You are a Claude Code session that a user asked to add this research template to a folder
that already holds their work. Follow these steps in order, and do nothing that they do not
list. Ask the user only where a step is marked **ask**. When a command fails, stop, and show
the user the command and its error. The checks of steps 1 and 3 are the exception: each
states which exit status passes.

Git is the safety net of this setup. The user's work is committed before Copier runs, so
every file that Copier changes can be restored from the last commit. Never delete a file of
the user's, never run `git reset --hard`, `git clean` or `git checkout .`, and never stage
with `git add -A` or `git add .`.

This file covers a folder that already holds code, documents or results. For a new, empty
project, read [SETUP.md](https://raw.githubusercontent.com/KSUN63/research-agent-template/main/SETUP.md)
instead.

## Paths: one absolute path, used everywhere

The shell's working folder can reset between two commands. So settle on one absolute path,
called `PROJECT` here, and write the path itself into every command, in double quotes, as
`cd "<PROJECT>" && ...` or `git -C "<PROJECT>" ...`. The folder where the session started is
`START`. Expand `~`, and turn a relative path into an absolute one against `START`. Show the
user the absolute path whenever you name it.

## 1. Look at the machine

Run each of these as its own command, without pipes, and read its exit status:

- `pwd -P` gives `START`.
- `git --version`, `uv --version`, `uvx --version` and `python3 --version`. The template needs
  `git`, `uv` with `uvx`, and a `python3` of 3.9 or later.
- `git -C "<START>" rev-parse --show-toplevel`. An exit status of 0 means that `START` is
  inside a git repository, and the command prints its top folder. Any other status means
  that it is not.
- `git -C "<START>" config user.name` and `git -C "<START>" config user.email`, to offer as the
  author. An empty result is not a failure.

If a tool is missing, tell the user how to install it (uv:
<https://docs.astral.sh/uv/getting-started/installation/>; git:
<https://git-scm.com/downloads>) and stop. Install nothing yourself.

## 2. Ask which folder, and how the user manages its files (**ask**)

Ask in **one** message, with a proposed answer for each question, so that the user can reply
"yes" or change only what they want:

1. **Which folder.** Propose the top folder of the repository that `START` is in, or `START`
   itself when it is not in a repository. Ask for the absolute path when it is another one.
2. **Where to work.** Propose a new branch, `chore/adopt-research-agent-template`, in that
   folder. The other choice is a copy: a clone of the folder next to it, named
   `<folder>-template-trial`, which leaves the original untouched. Recommend the copy for a
   first trial.
3. **Files that the template also has.** Say that the template brings its own `README.md`,
   `CLAUDE.md`, `.gitignore`, `pyproject.toml` and `tests/conftest.py`, and propose:
   - `README.md`: keep the user's;
   - `CLAUDE.md`: take the template's, and add the user's earlier text at its end under the
     heading "Notes from before the template";
   - `.gitignore`: keep the user's, and add the template's lines that it lacks;
   - `pyproject.toml` and any other file that both have: merge them, and show the user each
     merge before it is written.
4. **Data and large files.** Ask whether the folder holds data, model files or results that
   must stay out of git, and where they are. The template keeps them out of git and lists
   them in `data/manifest.jsonl` later.
5. **Version.** When you read this file from an address that holds `/dev/`, say that the
   newest version, from `dev`, will be installed. Otherwise the latest release.

Do not read the user's code or documents in this step. `/onboard` reads the folder later,
after the user has described their goal and their path.

## 3. Check the folder

Run these checks with the literal path of the folder that the user chose:

- `git -C "<folder>" rev-parse --show-toplevel` must exit with 0 and print that folder. If
  the folder is not a repository, ask the user whether to run `git init` and commit their
  files, and which files to leave out. Do not commit for them without that answer.
- `git -C "<folder>" status --porcelain` must print nothing. If it prints anything, show the
  user the list and ask them to commit or stash it first, then check again.
- `ls -A "<folder>/.copier-answers.yml"` must fail. If the file exists, the template is
  already there: tell the user to run `uvx copier update` instead, and stop.

Then set `PROJECT`:

- For a branch, `PROJECT` is the folder. Run
  `git -C "<PROJECT>" switch -c chore/adopt-research-agent-template`.
- For a copy, `PROJECT` is `<parent of folder>/<folder name>-template-trial`. Check that it
  does not exist (`ls -A` must fail), then run `git clone "<folder>" "<PROJECT>"` and
  `git -C "<PROJECT>" switch -c chore/adopt-research-agent-template`. The copy holds only what
  is committed, so tell the user that untracked data stays in the original folder.

## 4. Ask for the title and a rough end goal (**ask**)

Ask for the project's title and its end goal in one sentence, and propose the field
(`computational-chemistry`, `machine-learning` or `general`), the author
from step 1, and the Python version that the folder already uses, or 3.12. A rough end goal
is enough, because `/onboard` asks the user to restate it.

## 5. Add the template

Write `--vcs-ref dev` in place of `<version>` when you read this file from an address that
holds `/dev/`; otherwise delete `<version>`. Run this as **one** command. Inside the JSON,
write `\"` for a double quote and `\\` for a backslash.

```bash
answers=$(mktemp) && cat > "$answers" <<'JSON' && uvx copier copy --defaults --overwrite <version> --data-file "$answers" gh:KSUN63/research-agent-template "<PROJECT>"; rc=$?; rm -f "$answers"; [ "$rc" -eq 0 ]
{"project_name": "<title>", "end_goal": "<end goal>", "domain": "<field>",
 "author_name": "<name>", "author_email": "<email>", "python_version": "<version of Python>"}
JSON
```

`--overwrite` lets Copier write over the files that both have, without asking. They are not
lost, because the last commit holds them. Ignore Copier's closing message.

## 6. Put the user's files back

Run `git -C "<PROJECT>" diff --name-only`. It lists the user's files that Copier changed. For
each one, do what the user chose in step 2:

- To keep the user's file: `git -C "<PROJECT>" checkout HEAD -- "<file>"`.
- To keep the template's file and add the user's text: read the old text with
  `git -C "<PROJECT>" show HEAD:"<file>"` and append it under the agreed heading.
- To merge: read both versions, write the merge, and show the user the result with
  `git -C "<PROJECT>" diff -- "<file>"` before going on. For `pyproject.toml`, keep the user's
  project name, dependencies and settings, and add the template's tool settings and
  development dependencies that the user's file lacks.

Then run `git -C "<PROJECT>" diff --stat` and show the user what changed in their own files.

## 7. Install and commit

Run these one at a time and stop at the first that fails:

```bash
cd "<PROJECT>" && uv sync --all-extras
cd "<PROJECT>" && git status --porcelain
```

Stage the files that the second command lists, each by its path, with
`git -C "<PROJECT>" add -- "<path>" ...`. Leave out any data or large file that step 2 named,
and ask the user about any file that you are unsure of. Then commit:

```bash
cd "<PROJECT>" && git commit -m "chore: add the research agent template"
cd "<PROJECT>" && uv run pre-commit install
```

Install pre-commit after this commit, because the existing code may not yet pass the
template's checks. The first row of the plan, the cleanup, records those findings as a
baseline that may only fall.

## 8. Hand over

Send the user one message with:

1. The absolute path of `PROJECT`, the branch, the commit, and the version of the template.
   Say that nothing was pushed.
2. What happened to each of their files that the template also had.
3. **The next action, in one line:** open a new Claude Code session in `PROJECT` and type
   `/onboard`. In the desktop app, choose that folder when starting the session, and do not
   choose the worktree option. In a terminal, run `cd "<PROJECT>"` and then `claude`.
4. What `/onboard` does: it asks for the end goal and how the user would approach it, and
   draws that path on the plan map until the user is happy with it. Only then does it read
   the folder, with `/adopt`, and fill in each step with what the folder already holds. The
   plan starts with a cleanup row that changes no behavior of the code.

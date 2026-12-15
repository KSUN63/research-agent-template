# Setting up a new project: instructions for the agent

You are a Claude Code session that a user asked to set up a new research project from this
template. Follow these steps in order, and do nothing that they do not list. Ask the user
only where a step is marked **ask**. When a command fails, stop, and show the user the
command and its error. Do not work around it. The checks of steps 1 and 3 are the exception:
each states which exit status passes.

When a command fails after step 4 has generated files, also tell the user what the project
folder now holds, and that running this file again needs an empty folder. Do not delete or
edit anything to recover. Whether to remove the folder or fix the cause is the user's choice.

This file covers a **new** project. If the user wants to add the template to a folder that
already holds their code or documents, stop and point them to Case 1 of
[ONBOARDING.md](https://github.com/KSUN63/research-agent-template/blob/main/ONBOARDING.md),
because that path needs the user's own decisions.

## Paths: one absolute path, used everywhere

The shell's working folder can change or reset between two commands, and a shell variable
set in one command may be gone in the next. So settle on one absolute path for the project.
This file calls it `PROJECT`, and calls the folder where the session started `START`.

- Write the literal absolute path into every command. Do not rely on a shell variable that
  an earlier command set.
- Expand `~` to the home folder, and turn a relative path into an absolute one against
  `START`.
- Start each command that runs inside the project with `cd "<PROJECT>" &&`.
- Put each path in double quotes, because folder names may hold spaces.
- Show the user the absolute path whenever you name it.

## 1. Look at the machine

Run each of these as its own command and read its exit status. Do not pipe them, because a
pipe hides a failure.

- `pwd -P` gives `START`, the absolute folder where the session started.
- `git --version`, `uv --version` and `python3 --version`. The template needs `git`, `uv`,
  and a `python3` of 3.9 or later for its tools.
- `git -C "<START>" config user.name` and `git -C "<START>" config user.email`, to offer as
  the author. An empty result is not a failure; the author then has no default.
- `git -C "<START>" rev-parse --show-toplevel`. This is a check. An exit status of 0 means
  that `START` is inside a git repository, and the command prints the top folder of that
  repository, called `REPO` below. A status other than 0 means that it is not.

If `git` or `uv` is missing, or `python3` is older than 3.9, tell the user and stop. `uv`
installs from
<https://docs.astral.sh/uv/getting-started/installation/>, and `git` from
<https://git-scm.com/downloads>. Install nothing yourself.

## 2. Ask the questions, in one message (**ask**)

Send one message that asks all of the following, and wait for the reply. Offer each default,
so that the user can accept it by saying "default". The title and the end goal have no
default, so the user always writes those two.

| Answer | What to ask | Default |
| --- | --- | --- |
| Title (`project_name`) | The title of the project, for people | none |
| End goal (`end_goal`) | The end goal in one sentence that a result could show to be false, such as "Method M reaches state S on system A at less than cost C". For a task with several parts, the goal of the whole task; the parts are agreed later in `/onboard` | none |
| Folder | Where the project is created | A new folder named `<slug>` inside `START`, or inside the folder that holds `REPO` when `START` is inside a repository. Write that parent as an absolute path, followed by `/<slug>`, and say why when it is not `START`. Step 3 shows the full path once the title is known |
| Field (`domain`) | `computational-chemistry`, `machine-learning` or `general` | `computational-chemistry` |
| Author (`author_name`, `author_email`) | The author, for `pyproject.toml` | the two values from `git config` |
| Python (`python_version`) | `3.11`, `3.12` or `3.13`. The project's environment uses this version, and `uv` downloads it if the machine lacks it | `3.12` |
| Licence (`license`) | `MIT`, `Apache-2.0`, `BSD-3-Clause` or `Proprietary` | `MIT` |
| GitHub | The `owner/name` of an empty private repository that the user has already created, or none | none |

`<slug>` is the title in lowercase, with each run of characters other than `a` to `z` and
`0` to `9` replaced by one hyphen, and no hyphen at either end. "Solvent Effects: A
Benchmark!" gives `solvent-effects-a-benchmark`.

Also tell the user, in the same message, what the setup downloads: `uvx` fetches Copier, and
`uv sync` installs the project's packages, about 40 of them. Their reply to this message is
their yes to those downloads.

Do not create a GitHub repository yourself. Creating one is the user's step.

## 3. Check the folder

Turn the user's answer into `PROJECT`, an absolute path. Then run two checks. Their exit
statuses are results, not failures:

1. **Empty.** Run `ls -A "<PROJECT>"`. It passes when the folder does not exist (a status
   other than 0), or when it exists and lists nothing or only `.DS_Store`.
2. **Not inside another repository.** Run `git -C "<the nearest existing folder on the path
   of PROJECT>" rev-parse --show-toplevel`. It passes with a status other than 0. A status
   of 0 means that the project would sit inside another git repository, this template's
   own copy included.

When a check fails, **ask** the user for another folder, and say which check failed and
why. When both pass, tell the user the absolute path in one line and go on.

## 4. Generate the project

Run this as **one** command, so that the temporary file of answers exists for all of it.
The answers are JSON, which Copier reads as YAML. The quoted `'JSON'` marker stops the shell
from changing anything between the markers, so the only escaping needed is JSON's own: write
`\"` for a double quote and `\\` for a backslash inside a value.

```bash
answers=$(mktemp) && cat > "$answers" <<'JSON' && uvx copier copy --vcs-ref main --defaults --data-file "$answers" gh:KSUN63/research-agent-template "<PROJECT>"; rc=$?; rm -f "$answers"; [ "$rc" -eq 0 ]
{"project_name": "<title>", "end_goal": "<end goal>", "domain": "<field>",
 "author_name": "<name>", "author_email": "<e-mail>", "python_version": "<3.11, 3.12 or 3.13>",
 "license": "<licence>"}
JSON
```

`--vcs-ref main` takes the current version of the template, because the latest tag lacks
most of the tools. Copier prints a closing message with setup commands. Follow step 5 of
this file instead, which runs the same commands one at a time.

## 5. Install and commit

Run these one at a time, each as its own command, and stop at the first that fails:

```bash
cd "<PROJECT>" && git init
cd "<PROJECT>" && uv python pin <python_version>
cd "<PROJECT>" && uv sync --all-extras
cd "<PROJECT>" && uv run pre-commit install
cd "<PROJECT>" && git add .
cd "<PROJECT>" && git commit -m "chore: generate from template"
```

`uv python pin` writes `.python-version`, so the environment on this machine and in CI uses
the version that the user chose. The first commit runs the project's own checks, and they
all pass on a freshly generated project. `uv.lock` and `.python-version` must be in that
commit, because CI fails without the first and drifts to another Python without the second.

## 6. Connect GitHub (**ask**)

Only if the user gave a repository in step 2. Ask once, naming the repository, and push only
on a yes:

```bash
cd "<PROJECT>" && git branch -M main
cd "<PROJECT>" && git remote add origin git@github.com:<owner>/<name>.git
cd "<PROJECT>" && git push -u origin main
```

If the push is refused, show the message. The user may need to add an SSH key or run
`gh auth login`, and both are the user's steps.

## 7. Hand over

The project's skills and hooks load only in a session that starts in the project folder,
so this session stops here and does not run `/onboard`. Send the user one message with all
of the following:

1. The absolute path of the project, and the commit that was made.
2. Whether GitHub is connected, and if not, the three commands of step 6 for later.
3. How to continue: open a new Claude Code session in that folder and type `/onboard`. In
   the desktop app, choose the folder when starting the session. In a terminal, run
   `cd "<PROJECT>"` and then `claude`. `/onboard` asks about the goal one question at a
   time, searches the literature and records the machine.
4. This first message for `/onboard`, for the user to fill in:

   ```text
   /onboard
   The task: <one sentence, the result that would count as solving it>.
   It has these parts:
   - Part A: <what it does>. Done when <a result that can be measured>.
   - Part B: <what it does>. Done when <a result that can be measured>.
   They come together at: <how the results of the parts answer the task>.
   What I already have: <data, code, papers>.
   Limits: <computing resources, time, deadline>.
   ```

5. What comes after: a second new session runs `/plan-project`, which writes the plan for
   the user to approve, and then each step is one session that runs `/work`.
6. How parts that could run side by side are handled. The template runs one step at a time
   in a project, so such parts move forward in turn, and a single step can split its work
   between subagents. Parts that share no data or code, and that the user wants to run at
   the same time, can instead be two projects with a final step that compares them.
   `/onboard` asks which applies.

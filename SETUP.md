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
because that path needs the user's own decisions. Tell them that `/onboard` then starts with
the same conversation as a new project: the end goal, what they already have in mind, and the
path drawn on a map until they are happy with it, before the folder is read.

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
- `git --version`, `uv --version`, `uvx --version` and `python3 --version`. The template
  needs `git`, `uv` with its short command `uvx`, and a `python3` of 3.9 or later for its
  tools.
- `git -C "<START>" config user.name` and `git -C "<START>" config user.email`, to offer as
  the author. An empty result is not a failure; the author then has no default.
- `git -C "<START>" rev-parse --show-toplevel`. This is a check. An exit status of 0 means
  that `START` is inside a git repository, and the command prints the top folder of that
  repository, called `REPO` below. A status other than 0 means that it is not.

If one of them is missing, or `python3` is older than 3.9, show the user the one command
below that installs it, and stop. Install nothing yourself. The user runs the command, opens
a new terminal or session so that it is found, and then starts this setup again.

| Missing | Command for the user |
| --- | --- |
| `uv` or `uvx` | `curl -LsSf https://astral.sh/uv/install.sh \| sh`, or `brew install uv` where Homebrew is used. Other ways are at <https://docs.astral.sh/uv/getting-started/installation/> |
| `git` | `xcode-select --install` on macOS; on Linux, the system's package manager. See <https://git-scm.com/downloads> |
| `python3` of 3.9 or later | `xcode-select --install` on macOS; on Linux, the system's package manager. See <https://www.python.org/downloads/> |

## 2. Ask for the title and the end goal, then propose the rest (**ask**)

Ask with Claude Code's question prompt, the `AskUserQuestion` tool, wherever the user
chooses between options. It takes two to four options for each question, and the user can
always type another answer. When the session does not have that tool, ask in plain text and
put one question in each message. Never send a form or a long list for the user to fill in.

### 2.1 What the project is about

Skip this question when the user's first message already says it. Otherwise ask, in plain
text, and wait:

> In a sentence or two, what is this project about, and what do you want to find out?

### 2.2 The title and the end goal

Draft two or three options for each from the user's own words, and ask both questions in one
question prompt.

| Answer | What the options are |
| --- | --- |
| Title (`project_name`) | Short titles for people to read |
| End goal (`end_goal`) | One sentence each, of at least 20 characters, that a result could show to be false, such as "Method M reaches state S on system A at less than cost C". For a task with several parts, the goal of the whole task |

Never add a number, a target, a data set or a method that the user did not give. When a
goal needs one that is missing, offer the sentence without it. A rough goal is enough here,
because `/onboard` agrees on the final wording with the user.

### 2.3 The rest, as one proposal

Work out the other values yourself and show them in one short list. Then ask one question
with the question prompt: create the project with these values, or change something. When
the user wants a change, ask only about that value. Then show the changed value and ask for
the yes again, unless the user already said to go ahead.

| Value | Proposal |
| --- | --- |
| Folder | A new folder named `<slug>` inside `START`, or inside the folder that holds `REPO` when `START` is inside a repository. Show the absolute path, and say why when it is not inside `START` |
| Field (`domain`) | The one of `computational-chemistry`, `machine-learning` and `general` that fits the user's description best. The first two add that field's rules on what to record and what never to guess; `general` adds none. When another could also fit, name it in the list, so that the user can change it |
| Author (`author_name`, `author_email`) | The two values from `git config`. Ask when one is empty |
| Python (`python_version`) | `3.12`. `3.11` and `3.13` also work. The project's environment uses this version, and `uv` downloads it if the machine lacks it |

`<slug>` is the title in lowercase, with each run of characters other than `a` to `z` and
`0` to `9` replaced by one hyphen, and no hyphen at either end. "Solvent Effects: A
Benchmark!" gives `solvent-effects-a-benchmark`.

Below the list, say what the setup downloads: `uvx` fetches Copier, and `uv sync` installs
the project's packages, about 40 of them, and the chosen Python when the machine lacks it.
The user's yes to the proposal is also the yes to those downloads.

Ask nothing else here. GitHub comes in step 6, and the license is recorded as undecided
until the project is first shared.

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

**Which version.** When you read this file from an address that holds `/dev/`, or the user asks
for the version on `dev`, write `--vcs-ref dev` in place of `<version>` below. Otherwise delete
`<version>`, and Copier takes the latest release, which is its latest tag.

Run this as **one** command, so that the temporary file of answers exists for all of it.
The answers are JSON, which Copier reads as YAML. The quoted `'JSON'` marker stops the shell
from changing anything between the markers, so the only escaping needed is JSON's own: write
`\"` for a double quote and `\\` for a backslash inside a value.

```bash
answers=$(mktemp) && cat > "$answers" <<'JSON' && uvx copier copy --defaults <version> --data-file "$answers" gh:KSUN63/research-agent-template "<PROJECT>"; rc=$?; rm -f "$answers"; [ "$rc" -eq 0 ]
{"project_name": "<title>", "end_goal": "<end goal>", "domain": "<field>",
 "author_name": "<name>", "author_email": "<email>", "python_version": "<3.11, 3.12 or 3.13>"}
JSON
```

Copier prints a closing message with setup commands. Follow step 5 of this file instead, which
runs the same commands one at a time.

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

## 6. Offer GitHub (**ask**)

The project now works on this machine without GitHub. Ask with the question prompt whether
to connect it now or later. When the user says later, go to step 7.

When the user says now, ask for the `owner/name` of an empty repository that the user has
created. Do not create a GitHub repository yourself; that is the user's step. Ask whether
the repository is private or public.

**Only for a public repository**, ask which license the project is shared under. Offer `MIT`,
`Apache-2.0`, `BSD-3-Clause` and "not decided yet". The template also accepts `Proprietary`
when the user types it. Record a chosen license:

```bash
cd "<PROJECT>" && uvx copier update --vcs-ref=:current: --defaults --data license=<license>
cd "<PROJECT>" && git add pyproject.toml .copier-answers.yml
cd "<PROJECT>" && git commit -m "chore: set the license"
```

This records the choice in `pyproject.toml`. Copier again prints a closing message with
commands; do not run them, because only the license changed. Tell the user that the template
writes no `LICENSE` file, and that a public project needs one.

Then name the repository, ask for a yes to the push, and push only on that yes:

```bash
cd "<PROJECT>" && git branch -M main
cd "<PROJECT>" && git remote add origin git@github.com:<owner>/<name>.git
cd "<PROJECT>" && git push -u origin main
```

When the user says no to the push, run none of the three, and give them in step 8. If the
push is refused, show the message. The user may need to add an SSH key or run
`gh auth login`, and both are the user's steps.

## 7. Offer to work from the outer folder (**ask**)

Do this step only when `PROJECT` lies inside `START` and the file
`<PROJECT>/tools/outer_folder.py` exists. Otherwise go to step 8.

Some users keep notes or private files in `START` and prefer to open their sessions there.
Ask with the question prompt where the user wants to open sessions for this project:

| Option | What to say about it |
| --- | --- |
| The outer folder, `START` | Setup adds a folder `.claude` there. It holds four short starter skills and a settings file that points the project's safety checks at the project. Settings that are already there are kept, and no other file is touched. Everything that is in the outer folder stays out of the project unless the user brings it in |
| The project folder, `PROJECT` | Nothing is added. The session sees only the project |

Offer first the one that fits what the user has said. Only when the user chooses the outer
folder, run:

```bash
cd "<PROJECT>" && python3 tools/outer_folder.py install --outer "<START>"
```

When it refuses, show the message and continue with the project folder. Do not edit the files of
the outer folder by hand.

## 8. Hand over

The project's skills and hooks load when a session starts, so this session stops here and does
not run `/onboard`. Send the user one message with all of the following:

1. The absolute path of the project, the version of the template that was installed (the latest
   release or `dev`), and the commits that were made. For a public repository, also that a
   `LICENSE` file is still missing.
2. Whether GitHub is connected, and if not, the three commands of step 6 for later.
3. How to continue: open a new Claude Code session in the folder that the user chose in
   step 7, or else in the project folder, and type `/onboard`. In the desktop app, choose the
   folder when starting the session. In a terminal, run `cd "<folder>"` and then `claude`.
4. What `/onboard` does first: a conversation. It asks about the end goal, then what the user
   already has in mind, and draws the path on the plan map as they talk, until the user is
   happy with it. Only then do agents read the user's material and search the literature.
   There is nothing to prepare or fill in, and rough notes in any order are fine. The user
   sets the pace, and the conversation may take a session of its own. A step that the user
   is unsure of is marked "To revisit" and comes back with what the first checks find.
5. What comes after: a second new session runs `/plan-project`, which works out the steps
   of that map for the user to approve, and then each step is one session that runs `/work`.
6. How parts that could run side by side are handled. `/onboard` writes them back as separate
   lines of work for the user to confirm, and they stay separate in the plan. The work
   itself still runs one step at a time, and a single step can split its work between
   subagents.

# One-line setup through an agent

`SETUP.md` at the root of the repository tells a fresh Claude Code session how to set up a
new project. The README gives the one line that the user pastes to start it. This folder
records how both were tested before they were merged. It is not copied into generated
projects.

## What the setup does

1. It records the folder where the session started, and whether that folder is inside a
   git repository.
2. It asks every question in one message: title, end goal, folder, field, author, Python
   version, license and an optional GitHub repository. It also says what will be
   downloaded.
3. It settles one absolute project path and checks that the folder is empty and not inside
   another repository.
4. It generates the project with Copier from a JSON answers file, in one command.
5. It pins the chosen Python, installs, and makes the first commit, one command at a time.
6. It pushes to GitHub only on the user's yes, and then hands over to `/onboard` in a new
   session in the project folder.

## Tests that ran

| Test | What it covers | Result |
| --- | --- | --- |
| `run_steps.sh` | Steps 4 and 5 into a path with a space; a title and end goal with quotes and a backslash | Pass on `bb28ac7`: valid `pyproject.toml`, Python 3.12.16, clean tree after the first commit (`git show v0.0.2:diagnostics/one-line-setup/run_steps.out`) |
| `command_form.sh` | The step 4 command exactly as written, under bash and zsh, with an apostrophe, double quotes, a backslash, a dollar sign and a backtick; and a refused answer | Pass: exit 0 with every character intact, and exit 1 on the refused answer, in both shells (`git show v0.0.2:diagnostics/one-line-setup/command_form.out`) |
| Fresh agent 1 | The first draft, in an empty folder | Completed. Found 12 gaps, among them that the Python answer was only a minimum, so `uv` built the environment with Python 3.14 |
| Fresh agent 2 | The rewrite with one absolute path, starting in a folder that is a git repository, and a relative folder answer | Completed. The repository check caught the default folder and the agent asked for another. Found 11 gaps, among them exit statuses that the checks read as failures and shell variables that did not survive between commands |
| Fresh agent 3 | Starting inside a repository, with a title holding double quotes and a colon | Stopped at `uv sync`: the template wrote the title into `pyproject.toml` without escaping it, so the file was not valid TOML. Fixed in `bb28ac7` |
| `tests/test_generate.py` | The whole template, with a new test that generates a title and author holding quotes and a backslash | 32 of 32 pass from a clean clone of `bb28ac7`; the new test failed on `7bd67ad` with the same TOML error |

## Defects found and fixed

- **The chosen Python was ignored.** `uv python pin` now writes `.python-version`, and the
  first commit holds it, so CI uses the same version.
- **Checks read as failures.** The general rule now exempts the checks of steps 1 and 3, and
  each check states which exit status passes.
- **Shell variables do not survive.** Every command now holds the literal absolute path,
  and step 4 is one command.
- **`status` is read-only in zsh.** The step 4 command used it and failed under zsh, which
  is the default shell on macOS. It now uses `rc`.
- **Quotes broke the generated files.** The template escapes the title and the author in
  `pyproject.toml` and in the package docstring.
- **Copier's closing message** printed `cd` with an unquoted path, which fails on a folder
  name with a space. It now quotes the path.
- **The first test script** wrote its log inside the new project, so `git add .` staged it.
  The log now goes to a `mktemp` file.

## Not tested

- The line itself, with the GitHub address, in a real new Claude Code session. `SETUP.md`
  and the escaping fix reach users only once they are on `main`, so this is tried after the
  push.
- Step 6, the push to GitHub, because it needs the user's repository and the user's yes.
- Linux. Every test ran on macOS.

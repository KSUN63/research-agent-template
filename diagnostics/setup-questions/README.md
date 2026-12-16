# Setup that asks for two things and proposes the rest

On 2026-12-15 a user who set up a real project reported that the setup asks for too much at
once, prints text where it could ask a question, and stops without help when `uvx` is
missing. This folder records the change and its trial. It is not copied into generated
projects.

## What changed

| Before | After |
| --- | --- |
| One message asked for eight things | One open question about the project, then a question prompt with wordings for the title and the end goal |
| The user answered for folder, field, author and Python | The agent proposes them in one list, and the user accepts it or changes one |
| GitHub and the license were asked at the start | GitHub is offered once the project exists. The license is asked only for a public repository |
| A skipped license recorded `MIT` | `undecided` is the default, and `pyproject.toml` then states no license |
| A missing `uv` gave a link, and `uvx` was not checked | Both are checked, and the user gets the one command that installs them |

## Tests

| Test | What it covers | Result |
| --- | --- | --- |
| `test_the_license_stays_undecided_until_it_is_recorded` in `tests/test_generate.py` | A project generated without a license answer states none. `copier update --vcs-ref=:current: --data license=Apache-2.0` then records it, and changes only `pyproject.toml` and `.copier-answers.yml` | Pass |
| Fresh agent | A session that read only `SETUP.md`, from commit `1b67b0c`, with a made-up solubility project. The user's answers came one at a time, with a typed goal, a changed Python version, a public repository with a license, and a no to the push | Completed with no failed command. The user was asked one open question and five with options, and gave the repository, the license and the no to the push in one message. The agent added no number or method to the goal |

The fresh agent had no question prompt, so it returned each prompt as text, and the answers
were sent back as messages. It used a local copy of the template in place of the GitHub
address.

## Gaps that the fresh agent found, all fixed in the next commit

1. The license question had five options, and the question prompt takes four.
2. A second possible field led to an extra question. It is now named in the proposal.
3. The text did not say what the field changes.
4. It did not say whether to ask for the yes again after a change.
5. It did not say whether a no to the push also skips the other two GitHub commands.
6. Nothing said to ignore Copier's closing message after the license is recorded.
7. The list of downloads left out Python.
8. The hand-over spoke of one commit, and a chosen license makes two.
9. The hand-over left out the missing `LICENSE` file.

## Not tested

- The question prompt itself, in the desktop app and in a terminal.
- The text after the nine fixes, with another fresh agent.
- The push to GitHub, and a machine on which `uv` or `uvx` is missing.
- Linux. Every test here ran on macOS.

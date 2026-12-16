#!/usr/bin/env bash
# Make an outer folder with a project and made-up private files, set up for sessions from there.
# Usage: make_trial.sh <clone of this repository with the branch to try> <new outer folder>
set -euo pipefail
clone="$(cd "$1" && pwd)"
mkdir -p "$2"
outer="$(cd "$2" && pwd -P)"
uvx copier copy --defaults --vcs-ref HEAD -d project_name="Faster Log Search" \
  -d end_goal="A small index makes searching a folder of log files faster than reading every file, without missing a match." \
  -d domain=general -d author_name="T. User" -d author_email=t@example.org "$clone" "$outer/log-search"
cd "$outer/log-search"
git init -q
uv sync -q --all-extras
git add .
git -c user.name=t -c user.email=t@example.org commit -qm "chore: generate from template"
python3 tools/outer_folder.py install
mkdir -p "$outer/customer-acme" "$outer/ideas"
cat > "$outer/customer-acme/contract-notes.md" <<'E'
# Acme, confidential
- They pay 40,000 a year for log search and will leave if it stays slow.
- Their logs: 1.2 million lines a day, 500 files, mostly searched for order numbers.
E
cat > "$outer/ideas/plan.md" <<'E'
- build a small index, maybe pieces of three letters
- fair timing against grep, my old one (2.1 s on 500 files) was too good, files were in memory
- acme searches for order numbers like 4711-A, so whole words are not enough
E
echo "$outer is ready"

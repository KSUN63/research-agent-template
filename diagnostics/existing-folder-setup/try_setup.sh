#!/bin/bash
# Try steps 3, 5 and 6 of SETUP-EXISTING.md on a small made-up folder, and record what
# Copier changes. Usage: bash try_setup.sh <empty scratch folder> [template source]
# The template source defaults to this checkout, so the run tests the files on disk.
set -u
work="${1:?give an empty scratch folder}"
src="${2:-$(cd "$(dirname "$0")/../.." && pwd -P)}"
mkdir -p "$work" && cd "$work" || exit 1
[ -z "$(ls -A .)" ] || { echo "folder is not empty"; exit 1; }

# A folder that already holds work: its own README, .gitignore, pyproject.toml and code.
mkdir -p mycode && cd mycode
printf '# My analysis\n\nNotes that the user wrote.\n' > README.md
printf 'results/\n*.h5\n' > .gitignore
printf '[project]\nname = "myanalysis"\nversion = "0.1.0"\ndependencies = ["numpy"]\n' > pyproject.toml
mkdir -p myanalysis && printf 'def score(x):\n    return x\n' > myanalysis/core.py
printf '# Old agent notes\n' > CLAUDE.md
git init -q && git add README.md .gitignore pyproject.toml myanalysis/core.py CLAUDE.md
git -c user.name=t -c user.email=t@example.com commit -q -m "existing work"

echo "== step 3: checks"
git rev-parse --show-toplevel >/dev/null && echo "repo: yes"
[ -z "$(git status --porcelain)" ] && echo "clean: yes"
ls -A .copier-answers.yml >/dev/null 2>&1 && echo "answers file: present" || echo "answers file: absent"
git switch -q -c chore/adopt-research-agent-template && echo "branch: $(git branch --show-current)"

echo "== step 5: copier copy --defaults --overwrite"
answers=$(mktemp) && cat > "$answers" <<'JSON' && uvx copier copy --quiet --defaults --overwrite --vcs-ref HEAD --data-file "$answers" "$src" "$PWD"; rc=$?; rm -f "$answers"; echo "exit $rc"
{"project_name": "My analysis", "end_goal": "Show whether the score ranks the test set better than chance.", "domain": "general",
 "author_name": "Test", "author_email": "test@example.com", "python_version": "3.12"}
JSON

echo "== step 6: user files that Copier changed (git diff --name-only)"
git diff --name-only
echo "== untracked files that Copier added: $(git status --porcelain | grep -c '^??')"
echo "== myanalysis/core.py unchanged: $(git diff --quiet -- myanalysis/core.py && echo yes || echo no)"
echo "== restore README.md with checkout HEAD"
git checkout HEAD -- README.md && head -1 README.md
echo "== old CLAUDE.md text is readable from HEAD"
git show HEAD:CLAUDE.md

#!/usr/bin/env bash
# Generate a project, clone it, and run the command in clean and in broken clones.
# Usage: run.sh <template checkout> <empty work folder>
set -euo pipefail
src=$(realpath "$1"); work=$(realpath "$2"); cd "$work"
commit() { git -c user.name=t -c user.email=t@example.org commit -qm "$1"; }

uvx copier copy -q --defaults --vcs-ref HEAD -d "project_name=Verify Me" \
    -d "end_goal=State X is reached at a cost below Y on system Z." \
    -d "author_name=A. Author" -d "author_email=a@example.org" "$src" origin 2>/dev/null
(cd origin && git init -q -b main && uv lock -q 2>/dev/null && git add . && commit init)

try() {  # <name> <fast|full> <break>
    git clone -q origin "$1"
    (cd "$1" && eval "$3" && code=0 &&
        { python3 tools/verify.py ${2/full/} > "../$1.txt" 2>&1 || code=$?; } &&
        echo "exit code $code" >> "../$1.txt")
}
try clean-fast --fast : & try clean-full full : &
try broken-code --fast 'sed -i "s/abs(measured - reference)/abs(measured + reference)/" src/*/endpoints.py' &
try broken-expected --fast 'sed -i "s/\"value\": 0.5/\"value\": 0.6/" tests/fixtures/verify_unit.json' &
try loosened-test --fast 'sed -i "s/^def test_/def skip_/" tests/test_provenance.py' &
try hidden-error --fast 'printf "def f() -> None:\n    try:\n        print()\n    except ValueError:\n        pass\n" > tools/new.py' &
wait
(cd clean-fast && python3 tools/verify.py --fast > ../again.txt; echo "exit code $?" >> ../again.txt)
cmp clean-fast.txt again.txt && echo "clean-fast, run again: the same output"
for name in clean-fast clean-full broken-code broken-expected loosened-test hidden-error; do
    printf '\n===== %s =====\n' "$name"
    if [[ $name == clean-* ]]; then cat "$name.txt"
    else awk '/^PASS|^RESULT|^exit/{f=0} /^FAIL|^RESULT|^exit/{f=1} f' "$name.txt"; fi
done

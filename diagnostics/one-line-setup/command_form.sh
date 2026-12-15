#!/usr/bin/env bash
# Runs the step 4 command of SETUP.md, exactly in its written form, under bash and zsh, with
# an end goal that holds an apostrophe, double quotes, a backslash, a dollar sign and a
# backtick. Then runs it once with a refused answer, to show that its exit status fails.
# Usage: command_form.sh <parent folder that does not hold the test folders yet>
set -u
parent=$(cd "$1" && pwd -P) || exit 2
form='answers=$(mktemp) && cat > "$answers" <<'"'"'JSON'"'"' && uvx copier copy --vcs-ref main --defaults --data-file "$answers" gh:KSUN63/research-agent-template "DEST" >/dev/null 2>&1; rc=$?; rm -f "$answers"; [ "$rc" -eq 0 ]
BODY
JSON'
good='{"project_name": "Form Test", "end_goal": "Method M'"'"'s \"true\" rate exceeds 80% on set A (path C:\\data, cost $5 and `x`).", "domain": "general",
 "author_name": "A. Author", "author_email": "a@example.org", "python_version": "3.12",
 "license": "MIT"}'
bad='{"project_name": "Form Test", "end_goal": "too short", "author_name": "A", "author_email": "a@example.org"}'
run() {  # shell, destination, body
    local script=${form//DEST/$2}
    script=${script//BODY/$3}
    "$1" -c "$script"
}
for sh in bash zsh; do
    dest="$parent/form test $sh"
    run "$sh" "$dest" "$good"; echo "$sh, valid answers: exit $? (expect 0)"
    sed -n 7p "$dest/CLAUDE.md"
    run "$sh" "$parent/refused $sh" "$bad"; echo "$sh, end goal too short: exit $? (expect 1)"
done

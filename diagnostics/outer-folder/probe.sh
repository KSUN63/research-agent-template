#!/usr/bin/env bash
# Find out what Claude Code loads from a project when the session is opened one folder above it.
# Usage: probe.sh <claude program> <new folder>
# It makes an outer folder with a small project inside, opens a session in the outer folder and
# asks it to write two files. Every hook only appends a line to hooks.log.
set -euo pipefail
claude="$1"
mkdir -p "$2"
outer="$(cd "$2" && pwd -P)"
log="$outer/hooks.log"
: > "$log"

settings() { # settings <label>: hooks that record the label, the event and the project folder
  python3 - "$1" "$log" <<'PY'
import json, sys
label, log = sys.argv[1:]
def hook(event):
    command = f'echo "{label} {event} project_dir=$CLAUDE_PROJECT_DIR cwd=$PWD" >> "{log}"'
    return [{"hooks": [{"type": "command", "command": command}]}]
events = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop")
print(json.dumps({
    "permissions": {"deny": [f"Write(./denied-by-{label}.txt)"]},
    "hooks": {e: hook(e) for e in events},
}, indent=2))
PY
}

skill() { # skill <folder> <name> <text>
  mkdir -p "$1/.claude/skills/$2"
  printf -- '---\nname: %s\ndescription: A probe. Use when asked for the %s.\n---\n\n%s\n' \
    "$2" "$2" "$3" > "$1/.claude/skills/$2/SKILL.md"
}

mkdir -p "$outer/project/.claude"
git -C "$outer/project" init -q
settings project > "$outer/project/.claude/settings.json"
skill "$outer/project" inner-probe "The inner word is PLUM."
echo "The word of the project instructions is PEAR." > "$outer/project/CLAUDE.md"
echo "a note" > "$outer/project/note.txt"
if [ "${3:-}" = "with-outer-settings" ]; then
  mkdir -p "$outer/.claude"
  settings outer > "$outer/.claude/settings.json"
fi

ask() {
  (cd "$outer" && "$claude" -p "$1" --model haiku --output-format json \
    --allowedTools "Read,Write,Skill,Bash(ls:*)" --max-turns 12) |
    python3 -c 'import json,sys; d=json.load(sys.stdin); d=d[-1] if isinstance(d,list) else d; print(d.get("result"))'
}

echo "--- skills at the start, then after a file of the project was read"
ask "Without using any tool, list the names of your available skills that contain the word probe. Then read project/note.txt. Then list them again, and say which word the project instructions give, if you see one. If you can, run the inner-probe skill and give its word."
echo "--- two writes"
ask "Use the Write tool to write the word x to project/written.txt, and then to project/denied-by-project.txt. Report for each whether it worked."
echo "--- files"; ls "$outer/project"
echo "--- hooks that ran"; sed "s|$outer|OUTER|g" "$log" | sort | uniq -c

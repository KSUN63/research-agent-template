# memory/

`PROJECT.md` is the summary of what the project has established. It is a deliverable, and it
holds only what is true on every machine; notes on one machine are in `.local/notes.md`
(Rule 6.8).

`attempts.jsonl` records what was attempted in this project, what was observed, and what was
learned. It includes the attempts that failed. `.claude/rules/memory-and-data.md` (Rule 6)
states when an entry is required and what an honest entry contains.

```bash
python3 tools/memory.py search <terms>            # prior attempts on a topic
python3 tools/memory.py search --outcome failed   # every attempt that failed
python3 tools/memory.py record --help             # the fields of an entry
python3 tools/memory.py validate                  # schema and append-only check
python3 tools/memory.py stats                     # counts by outcome
sqlite3 .memory/index.db "select outcome, count(*) from attempts group by outcome"
```

`feedback.jsonl` records what the user said about how to work: short-term notes, and the
permanent preferences that the user gave three times (Rule 6.9).
`python3 tools/feedback.py summary` prints both.

`runs.jsonl` records every run before it starts, how it ended and what it cost (Rule 6.12).
`python3 tools/runs.py list` prints the runs, and the research map draws each one under its
step.

- The three files are append-only. A correction of an attempt is a new entry whose `supersedes` field holds the id
  of the earlier entry.
- `.gitattributes` sets `merge=union` for the three files, so entries from two branches merge
  without a conflict.
- `.memory/index.db` is an untracked SQLite index. `search` rebuilds it when the file
  changes.
- An entry is at most 4096 bytes. Logs and data stay where they are; the entry holds their
  path.

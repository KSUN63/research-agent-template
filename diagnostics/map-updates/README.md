# The research map updates itself

A user found the research map clear, but had to ask for each update. The pages were built only
when an agent ran the build command, and the rules asked for that at a few points.

`template/.claude/hooks/update_map.py` now builds both pages after each tool call that changed the
plan, a step record, an attempt or a run. At the end of a turn it asks the agent to publish the
pages when the project has a published map and the pages changed.

## What was tried

`try_map.py <generated project>` copies a project and goes through a short working session. After
each action it compares the page on disk with a page that is built at that moment. The hook is
started with the command from the project's own settings (2026-12-15, a generated project with a
plan of nine rows).

| After | Without the hook | With the hook |
| --- | --- | --- |
| A run is planned | behind | current (0.13 s), publish asked |
| The run starts | behind | current (0.13 s), publish asked |
| The run ends | behind | current (0.14 s), publish asked |
| The plan changes | behind | current (0.14 s), publish asked |
| A question is answered, and no file changes | behind, from the changes before | current (0.03 s), nothing asked |

The times are for one run of the hook on one laptop.

## Limits

- A hook cannot publish. It asks the agent, once for each version, and it cannot see whether the
  agent did.
- A published copy is updated at the end of a turn. During a long turn the agent publishes when a
  run starts or ends, which the rule asks for and no hook enforces.
- Not run: a real session that publishes the map after the hook asked.
- A change that the user makes outside Claude Code reaches the map with the next tool call or the
  next end of a turn.

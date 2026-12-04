#!/usr/bin/env python3
"""UserPromptSubmit: add the notes on what the user said before that this message mentions.

Non-blocking. When the message shares a word with the topic of a note in
``memory/feedback.jsonl``, the note is added to the context, so that the agent sees the
earlier answer before it replies (``memory-and-data.md`` 6.9). A message that matches no
note adds nothing.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import BadEvent, context, feedback_text, project_dir, read_event


def main() -> None:
    try:
        event = read_event()
    except BadEvent:
        return
    message = event.get("prompt")
    if not isinstance(message, str) or not message.strip():
        return
    text = feedback_text(project_dir(event), message)
    if text:
        context("UserPromptSubmit", text)


if __name__ == "__main__":
    main()

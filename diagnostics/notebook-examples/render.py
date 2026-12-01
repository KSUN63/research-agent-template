#!/usr/bin/env python3
"""Render notebook entries as one HTML page, the view that the /notebook skill would publish.

Prototype of plan step C3. The Markdown entries stay the source; this page is only a view of
them. Each notebook is a folder of entries written by ``notebook.py``. The page shows, per
notebook, the end goal, an index of entries with their verdicts, and each entry with its
summary open and its eight sections folded.

Run with ``uvx --with markdown python render.py <out.html> <label>=<entries_dir> ...``.
"""

from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import markdown

GENERATED = re.compile(r"<!-- generated:\w+ -->\n?|<!-- /generated -->\n?")
COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
VERDICT = re.compile(r"\| Verdict \| `(\w[\w ]*)` \|")
FIELD = re.compile(r"^\| (?P<k>[^|]+?) \| (?P<v>.+?) \|$", re.MULTILINE)
GENERATED_SECTIONS = {"1. Header", "2. Question and expectation"}


@dataclass(frozen=True)
class Entry:
    """One notebook entry, split into its sections."""

    slug: str
    title: str
    sections: list[tuple[str, str]]
    fields: dict[str, str]

    @classmethod
    def read(cls, path: Path, notebook: str) -> Entry:
        """Parse an entry file into its title, sections and header fields."""
        text = path.read_text()
        title = text.split("\n", 1)[0].lstrip("# ").strip()
        parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
        sections = [(parts[i].strip(), parts[i + 1]) for i in range(1, len(parts), 2)]
        fields = {m["k"]: m["v"] for m in FIELD.finditer(text)}
        return cls(f"{notebook}-{path.stem}", title, sections, fields)

    @property
    def verdict(self) -> str:
        """Return the verdict word from the header."""
        return self.fields.get("Verdict", "`not set`").strip("`")


class Page:
    """Build the HTML page from one or more notebooks."""

    MD = markdown.Markdown(extensions=["tables", "fenced_code", "sane_lists"])

    def __init__(self, notebooks: dict[str, Path]) -> None:
        self.notebooks = {label: sorted(folder.glob("[0-9]*.md")) for label, folder in notebooks.items()}

    def md(self, text: str) -> str:
        """Convert Markdown to HTML, dropping the generated-block markers and comments."""
        self.MD.reset()
        out = self.MD.convert(COMMENT.sub("", GENERATED.sub("", text)))
        return re.sub(r"<table>", '<div class="scroll"><table>', out).replace("</table>", "</table></div>")

    def entry(self, e: Entry) -> str:
        """Render one entry as an article."""
        summary = next((body for head, body in e.sections if head == "Summary"), "")
        folds = []
        for head, body in e.sections:
            if head == "Summary":
                continue
            tag = '<span class="tag">from the records</span>' if head in GENERATED_SECTIONS else ""
            folds.append(f'<details><summary><span>{html.escape(head)}</span>{tag}</summary><div class="prose">{self.md(body)}</div></details>')
        facts = "".join(
            f"<div><dt>{k}</dt><dd>{self.md(e.fields.get(k, '—')).removeprefix('<p>').removesuffix('</p>')}</dd></div>"
            for k in ("Approved", "Accepted", "Code version")
        )
        return f"""
<article id="{e.slug}" class="entry">
  <header class="entry-head">
    <span class="chip v-{e.verdict.replace(' ', '-')}">{e.verdict}</span>
    <h3>{html.escape(e.title)}</h3>
  </header>
  <dl class="facts">{facts}</dl>
  <div class="prose summary">{self.md(summary)}</div>
  {''.join(folds)}
</article>"""

    def notebook(self, label: str, paths: list[Path]) -> str:
        """Render one notebook: its end goal, its index and its entries."""
        entries = [Entry.read(p, label) for p in paths]
        goal = entries[0].fields.get("End goal", "") if entries else ""
        rows = "".join(
            f'<tr><td class="num">{e.title.split(":")[0].split()[-1]}</td><td><a href="#{e.slug}">{html.escape(e.title.split(":", 1)[-1].strip())}</a></td>'
            f'<td><span class="chip v-{e.verdict}">{e.verdict}</span></td></tr>'
            for e in entries
        )
        return f"""
<section class="notebook" id="{label}">
  <div class="goal"><span class="eyebrow">End goal</span><p>{html.escape(goal)}</p></div>
  <div class="scroll"><table class="index"><thead><tr><th>Step</th><th>What the step set out to show</th><th>Verdict</th></tr></thead><tbody>{rows}</tbody></table></div>
  {''.join(self.entry(e) for e in entries)}
</section>"""

    def render(self, template: str) -> str:
        """Fill the page template with every notebook."""
        tabs = "".join(f'<a class="tab" href="#{label}">{label.replace("-", " ")}</a>' for label in self.notebooks)
        body = "".join(self.notebook(label, paths) for label, paths in self.notebooks.items())
        return template.replace("{{TABS}}", tabs).replace("{{BODY}}", body)


def main() -> int:
    """Render the page."""
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    out = Path(sys.argv[1])
    notebooks = dict(arg.split("=", 1) for arg in sys.argv[2:])
    template = (Path(__file__).parent / "page.html").read_text()
    out.write_text(Page({k: Path(v) for k, v in notebooks.items()}).render(template))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

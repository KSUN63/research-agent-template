"""Convert British spellings in the prose of Markdown files to American spellings.

Code is left alone: fenced blocks, inline code spans, Jinja tags, URLs and link targets
keep their exact text, because commands, CLI values and paths must not change. Generated
blocks, between `<!-- generated:NAME -->` and `<!-- /generated -->`, are also left alone,
because they quote a step record word for word and a check compares them with it.

Usage:
    python3 diagnostics/american-english/spelling.py scan  [files...]   # report, change nothing
    python3 diagnostics/american-english/spelling.py apply [files...]   # rewrite the files
With no files, every tracked Markdown file of the repository is used.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

WORD_MAP: dict[str, str] = {
    "analyse": "analyze", "analysed": "analyzed", "analysing": "analyzing",
    "authorise": "authorize", "authorises": "authorizes", "authorised": "authorized",
    "authorisation": "authorization",
    "behaviour": "behavior", "behaviours": "behaviors", "behavioural": "behavioral",
    "centre": "center", "centres": "centers", "stereocentre": "stereocenter",
    "stereocentres": "stereocenters",
    "colour": "color", "colours": "colors", "coloured": "colored", "colouring": "coloring",
    "criticise": "criticize", "criticises": "criticizes", "criticised": "criticized",
    "customisation": "customization",
    "e-mail": "email", "e-mails": "emails",
    "equalled": "equaled",
    "grey": "gray",
    "initialisation": "initialization",
    "judgement": "judgment", "judgements": "judgments",
    "labelled": "labeled", "labelling": "labeling",
    "licence": "license", "licences": "licenses",
    "minimise": "minimize", "minimised": "minimized", "minimiser": "minimizer",
    "normalise": "normalize", "normalises": "normalizes", "normalised": "normalized",
    "normalisation": "normalization",
    "parallelise": "parallelize", "parallelised": "parallelized",
    "parametrise": "parametrize", "parametrises": "parametrizes", "parametrised": "parametrized",
    "reorganise": "reorganize", "reorganises": "reorganizes", "reorganisation": "reorganization",
    "summarise": "summarize", "summarises": "summarizes", "summarised": "summarized",
    "summarising": "summarizing",
    "towards": "toward",
}


class SpellingConverter:
    """Rewrites the British words of WORD_MAP in prose and reports each change."""

    _FENCE = re.compile(r"^\s*(```|~~~)")
    _GENERATED_OPEN = re.compile(r"^\s*<!-- generated:\w+ -->\s*$")
    _GENERATED_CLOSE = re.compile(r"^\s*<!-- /generated -->\s*$")
    _PROTECTED = re.compile(r"`[^`]*`|\{\{.*?\}\}|\{%.*?%\}|https?://\S+|\]\([^)]*\)")

    def __init__(self, word_map: dict[str, str]) -> None:
        """Build one pattern that matches every British word as a whole word."""
        if not word_map:
            raise ValueError("the word map is empty")
        self._map = {k.lower(): v for k, v in word_map.items()}
        words = sorted(self._map, key=len, reverse=True)
        self._word = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, words)) + r")(?!\w)", re.I)

    def convert_text(self, text: str) -> tuple[str, Counter]:
        """Return the converted text and a count of each British word that was replaced."""
        changes: Counter = Counter()
        out: list[str] = []
        in_fence = in_generated = False
        for line in text.splitlines(keepends=True):
            if self._FENCE.match(line):
                in_fence = not in_fence
            elif self._GENERATED_OPEN.match(line):
                in_generated = True
            elif self._GENERATED_CLOSE.match(line):
                in_generated = False
            elif not (in_fence or in_generated):
                line = self._convert_line(line, changes)
            out.append(line)
        return "".join(out), changes

    def _convert_line(self, line: str, changes: Counter) -> str:
        """Convert the prose between protected spans of one line."""
        parts: list[str] = []
        last = 0
        for span in self._PROTECTED.finditer(line):
            parts.append(self._convert_prose(line[last:span.start()], changes))
            parts.append(span.group(0))
            last = span.end()
        parts.append(self._convert_prose(line[last:], changes))
        return "".join(parts)

    def _convert_prose(self, prose: str, changes: Counter) -> str:
        def replace(match: re.Match) -> str:
            found = match.group(0)
            changes[found.lower()] += 1
            return self._match_case(found, self._map[found.lower()])

        return self._word.sub(replace, prose)

    @staticmethod
    def _match_case(found: str, american: str) -> str:
        """Keep the capitals of the original word: all capitals, a leading capital, or none."""
        if found.isupper():
            return american.upper()
        if found[0].isupper():
            return american[0].upper() + american[1:]
        return american


class MarkdownFiles:
    """The tracked Markdown files of the repository, or the files named on the command line."""

    def __init__(self, root: Path, names: list[str]) -> None:
        """Use the named files, or every tracked file whose name holds '.md'."""
        if not root.is_dir():
            raise FileNotFoundError(f"not a folder: {root}")
        self.root = root
        self.names = names or self._tracked()

    def _tracked(self) -> list[str]:
        listing = subprocess.run(["git", "ls-files"], cwd=self.root, capture_output=True, text=True, check=True)
        return [name for name in listing.stdout.splitlines() if ".md" in name]

    def paths(self) -> list[Path]:
        """Return the absolute paths, in a stable order."""
        return [self.root / name for name in sorted(self.names)]


def main(argv: list[str]) -> int:
    """Run 'scan' or 'apply' and print one line per changed file and a total per word."""
    if not argv or argv[0] not in ("scan", "apply"):
        print(__doc__)
        return 2
    root = Path(__file__).resolve().parents[2]
    converter = SpellingConverter(WORD_MAP)
    total: Counter = Counter()
    changed_files = 0
    for path in MarkdownFiles(root, argv[1:]).paths():
        new_text, changes = converter.convert_text(path.read_text())
        if not changes:
            continue
        changed_files += 1
        total.update(changes)
        print(f"{path.relative_to(root)}: {sum(changes.values())}")
        if argv[0] == "apply":
            path.write_text(new_text)
    for word, count in total.most_common():
        print(f"  {count:4d} {word} -> {WORD_MAP[word]}")
    print(f"{sum(total.values())} word(s) in {changed_files} file(s); mode {argv[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

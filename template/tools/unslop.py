#!/usr/bin/env python3
"""Find the habits of machine-written prose before a page is shown to a person.

An agent runs this check before a document, HTML page, Artifact or plan summary is shown to a
person or published (the ``/unslop`` skill). The check flags candidates and does not rewrite.
A finding is a place where a reader's judgement is needed, and it never blocks work. Text that
is already clear stays as it is, and a technical term of the field stays even when it is on a
list.

The rules are the ones that at least two independent sources share: plain-language guides
(GOV.UK, the US Federal Plain Language Guidelines), lists of AI-writing signs (Wikipedia,
"Signs of AI writing"), and the MIT-licensed checkers avoid-ai-writing, vale-ai-tells and
unslop. The word lists below are written for this tool and are not copied from them.

An ``error`` makes ``check`` exit 1, so that a script can see it; the plan map prints it as a
note and still builds. A ``warning`` is reported and needs a look.

Standard library only.

Usage
-----
``python3 tools/unslop.py check FILE...``
    Check Markdown, HTML or plain-text files. HTML is read as the text that a reader sees.
``python3 tools/unslop.py check --text "A sentence."``
    Check one string.
``python3 tools/unslop.py compare BEFORE AFTER``
    Check that a rewrite keeps every number, code span and link of the draft, then check the
    rewrite itself. Exit 1 when one is lost or the rewrite has an error.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

# Words and phrases that replace a claim with a gesture. Each one is an error.
GESTURES = (
    "delve", "delves", "delving", "tapestry", "leverage", "leverages", "leveraging",
    "supercharge", "turbocharge", "seamless",
    "seamlessly", "frictionless", "effortless", "holistic", "synergy", "synergies",
    "game-changing", "game changer", "transformative", "revolutionary", "cutting-edge",
    "best-in-class", "world-class", "paradigm shift", "testament to", "embark on",
    "unleash", "empower", "empowers", "elevate", "elevates", "harnessing",
    "realm", "a myriad of", "plethora", "meticulous", "meticulously", "intricate interplay",
    "multifaceted", "ever-evolving", "fast-paced world", "low-hanging fruit",
    "circle back", "touch base", "double-click on", "deep dive", "dive into", "dive deep",
    "moving forward", "going forward", "at the end of the day", "when all is said and done",
    "smoking gun", "north star", "boils down to",
)  # fmt: skip

# Openers and closers that delay or pad the point. Each one is an error.
PADDING = (
    r"in today'?s (?:rapidly )?(?:evolving|changing|fast-paced)",
    r"it is (?:important|worth) (?:to note|noting) that",
    r"it'?s (?:important|worth) (?:to note|noting) that",
    r"it should be noted that",
    r"needless to say",
    r"in conclusion,",
    r"i hope this helps",
    r"let me know if you (?:have|need)",
    r"as an ai\b",
    r"great question",
    r"\bcertainly!",
    r"the (?:honest|short) answer is",
    r"the key (?:distinction|insight|takeaway) (?:here )?is",
    r"the deeper point",
    r"here'?s the thing",
    r"let'?s (?:dive|unpack|break (?:it|this) down)",
)

# A denial set up to be answered: "not just X, but Y", "it's not X, it's Y". An error.
CONTRASTS = (
    r"\bnot (?:just|only|merely|simply) [^.;:!?]{1,80}?,? (?:but|it'?s|it is)\b",
    r"\bit'?s not [^.;:!?]{1,60}?[.;,] (?:it'?s|it is)\b",
    r"\bisn'?t (?:just |only )?[^.;:!?]{1,50}?[,;] it'?s\b",
)

# Words that weaken or inflate a claim without changing it. Each one is a warning.
FILLER = (
    "very", "really", "truly", "incredibly", "extremely", "deeply", "quite",
    "arguably", "basically", "essentially", "literally", "actually",
    "seemingly", "notably", "importantly", "crucially", "undoubtedly",
)  # fmt: skip

# Words that are fine alone and a sign of padding when several appear together.
CLUSTER = (
    "crucial", "pivotal", "vital", "robust", "comprehensive", "powerful",
    "foster", "enhance", "streamline", "navigate", "landscape", "ecosystem", "underscore",
    "underscores", "showcase", "showcases", "journey", "insights", "nuanced", "unlock",
    "unlocks", "harness",
)  # fmt: skip
CLUSTER_LIMIT = 3  # distinct cluster words within 200 words before a warning
LONG_SENTENCE = 40  # words; the writing-style rule takes 25 as a guide and 40 as the limit
WORD = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*")
# A sentence ends at . ! or ? (with any closing mark after it) before a capital or a digit, at
# a blank line, before a list item, at a table cell boundary and at a heading.
SENTENCE_END = re.compile(
    r"[.!?][*_)\"'\u2019\u201d\]]*\s+(?=[*_(\"'\u2018\u201c\[`]*[A-Z0-9])"
    r"|\n\s*\n|\n(?=\s*(?:[-*+]|\d+\.|#+)\s)|\s\|\s|^\||\|$",
    re.MULTILINE,
)
NUMBER = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?:e[-+]?\d+)?%?")
CODE = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"https?://[^\s)>\]]+")
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)  # metadata, not read as prose


class UnslopError(Exception):
    """A file cannot be read."""


@dataclass(frozen=True)
class Finding:
    """One place in a text where a reader's judgement is needed."""

    severity: str
    rule: str
    line: int
    excerpt: str

    def render(self, where: str) -> str:
        """Return the finding as one line of the report."""
        return f"{self.severity.upper()} {where}:{self.line} {self.rule}: {self.excerpt}"


class _VisibleText(HTMLParser):
    """Collect the text that a reader sees in an HTML page, keeping blocks apart."""

    SKIP = frozenset({"script", "style", "template", "noscript", "svg", "head"})
    BLOCK = frozenset({"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "div", "br"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self.hidden += 1
        elif tag in self.BLOCK:
            self.parts.append("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.hidden:
            self.hidden -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)

    def text(self) -> str:
        """Return the collected text."""
        return re.sub(r"\n{3,}", "\n\n", "".join(self.parts))


def _phrases(words: tuple[str, ...]) -> re.Pattern[str]:
    alternatives = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words)
    return re.compile(rf"(?<![\w-])(?:{alternatives})(?![\w-])", re.IGNORECASE)


class Checker:
    """The rules, applied to one text at a time."""

    gestures = _phrases(GESTURES)
    filler = _phrases(FILLER)
    cluster = _phrases(CLUSTER)
    padding = re.compile("|".join(PADDING), re.IGNORECASE)
    contrasts = re.compile("|".join(CONTRASTS), re.IGNORECASE)

    def check(self, text: str) -> list[Finding]:
        """Return every finding in *text*, errors first, each group in the order of the text."""
        prose = self._prose(text)
        findings = [
            *self._each(prose, self.gestures, "error", "a gesture instead of a claim"),
            *self._each(prose, self.padding, "error", "padding that delays the point"),
            *self._each(prose, self.contrasts, "error", "a denial set up to be answered"),
            *self._sentences(prose),
            *self._each(prose, self.filler, "warning", "a word that weakens or inflates"),
            *self._clusters(prose),
        ]
        order = {"error": 0, "warning": 1}
        return sorted(findings, key=lambda f: (order[f.severity], f.line))

    @staticmethod
    def _prose(text: str) -> str:
        """Blank out fenced code, inline code and links, keeping the line numbers."""
        text = re.sub(r"```.*?```", lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=re.S)
        text = CODE.sub(lambda m: " " * len(m[0]), text)
        return LINK.sub(lambda m: " " * len(m[0]), text)

    @staticmethod
    def _line(text: str, at: int) -> int:
        return text.count("\n", 0, at) + 1

    def _each(self, text: str, pattern: re.Pattern[str], severity: str, rule: str) -> list[Finding]:
        return [
            Finding(severity, rule, self._line(text, m.start()), " ".join(m[0].split()))
            for m in pattern.finditer(text)
        ]

    @staticmethod
    def _split(text: str) -> list[tuple[int, str]]:
        """Return each sentence of *text* with the offset where it starts."""
        pieces: list[tuple[int, str]] = []
        start = 0
        for end in SENTENCE_END.finditer(text):
            pieces.append((start, text[start : end.end()]))
            start = end.end()
        pieces.append((start, text[start:]))
        return [(at, piece) for at, piece in pieces if piece.strip()]

    def _sentences(self, text: str) -> list[Finding]:
        findings: list[Finding] = []
        for at, sentence in self._split(text):
            words = WORD.findall(sentence)
            line = self._line(text, at)
            if len(words) > LONG_SENTENCE:
                excerpt = " ".join(words[:12]) + " ..."
                rule = f"a sentence of {len(words)} words"
                findings.append(Finding("error", rule, line, excerpt))
            dashes = sentence.count("—") + len(re.findall(r"\s--\s", sentence))
            if dashes > 1:
                excerpt = " ".join(sentence.split())[:60]
                rule = f"{dashes} dashes in one sentence"
                findings.append(Finding("warning", rule, line, excerpt))
        return findings

    def _clusters(self, text: str) -> list[Finding]:
        findings: list[Finding] = []
        words = list(WORD.finditer(text))
        for start in range(0, len(words), 200):
            chunk = words[start : start + 200]
            span = text[chunk[0].start() : chunk[-1].end()]
            found = sorted({m[0].lower() for m in self.cluster.finditer(span)})
            if len(found) >= CLUSTER_LIMIT:
                line = self._line(text, chunk[0].start())
                rule = f"{len(found)} padding words within 200 words"
                findings.append(Finding("warning", rule, line, ", ".join(found)))
        return findings


class Document:
    """A file read as the text that its reader sees."""

    def __init__(self, path: Path) -> None:
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UnslopError(f"{path} cannot be read: {exc}") from exc
        self.path = path
        if path.suffix.lower() in {".html", ".htm"}:
            self.text = self._visible(raw)
        else:
            self.text = FRONT_MATTER.sub(lambda m: "\n" * m[0].count("\n"), raw)

    @staticmethod
    def _visible(raw: str) -> str:
        parser = _VisibleText()
        parser.feed(raw)
        return html.unescape(parser.text())


def preserved(before: str, after: str) -> list[str]:
    """Return each number, code span and link of *before* that *after* no longer holds."""
    lost: list[str] = []
    for kind, pattern in (("number", NUMBER), ("code span", CODE), ("link", LINK)):
        kept = {m[0] for m in pattern.finditer(after)}
        for item in dict.fromkeys(m[0] for m in pattern.finditer(before)):
            if item not in kept:
                lost.append(f"the {kind} {item}")
    return lost


def main(argv: list[str] | None = None) -> int:
    """Run the command line."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="report the findings in files or a string")
    check.add_argument("files", nargs="*", type=Path)
    check.add_argument("--text")
    compare = sub.add_parser("compare", help="check that a rewrite keeps the draft's facts")
    compare.add_argument("before", type=Path)
    compare.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    lost: list[str] = []
    try:
        if args.command == "compare":
            before, after = Document(args.before), Document(args.after)
            lost = preserved(before.text, after.text)
            for item in lost:
                print(f"LOST {args.after} no longer holds {item} from {args.before}")
            sources = [(str(args.after), after.text)]
        else:
            if not args.files and args.text is None:
                parser.error("give one or more files, or --text")
            sources = [(str(p), Document(p).text) for p in args.files]
            if args.text is not None:
                sources.append(("text", args.text))
    except UnslopError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2
    errors = warnings = 0
    checker = Checker()
    for where, text in sources:
        for finding in checker.check(text):
            print(finding.render(where))
            errors += finding.severity == "error"
            warnings += finding.severity == "warning"
    print(f"{errors} error(s), {warnings} warning(s), {len(lost)} lost fact(s)")
    return 1 if errors or lost else 0


if __name__ == "__main__":
    sys.exit(main())

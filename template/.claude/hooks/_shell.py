"""Read a shell command as the shell does, for the guards. Standard library only.

A guard has to know which part of a command is code and which part is text. A ``>`` inside a
quoted commit message writes nothing, and a ``>`` inside the quoted argument of ``bash -c`` does.
``parts`` returns every simple command of a text, also the ones inside ``$(...)``, backticks and
``<(...)``, with the quotes and the escapes taken away.

A quoted text is not trusted because it is quoted. The guards read it again as code, except
where it is known to be a message (``_messages``), because no list of the programs that run
their arguments can be complete. What this module cannot read raises :class:`ShellError`, and a
guard then judges the plain text, which refuses more.

.. note::
   A program can still build a command that nobody sees here, such as ``printf 'x \\x3e y' | sh``
   or a variable that holds the ``>``. The checks on the diff hold for every way of writing.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise

SHELLS = {"sh", "bash", "dash", "zsh", "ksh", "fish", "eval"}
BLANK = " \t"
BREAKS = " \t\n;&|<>()"
ANSI = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r"}
ANSI |= {"t": "\t", "v": "\v"}
ANSI_CODE = re.compile(r"x([0-9a-fA-F]{1,2})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})|([0-7]{1,3})")
MESSAGE_COMMANDS = ("commit", "tag", "merge")
MESSAGE_FLAG = re.compile(r"^(?:-[a-zA-Z]*m|--message)$")


class ShellError(ValueError):
    """The text cannot be read as shell code."""


@dataclass
class Word:
    """One word of a command, or the body of a here-document, without its quotes."""

    text: str = ""
    quoted: bool = False  # a quote or an escape took part in it
    expands: bool = False  # the shell puts a value or an output into it
    inner: list[Command] = field(default_factory=list)  # the commands of its substitutions


@dataclass
class Command:
    """One simple command, with the files that its redirects write and read."""

    words: list[Word] = field(default_factory=list)
    writes: list[Word] = field(default_factory=list)
    reads: list[Word] = field(default_factory=list)
    bodies: list[Word] = field(default_factory=list)


class _Reader:
    """A recursive reader of one text."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0

    def _here(self, mark: str) -> bool:
        return self.text.startswith(mark, self.at)

    def _take(self) -> str:
        if self.at >= len(self.text):
            raise ShellError("the text ends inside a quote or a substitution")
        self.at += 1
        return self.text[self.at - 1]

    def commands(self, nested: bool = False) -> list[Command]:
        """Return the commands up to the end, or up to the ``)`` that closes a substitution."""
        found = [Command()]
        waiting: list[tuple[Word, bool, Word]] = []  # the here-documents of this line
        depth = 0
        while self.at < len(self.text):
            char = self.text[self.at]
            if char in BLANK:
                self.at += 1
            elif self._here("\\\n"):
                self.at += 2
            elif char == "\n":
                self.at += 1
                for end, tabs, body in waiting:
                    self._body(end, tabs, body)
                waiting = []
                found.append(Command())
            elif char == "#":
                stop = self.text.find("\n", self.at)
                self.at = stop if stop >= 0 else len(self.text)
            elif self._here("<(") or self._here(">("):
                found[-1].words.append(self.word())
            elif char in "<>" or self._here("&>"):
                self._redirect(found[-1], waiting)
            elif char == ")" and nested and not depth:
                self.at += 1
                if waiting:
                    raise ShellError("a here-document has no body")
                return [c for c in found if c != Command()]
            elif char in ";&|()":
                depth += {"(": 1, ")": -1 if depth else 0}.get(char, 0)
                self.at += 1
                found.append(Command())
            else:
                word = self.word()
                if nested and word.text == "case":
                    raise ShellError("the patterns of a case hold a ')' that closes nothing")
                after = self.text[self.at : self.at + 1]
                number = word.text.isdigit() and not word.quoted and after in ("<", ">")
                if not number:  # as the 2 of 2>
                    found[-1].words.append(word)
        if nested or waiting:
            raise ShellError("a substitution or a here-document is not closed")
        return [c for c in found if c != Command()]

    def _redirect(self, command: Command, waiting: list[tuple[Word, bool, Word]]) -> None:
        marks = ("&>>", "&>", "<<<", "<<-", "<<", "<&", "<>", "<", ">>", ">|", ">&", ">")
        mark = next(m for m in marks if self._here(m))
        self.at += len(mark)
        while self._here(" ") or self._here("\t") or self._here("\\\n"):
            self.at += 2 if self._here("\\\n") else 1
        target = self.word()
        if mark in ("<<", "<<-"):
            body = Word()
            waiting.append((target, mark == "<<-", body))
            command.bodies.append(body)
        elif mark == "<<<":
            command.bodies.append(target)
        elif mark in ("<&", ">&") and re.fullmatch(r"\d*-?", target.text):
            pass  # a copy of a stream that is open already
        else:
            if mark in ("<", "<>", "<&"):
                command.reads.append(target)
            if mark != "<":
                command.writes.append(target)

    def _body(self, end: Word, tabs: bool, body: Word) -> None:
        """Read the lines of a here-document up to the line *end* into *body*."""
        lines = []
        while self.at < len(self.text):
            stop = self.text.find("\n", self.at)
            stop = stop if stop >= 0 else len(self.text)
            line = self.text[self.at : stop]
            self.at = min(stop + 1, len(self.text))
            line = line.lstrip("\t") if tabs else line
            if line == end.text:
                break
            lines.append(line)
        else:
            raise ShellError("a here-document is not closed")
        body.text = "\n".join(lines)
        if not end.quoted:
            read = _Reader(body.text).quotation(None)
            body.inner, body.expands = read.inner, read.expands

    def word(self) -> Word:
        """Return the word that starts here."""
        word, start = Word(), self.at
        while self.at < len(self.text):
            char = self.text[self.at]
            if self.at == start and (self._here("<(") or self._here(">(")):
                self.at += 2
                word.inner += self.commands(nested=True)
                word.expands = True
            elif char in BREAKS:
                break
            elif char == "\\":
                self.at += 1
                escaped = self._take()
                if escaped != "\n":
                    word.text += escaped
                    word.quoted = True
            elif char == "'":
                stop = self.text.find("'", self.at + 1)
                if stop < 0:
                    raise ShellError("a quote is not closed")
                word.text += self.text[self.at + 1 : stop]
                word.quoted = True
                self.at = stop + 1
            elif char == '"' or self._here('$"'):
                self.at += 1 if char == '"' else 2
                self._join(word, self.quotation('"'))
                word.quoted = True
            elif self._here("$'"):
                self.at += 2
                word.text += self._ansi()
                word.quoted = True
            elif char in "$`":
                self._join(word, self._expansion())
            else:
                word.text += char
                self.at += 1
        return word

    @staticmethod
    def _join(word: Word, more: Word) -> None:
        word.text += more.text
        word.inner += more.inner
        word.expands = word.expands or more.expands

    def quotation(self, end: str | None) -> Word:
        """Return the text up to the quote *end*, or to the end of the text without one."""
        word = Word()
        while end is not None or self.at < len(self.text):
            char = self._take()
            if char == end:
                return word
            if char == "\\" and self.text[self.at : self.at + 1] in ("$", "`", '"', "\\", "\n"):
                escaped = self._take()
                word.text += "" if escaped == "\n" else escaped
            elif char in "$`":
                self.at -= 1
                self._join(word, self._expansion())
            else:
                word.text += char
        return word

    def _expansion(self) -> Word:
        """Return what starts with ``$`` or a backtick, as it stands, with its commands."""
        start = self.at
        word = Word(expands=True)
        if self._take() == "`":
            code = ""
            while (char := self._take()) != "`":
                if char == "\\" and self.text[self.at : self.at + 1] in ("$", "`", "\\"):
                    char = self._take()
                code += char
            word.inner = _Reader(code).commands()
        elif self._here("("):
            self.at += 1
            word.inner = self.commands(nested=True)
        elif self._here("{"):
            self.at += 1
            while (char := self._take()) != "}":
                if char == "'":
                    raise ShellError("a single quote inside ${...} has two meanings")
                if char == "\\":
                    self._take()
                elif char == '"':
                    word.inner += self.quotation('"').inner
                elif char in "$`":
                    self.at -= 1
                    word.inner += self._expansion().inner
        word.text = self.text[start : self.at]
        return word

    def _ansi(self) -> str:
        """Return the text of ``$'...'``, in which an escape such as ``\\x3e`` is a character."""
        text = ""
        while (char := self._take()) != "'":
            if char != "\\":
                text += char
                continue
            code = ANSI_CODE.match(self.text, self.at)
            if code:
                self.at = code.end()
                octal = code.group(4)
                number = int(octal, 8) if octal else int(next(g for g in code.groups() if g), 16)
                if number > 0x10FFFF:
                    raise ShellError("an escape states no character")
                text += chr(number)
            else:
                escaped = self._take()
                text += ANSI.get(escaped, escaped)
        return text


@dataclass
class Part:
    """What a guard reads of one simple command, without the text that is only a message."""

    words: list[str]
    writes: list[str]
    reads: list[str]
    bodies: list[str]  # here-documents, which a program may run
    quoted: list[str]  # quoted text, which a program may run
    python: str = ""  # the Python code that it runs, when that code is all written out

    @property
    def runs_shell(self) -> bool:
        """Return whether a shell stands in the command, so that its arguments may be code."""
        return self.words[:1] in (["."], ["source"]) or any(
            word.rsplit("/", 1)[-1] in SHELLS for word in self.words
        )

    def names(self, text: str) -> bool:
        """Return whether a word, an input or a here-document of the command names *text*."""
        return any(text in word for word in [*self.words, *self.reads, *self.bodies])


def _messages(command: Command) -> tuple[set[int], bool]:
    """Return which words of *command* are a message, and whether its here-document is one.

    A message is stored and never run: the value of ``-m`` for ``git commit``, ``git tag`` and
    ``git merge``, and the words that ``tools/tickets.py`` writes into the plan.
    """
    words = [w.text for w in command.words]
    at = 3 if words[:2] == ["git", "-C"] else 1
    if words[:1] == ["git"] and words[at : at + 1] and words[at] in MESSAGE_COMMANDS:
        found = {i + 1 for i in range(at + 1, len(words)) if MESSAGE_FLAG.match(words[i])}
        found |= {i for i in range(at + 1, len(words)) if words[i].startswith("--message=")}
        stdin = any(w in ("-F-", "--file=-") for w in words)
        return found, stdin or any(
            pair in (("-F", "-"), ("--file", "-")) for pair in pairwise(words)
        )
    if words[:2] == ["python3", "tools/tickets.py"] and words[2:3] in (["ask"], ["answer"]):
        return {4}, False
    return set(), False


def _python(command: Command) -> str:
    """Return the Python code that *command* runs when no expansion takes part, or ``""``."""
    words = command.words
    texts = [w.text for w in words]
    for prefix in (["uv", "run", "--no-sync"], ["uv", "run"]):
        if texts[: len(prefix)] == prefix:
            words, texts = words[len(prefix) :], texts[len(prefix) :]
            break
    if texts[:1] not in (["python3"], ["python"]) or command.reads:
        return ""
    if texts[1:2] == ["-c"] and len(words) > 2 and not command.bodies:
        code = words[2]
    elif texts[1:] in ([], ["-"]) and len(command.bodies) == 1:
        code = command.bodies[0]
    else:
        return ""
    return "" if code.expands else code.text


def _flat(commands: list[Command], stored: bool, message: bool = False) -> Iterator[Part]:
    """Yield the commands inside *commands* and then each of them, as a guard reads them.

    *stored* says that a message can be left out. *message* says that the output of the
    commands becomes one, as in ``git commit -m "$(cat <<'EOF' ...)"``.
    """
    only_text = message and len(commands) == 1 and [w.text for w in commands[0].words] == ["cat"]
    for command in commands:
        told, body_told = _messages(command) if stored else (set(), False)
        for index, word in enumerate(command.words):
            yield from _flat(word.inner, stored, index in told)
        for word in [*command.writes, *command.reads, *command.bodies]:
            yield from _flat(word.inner, stored)
        words = [w for i, w in enumerate(command.words) if i not in told]
        texts = [w.text for w in words]
        quoted = [w.text for w in words if w.quoted]
        if quoted and (not stored or texts[0] in ("echo", "printf")):
            quoted.append(" ".join(texts))  # the words together may be the code of a shell
        yield Part(
            words=texts,
            writes=[w.text for w in command.writes],
            reads=[w.text for w in command.reads],
            bodies=[] if only_text or body_told else [w.text for w in command.bodies],
            quoted=quoted,
            python=_python(command),
        )


def parts(command: str) -> list[Part]:
    """Return each simple command of *command*, the innermost ones first.

    Raises
    ------
    ShellError
        The text is not shell code that this module can read.
    """
    try:
        found = _Reader(command).commands()
    except RecursionError as exc:
        raise ShellError("the text is nested too deeply") from exc
    shell = any(part.runs_shell for part in _flat(found, stored=False))
    # Beside a shell a message may be code after all, as in `git commit -m "..." | sh`.
    return list(_flat(found, stored=not shell))


# Python code that only reads. Whatever these lists do not hold counts as code that may write.
MODULES = {"csv", "json", "math", "pathlib", "statistics", "sys", "tomllib", "yaml"}
FUNCTIONS = {
    *("abs", "all", "any", "bool", "dict", "enumerate", "float", "int", "isinstance", "len"),
    *("list", "max", "min", "open", "print", "range", "repr", "round", "set", "sorted", "str"),
    *("sum", "tuple", "zip", "Path", "SystemExit"),
}
METHODS = {
    *("append", "endswith", "exists", "exit", "format", "get", "glob", "is_file", "items"),
    *("iterdir", "join", "keys", "loads", "dumps", "lower", "open", "read", "read_bytes"),
    *("read_text", "reader", "readline", "readlines", "DictReader", "rglob", "safe_load"),
    *("split", "splitlines", "startswith", "strip", "upper", "values", "Path"),
}
# Named one by one, because `statistics` also holds `reduce`, which would call `open`.
STATISTICS = {"fmean", "mean", "median", "pstdev", "pvariance", "quantiles", "stdev", "variance"}
VALUES = {"argv", "fieldnames", "inf", "name", "nan", "parent", "pi", "stem", "stdin", "suffix"}
KEYWORDS = {"encoding", "end", "errors", "indent", "key", "mode", "newline", "reverse", "sep"}
NODES = (
    *(ast.Module, ast.Import, ast.ImportFrom, ast.alias, ast.Assign, ast.AugAssign, ast.Expr),
    *(ast.For, ast.If, ast.With, ast.withitem, ast.Assert, ast.Raise, ast.Pass, ast.Continue),
    *(ast.Break, ast.Name, ast.Attribute, ast.Call, ast.keyword, ast.Constant, ast.JoinedStr),
    *(ast.FormattedValue, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice),
    *(ast.BinOp, ast.BoolOp, ast.UnaryOp, ast.Compare, ast.IfExp, ast.ListComp, ast.SetComp),
    *(ast.DictComp, ast.GeneratorExp, ast.comprehension, ast.expr_context, ast.operator),
    *(ast.boolop, ast.unaryop, ast.cmpop),
)


def only_reads(code: str) -> bool:
    """Return whether the Python *code* is sure to write no file and to start no program.

    Only what stands in the lists above passes, so a call, a module or a statement that nobody
    thought of counts as one that may write.
    """
    try:
        nodes = list(ast.walk(ast.parse(code)))
    except (SyntaxError, ValueError, RecursionError):
        return False
    if not code.strip() or not all(isinstance(node, NODES) for node in nodes):
        return False
    modules: dict[str, str] = {}
    for node in nodes:
        if isinstance(node, ast.Import):
            modules |= {alias.asname or alias.name: alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            names = [(alias.name, alias.asname) for alias in node.names]
            if node.module != "pathlib" or names != [("Path", None)]:
                return False
    stored = {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    if not set(modules.values()) <= MODULES or (stored | FUNCTIONS) & set(modules):
        return False
    if stored & FUNCTIONS:
        return False
    known = FUNCTIONS | stored | set(modules)
    called = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    return all(_reading_node(node, known, modules, called) for node in nodes)


def _reading_node(
    node: ast.AST, known: set[str], modules: dict[str, str], called: set[int]
) -> bool:
    if isinstance(node, ast.Name):
        return node.id in known
    if isinstance(node, ast.Attribute):
        return isinstance(node.ctx, ast.Load) and (id(node) in called or node.attr in VALUES)
    return not isinstance(node, ast.Call) or _reading_call(node, modules)


def _reading_call(call: ast.Call, modules: dict[str, str]) -> bool:
    """Return whether *call* is one of the calls that only read."""
    if any(k.arg not in KEYWORDS for k in call.keywords):
        return False
    func = call.func
    if isinstance(func, ast.Name):
        name, mode = func.id, call.args[1:2]
        allowed = name in FUNCTIONS
    elif isinstance(func, ast.Attribute):
        name, mode = func.attr, call.args[:1]
        base = modules.get(func.value.id, "") if isinstance(func.value, ast.Name) else ""
        loads = base in ("json", "tomllib") and name == "load"
        means = base == "statistics" and name in STATISTICS
        allowed = name in METHODS or loads or means or base == "math"
    else:
        return False
    if name != "open" or not allowed:
        return allowed
    mode = [*mode, *(k.value for k in call.keywords if k.arg == "mode")]
    return all(isinstance(m, ast.Constant) and m.value in ("r", "rt", "rb") for m in mode)

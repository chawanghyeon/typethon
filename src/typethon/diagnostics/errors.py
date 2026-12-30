import ast
import re
import warnings
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import Enum, StrEnum
from itertools import chain, count
from pathlib import Path
from symtable import symtable
from typing import Protocol, TypeVar

from typethon.diagnostics.call_tokens import argument_end, params_end
from typethon.diagnostics.codes import Code
from typethon.diagnostics.load_order import SCRIPT, loaded_by
from typethon.diagnostics.private_names import as_spelled, class_at, written_tree

Statement = TypeVar("Statement", bound=ast.stmt)


class InternalError(Exception):
    pass


class UsageError(ValueError):
    pass


@dataclass(frozen=True)
class Span:
    line: int
    col: int
    end_line: int
    end_col: int
    file: int | None = None


def within(inner: Span, outer: Span) -> bool:
    starts = (outer.line, outer.col) <= (inner.line, inner.col)
    return starts and (inner.end_line, inner.end_col) <= (outer.end_line, outer.end_col)


@dataclass(frozen=True)
class SourceFile:
    path: str
    text: str


LOST_TYPE = "a type that has an error"


class Applicability(StrEnum):
    SAFE = "safe"
    UNSAFE = "unsafe"
    DISPLAY = "display"


@dataclass(frozen=True)
class Note:
    span: Span
    message: str
    inherited: bool = False


class Types(Enum):
    UNUSED = "neither"
    FOUND = "writes a type read from the calls or the body"
    GUESSED = "read from the body, while a call passes a value of a type not known yet"
    WIDENED = "guessed a float, where a whole number may be given too"
    TRUSTED = "right only where the written types are"


class Fit(Enum):
    AS_GIVEN = "as given"
    AFTER_PARAMS = "after the parameters"
    LAST_ARGUMENT = "after the last argument"
    LINE_BEFORE = "a line before"
    LINE_AFTER = "a line after"
    WHOLE_LINES = "whole lines"


NEXT_LINE, INNER_LINE = "\0", "\0\0"


@dataclass(frozen=True)
class Edit:
    span: Span
    content: str
    fit: Fit = Fit.AS_GIVEN


@dataclass(frozen=True)
class Fix:
    message: str
    applicability: Applicability
    edits: tuple[Edit, ...]
    needs: tuple[tuple[str, str], ...] = ()
    instead: str = ""
    types: Types = Types.UNUSED
    copies: tuple[object, ...] = ()


LISTED = ", "
COPY = ("copy", "")
DEEP_COPY = re.compile(r"(?<![\w.])copy(?=\.deepcopy\()")
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
DEFINING = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
UNBINDING = (ast.alias, ast.keyword)
ANNOTATED = ": "
GIVES = " -> "
CONTRACT = ("inout[", "own[")
SAID_ONCE = (ANNOTATED, GIVES, *CONTRACT, "borrow[")
Placing = tuple[int, int, int, str]


@dataclass(frozen=True)
class FileTop:
    line: int = 1
    names: tuple[tuple[str, str, str], ...] = ()
    modules: tuple[tuple[str, str], ...] = ()
    text: str = ""
    lists: tuple[tuple[str, int, int], ...] = ()
    path: str = ""
    module: str = SCRIPT
    functions: frozenset[str] = frozenset()
    classes: frozenset[str] = frozenset()
    loads: frozenset[str] = frozenset()

    def spelling(self, module: str, name: str) -> str | None:
        held = dict(self.modules).get(module)
        if not name:
            return held
        given = [local for source, member, local in self.names if (source, member) == (module, name)]
        return given[-1] if given else None if held is None else f"{held}.{name}"


@dataclass(frozen=True)
class Diagnostic:
    code: Code
    message: str
    span: Span
    notes: tuple[Note, ...] = ()
    fix: Fix | None = None

    @property
    def inherited(self) -> bool:
        return any(n.inherited for n in self.notes)


class CompileError(Exception):
    def __init__(self, *diagnostics: Diagnostic, files: Sequence[SourceFile] = ()) -> None:
        super().__init__(*diagnostics)
        self.diagnostics = list(diagnostics)
        self.files = list(files)

    def __str__(self) -> str:
        return "\n".join(f"{d.span.line}:{d.span.col + 1}: error[{d.code}]: {d.message}" for d in self.diagnostics)

    def advised(self, fix: "Fix | None") -> "CompileError":
        return CompileError(*(replace(d, fix=d.fix or fix) for d in self.diagnostics), files=self.files)


INSIDE = "inside"
QUOTES = frozenset("'\"")
OPENS_TEXT = re.compile(r"\b(?:f|rf|fr)['\"]", re.IGNORECASE)
FILE_START = Span(1, 0, 1, 0)
LIBRARY_LINE = 1 << 24


def inside_library(node: ast.AST) -> bool:
    return getattr(node, "lineno", 0) < 0


WORD = re.compile(r"\w+")
PLAIN_WORD = re.compile(r"(?<![\w.])\w+\b(?!:)")
WALKING = "$w"
WALKED = re.compile(r"(?<=\w)\$w\$[0-9]+")


def reworded(words: re.Pattern[str], text: str, renames: dict[str, str]) -> str:
    return words.sub(lambda m: renames.get(m.group(), m.group()), text)


def restore(text: str, renames: dict[str, str]) -> str:
    text = WALKED.sub("", text)
    return reworded(WORD, text, renames) if renames else text


def placed_in(span: Span, home: int | None) -> Span:
    return span if span.file is not None or home is None else replace(span, file=home)


def in_file(edit: Edit, home: int | None, renames: dict[str, str]) -> Edit:
    return replace(edit, span=placed_in(edit.span, home), content=restore(edit.content, renames))


def top_of(tops: dict[int, FileTop], file: int | None) -> FileTop:
    return tops.get(-1 if file is None else file, FileTop())


def after_params(text: str, line: int, col: int) -> tuple[int, int]:
    place = params_end(text, (line, col))
    if place is None:
        raise InternalError("a function has no parameter list")
    return place


def last_argument(edit: Edit, text: str) -> Edit | None:
    span = edit.span
    found = argument_end(text, (span.line, span.col), (span.end_line, span.end_col))
    return None if found is None else Edit(Span(*found[0], *found[0], span.file), f"{found[1]}{edit.content}")


@dataclass(frozen=True)
class Spot:
    line: str
    before: str
    after: str
    text: str

    @property
    def margin(self) -> str:
        return self.line[: len(self.line) - len(self.line.lstrip())]

    @property
    def level(self) -> str:
        return "\t" if re.search(r"^ *\t", self.margin or self.text, re.MULTILINE) else "    "

    @property
    def follows(self) -> bool:
        return bool(self.before.strip())

    @property
    def inside(self) -> bool:
        head = self.before.rstrip()
        closed = "lambda" not in head and all(head.count(a) == head.count(b) for a, b in ("()", "[]", "{}"))
        return self.follows and not (closed and head.endswith((":", ";")))

    @property
    def gap(self) -> int:
        return len(self.after) - len(self.after.lstrip(" \t;"))

    @property
    def followed(self) -> bool:
        return self.after[self.gap :][:1] not in ("", "#")

    @property
    def own_margin(self) -> str | None:
        head = self.before.strip()
        if not head or head.endswith(":"):
            return f"{self.margin}{self.level if head else ''}"
        return self.margin if holds_simple(head) else None

    def written(self, content: str, margin: str | None = None) -> str:
        around = self.margin if margin is None else margin
        inner = content.replace(INNER_LINE, f"\n{around}{self.level}")
        return inner.replace(NEXT_LINE, f"\n{around}")


def holds_simple(text: str) -> bool:
    try:
        return not any(hasattr(statement, "body") for statement in ast.parse(text).body)
    except SyntaxError:
        return False


def spot_of(text: str, span: Span) -> Spot:
    lines = source_lines(text)
    if not text or span.end_line > len(lines):
        return Spot(" " * span.col, "", "", "")
    line, end = lines[span.line - 1], lines[span.end_line - 1].encode()[span.end_col :]
    before = line.encode()[: span.col].decode(errors="ignore")
    return Spot(line, before, end.decode(errors="ignore"), text)


def before_statement(edit: Edit, spot: Spot) -> Edit | None:
    line, col, file = edit.span.line, edit.span.col, edit.span.file
    if spot.follows:
        return Edit(Span(line, col, line, col, file), f"{edit.content.replace(NEXT_LINE, '; ')}; ")
    if re.match(r"\s*elif\b", spot.line):
        return None
    return Edit(Span(line, 0, line, 0, file), f"{spot.margin}{spot.written(edit.content)}\n")


def after_statement(edit: Edit, spot: Spot) -> Edit | None:
    line, col = edit.span.end_line, edit.span.end_col
    col += 0 if spot.follows or spot.followed else len(spot.after.encode())
    text = f"; {edit.content.replace(NEXT_LINE, '; ')}" if spot.follows else spot.written(f"{NEXT_LINE}{edit.content}")
    return Edit(Span(line, col, line, col, edit.span.file), text)


def whole_lines(edit: Edit, spot: Spot) -> Edit | None:
    span = edit.span
    if not spot.follows and not spot.followed:
        lines = Span(span.line, 0, span.end_line + 1, 0, span.file)
        return Edit(lines, f"{spot.written(edit.content)}\n" if edit.content else "")
    if edit.content:
        return None
    return Edit(replace(span, end_col=span.end_col + spot.gap), "") if spot.followed else Edit(span, "pass")


def on_own_lines(edit: Edit, spot: Spot, margin: str) -> Edit:
    span, text = edit.span, spot.written(edit.content, margin)
    if spot.follows:
        head = spot.before.rstrip().removesuffix(";")
        span, text = replace(span, col=len(head.encode())), f"\n{margin}{text}"
    if spot.followed:
        span, text = replace(span, end_col=span.end_col + spot.gap), f"{text}\n{margin}"
    return Edit(span, text)


def as_given(edit: Edit, spot: Spot) -> Edit | None:
    if INNER_LINE not in edit.content:
        return Edit(edit.span, spot.written(edit.content))
    margin = spot.own_margin
    return None if margin is None else on_own_lines(edit, spot, margin)


FITTED = {
    Fit.AS_GIVEN: as_given,
    Fit.LINE_BEFORE: before_statement,
    Fit.LINE_AFTER: after_statement,
    Fit.WHOLE_LINES: whole_lines,
}


def laid_out(edit: Edit, text: str) -> Edit | None:
    if edit.fit is Fit.AS_GIVEN and NEXT_LINE not in edit.content:
        return edit
    spot = spot_of(text, edit.span)
    beside = INNER_LINE in edit.content and (spot.follows or spot.followed)
    if spot.inside or (beside and edit.fit is not Fit.AS_GIVEN):
        return None
    return FITTED[edit.fit](edit, spot)


def settled_place(edit: Edit, tops: dict[int, FileTop]) -> Edit | None:
    if edit.span.line <= 0:
        return at_top(edit, tops)
    text = top_of(tops, edit.span.file).text
    if edit.fit is Fit.LAST_ARGUMENT:
        return last_argument(edit, text)
    if edit.fit is not Fit.AFTER_PARAMS:
        return laid_out(edit, text)
    line, col = after_params(text, edit.span.line, edit.span.col)
    return Edit(Span(line, col, line, col, edit.span.file), edit.content)


def texts_around(text: str, span: Span) -> list[str]:
    first, last = (span.line, span.col), (span.end_line, span.end_col)
    texts = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.JoinedStr)]
    held = [n for n in texts if (n.lineno, n.col_offset) < first and last < (n.end_lineno or 0, n.end_col_offset or 0)]
    return [ast.get_source_segment(text, n) or "" for n in held]


def quoted_apart(edit: Edit, tops: dict[int, FileTop]) -> Edit | None:
    text, content = top_of(tops, edit.span.file).text, edit.content
    lines = source_lines(text)[max(edit.span.line - 1, 0) : edit.span.end_line]
    if QUOTES.isdisjoint(content) or not any(map(OPENS_TEXT.search, lines)):
        return edit
    ends = {t[-1] for t in texts_around(text, edit.span) if t and t[-3:] != t[-1] * 3}
    if ends.isdisjoint(QUOTES.intersection(content)):
        return edit
    if QUOTES <= ends or QUOTES.issubset(content) or "\\" in content:
        return None
    used, other = ('"', "'") if '"' in content else ("'", '"')
    return replace(edit, content=content.replace(used, other))


def at_top(edit: Edit, tops: dict[int, FileTop]) -> Edit:
    if edit.span.line != 0:
        return edit
    line = top_of(tops, edit.span.file).line
    return replace(edit, span=replace(edit.span, line=line, end_line=line))


def import_line(module: str, name: str) -> str:
    return f"from {module} import {name}" if name else f"import {module}"


def import_for_types(top: FileTop, line: str, file: int | None) -> Edit:
    block = "if TYPE_CHECKING:"
    held = [i for i, text in enumerate(source_lines(top.text), 2) if text == block]
    asked = "" if top.spelling("typing", "TYPE_CHECKING") else "from typing import TYPE_CHECKING\n"
    at = held[0] if held else top.line
    return Edit(Span(at, 0, at, 0, file), f"    {line}\n" if held else f"{asked}\n{block}\n    {line}\n")


def import_edit(top: FileTop, module: str, name: str, file: int | None) -> Edit:
    ends = [(line, col) for listed, line, col in top.lists if listed == module and name]
    if ends:
        return Edit(Span(*ends[0], *ends[0], file), f"{LISTED}{name}")
    return Edit(Span(top.line, 0, top.line, 0, file), f"{import_line(module, name)}\n")


def import_edits(files: list[int | None], needs: Sequence[tuple[str, str]], tops: dict[int, FileTop]) -> list[Edit]:
    return [
        needed_import(tops, (module, name), file)
        for file in files
        for module, name in needs
        if top_of(tops, file).spelling(module, name) is None
    ]


def needed_import(tops: dict[int, FileTop], need: tuple[str, str], file: int | None) -> Edit:
    top = top_of(tops, file)
    if top.module in loaded_by(need[0], {t.module: t.loads for t in tops.values()}):
        return import_for_types(top, import_line(*need), file)
    for key in [key for key, t in tops.items() if t is top]:
        tops[key] = replace(top, loads=top.loads | {need[0]})
    return import_edit(top, *need, file)


def spelled(edit: Edit, needs: Sequence[tuple[str, str]], tops: dict[int, FileTop]) -> Edit:
    top = top_of(tops, edit.span.file)
    names = {name or module: top.spelling(module, name) or name or module for module, name in needs}
    return replace(edit, content=PLAIN_WORD.sub(lambda m: names.get(m.group(), m.group()), edit.content))


def bound_around(text: str, word: str, line: int) -> bool:
    tree = ast.parse(text)
    functions = [n for n in ast.walk(tree) if isinstance(n, FUNCTION)]
    around = [f for f in functions if f.lineno <= line <= (f.end_lineno or line)]
    inside = [n for f in around for n in ast.walk(f) if n is not f]
    apart = [n for s in tree.body for n in ([s] if isinstance(s, DEFINING) else ast.walk(s))]
    named = [vars(n).get("arg", vars(n).get("name")) for n in [*inside, *apart] if not isinstance(n, UNBINDING)]
    listed = [n for n in [*inside, *apart] if isinstance(n, ast.Import | ast.ImportFrom)]
    named += [a.asname or a.name for n in listed for a in n.names if isinstance(n, ast.ImportFrom) or a.name != COPY[0]]
    stored = [n.id for n in [*inside, *apart] if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)]
    return word in named or word in stored


def copying(edits: list[Edit], file: int | None, top: FileTop) -> list[Edit]:
    lines = [e.span.line for e in edits if DEEP_COPY.search(e.content)]
    if not lines:
        return edits
    held = [local for module, local in top.modules if module == COPY[0]]
    made = chain(["copy", "copy_module"], (f"copy_module_{k}" for k in count(2)))
    word = next(w for w in chain(held, made) if not any(bound_around(top.text, w, line) for line in lines))
    named = [replace(e, content=DEEP_COPY.sub(word, e.content)) for e in edits]
    line = import_line(*COPY) if word == COPY[0] else f"{import_line(*COPY)} as {word}"
    return named if word in held else [*named, Edit(Span(top.line, 0, top.line, 0, file), f"{line}\n")]


def with_imports(
    edits: list[Edit], home: int | None, needs: Sequence[tuple[str, str]], tops: dict[int, FileTop]
) -> list[Edit]:
    files = list(dict.fromkeys(e.span.file for e in edits)) or [home]
    if COPY not in needs or not any(DEEP_COPY.search(e.content) for e in edits):
        return [*edits, *import_edits(files, needs, tops)]
    parts = [(file, [e for e in edits if e.span.file == file]) for file in files]
    copied = [e for file, own in parts for e in copying(own, file, top_of(tops, file))]
    return [*copied, *import_edits(files, [need for need in needs if need != COPY], tops)]


@dataclass(frozen=True)
class Mark:
    found: int
    broken: frozenset[ast.AST]
    raised: bool


class StartOver(Exception):
    pass


class Keeper(Protocol):
    def drop_failed(self) -> None: ...

    def keep_bodies(self) -> None: ...

    def silences(self, d: Diagnostic) -> bool: ...

    def survivors(self, nodes: Sequence[ast.stmt]) -> list[ast.stmt]: ...


def agreed(found: list[Diagnostic]) -> list[Diagnostic]:
    written = [e for d in found if d.fix is not None and not d.fix.instead for e in d.fix.edits]
    taken = {e.span: e.content for e in written if e.content.startswith(CONTRACT)}

    def differs(e: Edit) -> bool:
        return e.content.startswith(CONTRACT) and taken.get(e.span, e.content) != e.content

    return [
        replace(d, fix=help_only(d.fix.instead)) if d.fix and d.fix.instead and any(map(differs, d.fix.edits)) else d
        for d in found
    ]


class Diagnostics:
    def __init__(self) -> None:
        self.found: list[Diagnostic] = []
        self.broken: set[ast.AST] = set()
        self.hurt: set[ast.AST] = set()
        self.refused: set[str] = set()
        self.gone: set[str] = set()
        self.standing: set[str] = set()
        self.members: set[str] = set()
        self.stopped: set[Span] = set()
        self.bodies: set[Span] = set()
        self.mended: set[Span] = set()
        self.keeper: Keeper | None = None
        self.covered: set[Span] = set()
        self.woven = False
        self.served = False
        self.raised = False
        self.shown: dict[str, str] = {}
        self.forms: dict[str, str] = {}
        self.library_at = FILE_START
        self.files: list[SourceFile] = []
        self.renames: dict[str, str] = {}
        self.tops: dict[int, FileTop] = {}
        self.homes: dict[str, str] = {}
        self.origins: dict[str, str] = {}
        self.sources: dict[str, str] = {}
        self.inner: dict[str, Callable[[], str | None]] = {}
        self.modules: frozenset[str] = frozenset()

    def spelled_twice(self) -> dict[str, str]:
        return {name: self.shown[name] for name in self.renames.values() if name in self.shown}

    def spelled_at(self, span: Span, text: str) -> str:
        return as_spelled(text, class_at(top_of(self.tops, span.file).text, span.line))

    def said(self, span: Span, text: str) -> str:
        return self.spelled_at(span, restore(reworded(WORD, text, self.spelled_twice()), self.renames))

    def settled_fix(self, fix: Fix, at: Span) -> Fix:
        message, instead = (self.said(at, text) for text in (fix.message, fix.instead))
        placed = [in_file(e, at.file, self.renames) for e in fix.edits]
        placed = [replace(e, content=self.spelled_at(e.span, e.content)) for e in placed]
        settled = [settled_place(e, self.tops) for e in placed]
        apart = [quoted_apart(spelled(e, fix.needs, self.tops), self.tops) for e in settled if e is not None]
        edits = [e for e in apart if e is not None]
        if len(edits) < len(settled):
            return help_only(message)
        edits = with_imports(edits, at.file, fix.needs, self.tops)
        return replace(fix, message=message, edits=tuple(edits), needs=(), instead=instead)

    def anchored(self, d: Diagnostic, file: int | None) -> Diagnostic:
        at = placed_in(d.span, file)
        placed = [replace(n, span=placed_in(n.span, at.file)) for n in d.notes]
        notes = tuple(replace(n, message=self.said(n.span, n.message)) for n in placed)
        fix = None if d.fix is None else self.settled_fix(d.fix, at)
        return Diagnostic(d.code, self.said(at, d.message), at, notes, fix)

    def text_at(self, node: ast.AST) -> str:
        return self.top_at(node).text

    def top_at(self, node: ast.AST) -> FileTop:
        return top_of(self.tops, getattr(node, "file", None))

    def written_nodes(self) -> list[ast.AST]:
        return [n for top in self.tops.values() for n in ast.walk(written_tree(top.text))]

    def entry(self) -> str:
        return Path(self.tops[-1].path or "main.py").stem

    def words_on(self, span: Span) -> set[str]:
        lines = top_of(self.tops, span.file).text.split("\n")
        return {word for line in lines[span.line - 1 : span.end_line] for word in WORD.findall(line)}

    def record(
        self, e: CompileError, node: ast.AST | None = None, note: Note | None = None, file: int | None = None
    ) -> None:
        noted = [replace(d, notes=(*d.notes, note)) for d in e.diagnostics] if note else e.diagnostics
        noted = [d for d in (self.anchored(d, file) for d in noted) if not self.silenced(d)]
        seen = {(d.code, d.message, d.span) for d in self.found}
        self.found += [d for d in noted if (d.code, d.message, d.span) not in seen]
        if e.diagnostics and node is not None:
            self.bodies |= {self.outside_library(d).span for d in noted}
        self.raised = self.raised or bool(noted)
        if node is not None:
            self.broken.add(node)

    def record_kept(self, e: CompileError) -> None:
        known = len(self.found)
        self.record(e)
        self.bodies |= {self.outside_library(d).span for d in self.found[known:]}

    def record_signature(self, e: CompileError, node: ast.AST) -> None:
        self.record_kept(e)
        self.hurt.add(node)

    @contextmanager
    def within(self, node: ast.AST | None = None, note: Note | None = None, file: int | None = None) -> Generator[None]:
        try:
            yield
        except CompileError as e:
            known = len(self.found)
            self.record(e, node, note, file)
            self.stopped |= {self.outside_library(d).span for d in self.found[known:]}

    @contextmanager
    def defining(self, name: str) -> Generator[None]:
        with self.within():
            yield
            return
        self.refused.add(name)

    def silenced(self, d: Diagnostic) -> bool:
        if LOST_TYPE in d.message or d.span in self.covered:
            return True
        return self.keeper is not None and self.keeper.silences(self.outside_library(d))

    def drop_failed(self) -> None:
        if not self.raised:
            return
        if self.keeper is None:
            raise self.failure()
        self.raised = False
        self.keeper.drop_failed()

    def keep_bodies(self) -> None:
        if self.keeper is not None:
            self.keeper.keep_bodies()

    def survivors(self, nodes: Sequence[ast.stmt]) -> list[ast.stmt]:
        return list(nodes) if self.keeper is None else self.keeper.survivors(nodes)

    def settle(self, tree: ast.Module) -> None:
        self.drop_failed()
        tree.body = self.survivors(tree.body)

    def settled(self, tree: ast.Module, nodes: list[Statement]) -> list[Statement]:
        self.settle(tree)
        return [node for node in nodes if node in tree.body]

    def settle_after(self, known: int, tree: ast.Module) -> None:
        if len(self.found) > known:
            self.settle(tree)

    def unresolved(self, node: ast.AST, message: str, fix: Fix | None = None) -> None:
        self.record(error_at(node, Code.UNRESOLVED_IMPORT, message, fix))

    def unsupported(self, node: ast.AST, message: str, advice: str) -> None:
        with self.within():
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only(advice))

    def forget(self, followers: list[Diagnostic]) -> None:
        gone = {(d.code, d.span) for d in followers}
        left = [d for d in self.found if self.outside_library(d) not in followers]
        self.found = [d for d in left if not d.inherited or (d.code, d.span) not in gone]

    def mark(self) -> Mark:
        return Mark(len(self.found), frozenset(self.broken), self.raised)

    def undo(self, mark: Mark) -> None:
        del self.found[mark.found :]
        self.broken &= mark.broken
        self.raised = mark.raised

    def failure(self) -> CompileError:
        order = sorted(self.localized(), key=lambda d: (-file_slot(d.span), d.span.line, d.span.col))
        texts = [f.text for f in self.files] or [top_of(self.tops, None).text]
        return CompileError(*readable(texts, agreed(order)), files=self.files)

    def abort_if_errors(self) -> None:
        if self.raised:
            raise self.failure()

    def finish(self) -> None:
        if self.found:
            raise self.failure()

    def localized(self) -> list[Diagnostic]:
        seen: set[tuple[Code, str, Span]] = set()
        out: list[Diagnostic] = []
        written = {(d.code, d.span) for d in self.found if not d.inherited}
        for d in [self.outside_library(d) for d in self.found if not d.inherited or (d.code, d.span) not in written]:
            if (d.code, d.message, d.span) not in seen:
                seen.add((d.code, d.message, d.span))
                out.append(d)
        return out

    def outside_library(self, d: Diagnostic) -> Diagnostic:
        places = [d.span, *(n.span for n in d.notes)]
        if not self.shown and all(span.line >= 0 for span in places):
            return d
        message = self.show(d.message)
        notes = tuple(replace(n, message=self.show(n.message)) for n in d.notes if n.span.line >= 0)
        fix = d.fix
        if fix is not None:
            unseen = any(e.span.line < 0 for e in fix.edits)
            edits = tuple(replace(e, content=self.show(e.content)) for e in fix.edits)
            fix = None if unseen else replace(fix, message=self.show(fix.message), edits=edits)
        if d.span.line >= 0:
            return Diagnostic(d.code, message, d.span, notes, fix)
        if notes:
            held = d.code is Code.MOVE_OUT_OF_BORROW
            message, fix = (HELD_ITEM, help_only(LOOP_INSTEAD)) if held else (message, None)
            return Diagnostic(d.code, f"{message} ({notes[-1].message})", notes[-1].span, notes[:-1], fix)
        return Diagnostic(d.code, message, self.library_at)

    def show(self, text: str) -> str:
        names = sorted(self.shown.keys() - self.spelled_twice().keys(), key=len, reverse=True)
        if not names:
            return text
        pattern = "|".join(map(re.escape, names))
        whole = with_arguments(text, self.forms)
        return re.sub(rf"(?<![\w.])({pattern})(?!\w)", lambda m: self.shown[m.group(1)], whole)


def closing(text: str, start: int) -> int:
    depth = 0
    for i in range(start, len(text)):
        depth += (text[i] == "[") - (text[i] == "]")
        if depth == 0:
            return i
    return len(text)


def arguments_in(text: str, opens: str = "[", closes: str = "]") -> list[str]:
    depth, parts = 0, [""]
    for c in text:
        depth += (c in opens) - (c in closes)
        if c == "," and depth == 0:
            parts.append("")
        else:
            parts[-1] += c
    return [part.strip() for part in parts]


def with_arguments(text: str, forms: dict[str, str]) -> str:
    for name, form in forms.items():
        while (start := text.find(f"{name}[")) >= 0:
            end = closing(text, start + len(name))
            held = arguments_in(text[start + len(name) + 1 : end])
            text = f"{text[:start]}{form.format(*held)}{text[end + 1 :]}"
    return text


HELD_ITEM = "an object that a list still holds has one owner, so this call cannot hand it out"
LOOP_INSTEAD = "loop over the list itself, and do in the loop what this call does"
MADE_NAME = re.compile(r"\$[a-z]*\$?[0-9]+")


def made_names(d: Diagnostic, source: str) -> list[str]:
    texts = [d.message, *(n.message for n in d.notes)]
    if d.fix is not None:
        texts += [d.fix.message, *(e.content for e in d.fix.edits)]
    return [name for text in texts for name in MADE_NAME.findall(text) if name not in source]


@contextmanager
def written_names_only(source: str) -> Generator[None]:
    try:
        yield
    except CompileError as e:
        texts = source + "".join(f.text for f in e.files)
        made = [name for d in e.diagnostics for name in made_names(d, texts)]
        if made:
            raise InternalError(f"an error names `{made[0]}`, which the compiler made, not the program:\n{e}") from e
        raise


def span_of(node: ast.AST) -> Span:
    line = getattr(node, "lineno", 0)
    col = max(getattr(node, "col_offset", 0), 0)
    end_line = getattr(node, "end_lineno", None) or line
    end_col = getattr(node, "end_col_offset", None)
    return Span(line, col, end_line, col if end_col is None else end_col, getattr(node, "file", None))


def error_in(
    span: Span, code: Code, message: str, notes: tuple[Note, ...] = (), fix: Fix | None = None
) -> CompileError:
    return CompileError(Diagnostic(code, message, span, notes, fix))


def error_at(node: ast.AST, code: Code, message: str, fix: Fix | None = None) -> CompileError:
    return error_in(span_of(node), code, message, (), fix)


def import_fix(module: str, name: str = "") -> Fix:
    return Fix(f"add `{import_line(module, name)}`", Applicability.SAFE, (), ((module, name),))


def help_only(message: str) -> Fix:
    return Fix(message, Applicability.DISPLAY, ())


def inserted(line: int, text: str, col: int = 0) -> Edit:
    return Edit(Span(line, col, line, col), text)


def written_result(node: ast.AST, text: str) -> Edit:
    return Edit(span_of(node), f"{GIVES}{text}", Fit.AFTER_PARAMS)


def written_before(node: ast.AST, text: str) -> Edit:
    span = span_of(node)
    return Edit(Span(span.line, span.col, span.line, span.col, span.file), text)


def written_after(node: ast.AST, text: str) -> Edit:
    span = span_of(node)
    return Edit(Span(span.end_line, span.end_col, span.end_line, span.end_col, span.file), text)


def argument_added(call: ast.Call, text: str) -> Edit:
    return Edit(span_of(call), text, Fit.LAST_ARGUMENT)


def in_quotes(text: str) -> str:
    return f"'{text}'" if '"' in text else f'"{text}"'


def replaced(node: ast.AST, text: str) -> Edit:
    around: tuple[str, str] | None = vars(node).get(INSIDE)
    return Edit(span_of(node), text if around is None else in_quotes(text.join(around)))


def whole_statement(node: ast.AST) -> Span:
    span = span_of(node)
    return replace(span, line=min([span.line, *(d.lineno for d in getattr(node, "decorator_list", []))]))


def line_before(node: ast.AST, text: str) -> Edit:
    return Edit(whole_statement(node), text, Fit.LINE_BEFORE)


def line_after(node: ast.AST, text: str) -> Edit:
    return Edit(whole_statement(node), text, Fit.LINE_AFTER)


def lines_replaced(node: ast.AST, text: str) -> Edit:
    return Edit(whole_statement(node), text, Fit.WHOLE_LINES)


def deleted_lines(node: ast.AST) -> Edit:
    return lines_replaced(node, "")


def of_file(edit: Edit, file: int | None) -> Edit:
    return replace(edit, span=replace(edit.span, file=file))


def already_named(node: ast.AST, name: str, kind: str, fix: Fix | None = None) -> CompileError:
    advice = fix or help_only(f"choose another {kind} name")
    return error_at(node, Code.NAME_CONFLICT, f"`{name}` is already a name", advice)


def readonly_value(name: str, verb: str) -> str:
    return f"`{name}` is a module-level value built once before `main()` runs and is read-only, so it cannot be {verb}"


def readonly_fix(name: str) -> Fix:
    return help_only(f"pass `{name}` to the function as an `inout[...]` parameter, or keep it in an object")


def syntax_span(source: str, e: SyntaxError) -> Span:
    lines = source_lines(source)
    line = e.lineno or 1
    end_line = e.end_lineno or line
    start = e.offset or 1
    end = e.end_offset if e.end_offset and e.end_offset > 0 else start
    return Span(line, byte_column(lines, line, start), end_line, byte_column(lines, end_line, end))


def source_lines(source: str) -> list[str]:
    return re.split(r"\r\n|\r|\n", source)


def byte_column(lines: list[str], line: int, column: int) -> int:
    if not 1 <= line <= len(lines):
        return column - 1
    return len(lines[line - 1][: column - 1].encode())


def file_slot(span: Span) -> int:
    return -1 if span.file is None else span.file


def position(source: str, starts: list[int], line: int, col: int) -> int:
    if line > len(starts):
        return len(source)
    end = starts[line] if line < len(starts) else len(source)
    text = source[starts[line - 1] : end]
    return starts[line - 1] + len(text.encode()[:col].decode(errors="ignore"))


def overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def repeats_once(content: str) -> bool:
    return content.endswith(("\n", "; ")) or content.startswith((LISTED, ANNOTATED, GIVES))


def clashes(a: Placing, b: Placing) -> bool:
    both = a[:3] == b[:3] and a[3].startswith(SAID_ONCE) and b[3].startswith(SAID_ONCE)
    return (a[0] == b[0] and overlaps(a[1:3], b[1:3])) or (both and not (a == b and repeats_once(a[3])))


def edit_range(texts: list[str], starts: list[list[int]], edit: Edit) -> Placing:
    slot, span = file_slot(edit.span), edit.span
    begin = position(texts[slot], starts[slot], span.line, span.col)
    return slot, begin, position(texts[slot], starts[slot], span.end_line, span.end_col), edit.content


def fixable(d: Diagnostic, unsafe: bool) -> bool:
    allowed = {Applicability.SAFE, Applicability.UNSAFE} if unsafe else {Applicability.SAFE}
    return d.fix is not None and d.fix.applicability in allowed and bool(d.fix.edits)


def fitting(
    texts: list[str], diagnostics: list[Diagnostic], unsafe: bool
) -> tuple[list[Placing], list[Diagnostic], list[Diagnostic]]:
    starts = [[0, *(m.end() for m in re.finditer(r"\r\n|\r|\n", text))] for text in texts]
    taken, used, left = list[Placing](), list[Diagnostic](), list[Diagnostic]()
    made: set[frozenset[Placing]] = set()
    for d in diagnostics:
        if d.fix is None or not fixable(d, unsafe):
            continue
        ranges = [edit_range(texts, starts, e) for e in d.fix.edits]
        if frozenset(ranges) in made:
            used.append(d)
            continue
        if any(clashes(r, t) for r in ranges for t in taken):
            left.append(d)
            continue
        taken += [r for r in ranges if r not in taken or not repeats_once(r[3])]
        made.add(frozenset(ranges))
        used.append(d)
    return taken, used, left


def comes_first(content: str) -> bool:
    return content.startswith("from __future__ ")


def with_edits(texts: list[str], taken: list[Placing]) -> list[str]:
    out = list(texts)
    order = sorted(enumerate(taken), key=lambda r: (*r[1][1:3], not comes_first(r[1][3]), r[0]), reverse=True)
    for _, (slot, start, end, content) in order:
        out[slot] = out[slot][:start] + content + out[slot][end:]
    return out


def can_be_read(text: str) -> bool:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            symtable(text, "fix", "exec")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return False
    return True


def breaks(texts: list[str], fixed: list[str]) -> bool:
    changed = [(old, new) for old, new in zip(texts, fixed, strict=True) if old != new]
    return any(not can_be_read(new) and can_be_read(old) for old, new in changed)


def break_together(texts: list[str], used: list[Diagnostic], unsafe: bool) -> bool:
    return breaks(texts, with_edits(texts, fitting(texts, used, unsafe)[0]))


def breaking_alone(texts: list[str], used: list[Diagnostic]) -> list[Diagnostic]:
    if not break_together(texts, used, True):
        return []
    if len(used) == 1:
        return used
    half = len(used) // 2
    return [*breaking_alone(texts, used[:half]), *breaking_alone(texts, used[half:])]


def breaking(texts: list[str], diagnostics: list[Diagnostic]) -> list[Diagnostic]:
    each: dict[tuple[Edit, ...], Diagnostic] = {}
    for d in diagnostics:
        if d.fix is not None:
            each.setdefault(d.fix.edits, d)
    found, left = list[Diagnostic](), list(each.values())
    while left:
        _, used, left = fitting(texts, left, True)
        found += breaking_alone(texts, used)
    return found


def readable(texts: list[str], diagnostics: list[Diagnostic]) -> list[Diagnostic]:
    refused = {d.fix.edits for d in breaking(texts, diagnostics) if d.fix is not None} if texts[-1] else set()
    return [
        replace(d, fix=help_only(d.fix.message)) if d.fix is not None and d.fix.edits in refused else d
        for d in diagnostics
    ]


def fitting_together(texts: list[str], used: list[Diagnostic], unsafe: bool) -> list[Diagnostic]:
    if len(used) < 2 or not break_together(texts, used, unsafe):
        return used
    half = len(used) // 2
    first = fitting_together(texts, used[:half], unsafe)
    both = [*first, *fitting_together(texts, used[half:], unsafe)]
    return first if break_together(texts, both, unsafe) else both


def apply_fixes_to(texts: list[str], diagnostics: list[Diagnostic], unsafe: bool) -> tuple[list[str], int]:
    used = fitting_together(texts, fitting(texts, diagnostics, unsafe)[1], unsafe)
    return with_edits(texts, fitting(texts, used, unsafe)[0]), len(used)

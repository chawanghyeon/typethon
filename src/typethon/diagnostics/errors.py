import ast
import json
import re
import unicodedata
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from io import StringIO
from os.path import abspath
from pathlib import Path
from tokenize import OP, generate_tokens
from typing import Protocol, TypeVar

from typethon.diagnostics.codes import Code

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


@dataclass(frozen=True)
class Edit:
    span: Span
    content: str
    after_params: bool = False


@dataclass(frozen=True)
class Fix:
    message: str
    applicability: Applicability
    edits: tuple[Edit, ...]
    needs: tuple[tuple[str, str], ...] = ()
    instead: str = ""


LISTED = ", "
ANNOTATED = ": "
GIVES = " -> "
CONTRACT = ("inout[", "own[")


@dataclass(frozen=True)
class FileTop:
    line: int = 1
    names: tuple[tuple[str, str, str], ...] = ()
    modules: tuple[tuple[str, str], ...] = ()
    text: str = ""
    lists: tuple[tuple[str, int, int], ...] = ()
    path: str = ""
    module: str = "__main__"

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


FILE_START = Span(1, 0, 1, 0)
LIBRARY_LINE = 1 << 24
OPENING, CLOSING = ("(", "[", "{"), (")", "]", "}")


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
    rest = text.encode().splitlines(keepends=True)[line - 1 :]
    rest[0] = b" " * col + rest[0][col:]
    depth = 0
    for token in generate_tokens(StringIO(b"".join(rest).decode()).readline):
        depth += (token.string in OPENING) - (token.string in CLOSING) if token.type == OP else 0
        if token.type == OP and token.string == ")" and depth == 0:
            return line + token.end[0] - 1, len(token.line[: token.end[1]].encode())
    raise InternalError("a function has no parameter list")


def settled_place(edit: Edit, tops: dict[int, FileTop]) -> Edit:
    if not edit.after_params or edit.span.line <= 0:
        return at_top(edit, tops)
    line, col = after_params(top_of(tops, edit.span.file).text, edit.span.line, edit.span.col)
    return Edit(Span(line, col, line, col, edit.span.file), edit.content)


def at_top(edit: Edit, tops: dict[int, FileTop]) -> Edit:
    if edit.span.line != 0:
        return edit
    line = top_of(tops, edit.span.file).line
    return replace(edit, span=replace(edit.span, line=line, end_line=line))


def import_line(module: str, name: str) -> str:
    return f"from {module} import {name}" if name else f"import {module}"


def import_edit(top: FileTop, module: str, name: str, file: int | None) -> Edit:
    ends = [(line, col) for listed, line, col in top.lists if listed == module and name]
    if ends:
        return Edit(Span(*ends[0], *ends[0], file), f"{LISTED}{name}")
    return Edit(Span(top.line, 0, top.line, 0, file), f"{import_line(module, name)}\n")


def import_edits(files: list[int | None], needs: Sequence[tuple[str, str]], tops: dict[int, FileTop]) -> list[Edit]:
    return [
        import_edit(top, module, name, file)
        for file in files
        for top in [top_of(tops, file)]
        for module, name in needs
        if top.spelling(module, name) is None
    ]


def spelled(edit: Edit, needs: Sequence[tuple[str, str]], tops: dict[int, FileTop]) -> Edit:
    top = top_of(tops, edit.span.file)
    names = {name or module: top.spelling(module, name) or name or module for module, name in needs}
    return replace(edit, content=PLAIN_WORD.sub(lambda m: names.get(m.group(), m.group()), edit.content))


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
        self.modules: frozenset[str] = frozenset()

    def spelled_twice(self) -> dict[str, str]:
        return {name: self.shown[name] for name in self.renames.values() if name in self.shown}

    def said(self, text: str) -> str:
        return restore(reworded(WORD, text, self.spelled_twice()), self.renames)

    def anchored(self, d: Diagnostic, file: int | None) -> Diagnostic:
        home = d.span.file if d.span.file is not None else file
        notes = tuple(replace(n, span=placed_in(n.span, home), message=self.said(n.message)) for n in d.notes)
        fix = d.fix
        if fix is not None:
            edits = [settled_place(in_file(e, home, self.renames), self.tops) for e in fix.edits]
            edits = [spelled(e, fix.needs, self.tops) for e in edits]
            edits += import_edits(list(dict.fromkeys(e.span.file for e in edits)) or [home], fix.needs, self.tops)
            message, instead = (self.said(text) for text in (fix.message, fix.instead))
            fix = Fix(message, fix.applicability, tuple(edits), instead=instead)
        return Diagnostic(d.code, self.said(d.message), placed_in(d.span, home), notes, fix)

    def text_at(self, node: ast.AST) -> str:
        return self.top_at(node).text

    def top_at(self, node: ast.AST) -> FileTop:
        return top_of(self.tops, getattr(node, "file", None))

    def written_nodes(self) -> list[ast.AST]:
        return [n for top in self.tops.values() for n in ast.walk(ast.parse(top.text))]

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

    def record_signature(self, e: CompileError, node: ast.AST) -> None:
        known = len(self.found)
        self.record(e)
        self.bodies |= {self.outside_library(d).span for d in self.found[known:]}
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
        return CompileError(*agreed(order), files=self.files)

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
    return Edit(span_of(node), f"{GIVES}{text}", after_params=True)


def written_before(node: ast.AST, text: str) -> Edit:
    span = span_of(node)
    return Edit(Span(span.line, span.col, span.line, span.col, span.file), text)


def written_after(node: ast.AST, text: str) -> Edit:
    span = span_of(node)
    return Edit(Span(span.end_line, span.end_col, span.end_line, span.end_col, span.file), text)


def replaced(node: ast.AST, text: str) -> Edit:
    return Edit(span_of(node), text)


def deleted_lines(node: ast.AST) -> Edit:
    span = span_of(node)
    return Edit(Span(span.line, 0, span.end_line + 1, 0, span.file), "")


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


def char_column(lines: list[str], line: int, col: int) -> int:
    if not 1 <= line <= len(lines):
        return col + 1
    return len(lines[line - 1].encode()[:col].decode(errors="ignore")) + 1


def byte_column(lines: list[str], line: int, column: int) -> int:
    if not 1 <= line <= len(lines):
        return column - 1
    return len(lines[line - 1][: column - 1].encode())


def width(text: str) -> int:
    return sum(4 if c == "\t" else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def shown(text: str) -> str:
    return text.replace("\t", "    ")


@dataclass(frozen=True)
class Label:
    span: Span
    mark: str
    message: str


def underline(label: Label, text: str, lines: list[str]) -> str:
    start = char_column(lines, label.span.line, label.span.col) - 1
    end = (
        len(text)
        if label.span.end_line > label.span.line
        else char_column(lines, label.span.line, label.span.end_col) - 1
    )
    marks = label.mark * max(width(text[start:end]), 1)
    return " " * width(text[:start]) + marks + (f" {label.message}" if label.message else "")


def snippet(labels: list[Label], lines: list[str], gutter: int) -> list[str]:
    shown_lines = sorted({label.span.line for label in labels if 1 <= label.span.line <= len(lines)})
    out = [f"{' ' * gutter} |"]
    for line in shown_lines:
        text = lines[line - 1]
        out.append(f"{line:>{gutter}} | {shown(text)}".rstrip())
        out += [f"{' ' * gutter} | {underline(label, text, lines)}" for label in labels if label.span.line == line]
    return out if shown_lines else []


def file_slot(span: Span) -> int:
    return -1 if span.file is None else span.file


def sources_of(source: str, path: str, files: Sequence[SourceFile]) -> list[SourceFile]:
    return list(files) or [SourceFile(path, source)]


def elsewhere(labels: list[Label], home: Span, sources: list[SourceFile], gutter: int) -> list[str]:
    out: list[str] = []
    slots = dict.fromkeys(file_slot(label.span) for label in labels if file_slot(label.span) != file_slot(home))
    for slot in slots:
        group = [label for label in labels if file_slot(label.span) == slot]
        lines = source_lines(sources[slot].text)
        first = group[0].span
        where = f"{sources[slot].path}:{first.line}:{char_column(lines, first.line, first.col)}"
        out += [f"{' ' * gutter}::: {where}", *snippet(group, lines, gutter)]
    return out


def block(d: Diagnostic, sources: list[SourceFile]) -> str:
    here = sources[file_slot(d.span)]
    lines = source_lines(here.text)
    labels = [Label(d.span, "^", ""), *(Label(n.span, "-", n.message) for n in d.notes)]
    gutter = len(str(max(label.span.line for label in labels)))
    where = f"{here.path}:{d.span.line}:{char_column(lines, d.span.line, d.span.col)}" if d.span.line else here.path
    own = [label for label in labels if file_slot(label.span) == file_slot(d.span)]
    out = [f"error[{d.code}]: {d.message}", f"{' ' * gutter}--> {where}", *snippet(own, lines, gutter)]
    out += elsewhere(labels, d.span, sources, gutter)
    if d.fix is not None:
        kind = f" ({d.fix.applicability} fix)" if d.fix.edits and d.fix.applicability != Applicability.DISPLAY else ""
        out.append(f"{' ' * gutter} = help: {d.fix.message}{kind}")
    return "\n".join(out) + "\n"


def position(source: str, starts: list[int], line: int, col: int) -> int:
    if line > len(starts):
        return len(source)
    end = starts[line] if line < len(starts) else len(source)
    text = source[starts[line - 1] : end]
    return starts[line - 1] + len(text.encode()[:col].decode(errors="ignore"))


def overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def repeats_once(content: str) -> bool:
    return content.endswith("\n") or content.startswith((LISTED, ANNOTATED, GIVES))


def edit_range(texts: list[str], starts: list[list[int]], edit: Edit) -> tuple[int, int, int, str]:
    slot, span = file_slot(edit.span), edit.span
    begin = position(texts[slot], starts[slot], span.line, span.col)
    return slot, begin, position(texts[slot], starts[slot], span.end_line, span.end_col), edit.content


def fixable(d: Diagnostic, unsafe: bool) -> bool:
    allowed = {Applicability.SAFE, Applicability.UNSAFE} if unsafe else {Applicability.SAFE}
    return d.fix is not None and d.fix.applicability in allowed and bool(d.fix.edits)


def apply_fixes_to(texts: list[str], diagnostics: list[Diagnostic], unsafe: bool) -> tuple[list[str], int]:
    starts = [[0, *(m.end() for m in re.finditer(r"\r\n|\r|\n", text))] for text in texts]
    taken: list[tuple[int, int, int, str]] = []
    count = 0
    for d in diagnostics:
        if d.fix is None or not fixable(d, unsafe):
            continue
        ranges = [edit_range(texts, starts, e) for e in d.fix.edits]
        if any(r[0] == t[0] and overlaps(r[1:3], t[1:3]) for r in ranges for t in taken):
            continue
        taken += [r for r in ranges if r not in taken or not repeats_once(r[3])]
        count += 1
    out = list(texts)
    for _, (slot, start, end, content) in sorted(enumerate(taken), key=lambda r: (*r[1][1:3], r[0]), reverse=True):
        out[slot] = out[slot][:start] + content + out[slot][end:]
    return out, count


def distinct(found: Sequence[tuple[Diagnostic, list[SourceFile]]]) -> list[tuple[Diagnostic, list[SourceFile]]]:
    placed: dict[tuple[object, ...], tuple[Diagnostic, list[SourceFile]]] = {}
    for d, sources in found:
        path = abspath(sources[file_slot(d.span)].path)
        placed.setdefault((path, replace(d.span, file=None), d.code, d.message), (d, sources))
    return list(placed.values())


def text_of(found: Sequence[tuple[Diagnostic, list[SourceFile]]]) -> str:
    count = len(found)
    return "\n".join(block(d, sources) for d, sources in found) + f"\n{count} error{'s' * (count != 1)}\n"


def render_text(diagnostics: list[Diagnostic], source: str, path: str, files: Sequence[SourceFile] = ()) -> str:
    sources = sources_of(source, path, files)
    return text_of([(d, sources) for d in diagnostics])


def location(lines: list[str], line: int, col: int) -> dict[str, int]:
    return {"line": line, "column": char_column(lines, line, col)}


def spanned(span: Span, sources: list[SourceFile], named: bool) -> dict[str, object]:
    other = sources[file_slot(span)]
    lines = source_lines(other.text)
    owner = {"file": other.path} if named else {}
    return {
        **owner,
        "start": location(lines, span.line, span.col),
        "end": location(lines, span.end_line, span.end_col),
    }


def fix_json(fix: Fix, sources: list[SourceFile]) -> dict[str, object]:
    edits = [{**spanned(e.span, sources, len(sources) > 1), "content": e.content} for e in fix.edits]
    return {"message": fix.message, "applicability": str(fix.applicability), "edits": edits}


def diagnostic_json(d: Diagnostic, sources: list[SourceFile]) -> dict[str, object]:
    many = len(sources) > 1
    return {
        "code": str(d.code),
        "message": d.message,
        "file": sources[file_slot(d.span)].path,
        **spanned(d.span, sources, False),
        "notes": [{"message": n.message, **spanned(n.span, sources, many)} for n in d.notes],
        "fix": None if d.fix is None else fix_json(d.fix, sources),
    }


def json_of(found: Sequence[tuple[Diagnostic, list[SourceFile]]]) -> str:
    return json.dumps([diagnostic_json(d, sources) for d, sources in found], indent=2, ensure_ascii=False) + "\n"


def render_json(diagnostics: list[Diagnostic], source: str, path: str, files: Sequence[SourceFile] = ()) -> str:
    sources = sources_of(source, path, files)
    return json_of([(d, sources) for d in diagnostics])

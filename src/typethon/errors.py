import ast
import json
import re
import unicodedata
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum

from typethon.codes import Code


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


class Applicability(StrEnum):
    SAFE = "safe"
    UNSAFE = "unsafe"
    DISPLAY = "display"


@dataclass(frozen=True)
class Note:
    span: Span
    message: str


@dataclass(frozen=True)
class Edit:
    span: Span
    content: str


@dataclass(frozen=True)
class Fix:
    message: str
    applicability: Applicability
    edits: tuple[Edit, ...]


@dataclass(frozen=True)
class Diagnostic:
    code: Code
    message: str
    span: Span
    notes: tuple[Note, ...] = ()
    fix: Fix | None = None


class CompileError(Exception):
    def __init__(self, *diagnostics: Diagnostic) -> None:
        super().__init__(*diagnostics)
        self.diagnostics = list(diagnostics)

    def __str__(self) -> str:
        return "\n".join(f"{d.span.line}:{d.span.col + 1}: error[{d.code}]: {d.message}" for d in self.diagnostics)


FILE_START = Span(1, 0, 1, 0)


class Diagnostics:
    def __init__(self) -> None:
        self.found: list[Diagnostic] = []
        self.broken: set[ast.AST] = set()

    @contextmanager
    def within(self, node: ast.AST | None = None) -> Generator[None]:
        try:
            yield
        except CompileError as e:
            self.found += e.diagnostics
            if node is not None:
                self.broken.add(node)

    def abort_if_errors(self) -> None:
        if self.found:
            raise CompileError(*sorted(self.found, key=lambda d: (d.span.line, d.span.col)))


def span_of(node: ast.AST) -> Span:
    line = getattr(node, "lineno", 0)
    col = max(getattr(node, "col_offset", 0), 0)
    end_line = getattr(node, "end_lineno", None) or line
    end_col = getattr(node, "end_col_offset", None)
    return Span(line, col, end_line, col if end_col is None else end_col)


def error_in(span: Span, code: Code, message: str, notes: tuple[Note, ...] = ()) -> CompileError:
    return CompileError(Diagnostic(code, message, span, notes))


def error_at(node: ast.AST, code: Code, message: str) -> CompileError:
    return error_in(span_of(node), code, message)


def already_named(node: ast.AST, name: str, kind: str) -> CompileError:
    return error_at(node, Code.NAME_CONFLICT, f"`{name}` is already a name; choose another {kind} name")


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


def block(d: Diagnostic, lines: list[str], path: str) -> str:
    labels = [Label(d.span, "^", ""), *(Label(n.span, "-", n.message) for n in d.notes)]
    gutter = len(str(max(label.span.line for label in labels)))
    where = f"{path}:{d.span.line}:{char_column(lines, d.span.line, d.span.col)}" if d.span.line else path
    out = [f"error[{d.code}]: {d.message}", f"{' ' * gutter}--> {where}", *snippet(labels, lines, gutter)]
    if d.fix is not None:
        out.append(f"{' ' * gutter} = help: {d.fix.message}")
    return "\n".join(out) + "\n"


def render_text(diagnostics: list[Diagnostic], source: str, path: str) -> str:
    lines = source_lines(source)
    count = len(diagnostics)
    return "\n".join(block(d, lines, path) for d in diagnostics) + f"\n{count} error{'s' * (count != 1)}\n"


def location(lines: list[str], line: int, col: int) -> dict[str, int]:
    return {"line": line, "column": char_column(lines, line, col)}


def span_json(span: Span, lines: list[str]) -> dict[str, dict[str, int]]:
    return {"start": location(lines, span.line, span.col), "end": location(lines, span.end_line, span.end_col)}


def fix_json(fix: Fix, lines: list[str]) -> dict[str, object]:
    edits = [{**span_json(e.span, lines), "content": e.content} for e in fix.edits]
    return {"message": fix.message, "applicability": str(fix.applicability), "edits": edits}


def diagnostic_json(d: Diagnostic, lines: list[str], path: str) -> dict[str, object]:
    return {
        "code": str(d.code),
        "message": d.message,
        "file": path,
        **span_json(d.span, lines),
        "notes": [{"message": n.message, **span_json(n.span, lines)} for n in d.notes],
        "fix": None if d.fix is None else fix_json(d.fix, lines),
    }


def render_json(diagnostics: list[Diagnostic], source: str, path: str) -> str:
    lines = source_lines(source)
    return json.dumps([diagnostic_json(d, lines, path) for d in diagnostics], indent=2, ensure_ascii=False) + "\n"

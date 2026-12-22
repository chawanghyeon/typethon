import ast
import json
import re
import unicodedata
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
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
LIBRARY_LINE = 1 << 24


def inside_library(node: ast.AST) -> bool:
    return getattr(node, "lineno", 0) < 0


class Diagnostics:
    def __init__(self) -> None:
        self.found: list[Diagnostic] = []
        self.broken: set[ast.AST] = set()
        self.shown: dict[str, str] = {}
        self.library_at = FILE_START

    @contextmanager
    def within(self, node: ast.AST | None = None, note: Note | None = None) -> Generator[None]:
        try:
            yield
        except CompileError as e:
            noted = [replace(d, notes=(*d.notes, note)) for d in e.diagnostics] if note else e.diagnostics
            noted = [replace(d, message=d.message.replace(CHANGING_COPY, "")) for d in noted]
            seen = {(d.code, d.message, d.span) for d in self.found}
            self.found += [d for d in noted if (d.code, d.message, d.span) not in seen]
            if node is not None:
                self.broken.add(node)

    def abort_if_errors(self) -> None:
        if self.found:
            raise CompileError(*sorted(self.localized(), key=lambda d: (d.span.line, d.span.col)))

    def localized(self) -> list[Diagnostic]:
        seen: set[tuple[Code, str, Span]] = set()
        out: list[Diagnostic] = []
        for d in map(self.outside_library, self.found):
            if (d.code, d.message, d.span) not in seen:
                seen.add((d.code, d.message, d.span))
                out.append(d)
        return out

    def outside_library(self, d: Diagnostic) -> Diagnostic:
        if not self.shown:
            return d
        message = self.show(d.message)
        notes = tuple(Note(n.span, self.show(n.message)) for n in d.notes if n.span.line >= 0)
        fix = d.fix
        if fix is not None:
            unseen = any(e.span.line < 0 for e in fix.edits)
            fix = None if unseen else replace(fix, message=self.show(fix.message))
        if d.span.line >= 0:
            return Diagnostic(d.code, message, d.span, notes, fix)
        if notes:
            return Diagnostic(d.code, f"{message} ({notes[-1].message})", notes[-1].span, notes[:-1])
        return Diagnostic(d.code, message, self.library_at)

    def show(self, text: str) -> str:
        names = sorted(self.shown, key=len, reverse=True)
        pattern = "|".join(map(re.escape, names))
        return re.sub(rf"\b({pattern})\b", lambda m: self.shown[m.group(1)], text)


CHANGING_COPY = "$change"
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
        made = [name for d in e.diagnostics for name in made_names(d, source)]
        if made:
            raise InternalError(f"an error names `{made[0]}`, which the compiler made, not the program:\n{e}") from e
        raise


def span_of(node: ast.AST) -> Span:
    line = getattr(node, "lineno", 0)
    col = max(getattr(node, "col_offset", 0), 0)
    end_line = getattr(node, "end_lineno", None) or line
    end_col = getattr(node, "end_col_offset", None)
    return Span(line, col, end_line, col if end_col is None else end_col)


def error_in(
    span: Span, code: Code, message: str, notes: tuple[Note, ...] = (), fix: Fix | None = None
) -> CompileError:
    return CompileError(Diagnostic(code, message, span, notes, fix))


def error_at(node: ast.AST, code: Code, message: str, fix: Fix | None = None) -> CompileError:
    return error_in(span_of(node), code, message, (), fix)


def help_only(message: str) -> Fix:
    return Fix(message, Applicability.DISPLAY, ())


def inserted(line: int, text: str, col: int = 0) -> Edit:
    return Edit(Span(line, col, line, col), text)


def replaced(node: ast.AST, text: str) -> Edit:
    return Edit(span_of(node), text)


def deleted_lines(node: ast.AST) -> Edit:
    span = span_of(node)
    return Edit(Span(span.line, 0, span.end_line + 1, 0), "")


def already_named(node: ast.AST, name: str, kind: str) -> CompileError:
    return error_at(node, Code.NAME_CONFLICT, f"`{name}` is already a name", help_only(f"choose another {kind} name"))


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


def block(d: Diagnostic, lines: list[str], path: str) -> str:
    labels = [Label(d.span, "^", ""), *(Label(n.span, "-", n.message) for n in d.notes)]
    gutter = len(str(max(label.span.line for label in labels)))
    where = f"{path}:{d.span.line}:{char_column(lines, d.span.line, d.span.col)}" if d.span.line else path
    out = [f"error[{d.code}]: {d.message}", f"{' ' * gutter}--> {where}", *snippet(labels, lines, gutter)]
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


def apply_fixes(source: str, diagnostics: list[Diagnostic], unsafe: bool) -> tuple[str, int]:
    allowed = {Applicability.SAFE, Applicability.UNSAFE} if unsafe else {Applicability.SAFE}
    starts = [0, *(m.end() for m in re.finditer(r"\r\n|\r|\n", source))]
    taken: list[tuple[int, int, str]] = []
    count = 0
    for d in diagnostics:
        if d.fix is None or d.fix.applicability not in allowed or not d.fix.edits:
            continue
        ranges = [
            (
                position(source, starts, e.span.line, e.span.col),
                position(source, starts, e.span.end_line, e.span.end_col),
                e.content,
            )
            for e in d.fix.edits
        ]
        if any(overlaps(r[:2], t[:2]) for r in ranges for t in taken):
            continue
        taken += ranges
        count += 1
    for _, (start, end, content) in sorted(enumerate(taken), key=lambda r: (r[1][0], r[0]), reverse=True):
        source = source[:start] + content + source[end:]
    return source, count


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

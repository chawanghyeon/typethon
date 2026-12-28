import json
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from os.path import abspath

from typethon.diagnostics.errors import Applicability, Diagnostic, Fix, SourceFile, Span, file_slot, source_lines


def char_column(lines: list[str], line: int, col: int) -> int:
    if not 1 <= line <= len(lines):
        return col + 1
    return len(lines[line - 1].encode()[:col].decode(errors="ignore")) + 1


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

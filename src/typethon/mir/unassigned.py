from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, CompileError, Diagnostic, Diagnostics, Fix, inserted
from typethon.middle.contracts import nameable, type_fix
from typethon.middle.program import Program
from typethon.middle.types import JSONV, Kind, OptT, Type, immutable, show
from typethon.mir.body import Body, LocalDecl
from typethon.mir.moves import UNASSIGNED
from typethon.syntax.unconditional import started_as_none


def may_be_none(t: Type) -> bool:
    return isinstance(t, OptT) or t == JSONV


def holds_own(decl: LocalDecl) -> bool:
    plain = decl.kind in (Kind.LOCAL, Kind.BORROW) and nameable(decl.ty) and not may_be_none(decl.ty)
    return plain and (decl.ref is None or immutable(decl.ty))


def type_named(body: Body, d: Diagnostic) -> tuple[str, Type] | None:
    named = [decl for decl in body.locals if decl.name and d.message == f"`{decl.text}` {UNASSIGNED.text}"]
    if not named or not all(map(holds_own, named)) or len({decl.ty for decl in named}) > 1:
        return None
    return named[0].text, named[0].ty


def started_fix(body: Body, source: str, errors: Diagnostics, d: Diagnostic) -> Fix | None:
    held = type_named(body, d)
    found = None if held is None else started_as_none(source, (d.span.line, d.span.col), held[0])
    if held is None or found is None:
        return None
    (name, t), (first, indent), (read, check) = held, *found
    line = f"{indent}{name}: {show(OptT(t))} = None\n"
    start = type_fix(errors, inserted(first.lineno, line), "its type")
    if not start.edits:
        return None
    message = f"start `{name}` as None and check it here: the program stops here when no path has assigned it"
    edits = (*start.edits, inserted(read.lineno, check))
    return replace(start, message=message, applicability=Applicability.UNSAFE, edits=edits)


@contextmanager
def none_first(body: Body, prog: Program, errors: Diagnostics) -> Generator[None]:
    try:
        yield
    except CompileError as e:
        source = errors.text_at(prog.funcs[body.name].node)
        e.diagnostics[:] = [
            d if d.fix is not None else replace(d, fix=started_fix(body, source, errors, d)) for d in e.diagnostics
        ]
        raise

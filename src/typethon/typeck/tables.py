import ast
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Fix, help_only, span_of, top_of, written_after
from typethon.middle.types import TupleT, Type, VarTupleT, show
from typethon.syntax.astutil import source_text
from typethon.syntax.walk import walk
from typethon.typeck.state import FnCtxt

RECORD = "a `tuple[A, B]` is a record, read by a literal index; keep its items in a list"


def written_tuple(tree: ast.Module, name: str) -> tuple[ast.Name, bool] | None:
    stored = [n for n in walk(tree) if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, ast.Store)]
    for holder in walk(tree):
        for s in getattr(holder, "body", None) or [] if isinstance(holder, ast.stmt | ast.Module) else []:
            if isinstance(s, ast.Assign) and isinstance(s.value, ast.Tuple) and s.targets == stored:
                return stored[0], isinstance(holder, ast.ClassDef)
    return None


def as_table(cx: FnCtxt, e: ast.expr, t: Type) -> Fix | None:
    if type(t) is not TupleT:
        return None
    if len(set(t.elems)) != 1:
        return help_only(RECORD)
    file, name = span_of(e).file, source_text(e).rpartition(".")[2]
    text, written = top_of(cx.errors.tops, file).text, show(VarTupleT(t.elems[0]))
    found = written_tuple(ast.parse(text), name) if text and name.isidentifier() else None
    if found is None:
        return help_only(f"annotate it `{written}`, a tuple of any length")
    target, shared = found
    written = f"ClassVar[{written}]" if shared else written
    edit = written_after(target, f": {written}")
    placed = replace(edit, span=replace(edit.span, file=file))
    imports = (("typing", "ClassVar"),) if shared else ()
    return Fix(f"annotate `{name}: {written}`, a tuple of any length", Applicability.SAFE, (placed,), imports)

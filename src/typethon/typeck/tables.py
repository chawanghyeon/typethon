import ast
from dataclasses import replace

from typethon.diagnostics.errors import Applicability, Fix, help_only, replaced, span_of, top_of, written_after
from typethon.diagnostics.private_names import written_tree
from typethon.middle.contracts import type_fix
from typethon.middle.types import JSONV, ClassT, DictT, ListT, SetT, TupleT, Type, VarTupleT, members_of, present, show
from typethon.syntax.astutil import source_text, tree_text
from typethon.syntax.calls import empty_table
from typethon.syntax.names import stored_attributes
from typethon.syntax.rebinding import function_path, start
from typethon.syntax.scopes import Scope, holder, scope_table, scopes_in
from typethon.syntax.typed_before import assigned_once
from typethon.syntax.walk import walk
from typethon.typeck.lineage import library_type
from typethon.typeck.state import FnCtxt

RECORD = "a `tuple[A, B]` is a record, read by a literal index; keep its items in a list"

DISPLAYED = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)


def binding_scope(tree: ast.Module, read: ast.Name | ast.Attribute) -> Scope | None:
    scopes = scopes_in(scope_table(tree))
    if isinstance(read, ast.Name):
        reader = next((s for s in scopes if read in s.reads), None)
        changed = any(n.id == read.id for s in scopes for n in s.rebinds)
        return None if reader is None or changed else holder(reader, read.id)
    declared = [s for s in scopes if isinstance(s.node, ast.ClassDef) and read.attr in s.sites]
    stored = any(n.attr == read.attr for n in stored_attributes(tree))
    return declared[0] if len(declared) == 1 and not stored else None


def written_tuple(text: str, e: ast.expr, name: str) -> tuple[ast.Name, bool] | None:
    tree = written_tree(text)
    places = [n for n in walk(tree) if isinstance(n, ast.Name | ast.Attribute) and start(n) == start(e)]
    read = next((n for n in places if tree_text(n) == source_text(e)), None)
    scope = None if read is None else binding_scope(tree, read)
    if scope is None:
        return None
    given = [s for s in walk(scope.node) if isinstance(s, ast.Assign) and isinstance(s.value, ast.Tuple)]
    target = next((s.targets[0] for s in given if s.targets == scope.sites[name]), None)
    return (target, isinstance(scope.node, ast.ClassDef)) if isinstance(target, ast.Name) else None


def as_table(cx: FnCtxt, e: ast.expr, t: Type) -> Fix | None:
    if type(t) is not TupleT:
        return None
    if len(set(t.elems)) != 1:
        return help_only(RECORD)
    file, name = span_of(e).file, source_text(e).rpartition(".")[2]
    text, written = top_of(cx.errors.tops, file).text, show(VarTupleT(t.elems[0]))
    found = written_tuple(text, e, name) if text and name.isidentifier() else None
    if found is None:
        return help_only(f"annotate it `{written}`, a tuple of any length")
    target, shared = found
    written = f"ClassVar[{written}]" if shared else written
    edit = written_after(target, f": {written}")
    placed = replace(edit, span=replace(edit.span, file=file))
    imports = (("typing", "ClassVar"),) if shared else ()
    return Fix(f"annotate `{name}: {written}`, a tuple of any length", Applicability.SAFE, (placed,), imports)


def written_display(function: ast.AST, name: str) -> ast.Name | None:
    target = assigned_once(function, name)
    made = next((s.value for s in walk(function) if isinstance(s, ast.Assign) and s.targets[0] is target), None)
    return target if made is not None and (isinstance(made, DISPLAYED) or empty_table(made)) else None


def declared_as(cx: FnCtxt, e: ast.expr, got: Type, wanted: Type) -> Fix | None:
    slot = present(wanted)
    kinds = (ListT, DictT) if got == JSONV else (type(got),) if isinstance(got, ListT | DictT | SetT) else ()
    alike = [m for m in ([] if slot is None else members_of(slot)) if type(m) in kinds]
    if not isinstance(e, ast.Name) or len(alike) != 1:
        return None
    path = function_path(written_tree(cx.errors.text_at(e)), start(e))
    given = assigned_once if got == JSONV else written_display
    target = given(path[0].parent, e.id) if path else None
    if target is None:
        return None
    edit = written_after(target, f": {cx.errors.show(show(alike[0]))}")
    placed = replace(edit, span=replace(edit.span, file=span_of(e).file))
    return type_fix(cx.errors, placed, f"the type of `{e.id}` where it is made")


def written_with(cx: FnCtxt, value: ast.expr) -> ast.AnnAssign | None:
    given = [s for s in walk(written_tree(cx.errors.text_at(value))) if isinstance(s, ast.AnnAssign)]
    return next((s for s in given if s.value is not None and start(s.value) == start(value)), None)


def annotated_as(cx: FnCtxt, value: ast.expr, written: str | None = None) -> Fix | None:
    held = written_with(cx, value)
    if held is None:
        return None
    place = held.annotation
    if written is None:
        if not isinstance(place, ast.Subscript) or not isinstance(held.value, ast.Call):
            return None
        place, written = place.value, source_text(held.value.func)
    edit = replaced(place, written)
    placed = replace(edit, span=replace(edit.span, file=span_of(value).file))
    return Fix(f"annotate it with the class it is made of, `{written}`", Applicability.SAFE, (placed,))


def as_builtin(cx: FnCtxt, e: ast.expr, got: Type, wanted: Type) -> Fix | None:
    slot = present(wanted)
    if not isinstance(got, ClassT) or not library_type(cx, got) or type(slot) not in (DictT, ListT):
        return None
    if (f"{got.name}.items" in cx.funcs) is not isinstance(slot, DictT):
        return None
    text = f"{'dict' if isinstance(slot, DictT) else 'list'}({source_text(e)})"
    return Fix(f"copy its items out: `{text}`", Applicability.UNSAFE, (replaced(e, text),))

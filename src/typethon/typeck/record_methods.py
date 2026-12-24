import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced, written_after
from typethon.middle.program import Rewrite
from typethon.middle.types import (
    STR,
    Mode,
    NamedT,
    OptT,
    Type,
    UnionT,
    VarTupleT,
    immutable,
    member_for,
    plain,
    required_type,
    show,
)
from typethon.syntax.astutil import placed, source_text, write_as
from typethon.syntax.expressions import impure
from typethon.syntax.names import is_store
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import walk
from typethon.typeck.annotations import record_type, union_type
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.places import RECORD_FIELDS, reads_of, record_named, settled
from typethon.typeck.state import FnCtxt

RECORD_METHODS = ("_asdict", "_replace")


def field_reads(cx: FnCtxt, record: ast.expr, t: NamedT, names: list[str]) -> list[ast.expr]:
    for name, held in zip(t.names, t.elems, strict=True):
        if name in names and not immutable(held):
            raise error_at(
                record,
                Code.SHARED_REFERENCE,
                f"the field `{name}`, a {show(held)}, would belong to the old and to the new object in CPython",
                help_only(f"build the new object by hand, with `copy.deepcopy` of `{name}`"),
            )
    reads = zip(reads_of(cx, record, len(names)), names, strict=False)
    return [placed(ast.Attribute(source, name, ast.Load()), record) for source, name in reads]


def record_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: NamedT) -> Type:
    return replaced_fields(cx, e, f, recv) if f.attr == "_replace" else record_dict(cx, e, f, recv)


def replaced_fields(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: NamedT) -> Type:
    given = [kw.arg for kw in e.keywords if kw.arg is not None]
    if e.args or len(given) != len(e.keywords):
        raise error_at(e, Code.INVALID_ARGUMENTS, "`_replace` takes the new values as `name=value`")
    unknown = next((kw for kw in e.keywords if kw.arg not in recv.names), None)
    if unknown is not None:
        raise error_at(unknown, Code.INVALID_ARGUMENTS, f"`{recv.name}` has no field `{unknown.arg}`")
    if not settled(cx, f.value):
        raise error_at(
            f.value,
            Code.INVALID_CALL,
            "`_replace` reads the fields that stay from a variable or a field of one",
            help_only("keep the object in a variable first"),
        )
    kept = [name for name in recv.names if name not in given]
    reads = zip(kept, field_reads(cx, f.value, recv, kept), strict=True)
    values = [ast.keyword(kw.arg, kw.value) for kw in e.keywords]
    keywords = [placed(kw, e) for kw in [*(ast.keyword(name, read) for name, read in reads), *values]]
    return rewritten_call(cx, e, placed(ast.Call(loaded(recv.name, f), [], keywords), e))


def value_types(cx: FnCtxt, e: ast.expr, elems: tuple[Type, ...]) -> str | None:
    held = [required_type(t) for t in elems]
    members = [plain(m) for t in held for m in (t.declared() if isinstance(t, UnionT) else [t])]
    empty = any(isinstance(t, OptT) for t in elems)
    try:
        return show(union_type(cx, e, list(dict.fromkeys(members)), empty))
    except CompileError:
        return None


def only_target(cx: FnCtxt, e: ast.expr) -> ast.Name | None:
    nodes = list(walk(cx.current().node))
    given = [s.targets[0] for s in nodes if isinstance(s, ast.Assign) and s.value is e and len(s.targets) == 1]
    target = next((t for t in given if isinstance(t, ast.Name)), None)
    if target is None or sum(is_store(n) and n.id == target.id for n in nodes) != 1:
        return None
    return target


def dict_fix(cx: FnCtxt, e: ast.expr, recv: NamedT) -> Fix:
    held = value_types(cx, e, recv.elems)
    if held is None:
        return help_only("read each field by its name, as no type holds the values of all of them")
    written, target = f"dict[str, {held}]", only_target(cx, e)
    if target is None:
        given = f"fields: {written} = {source_text(e)}"
        return help_only(f"write `{given}` on a line before this statement, and `fields` in place of the call")
    text = f"{source_text(target)}: {written}"
    return Fix(f"write `{text}`", Applicability.SAFE, (written_after(target, f": {written}"),))


def record_dict(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: NamedT) -> Type:
    if e.args or e.keywords:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`_asdict` takes no arguments")
    wanted = member_for("dict", cx.hints.get(e))
    if wanted is None and len(set(recv.elems)) != 1:
        raise error_at(
            e,
            Code.MISMATCHED_TYPES,
            f"the fields of `{recv.name}` have several types, and a dict holds one type of value",
            dict_fix(cx, e, recv),
        )
    reads = field_reads(cx, f.value, recv, list(recv.names))
    keys: list[ast.expr | None] = [placed(ast.Constant(name), e) for name in recv.names]
    made = placed(ast.Dict(keys, reads), e)
    write_as(made, e)
    t = cx.enter.expr(cx, made, wanted, Mode.OWN)
    cx.rewrites[e] = Rewrite(made)
    return t


def record_fields(cx: FnCtxt, e: ast.Attribute, t: Type | None) -> Type | None:
    if e.attr != RECORD_FIELDS or not isinstance(t, NamedT):
        return None
    if impure(e.value):
        text = f"{t.name}.{RECORD_FIELDS}"
        advice = Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(e, text),))
        message = f"`{RECORD_FIELDS}` belongs to the class, and does not run `{source_text(e.value)}`"
        raise error_at(e, Code.INVALID_CALL, message, advice)
    made = placed(ast.Tuple([placed(ast.Constant(name), e) for name in t.names], ast.Load()), e)
    cx.enter.expr(cx, made, VarTupleT(STR), Mode.OWN)
    cx.rewrites[e] = Rewrite(made)
    return VarTupleT(STR)


def class_fields(cx: FnCtxt, e: ast.Attribute) -> Type | None:
    name = record_named(cx, e)
    return None if name is None else record_fields(cx, e, record_type(cx, name))

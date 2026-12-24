import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, replaced
from typethon.middle.program import Rewrite
from typethon.middle.types import STR, Mode, NamedT, Type, VarTupleT, immutable, member_for, show
from typethon.syntax.astutil import impure, loaded, placed, source_text, write_as
from typethon.typeck.annotations import record_type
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


def record_dict(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: NamedT) -> Type:
    if e.args or e.keywords:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`_asdict` takes no arguments")
    wanted = member_for("dict", cx.hints.get(e))
    if wanted is None and len(set(recv.elems)) != 1:
        raise error_at(
            e,
            Code.MISMATCHED_TYPES,
            f"the fields of `{recv.name}` have several types, and a dict holds one type of value",
            help_only("annotate the variable `dict[str, A | B]` with the types of the fields, or read the fields"),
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

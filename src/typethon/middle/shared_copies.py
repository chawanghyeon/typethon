import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.types import DictT, ListT, TupleT, Type, VarTupleT, shared_items, show
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import is_place

TUPLE_ADVICE = "build the tuple from `copy.deepcopy` of each item"
COPIED_KINDS: dict[type, tuple[str, str]] = {
    ListT: ("lists", "append `copy.deepcopy` of each item in a loop"),
    **dict.fromkeys((TupleT, VarTupleT), ("tuples", TUPLE_ADVICE)),
    DictT: ("dicts", "store `copy.deepcopy` of each value in a loop"),
}
VIEWS = ("items", "values")


def operands(written: ast.AST) -> list[ast.expr]:
    if isinstance(written, ast.BinOp):
        return [part for side in (written.left, written.right) for part in side_operands(side)]
    if isinstance(written, ast.Call):
        return written.args[:1]
    if isinstance(written, ast.Starred | ast.Subscript | ast.AugAssign | ast.Assign):
        return [written.value]
    return [written] if isinstance(written, ast.expr) else []


def side_operands(side: ast.expr) -> list[ast.expr]:
    return operands(side) if isinstance(side, ast.BinOp) else [side]


def stored(e: ast.expr) -> ast.expr | None:
    call = method_call(e)
    viewed = call is not None and call[1].attr in VIEWS and not call[0].args
    held = call[1].value if call is not None and viewed else e
    return held if is_place(held) else None


def apart_fix(node: ast.AST, advice: str, copies: tuple[Type, ...] = ()) -> Fix:
    if advice == TUPLE_ADVICE:
        return help_only(advice)
    places = [place for e in operands(stands_for(node)) if (place := stored(e)) is not None]
    if not places:
        return help_only(advice)
    texts = [f"copy.deepcopy({source_text(place)})" for place in places]
    edits = tuple(replaced(place, text) for place, text in zip(places, texts, strict=True))
    shown = " and ".join(f"`{text}`" for text in texts)
    return Fix(f"copy what it holds first: {shown}", Applicability.UNSAFE, edits, (("copy", ""),), copies=copies)


def copied_items(seq: ListT | TupleT | DictT, node: ast.AST, operation: str = "`+`") -> Type:
    shared = shared_items(seq)
    if shared:
        raise shared_copy(type(seq), shared[0], node, operation)
    return seq


def shared_copy(kind: type, item: Type, node: ast.AST, operation: str) -> CompileError:
    collection, advice = COPIED_KINDS[kind]
    message = f"{operation} puts the same {show(item)} objects in both {collection} in CPython"
    return error_at(node, Code.SHARED_REFERENCE, message, apart_fix(node, advice, (item,)))

import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError
from typethon.middle.program import Rewrite
from typethon.middle.types import Mode, Type, UnionT, runtime_class, runtime_lineage
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.new_nodes import called
from typethon.typeck.narrowing import held_members, path_key
from typethon.typeck.state import FnCtxt

APART = (Code.UNRESOLVED_ATTRIBUTE, Code.MISMATCHED_TYPES, Code.INVALID_CALL)


def tested_in_turn(cx: FnCtxt, e: ast.expr, value: ast.expr, union: UnionT) -> ast.expr:
    members = sorted(held_members(cx, value, union), key=lambda m: -len(runtime_lineage(m)))
    made = cx.bindings.copied(e)
    for member in reversed(members[:-1]):
        name = placed(ast.Name(runtime_class(member), ast.Load()), e)
        test = called("isinstance", [cx.bindings.copied(value), name], e)
        made = placed(ast.IfExp(test, cx.bindings.copied(e), made), e)
    write_as(made, e)
    return made


def by_member(cx: FnCtxt, e: ast.expr, value: ast.expr, base: Type, use: Mode) -> Type | None:
    if not isinstance(base, UnionT) or path_key(cx, value) is None:
        return None
    made = tested_in_turn(cx, e, value, base)
    try:
        t = cx.enter.expr(cx, made, None, use)
    except CompileError as error:
        if error.diagnostics and error.diagnostics[0].code not in APART:
            raise
        return None
    cx.rewrites[e] = Rewrite(made)
    return t

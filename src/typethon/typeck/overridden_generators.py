import ast
from dataclasses import replace

from typethon.middle.program import Func, Param, ParamKind
from typethon.middle.types import NONE, DynT, IterT, Mode, Type, show
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import walk
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.instance_tests import EXACT
from typethon.typeck.lineage import ancestor_classes
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import MADE, Uses, define


def plain(p: Param) -> bool:
    return p.kind is ParamKind.POSITIONAL and p.mode is Mode.READ


def standing_classes(cx: FnCtxt, base: str) -> list[str]:
    below = [name for name in cx.classes if base in ancestor_classes(cx, name) or name == base]
    markers = cx.module.markers
    built = [name for name in below if not markers.abstract.get(name) and name not in markers.protocols]
    return sorted(built, key=lambda name: -len({*ancestor_classes(cx, name)} & {*below}))


def overridden_generator(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func, recv: DynT) -> Type | None:
    ret, params = callee.ret, callee.params[1:]
    if not isinstance(ret, IterT) or ret.result != NONE:
        return None
    if not callee.receiver or callee.params[0].mode is Mode.OWN or not all(map(plain, params)):
        return None
    uses, names = Uses(cx, e), ", ".join(p.name for p in params)
    lines = [f"def each({MADE}held, {names}) -> Iterator[{show(ret.item)}]:"]
    for name in standing_classes(cx, recv.name):
        lines += [f"    if isinstance({MADE}held, {uses.of(name)}):"]
        lines += [f"        for {MADE}part in {MADE}held.{f.attr}({names}):", f"            yield {MADE}part"]
        lines += ["        return"]
    name = define(uses, f"$each({recv.name}, {f.attr})", "\n".join([*lines, ""]), [recv, *(p.type for p in params)])
    made = cx.funcs[name]
    first, *rest = made.params
    made.params = [replace(first, mode=callee.params[0].mode)]
    made.params += [replace(p, default=given.default) for p, given in zip(rest, params, strict=True)]
    for node in walk(made.node):
        if isinstance(node, ast.expr) and calls_builtin(node, "isinstance"):
            vars(node)[EXACT] = True
    call = placed(ast.Call(loaded(name, e), [f.value, *e.args], e.keywords), e)
    cx.pinned |= {call} if e in cx.pinned else set()
    return rewritten_call(cx, e, call)

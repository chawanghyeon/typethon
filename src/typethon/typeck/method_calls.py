import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.function_names import SUPER
from typethon.middle.library import Picked
from typethon.middle.program import FnDef, Func, Rewrite
from typethon.middle.special import RETURNS_SELF, SLICING
from typethon.middle.types import ClassT, DynT, Mode, Type, plain
from typethon.syntax.astutil import placed, source_text, stands_for, write_as
from typethon.syntax.expressions import int_literal, is_none, is_place
from typethon.syntax.new_nodes import part_of
from typethon.typeck.dispatch import virtual_call
from typethon.typeck.lineage import ancestor_classes, method_named, of_library
from typethon.typeck.narrowing import end_made, forget, narrow
from typethon.typeck.places import is_variable_place, variable_place
from typethon.typeck.state import FnCtxt


def invoke_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func) -> Type:
    return cx.enter.invoke(cx, e, callee, callee.params, f"`{written_method(e, f)}`")


def written_method(e: ast.Call, f: ast.Attribute) -> str:
    func = written.func if isinstance(written := stands_for(e), ast.Call) else f
    made = SUPER in f.attr or not f.attr[0].isalpha()
    return func.attr if made and isinstance(func, ast.Attribute) else f.attr


def require_statement(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func) -> None:
    if RETURNS_SELF not in vars(callee.node) or len(callee.params) != 2 or e in cx.discarded:
        return
    raise error_at(
        e,
        Code.INVALID_CALL,
        f"`{written_method(e, f)}` gives back the object it changed, which has one owner",
        help_only(f"call it in a statement of its own, and go on with `{source_text(f.value)}`"),
    )


def require_place(f: ast.Attribute, callee: Func) -> None:
    if not is_place(f.value):
        raise error_at(
            f,
            Code.INVALID_CALL,
            f"`{callee.name}` is a static method",
            help_only("call it on the class or on a variable"),
        )


def user_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func, recv: Type) -> Type:
    if not callee.receiver:
        require_place(f, callee)
        return invoke_static(cx, e, f, callee)
    receiver, *params = callee.params
    require_statement(cx, e, f, callee)
    if isinstance(recv, DynT) and (callee.generator or callee.coroutine or callee.patterns):
        code, why = (
            (Code.INVALID_GENERATOR, "is a generator, and each subclass's override makes its own iterator")
            if callee.generator
            else (Code.INVALID_ASYNC, "is a coroutine, and each subclass's override makes its own frame")
            if callee.coroutine
            else (Code.INVALID_GENERIC, "is generic, and each subclass compiles its own copy for each type")
        )
        raise error_at(
            f,
            code,
            f"`{callee.name}` {why}",
            help_only("call it on the subclass, or narrow the object with `isinstance` first"),
        )
    if isinstance(recv, DynT):
        virtual_call(cx, e, f, callee, recv)
    if isinstance(f.value, ast.Call):
        cx.temporaries.add(f.value)
    known = dict(cx.narrowed)
    receive(cx, f.value, recv, receiver.mode)
    ended = {key: t for key, t in known.items() if key not in cx.narrowed}
    narrow(cx, ended)
    shown = cx.libraries.named_method(f.attr, written_method(e, f))
    ret = cx.enter.invoke(cx, e, callee, params, shown)
    forget(cx, ended)
    if isinstance(recv, DynT):
        cx.calls[e] = FnDef(callee.name, virtual=True)
    return ret


def operator_call(cx: FnCtxt, e: ast.expr, name: str, operands: list[ast.expr], recv: Type) -> tuple[ast.Call, Type]:
    callee = method_named(cx, recv, name)
    assert callee is not None and isinstance(recv, ClassT | DynT)
    base, *args = operands
    if args and not is_none(args[0]) and library_name(cx, callee) in cx.libraries.variants:
        callee = taking(cx, callee, base_type(cx, args[0]), args[0]) or callee
        args = [] if len(callee.params) == 1 else args
        name = callee.name.rpartition(".")[2]
    f = part_of(base, name, base)
    call = placed(ast.Call(f, args, []), e)
    write_as(call, e)
    t = user_method(cx, call, f, callee, recv)
    cx.types[call], cx.uses[call] = t, Mode.OWN
    cx.receivers.add(call)
    end_made(cx, call)
    return call, t


def sliced_call(cx: FnCtxt, e: ast.Subscript, name: str, values: list[ast.expr], recv: Type) -> tuple[ast.Call, Type]:
    if method_named(cx, recv, SLICING[name]) is None or not isinstance(e.slice, ast.Slice):
        raise error_at(e, Code.INVALID_INDEX, f"`{name}` takes one key, not a slice")
    bounds = (e.slice.lower, e.slice.upper, e.slice.step)
    given = [placed(ast.Constant(None), e) if bound is None else bound for bound in bounds]
    return operator_call(cx, e, SLICING[name], [e.value, *values, *given], recv)


def library_name(cx: FnCtxt, callee: Func) -> str:
    owner, _, method = callee.name.rpartition(".")
    bases = ancestor_classes(cx, owner) if of_library(callee) and owner in cx.classes else []
    known = (f"{base}.{method}" for base in bases)
    return next((name for name in known if cx.libraries.chosen_by_type(name)), callee.name)


def taking(cx: FnCtxt, callee: Func, t: Type, given: ast.expr | None = None) -> Func | None:
    others = cx.libraries.variants.get(library_name(cx, callee), ())
    owner = callee.name.rpartition(".")[0]
    first = given is not None and int_literal(given) == 0
    fits = (o.name for o in others if plain(t) in o.takes or (first and o.picked is Picked.NOTHING))
    name = next(fits, None)
    if name is None:
        return None
    return cx.funcs[f"{owner}.{name.rpartition('.')[2]}" if owner else name]


def base_type(cx: FnCtxt, base: ast.expr) -> Type:
    t = variable_place(cx, base)
    return cx.enter.expr(cx, base, None, Mode.READ) if t is None else t


def receive(cx: FnCtxt, base: ast.expr, recv: Type, use: Mode) -> None:
    if use is Mode.INOUT or is_variable_place(cx, base):
        cx.enter.expr(cx, base, None, use)
    elif use is Mode.OWN:
        cx.uses[base] = use


def rewrite_as(cx: FnCtxt, e: ast.expr, rewrite: Rewrite) -> Type:
    cx.rewrites[e] = rewrite
    return cx.types[rewrite.call]


def changed_in_place(cx: FnCtxt, base: ast.expr, t: Type) -> None:
    cx.pinned.add(base)
    receive(cx, base, t, Mode.INOUT)

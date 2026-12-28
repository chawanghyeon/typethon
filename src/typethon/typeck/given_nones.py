import ast
from collections.abc import Iterable, Iterator
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced, span_of
from typethon.middle.contracts import with_none
from typethon.middle.program import Func, Param, ParamKind
from typethon.middle.types import NONE, ClassT, DictT, OptT, Type, diverges, present, show
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import before_star, called_name, method_call
from typethon.syntax.contracts import written_contract
from typethon.syntax.expressions import is_none, named
from typethon.syntax.scopes import bound_names, names_module
from typethon.syntax.typed_before import tested_for_none
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.constant_tests import given_to_field, given_to_variable, stored_values, without_test
from typethon.typeck.lineage import method_named
from typethon.typeck.mixins import Home, home_of
from typethon.typeck.never_returns import recover
from typethon.typeck.param_uses import callee_of, paired
from typethon.typeck.state import FnCtxt
from typethon.validate.function_rules import values_returned

GIVEN = "as the program gives it None"


def called_function(cx: FnCtxt, func: Func, call: ast.Call) -> Func | None:
    if isinstance(call.func, ast.Attribute) and not names_module(call.func.value):
        owner = present(type_of(cx, func, call.func.value))
        found = None if owner is None else method_named(cx, owner, call.func.attr)
        if found is not None:
            return found
    return callee_of(cx, func, call, bound_names(func.node))


def name_type(cx: FnCtxt, func: Func, name: str) -> Type | None:
    stored = [v for n in own_nodes(func.node) for at, v in stored_values(n) if named(at, (name,))]
    if not stored:
        return next((p.type for p in func.params if p.name == name), None)
    value = stored[0]
    called = isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
    made = called or isinstance(value, ast.Dict | ast.DictComp)
    return type_of(cx, func, value) if made and len(stored) == 1 else None


def call_type(cx: FnCtxt, func: Func, call: ast.Call) -> Type | None:
    made = called_name(call)
    if made is not None and made in cx.classes and made not in cx.generic_classes:
        return ClassT(made)
    found = called_function(cx, func, call)
    return None if found is None or found.name.endswith(".__init__") else found.returned


def field_type(cx: FnCtxt, func: Func, e: ast.Attribute) -> Type | None:
    owner = present(type_of(cx, func, e.value))
    held = cx.classes.get(owner.name) if isinstance(owner, ClassT) else None
    return None if held is None else held.fields.get(e.attr)


def type_of(cx: FnCtxt, func: Func, e: ast.expr) -> Type | None:
    if e in cx.types:
        return cx.types[e]
    if isinstance(e, ast.Dict | ast.DictComp):
        return DictT(NONE, NONE)
    if isinstance(e, ast.Await):
        return type_of(cx, func, e.value)
    if isinstance(e, ast.Name):
        return name_type(cx, func, e.id)
    if isinstance(e, ast.Call):
        return call_type(cx, func, e)
    return field_type(cx, func, e) if isinstance(e, ast.Attribute) else None


def ends(e: ast.expr) -> list[ast.expr]:
    if isinstance(e, ast.IfExp):
        return [*ends(e.body), *ends(e.orelse)]
    return ends(e.values[-1]) if isinstance(e, ast.BoolOp) else [e]


def looked_up(e: ast.expr) -> ast.expr | None:
    call = method_call(e)
    plain = call is not None and call[1].attr == "get" and len(call[0].args) == 1 and not call[0].keywords
    return call[1].value if call is not None and plain else None


def is_given_none(cx: FnCtxt, func: Func, e: ast.expr) -> bool:
    if is_none(e):
        return True
    if e not in cx.types and not isinstance(e, ast.Call | ast.Await):
        return False
    t, table = type_of(cx, func, e), looked_up(e)
    if t is not None:
        return isinstance(t, OptT) or (t == NONE and not diverges(t))
    return table is not None and isinstance(type_of(cx, func, table), DictT)


def gives_none(cx: FnCtxt, func: Func, e: ast.expr) -> bool:
    return any(is_given_none(cx, func, end) for end in ends(e))


def may_give_none(cx: FnCtxt, func: Func, e: ast.expr) -> bool:
    for end in [end for end in ends(e) if end not in cx.types]:
        t, table = type_of(cx, func, end), looked_up(end)
        stored = [v for n in own_nodes(func.node) for at, v in stored_values(n) if named(end, (source_text(at),))]
        if isinstance(t, OptT) or any(gives_none(cx, func, value) for value in stored):
            return True
        if t is None and table is not None and type_of(cx, func, table) is None:
            return True
    return False


def widened(annotation: ast.expr, what: str) -> Fix:
    text = with_none(annotation)
    return Fix(f"write `{text}` for {what}, {GIVEN}", Applicability.SAFE, (replaced(annotation, text),))


def doubted(what: str) -> Fix:
    return help_only(f"annotate {what} with `| None` if it may be None here, or take the test out")


def param_widened(func: Func, name: str) -> Fix | None:
    arg = next((a for a in fixed_parameters(func.node.args) if a.arg == name), None)
    if arg is None or arg.annotation is None or func.node.lineno < 1:
        return None
    return widened(written_contract(arg.annotation)[1], f"`{name}`")


def may_call(func: Func, call: ast.Call) -> bool:
    if isinstance(call.func, ast.Name):
        return func.name in (call.func.id, f"{call.func.id}.__init__")
    return isinstance(call.func, ast.Attribute) and func.name.endswith(f".{call.func.attr}")


def written_functions(cx: FnCtxt) -> list[Func]:
    return [f for f in cx.funcs.values() if f.node.lineno > 0]


def given_in(cx: FnCtxt, func: Func, name: str) -> Iterator[tuple[Func, ast.expr, bool]]:
    for caller in written_functions(cx):
        for call in [n for n in own_nodes(caller.node) if isinstance(n, ast.Call) and may_call(func, n)]:
            callee = called_function(cx, caller, call)
            if callee is None or callee.name == func.name:
                known = callee is not None
                yield from ((caller, a, known) for a, p in paired(func, call, before_star(call)) if p.name == name)


def param_given(cx: FnCtxt, func: Func, name: str) -> Fix | None:
    given = list(given_in(cx, func, name))
    if any(known and gives_none(cx, caller, a) for caller, a, known in given):
        return param_widened(func, name)
    if any(gives_none(cx, caller, a) or may_give_none(cx, caller, a) for caller, a, _ in given):
        return doubted(f"`{name}`")
    return None


def result_widened(cx: FnCtxt, value: ast.expr) -> Fix | None:
    call = value.value if isinstance(value, ast.Await) else value
    callee = called_function(cx, cx.current(), call) if isinstance(call, ast.Call) else None
    if callee is None or callee.node.returns is None or callee.node.lineno < 1:
        return None
    returned = values_returned(callee.node)
    what = f"the result of `{callee.node.name}`"
    if any(gives_none(cx, callee, given) for given in returned):
        return widened(callee.node.returns, what)
    return doubted(what) if any(may_give_none(cx, callee, given) for given in returned) else None


def field_annotation(home: Home, name: str) -> ast.expr | None:
    for n in walk(home.cls):
        if not isinstance(n, ast.AnnAssign):
            continue
        own = isinstance(n.target, ast.Attribute) and n.target.attr == name and named(n.target.value, ("self",))
        if own or (n in home.cls.body and named(n.target, (name,))):
            return n.annotation
    return None


def owner_of(cx: FnCtxt, place: ast.Attribute) -> str | None:
    func, base = cx.current(), present(cx.types.get(place.value))
    if func.receiver and named(place.value, (func.params[0].name,)):
        return func.owner
    return base.name if isinstance(base, ClassT) else None


def writer(cx: FnCtxt, value: ast.expr) -> Func:
    return next((f for f in written_functions(cx) if value in own_nodes(f.node)), cx.current())


def field_widened(cx: FnCtxt, place: ast.Attribute) -> Fix | None:
    owner = owner_of(cx, place)
    if owner is None or owner not in cx.classes:
        return None
    alone = sum(place.attr in c.fields for c in cx.classes.values()) == 1
    stored = [(at, v) for at, v in given_to_field(cx, place) if isinstance(at, ast.Attribute)]
    given = [v for at, v in stored if alone or present(cx.types.get(at.value)) == ClassT(owner)]
    if not any(gives_none(cx, writer(cx, value), value) for value in given):
        return None
    home = home_of(cx, owner)
    annotation = None if home is None else field_annotation(home, place.attr)
    if home is None or annotation is None:
        return help_only(f"annotate the field `{place.attr}` with `| None`, {GIVEN}")
    fix = widened(annotation, f"`{source_text(place)}`")
    return replace(fix, edits=home.edited(list(fix.edits)))


def none_given(cx: FnCtxt, place: ast.expr) -> Fix | None:
    if isinstance(place, ast.Attribute):
        return field_widened(cx, place)
    if not isinstance(place, ast.Name):
        return result_widened(cx, place)
    given = param_given(cx, cx.current(), place.id)
    if given is not None:
        return given
    found = (result_widened(cx, value) for _, value in given_to_variable(cx, place))
    return next((fix for fix in found if fix is not None), None)


def taken_none(cx: FnCtxt, error: CompileError, callee: Func, given: Iterable[tuple[ast.expr, Param]]) -> CompileError:
    at = [d.span for d in error.diagnostics[:1]]
    for a, p in given:
        plain = p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD) and tested_for_none(callee.node, p.name)
        if plain and span_of(a) in at and (is_none(a) or cx.types.get(a) == OptT(p.type)):
            fix = param_widened(callee, p.name)
            return error if fix is None else CompileError(*(replace(d, fix=fix) for d in error.diagnostics))
    return error


def one_answer(cx: FnCtxt, e: ast.Compare, t: Type, negate: bool) -> None:
    held = "always None" if t == NONE else f"{show(t)} and never None"
    given = None if t == NONE else none_given(cx, e.left)
    fix = given or without_test(cx, e, negate != (t == NONE))
    recover(cx, error_at(e, Code.OPTIONAL_VALUE, f"this value is {held}", fix))

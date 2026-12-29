import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    INNER_LINE,
    Applicability,
    CompileError,
    Edit,
    Fix,
    error_at,
    help_only,
    inside_library,
    span_of,
)
from typethon.lowering.closures import Lifted, template
from typethon.middle.callables import callable_of, called_future, gives_future, value_result
from typethon.middle.contracts import KEEPS, contract_fix
from typethon.middle.function_names import FIELD_LOCAL, LAMBDA, MEANT, nested, shown_name
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import Func, FunctionValue, NestedDef, Param, ParamKind
from typethon.middle.types import (
    INFERRED,
    LOST,
    NONE,
    BoxFnT,
    ClosureT,
    CoroT,
    DynT,
    FnT,
    IterT,
    Kind,
    Mode,
    Type,
    copy_call,
    fits,
    immutable,
    may_return,
    present,
    show,
)
from typethon.syntax.astutil import order_of, placed, source_text, tree_text
from typethon.syntax.expressions import named
from typethon.syntax.names import rebound_name, stored_attributes
from typethon.syntax.new_nodes import loaded
from typethon.syntax.rebinding import start, statement_at
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import walk
from typethon.typeck.arguments import typed_arguments
from typethon.typeck.choices import Again
from typethon.typeck.collect import add_param, captured_mode, signature
from typethon.typeck.coroutine_values import awaited_body, check_starts_late
from typethon.typeck.dispatch import callback_fix
from typethon.typeck.instances import settle_names
from typethon.typeck.lambda_tables import TELL, UNTYPED, keep_table
from typethon.typeck.lineage import extending, method_named, of_library, unresolved
from typethon.typeck.narrowing import narrowed_type
from typethon.typeck.open_objects import is_open
from typethon.typeck.open_steps import call_open
from typethon.typeck.open_types import PARTIALS
from typethon.typeck.param_uses import note_taken
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import known_missing, require_settled, variable, visible

PASSED = "store it where a `Callable[...]` is expected, pass it to a `Callable[...]` parameter, or call it"
COPY_RESULT = "pass a function that returns `copy.deepcopy` of it"
LENT_STORED = "`{name}` is a function lent to this call; a function that is stored, returned or captured is owned"


def signature_of(t: Type | None) -> FnT | None:
    t = present(t)
    return t.sig if isinstance(t, BoxFnT) else t if isinstance(t, FnT) else None


def reads_iter(cx: FnCtxt, inner: str) -> bool:
    return shown_name(inner) == LAMBDA and not cx.lifted[inner].lam


def captured_type(cx: FnCtxt, name: ast.expr, inner: str) -> Type:
    assert isinstance(name, ast.Name)
    var = variable(cx, name)[1]
    if cx.bindings.key(name) in cx.partial:
        cx.early.setdefault(cx.bindings.key(name), name)
        raise CompileError()
    shown = source_text(name) if reads_iter(cx, inner) else shown_name(inner)
    user = "iter" if shown.startswith("iter(") else shown
    if var is None:
        raise error_at(
            name,
            Code.UNBOUND_VARIABLE,
            f"`{user}` uses `{name.id}`, which has no value yet here",
            help_only(f"assign `{name.id}` before calling or passing `{user}`"),
        )
    if isinstance(var.type, IterT) and user != shown:
        message = f"`{shown}` gives the same iterator back, which stays in its own variable"
        raise error_at(name, Code.PINNED_ITERATOR, message, help_only("go on with the first name"))
    if isinstance(var.type, IterT):
        advice = help_only(f"loop over `{name.id}` itself, or make a list of its items first")
        raise error_at(name, Code.PINNED_ITERATOR, f"`{user}` cannot use the iterator `{name.id}`", advice)
    return var.type


def stmt_NestedDef(cx: FnCtxt, s: NestedDef) -> None:
    made = s.value
    names = [n for n in made.captures if isinstance(n, ast.Name)]
    if all(variable(cx, n)[1] is not None and cx.bindings.key(n) not in cx.partial for n in names):
        defined(cx, made.func, made.captures)


def filled_within(cx: FnCtxt, name: str, captures: list[ast.expr]) -> None:
    keys = [cx.bindings.key(n) if isinstance(n, ast.Name) else "" for n in captures]
    if not any(key in cx.partial and key not in cx.choices.tables for key in keys):
        return
    node = cx.lifted[name].node
    held = tuple(
        LOST if key in cx.partial else captured_type(cx, n, name) for key, n in zip(keys, captures, strict=True)
    )
    params = {key: arg.arg for key, arg in zip(keys, node.args.args, strict=False) if key in cx.partial}
    cx.sought[name] = {param: PARTIALS[type(cx.partial[key][1])][0] for key, param in params.items()}
    func = signature(cx, node, None, held)
    cx.enter.check_aside(cx, func)
    found = {key: t for key, param in params.items() if (t := cx.filled_inside.get((name, param))) is not None}
    cx.choices.tables |= found
    if found:
        raise Again()
    if unresolved(func):
        raise CompileError()


def defined(cx: FnCtxt, name: str, captures: list[ast.expr]) -> Func:
    func = cx.funcs.get(name)
    if func is None:
        filled_within(cx, name, captures)
        captured = tuple(captured_type(cx, n, name) for n in captures)
        func = signature(cx, cx.lifted[name].node, None, captured)
        cx.enter.check_aside(cx, func)
    return func


def defined_instead(cx: FnCtxt, e: FunctionValue) -> Fix | None:
    source = cx.errors.text_at(e)
    s = statement_at(source, start(e))
    name = assigned_name(s) if isinstance(s, ast.Assign) else None
    if (
        name is None
        or not isinstance(s, ast.Assign)
        or not isinstance(s.value, ast.Lambda)
        or start(s.value) != start(e)
    ):
        return None
    body = ast.get_source_segment(source, s.value.body) or tree_text(s.value.body)
    given = f"({body})" if "\n" in body else body
    written = f"def {name}({tree_text(s.value.args)}):{INNER_LINE}return {given}"
    where = replace(span_of(s), file=span_of(e).file)
    return Fix(f"write `def {name}(...)`, whose calls give its types", Applicability.SAFE, (Edit(where, written),))


def lambda_function(cx: FnCtxt, e: FunctionValue, expected: Type | None) -> Func:
    expected = signature_of(expected)
    if expected is None and keep_table(cx, e):
        raise CompileError()
    if expected is None:
        raise error_at(e, Code.LENT_FUNCTION, UNTYPED, defined_instead(cx, e) or TELL)
    node = cx.lifted[e.func].node
    a = node.args
    own = a.args[len(e.captures) :]
    if len(own) != len(expected.params) or a.defaults or a.kwonlyargs or a.vararg or a.kwarg:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"this lambda must take {len(expected.params)} parameter(s)")
    given = node.body[0].value if isinstance(node.body[0], ast.Return) else None
    waited, ret = called_future(expected.ret), expected.ret
    if waited is not None:
        node.body, ret = awaited_body(node, waited.result), CoroT(e.func, waited.result)
    elif ret == NONE and isinstance(given, ast.Call | ast.Await):
        node.body = [placed(ast.Expr(given), node.body[0])]
    func = Func(e.func, [], ret, node, lam=True)
    captured = [captured_type(cx, n, e.func) for n in e.captures]
    for i, (arg, t) in enumerate(zip(a.args, [*captured, *expected.params], strict=True)):
        mode = captured_mode(cx, func, arg.arg) if i < len(captured) else expected.modes[i - len(captured)]
        add_param(cx, func, arg, Param(arg.arg, t, mode, captured=i < len(captured)))
    cx.funcs[e.func] = func
    return func


def takes(func: Func, given: FnT) -> bool:
    return tuple(p.type for p in func.params if not p.captured) == given.params


def lambda_return(cx: FnCtxt, e: FunctionValue, given: FnT) -> Type:
    known = cx.funcs.get(e.func) if e.func in cx.checked else None
    func = known if known is not None and takes(known, given) else lambda_function(cx, e, given)
    check_lambda(cx, func)
    if func.returned == INFERRED:
        raise CompileError()
    return value_result(func.ret)


def check_lambda(cx: FnCtxt, func: Func) -> None:
    cx.enter.check_aside(cx, func)
    check_starts_late(cx, func)


def without_parameters(cx: FnCtxt, e: FunctionValue) -> Type | None:
    if len(cx.lifted[e.func].node.args.args) > len(e.captures):
        return None
    known = cx.funcs.get(e.func) if e.func in cx.checked else None
    given = lambda_return(cx, e, FnT((), INFERRED)) if known is None else value_result(known.ret)
    return BoxFnT(may_return(FnT((), given)))


def infer_FunctionValue(cx: FnCtxt, e: FunctionValue, expected: Type | None, use: Mode) -> Type:
    lifted = cx.lifted.get(e.func)
    lam = lifted is not None and lifted.lam
    known_missing(cx, e.func)
    if lam:
        expected = expected or without_parameters(cx, e)
        func = cx.funcs.get(e.func) or lambda_function(cx, e, expected)
        check_lambda(cx, func)
    else:
        func = defined(cx, e.func, e.captures) if lifted is not None else cx.funcs[e.func]
    owned = isinstance(present(expected), BoxFnT) or (expected is None and not lam)
    if not owned and not isinstance(expected, FnT):
        wanted_class = present(expected)
        advice = callback_fix(cx, wanted_class.name if isinstance(wanted_class, DynT) else None) or help_only(PASSED)
        raise error_at(e, Code.LENT_FUNCTION, f"the function `{e.text}` is not a value here", advice)
    func.lendable = False
    if func.lends:
        message = f"the function `{e.text}` lends its result as `borrow[...]`, which a `Callable[...]` does not say"
        raise error_at(e, Code.LENT_FUNCTION, message, help_only(COPY_RESULT))
    wanted = signature_of(expected)
    if unresolved(func):
        note_taken(cx, func, func.params[len(e.captures) :], wanted or FnT((), NONE))
        raise CompileError()
    if wanted is not None and not lam and filled_by_call(func, func.params[len(e.captures) :], wanted):
        value = cx.bound_values[e] = filling(cx, e, func, wanted)
        cx.uses[value] = Mode.READ
        t = cx.types[value] = infer_FunctionValue(cx, value, expected, use)
        return t
    for name, p in zip(e.captures, func.params, strict=False):
        if owned:
            owned_capture(cx, e, func, name, p)
        else:
            cx.enter.expr(cx, name, p.type, Mode.READ if p.mode is Mode.OWN else p.mode)
    own = func.params[len(e.captures) :]
    sig = function_type(cx, e, func, [p for p in own if p.kind is ParamKind.POSITIONAL] if e.handed else own)
    return BoxFnT(may_return(sig)) if owned else ClosureT(func.name, sig)


def filled_by_call(func: Func, own: list[Param], wanted: FnT) -> bool:
    if func.generator or func.receiver or func.coroutine != gives_future(wanted):
        return False
    count = len(wanted.params)
    placed_params = [p for p in own if p.kind is ParamKind.POSITIONAL]
    left = [*placed_params[count:], *(p for p in own if p.kind is ParamKind.KEYWORD)]
    taken = count <= len(placed_params) or any(p.kind is ParamKind.PACKED for p in own)
    takes = callable_of([(p.type, p.mode) for p in placed_params], value_result(func.ret))
    pairs = list(zip(takes.modes, wanted.modes, strict=False))
    direct = len(placed_params) == len(own) == count and all(mine is given for mine, given in pairs)
    fits = all(mine in (Mode.READ, given) for mine, given in pairs)
    return taken and fits and not direct and all(p.default is not None for p in left)


def filling(cx: FnCtxt, e: FunctionValue, func: Func, wanted: FnT) -> FunctionValue:
    count, taken = len(wanted.params), "".join(mode.value[0] for mode in wanted.modes)
    name = nested(cx.current().name, f"{LAMBDA}${order_of(e)[0]}_{e.lineno}_{e.col_offset}_{count}{taken}")
    if name not in cx.lifted:
        given = [*(n.id for n in e.captures if isinstance(n, ast.Name)), *(f"$a{i}" for i in range(count))]
        call = placed(ast.Call(loaded(func.name, e), [loaded(n, e) for n in given], []), e)
        changes = cx.lifted[func.name].changes if func.name in cx.lifted else frozenset[str]()
        node = calling(name, given, call, e)
        if not func.patterns:
            vars(node)[MEANT] = func.name
        cx.lifted[name] = Lifted(node, len(e.captures), True, changes)
        settle_names(cx, node)
    value = FunctionValue(name, e.captures, e, e.text, e.unstable)
    value.changed, value.shared = e.changed, e.shared
    return value


def calling(name: str, params: list[str], call: ast.expr, at: ast.expr) -> ast.FunctionDef:
    node = template()
    node.name = name
    node.args = ast.arguments(
        posonlyargs=[],
        args=[placed(ast.arg(p), at) for p in params],
        vararg=None,
        kwonlyargs=[],
        kw_defaults=[],
        kwarg=None,
        defaults=[],
    )
    node.body = [placed(ast.Return(call), at)]
    return placed(node, at)


def stores_field(node: ast.FunctionDef, field: str, apart: str) -> bool:
    return any(a.attr == field and not named(a.value, (apart,)) for a in stored_attributes(node))


def set_after_init(cx: FnCtxt, name: str) -> bool:
    field, owner = name.removeprefix(FIELD_LOCAL), cx.current().owner
    if field == name:
        return False
    kin = set[str]() if owner is None else {owner, *extending(cx, owner)}
    kin |= {cx.classes[cls].node.name for cls in kin}
    for func in (f for f in cx.funcs.values() if f.owner in kin or not of_library(f)):
        other = func.receiver and func.params and func.owner not in kin
        again = [n for n in walk(func.node) if rebound_name(n) and n.id == name] if func.owner in kin else []
        if len(again) > 1 or stores_field(func.node, field, func.params[0].name if other else ""):
            return True
    return any(stores_field(lifted.node, field, "") for lifted in cx.lifted.values())


def owned_capture(cx: FnCtxt, e: FunctionValue, func: Func, name: ast.expr, p: Param) -> None:
    assert isinstance(name, ast.Name)
    if name.id in e.shared and p.mode is Mode.INOUT:
        raise error_at(
            name,
            Code.SHARED_REFERENCE,
            f"`{e.text}` changes `{name.id}`, and CPython's function would share that variable with the code "
            f"around it, while `{e.text}` keeps a value of its own",
            help_only(
                f"use `{name.id}` only before `{e.text}` is made, and make `{e.text}` once outside any loop, "
                f"or call `{e.text}` only where it is written"
            ),
        )
    if func.coroutine and p.mode is Mode.INOUT:
        raise error_at(
            name,
            Code.SHARED_REFERENCE,
            f"`{e.text}` is kept and changes `{name.id}`, and two of its coroutines that wait at once would both "
            f"hold `{name.id}` to change it",
            help_only(f"move `{name.id}` to the top of the file, as tasks share module values only"),
        )
    if name.id in e.shared and (name.id in e.unstable or set_after_init(cx, name.id)):
        raise error_at(
            name,
            Code.SHARED_REFERENCE,
            f"`{name.id}` is assigned again, in a loop or by another function, and CPython's function would read "
            f"its latest value, while `{e.text}` keeps the value `{name.id}` has when it is made",
            help_only("make the function in a helper that takes the value as a parameter"),
        )
    if isinstance(p.type, FnT):
        owned_function(cx, name)
    held = variable(cx, name)[1]
    if held is not None and held.kind is Kind.BORROW and not immutable(p.type):
        message = f"`{e.text}` is kept and keeps `{name.id}`, which borrows a field or a list element"
        advice = f"copy the value where `{name.id}` is given it: `{name.id} = {copy_call(p.type, 'VALUE')}`"
        if name.id.startswith("$"):
            advice = f"give the function a copy: `{copy_call(p.type, name.id)}`"
        raise error_at(e, Code.MOVE_OUT_OF_BORROW, message, help_only(advice))
    cx.enter.expr(cx, name, p.type, Mode.OWN)


def owned_function(cx: FnCtxt, e: ast.expr) -> None:
    func = cx.current()
    param = next((p for p in func.params if isinstance(e, ast.Name) and p.name == e.id and not p.captured), None)
    if param is None or param.name in func.patterns:
        raise error_at(
            e,
            Code.LENT_FUNCTION,
            LENT_STORED.format(name=source_text(e)),
            help_only("take it as `own[Callable[...]]` or call it where it is lent"),
        )
    message = KEEPS.format(name=param.name)
    raise error_at(e, Code.READONLY_PARAMETER, message, contract_fix(cx, func.name, param, Mode.OWN))


def require_concrete_function(e: FunctionValue, func: Func) -> None:
    if func.patterns and func.template is None:
        raise error_at(
            e,
            Code.LENT_FUNCTION,
            f"`{source_text(e)}` is generic, so typethon compiles a copy only for the types a call passes",
            help_only(f"pass a lambda that calls `{source_text(e)}`, or a function whose parameters name their types"),
        )


def function_type(cx: FnCtxt, e: FunctionValue, func: Func, params: list[Param]) -> FnT:
    require_settled(cx, func, e)
    require_concrete_function(e, func)
    for p in params:
        if p.kind is not ParamKind.POSITIONAL:
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                f"`{source_text(e)}` cannot be passed as a function value: its parameter `{p.name}` is keyword-only",
                help_only("a `Callable[...]` passes each argument by position"),
            )
    if func.generator or func.receiver:
        what = "a generator" if func.generator else "a method"
        raise error_at(
            e, Code.LENT_FUNCTION, f"`{source_text(e)}` is {what}, which cannot be passed as a function value"
        )
    return callable_of([(p.type, p.mode) for p in params], value_result(func.ret))


def lent_function(cx: FnCtxt, e: ast.expr, t: ClosureT | BoxFnT, expected: FnT) -> FnT:
    if t.sig != expected or not (inside_library(e) or fits(t.sig, expected)):
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            f"`{e.id if isinstance(e, ast.Name) else source_text(e)}` is {show(t)}, "
            f"but this parameter takes {show(expected)}",
            help_only(f"write the parameter `{show(t.sig)}`") if t.sig.params == expected.params else None,
        )
    cx.views[e] = expected
    return expected


def local_call(cx: FnCtxt, e: ast.Call, name: str) -> Type | None:
    if name in cx.lifted:
        func = defined(cx, name, e.args[: cx.lifted[name].captures])
        return cx.enter.invoke(cx, e, func, func.params, f"`{shown_name(name)}`")
    assert isinstance(e.func, ast.Name)
    var = visible(cx, e.func)
    t = None if var is None else narrowed_type(cx, e.func, var.type)
    return call_value(cx, e, t) if isinstance(t, FnT | BoxFnT) else None


def call_value(cx: FnCtxt, e: ast.Call, t: FnT | BoxFnT, typed: bool = False) -> Type:
    sig = t.sig if isinstance(t, BoxFnT) else t
    what = f"`{source_text(e.func)}`"
    if e.keywords:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes its arguments by position")
    if e in cx.arguments and cx.arguments[e][:1] == [e.func]:
        del cx.arguments[e]
    typed_arguments(cx, e, [*sig.taken], what)
    if not typed:
        cx.enter.expr(cx, e.func, t, Mode.READ)
    cx.arguments[e] = [e.func, *e.args]
    cx.calls[e] = Intrinsic.CALL
    return sig.ret


def call_expression(cx: FnCtxt, e: ast.Call) -> Type | None:
    t = cx.enter.expr(cx, e.func, None, Mode.READ)
    if is_open(t):
        return call_open(cx, e, t)
    if method_named(cx, t, "__call__") is not None:
        return None
    if not isinstance(t, BoxFnT):
        raise error_at(e, Code.INVALID_CALL, f"`{source_text(e.func)}` is {show(t)}, which is not a function")
    return call_value(cx, e, t, True)


def call_field(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    t = cx.enter.expr(cx, f, None, Mode.READ)
    if not isinstance(t, BoxFnT):
        raise error_at(
            e,
            Code.INVALID_CALL,
            f"`{source_text(f)}` may be None here",
            help_only(f"test `{source_text(f)} is not None` before calling it"),
        )
    return call_value(cx, e, t, True)


def unlent(cx: FnCtxt, e: ast.Name, t: Type, expected: Type | None, use: Mode) -> None:
    if not isinstance(t, FnT) or isinstance(expected, FnT):
        return
    if isinstance(present(expected), BoxFnT) or use is Mode.OWN:
        owned_function(cx, e)
    raise error_at(e, Code.LENT_FUNCTION, f"the function `{e.id}` is not a value here", help_only(PASSED))

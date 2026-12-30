import ast
from collections.abc import Callable, Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, already_named, error_at, help_only
from typethon.middle.contracts import result_error
from typethon.middle.function_names import INIT, UNKNOWN, shown_name
from typethon.middle.near_names import last_word_as, near_fix, written_names
from typethon.middle.program import Class, Func, Var
from typethon.middle.types import LOST, NONE, PRIMS, CoroT, IterT, Kind, Type
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none
from typethon.syntax.new_nodes import loaded, store_name
from typethon.syntax.scopes import names_module, own_parameters
from typethon.syntax.walk import walk
from typethon.typeck.annotations import GENERICS, named_classes
from typethon.typeck.lineage import PENDING
from typethon.typeck.param_evidence import Evidence, one_of
from typethon.typeck.renames import free_of_definition, free_of_taken
from typethon.typeck.state import FnCtxt
from typethon.validate.builtin_names import BUILTINS, undefined
from typethon.validate.function_rules import values_returned
from typethon.validate.imports import CORE_MODULES, IMPORTED_NAMES

RESERVED = BUILTINS | set(PRIMS) | set(GENERICS) | (set(IMPORTED_NAMES) - {"field"}) | set(CORE_MODULES)
RESERVED |= {"None", "True", "False"}
UNSHADOWED = {*PRIMS, *GENERICS}
UNSETTLED = "`{name}` is used before a `return` of its own gives its type, so its return type is not known here"
UNSETTLED_FIX = "write its return type after the parameters, or give it a `return` that does not use it first"
UNBUILT = "the return type of `{name}` is needed before the module values are built, so it must be written"
UNBUILT_FIX = help_only("write its return type after the parameters")


def known_missing(cx: FnCtxt, name: str) -> None:
    unsigned = cx.errors.found and name not in cx.funcs and any(func.name == name for func in cx.module.funcs)
    if name == UNKNOWN or name in cx.errors.gone or unsigned:
        raise CompileError()


def visible(cx: FnCtxt, e: ast.Name) -> Var | None:
    apart = e in cx.defaulted and cx.current() is not cx.funcs.get(INIT)
    held = None if apart else cx.current().vars.get(cx.bindings.key(e))
    return held or module_value(cx, e)


def module_value(cx: FnCtxt, e: ast.Name) -> Var | None:
    func, init = cx.current(), cx.funcs.get(INIT)
    if init is None or func is init or e.id not in cx.module.values or cx.bindings.key(e) != e.id:
        return None
    if e not in cx.defaulted and not any(n.id == e.id for n in cx.free[func.node]):
        return None
    if cx.bindings.key(e) not in init.vars:
        cx.enter.check_aside(cx, init)
    built = init.vars.get(e.id)
    if built is None and e.id in init.waiting:
        raise CompileError()
    if built is None:
        assert init.node in cx.errors.broken or cx.errors.found
        raise CompileError()
    func.vars[e.id] = Var(Kind.GLOBAL, built.type, e.id)
    return func.vars[e.id]


CLASS_PATH = "$path"


def unshown_class(e: ast.expr) -> CompileError:
    return error_at(
        e,
        Code.INVALID_CALL,
        "`type(x)` is only supported as `type(x).__name__` and where a class of the program or a builtin is shown",
        help_only("compare `type(x).__name__` with a name, or test a class with `isinstance(x, C)`"),
    )


def is_type_call(cx: FnCtxt, e: ast.expr) -> bool:
    if not (isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "type"):
        return False
    taken = (*cx.funcs, *cx.classes, *cx.enums, *cx.record_nodes, *cx.lifted)
    return "type" not in taken and cx.bindings.key(e.func) not in cx.current().vars


def names_function(cx: FnCtxt, value: ast.expr) -> bool:
    if not isinstance(value, ast.Name) or value.id not in cx.funcs:
        return False
    return value in cx.defaulted or cx.bindings.key(value) not in cx.current().vars


def has_parameter(func: Func, name: str) -> bool:
    return any(arg.arg == name for arg in own_parameters(func.node.args))


def shadowable(name: str, func: Func | None) -> bool:
    if func is None or func.name == INIT:
        return False
    calls = [n.func for n in walk(func.node) if isinstance(n, ast.Call) and called_name(n) == name]
    return has_parameter(func, name) or all(names_module(f) for f in calls)


def is_field_parameter(name: str, func: Func | None, classes: Mapping[str, Class]) -> bool:
    owner = classes.get(func.owner or "") if func is not None else None
    if func is None or owner is None or func.node.name != "__init__" or func.node.lineno != owner.node.lineno:
        return False
    return has_parameter(func, name)


def declare(cx: FnCtxt, func: Func, node: ast.Name | ast.arg, kind: Kind, t: Type) -> None:
    name = node.id if isinstance(node, ast.Name) else node.arg
    check_name(cx, name, node, func)
    shown = source_text(node) if name.startswith("$") else name
    func.vars[cx.bindings.key(node) if isinstance(node, ast.Name) else name] = Var(kind, t, shown)


def names_exception(cx: FnCtxt, name: str) -> bool:
    taken = name in cx.current().vars or name in cx.funcs
    return not taken and cx.exceptions.holds(name)


def named_variable(cx: FnCtxt, value: ast.expr) -> Var | None:
    return variable(cx, value)[1] if isinstance(value, ast.Name) else None


def not_type_var(cx: FnCtxt, node: ast.Name) -> None:
    if node.id in cx.type_vars:
        raise error_at(
            node,
            Code.INVALID_GENERIC,
            f"`{node.id}` is a type variable; it names a type only in an annotation",
            help_only("call or test the concrete type that the function takes"),
        )


def names_value(cx: FnCtxt, name: str) -> bool:
    return name in cx.new_types or name in cx.enums or names_exception(cx, name)


def is_lambda_func(cx: FnCtxt, func: Func) -> bool:
    lifted = cx.lifted.get(func.name)
    return lifted is not None and lifted.lam


def shown_result(cx: FnCtxt, func: Func) -> Fix | None:
    evidence, given = Evidence(cx, func), values_returned(func.node)
    shown = (
        NONE if type(func.ret) is not IterT and all(map(is_none, given)) else one_of(list(map(evidence.type_of, given)))
    )
    return None if shown is None else result_error(cx.errors, func, shown).diagnostics[0].fix


def require_settled(cx: FnCtxt, func: Func, at: ast.AST) -> None:
    if not func.unsettled or is_lambda_func(cx, func):
        return
    if reads_unbuilt(cx, func):
        raise error_at(
            at,
            Code.MISSING_ANNOTATION,
            UNBUILT.format(name=shown_name(func.name)),
            shown_result(cx, func) or UNBUILT_FIX,
        )
    cx.enter.check_aside(cx, func)
    if not func.unsettled:
        return
    if func.node in cx.errors.broken:
        raise CompileError()
    if type(func.ret) is not IterT and all(map(is_none, values_returned(func.node))):
        func.ret = CoroT(func.ret.func, NONE) if isinstance(func.ret, CoroT) else NONE
        return
    message = UNSETTLED.format(name=shown_name(func.name))
    raise error_at(at, Code.MISSING_ANNOTATION, message, shown_result(cx, func) or help_only(UNSETTLED_FIX))


def reads_unbuilt(cx: FnCtxt, func: Func) -> bool:
    if INIT not in cx.funcs or INIT in cx.checked:
        return False
    return any(n.id in cx.module.values for n in cx.free.get(func.node, []))


def check_name(cx: FnCtxt, name: str, node: ast.AST, func: Func | None = None) -> None:
    func = func or cx.func
    of_field = name in cx.reserved and is_field_parameter(name, func, cx.classes)
    named_here = of_field or name in cx.shadowed or (name in cx.funcs and func is not None)
    free = named_here and shadowable(name, func)
    if named_here and not free and func is not None and func.name != INIT:
        message = f"`{name}` is assigned here, so CPython calls the variable where this function calls `{name}(...)`"
        raise error_at(node, Code.NAME_CONFLICT, message, help_only("choose another variable name"))
    modules = cx.module.module_names & cx.libraries.whole
    kinds = (cx.classes, cx.enums, cx.record_nodes, cx.type_aliases, cx.new_types, modules)
    taken = (name in cx.reserved or named_here) and not free
    if taken or any(name in kind for kind in kinds):
        top = func is not None and func.name == INIT
        freed = free_of_definition(cx, node, name) if top else free_of_taken(cx, node, name)
        raise already_named(node, name, "variable", freed)


def variable(cx: FnCtxt, target: ast.Name) -> tuple[Func, Var | None]:
    require_known(cx, target)
    func = cx.current()
    return func, func.vars.get(cx.bindings.key(target))


def require_known(cx: FnCtxt, e: ast.Name) -> None:
    key = cx.bindings.key(e)
    held = cx.current().vars.get(key)
    if key in cx.poisoned or (held is not None and held.type in (LOST, PENDING)):
        raise CompileError()


def undefined_name(cx: FnCtxt, e: ast.Name) -> CompileError:
    message = f"`{e.id}` is not defined"
    return undefined(e, e.id, Code.UNRESOLVED_REFERENCE, message, of_receiver(cx, e) or near_variable(cx, e))


def of_receiver(cx: FnCtxt, e: ast.Name) -> Fix | None:
    func = cx.current()
    owner = cx.classes.get(func.owner or "")
    if owner is None or not func.receiver or func.node.name == "__init__" or not func.node.args.args:
        return None
    if e.id not in (*owner.fields, *cx.constructed.get(owner.name, ())) and f"{owner.name}.{e.id}" not in cx.funcs:
        return None
    written = f"{func.node.args.args[0].arg}.{e.id}"
    return last_word_as(cx.errors, e, e.id, written, f"write `{written}`")


def near_variable(cx: FnCtxt, e: ast.Name) -> Fix | None:
    local = [var.name for var in cx.current().vars.values()]
    named = [*local, *cx.module.constants, *cx.module.values, *cx.funcs, *named_classes(cx)]
    return near_fix(cx.errors, e, e.id, [*written_names(cx.errors, e, named), *BUILTINS])


def named_place(cx: FnCtxt, name: str) -> Callable[[ast.expr], bool]:
    return lambda e: isinstance(e, ast.Name) and cx.bindings.key(e) == name


def held_read(cx: FnCtxt, e: ast.expr, times: int) -> list[ast.expr]:
    local = f"$t{cx.fresh()}"
    first = placed(ast.NamedExpr(store_name(local, e), e), e)
    return [first, *(loaded(local, e) for _ in range(times - 1))]

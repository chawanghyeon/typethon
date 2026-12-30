import ast
from collections import Counter
from collections.abc import Callable, Container
from dataclasses import dataclass, field, replace
from typing import TypeGuard, TypeVar, cast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.lowering.exits import PLAIN, Exit, Method, exit_of, lower_exit, transform
from typethon.lowering.stores import bodies_of
from typethon.middle.function_names import UNKNOWN
from typethon.middle.special import MANAGES, RETURNS_SELF
from typethon.middle.types import CATCH_ALL
from typethon.syntax.annotation_parts import immutable, named_base, subscripts, unquoted
from typethon.syntax.arguments import Mismatch, MismatchKind, Parameters, bind, fixed_parameters
from typethon.syntax.astutil import fill_parameter, is_coroutine, placed
from typethon.syntax.calls import called_name
from typethon.syntax.contracts import INOUT, contract_of
from typethon.syntax.declarations import decorated_by, functions_by_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.flow import first_return
from typethon.syntax.names import names_of
from typethon.syntax.new_nodes import assigning, called, called_method, deleting, loaded, store_name
from typethon.syntax.rebinding import start
from typethon.syntax.scopes import assignments_of, bound_names, parameter_names, second_copy
from typethon.syntax.statements import only_name, replaced_in, yielding
from typethon.syntax.substitution import renamed_within
from typethon.syntax.walk import Transformer, children, copied, nodes_in, own_nodes, walk
from typethon.validate.annotation_names import is_callable
from typethon.validate.class_shape import (
    CANCELLED_EXIT,
    RAISED_EXIT,
    class_bases,
    is_async_context_manager,
    is_context_manager,
)
from typethon.validate.function_rules import declare_global, declared_global
from typethon.validate.generator_types import yields
from typethon.validate.module import Module

N = TypeVar("N", bound=ast.AST)
ENTERS = {False: "__enter__", True: "__aenter__"}
EXITS = {False: "__exit__", True: "__aexit__"}
CLOSES = {False: "close", True: "aclose"}
MANAGERS = (
    "a `with` takes a call of a class with `__enter__` and `__exit__`, of a function annotated to return one, "
    "of a `@contextmanager` function or of `open`"
)
ASYNC_MANAGERS = (
    "an `async with` takes an object of a class with `__aenter__` and `__aexit__`, `aclosing(...)` or an "
    "`@asynccontextmanager` function"
)


@dataclass(frozen=True)
class ClassManager:
    alias: bool
    cancels: bool = False
    raises: bool = False
    gives_other: bool = False
    leaves: Exit = PLAIN


@dataclass(frozen=True)
class GeneratorManager:
    swallows: bool
    unit: bool


@dataclass
class Managers:
    classes: dict[bool, dict[str, ClassManager]] = field(default_factory=lambda: {False: {}, True: {}})
    generators: dict[str, GeneratorManager] = field(default_factory=dict)
    inlined: dict[str, ast.FunctionDef] = field(default_factory=dict)
    entered: set[ast.Call] = field(default_factory=set)
    given: dict[str, list[tuple[str, ast.expr]]] = field(default_factory=dict)
    makers: dict[str, str] = field(default_factory=dict)
    methods: dict[str, set[str]] = field(default_factory=dict)
    parts: dict[str, set[tuple[str | None, ...]]] = field(default_factory=dict)
    refused: set[str] = field(default_factory=set)


class Returned(Transformer):
    def __init__(self, receiver: str, method: str = "__enter__") -> None:
        self.receiver = receiver
        self.method = method

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        return node

    def visit_Return(self, node: ast.Return) -> ast.Return:
        if node.value is not None and not named(node.value, (self.receiver,)):
            raise error_at(
                node,
                Code.INVALID_RETURN_TYPE,
                f"`{self.method}` returns `{self.receiver}`, which the name after `as` stands for",
                help_only("return something else only from an `__enter__` annotated with another type"),
            )
        node.value = None
        return node


def lower_enter(method: Method, owner: str) -> bool:
    a = method.args
    if len(a.args) != 1 or a.vararg or a.kwonlyargs or a.defaults:
        raise error_at(method, Code.INVALID_ARGUMENTS, f"`{method.name}` takes only `self`")
    assert method.returns is not None
    returns = unquoted(method.returns)
    if not named(returns, ("Self", owner)):
        return False
    transform(method, Returned(a.args[0].arg, method.name))
    method.returns = placed(ast.Constant(None), method.returns)
    vars(method)[RETURNS_SELF] = True
    return True


def collect_class(cls: ast.ClassDef, managers: Managers, leaves: Exit) -> None:
    methods = functions_by_name(cls.body)
    for asynchronous in (False, True):
        enter, leave = methods.get(ENTERS[asynchronous]), methods.get(EXITS[asynchronous])
        if enter is None and leave is None:
            continue
        if enter is None or leave is None:
            raise error_at(
                enter or leave or cls,
                Code.INVALID_CLASS_DEFINITION,
                f"`{cls.name}` defines `{ENTERS[asynchronous]}` or `{EXITS[asynchronous]}` without the other",
            )
        cancels, raises = (asynchronous and name in methods for name in (CANCELLED_EXIT, RAISED_EXIT))
        given = enter.returns is not None and not is_none(enter.returns)
        alias = lower_enter(enter, cls.name)
        managers.classes[asynchronous][cls.name] = ClassManager(alias, cancels, raises, given and not alias, leaves)
        lower_exit(leave, leaves)


def family_exits(module: Module) -> dict[str, Exit]:
    roots: dict[str, str] = {}
    found: dict[str, Exit] = {}
    for cls in module.classes:
        root = next((roots[base] for base in class_bases(cls) if base in roots), cls.name)
        roots[cls.name] = root
        methods = functions_by_name(cls.body)
        for method in (methods[name] for name in EXITS.values() if name in methods):
            found[root] = found.get(root, Exit()).beside(exit_of(method))
    return {name: found.get(root, Exit()) for name, root in roots.items()}


def yield_statement(func: ast.FunctionDef, decorator: str = "contextmanager") -> ast.Expr:
    nodes = own_nodes(func)
    found = [n for n in nodes if isinstance(n, ast.Yield | ast.YieldFrom)]
    statements = [
        n for n in nodes if isinstance(n, ast.Expr) and n.value in found[:1] and isinstance(n.value, ast.Yield)
    ]
    if not yields(func) or len(found) != 1 or len(statements) != 1:
        raise error_at(
            func,
            Code.INVALID_GENERATOR,
            f"`{func.name}` is a `@{decorator}` function, which yields exactly once, as a statement",
        )
    return statements[0]


def encloses(body: list[ast.stmt], point: ast.Expr) -> bool:
    return any(point is n for s in body for n in walk(s))


def stores(nodes: list[ast.stmt], name: str) -> int:
    return sum(not isinstance(n.ctx, ast.Load) for n in names_of(nodes, name))


def given_last(body: list[ast.stmt], point: ast.Expr, name: str, given: bool = False) -> bool:
    for s in body:
        if s is point:
            return given
        if isinstance(s, ast.With | ast.AsyncWith) and encloses(s.body, point):
            target = s.items[-1].optional_vars
            return given_last(s.body, point, name, isinstance(target, ast.Name) and target.id == name)
        if isinstance(s, ast.Try) and encloses(s.body, point):
            return given_last(s.body, point, name, given)
        given = isinstance(s, ast.Assign | ast.AnnAssign) and stores([s], name) > 0
    return False


def completes(handler: ast.ExceptHandler) -> bool:
    return not isinstance(handler.body[-1], ast.Raise) or any(leaving(s, False) for s in handler.body)


def handles_yield(func: ast.FunctionDef, point: ast.Expr) -> bool:
    around = [n for n in own_nodes(func) if isinstance(n, ast.Try) and encloses(n.body, point)]
    return any(completes(h) for t in around for h in t.handlers)


def swallowing(managers: Managers) -> set[str]:
    classes = [pair for known in managers.classes.values() for pair in known.items()]
    generators = {name for name, manager in managers.generators.items() if manager.swallows}
    return generators | {name for name, manager in classes if manager.leaves.swallows}


def items_around(func: ast.FunctionDef, point: ast.Expr) -> list[ast.withitem]:
    around = [n for n in own_nodes(func) if isinstance(n, ast.With) and encloses(n.body, point)]
    return [item for w in around for item in w.items]


def managers_around(func: ast.FunctionDef, managers: Managers) -> set[str | None]:
    kept = kept_managers(func, managers)
    given = [item.context_expr for item in items_around(func, yield_statement(func))]
    return {kept.get(e.id) if isinstance(e, ast.Name) else class_made(managers, e) for e in given}


def spread_swallowing(managers: Managers, entered: list[ast.FunctionDef]) -> None:
    around = {func.name: managers_around(func, managers) for func in entered}
    growing = True
    while growing:
        known = swallowing(managers)
        found = [name for name, inside in around.items() if name not in known and inside & known]
        for name in found:
            managers.generators[name] = replace(managers.generators[name], swallows=True)
        growing = bool(found)


def lower_generator(func: ast.FunctionDef) -> GeneratorManager:
    point = yield_statement(func)
    assert isinstance(point.value, ast.Yield)
    returns = func.returns
    unit = isinstance(returns, ast.Subscript) and named(returns.value, ("Iterator",)) and is_none(returns.slice)
    if unit:
        assert isinstance(returns, ast.Subscript)
        returns.slice = placed(loaded("bool", returns.slice), returns.slice)
        if point.value.value is None or is_none(point.value.value):
            point.value.value = placed(ast.Constant(False), point)
    func.decorator_list = []
    vars(func)[MANAGES] = not unit
    return GeneratorManager(handles_yield(func, point), unit)


def entered_once(func: ast.FunctionDef, point: ast.Expr) -> None:
    nodes = own_nodes(func)
    if any(isinstance(n, ast.For | ast.AsyncFor | ast.While) and encloses(n.body, point) for n in nodes):
        raise error_at(
            point,
            Code.INVALID_GENERATOR,
            f"the `yield` of `{func.name}` stands in a loop, and the block of an `async with` runs once",
            help_only("leave the loop first, with the value kept in a variable, and write the `yield` after it"),
        )
    handled = [n.body for n in nodes if isinstance(n, ast.ExceptHandler)]
    ended = [n.finalbody for n in nodes if isinstance(n, ast.Try)]
    if any(encloses(body, point) for body in [*handled, *ended]):
        raise error_at(
            point,
            Code.INVALID_GENERATOR,
            f"the `yield` of `{func.name}` stands in an `except` or a `finally`, and the block of an `async with` runs "
            "in its caller, which handles no exception of the manager",
            help_only("keep what the `yield` gives in a variable and write the `yield` after the `try`"),
        )


def stands_in_its_try(func: ast.FunctionDef, point: ast.Expr) -> bool:
    nodes = own_nodes(func)
    looped = [n.body for n in nodes if isinstance(n, ast.For | ast.While | ast.ExceptHandler)]
    ended = [n.finalbody for n in nodes if isinstance(n, ast.Try)]
    return not any(encloses(body, point) for body in [*looped, *ended])


def gives_shared(func: ast.FunctionDef, unchanging: Container[str]) -> bool:
    item = func.returns.slice if isinstance(func.returns, ast.Subscript) else None
    return item is None or immutable(unquoted(item), unchanging)


def left_with(func: ast.FunctionDef, point: ast.Expr, name: str, managers: Managers) -> bool:
    items = [(item.context_expr, item.optional_vars) for item in items_around(func, point)]
    own = {cls for cls, manager in managers.classes[False].items() if manager.alias}
    return any(named(e, (name,)) or (named(to, (name,)) and class_made(managers, e) in own) for e, to in items)


def lends_its_own(func: ast.FunctionDef, unchanging: Container[str], managers: Managers) -> bool:
    point, args = yield_statement(func), func.args
    given = yielded_value(point)
    if not isinstance(given, ast.Name) or gives_shared(func, unchanging) or not stands_in_its_try(func, point):
        return False
    plain = not (args.vararg or args.kwarg or args.kwonlyargs) and first_return(func) is None
    changed = any(a.annotation is not None and contract_of(a.annotation)[0] == INOUT for a in args.args)
    inside = [n for n in own_nodes(func) if isinstance(n, ast.Name) and n.id == given.id]
    again = any(start(n) > start(given) for n in inside) or left_with(func, point, given.id, managers)
    return plain and not changed and again and func.name not in {called_name(n) for n in own_nodes(func)}


def checked_async_manager(func: ast.FunctionDef) -> ast.FunctionDef:
    args = func.args
    entered_once(func, yield_statement(func, "asynccontextmanager"))
    if not is_coroutine(func):
        raise error_at(func, Code.INVALID_ASYNC, f"`{func.name}` is an `@asynccontextmanager`, so it is `async def`")
    if args.vararg or args.kwarg or args.kwonlyargs:
        raise error_at(
            func, Code.INVALID_ARGUMENTS, f"`{func.name}` takes plain parameters, as an `async with` calls it"
        )
    returned = first_return(func)
    if returned is not None:
        raise error_at(
            returned,
            Code.INVALID_RETURN_TYPE,
            f"`{func.name}` is an `@asynccontextmanager`, which runs in its caller and does not return",
        )
    func.decorator_list = []
    return func


def collect_aiter(cls: ast.ClassDef) -> None:
    for method in [m for m in cls.body if isinstance(m, ast.FunctionDef) and m.name == "__aiter__"]:
        plain = len(method.args.args) == 1 and not is_coroutine(method) and not yields(method)
        if not (plain and method.returns is not None and named(unquoted(method.returns), ("Self", cls.name))):
            raise error_at(
                method,
                Code.INVALID_CLASS_DEFINITION,
                f"`__aiter__` of `{cls.name}` takes only `self` and returns `Self`, which `async for` loops over",
                help_only("write `def __aiter__(self) -> Self:` and `return self`"),
            )
        cls.body.remove(method)


def collect_function(module: Module, func: ast.FunctionDef, managers: Managers) -> None:
    if is_context_manager(func) and lends_its_own(func, module.unchanging(), managers):
        func.decorator_list = []
        managers.inlined[func.name] = func
        module.funcs.remove(func)
    elif is_context_manager(func):
        managers.generators[func.name] = lower_generator(func)
    elif is_async_context_manager(func):
        managers.inlined[func.name] = checked_async_manager(func)
        module.funcs.remove(func)
    elif (made := result_class(func)) in managers.classes[False]:
        managers.makers[func.name] = made


def result_class(func: ast.FunctionDef) -> str | None:
    if func.returns is not None:
        return named_base(func.returns)
    made = {called_name(n.value) for n in own_nodes(func) if isinstance(n, ast.Return) and n.value is not None}
    return made.pop() if len(made) == 1 else None


def collect_parts(module: Module, managers: Managers) -> None:
    methods = [f for cls in module.classes for f in functions_by_name(cls.body).values()]
    for func in [*methods, *module.funcs]:
        if isinstance(func.returns, ast.Subscript) and named_base(func.returns) == "tuple":
            managers.parts.setdefault(func.name, set()).add(tuple(map(named_base, subscripts(func.returns))))


def collect_methods(module: Module, managers: Managers) -> None:
    for cls in module.classes:
        for name, method in functions_by_name(cls.body).items():
            made = None if method.returns is None else named_base(method.returns)
            if made in managers.classes[False] and not decorated_by(method, "property"):
                managers.methods.setdefault(name, set()).add(made)


def collect_managers(module: Module, managers: Managers, errors: Diagnostics) -> None:
    leaves = family_exits(module)
    for cls in module.classes:
        with errors.within():
            managers.refused.add(cls.name)
            collect_class(cls, managers, leaves[cls.name])
            collect_aiter(cls)
            managers.refused.remove(cls.name)
    collect_methods(module, managers)
    collect_parts(module, managers)
    for func in list(module.funcs):
        with errors.within():
            managers.refused.add(func.name)
            collect_function(module, func, managers)
            managers.refused.remove(func.name)
    lost = {UNKNOWN, *errors.gone, *managers.refused}
    managers.refused |= lost | {func.name for func in module.funcs if result_class(func) in lost}
    spread_swallowing(managers, [func for func in module.funcs if func.name in managers.generators])


class Spliced(Transformer):
    def __init__(self, marker: ast.Expr, body: list[ast.stmt]) -> None:
        self.marker = marker
        self.body = body

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        return self.body if node is self.marker else node


def stable(body: list[ast.stmt], name: str) -> None:
    found = assignments_of(body, name)
    if found:
        raise error_at(
            found[0],
            Code.INVALID_ASSIGNMENT,
            f"the `with` uses `{name}` again when it ends, so it is not assigned inside",
            help_only("assign the value to another name"),
        )


def leaving(node: ast.AST, looped: bool) -> ast.stmt | None:
    if isinstance(node, ast.Return) or (isinstance(node, ast.Break | ast.Continue) and not looped):
        return node
    if isinstance(node, ast.FunctionDef | ast.Lambda):
        return None
    inside = looped or isinstance(node, ast.For | ast.AsyncFor | ast.While)
    return next((s for child in children(node) if (s := leaving(child, inside)) is not None), None)


def stays_inside(body: list[ast.stmt]) -> None:
    for s in body:
        found = leaving(s, False)
        if found is not None:
            word = type(found).__name__.lower()
            raise error_at(
                found,
                Code.UNSUPPORTED_SYNTAX,
                f"`{word}` inside `finally` drops the exception that is being raised, and Python 3.14 warns about it",
                help_only(f"move the `{word}` after the `try`"),
            )


def yielded_value(point: ast.Expr) -> ast.expr | None:
    assert isinstance(point.value, ast.Yield)
    return point.value.value


def unowned(func: ast.FunctionDef, arg: ast.arg) -> ast.expr | None:
    annotation = arg.annotation
    if annotation is None:
        return None
    mode, held = contract_of(annotation)
    if mode == INOUT:
        raise error_at(
            arg,
            Code.INVALID_ARGUMENTS,
            f"`{func.name}` runs inside the function that enters it, so a parameter is not `inout`",
        )
    return held


def entry_mismatch(func: ast.FunctionDef, call: ast.Call, found: Mismatch) -> CompileError:
    if found.kind is MismatchKind.TOO_MANY:
        message = f"`{func.name}` takes {len(func.args.args)} arguments"
        return error_at(found.at, Code.INVALID_ARGUMENTS, message)
    if found.kind is MismatchKind.MISSING:
        return error_at(call, Code.INVALID_ARGUMENTS, f"`{func.name}` is missing the argument `{found.name}`")
    return error_at(call, Code.INVALID_ARGUMENTS, f"`{func.name}` has no parameter to take this keyword")


def argument_values(func: ast.FunctionDef, call: ast.Call) -> dict[str, ast.expr]:
    params, defaults = [a.arg for a in func.args.args], func.args.defaults
    needed = len(params) - len(defaults)
    found = bind(call, Parameters(params, required=params[:needed]))
    if isinstance(found, Mismatch):
        raise entry_mismatch(func, call, found)
    left = zip(params[needed:], defaults, strict=True)
    return found.given | {name: value for name, value in left if name not in found.given}


def yields_nothing(target: ast.Name, name: str) -> CompileError:
    return error_at(target, Code.INVALID_ASSIGNMENT, f"`{name}` yields nothing, so `as` has no value")


def kept_managers(func: ast.FunctionDef, managers: Managers) -> dict[str, str]:
    known = {"open", *managers.classes[False], *managers.classes[True], *managers.refused}
    kept = {a.arg: {named_base(contract_of(a.annotation)[1])} for a in func.args.args if a.annotation is not None}
    for s in walk(func):
        given = parts_given(managers, s)
        for name in binder_names(s):
            kept.setdefault(name, set()).add(given.get(name) if given else class_given(managers, s))
    return {name: made for name, found in kept.items() for made in found if len(found) == 1 and made in known}


def parts_given(managers: Managers, s: ast.AST) -> dict[str, str | None]:
    if not isinstance(s, ast.Assign) or not isinstance(s.targets[0], ast.Tuple) or not isinstance(s.value, ast.Call):
        return {}
    func = s.value.func
    known = managers.parts.get(func.attr if isinstance(func, ast.Attribute) else called_name(s.value) or "", set())
    targets = s.targets[0].elts
    if len(known) != 1 or len(s.targets) != 1:
        return {}
    pairs = zip(targets, next(iter(known)), strict=False)
    return {t.id: made for t, made in pairs if isinstance(t, ast.Name)}


def class_given(managers: Managers, s: ast.AST) -> str | None:
    if isinstance(s, ast.AnnAssign):
        return named_base(s.annotation)
    return class_made(managers, s.value) if isinstance(s, ast.Assign) else None


def called_parameters(func: ast.FunctionDef, managers: Managers) -> dict[str, str]:
    stored = {name for s in walk(func) for name in binder_names(s)}
    given = {a.arg: contract_of(a.annotation)[1] for a in fixed_parameters(func.args) if a.annotation is not None}
    made = {name: named_base(subscripts(ann)[-1]) for name, ann in given.items() if is_callable(ann)}
    return {name: cls for name, cls in made.items() if cls in managers.classes[False] and name not in stored}


def class_made(managers: Managers, e: ast.expr) -> str | None:
    return (maker(managers, e) or called_name(e)) if isinstance(e, ast.Call) else None


def maker(managers: Managers, call: ast.Call) -> str | None:
    made = managers.methods.get(call.func.attr, set()) if isinstance(call.func, ast.Attribute) else set()
    return next(iter(made)) if len(made) == 1 else managers.makers.get(called_name(call) or "")


def binder_names(s: ast.AST) -> list[str]:
    if isinstance(s, ast.Assign):
        return [n.id for t in s.targets for n in walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
    return [s.target.id] if isinstance(s, ast.AnnAssign | ast.For) and isinstance(s.target, ast.Name) else []


def stays_bound(body: list[ast.stmt], name: str) -> bool:
    return not assignments_of(body, name)


def is_made(value: ast.expr) -> bool:
    return not isinstance(value, ast.Name | ast.Constant | ast.Starred)


def deleted(names: list[str], node: ast.AST) -> list[ast.stmt]:
    return [deleting(name, node) for name in names]


class WithRewriter(Transformer):
    def __init__(
        self, managers: Managers, scopes: dict[ast.Try, int], fresh: Callable[[], str], kept: dict[str, str]
    ) -> None:
        self.managers = managers
        self.kept = kept
        self.makers: dict[str, str] = {}
        self.scopes = scopes
        self.fresh = fresh
        self.expanding: list[str] = []
        self.shared: frozenset[str] = frozenset()
        self.stored = Counter[str]()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        if node.decorator_list:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "function decorators are not supported")
        self.generic_visit(node)
        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        caught = None if node.type is None else named_base(node.type)
        if node.name is None or caught not in self.managers.classes[False]:
            self.generic_visit(node)
            return node
        outside, self.kept = self.kept, {**self.kept, node.name: caught}
        self.generic_visit(node)
        self.kept = outside
        return node

    def marked(self, body: list[N], twins: list[N]) -> list[N]:
        for node, twin in zip(nodes_in(body), nodes_in(twins), strict=True):
            if isinstance(node, ast.Try) and node in self.scopes:
                self.scopes[cast(ast.Try, twin)] = self.scopes[node]
            elif node in self.managers.entered:
                self.managers.entered.add(cast(ast.Call, twin))
        return twins

    def visit_Try(self, node: ast.Try) -> ast.Try:
        self.generic_visit(node)
        if not node.finalbody:
            return node
        stays_inside(node.finalbody)
        inner: list[ast.stmt] = node.body
        if node.handlers:
            inner = [placed(ast.Try(node.body, node.handlers, node.orelse, []), node)]
        again = self.marked(node.finalbody, second_copy(node.finalbody, self.fresh()))
        handler = self.caught(node, [*again, self.reraise(node)])
        guarded = placed(ast.Try(inner, [handler], [*node.finalbody], []), node)
        self.scopes[guarded] = 0
        return guarded

    def visit_With(self, node: ast.With) -> list[ast.stmt]:
        self.generic_visit(node)
        return self.nest(node, node.items, node.body, False)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> list[ast.stmt]:
        self.generic_visit(node)
        return self.nest(node, node.items, node.body, True)

    def nest(
        self, node: ast.stmt, items: list[ast.withitem], body: list[ast.stmt], asynchronous: bool
    ) -> list[ast.stmt]:
        for item in reversed(items):
            body = self.manage(node, item, body, asynchronous)
        return body

    def hidden(self) -> str:
        return f"$w{self.fresh()}"

    def manage(self, node: ast.stmt, item: ast.withitem, body: list[ast.stmt], asynchronous: bool) -> list[ast.stmt]:
        call, target = item.context_expr, item.optional_vars
        if target is not None and not isinstance(target, ast.Name):
            raise error_at(target, Code.UNSUPPORTED_SYNTAX, "`as` takes one plain name")
        if asynchronous and isinstance(call, ast.Name | ast.Attribute):
            if target is not None and any(m.gives_other for m in self.managers.classes[True].values()):
                raise error_at(
                    target,
                    Code.UNSUPPORTED_SYNTAX,
                    "an `async with` of a variable or field takes no `as` where an `__aenter__` returns another object",
                    help_only("write `async with name:` and use `name` in the block"),
                )
            if isinstance(call, ast.Attribute) and any(m.leaves.reads for m in self.managers.classes[True].values()):
                raise error_at(
                    call,
                    Code.UNSUPPORTED_SYNTAX,
                    "an `async with` takes no field where an `__aexit__` of the program reads its exception",
                    help_only("keep the manager in a variable that is annotated with its class"),
                )
            return self.class_scope(node, call, target, body, True)
        opened = isinstance(call, ast.Name) and self.kept.get(call.id) == "open"
        if opened and target is None:
            return self.closing_scope(node, call, None, body, False)
        if isinstance(call, ast.Name) and self.class_name(call) in self.managers.classes[False]:
            return self.class_scope(node, call, target, body, False)
        if not isinstance(call, ast.Call):
            raise self.unknown_manager(call, self.class_name(call), asynchronous)
        return self.manage_call(node, call, target, body, asynchronous)

    def manage_call(
        self, node: ast.stmt, call: ast.Call, target: ast.Name | None, body: list[ast.stmt], asynchronous: bool
    ) -> list[ast.stmt]:
        name = called_name(call)
        if name in self.makers and not asynchronous:
            return self.class_scope(node, call, target, body, False)
        if name in self.managers.classes[asynchronous] or (not asynchronous and maker(self.managers, call) is not None):
            return self.class_scope(node, call, target, body, asynchronous)
        if name == "open" and not asynchronous:
            return self.closing_scope(node, call, target, body, False)
        if name in self.managers.generators and not asynchronous:
            return self.generator_scope(node, call, target, body)
        if name in self.managers.inlined and asynchronous == is_coroutine(self.managers.inlined[name]):
            return self.inlined_scope(node, call, target, body)
        if name == "aclosing" and asynchronous:
            return self.closing_scope(node, self.closed_source(call), target, body, True)
        raise self.unknown_manager(call, name, asynchronous)

    def unknown_manager(self, call: ast.expr, name: str | None, asynchronous: bool) -> CompileError:
        if name in self.managers.refused:
            return CompileError()
        said = ASYNC_MANAGERS if asynchronous else MANAGERS
        return error_at(call, Code.UNSUPPORTED_SYNTAX, said, help_only("build the manager in the `with`"))

    def statement(self, node: ast.stmt, value: ast.expr) -> ast.stmt:
        return placed(ast.Expr(value), node)

    def method_call(
        self, node: ast.stmt, held: str, method: str, args: list[ast.expr], asynchronous: bool = False
    ) -> ast.expr:
        call = called_method(loaded(held, node), method, args, node)
        return placed(ast.Await(call), node) if asynchronous else call

    def failing(self, node: ast.stmt, message: str, cause: ast.expr | None) -> ast.stmt:
        error = placed(ast.Call(loaded("RuntimeError", node), [placed(ast.Constant(message), node)], []), node)
        return placed(ast.Raise(error, cause), node)

    def never_yielded(self, node: ast.stmt) -> ast.stmt:
        return self.failing(node, "generator didn't yield", placed(ast.Constant(None), node))

    def reraise(self, node: ast.stmt) -> ast.stmt:
        return placed(ast.Raise(exc=None, cause=None), node)

    def caught(self, node: ast.stmt, body: list[ast.stmt], name: str | None = None) -> ast.ExceptHandler:
        return placed(ast.ExceptHandler(type=loaded(CATCH_ALL, node), name=name, body=body), node)

    def scope(
        self,
        node: ast.stmt,
        setup: list[ast.stmt],
        body: list[ast.stmt],
        handlers: list[ast.ExceptHandler],
        leave: list[ast.stmt],
    ) -> list[ast.stmt]:
        guarded = placed(ast.Try(body=body, handlers=handlers, orelse=leave, finalbody=[]), node)
        self.scopes[guarded] = 0
        return [*setup, guarded]

    def early_exits(
        self, node: ast.stmt, held: str, manager: ClassManager, ended: Callable[[], list[ast.stmt]]
    ) -> list[ast.ExceptHandler]:
        found: list[ast.ExceptHandler] = []
        if manager.cancels:
            stop = self.statement(node, self.method_call(node, held, CANCELLED_EXIT, [], True))
            caught = ast.ExceptHandler(loaded("CancelledError", node), None, [stop, *ended(), self.reraise(node)])
            found.append(placed(caught, node))
        if manager.raises:
            error = f"$e{self.fresh()}"
            call = called_method(loaded(held, node), RAISED_EXIT, [loaded(error, node)], node)
            stop = self.statement(node, placed(ast.Await(call), node))
            found.append(self.caught(node, [stop, *ended(), self.reraise(node)], error))
        return found

    def failed_exit(
        self,
        node: ast.stmt,
        leaves: Exit,
        leaving_with: Callable[[ast.expr], ast.expr],
        ended: Callable[[], list[ast.stmt]],
    ) -> ast.ExceptHandler:
        if not leaves.reads:
            told = self.statement(node, leaving_with(placed(ast.Constant(True), node)))
            return self.caught(node, [told, *ended(), self.reraise(node)])
        error = f"$e{self.fresh()}"
        leave = leaving_with(loaded(error, node))
        if not leaves.swallows:
            return self.caught(node, [self.statement(node, leave), *ended(), self.reraise(node)], error)
        done = self.hidden()
        raising = placed(ast.UnaryOp(ast.Not(), loaded(done, node)), node)
        again = placed(ast.If(raising, [self.reraise(node)], []), node)
        return self.caught(node, [assigning(done, leave, node), *ended(), again], error)

    def manager_named(self, node: ast.stmt, call: ast.expr, kept: bool) -> tuple[str, list[ast.stmt]]:
        if kept and isinstance(call, ast.Name):
            return call.id, []
        held = self.hidden()
        return held, [assigning(held, call, node)]

    def class_scope(
        self,
        node: ast.stmt,
        call: ast.expr,
        target: ast.Name | None,
        body: list[ast.stmt],
        asynchronous: bool,
    ) -> list[ast.stmt]:
        unknown = ClassManager(isinstance(call, ast.Name | ast.Attribute))
        manager = self.managers.classes[asynchronous].get(self.class_name(call), unknown)
        alias = manager.alias and target is not None
        named = not alias and isinstance(call, ast.Name) and stays_bound(body, call.id)
        entering, made = self.manager_named(node, call, alias or named)
        held = target.id if alias and target is not None else entering
        if alias:
            stable(body, held)
        enter = self.method_call(node, entering, ENTERS[asynchronous], [], asynchronous)
        entered = (
            assigning(target.id, enter, node)
            if target is not None and not manager.alias
            else self.statement(node, enter)
        )

        def leaving_with(given: ast.expr) -> ast.expr:
            return self.method_call(node, held, EXITS[asynchronous], [given], asynchronous)

        def ended() -> list[ast.stmt]:
            return [deleting(entering, node)] if isinstance(call, ast.Call) and not alias else []

        handlers = [
            *self.early_exits(node, held, manager, ended),
            self.failed_exit(node, manager.leaves, leaving_with, ended),
        ]
        last = leaving_with(placed(ast.Constant(None if manager.leaves.reads else False), node))
        given: list[ast.stmt] = [assigning(held, loaded(entering, call), node)] if alias else []
        return self.scope(node, [*made, entered, *given], body, handlers, [self.statement(node, last), *ended()])

    def class_name(self, call: ast.expr) -> str:
        if isinstance(call, ast.Call):
            return self.makers.get(called_name(call) or "") or class_made(self.managers, call) or ""
        return self.kept.get(call.id, "") if isinstance(call, ast.Name) else ""

    def closed_source(self, call: ast.Call) -> ast.expr:
        if len(call.args) != 1 or call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`aclosing` takes the async generator to close")
        return call.args[0]

    def inlined_scope(
        self, node: ast.stmt, call: ast.Call, target: ast.Name | None, body: list[ast.stmt]
    ) -> list[ast.stmt]:
        assert isinstance(call.func, ast.Name)
        self.managers.entered.add(call)
        func = self.managers.inlined[call.func.id]
        if func.name in self.expanding:
            raise error_at(call, Code.INVALID_ASYNC, f"`{func.name}` enters itself, which would expand without end")
        given = yielded_value(yield_statement(func, "asynccontextmanager"))
        if target is not None:
            stable(body, target.id)
            if given is None or is_none(given):
                raise yields_nothing(target, func.name)
        names = self.local_names(func, target)
        inside = kept_managers(func, self.managers).items()
        self.kept = {**{names.get(name, name): made for name, made in inside}, **self.kept}
        bind = self.bound_parameters(func, call, names)
        values = argument_values(func, call).items()
        lasts = None if target is None else target.id
        gone = [names[name] for name, value in values if is_made(value) and names[name] != lasts]
        kept = [*renamed_within(second_copy(func.body, self.fresh()), names), *deleted(gone, node)]
        marker = next(n for s in kept for n in walk(s) if yielding(n))
        arrival = self.arrival(yielded_value(marker), target, node)
        if self.arrives(kept, marker):
            return [*bind, *self.surrounded(node, func, kept, marker, [*arrival, *body])]
        arrived = self.hidden()
        waiting, reached = (assigning(arrived, placed(ast.Constant(x), node), node) for x in (False, True))
        missing = placed(ast.UnaryOp(ast.Not(), loaded(arrived, node)), node)
        checked = placed(ast.If(missing, [self.never_yielded(node)], []), node)
        run = self.surrounded(node, func, kept, marker, [*arrival, reached, *body])
        return [*bind, waiting, *run, checked]

    def arrives(self, body: list[ast.stmt], point: ast.Expr) -> bool:
        return any(s is point or (self.passes(s) and self.arrives(s.body, point)) for s in body)

    def passes(self, s: ast.stmt) -> TypeGuard[ast.Try | ast.With | ast.AsyncWith]:
        if isinstance(s, ast.Try):
            return not any(map(completes, s.handlers))
        known = swallowing(self.managers) | {*self.managers.inlined}
        return isinstance(s, ast.With | ast.AsyncWith) and not any(
            {called_name(item.context_expr), self.class_name(item.context_expr)} & known for item in s.items
        )

    def local_names(self, func: ast.FunctionDef, target: ast.Name | None) -> dict[str, str]:
        point = yield_statement(func, "asynccontextmanager")
        given = yielded_value(point)
        scope, shared = f"$a{self.fresh()}", declared_global(func)
        self.shared |= shared
        names = {name: f"{scope}_{name}" for name in bound_names(func) if name not in shared}
        params = parameter_names(func.args)
        times = {name: stores(func.body, name) + (name in params) for name in names}
        self.stored.update({names[name]: count for name, count in times.items()})
        if target is None or not isinstance(given, ast.Name) or given.id not in names:
            return names
        if times[given.id] == 1 and (self.stored[target.id] == 1 or given_last(func.body, point, given.id)):
            names[given.id] = target.id
        return names

    def arrival(self, value: ast.expr | None, target: ast.Name | None, node: ast.stmt) -> list[ast.stmt]:
        if (
            value is None
            or is_none(value)
            or (isinstance(value, ast.Name) and (target is None or value.id == target.id))
        ):
            return []
        held = target.id if target is not None else self.hidden()
        return [assigning(held, value, node)]

    def surrounded(
        self, node: ast.stmt, func: ast.FunctionDef, kept: list[ast.stmt], marker: ast.Expr, inner: list[ast.stmt]
    ) -> list[ast.stmt]:
        self.expanding.append(func.name)
        try:
            run = replaced_in(kept, self)
        finally:
            self.expanding.pop()
        return replaced_in(run, Spliced(marker, self.leaving_early(node, run, marker, inner)))

    def leaving_early(
        self, node: ast.stmt, run: list[ast.stmt], marker: ast.Expr, inner: list[ast.stmt]
    ) -> list[ast.stmt]:
        after = self.rest_after(run, marker) if any(leaving(s, False) for s in inner) else []
        if not after:
            return inner
        rest = self.marked(after, second_copy(after, self.fresh()))
        around = [n for n in nodes_in(run) if isinstance(n, ast.Try) and encloses(n.body, marker)]
        for outer in around:
            self.scopes.pop(outer, None)
        handler = self.caught(node, [self.reraise(node)])
        guarded = placed(ast.Try(body=inner, handlers=[handler], orelse=[], finalbody=rest), node)
        self.scopes[guarded] = len(around)
        return [guarded]

    def rest_after(self, body: list[ast.stmt], marker: ast.Expr) -> list[ast.stmt]:
        at = next(i for i, s in enumerate(body) if encloses([s], marker))
        s, after = body[at], body[at + 1 :]
        if s is marker:
            return after
        if not isinstance(s, ast.Try) or not encloses(s.body, marker):
            inside = next(block for block in bodies_of(s) if encloses(block, marker))
            return [*self.rest_after(inside, marker), *after]
        rest = self.rest_after(s.body, marker)
        if not rest:
            return [*s.orelse, *after]
        return [placed(ast.Try(rest, s.handlers, s.orelse, []), s), *after]

    def bound_parameters(self, func: ast.FunctionDef, call: ast.Call, names: dict[str, str]) -> list[ast.stmt]:
        values = argument_values(func, call)
        annotations = {arg.arg: unowned(func, arg) for arg in func.args.args}
        bound: list[ast.stmt] = []
        for name, value in values.items():
            target = fill_parameter(placed(ast.Name(names[name], ast.Store()), call), name, func.name)
            annotation, given = annotations[name], copied(value)
            if annotation is None:
                self.managers.given.setdefault(func.name, []).append((name, given))
                bound.append(placed(ast.Assign([target], given), call))
            else:
                bound.append(placed(ast.AnnAssign(target, copied(annotation), given, 1), call))
        return bound

    def closing_scope(
        self, node: ast.stmt, source: ast.expr, target: ast.Name | None, body: list[ast.stmt], asynchronous: bool
    ) -> list[ast.stmt]:
        kept = source.id if isinstance(source, ast.Name) and source.id in self.kept else None
        held = kept or (target.id if target is not None else self.hidden())
        if kept is not None or target is not None:
            stable(body, held)
        setup: list[ast.stmt] = [assigning(held, source, node)] if kept is None else []
        if kept is not None and not asynchronous:
            setup.append(self.statement(node, self.method_call(node, held, "$enter", [])))

        def close() -> ast.stmt:
            return self.statement(node, self.method_call(node, held, CLOSES[asynchronous], [], asynchronous))

        handler = self.caught(node, [close(), self.reraise(node)])
        return self.scope(node, setup, body, [handler], [close()])

    def generator_scope(
        self, node: ast.stmt, call: ast.Call, target: ast.Name | None, body: list[ast.stmt]
    ) -> list[ast.stmt]:
        assert isinstance(call.func, ast.Name)
        info = self.managers.generators[call.func.id]
        if info.unit and target is not None:
            raise yields_nothing(target, call.func.id)
        self.managers.entered.add(call)
        held, error_name = self.hidden(), f"$e{self.fresh()}"
        step = called("next", [loaded(held, node)], node)
        entered = self.statement(node, step) if target is None else assigning(target.id, step, node)
        empty = placed(ast.ExceptHandler(loaded("StopIteration", node), None, [self.never_yielded(node)]), node)
        started = placed(ast.Try([entered], [empty], [], []), node)
        stop = self.failing(node, "generator didn't stop", None)
        step_var = store_name(f"$u{self.fresh()}", node)
        done = placed(ast.For(target=step_var, iter=loaded(held, node), body=[stop], orelse=[]), node)
        args: list[ast.expr] = [loaded(held, node), loaded(error_name, node)]
        thrown = placed(ast.Call(func=loaded("$throw", node), args=args, keywords=[]), node)
        arguments = self.kept_arguments(call)
        gone = [held, *(only_name(s).id for s in arguments)]
        after = deleted(gone, node) if info.swallows else [self.reraise(node)]
        handler = self.caught(node, [self.statement(node, thrown), *after], error_name)
        setup = [*arguments, assigning(held, call, call), started]
        return self.scope(node, setup, body, [handler], [done, *deleted(gone, node)])

    def kept_arguments(self, call: ast.Call) -> list[ast.Assign]:
        kept: list[ast.Assign] = []

        def keep(value: ast.expr) -> ast.expr:
            if not is_made(value):
                return value
            name = self.hidden()
            kept.append(assigning(name, value, value))
            return loaded(name, value)

        call.args = [keep(a) for a in call.args]
        for kw in call.keywords:
            kw.value = keep(kw.value)
        return kept


def lower_with(func: ast.FunctionDef, managers: Managers, scopes: dict[ast.Try, int], fresh: Callable[[], str]) -> None:
    rewriter, bound = WithRewriter(managers, scopes, fresh, kept_managers(func, managers)), {*bound_names(func)}
    rewriter.makers = called_parameters(func, managers)
    rewriter.stored.update(parameter_names(func.args))
    rewriter.stored.update(n.id for n in walk(func) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load))
    rewriter.generic_visit(func)
    hidden = sorted(rewriter.shared & bound - declared_global(func))
    if hidden:
        message = f"`{hidden[0]}` is a local here and a module value that a manager of this function changes"
        raise error_at(func, Code.NAME_CONFLICT, message, help_only("give the local another name"))
    declare_global(func, rewriter.shared)
    for n in walk(func):
        if (
            isinstance(n, ast.Call)
            and named(n.func, [*managers.generators, *managers.inlined])
            and n not in managers.entered
        ):
            assert isinstance(n.func, ast.Name)
            asynchronous = n.func.id in managers.inlined and is_coroutine(managers.inlined[n.func.id])
            kind, article, word = (
                ("@asynccontextmanager", "an", "async with") if asynchronous else ("@contextmanager", "a", "with")
            )
            raise error_at(
                n,
                Code.INVALID_CALL,
                f"`{n.func.id}` is {article} `{kind}` function, which only {article} `{word}` enters",
                help_only(f"write `{word} {n.func.id}(...):`"),
            )

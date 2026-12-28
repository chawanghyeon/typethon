import ast
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.diagnostics.private_names import as_spelled
from typethon.middle.function_names import WRAPPER, Wrapper, nested, shown_name
from typethon.syntax.annotation_parts import annotated_parts, awaited_part, subscripts, type_names
from typethon.syntax.arguments import fixed_parameters, keyword_defaults, only_positional, positional_defaults
from typethon.syntax.astutil import placed, source_at
from typethon.syntax.calls import called_name, called_on
from typethon.syntax.declarations import definition_names, functions_by_name
from typethon.syntax.expressions import is_literal, named
from typethon.syntax.flow import has_yield
from typethon.syntax.imports import Imported, drop_imports
from typethon.syntax.names import attributes_in, plain_names, read_names, untaken, without_names
from typethon.syntax.new_nodes import declaring, loaded
from typethon.syntax.scopes import (
    NAMING,
    Comprehension,
    binder_name,
    global_names,
    names_from_outside,
    names_held_in,
    names_module,
    names_rebound,
    own_parameters,
    parameter_names,
    rename_keywords,
)
from typethon.syntax.statements import assigned_target, bare_constant, replaced_in
from typethon.syntax.substitution import Replaced, scope_names
from typethon.syntax.walk import copied, own_nodes, walk

Function = ast.FunctionDef | ast.AsyncFunctionDef
Places = tuple[tuple[int | None, int, int], ...]
TYPE_FORMS = ("TypeVar", "ParamSpec")
DROPPED_IMPORTS = {"typing": ("ParamSpec", "Concatenate", "Callable", "Awaitable", "Coroutine")}
SIGNATURE = "its parameters stand for the parameters of the function it decorates"
SHAPE = "a decorator is a function whose last statement returns the function it defines, as `return wrapper`"
ONLY_CALLED = (
    "the decorated function is only called in the wrapper, as `func(*args, **kwargs)`, or named with `__name__`"
)
REGISTERS = "a decorator that returns `func` runs calls and `NAME[key] = func` stores where the function is defined"
PASSED_ON = "`{name}` is used only to call `{func}` as `{func}(*{name}, ...)`"


@dataclass
class Shape:
    args: ast.arguments
    returns: ast.expr | None
    coroutine: bool
    shown: str
    doc: str | None
    path: str
    names: Mapping[str, str] = field(default_factory=dict)

    def positional(self) -> list[ast.arg]:
        return [*self.args.posonlyargs, *self.args.args]

    def defaults(self) -> list[ast.expr | None]:
        count = len(self.positional())
        return [*([None] * (count - len(self.args.defaults))), *self.args.defaults]


@dataclass
class Level:
    decorator: Function
    wrapper: Function
    path: str = ""
    env: dict[str, ast.expr] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)
    note: Wrapper | None = None


def flat_arguments(args: ast.arguments) -> ast.arguments:
    flat = copied(args)
    for arg in fixed_parameters(flat):
        if arg.annotation is not None:
            arg.annotation = annotated_parts(arg.annotation)[0]
    flat.defaults = []
    flat.kw_defaults = [None] * len(flat.kwonlyargs)
    return flat


def arguments_apart(args: ast.arguments, names: Mapping[str, str]) -> ast.arguments:
    flat = flat_arguments(args)
    for arg in own_parameters(flat):
        arg.arg = names.get(arg.arg, arg.arg)
    return flat


def makes_wrapper(func: Function, marks: Mapping[str, str]) -> bool:
    inner = [n for n in walk(func) if n is not func and isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    given = [d for n in inner for d in n.decorator_list]
    return any(called_name(d) in marks or any(called_on(d, mark) is not None for mark in marks) for d in given)


def is_mark(deco: ast.expr, func: str, marks: Mapping[str, str]) -> bool:
    if not isinstance(deco, ast.Call) or len(deco.args) != 1 or deco.keywords or not named(deco.args[0], (func,)):
        return False
    callee = deco.func
    return named(callee, marks) or (isinstance(callee, ast.Attribute) and callee.attr in marks)


def type_name(stmt: ast.stmt) -> str | None:
    target = assigned_target(stmt) if isinstance(stmt, ast.Assign) and type_form(stmt.value) else None
    return target.id if isinstance(target, ast.Name) else None


def returned_def(func: Function) -> Function | None:
    last = func.body[-1] if func.body else None
    if not isinstance(last, ast.Return) or not isinstance(last.value, ast.Name):
        return None
    return functions_by_name(func.body).get(last.value.id)


def returns_parameter(func: Function) -> bool:
    last = func.body[-1] if func.body else None
    only = len(func.args.args) == 1 and only_positional(func.args)
    return only and isinstance(last, ast.Return) and named(last.value, (func.args.args[0].arg,))


def runs_at_start(s: ast.stmt) -> bool:
    if isinstance(s, ast.Expr):
        return True
    return isinstance(s, ast.Assign) and all(isinstance(t, ast.Subscript | ast.Attribute) for t in s.targets)


def nonlocal_names(func: Function) -> set[str]:
    return global_names(walk(func), ast.Nonlocal)


def local_names(func: Function, kept: set[str]) -> set[str]:
    return names_held_in(func) - kept


def is_simple(value: ast.expr, rebound: set[str]) -> bool:
    return is_literal(value) or (isinstance(value, ast.Name) and value.id not in rebound)


def outer_names(level: Level) -> tuple[set[str], set[str]]:
    read = names_from_outside(level.wrapper) - {level.decorator.args.args[0].arg}
    given = [value for name, value in level.env.items() if name in read]
    return read - level.env.keys(), {name for value in given for name in read_names(value)}


def handing_on(wrapper: Function, at: ast.stmt) -> Level:
    nodes, call = own_nodes(wrapper), "func(*args, **kwargs)"
    waits = isinstance(wrapper, ast.AsyncFunctionDef)
    body = f"return await {call}" if waits else f"return {call}"
    if has_yield(nodes):
        gives = any(isinstance(n, ast.Return) and n.value is not None for n in nodes)
        step = f"return (yield from {call})" if gives else f"yield from {call}"
        body = f"async for item in {call}: yield item" if waits else step
    start = "async def" if waits else "def"
    made = source_at(f"def outer(func):\n    {start} wrapper(*args, **kwargs):\n        {body}\n    return wrapper", at)
    decorator = made[0]
    assert isinstance(decorator, ast.FunctionDef)
    return Level(decorator, functions_by_name(decorator.body)["wrapper"], note=vars(wrapper)[WRAPPER])


class Registered(Replaced):
    def __init__(self, env: dict[str, ast.expr], func: str, shown: str) -> None:
        super().__init__(env)
        self.func = func
        self.shown = shown

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if named(node.value, (self.func,)) and node.attr in ("__name__", "__qualname__"):
            return placed(ast.Constant(self.shown), node)
        self.generic_visit(node)
        return node


@dataclass
class Plan:
    callee: str
    shown: str
    doc: str | None
    method: bool
    owner: str = ""
    varargs: str = ""
    kwargs: str = ""
    positional: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    renames: dict[str, str] = field(default_factory=dict)
    types: dict[str, ast.expr] = field(default_factory=dict)


class Rewrite(Replaced):
    def __init__(self, level: Level, shape: Shape, plan: Plan) -> None:
        super().__init__(level.env)
        self.plan = plan
        self.fname = level.decorator.args.args[0].arg
        self.own = scope_names(level.wrapper)
        self.names = level.names
        self.shape = shape
        self.problems: list[CompileError] = []

    def given(self, name: str, at: ast.AST) -> ast.Name:
        return loaded(self.names.get(name, name), at)

    def refuse(self, node: ast.AST, text: str) -> None:
        self.problems.append(error_at(node, Code.UNSUPPORTED_SYNTAX, text, help_only(ONLY_CALLED)))

    def spread(self, args: list[ast.expr]) -> list[ast.expr]:
        out: list[ast.expr] = []
        for arg in args:
            if isinstance(arg, ast.Starred) and named(arg.value, (self.plan.varargs,)):
                out += [self.given(n, arg) for n in self.plan.positional]
                own = self.shape.args.vararg
                out += [] if own is None else [placed(ast.Starred(self.given(own.arg, arg), ast.Load()), arg)]
            else:
                out.append(self.visit(arg))
        return out

    def respread(self, keywords: list[ast.keyword]) -> list[ast.keyword]:
        names, out = self.shape.names, list[ast.keyword]()
        for k in keywords:
            if k.arg is None and named(k.value, (self.plan.kwargs,)):
                out += [placed(ast.keyword(names.get(n, n), self.given(n, k)), k) for n in self.plan.keywords]
                own = self.shape.args.kwarg
                out += [] if own is None else [placed(ast.keyword(None, self.given(own.arg, k)), k)]
            else:
                k.arg = names.get(k.arg or "", k.arg)
                out.append(self.visit(k))
        return out

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if not named(node.func, (self.fname,)):
            self.generic_visit(node)
            return node
        args, keywords = self.spread(node.args), self.respread(node.keywords)
        if self.plan.method and not args:
            self.refuse(node, "a method of a class is called with its receiver first")
            return node
        callee: ast.expr = placed(ast.Name(self.plan.callee, ast.Load()), node.func)
        if self.plan.owner:
            owner = placed(ast.Name(self.plan.owner, ast.Load()), node.func)
            callee = placed(ast.Attribute(owner, self.plan.callee, ast.Load()), node.func)
        if self.plan.method:
            callee = placed(ast.Attribute(args[0], self.plan.callee, ast.Load()), node.func)
            args = args[1:]
        return placed(ast.Call(callee, args, keywords), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not named(node.value, (self.fname,)):
            self.generic_visit(node)
            return node
        if node.attr in ("__name__", "__qualname__"):
            return placed(ast.Constant(self.plan.shown), node)
        if node.attr == "__doc__":
            return placed(ast.Constant(self.plan.doc), node)
        self.refuse(node, f"the decorated function has no `{node.attr}` here")
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        hidden = self.hides(node.id)
        if names_module(node):
            return node
        if node.id in self.plan.renames and (hidden or node.id in self.own):
            node.id = self.plan.renames[node.id]
            return node
        if hidden:
            return node
        if node.id == self.fname:
            self.refuse(node, f"`{node.id}` is the decorated function, which is called here but not used as a value")
        elif node.id in (self.plan.varargs, self.plan.kwargs):
            self.refuse(node, PASSED_ON.format(name=node.id, func=self.fname))
        elif node.id in self.plan.types:
            return placed(copied(self.plan.types[node.id]), node)
        else:
            return super().visit_Name(node)
        return node

    def enter(self, node: Comprehension) -> None:
        super().enter(node)
        for part in [n for g in node.generators for n in walk(g.target) if isinstance(n, ast.Name)]:
            part.id = self.plan.renames.get(part.id, part.id)

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.arg = self.plan.renames.get(node.arg, node.arg)
        self.generic_visit(node)
        return node

    def visit_Nonlocal(self, node: ast.Nonlocal) -> ast.stmt:
        names = plain_names(self.values[n] for n in node.names if n in self.values)
        if len(names) != len(node.names):
            self.refuse(node, "`nonlocal` names a variable the decorator assigns")
            return node
        return placed(ast.Global(names), node)

    def binder(self, node: ast.ExceptHandler | ast.MatchAs | ast.MatchStar | ast.MatchMapping) -> ast.AST:
        name = binder_name(node)
        if name is not None:
            setattr(node, NAMING[type(node)][1], self.plan.renames.get(name, name))
        return self.generic_visit(node)

    visit_ExceptHandler = visit_MatchAs = visit_MatchStar = visit_MatchMapping = binder

    def function(self, node: Function) -> ast.AST:
        super().function(node)
        node.name = self.plan.renames.get(node.name, node.name)
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = function


def place_of(node: Function) -> tuple[int | None, int, int]:
    return vars(node).get("file"), node.lineno, node.col_offset


def note_of(level: Level, made: Function, shape: Shape, wrapped: bool, inner: Places) -> Wrapper:
    if level.note is not None:
        return level.note
    at = (place_of(level.wrapper), *inner)
    if wrapped:
        return Wrapper(shape.shown, shape.path, shape.doc, at, wrapped)
    return Wrapper(made.name, level.path, ast.get_docstring(made, clean=False), at, wrapped)


class Expander:
    def __init__(self, tree: ast.Module, errors: Diagnostics, marks: Mapping[str, str]) -> None:
        self.marks = marks
        self.tree = tree
        self.errors = errors
        self.defs = functions_by_name(tree.body)
        self.typevars = {name for s in tree.body if (name := type_name(s)) is not None}
        self.taken = read_names(tree) | parameter_names(tree) | attributes_in(tree) | definition_names(walk(tree))
        self.problems: list[CompileError] = []
        self.used: set[str] = set()
        self.module_before: list[ast.stmt] = []

    @cached_property
    def rebound(self) -> set[str]:
        return names_rebound(self.tree)

    def fresh(self, base: str) -> str:
        name = untaken(f"_{base}", self.taken)
        self.errors.shown[name] = base
        return name

    def refuse(self, node: ast.AST, text: str, help_text: str = SHAPE) -> None:
        self.problems.append(error_at(node, Code.UNSUPPORTED_SYNTAX, text, help_only(help_text)))

    def decorator_name(self, deco: ast.expr) -> str | None:
        target = deco.func if isinstance(deco, ast.Call) else deco
        return next((name for name in plain_names([target]) if name in self.defs), None)

    def expandable(self, stmt: Function) -> bool:
        return any(self.decorator_name(d) is not None for d in stmt.decorator_list)

    def split(self, stmt: Function) -> int:
        count = 0
        for deco in reversed(stmt.decorator_list):
            if self.decorator_name(deco) is None:
                break
            count += 1
        return count

    def module(self) -> None:
        body: list[ast.stmt] = []
        for stmt in self.tree.body:
            if isinstance(stmt, ast.ClassDef):
                stmt.body = self.members(stmt)
            made = self.statement(stmt, None)
            body += [*self.module_before, *made]
            self.module_before = []
        self.tree.body = body

    def members(self, cls: ast.ClassDef) -> list[ast.stmt]:
        return [made for stmt in cls.body for made in self.statement(stmt, cls)]

    def statement(self, stmt: ast.stmt, owner: ast.ClassDef | None) -> list[ast.stmt]:
        if not isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
            return [stmt]
        if owner is not None and not self.above_builtin(stmt):
            return [stmt]
        return self.apply(stmt, owner) if self.split(stmt) else [stmt]

    def above_builtin(self, stmt: Function) -> bool:
        bottom = stmt.decorator_list[-1] if stmt.decorator_list else None
        if bottom is None or not named(bottom, ("staticmethod", "classmethod", "property")):
            return True
        above = [d for d in stmt.decorator_list[:-1] if self.decorator_name(d) is not None]
        if not above:
            return True
        if bottom.id != "staticmethod":
            what = "a method object that CPython cannot call" if bottom.id == "classmethod" else "a property object"
            self.refuse(above[0], f"`@{bottom.id}` gives {what}, so a decorator above it fails in CPython", SIGNATURE)
            return False
        stmt.decorator_list = [bottom, *stmt.decorator_list[:-1]]
        return True

    def apply(self, stmt: Function, owner: ast.ClassDef | None) -> list[ast.stmt]:
        count = self.split(stmt)
        ours = stmt.decorator_list[len(stmt.decorator_list) - count :]
        kept = stmt.decorator_list[: len(stmt.decorator_list) - count]
        lead = next((i for i, d in enumerate(ours) if self.registration(d) is None), len(ours))
        registering, ours = ours[:lead], ours[lead:]
        if registering and owner is not None:
            self.refuse(registering[0], "a method is registered by a statement that runs at start, not by a decorator")
            return [stmt]
        after = self.registered(registering, stmt)
        if after is None:
            return [stmt]
        if not ours:
            stmt.decorator_list = kept
            return [stmt, *after]
        out = self.wrapped(stmt, ours, kept, owner)
        return [*out, *after] if out else [stmt]

    def registration(self, deco: ast.expr) -> Function | None:
        name = self.decorator_name(deco)
        if name is None:
            return None
        found = returned_def(self.defs[name]) if isinstance(deco, ast.Call) else self.defs[name]
        return found if found is not None and returns_parameter(found) else None

    def registered(self, decorators: list[ast.expr], stmt: Function) -> list[ast.stmt] | None:
        out: list[ast.stmt] = []
        given = [(deco, self.registering(deco)) for deco in decorators]
        for deco, env in reversed(given):
            made = self.register(deco, stmt, env)
            if made is None:
                return None
            out += made
        return out

    def registering(self, deco: ast.expr) -> dict[str, ast.expr]:
        found, name = self.registration(deco), self.decorator_name(deco)
        assert found is not None and name is not None
        self.used.add(name)
        env: dict[str, ast.expr] = {}
        if isinstance(deco, ast.Call):
            self.settings(self.defs[name], deco, env, set())
            self.states(self.defs[name], found, env, set())
        return env

    def register(self, deco: ast.expr, stmt: Function, env: dict[str, ast.expr]) -> list[ast.stmt] | None:
        found = self.registration(deco)
        assert found is not None
        env[found.args.args[0].arg] = placed(ast.Name(stmt.name, ast.Load()), stmt)
        done = Registered(env, found.args.args[0].arg, stmt.name)
        out: list[ast.stmt] = []
        for s in found.body[:-1]:
            if bare_constant(s):
                continue
            if not runs_at_start(s):
                self.refuse(s, f"`{found.name}` registers the function, so it only calls and stores", REGISTERS)
                return None
            out.append(placed(done.visit(copied(s)), stmt))
        return out

    def wrapped(
        self, stmt: Function, ours: list[ast.expr], kept: list[ast.expr], owner: ast.ClassDef | None
    ) -> list[ast.stmt]:
        static = owner is not None and len(kept) == 1 and named(kept[0], ("staticmethod",))
        if owner is not None and kept and not static:
            self.refuse(kept[-1], "a method with a decorator of its own takes no other decorator", SIGNATURE)
            return []
        hidden = self.fresh(stmt.name)
        inner = copied(stmt)
        inner.name, inner.decorator_list, inner.args = hidden, kept if static else [], flat_arguments(stmt.args)
        out: list[ast.stmt] = [inner]
        shape = Shape(
            copied(stmt.args),
            stmt.returns,
            isinstance(stmt, ast.AsyncFunctionDef),
            shown_name(stmt.name if owner is None else as_spelled(stmt.name, owner.name)),
            ast.get_docstring(stmt, clean=False),
            shown_name(stmt.name),
        )
        callee, places = hidden, Places()
        target = owner.name if owner is not None and static else ""
        levels = [self.level(deco) for deco in ours][::-1]
        while levels:
            level = levels.pop(0)
            aimed = (callee, owner is not None and not static, target)
            result = None if level is None else self.layer(level, stmt, shape, aimed)
            if level is None or result is None:
                return []
            made, wrapped = result
            note = note_of(level, made, shape, wrapped, places)
            vars(made)[WRAPPER], places = note, note.at
            shape = Shape(copied(made.args), made.returns, shape.coroutine, note.name, note.doc, note.path, level.names)
            if level.names and not levels:
                levels.append(handing_on(made, stmt))
            last = not levels
            made.name = stmt.name if last else self.fresh(stmt.name)
            made.decorator_list = kept if last or static else []
            made.args = made.args if last else arguments_apart(made.args, level.names)
            out.append(placed(made, stmt))
            callee = made.name
        return out

    def layer(
        self, level: Level, stmt: Function, shape: Shape, target: tuple[str, bool, str]
    ) -> tuple[Function, bool] | None:
        self.states(level.decorator, level.wrapper, level.env, nonlocal_names(level.wrapper))
        plan = self.plan(level, shape, target)
        level.env = without_names(level.env, scope_names(level.wrapper))
        made = copied(level.wrapper)
        fname = level.decorator.args.args[0].arg
        wrapped = any(is_mark(d, fname, self.marks) for d in made.decorator_list)
        made.decorator_list = [d for d in made.decorator_list if not is_mark(d, fname, self.marks)]
        if made.decorator_list:
            shown = " or ".join(f"`{module}.{mark}(func)`" for mark, module in self.marks.items())
            self.refuse(made.decorator_list[0], f"a wrapper takes no decorator but {shown}")
        if isinstance(made, ast.AsyncFunctionDef) != shape.coroutine:
            what = "an `async def`" if isinstance(made, ast.AsyncFunctionDef) else "a plain function"
            self.refuse(made, f"`{made.name}` is {what}, but `{stmt.name}` is not the same kind")
            return None
        made.args = self.signature(made, shape, level, plan)
        self.keep_apart(level, plan, parameter_names(made.args))
        rewrite = Rewrite(level, shape, plan)
        rename_keywords(made.body, plan.renames)
        made.body = replaced_in(made.body, rewrite)
        if made.returns is not None:
            made.returns = rewrite.visit(made.returns)
        else:
            made.returns = copied(shape.returns)
        self.problems += rewrite.problems
        return made, wrapped

    def plan(self, level: Level, shape: Shape, target: tuple[str, bool, str]) -> Plan:
        wrapper = level.wrapper
        kept = nonlocal_names(wrapper)
        a = wrapper.args
        plan = Plan(target[0], shape.shown, shape.doc, target[1], target[2])
        plan.varargs = a.vararg.arg if a.vararg else ""
        plan.kwargs = a.kwarg.arg if a.kwarg else ""
        plan.types = self.bound_types(level, shape)
        taken = parameter_names(shape.args) if a.vararg or a.kwarg else set[str]()
        written = {p.arg for p in fixed_parameters(a)} | {plan.varargs, plan.kwargs}
        clashes = (local_names(wrapper, kept) & (taken | outer_names(level)[1])) - written
        plan.renames = {name: self.fresh(name) for name in sorted(clashes)}
        return plan

    def keep_apart(self, level: Level, plan: Plan, params: set[str]) -> None:
        read, given = outer_names(level)
        level.names = {name: self.fresh(name) for name in sorted(params & (read | given))}
        own = parameter_names(level.wrapper.args)
        plan.renames |= {name: new for name, new in level.names.items() if name in own}

    def signature(self, wrapper: Function, shape: Shape, level: Level, plan: Plan) -> ast.arguments:
        a = copied(wrapper.args)
        star, stars = shape.args.vararg, shape.args.kwarg
        if (star is not None and a.vararg is None) or (stars is not None and a.kwarg is None):
            self.refuse(wrapper, "the decorated function takes `*args` or `**kwargs`, and this one does not", SIGNATURE)
        fixed, defaults = [arg for arg, _ in positional_defaults(a)], [d for _, d in positional_defaults(a)]
        if a.vararg is not None:
            skip = self.skipped(level, wrapper, len(fixed))
            rest = shape.positional()[skip:]
            plan.positional = [arg.arg for arg in rest]
            fixed += copied(rest)
            defaults += copied(shape.defaults()[skip:])
        kwonly, kw_defaults = a.kwonlyargs, a.kw_defaults
        if a.kwarg is not None:
            kwonly, kw_defaults = copied(shape.args.kwonlyargs), copied(shape.args.kw_defaults)
            plan.keywords = [arg.arg for arg in kwonly]
        elif shape.args.kwonlyargs and a.vararg is not None:
            self.refuse(wrapper, "the decorated function takes keyword-only parameters, which `**kwargs` carries")
        given = [d for d in defaults if d is not None]
        return ast.arguments(
            [],
            fixed,
            copied(star) if a.vararg is not None else None,
            kwonly,
            kw_defaults,
            copied(stars) if a.kwarg is not None else None,
            given if given == defaults[-len(given) :] else [],
        )

    def skipped(self, level: Level, wrapper: Function, fixed: int) -> int:
        given = level.decorator.args.args[0].annotation
        lead = concatenated(given)
        if lead:
            return lead
        return 0 if "Concatenate" in type_names(level.decorator.returns) else fixed

    def bound_types(self, level: Level, shape: Shape) -> dict[str, ast.expr]:
        given = level.decorator.args.args[0].annotation
        if not isinstance(given, ast.Subscript):
            return {}
        parts = subscripts(given)
        found: dict[str, ast.expr] = {}
        ret = (awaited_part(parts[1]) or parts[1]) if len(parts) == 2 else None
        if isinstance(ret, ast.Name) and ret.id in self.typevars:
            found[ret.id] = copied(shape.returns) or ast.Constant(None)
        if isinstance(parts[0], ast.List):
            for item, arg in zip(parts[0].elts, shape.positional(), strict=False):
                if isinstance(item, ast.Name) and item.id in self.typevars and arg.annotation is not None:
                    found[item.id] = annotated_parts(arg.annotation)[0]
        return found

    def level(self, deco: ast.expr) -> Level | None:
        name = self.decorator_name(deco)
        assert name is not None
        factory = self.defs[name] if isinstance(deco, ast.Call) else None
        decorator = self.defs[name]
        if factory is not None:
            made = returned_def(factory)
            if made is None:
                self.refuse(factory, f"`{name}` takes arguments, so it returns the decorator it defines")
                return None
            decorator = made
        wrapper = returned_def(decorator)
        if wrapper is None:
            self.refuse(decorator, f"`{decorator.name}` does not return a function it defines")
            return None
        if len(decorator.args.args) != 1 or decorator.args.vararg or decorator.args.kwarg or decorator.args.kwonlyargs:
            self.refuse(decorator, f"`{decorator.name}` takes the decorated function as its one parameter")
            return None
        kept = nonlocal_names(wrapper)
        env: dict[str, ast.expr] = {}
        if factory is not None and isinstance(deco, ast.Call):
            self.settings(factory, deco, env, kept)
            self.states(factory, decorator, env, kept)
        self.used.add(name)
        path = nested(decorator.name, wrapper.name)
        return Level(decorator, wrapper, path if factory is None else nested(factory.name, path), env)

    def settings(self, factory: Function, call: ast.Call, env: dict[str, ast.expr], kept: set[str]) -> None:
        a = factory.args
        params = fixed_parameters(a)
        given: dict[str, ast.expr] = dict(zip((p.arg for p in params), call.args, strict=False))
        for keyword in call.keywords:
            if keyword.arg is None or keyword.arg in given or keyword.arg not in {p.arg for p in params}:
                self.refuse(call, f"`{factory.name}` is called with arguments it cannot bind")
                return
            given[keyword.arg] = keyword.value
        defaults = {p.arg: d for p, d in [*positional_defaults(a), *keyword_defaults(a)] if d is not None}
        values = given | without_names(defaults, given)
        for p in params:
            if values.get(p.arg) is None or isinstance(values[p.arg], ast.Starred):
                self.refuse(call, f"`{factory.name}` needs a value for `{p.arg}`")
                return
        annotations = {p.arg: p.annotation for p in params}
        for name, value in values.items():
            self.enter(name, value, annotations[name], (env, kept))

    def states(self, owner: Function, inner: Function, env: dict[str, ast.expr], kept: set[str]) -> None:
        for stmt in owner.body[:-1]:
            if stmt is inner or bare_constant(stmt):
                continue
            assigns = isinstance(stmt, ast.Assign | ast.AnnAssign)
            target = assigned_target(stmt) if assigns else None
            if not assigns or not isinstance(target, ast.Name) or stmt.value is None:
                self.refuse(stmt, f"`{owner.name}` only assigns names before it defines the function it returns")
                continue
            annotation = stmt.annotation if isinstance(stmt, ast.AnnAssign) else None
            self.enter(target.id, stmt.value, annotation, (env, kept))

    def enter(
        self, name: str, value: ast.expr, annotation: ast.expr | None, state: tuple[dict[str, ast.expr], set[str]]
    ) -> None:
        env, kept = state
        value = Replaced(env).visit(copied(value))
        if name not in kept and is_simple(value, self.rebound):
            env[name] = value
            return
        fresh = self.fresh(name)
        if name in kept:
            self.rebound.add(fresh)
        self.module_before.append(declaring(fresh, annotation, value, value))
        env[name] = placed(ast.Name(fresh, ast.Load()), value)

    def finish(self) -> None:
        defs = functions_by_name(self.tree.body)
        spent = {n for n, s in defs.items() if n in self.used or makes_wrapper(s, self.marks)}
        removed = [s for n, s in defs.items() if n in spent and not self.referenced(n, s)]
        gone = {name for s in removed for name in read_names(s)}
        self.tree.body = [s for s in self.tree.body if all(s is not r for r in removed)]
        self.tree.body = [s for s in self.tree.body if not self.unused_type(s, gone)]
        drop_imports(self.tree, self.unused_import)

    def referenced(self, name: str, skip: ast.stmt) -> bool:
        for stmt in self.tree.body:
            if stmt is skip or isinstance(stmt, ast.Import | ast.ImportFrom):
                continue
            if name in read_names(stmt):
                return True
        return False

    def unused_type(self, stmt: ast.stmt, gone: set[str]) -> bool:
        name = type_name(stmt)
        specified = isinstance(stmt, ast.Assign) and called_name(stmt.value) == "ParamSpec"
        return name is not None and (specified or name in gone) and not self.referenced(name, stmt)

    def unused_import(self, i: Imported) -> bool:
        dropped = () if i.whole else DROPPED_IMPORTS.get(i.module, ())
        marks = not i.whole and self.marks.get(i.name) == i.module
        return (marks or i.name in dropped) and not self.referenced(i.name, i.statement)


def type_form(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and named(value.func, TYPE_FORMS)


def concatenated(given: ast.expr | None) -> int:
    if not isinstance(given, ast.Subscript):
        return 0
    first = subscripts(given)[0]
    if isinstance(first, ast.Subscript) and named(first.value, ("Concatenate",)):
        return len(subscripts(first)) - 1
    return 0


def expand_decorators(tree: ast.Module, errors: Diagnostics, marks: Mapping[str, str]) -> None:
    expander = Expander(tree, errors, marks)
    if any(isinstance(s, ast.FunctionDef | ast.AsyncFunctionDef) and expander.expandable(s) for s in walk_defs(tree)):
        expander.module()
    known = len(errors.found)
    for problem in expander.problems:
        errors.record(problem)
    errors.settle_after(known, tree)
    expander.finish()


def walk_defs(tree: ast.Module) -> list[ast.stmt]:
    found: list[ast.stmt] = []
    for stmt in tree.body:
        found.append(stmt)
        if isinstance(stmt, ast.ClassDef):
            found += stmt.body
    return found

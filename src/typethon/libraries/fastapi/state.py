import ast
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.fastapi.lifespan import STATE, field_of
from typethon.libraries.fastapi.names import V, w
from typethon.libraries.fastapi.params import Function, Unit
from typethon.libraries.fastapi.program import WebProgram, dependency_type
from typethon.syntax.annotation_parts import last_name, plain_type, unannotated, union_parts, unquoted
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import parsed_at, placed, tree_text
from typethon.syntax.calls import called_name, keyword_values, method_call
from typethon.syntax.contracts import contract_of
from typethon.syntax.expressions import dotted_name, is_none, named, string_literal
from typethon.syntax.new_nodes import loaded, subscripted, whole
from typethon.syntax.statements import assigned_target, replaced_in
from typethon.syntax.walk import Transformer, copied, walk

CLASS = "WebState"
REQUEST_CLASS = "WebRequestState"
CONVERSIONS = ("int", "float", "str", "bool", "len")
TEXT_TABLES = ("headers", "cookies", "query_params", "path_params")
REQUEST_TEXTS = ("method",)
CLOCKS = ("time.time", "time.perf_counter", "time.monotonic")
LITERAL_TYPES = {bool: "bool", int: "int", float: "float", str: "str", bytes: "bytes"}


@dataclass(frozen=True)
class Names:
    apps: frozenset[str]
    requests: frozenset[str]


@dataclass
class Ref:
    kind: str
    name: str
    holder: ast.expr


@dataclass
class Field:
    name: str
    node: ast.AST
    type: ast.expr | None = None
    explicit: bool = False
    stored: bool = False
    defining: bool = False
    early: bool = False
    guarded: bool = False
    checked: bool = False

    @property
    def type_text(self) -> str:
        assert self.type is not None
        return tree_text(self.type)


@dataclass
class Facts:
    app: dict[str, Field] = field(default_factory=dict)
    request: dict[str, Field] = field(default_factory=dict)
    life: dict[str, Field] = field(default_factory=dict)
    reads: list[tuple[str, ast.AST]] = field(default_factory=list)


@dataclass
class Scope:
    names: Names
    kind: str
    tops: set[int]
    env: dict[str, ast.expr]
    lifespan: bool = False


def held_name(ann: ast.expr, unit: Unit) -> str | None:
    mode, held = contract_of(unannotated(unquoted(ann)) or ann)
    return unit.imports.web_name(held if mode is None else unquoted(held))


def names_of(node: Function, unit: Unit, outer: Names) -> Names:
    apps, requests = set(outer.apps), set(outer.requests)
    for arg in fixed_parameters(node.args):
        kind = None if arg.annotation is None else held_name(arg.annotation, unit)
        if kind == "FastAPI":
            apps.add(arg.arg)
        elif kind in ("Request", "WebSocket"):
            requests.add(arg.arg)
    return Names(frozenset(apps), frozenset(requests))


def value_annotation(e: ast.expr, env: dict[str, ast.expr], unit: Unit) -> ast.expr | None:
    e = e.value if isinstance(e, ast.Await) else e
    if isinstance(e, ast.Constant):
        name = LITERAL_TYPES.get(type(e.value))
        return None if name is None else loaded(name, e)
    if isinstance(e, ast.JoinedStr):
        return loaded("str", e)
    if isinstance(e, ast.Name):
        known = unit.constants.get(e.id)
        return env.get(e.id) or (None if known is None else value_annotation(known, {}, unit))
    if isinstance(e, ast.BoolOp):
        return value_annotation(e.values[-1], env, unit)
    return display_annotation(e, env, unit) or called_annotation(e, unit) or known_annotation(e, env, unit)


def display_annotation(e: ast.expr, env: dict[str, ast.expr], unit: Unit) -> ast.expr | None:
    if isinstance(e, ast.List | ast.Set):
        name, columns = type(e).__name__.lower(), [e.elts]
    elif isinstance(e, ast.Dict):
        name, columns = "dict", [[key for key in e.keys if key is not None], e.values]
    else:
        return None
    parts: list[ast.expr] = []
    for column in columns:
        held = [value_annotation(item, env, unit) for item in column]
        if None in held or len({tree_text(t) for t in held if t is not None}) != 1:
            return None
        parts += [t for t in held[:1] if t is not None]
    return subscripted(name, whole(parts, e))


def called_annotation(e: ast.expr, unit: Unit) -> ast.expr | None:
    name = called_name(e) or ""
    found = unit.defs.get(name)
    if isinstance(found, ast.ClassDef) or (found is None and name in CONVERSIONS):
        return loaded("int" if name == "len" else name, e)
    return None if found is None or found.returns is None else copied(found.returns)


def known_annotation(e: ast.expr, env: dict[str, ast.expr], unit: Unit) -> ast.expr | None:
    if last_name(e) in REQUEST_TEXTS or (isinstance(e, ast.Subscript) and last_name(e.value) in TEXT_TABLES):
        return loaded("str", e)
    if isinstance(e, ast.Call) and dotted_name(e.func) in CLOCKS:
        return loaded("float", e)
    found = method_call(e)
    if found is None or found[1].attr != "get" or last_name(found[1].value) not in TEXT_TABLES:
        return None
    default = next(iter(found[0].args[1:]), keyword_values(found[0]).get("default"))
    if default is None or is_none(default):
        return parsed_at("str | None", e)
    given = value_annotation(default, env, unit)
    return given if named(given, ("str",)) else None


def given_annotation(e: ast.expr, env: dict[str, ast.expr], unit: Unit) -> ast.expr | None:
    guess = value_annotation(e, env, unit)
    return None if guess is None or union_parts(guess) else guess


def local_types(node: Function, unit: Unit) -> dict[str, ast.expr]:
    found = {a.arg: plain_type(a.annotation) for a in fixed_parameters(node.args) if a.annotation is not None}
    for n in walk(node):
        if not isinstance(n, ast.Assign | ast.AnnAssign):
            continue
        target = assigned_target(n)
        guess = n.annotation if isinstance(n, ast.AnnAssign) else given_annotation(n.value, found, unit)
        if isinstance(target, ast.Name) and guess is not None:
            found.setdefault(target.id, guess)
    return found


def top_ids(node: Function, lifespan: bool) -> set[int]:
    found: set[int] = set()
    for stmt in node.body:
        if lifespan and any(isinstance(n, ast.Yield) for n in walk(stmt)):
            break
        found.add(id(stmt))
    return found


def taken(at: ast.AST, name: str) -> CompileError:
    return error_at(at, Code.NAME_CONFLICT, f"`{name}` is state of the lifespan, which a request only reads")


def attribute(base: ast.expr, name: str, ctx: ast.expr_context, at: ast.AST) -> ast.Attribute:
    return placed(ast.Attribute(base, name, ctx), at)


def assigned(target: ast.expr, value: ast.expr, at: ast.AST) -> ast.Assign:
    return placed(ast.Assign(targets=[target], value=value, type_comment=None), at)


class Walker(Transformer):
    def __init__(self, program: WebProgram, facts: Facts, final: bool) -> None:
        self.unit = program.unit
        self.app = program.app
        self.alone = len(program.apps) == 1
        self.facts = facts
        self.final = final
        self.scopes: list[Scope] = []
        self.base = Names(frozenset({self.app.variable}), frozenset())
        self.start = {n for n in (self.app.lifespan, *self.app.startup) if n is not None}

    @property
    def names(self) -> Names:
        return self.scopes[-1].names if self.scopes else self.base

    def module(self, body: list[ast.stmt]) -> list[ast.stmt]:
        self.scopes.append(Scope(self.base, "module", {id(s) for s in body}, {}))
        found = replaced_in(body, self)
        self.scopes.pop()
        return found

    def survey(self, body: list[ast.stmt], module: list[ast.stmt]) -> None:
        self.module(module)
        replaced_in(body, self)

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.scopes.append(Scope(self.names, "later", set(), {}))
        self.generic_visit(node)
        self.scopes.pop()
        return node

    def enter(self, node: Function) -> None:
        start = not self.scopes and node.name in self.start
        lifespan = start and node.name == self.app.lifespan
        kind = "start" if start else "later"
        scope = Scope(names_of(node, self.unit, self.names), kind, set(), local_types(node, self.unit), lifespan)
        scope.tops = top_ids(node, lifespan) if start else set()
        self.scopes.append(scope)
        self.generic_visit(node)
        self.scopes.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.enter(node)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        self.enter(node)
        return node

    def reference(self, e: ast.expr) -> Ref | None:
        if not (isinstance(e, ast.Attribute) and isinstance(e.value, ast.Attribute) and e.value.attr == "state"):
            return None
        owner = e.value.value
        if isinstance(owner, ast.Name) and owner.id in self.names.apps:
            return Ref("app", e.attr, owner)
        if isinstance(owner, ast.Name) and owner.id in self.names.requests:
            return Ref("request", e.attr, owner)
        if self.request_app(owner):
            if not self.alone:
                raise error_at(
                    owner,
                    Code.UNSUPPORTED_SYNTAX,
                    "`request.app` is the app that answers, so a program of several apps has no one state for it",
                    help_only(f"name the app, as `{self.app.variable}.state.{e.attr}`"),
                )
            return Ref("app", e.attr, owner)
        return None

    def request_app(self, e: ast.expr) -> bool:
        return (
            isinstance(e, ast.Attribute)
            and e.attr == "app"
            and isinstance(e.value, ast.Name)
            and e.value.id in self.names.requests
        )

    def bare_state(self, e: ast.Attribute) -> bool:
        owner = e.value
        known = isinstance(owner, ast.Name) and owner.id in {*self.names.apps, *self.names.requests}
        return e.attr == "state" and (known or self.request_app(owner))

    def field(self, ref: Ref, at: ast.AST) -> Field:
        registry = self.facts.app if ref.kind == "app" else self.facts.request
        return registry.setdefault(ref.name, Field(ref.name, at))

    def used(self, ref: Ref, at: ast.AST) -> Field:
        found = self.field(ref, at)
        if not self.final:
            found.early |= self.scopes[-1].kind != "later"
        return found

    def holder(self, ref: Ref, at: ast.AST) -> ast.expr:
        if ref.kind == "app":
            return loaded(STATE, at)
        assert isinstance(ref.holder, ast.Name)
        return attribute(loaded(ref.holder.id, at), "state", ast.Load(), at)

    def guess(self, value: ast.expr) -> ast.expr | None:
        return value_annotation(value, self.scopes[-1].env, self.unit)

    def kept(self, node: ast.stmt, ref: Ref, guess: ast.expr | None, explicit: bool) -> None:
        found = self.field(ref, node)
        found.stored = True
        if guess is not None and (found.type is None or (explicit and not found.explicit)):
            found.type, found.explicit = guess, explicit
        scope = self.scopes[-1]
        found.defining |= ref.kind == "app" and (scope.kind == "module" or id(node) in scope.tops)

    def store(self, node: ast.stmt, ref: Ref, value: ast.expr, annotation: ast.expr | None) -> list[ast.stmt]:
        if not self.scopes:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "state is assigned inside functions, not at the top level")
        guess = annotation if annotation is not None else self.guess(value)
        if not self.final:
            self.kept(node, ref, guess, annotation is not None)
        made = self.visit(value)
        base = self.holder(ref, node)
        target = attribute(base, f"s_{ref.name}", ast.Store(), node)
        flag = attribute(self.holder(ref, node), f"h_{ref.name}", ast.Store(), node)
        return [assigned(target, made, node), assigned(flag, placed(ast.Constant(True), node), node)]

    def changed(self, node: ast.stmt, target: ast.expr) -> Ref | None:
        ref = self.reference(target)
        if ref is None:
            self.generic_visit(node)
        elif ref.kind == "request" and ref.name in self.facts.life:
            raise taken(node, ref.name)
        return ref

    def assignment(self, node: ast.Assign | ast.AnnAssign) -> ast.stmt | list[ast.stmt]:
        target = assigned_target(node)
        if target is None:
            refs = [self.reference(t) for t in node.targets] if isinstance(node, ast.Assign) else []
            if any(refs):
                raise error_at(
                    node, Code.UNSUPPORTED_SYNTAX, "a state field is assigned by itself, as `app.state.name = v`"
                )
            self.generic_visit(node)
            return node
        ref = self.changed(node, target)
        if ref is None:
            return node
        if node.value is None:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a state field is declared where it gets its value")
        return self.store(node, ref, node.value, node.annotation if isinstance(node, ast.AnnAssign) else None)

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        return self.assignment(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt | list[ast.stmt]:
        return self.assignment(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.stmt | list[ast.stmt]:
        ref = self.changed(node, node.target)
        if ref is None:
            return node
        found = self.used(ref, node)
        value = self.visit(node.value)
        target = attribute(self.holder(ref, node), f"s_{ref.name}", ast.Store(), node)
        step = placed(ast.AugAssign(target, node.op, value), node)
        if not self.final or (found.defining and not found.early and ref.kind == "app"):
            return step
        found.checked = True
        return [placed(ast.Expr(self.call(self.holder(ref, node), f"need_{ref.name}", node)), node), step]

    def visit_Delete(self, node: ast.Delete) -> ast.stmt:
        if any(self.reference(t) is not None for t in node.targets):
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a state field cannot be deleted")
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        ref = self.reference(node)
        if ref is None:
            if self.bare_state(node):
                raise error_at(
                    node,
                    Code.UNSUPPORTED_SYNTAX,
                    "the state object is not a value here",
                    help_only("name the field, as `app.state.name`"),
                )
            self.generic_visit(node)
            return node
        if not self.scopes:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "state is read inside functions, not at the top level")
        if not isinstance(node.ctx, ast.Load):
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "a state field is assigned by a statement of its own, as `app.state.name = v`",
            )
        return self.read(ref, node)

    def call(self, holder: ast.expr, method: str, at: ast.AST) -> ast.Call:
        return placed(ast.Call(attribute(holder, method, ast.Load(), at), [], []), at)

    def read(self, ref: Ref, node: ast.Attribute) -> ast.expr:
        if ref.kind == "request":
            return self.read_request(ref, node)
        found = self.used(ref, node)
        if not self.final:
            return node
        if found.defining and not found.early:
            return attribute(loaded(STATE, node), f"s_{ref.name}", ast.Load(), node)
        found.guarded = True
        return self.call(loaded(STATE, node), f"get_{ref.name}", node)

    def read_request(self, ref: Ref, node: ast.Attribute) -> ast.expr:
        if not self.final:
            self.facts.reads.append((ref.name, node))
            return node
        if ref.name in self.facts.life:
            return attribute(loaded(STATE, node), f"l_{ref.name}", ast.Load(), node)
        self.facts.request[ref.name].guarded = True
        return self.call(self.holder(ref, node), f"get_{ref.name}", node)

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        value = node.value
        if not (isinstance(value, ast.Yield) and self.scopes and self.scopes[-1].lifespan):
            self.generic_visit(node)
            return node
        given = value.value
        if given is None:
            return node
        keys = given.keys if isinstance(given, ast.Dict) else []
        if not isinstance(given, ast.Dict) or any(k is None or string_literal(k) is None for k in keys):
            raise error_at(
                given,
                Code.UNSUPPORTED_SYNTAX,
                'a lifespan yields its state as a dict display with text keys, as `yield {"db": db}`',
            )
        return [*self.lifespan_state(node, given), placed(ast.Expr(placed(ast.Yield(None), node)), node)]

    def lifespan_state(self, node: ast.Expr, given: ast.Dict) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for key, item in zip(given.keys, given.values, strict=True):
            name = None if key is None else string_literal(key)
            assert key is not None and name is not None
            if not self.final:
                found = self.facts.life.setdefault(name, Field(name, key))
                found.stored = True
                found.type = found.type or self.guess(item)
            target = attribute(loaded(STATE, node), f"l_{name}", ast.Store(), node)
            out.append(assigned(target, self.visit(item), node))
        return out


def assigned_somewhere(facts: Facts) -> None:
    for name, at in facts.reads:
        if name not in facts.life and name not in facts.request:
            raise error_at(at, Code.UNRESOLVED_ATTRIBUTE, f"`request.state.{name}` is read, but nothing assigns it")
    for where, registry in (("app", facts.app), ("request", facts.request)):
        for name, found in registry.items():
            if not found.stored:
                raise error_at(
                    found.node, Code.UNRESOLVED_ATTRIBUTE, f"`{where}.state.{name}` is read, but never assigned"
                )


def typed(facts: Facts) -> None:
    for registry in (facts.app, facts.request):
        for name, found in registry.items():
            if found.type is None:
                raise error_at(
                    found.node,
                    Code.MISSING_ANNOTATION,
                    f"the type of the state field `{name}` is not known from its value",
                    help_only(f"write it where it is assigned, as `app.state.{name}: T = value`"),
                )
    for name, found in facts.life.items():
        if found.type is None:
            raise error_at(
                found.node,
                Code.MISSING_ANNOTATION,
                f"the type of the lifespan state `{name}` is not known from its value",
                help_only(
                    f'give the value a variable with a type, as `{name}: T = ...` and `yield {{"{name}": {name}}}`'
                ),
            )


def checked(facts: Facts) -> None:
    for name, found in facts.request.items():
        if name in facts.life:
            raise taken(found.node, name)
    assigned_somewhere(facts)
    typed(facts)


def class_text(name: str, flagged: list[Field], lifespan: list[Field]) -> str:
    lines = [f"class {name}:", "    def __init__(self) -> None:"]
    kept = [("s", found) for found in flagged] + [("l", found) for found in lifespan]
    for i, (prefix, found) in enumerate(kept):
        local = f"{V}s{i}"
        lines += [
            f"        {local}: {found.type_text} = {w('unset')}()",
            f"        self.{prefix}_{found.name}: {found.type_text} = {local}",
        ]
        if prefix == "s":
            lines.append(f"        self.h_{found.name}: bool = False")
    for found in flagged:
        message = f"'State' object has no attribute '{found.name}'"
        guard = [f"        if not self.h_{found.name}:", f"            raise AttributeError({message!r})"]
        if found.guarded:
            head = f"    def get_{found.name}(self) -> borrow[{found.type_text}]:"
            lines += [head, *guard, f"        return self.s_{found.name}"]
        if found.checked:
            lines += [f"    def need_{found.name}(self) -> None:", *guard]
    return "\n".join(lines) + "\n"


def generated(program: WebProgram, facts: Facts) -> None:
    if facts.app or facts.life:
        program.state_source = class_text(CLASS, list(facts.app.values()), list(facts.life.values()))
        program.state_source += f"\n\n{STATE} = {CLASS}()\n"
    if facts.request:
        program.request_fields = class_text(REQUEST_CLASS, list(facts.request.values()), []) + "\n\n"
        program.server.request_state = True


def noted_lifespan(program: WebProgram, facts: Facts) -> None:
    for index, dep in enumerate(program.life):
        node = program.unit.defs[dep.func]
        returns = dependency_type(dep, program.unit)
        if returns != "None":
            facts.life[field_of(index)] = Field(field_of(index), node, parsed_at(returns, node), stored=True)


def lower_state(program: WebProgram) -> None:
    facts = Facts()
    Walker(program, facts, False).survey(copied(program.body), copied(program.module_state))
    noted_lifespan(program, facts)
    if not (facts.app or facts.request or facts.life or program.module_state):
        return
    checked(facts)
    walker = Walker(program, facts, True)
    program.starting = walker.module(program.module_state)
    program.body = replaced_in(program.body, walker)
    generated(program, facts)

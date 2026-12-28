import ast
from collections.abc import Callable, Iterator
from typing import TypeGuard

from typethon.syntax.annotation_parts import name_of, named_base, present_members, subscripts, unquoted
from typethon.syntax.arguments import defaults_by_name, fixed_parameters
from typethon.syntax.contracts import contract_of
from typethon.syntax.declarations import annotated_fields, functions_by_name
from typethon.syntax.expressions import dict_entries, dotted_name, is_literal, named, plain_items, same_expression
from typethon.syntax.import_forms import reads_member
from typethon.syntax.imports import imports_in
from typethon.syntax.names import names_within, read_as, stored_attributes
from typethon.syntax.scopes import Comprehension, Scope, holder, names_held_in, names_module, scope_table, scopes_in
from typethon.syntax.statements import is_block
from typethon.syntax.walk import parents_in, walk

Function = ast.FunctionDef | ast.AsyncFunctionDef
Loop = ast.For | ast.AsyncFor | ast.While
Definition = Function | ast.ClassDef
BLOCKS = ("body", "orelse", "finalbody")
CALLABLE, REDUCE, KEY = "Callable", "reduce", "key"
MODULE, PARTIAL = "functools", "partial"


def fields_in(tree: ast.Module) -> set[str]:
    classes = [n for n in walk(tree) if isinstance(n, ast.ClassDef)]
    return {name_of(field.target) for node in classes for field in annotated_fields(node)}


def defaults_of(node: Function) -> dict[str, ast.expr | None]:
    return defaults_by_name(node.args)


def callable_arity(annotation: ast.expr | None) -> int | None:
    if annotation is None:
        return None
    for member in present_members(contract_of(unquoted(annotation))[1]):
        if isinstance(member, ast.Subscript) and name_of(member.value) == CALLABLE:
            taken = subscripts(member)[0]
            return len(taken.elts) if isinstance(taken, ast.List) else None
    return None


def written_value(e: ast.expr) -> bool:
    return is_literal(e) or (isinstance(e, ast.Tuple) and all(map(written_value, e.elts)))


def is_partial(e: ast.AST) -> TypeGuard[ast.Call]:
    if not isinstance(e, ast.Call) or not reads_member(e.func, MODULE, PARTIAL):
        return False
    return bool(e.args) and not isinstance(e.args[0], ast.Starred)


def harmless(e: ast.expr) -> bool:
    items = plain_items(e)
    if is_partial(e):
        items = [*e.args, *(k.value for k in e.keywords)]
    return isinstance(e, ast.Name | ast.Lambda) or is_literal(e) or (items is not None and all(map(harmless, items)))


def worked_out_before(parent: ast.AST, child: ast.AST) -> list[ast.expr] | None:
    if isinstance(parent, ast.keyword):
        return []
    if isinstance(parent, ast.Dict | ast.List | ast.Set | ast.Tuple):
        parts = dict_entries(parent) if isinstance(parent, ast.Dict) else parent.elts
        return parts[: next(i for i, part in enumerate(parts) if part is child)]
    if not isinstance(parent, ast.Call) or parent.func is child:
        return None
    given: list[tuple[ast.AST, ast.expr]] = [*((a, a) for a in parent.args), *((k, k.value) for k in parent.keywords)]
    at = next(i for i, (part, _) in enumerate(given) if part is child)
    called = [] if dotted_name(parent.func) is not None else [parent.func]
    return [*called, *(value for _, value in given[:at])]


def runs_first(statement: ast.stmt, value: ast.AST) -> bool:
    if isinstance(statement, ast.For):
        return statement.iter is value
    if isinstance(statement, ast.If):
        return statement.test is value
    return isinstance(statement, ast.Assign | ast.AnnAssign | ast.Expr | ast.Return) and statement.value is value


class Uses:
    def __init__(self, tree: ast.Module) -> None:
        self.parents = parents_in(tree)
        self.scopes = scopes_in(scope_table(tree))
        self.where: dict[ast.AST, Scope] = {n: scope for scope in self.scopes for n in scope.reads}
        self.outer = {name for scope in self.scopes for name in scope.outer}
        self.loaded = [n for n in names_within(tree) if isinstance(n.ctx, ast.Load)]
        self.stored = {n.attr for n in stored_attributes(tree)} | fields_in(tree)
        self.modules = {i.local for i in imports_in(tree) if i.whole}
        self.classes = [n for n in walk(tree) if isinstance(n, ast.ClassDef)]

    def ancestors(self, node: ast.AST) -> Iterator[ast.AST]:
        while node in self.parents:
            node = self.parents[node]
            yield node

    def function_around(self, node: ast.AST) -> ast.AST | None:
        return next((a for a in self.ancestors(node) if isinstance(a, Function | ast.Lambda)), None)

    def in_class_body(self, node: ast.AST) -> bool:
        around = next((a for a in self.ancestors(node) if isinstance(a, Definition | ast.Lambda)), None)
        return isinstance(around, ast.ClassDef)

    def assigned(self, taken: Callable[[ast.expr], bool]) -> list[tuple[Scope, str, list[ast.Assign]]]:
        found: list[tuple[Scope, str, list[ast.Assign]]] = []
        for scope in self.scopes:
            for name, sites in scope.sites.items():
                held = [self.parents.get(site) for site in sites if isinstance(site, ast.Name)]
                stored = [s for s in held if isinstance(s, ast.Assign) and len(s.targets) == 1 and taken(s.value)]
                if stored and not isinstance(scope.node, ast.ClassDef | Comprehension):
                    found.append((scope, name, stored))
        return found

    def reads_of(self, scope: Scope, name: str) -> list[ast.Name] | None:
        reads = read_as(self.loaded, name)
        if name in self.outer or any(n not in self.where for n in reads):
            return None
        return [n for n in reads if holder(self.where[n], name) is scope]

    def follows(self, statement: ast.stmt, read: ast.Name) -> bool:
        parent = self.parents[statement]
        if isinstance(parent, ast.Module) and self.function_around(read) is not None:
            return True
        blocks = [getattr(parent, name, None) for name in BLOCKS]
        block = next((b for b in blocks if is_block(b) and statement in b), [])
        later = block[block.index(statement) + 1 :] if block else []
        return any(a in later for a in self.ancestors(read))

    def definition(self, e: ast.expr) -> ast.AST | None:
        scope = self.where.get(e)
        found = holder(scope, e.id) if scope is not None and isinstance(e, ast.Name) else None
        sites = found.sites[e.id] if found is not None and isinstance(e, ast.Name) else []
        return sites[0] if len(sites) == 1 and isinstance(sites[0], Definition) else None

    def is_repeated(self, site: ast.AST, within: ast.AST) -> bool:
        for a in self.ancestors(site):
            if a is within or isinstance(a, Loop):
                return a is not within
        return False

    def is_fixed(self, e: ast.Name) -> bool:
        scope = self.where.get(e)
        if scope is None or e.id in self.outer:
            return names_module(e)
        found = holder(scope, e.id)
        if found is None or isinstance(found.node, Comprehension):
            return True
        first, *others = found.sites[e.id]
        return not others and (isinstance(first, ast.arg | Definition) or not self.is_repeated(first, found.node))

    def is_module(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Attribute):
            return self.is_module(e.value)
        if not isinstance(e, ast.Name) or names_module(e):
            return isinstance(e, ast.Name)
        return e.id in self.modules and e in self.where and holder(self.where[e], e.id) is None

    def is_steady(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Attribute):
            return isinstance(e.value, ast.Name) and self.is_module(e.value)
        return written_value(e) or isinstance(e, ast.Lambda) or (isinstance(e, ast.Name) and self.is_fixed(e))

    def means_the_same(self, e: ast.expr, read: ast.Name) -> bool:
        hidden = names_held_in(e) if isinstance(e, ast.Lambda) else set[str]()
        there = self.where[read]
        names = [n for n in names_within(e) if n.id not in hidden and not names_module(n)]
        return all(n in self.where and holder(self.where[n], n.id) is holder(there, n.id) for n in names)

    def signature(self, e: ast.expr) -> tuple[Function, int] | None:
        found = self.method(e) if isinstance(e, ast.Attribute) else self.definition(e)
        if not isinstance(found, Function) or found.decorator_list:
            return None
        return found, 1 if isinstance(e, ast.Attribute) else 0

    def class_of_self(self, e: ast.Attribute) -> ast.ClassDef | None:
        around = [a for a in self.ancestors(e) if isinstance(a, Definition)]
        outer, function = (around[-1], around[-2]) if len(around) > 1 else (None, None)
        if not isinstance(outer, ast.ClassDef) or not isinstance(function, Function) or not function.args.args:
            return None
        return outer if named(e.value, (function.args.args[0].arg,)) else None

    def method(self, e: ast.Attribute) -> Function | None:
        outer = self.class_of_self(e)
        return None if outer is None else functions_by_name(outer.body).get(e.attr)

    def heirs(self, name: str) -> list[ast.ClassDef]:
        family, found = {name}, list[ast.ClassDef]()
        for node in self.classes:
            if not family.isdisjoint(map(named_base, node.bases)):
                family.add(node.name)
                found.append(node)
        return found

    def redefined(self, e: ast.expr) -> set[str]:
        outer = self.class_of_self(e) if isinstance(e, ast.Attribute) else None
        if not isinstance(e, ast.Attribute) or outer is None:
            return set()
        own, *others = [
            defaults_of(method)
            for node in [outer, *self.heirs(outer.name)]
            if (method := functions_by_name(node.body).get(e.attr)) is not None
        ]
        given = {name: default for name, default in own.items() if default is not None}
        return {name for name, value in given.items() if not all(same_expression(value, o.get(name)) for o in others)}

    def parameters(self, e: ast.expr) -> list[tuple[str, ast.expr | None]]:
        made = self.definition(e)
        init = functions_by_name(made.body).get("__init__") if isinstance(made, ast.ClassDef) else None
        if isinstance(made, ast.ClassDef) and init is None:
            return [] if made.bases else [(name_of(f.target), f.annotation) for f in annotated_fields(made)]
        found = self.signature(e) if init is None else (init, 1)
        return [] if found is None else [(a.arg, a.annotation) for a in fixed_parameters(found[0].args)[found[1] :]]

    def arity(self, e: ast.expr) -> int | None:
        parent = self.parents[e]
        if isinstance(parent, ast.Call) and e in parent.args:
            return self.taken_by(parent, parent.args.index(e))
        if isinstance(parent, ast.keyword):
            return self.taken_as(parent)
        if isinstance(parent, ast.AnnAssign):
            return callable_arity(parent.annotation)
        around = self.function_around(e) if isinstance(parent, ast.Return) else None
        return callable_arity(around.returns) if isinstance(around, ast.FunctionDef) else None

    def taken_as(self, given: ast.keyword) -> int | None:
        call = self.parents[given]
        wanted = dict(self.parameters(call.func)) if isinstance(call, ast.Call) else {}
        return 1 if given.arg == KEY and not wanted else callable_arity(wanted.get(given.arg or ""))

    def taken_by(self, call: ast.Call, index: int) -> int | None:
        wanted = self.parameters(call.func)
        if wanted or index or self.definition(call.func) is not None:
            return callable_arity(wanted[index][1]) if index < len(wanted) else None
        builtin = {"map": len(call.args) - 1, "filter": 1} if isinstance(call.func, ast.Name) else {}
        return 2 if name_of(call.func) == REDUCE else builtin.get(name_of(call.func))

    def given(self, read: ast.Name) -> ast.Call | int | None:
        parent = self.parents[read]
        return parent if isinstance(parent, ast.Call) and parent.func is read else self.arity(read)

    def hoisted_before(self, e: ast.expr) -> ast.stmt | None:
        child: ast.AST = e
        for parent in self.ancestors(e):
            if isinstance(parent, ast.stmt):
                return parent if runs_first(parent, child) else None
            before = worked_out_before(parent, child)
            if before is None or not all(map(harmless, before)):
                return None
            child = parent
        return None

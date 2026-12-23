import ast
from collections.abc import Callable, Container
from types import UnionType
from typing import TypeGuard

from typethon.diagnostics.errors import CompileError, span_of
from typethon.middle.program import Rewrite
from typethon.middle.types import (
    BOOL,
    JSONV,
    NONE,
    ClassT,
    DynT,
    LitT,
    Mode,
    OptT,
    Type,
    UnionT,
    immutable,
    is_false,
    joined_literal,
)
from typethon.syntax.astutil import (
    assigned_value,
    called,
    compared_pair,
    endless,
    is_none,
    is_not,
    is_store,
    loaded,
    names_within,
    nodes_in,
    without_names,
)
from typethon.syntax.walk import walk
from typethon.typeck.any_values import whole_path
from typethon.typeck.choices import Again
from typethon.typeck.context import CheckContext, LoopExits, Narrowed, R

ASSIGNED = ".="


def merged(parts: list[Narrowed]) -> Narrowed:
    return {name: t for part in parts for name, t in part.items()}


def either(a: Type | None, b: Type | None) -> Type | None:
    if a is None or b is None:
        return None
    if isinstance(a, LitT) and isinstance(b, LitT):
        return joined_literal(a, b)
    return a if a == b else None


def common(parts: list[Narrowed]) -> Narrowed:
    found: Narrowed = {}
    for name, first in parts[0].items():
        held: Type | None = first
        for part in parts[1:]:
            held = either(held, part.get(name))
        if held is not None:
            found[name] = held
    return found


def exits(body: list[ast.stmt], never: Container[ast.expr]) -> bool:
    last = body[-1] if body else None
    if isinstance(last, ast.If):
        return exits(last.body, never) and exits(last.orelse, never)
    if isinstance(last, ast.Expr):
        return last.value in never
    return isinstance(last, ast.Return | ast.Break | ast.Continue | ast.Raise)


def compares_once(test: ast.expr, kinds: UnionType) -> TypeGuard[ast.Compare]:
    return isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], kinds)


def members(t: Type) -> list[Type]:
    inner = t.inner if isinstance(t, OptT) else t
    parts = list(inner.members) if isinstance(inner, UnionT) else []
    return [*parts, *([inner] if isinstance(t, OptT) else [])]


def tested(s: ast.AST) -> list[ast.expr]:
    return [s.test] if isinstance(s, ast.If | ast.While | ast.Assert) else []


def possible(narrowed: Narrowed, key: str, t: OptT | UnionT) -> list[Type]:
    found = narrowed.get(f"{key}.|")
    if isinstance(found, UnionT):
        return list(found.members)
    inner = t.inner if isinstance(t, OptT) else t
    return [*(inner.members if isinstance(inner, UnionT) else [inner]), *([NONE] if isinstance(t, OptT) else [])]


def narrowed_to(key: str, left: list[Type]) -> Narrowed:
    if len(left) == 1 and left != [NONE]:
        return {key: left[0]}
    return {f"{key}.|": UnionT(tuple(left))}


def within(key: str, roots: set[str | None], strict: bool) -> bool:
    path = whole_path(key)
    return any(root is not None and (path.startswith(root + ".") or (path == root and not strict)) for root in roots)


class Narrowing(CheckContext):
    killed: list[set[str]]
    instance_tests: dict[ast.expr, tuple[Narrowed, Narrowed]]

    def block(self, body: list[ast.stmt]) -> Narrowed | None:
        saved = dict(self.narrowed)
        self.killed.append(set())
        for s in body:
            self.attempt(s)
        end = None if exits(body, self.never) else dict(self.narrowed)
        killed = self.killed.pop()
        if self.killed:
            self.killed[-1] |= killed
        self.narrowed = without_names(saved, killed)
        return end

    def attempt(self, s: ast.stmt) -> None:
        before = (dict(self.narrowed), self.loops, self.handling)
        depths = [(held, len(held)) for held in (self.killed, self.exits, self.key_loops)]
        try:
            self.stmt(s)
            if isinstance(s, ast.Assert):
                self.narrow(self.narrowing(s.test)[0])
        except CompileError as e:
            self.recover(e)
            self.learn_later_calls(s)
            self.narrowed, self.loops, self.handling = before
            for held, depth in depths:
                del held[depth:]
            self.kill_assigned([s], lent=True)
            self.poison(s)

    def recover(self, e: CompileError) -> None:
        if self.strict or self.module.modes.size != self.known_modes:
            raise e
        func = self.current()
        self.errors.record(self.advised(e), func.node, self.copies.get(func.node))

    def poison(self, s: ast.AST) -> None:
        names = names_within(s)
        tests = [n for t in tested(s) for n in names_within(t)]
        stored = {self.bindings.key(n) for n in names if isinstance(n.ctx, ast.Store)}
        filled = {self.bindings.key(n) for n in names} & set(self.partial)
        narrowed = {self.bindings.key(n) for n in tests} & set(self.current().vars)
        self.poisoned |= stored | filled | narrowed
        for key in filled:
            del self.partial[key]

    def require_known(self, e: ast.Name) -> None:
        if self.bindings.key(e) in self.poisoned:
            raise CompileError()

    def narrow_stored(self, s: ast.Assign, read_back: ast.expr | None) -> None:
        key, declared = self.path_key(s.targets[0]), self.types.get(s.targets[0])
        if key is None or declared is None:
            return
        if declared == JSONV:
            self.narrow(self.same_value(key, s.value))
            return
        given = self.types.get(read_back) if read_back is not None else None
        present = given is not None and given != NONE and not isinstance(given, OptT)
        got = declared.inner if present and isinstance(declared, OptT) else self.types.get(s.value)
        if got is not None and got in members(declared):
            self.narrow({key: got, f"{key}{ASSIGNED}": got})

    def assigned(self, e: ast.expr) -> bool:
        return f"{self.path_key(e)}{ASSIGNED}" in self.narrowed

    def path_key(self, e: ast.expr) -> str | None:
        if isinstance(e, ast.NamedExpr):
            return self.path_key(e.target)
        if isinstance(e, ast.Name):
            key = self.bindings.key(e)
            return key if key in self.current().vars else None
        if isinstance(e, ast.Attribute):
            base = self.path_key(e.value)
            return None if base is None else f"{base}.{e.attr}"
        return None

    def narrowed_type(self, e: ast.Name | ast.Attribute, t: Type) -> Type:
        key = self.path_key(e)
        if key is None:
            return t
        if key not in self.narrowed:
            self.doubt(e, key)
            return t
        self.unwrapped[e] = t
        return self.narrowed[key]

    def narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]:
        if is_not(test):
            when_true, when_false = self.narrowing(test.operand)
            return when_false, when_true
        if isinstance(test, ast.BoolOp):
            parts = [self.narrowing(v) for v in test.values]
            trues = [p[0] for p in parts]
            falses = [p[1] for p in parts]
            if isinstance(test.op, ast.And):
                return merged(trues), common(falses)
            return common(trues), merged(falses)
        if test in self.instance_tests:
            return self.instance_tests[test]
        if isinstance(test, ast.Name | ast.Attribute | ast.NamedExpr):
            return self.truth_narrowing(test)
        none = self.none_narrowing(test)
        return none if any(none) else self.equal_narrowing(test)

    def truth_narrowing(self, test: ast.Name | ast.Attribute | ast.NamedExpr) -> tuple[Narrowed, Narrowed]:
        found = self.optional_path(test)
        if found is not None:
            return {found[0]: found[1].inner}, {}
        rewrite = self.truths.get(test)
        if rewrite is not None and rewrite.negate and rewrite.call in self.instance_tests:
            is_false_member, otherwise = self.instance_tests[rewrite.call]
            return otherwise, is_false_member
        return {}, {}

    def always_true(self, t: Type) -> bool:
        return isinstance(t, ClassT | DynT) and self.no_truth_method(t)

    def union_truth(self, test: ast.expr, t: Type) -> bool:
        if not isinstance(test, ast.Name | ast.Attribute) or not isinstance(t, UnionT):
            return False
        falsy = [m for m in t.members if is_false(m)]
        if len(falsy) != 1 or not all(self.always_true(m) for m in t.members if not is_false(m)):
            return False
        call = called("isinstance", [test, loaded("bool", test)], test)
        self.expr(call, BOOL, Mode.READ)
        self.truths[test] = Rewrite(call, negate=True)
        return True

    def optional_path(self, e: ast.expr) -> tuple[str, OptT] | None:
        key, t = self.path_key(e), self.types.get(e)
        return None if key is None or key in self.narrowed or not isinstance(t, OptT) else (key, t)

    def equal_narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]:
        if not compares_once(test, ast.Eq | ast.NotEq):
            return {}, {}
        left, right = compared_pair(test)
        same, other = self.present_when_equal(left, right) or self.literal_narrowing(left, right)
        return (same, other) if isinstance(test.ops[0], ast.Eq) else (other, same)

    def present_when_equal(self, left: ast.expr, right: ast.expr) -> tuple[Narrowed, Narrowed] | None:
        path = self.optional_path(left)
        if path is None or self.types.get(right) != path[1].inner or not immutable(path[1].inner):
            return None
        return {path[0]: path[1].inner}, {}

    def literal_narrowing(self, left: ast.expr, right: ast.expr) -> tuple[Narrowed, Narrowed]:
        t = self.types.get(left)
        value = right.value if isinstance(right, ast.Constant) else None
        key = self.path_key(left) if isinstance(t, LitT) and value in t.values else None
        if key is None or not isinstance(t, LitT):
            return {}, {}
        held, rest = [tuple(v for v in t.values if (v == value) is same) for same in (True, False)]
        return {key: LitT(t.name, held)}, {key: LitT(t.name, rest)} if rest else {}

    def none_narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]:
        typed = self.typed_narrowing(test)
        if typed is not None:
            return typed
        if not compares_once(test, ast.Is | ast.IsNot) or not is_none(test.comparators[0]):
            return {}, {}
        found = self.present_path(test.left)
        return (found, {}) if isinstance(test.ops[0], ast.IsNot) else ({}, found)

    def present_path(self, e: ast.expr) -> Narrowed:
        key, t = self.optional_path(e) or ("", None)
        left = [] if t is None else [m for m in possible(self.narrowed, key, t) if m != NONE]
        return {} if t is None else {key: t.inner, **(narrowed_to(key, left) if left else {})}

    def unnarrowed(self, e: ast.expr) -> Type:
        saved = dict(self.narrowed)
        key = self.path_key(e)
        if key is not None:
            self.narrowed.pop(key, None)
        t = self.expr(e, None, Mode.READ)
        self.narrowed = saved
        return t

    def each_branch(self, e: ast.IfExp, visit: Callable[[ast.expr], R]) -> list[R]:
        self.condition(e.test)
        found = []
        for branch, names in zip((e.body, e.orelse), self.narrowing(e.test), strict=True):
            saved = dict(self.narrowed)
            self.narrow(names)
            found.append(visit(branch))
            self.narrowed = saved
        return found

    def narrow(self, names: Narrowed) -> None:
        self.narrowed.update(names)

    def kill_paths(self, changed: set[str | None], lent: set[str | None]) -> None:
        keys = {k for k in self.narrowed if within(k, changed, False) or within(k, lent, True)}
        for key in keys:
            del self.narrowed[key]
        self.unended = {at: name for at, name in self.unended.items() if not within(at[1], changed, False)}
        if self.killed:
            self.killed[-1] |= keys

    def narrowed_block(self, body: list[ast.stmt], names: Narrowed) -> Narrowed | None:
        saved = dict(self.narrowed)
        self.narrow(names)
        end = self.block(body)
        self.narrowed = {k: v for k, v in saved.items() if k in self.narrowed or k in names}
        return end

    def stable_keys(self, body: list[ast.stmt]) -> Narrowed:
        if span_of(body[0]) in self.choices.unstable:
            return {}
        stored = {self.stored_key(n) for s in body for n in walk(s) if is_store(n)}
        return {k: t for k, t in self.narrowed.items() if k in stored and k in self.current().vars}

    def verify_stable(self, body: list[ast.stmt], stable: Narrowed, ends: list[Narrowed | None]) -> None:
        held = [end for end in ends if end is not None]
        if any(end.get(key) != t for key, t in stable.items() for end in held):
            self.choices.unstable.add(span_of(body[0]))
            raise Again()

    def after_loop(self, s: ast.While, end: Narrowed | None, exits: LoopExits) -> None:
        states = [*([] if end is None or endless(s) else [end]), *exits.breaks]
        if states:
            self.narrow(common(states))

    def kill_assigned(self, body: list[ast.stmt], lent: bool = False) -> None:
        stable = self.stable_keys(body) if lent else {}
        nodes = nodes_in(body)
        updated = {n.target for n in nodes if isinstance(n, ast.AugAssign)}
        stored = [n for n in nodes if isinstance(n, ast.Name | ast.Attribute) and isinstance(n.ctx, ast.Store)]
        changed = {self.stored_key(n) for n in stored if n not in updated}
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        receivers = [n.func.value for n in calls if isinstance(n.func, ast.Attribute)]
        values = [value for value in map(assigned_value, nodes) if value is not None]
        given = [*(a for n in calls for a in n.args), *receivers, *values] if lent else []
        self.kill_paths(changed, {self.path_key(a) for a in given})
        self.narrow(stable)

    def stored_key(self, e: ast.Name | ast.Attribute) -> str | None:
        if isinstance(e, ast.Name):
            return self.bindings.key(e)
        return self.path_key(e)

import ast
from collections.abc import Callable

from typethon.astutil import compares_identity, is_none, is_not
from typethon.context import CheckContext, Narrowed, R
from typethon.types import NONE, LitT, Mode, OptT, Type, UnionT, joined_literal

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


def exits(body: list[ast.stmt]) -> bool:
    last = body[-1] if body else None
    if isinstance(last, ast.If):
        return exits(last.body) and exits(last.orelse)
    return isinstance(last, ast.Return | ast.Break | ast.Continue | ast.Raise)


def members(t: Type) -> list[Type]:
    inner = t.inner if isinstance(t, OptT) else t
    parts = list(inner.members) if isinstance(inner, UnionT) else []
    return [*parts, *([inner] if isinstance(t, OptT) else [])]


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
    return any(root is not None and (key.startswith(root + ".") or (key == root and not strict)) for root in roots)


class Narrowing(CheckContext):
    killed: list[set[str]]
    instance_tests: dict[ast.Call, tuple[Narrowed, Narrowed]]
    unwrapped: dict[ast.expr, Type]

    def block(self, body: list[ast.stmt]) -> Narrowed | None:
        saved = dict(self.narrowed)
        self.killed.append(set())
        for s in body:
            self.stmt(s)
            if isinstance(s, ast.Assert):
                self.narrow(self.narrowing(s.test)[0])
        end = None if exits(body) else dict(self.narrowed)
        killed = self.killed.pop()
        if self.killed:
            self.killed[-1] |= killed
        self.narrowed = {k: v for k, v in saved.items() if k not in killed}
        return end

    def narrow_stored(self, s: ast.Assign, read_back: bool) -> None:
        key, declared = self.path_key(s.targets[0]), self.types.get(s.targets[0])
        if key is None or declared is None:
            return
        got = declared.inner if read_back and isinstance(declared, OptT) else self.types.get(s.value)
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
        if key is None or key not in self.narrowed:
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
        if isinstance(test, ast.Call) and test in self.instance_tests:
            return self.instance_tests[test]
        if isinstance(test, ast.Name | ast.Attribute | ast.NamedExpr):
            return self.truth_narrowing(test)
        none = self.none_narrowing(test)
        return none if any(none) else self.literal_narrowing(test)

    def truth_narrowing(self, test: ast.Name | ast.Attribute | ast.NamedExpr) -> tuple[Narrowed, Narrowed]:
        found = self.optional_path(test)
        return ({}, {}) if found is None else ({found[0]: found[1].inner}, {})

    def optional_path(self, e: ast.expr) -> tuple[str, OptT] | None:
        key, t = self.path_key(e), self.types.get(e)
        return None if key is None or key in self.narrowed or not isinstance(t, OptT) else (key, t)

    def literal_narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]:
        if not (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq | ast.NotEq)
            and isinstance(test.comparators[0], ast.Constant)
        ):
            return {}, {}
        key, t, value = self.path_key(test.left), self.types.get(test.left), test.comparators[0].value
        if key is None or not isinstance(t, LitT) or value not in t.values:
            return {}, {}
        held, rest = [tuple(v for v in t.values if (v == value) is same) for same in (True, False)]
        same: Narrowed = {key: LitT(t.name, held)}
        other: Narrowed = {key: LitT(t.name, rest)} if rest else {}
        return (same, other) if isinstance(test.ops[0], ast.Eq) else (other, same)

    def none_narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]:
        if not (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and compares_identity(test)
            and is_none(test.comparators[0])
        ):
            return {}, {}
        found = self.optional_path(test.left)
        if found is None:
            return {}, {}
        key, t = found
        left = [m for m in possible(self.narrowed, key, t) if m != NONE]
        present = {key: t.inner, **narrowed_to(key, left)} if left else {key: t.inner}
        return (present, {}) if isinstance(test.ops[0], ast.IsNot) else ({}, present)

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
        if self.killed:
            self.killed[-1] |= keys

    def narrowed_block(self, body: list[ast.stmt], names: Narrowed) -> Narrowed | None:
        saved = dict(self.narrowed)
        self.narrow(names)
        end = self.block(body)
        self.narrowed = {k: v for k, v in saved.items() if k in self.narrowed or k in names}
        return end

    def kill_assigned(self, body: list[ast.stmt], lent: bool = False) -> None:
        nodes = [n for s in body for n in ast.walk(s)]
        updated = {n.target for n in nodes if isinstance(n, ast.AugAssign)}
        stored = [n for n in nodes if isinstance(n, ast.Name | ast.Attribute) and isinstance(n.ctx, ast.Store)]
        changed = {self.stored_key(n) for n in stored if n not in updated}
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        receivers = [n.func.value for n in calls if isinstance(n.func, ast.Attribute)]
        values = [n.value for n in nodes if isinstance(n, ast.Assign | ast.AnnAssign) and n.value is not None]
        given = [*(a for n in calls for a in n.args), *receivers, *values] if lent else []
        self.kill_paths(changed, {self.path_key(a) for a in given})

    def stored_key(self, e: ast.Name | ast.Attribute) -> str | None:
        if isinstance(e, ast.Name):
            return self.bindings.key(e)
        return self.path_key(e)

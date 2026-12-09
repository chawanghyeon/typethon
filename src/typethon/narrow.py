import ast

from typethon.astutil import compares_identity
from typethon.context import CheckContext, Narrowed
from typethon.program import Bindings
from typethon.syntax import is_none, is_store
from typethon.types import Mode, OptT, Type


def merged(parts: list[Narrowed]) -> Narrowed:
    return {name: t for part in parts for name, t in part.items()}


def common(parts: list[Narrowed]) -> Narrowed:
    return {name: t for name, t in parts[0].items() if all(part.get(name) == t for part in parts[1:])}


def exits(body: list[ast.stmt]) -> bool:
    return bool(body) and isinstance(body[-1], ast.Return | ast.Break | ast.Continue | ast.Raise)


def assigned_names(body: list[ast.stmt], bindings: Bindings) -> set[str]:
    nodes = [n for s in body for n in ast.walk(s)]
    updated = {n.target for n in nodes if isinstance(n, ast.AugAssign)}
    stored = [n for n in nodes if is_store(n) and n not in updated]
    return {bindings.key(n) for n in stored}


class Narrowing(CheckContext):
    narrowed: Narrowed
    killed: list[set[str]]
    instance_tests: dict[ast.Call, tuple[str, Type]]

    def block(self, body: list[ast.stmt]) -> None:
        saved = dict(self.narrowed)
        self.killed.append(set())
        for s in body:
            self.stmt(s)
            if isinstance(s, ast.If) and not s.orelse and exits(s.body):
                self.narrow(self.narrowing(s.test)[1])
            elif isinstance(s, ast.Assert):
                self.narrow(self.narrowing(s.test)[0])
        killed = self.killed.pop()
        if self.killed:
            self.killed[-1] |= killed
        self.narrowed = {k: v for k, v in saved.items() if k not in killed}

    def narrowing(self, test: ast.expr) -> tuple[Narrowed, Narrowed]:
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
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
            name, t = self.instance_tests[test]
            return {name: t}, {}
        name, present = self.none_name(test)
        if name is None:
            return {}, {}
        t = self.current().vars[name].type
        assert isinstance(t, OptT)
        return ({name: t.inner}, {}) if present else ({}, {name: t.inner})

    def none_name(self, test: ast.expr) -> tuple[str | None, bool]:
        if not (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and compares_identity(test)
            and isinstance(test.left, ast.Name)
            and is_none(test.comparators[0])
        ):
            return None, False
        name = self.bindings.key(test.left)
        var = self.current().vars.get(name)
        if var is None or not isinstance(var.type, OptT) or name in self.narrowed:
            return None, False
        return name, isinstance(test.ops[0], ast.IsNot)

    def unnarrowed(self, e: ast.expr) -> Type:
        saved = dict(self.narrowed)
        if isinstance(e, ast.Name):
            self.narrowed.pop(self.bindings.key(e), None)
        t = self.expr(e, None, Mode.READ)
        self.narrowed = saved
        return t

    def narrow(self, names: Narrowed) -> None:
        self.narrowed.update(names)

    def kill(self, names: set[str]) -> None:
        for name in names:
            self.narrowed.pop(name, None)
        self.killed[-1] |= names

    def narrowed_block(self, body: list[ast.stmt], names: Narrowed) -> None:
        saved = dict(self.narrowed)
        self.narrow(names)
        self.block(body)
        self.narrowed = {k: v for k, v in saved.items() if k in self.narrowed or k in names}

    def kill_assigned(self, body: list[ast.stmt]) -> None:
        self.kill(assigned_names(body, self.bindings))

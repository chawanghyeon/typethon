import ast
from dataclasses import dataclass, field

from typethon.checker import Func, Program, is_place, root_name
from typethon.errors import error_at
from typethon.types import NONE, Kind, Mode, is_copy

State = dict[str, str]


@dataclass
class Effects:
    moved: set[str] = field(default_factory=set)
    changed: set[str] = field(default_factory=set)


def join(*states: State | None) -> State | None:
    live = [s for s in states if s is not None]
    if not live:
        return None
    out: State = {}
    for s in live:
        for name, reason in s.items():
            out.setdefault(name, reason)
    return out


class FlowChecker:
    def __init__(self, prog: Program, func: Func) -> None:
        self.prog = prog
        self.func = func
        self.state: State | None = {
            name: "is used before it is assigned" for name, var in func.vars.items() if var.kind is Kind.LOCAL
        }
        self.frozen: dict[str, int] = {}
        self.effects: list[Effects] = [Effects()]
        self.breaks: list[list[State | None]] = []
        self.continues: list[list[State | None]] = []

    def run(self) -> None:
        self.block(self.func.node.body)
        if self.state is not None and self.func.ret != NONE:
            raise error_at(self.func.node, f"`{self.func.name}` can reach its end without returning a value")

    def live(self) -> State:
        assert self.state is not None
        return self.state

    def block(self, body: list[ast.stmt]) -> None:
        for s in body:
            if self.state is None:
                return
            self.stmt(s)

    def stmt(self, s: ast.stmt) -> None:
        getattr(self, f"stmt_{type(s).__name__}")(s)

    def stmt_Assign(self, s: ast.Assign | ast.AnnAssign) -> None:
        target = s.targets[0] if isinstance(s, ast.Assign) else s.target
        assert s.value is not None
        self.expr(s.value)
        self.write(target, s)

    stmt_AnnAssign = stmt_Assign

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        self.read_place(s.target)
        self.expr(s.value)
        self.write(s.target, s)

    def stmt_Expr(self, s: ast.Expr) -> None:
        self.expr(s.value)

    def stmt_If(self, s: ast.If) -> None:
        self.expr(s.test)
        start = dict(self.live())
        self.block(s.body)
        after_body = self.state
        self.state = start
        self.block(s.orelse)
        self.state = join(after_body, self.state)

    def stmt_While(self, s: ast.While) -> None:
        self.loop(s.body, s.test, None)

    def stmt_Return(self, s: ast.Return) -> None:
        if s.value is not None:
            self.expr(s.value)
        self.state = None

    def stmt_Break(self, s: ast.Break) -> None:
        self.breaks[-1].append(self.state)
        self.state = None

    def stmt_Continue(self, s: ast.Continue) -> None:
        self.continues[-1].append(self.state)
        self.state = None

    def stmt_Pass(self, s: ast.Pass) -> None:
        pass

    def stmt_For(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        if s in self.prog.range_loops:
            assert isinstance(s.iter, ast.Call)
            for a in s.iter.args:
                self.expr(a)
            self.loop(s.body, None, s.target.id)
            return
        self.expr(s.iter)
        root = root_name(s.iter) if is_place(s.iter) else None
        if root is not None:
            self.frozen[root] = self.frozen.get(root, 0) + 1
        self.loop(s.body, None, None)
        if root is not None:
            self.frozen[root] -= 1

    def loop(self, body: list[ast.stmt], test: ast.expr | None, counter: str | None) -> None:
        entry = dict(self.live())
        head = entry
        while True:
            self.state = dict(head)
            if test is not None:
                self.expr(test)
            after_test = self.state
            if counter is not None:
                self.live().pop(counter, None)
            self.breaks.append([])
            self.continues.append([])
            self.block(body)
            breaks = self.breaks.pop()
            end = join(self.state, *self.continues.pop())
            new_head = join(entry, end)
            assert new_head is not None
            if new_head == head:
                break
            head = new_head
        self.state = join(after_test, *breaks)

    def check_init(self, e: ast.expr, name: str) -> None:
        reason = self.live().get(name)
        if reason is not None:
            raise error_at(e, f"`{name}` {reason}")

    def mutable(self, e: ast.expr, root: str) -> None:
        var = self.func.vars[root]
        kind = var.kind
        if kind is Kind.READ and not is_copy(var.type):
            raise error_at(e, f"cannot change read-only parameter `{root}`; declare it `inout[...]`")
        if kind is Kind.LOOP:
            raise error_at(e, f"cannot change loop variable `{root}`; it borrows a list element")
        if self.frozen.get(root):
            raise error_at(e, f"cannot change `{root}` while looping over it")
        self.effects[-1].changed.add(root)

    def read_place(self, e: ast.expr) -> None:
        if isinstance(e, ast.Name):
            self.check_init(e, e.id)
        elif isinstance(e, ast.Attribute):
            self.read_place(e.value)
        elif isinstance(e, ast.Subscript):
            self.read_place(e.value)
            self.expr(e.slice)

    def write(self, target: ast.expr, s: ast.stmt) -> None:
        if isinstance(target, ast.Name):
            name = target.id
            kind = self.func.vars[name].kind
            if kind is not Kind.LOCAL and kind is not Kind.OWN:
                self.mutable(target, name)
            elif self.frozen.get(name):
                raise error_at(target, f"cannot change `{name}` while looping over it")
            self.live().pop(name, None)
            return
        if not isinstance(s, ast.AugAssign):
            self.read_place(target)
        self.mutable(target, root_name(target))

    def expr(self, e: ast.expr) -> None:
        use = self.prog.uses.get(e)
        if is_place(e):
            self.place(e, use)
        elif isinstance(e, ast.Call):
            self.call(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and use is Mode.OWN and not is_copy(self.prog.types[e]):
            raise error_at(e, "cannot move out of a field or a list element; use `.copy()`")
        elif isinstance(e, ast.BoolOp):
            self.expr(e.values[0])
            states = [self.state]
            for v in e.values[1:]:
                self.expr(v)
                states.append(self.state)
            self.state = join(*states)
        elif isinstance(e, ast.IfExp):
            self.expr(e.test)
            start = dict(self.live())
            self.expr(e.body)
            after_body = self.state
            self.state = start
            self.expr(e.orelse)
            self.state = join(after_body, self.state)
        else:
            for child in ast.iter_child_nodes(e):
                if isinstance(child, ast.expr):
                    self.expr(child)

    def place(self, e: ast.expr, use: Mode | None) -> None:
        root = root_name(e)
        self.read_place(e)
        if use is Mode.INOUT:
            self.mutable(e, root)
        if use is not Mode.OWN or is_copy(self.prog.types[e]):
            return
        if not isinstance(e, ast.Name):
            raise error_at(e, "cannot move out of a field or a list element; use `.copy()`")
        kind = self.func.vars[root].kind
        if kind is not Kind.LOCAL and kind is not Kind.OWN:
            raise error_at(e, f"cannot move out of {kind.value} `{root}`; use `{root}.copy()`")
        if self.frozen.get(root):
            raise error_at(e, f"cannot move `{root}` while looping over it")
        self.live()[root] = f"was moved at line {e.lineno}; use `.copy()` to keep it"
        self.effects[-1].moved.add(root)

    def held_roots(self, e: ast.expr) -> set[str]:
        if is_place(e):
            return {root_name(e)}
        if isinstance(e, ast.IfExp):
            return self.held_roots(e.body) | self.held_roots(e.orelse)
        return set()

    def call(self, e: ast.Call) -> None:
        args: list[ast.expr] = list(e.args)
        if isinstance(e.func, ast.Attribute) and self.prog.calls[e][0] == "method":
            args.insert(0, e.func.value)
        held: list[tuple[set[str], Mode | None]] = []
        effects: list[Effects] = []
        for a in args:
            self.effects.append(Effects())
            self.expr(a)
            effect = self.effects.pop()
            effects.append(effect)
            self.effects[-1].moved |= effect.moved
            self.effects[-1].changed |= effect.changed
            use = self.prog.uses.get(a)
            borrowed = use is Mode.INOUT or (use is Mode.READ and not is_copy(self.prog.types[a]))
            held.append((self.held_roots(a) if borrowed else set(), use))
        for i, (roots, mode) in enumerate(held):
            for j, (other, other_mode) in enumerate(held):
                shared = roots & other
                if j != i and shared and Mode.INOUT in (mode, other_mode):
                    root = min(shared)
                    raise error_at(args[j], f"`{root}` is passed as inout and also passed again in this call")
            for j, effect in enumerate(effects):
                changed = roots & (effect.moved | effect.changed)
                if j != i and changed:
                    raise error_at(args[j], f"`{min(changed)}` is borrowed by another argument of this call")


def check_ownership(prog: Program) -> None:
    for func in prog.funcs.values():
        FlowChecker(prog, func).run()

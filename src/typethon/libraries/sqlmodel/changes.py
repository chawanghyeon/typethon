import ast
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field, replace
from functools import reduce
from itertools import takewhile

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, line_after
from typethon.libraries.sqlmodel.query import Query
from typethon.libraries.sqlmodel.tables import Table
from typethon.syntax.annotation_parts import type_names
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import call_args, called_name, called_on, calls_builtin, keyword_values
from typethon.syntax.contracts import INOUT, written_contract
from typethon.syntax.expressions import is_none, listed_items, named
from typethon.syntax.flow import endless
from typethon.syntax.names import read_names, without_names
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import Visitor, walk

PICKS = ("first", "one", "one_or_none")
TERMINALS = ("all", *PICKS)
ADDING = ("add", "add_all")
SHRINKING = ("clear", "pop", "remove")
GONE, ITEMS, AHEAD = " ", " *", "+"
END = "the end of the function"
LISTS = {"list", "List", "Sequence", "Iterable"}
CHANGING = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr)
ADVICE = "add `{}` after the change: typethon writes an object as it is when it is added"
UNSURE = "if the session holds this object, add `{}` after the change; if not, that stores a new row, so change a copy"
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Held:
    change: ast.AST | None = None
    name: str = ""
    tables: frozenset[str] = frozenset()
    home: str = ""
    written: bool = False
    fresh: bool = False
    stale: bool = False


State = dict[str, Held]


@dataclass
class Context:
    tables: dict[str, Table]
    classes: set[str]
    aliases: set[str]
    functions: dict[str, FunctionNode]
    changing: set[str]
    adding: dict[str, set[str]]


@dataclass
class Scope:
    sessions: set[str] = field(default_factory=set)
    queries: dict[str, Query] = field(default_factory=dict)
    results: set[str] = field(default_factory=set)
    models: set[str] = field(default_factory=set)
    lent: set[str] = field(default_factory=set)
    dropped: dict[int, list[ast.stmt]] = field(default_factory=dict)


@dataclass
class Loop:
    stopped: list[State] = field(default_factory=list)
    again: list[State] = field(default_factory=list)


def session_call(e: ast.AST | None, scope: Scope, attr: str) -> ast.Call | None:
    receiver = called_on(e, attr) if e is not None else None
    return e if isinstance(e, ast.Call) and named(receiver, scope.sessions) else None


def terminal_of(e: ast.AST, scope: Scope) -> tuple[ast.Call, str] | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr in TERMINALS:
        inner = session_call(e.func.value, scope, "exec")
        return (inner, e.func.attr) if inner is not None else None
    return None


def result_kind(ctx: Context, e: ast.expr | None, scope: Scope) -> str | None:
    function = ctx.functions.get(called_name(e) or "") if isinstance(e, ast.Call) else None
    if function is None or not isinstance(e, ast.Call) or not any(named(a, scope.sessions) for a in call_args(e)):
        return None
    names = type_names(function.returns)
    if names.isdisjoint(ctx.tables):
        return None
    return "one" if names.isdisjoint(LISTS) else "many"


def fetch_kind(ctx: Context, e: ast.expr | None, scope: Scope) -> str | None:
    if session_call(e, scope, "get") is not None:
        return "one"
    found = terminal_of(e, scope) if e is not None else None
    if found is not None:
        return "many" if found[1] == "all" else "one"
    listed = e is not None and named(called_on(e, "all"), scope.results)
    return "many" if listed or session_call(e, scope, "exec") is not None else result_kind(ctx, e, scope)


def changes_argument(a: ast.arg) -> bool:
    return a.annotation is not None and written_contract(a.annotation)[0] == INOUT


def added_names(function: FunctionNode) -> set[str]:
    calls = [n for n in walk(function) if isinstance(n, ast.Call) and n.args]
    given = [n.args[0] for n in calls if isinstance(n.func, ast.Attribute) and n.func.attr in ADDING]
    return {e.id for value in given for e in listed_items(value) if isinstance(e, ast.Name)}


def handed_over(ctx: Context, node: ast.Call) -> list[tuple[ast.expr, bool]]:
    name = called_name(node) or ""
    function = ctx.functions.get(name)
    if function is None:
        return []
    params = own_parameters(function.args)
    given = dict(zip((p.arg for p in params), node.args, strict=False)) | keyword_values(node)
    return [(given[p.arg], p.arg in ctx.adding[name]) for p in params if p.arg in given and changes_argument(p)]


def adds_names(s: ast.stmt, scope: Scope) -> bool:
    calls = [session_call(s.value, scope, attr) for attr in ADDING] if isinstance(s, ast.Expr) else []
    given = [e for call in calls if call is not None for a in call_args(call) for e in listed_items(a)]
    return bool(given) and all(isinstance(e, ast.Name) for e in given)


def leading_adds(body: list[ast.stmt], scope: Scope) -> list[ast.stmt]:
    return list(takewhile(lambda s: adds_names(s, scope), body))


def either(a: Held, b: Held) -> Held:
    kept = b if a.change is None else a
    marks = {"written": a.written or b.written, "fresh": a.fresh and b.fresh, "stale": a.stale or b.stale}
    return replace(kept, home=a.home if a.home == b.home else "", **marks)


def joined(a: State | None, b: State | None) -> State | None:
    if a is None or b is None:
        return b if a is None else a
    return {name: either(a.get(name, held), b.get(name, held)) for name, held in (a | b).items()}


def broken_off(state: State, home: str) -> State:
    left, rest = state.get(f"{home}{AHEAD}"), without_names(state, (f"{home}{AHEAD}",))
    return rest if left is None or left.change is None else {**rest, home: left}


class Changes(Visitor):
    def __init__(self, ctx: Context, scope: Scope) -> None:
        self.ctx = ctx
        self.scope = scope
        self.state: State | None = {name: Held() for name in scope.lent}
        self.lists: set[str] = set()
        self.kinds: dict[str, set[str]] = {}
        self.loops: list[Loop] = []
        self.opened = 0
        self.statement: ast.stmt | None = None
        self.lost: dict[ast.AST, tuple[str, str]] = {}
        self.stored: set[str] = set()
        self.keys = {t.key.name for t in ctx.tables.values()}
        self.touched: set[str] = set()
        self.reverted: dict[str, ast.Name] = {}

    @property
    def held(self) -> State:
        return self.state or {}

    def lose(self, names: Iterable[str], before: str) -> None:
        for name in names:
            held = self.held.get(name, Held())
            if held.change is not None:
                self.lost.setdefault(held.change, (held.name, before))

    def cleared(self, names: Iterable[str]) -> State:
        return {**self.held, **{name: replace(self.held.get(name, Held()), change=None) for name in names}}

    def let_go(self, names: Collection[str]) -> None:
        dirty = [(name, self.held[name]) for name in self.held if name in names and self.held[name].change]
        moved = {held.home or f"{name}{GONE}": held for name, held in dirty}
        self.state = {**without_names(self.held, names), **moved}

    def gather(self, home: str) -> None:
        dirty = {name: held for name, held in self.held.items() if held.change and home in (name, held.home)}
        if home and dirty:
            self.state = {**self.cleared(dirty), f"{home}{AHEAD}": next(iter(dirty.values()))}

    def resized(self, e: ast.expr) -> None:
        whole = e.value if isinstance(e, ast.Subscript | ast.Starred) else e
        if isinstance(whole, ast.Name):
            home, gone = f"{whole.id}{ITEMS}", f"{whole.id}{GONE}"
            left = {name: replace(held, home="") if held.home == home else held for name, held in self.held.items()}
            self.state = {gone if name == home and held.change else name: held for name, held in left.items()}

    def leave(self) -> None:
        if not self.opened:
            self.lose([name for name in self.held if name.removesuffix(GONE) not in self.scope.lent], END)
        self.state = None

    def read_tables(self, e: ast.expr) -> set[str]:
        names = read_names(e)
        returned = [type_names(f.returns) for name, f in self.ctx.functions.items() if name in names]
        known = [self.kinds[name] for name in names if name in self.kinds]
        steps = (names, set[str]().union(*returned), set[str]().union(*known))
        return next((found for step in steps if (found := step & self.ctx.tables.keys())), set())

    def block(self, body: list[ast.stmt], start: State | None) -> State | None:
        self.state = start
        for s in body:
            if self.state is None:
                break
            self.statement = s
            self.visit(s)
        return self.state

    def place(self, e: ast.expr) -> str | None:
        if isinstance(e, ast.Name):
            return e.id
        return source_text(e) if isinstance(e, ast.Subscript) and named(e.value, self.lists) else None

    def change(self, owner: ast.expr, at: ast.expr) -> None:
        name = self.place(owner)
        if name is not None and (name in self.held or not isinstance(owner, ast.Name)):
            whole = self.statement if isinstance(self.statement, CHANGING) else at
            tables = frozenset(self.kinds.setdefault(name, self.read_tables(owner)))
            held = self.held.get(name, Held())
            self.touched |= set() if held.fresh else {name}
            made = replace(held, change=whole, name=name, tables=tables, written=not held.fresh)
            self.state = {**self.held, name: made}

    def store(self, target: ast.expr, value: ast.expr | None) -> None:
        if isinstance(target, ast.Attribute):
            self.change(target.value, target)
        elif isinstance(target, ast.Tuple):
            for part in target.elts:
                self.store(part, None)
        else:
            self.resized(target)
            if isinstance(target, ast.Name):
                self.bind(target.id, value)

    def bind(self, name: str, value: ast.expr | None) -> None:
        self.let_go({name})
        self.kinds[name] = set() if value is None else self.read_tables(value)
        kind = fetch_kind(self.ctx, value, self.scope)
        if kind == "many":
            self.lists.add(name)
        elif kind == "one" or (isinstance(value, ast.Subscript) and self.place(value) is not None):
            self.state = {**self.held, name: Held()}
            self.stored.add(name)

    def home_of(self, source: ast.expr) -> str:
        if calls_builtin(source, "enumerate") and source.args:
            return self.home_of(source.args[0])
        return f"{source.id}{ITEMS}" if named(source, self.lists) else ""

    def loop_over(self, target: ast.expr, source: ast.expr) -> None:
        if calls_builtin(source, "enumerate") and isinstance(target, ast.Tuple) and source.args:
            self.loop_over(target.elts[-1], source.args[0])
        elif isinstance(target, ast.Name):
            self.kinds[target.id] = self.read_tables(source)
            home = self.home_of(source)
            if home or fetch_kind(self.ctx, source, self.scope) == "many":
                ahead = self.held.get(f"{home}{AHEAD}", Held())
                self.state = {**self.held, target.id: replace(ahead, home=home)}

    def marked(self, name: str, **marks: bool) -> Held:
        return replace(self.held.get(name, Held()), change=None, **marks)

    def added(self, names: Iterable[str]) -> None:
        self.state = {**self.held, **{name: self.marked(name, fresh=self.is_new(name)) for name in names}}

    def is_new(self, name: str) -> bool:
        return name not in self.held or self.held[name].fresh

    def read_again(self, names: Iterable[str]) -> None:
        again = {name: self.marked(name, written=False, fresh=False, stale=False) for name in names}
        self.state = {**self.held, **again}

    def committed(self) -> None:
        self.state = {name: replace(held, written=False, fresh=False) for name, held in self.held.items()}

    def taken_back(self) -> None:
        back = [name for name, held in self.held.items() if held.written]
        homes = {self.held[name].home.removesuffix(ITEMS) for name in back}
        lists = {*homes, *(name.partition("[")[0] for name in back if "[" in name)} - {""}
        kept = {name: self.marked(name, written=False) for name in self.held}
        self.state = {**kept, **{name: self.marked(name, written=False, stale=True) for name in [*back, *lists]}}

    def risked(self, state: State | None, names: Collection[str]) -> State | None:
        if state is None:
            return None
        return {name: replace(held, written=held.written or name in names) for name, held in state.items()}

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load) and self.held.get(node.id, Held()).stale:
            self.reverted.setdefault(node.id, node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if not isinstance(node.value, ast.Name) or node.attr not in self.keys:
            self.visit(node.value)

    def visit_Compare(self, node: ast.Compare) -> None:
        if not isinstance(node.left, ast.Name) or not all(map(is_none, node.comparators)):
            self.generic_visit(node)

    def comprehended(self, node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp) -> None:
        own = {name for loop in node.generators for name in read_names(loop.target)}
        hidden = {name: held for name, held in self.held.items() if name in own}
        self.visit(node.generators[0].iter)
        self.state = without_names(self.held, own)
        self.generic_visit(node)
        self.state = {**self.held, **hidden}

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        for target in node.targets:
            self.store(target, node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)
            self.store(node.target, node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.visit(node.value)
        if isinstance(node.target, ast.Attribute):
            self.visit(node.target.value)
            self.store(node.target, None)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.visit(node.value)
        self.store(node.target, node.value)

    def visit_Delete(self, node: ast.Delete) -> None:
        for target in node.targets:
            self.visit(target)
            self.resized(target)

    def visit_Call(self, node: ast.Call) -> None:
        again = any(session_call(node, self.scope, attr) is not None for attr in ("refresh", "delete"))
        if not again or not all(isinstance(a, ast.Name) for a in node.args):
            self.generic_visit(node)
        func = node.func
        if isinstance(func, ast.Attribute) and named(func.value, self.scope.sessions):
            self.asked(func.attr, listed_items(node.args[0]) if node.args else [])
        elif isinstance(func, ast.Attribute) and func.attr in self.ctx.changing:
            self.change(func.value, node)
        elif isinstance(func, ast.Attribute) and func.attr in SHRINKING:
            self.resized(func.value)
        for given, added in handed_over(self.ctx, node):
            self.resized(given)
            name = self.place(given)
            if not added:
                self.change(given, node)
            elif name is not None:
                self.state = self.cleared([name])

    def queried(self, query: ast.expr) -> list[str]:
        read = self.read_tables(query)
        own = [(name, held) for name, held in self.held.items() if name not in self.scope.lent]
        return [name for name, held in own if read & held.tables]

    def asked(self, attr: str, given: list[ast.expr]) -> None:
        names = {name for name in map(self.place, given) if name is not None}
        before = f"the next `{attr}`"
        if attr in ("commit", "flush"):
            self.lose(self.held, before)
        elif attr == "exec" and given:
            self.lose(self.queried(given[0]), before)
        elif attr == "refresh":
            self.lose(names, before)
        if attr in ADDING:
            self.added(names)
            self.stored |= names
        self.settle(attr, names)

    def settle(self, attr: str, names: set[str]) -> None:
        if attr == "refresh":
            self.read_again(names)
            self.stored |= names
        elif attr == "commit":
            self.committed()
        elif attr == "delete":
            self.state = without_names(self.held, names)
        elif attr == "rollback":
            self.taken_back()
        elif attr == "close":
            self.state = self.cleared(self.held)

    def visit_If(self, node: ast.If) -> None:
        self.visit(node.test)
        start = self.state
        self.state = joined(self.block(node.body, start), self.block(node.orelse, start))

    def visit_For(self, node: ast.For | ast.AsyncFor) -> None:
        self.visit(node.iter)
        self.let_go(read_names(node.target))
        home = self.home_of(node.iter)
        self.gather(home)
        self.looped(node, home)

    def visit_While(self, node: ast.While) -> None:
        self.visit(node.test)
        self.looped(node, "")

    def looped(self, node: ast.For | ast.AsyncFor | ast.While, home: str) -> None:
        loop, head = Loop(), self.held
        self.loops.append(loop)
        for _ in range(2):
            self.state = head
            if not isinstance(node, ast.While):
                self.let_go(read_names(node.target))
                self.loop_over(node.target, node.iter)
            head = reduce(joined, [self.block(node.body, self.state), *loop.again], head) or {}
        self.loops.pop()
        done = without_names(head, (f"{home}{AHEAD}",))
        over = None if isinstance(node, ast.While) and endless(node) else self.block(node.orelse, done)
        self.state = reduce(joined, [broken_off(state, home) for state in loop.stopped], over)

    def visit_Break(self, node: ast.Break) -> None:
        self.loops[-1].stopped.append(self.held)
        self.state = None

    def visit_Continue(self, node: ast.Continue) -> None:
        self.loops[-1].again.append(self.held)
        self.state = None

    def visit_Return(self, node: ast.Return) -> None:
        self.generic_visit(node)
        self.leave()

    def visit_Raise(self, node: ast.Raise) -> None:
        self.generic_visit(node)
        self.state = None

    def visit_Try(self, node: ast.Try | ast.TryStar) -> None:
        start, before = self.state, self.touched
        self.touched = set()
        done = self.block(node.body, start)
        early = joined(self.block(leading_adds(node.body, self.scope), start), done)
        early, self.touched = self.risked(early, self.touched), before | self.touched
        outs = [self.block(node.orelse, done), *(self.block(h.body, early) for h in node.handlers)]
        self.block(node.finalbody, reduce(joined, outs))

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            self.visit(item)
        opens = any(called_name(item.context_expr) == "Session" for item in node.items)
        self.opened += opens
        self.block(node.body, self.state)
        self.opened -= opens
        if opens and self.state is not None:
            self.state = {}

    def visit_Match(self, node: ast.Match) -> None:
        self.visit(node.subject)
        start = self.state
        self.state = reduce(joined, [start, *(self.block(case.body, start) for case in node.cases)])

    def skipped(self, node: ast.AST) -> None:
        pass

    visit_AsyncFor = visit_For
    visit_TryStar = visit_Try
    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehended
    visit_AsyncWith = visit_With
    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = visit_ClassDef = skipped


def lost_change(change: ast.AST, name: str, before: str, changes: Changes) -> CompileError:
    message = f"`{name}` is changed, and a path from there to {before} does not give it to `session.add`"
    sessions, known = changes.scope.sessions, name not in changes.scope.lent or name in changes.stored
    session = next(iter(sessions)) if len(sessions) == 1 else None
    added = f"{session or 'session'}.add({name})"
    fix = help_only((ADVICE if known else UNSURE).format(added))
    if known and session is not None and isinstance(change, ast.stmt):
        fix = Fix(fix.message, Applicability.UNSAFE, (line_after(change, added),))
    return error_at(change, Code.INVALID_CALL, message, fix)


def reverted_read(name: str, node: ast.Name, changes: Changes) -> CompileError:
    session = next(iter(changes.scope.sessions)) if len(changes.scope.sessions) == 1 else "session"
    message = f"SQLModel gives `{name}` its stored values back at `rollback`, and typethon keeps the changed ones"
    again = f"query `{name}` again" if name in changes.lists else f"write `{session}.refresh({name})`"
    return error_at(node, Code.INVALID_CALL, message, help_only(f"{again} after the rollback"))


def check_changes(ctx: Context, scope: Scope, body: list[ast.stmt]) -> None:
    changes = Changes(ctx, scope)
    if changes.block(body, changes.state) is not None:
        changes.leave()
    lost = [lost_change(change, *found, changes) for change, found in changes.lost.items()]
    lost += [reverted_read(name, node, changes) for name, node in changes.reverted.items()]
    if lost:
        raise CompileError(*(d for e in lost for d in e.diagnostics))


def changing_methods(classes: Iterable[ast.ClassDef]) -> set[str]:
    methods = [m for c in classes for m in c.body if isinstance(m, FunctionNode)]
    return {"sqlmodel_update", *(m.name for m in methods if any(map(changes_argument, m.args.args[:1])))}

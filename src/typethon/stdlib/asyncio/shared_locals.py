import ast
import copy
from dataclasses import dataclass

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.natives import built
from typethon.middle.types import SYNC_PREFIX
from typethon.syntax.astutil import (
    after_imports,
    bound_in,
    called,
    called_name,
    calls_within,
    defines,
    fixed_parameters,
    global_names,
    has_yield,
    is_block,
    is_store,
    loaded,
    loaded_names,
    named,
    own_nodes,
    parameter_names,
    parents_in,
    placed,
    starred,
    tree_text,
)

Function = ast.FunctionDef | ast.AsyncFunctionDef
Creation = ast.Assign | ast.AnnAssign
Parents = dict[ast.AST, ast.AST]
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFINITIONS = (*FUNCTIONS, ast.ClassDef)
LOOPS = (ast.For, ast.AsyncFor, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
SCOPES = (*FUNCTIONS, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
SPAWNING = ("create_task", "gather")
CONTAINERS = frozenset({"list", "dict", "set", "deque", "defaultdict", "Counter", "OrderedDict"})
CLEARED = frozenset({"list", "dict", "set"})
CONSTANTS = (int, str, float, bool)
VALUE_BASES = frozenset(
    {
        "Enum",
        "IntEnum",
        "StrEnum",
        "Flag",
        "IntFlag",
        "NamedTuple",
        "TypedDict",
        "Protocol",
        "Exception",
        "BaseException",
    }
)
TABLE = "AsyncioCells"


@dataclass(frozen=True)
class Cell:
    n: int
    annotation: ast.expr

    @property
    def table(self) -> str:
        return f"{TABLE}{self.n}"

    @property
    def count(self) -> str:
        return f"AsyncioCount{self.n}"

    @property
    def free(self) -> str:
        return f"AsyncioFree{self.n}"

    @property
    def new(self) -> str:
        return f"AsyncioNew{self.n}"

    @property
    def hold(self) -> str:
        return f"AsyncioHold{self.n}"

    @property
    def release(self) -> str:
        return f"AsyncioRelease{self.n}"

    @property
    def clears(self) -> bool:
        return root_name(self.annotation) in CLEARED


def cell_source(cell: Cell) -> str:
    shape = tree_text(cell.annotation)
    clear = f"        {cell.table}[slot].clear()\n" if cell.clears else ""
    return f"""{cell.table}: list[{shape}] = []
{cell.count}: list[int] = []
{cell.free}: list[int] = []


def {cell.new}(value: own[{shape}]) -> int:
    if len({cell.free}) > 0:
        slot = {cell.free}.pop()
        {cell.table}[slot] = value
        {cell.count}[slot] = 1
        return slot
    {cell.table}.append(value)
    {cell.count}.append(1)
    return len({cell.table}) - 1


def {cell.hold}(slot: int) -> int:
    {cell.count}[slot] += 1
    return slot


def {cell.release}(slot: int) -> None:
    {cell.count}[slot] -= 1
    if {cell.count}[slot] == 0:
{clear}        {cell.free}.append(slot)
"""


def root_name(annotation: ast.expr) -> str | None:
    node = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


def strip_mode(annotation: ast.expr | None) -> ast.expr | None:
    if isinstance(annotation, ast.Subscript) and root_name(annotation) == "inout":
        return annotation.slice
    return annotation


def ancestors(node: ast.AST, parents: Parents) -> set[ast.AST]:
    found: set[ast.AST] = set()
    while node in parents:
        node = parents[node]
        found.add(node)
    return found


def binds(node: ast.AST, name: str) -> bool:
    stored, params = bound_in(node)
    return name in stored or name in params


def uses(node: ast.AST, name: str) -> list[ast.Name]:
    found: list[ast.Name] = []
    for child in ast.iter_child_nodes(node):
        if named(child, (name,)):
            found.append(child)
        elif not (isinstance(child, SCOPES) and binds(child, name)):
            found += uses(child, name)
    return found


def stores(func: Function, name: str) -> list[ast.Name]:
    return [n for n in own_nodes(func) if is_store(n) and n.id == name]


def nested_async(func: Function) -> dict[str, ast.AsyncFunctionDef]:
    return {n.name: n for n in own_nodes(func) if isinstance(n, ast.AsyncFunctionDef)}


def reads(holder: Function) -> set[str]:
    stored, params = bound_in(holder)
    names = loaded_names(holder)
    return names - stored - params


def assigned(func: Function) -> set[str]:
    return {n.id for n in ast.walk(func) if is_store(n)}


def callable_only(func: Function, holder: ast.AsyncFunctionDef) -> bool:
    parts = list(ast.walk(func))
    named = [n for n in parts if isinstance(n, ast.Name) and n.id == holder.name and isinstance(n.ctx, ast.Load)]
    calls = [n for n in parts if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == holder.name]
    return len(named) == len(calls) and not holder.args.posonlyargs and not holder.decorator_list


def spawned_calls(call: ast.Call) -> list[ast.Call]:
    f = call.func
    if not isinstance(f, ast.Attribute) or f.attr not in SPAWNING:
        return []
    return [a for a in call.args if isinstance(a, ast.Call) and called_name(a) is not None]


def matched_arguments(callee: Function, call: ast.Call) -> list[tuple[ast.arg, ast.expr]]:
    if starred(call.args):
        return []
    positional = [*callee.args.posonlyargs, *callee.args.args]
    found = list(zip(positional, call.args, strict=False))
    named = {a.arg: a for a in fixed_parameters(callee.args)}
    return found + [(named[k.arg], k.value) for k in call.keywords if k.arg in named]


def target_of(creation: Creation) -> ast.expr:
    return creation.target if isinstance(creation, ast.AnnAssign) else creation.targets[0]


def place_of(node: ast.AST) -> tuple[int, int]:
    return getattr(node, "lineno", 0), getattr(node, "col_offset", 0)


def kind_of(e: ast.expr) -> str | None:
    if isinstance(e, ast.Constant) and type(e.value) in CONSTANTS:
        return type(e.value).__name__
    return None


def display_text(value: ast.expr) -> str | None:
    if isinstance(value, ast.List | ast.Set) and value.elts:
        kinds = {kind_of(e) for e in value.elts}
        name = "list" if isinstance(value, ast.List) else "set"
        return f"{name}[{kinds.pop()}]" if len(kinds) == 1 and None not in kinds else None
    if isinstance(value, ast.Dict) and value.keys and None not in value.keys:
        keys = {kind_of(k) for k in value.keys if k is not None}
        items = {kind_of(v) for v in value.values}
        if len(keys) == 1 and len(items) == 1 and None not in keys | items:
            return f"dict[{keys.pop()}, {items.pop()}]"
    return None


def guard(at: ast.AST, body: list[ast.stmt], cells: dict[str, Cell]) -> ast.Try:
    release: list[ast.stmt] = [
        placed(ast.Expr(called(c.release, [loaded(name, at)], at)), at) for name, c in cells.items()
    ]
    return placed(ast.Try(body or [placed(ast.Pass(), at)], [], [], release), at)


def entry_guard(stmt: ast.stmt) -> bool:
    test = stmt.test if isinstance(stmt, ast.If) else None
    return isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "__name__"


def imports_own(body: list[ast.stmt]) -> bool:
    return any(
        isinstance(s, ast.ImportFrom) and s.module == "typethon" and any(a.name == "own" for a in s.names) for s in body
    )


class Slots(ast.NodeTransformer):
    def __init__(self, tables: dict[int, str]) -> None:
        self.tables = tables

    def visit_Name(self, node: ast.Name) -> ast.expr:
        table = self.tables.get(id(node))
        if table is None:
            return node
        index = placed(ast.Name(node.id, ast.Load()), node)
        return placed(ast.Subscript(loaded(table, node), index, node.ctx), node)


class Sharing:
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.tree = tree
        self.errors = errors
        self.functions = {s.name: s for s in tree.body if isinstance(s, FUNCTIONS) and not s.decorator_list}
        self.classes = {s.name: s for s in tree.body if isinstance(s, ast.ClassDef)}
        self.cells: list[Cell] = []
        self.clones: dict[tuple[str, tuple[tuple[str, int], ...]], str] = {}

    def run(self) -> None:
        for func in [n for n in ast.walk(self.tree) if isinstance(n, FUNCTIONS)]:
            self.scan(func)
        if self.cells:
            self.declare()

    def declare(self) -> None:
        body = self.tree.body
        at = after_imports(body)
        anchor = body[at] if at < len(body) else body[0]
        if not imports_own(body):
            body[at:at] = built("from typethon import own\n", anchor)
        end = len(body) - 1 if body and entry_guard(body[-1]) else len(body)
        body[end:end] = built("\n\n".join(cell_source(c) for c in self.cells), anchor)

    def scan(self, func: Function) -> None:
        cells = self.discover(func)
        if cells:
            self.rewrite(func, cells, False)

    def discover(self, func: Function) -> dict[str, Cell]:
        cells: dict[str, Cell] = {}
        parents = parents_in(func)
        for call in calls_within(func):
            for target in spawned_calls(call):
                self.share_arguments(func, target, parents, cells)
                self.share_captures(func, target, parents, cells)
        for holder in nested_async(func).values():
            if not callable_only(func, holder):
                for name in reads(holder):
                    cells.pop(name, None)
        return cells

    def callee(self, func: Function, call: ast.Call) -> ast.AsyncFunctionDef | None:
        if not isinstance(call.func, ast.Name):
            return None
        found = self.functions.get(call.func.id)
        local = {n.name for n in own_nodes(func) if defines(n)} | parameter_names(func.args)
        if not isinstance(found, ast.AsyncFunctionDef) or call.func.id in local:
            return None
        return None if has_yield(list(ast.walk(found))) else found

    def share_arguments(self, func: Function, target: ast.Call, parents: Parents, cells: dict[str, Cell]) -> None:
        callee = self.callee(func, target)
        for param, arg in [] if callee is None else matched_arguments(callee, target):
            shape = self.shared_annotation(param.annotation)
            if not isinstance(arg, ast.Name) or arg.id in cells or shape is None:
                continue
            creation = self.creation(func, arg.id, parents)
            if creation is not None and self.used_later(func, arg, creation, parents):
                cells[arg.id] = self.new_cell(arg.id, creation, shape)

    def share_captures(self, func: Function, target: ast.Call, parents: Parents, cells: dict[str, Cell]) -> None:
        holder = nested_async(func).get(target.func.id) if isinstance(target.func, ast.Name) else None
        for name in sorted(reads(holder)) if holder is not None else []:
            creation = self.creation(func, name, parents)
            shape = None if creation is None else self.declared(creation)
            if name not in cells and creation is not None and shape is not None and self.mutable(shape):
                cells[name] = self.new_cell(name, creation, shape)

    def new_cell(self, name: str, creation: Creation, shape: ast.expr) -> Cell:
        given = creation.annotation if isinstance(creation, ast.AnnAssign) else shape
        cell = Cell(len(self.cells) + 1, copy.deepcopy(given))
        self.cells.append(cell)
        self.errors.renames[cell.table] = name
        return cell

    def declared(self, creation: Creation) -> ast.expr | None:
        if isinstance(creation, ast.AnnAssign):
            return creation.annotation
        value = creation.value
        text = display_text(value)
        if text is None and isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
            text = value.func.id if value.func.id in self.classes else None
        return None if text is None else ast.parse(text, mode="eval").body

    def mutable(self, shape: ast.expr) -> bool:
        root = root_name(shape)
        found = self.classes.get(root or "")
        return root in CONTAINERS or (found is not None and self.plain(found))

    def plain(self, cls: ast.ClassDef) -> bool:
        frozen = any(
            isinstance(d, ast.Call)
            and any(
                k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is True for k in d.keywords
            )
            for d in cls.decorator_list
        )
        return not (cls.name.startswith(SYNC_PREFIX) or frozen or {root_name(b) for b in cls.bases} & VALUE_BASES)

    def shared_annotation(self, annotation: ast.expr | None) -> ast.expr | None:
        shape = strip_mode(annotation)
        if shape is None or root_name(shape) == "own" or not self.mutable(shape):
            return None
        return shape

    def creation(self, func: Function, name: str, parents: Parents) -> Creation | None:
        rebound = global_names(ast.walk(func), ast.Global) | global_names(ast.walk(func), ast.Nonlocal)
        made = stores(func, name)
        if name in parameter_names(func.args) or name in rebound or len(made) != 1:
            return None
        owner = parents.get(made[0])
        if isinstance(owner, ast.Assign) and owner.targets == [made[0]]:
            return owner
        if isinstance(owner, ast.AnnAssign) and owner.target is made[0] and owner.value is not None:
            return owner
        return None

    def used_later(self, func: Function, arg: ast.Name, creation: Creation, parents: Parents) -> bool:
        inside = {id(n) for n in own_nodes(func)}
        for use in uses(func, arg.id):
            if use is arg or use is target_of(creation):
                continue
            if id(use) not in inside or place_of(use) > place_of(arg):
                return True
        return self.repeated(arg, creation, parents)

    def repeated(self, arg: ast.Name, creation: Creation, parents: Parents) -> bool:
        outer = ancestors(creation, parents)
        return any(isinstance(n, LOOPS) and n not in outer for n in ancestors(arg, parents))

    def rewrite(self, func: Function, cells: dict[str, Cell], owned: bool) -> None:
        parents = parents_in(func)
        targets = {name: uses(func, name) for name in cells}
        creations = {} if owned else {self.creation(func, name, parents): name for name in cells}
        skip: set[int] = set()
        for call in calls_within(func):
            self.redirect(func, call, cells, targets, skip)
        self.hand_over(func, cells, targets)
        tables = {id(u): cells[n].table for n in cells for u in targets[n] if id(u) not in skip}
        for creation in creations:
            if creation is not None:
                tables.pop(id(target_of(creation)), None)
        Slots(tables).visit(func)
        func.body = [guard(func, func.body, cells)] if owned else self.wrap(func.body, creations, cells)

    def redirect(
        self, func: Function, call: ast.Call, cells: dict[str, Cell], targets: dict[str, list[ast.Name]], skip: set[int]
    ) -> None:
        callee = self.callee(func, call)
        chosen: dict[str, Cell] = {}
        for param, arg in [] if callee is None else matched_arguments(callee, call):
            name = arg.id if isinstance(arg, ast.Name) else ""
            if callee is None or name not in cells or not any(u is arg for u in targets[name]):
                continue
            if self.passes_cell(callee, param):
                chosen[param.arg] = cells[name]
                skip.add(id(arg))
        if callee is None or not chosen:
            return
        call.args = [self.held(a, cells) if id(a) in skip else a for a in call.args]
        for keyword in call.keywords:
            keyword.value = self.held(keyword.value, cells) if id(keyword.value) in skip else keyword.value
        assert isinstance(call.func, ast.Name)
        call.func.id = self.clone(callee, chosen)

    def passes_cell(self, callee: Function, param: ast.arg) -> bool:
        return self.shared_annotation(param.annotation) is not None and param.arg not in assigned(callee)

    def held(self, arg: ast.expr, cells: dict[str, Cell]) -> ast.expr:
        assert isinstance(arg, ast.Name)
        return called(cells[arg.id].hold, [arg], arg)

    def hand_over(self, func: Function, cells: dict[str, Cell], targets: dict[str, list[ast.Name]]) -> None:
        for holder in nested_async(func).values():
            inside = {id(n) for n in ast.walk(holder)}
            read = sorted(name for name in cells if any(id(u) in inside for u in targets[name]))
            if not read:
                continue
            for call in calls_within(func):
                if called_name(call) == holder.name:
                    call.args[0:0] = [called(cells[n].hold, [loaded(n, call)], call) for n in read]
            holder.args.args[0:0] = [placed(ast.arg(n, loaded("int", holder)), holder) for n in read]
            holder.body = [guard(holder, holder.body, {n: cells[n] for n in read})]

    def clone(self, callee: Function, chosen: dict[str, Cell]) -> str:
        key = (callee.name, tuple(sorted((p, c.n) for p, c in chosen.items())))
        known = self.clones.get(key)
        if known is not None:
            return known
        name = f"{callee.name}_asyncio{len(self.clones) + 1}"
        self.clones[key] = name
        made = copy.deepcopy(callee)
        made.name = name
        for param in fixed_parameters(made.args):
            if param.arg in chosen:
                param.annotation = loaded("int", param)
        self.tree.body.insert(self.tree.body.index(callee) + 1, made)
        self.errors.renames[name] = callee.name
        self.rewrite(made, dict(chosen), True)
        self.scan(made)
        return name

    def wrap(
        self, body: list[ast.stmt], creations: dict[Creation | None, str], cells: dict[str, Cell]
    ) -> list[ast.stmt]:
        made: list[ast.stmt] = []
        for i, stmt in enumerate(body):
            name = creations.get(stmt) if isinstance(stmt, ast.Assign | ast.AnnAssign) else None
            if name is None or not isinstance(stmt, ast.Assign | ast.AnnAssign):
                self.descend(stmt, creations, cells)
                made.append(stmt)
                continue
            assert stmt.value is not None
            value = called(cells[name].new, [stmt.value], stmt)
            made.append(placed(ast.Assign([target_of(stmt)], value), stmt))
            rest = self.wrap(body[i + 1 :], creations, cells)
            made.append(guard(stmt, rest, {name: cells[name]}))
            break
        return made

    def descend(self, stmt: ast.stmt, creations: dict[Creation | None, str], cells: dict[str, Cell]) -> None:
        if isinstance(stmt, DEFINITIONS):
            return
        for field in ("body", "orelse", "finalbody"):
            block = getattr(stmt, field, None)
            if is_block(block):
                setattr(stmt, field, self.wrap(block, creations, cells))
        for nested in [*getattr(stmt, "handlers", []), *getattr(stmt, "cases", [])]:
            nested.body = self.wrap(nested.body, creations, cells)


def share_locals(tree: ast.Module, errors: Diagnostics) -> None:
    if any(isinstance(n, ast.Attribute) and n.attr in SPAWNING for n in ast.walk(tree)):
        Sharing(tree, errors).run()

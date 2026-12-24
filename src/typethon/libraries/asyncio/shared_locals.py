import ast
from dataclasses import dataclass
from itertools import takewhile
from typing import TypeGuard

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.asyncio.prelude import PREFIX
from typethon.middle.library import Libraries
from typethon.middle.natives import built
from typethon.middle.program import KEY_LOCAL
from typethon.middle.types import immutable
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.arguments import fixed_parameters
from typethon.syntax.astutil import anchor_of, placed, tree_text
from typethon.syntax.calls import called_name, calls_within
from typethon.syntax.contracts import INOUT, OWN, contract_of, mode_of
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import named
from typethon.syntax.flow import has_yield
from typethon.syntax.import_forms import local_name
from typethon.syntax.names import is_store, loaded_names, plain_names
from typethon.syntax.new_nodes import assigning, called, loaded, minus_one
from typethon.syntax.scopes import bound_in, global_names, parameter_names
from typethon.syntax.statements import after_imports, is_block, is_docstring
from typethon.syntax.substitution import renamed
from typethon.syntax.walk import Transformer, children, copied, nodes_in, own_nodes, parents_in, walk
from typethon.validate.class_shape import initializer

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
PRINTING = ("print", "str", "repr", "len")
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
    if slot < 0:
        return
    {cell.count}[slot] -= 1
    if {cell.count}[slot] == 0:
{clear}        {cell.free}.append(slot)
"""


def root_name(annotation: ast.expr) -> str | None:
    return last_name(annotation.value if isinstance(annotation, ast.Subscript) else annotation)


def strip_mode(annotation: ast.expr | None) -> ast.expr | None:
    mode, held = (None, annotation) if annotation is None else contract_of(annotation)
    return held if mode == INOUT else annotation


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
    for child in children(node):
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
    return {n.id for n in walk(func) if is_store(n)}


def callable_only(func: Function, holder: ast.AsyncFunctionDef) -> bool:
    parts = list(walk(func))
    named = [n for n in parts if isinstance(n, ast.Name) and n.id == holder.name and isinstance(n.ctx, ast.Load)]
    calls = [n for n in parts if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == holder.name]
    return len(named) == len(calls) and not holder.args.posonlyargs and not holder.decorator_list


def spawned_calls(call: ast.Call) -> list[ast.Call]:
    f = call.func
    if not isinstance(f, ast.Attribute) or f.attr not in SPAWNING:
        return []
    return [a for a in call.args if isinstance(a, ast.Call) and isinstance(a.func, ast.Name | ast.Attribute)]


def matched_arguments(callee: Function, call: ast.Call) -> list[tuple[ast.arg, ast.expr]]:
    positional = [*callee.args.posonlyargs, *callee.args.args]
    placed_args = takewhile(lambda a: not isinstance(a, ast.Starred), call.args)
    found = list(zip(positional, placed_args, strict=False))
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


def used_in(holder: Function, targets: dict[str, list[ast.Name]]) -> set[str]:
    inside = {id(n) for n in walk(holder)}
    return {name for name, found in targets.items() if any(id(u) in inside for u in found)}


def through_calls(holders: dict[str, ast.AsyncFunctionDef], direct: dict[str, set[str]]) -> dict[str, set[str]]:
    called = {name: {called_name(c) for c in calls_within(h)} for name, h in holders.items()}
    callees = {name: [c for c in holders if c in names] for name, names in called.items()}
    found = dict(direct)
    for _ in holders:
        found = {name: names.union(*(found[c] for c in callees[name])) for name, names in found.items()}
    return found


def guard(at: ast.AST, body: list[ast.stmt], cells: dict[str, Cell]) -> ast.Try:
    release: list[ast.stmt] = [
        placed(ast.Expr(called(c.release, [loaded(name, at)], at)), at) for name, c in cells.items()
    ]
    return placed(ast.Try(body or [placed(ast.Pass(), at)], [], [], release), at)


def guarded(func: Function, opened: list[ast.stmt], cells: dict[str, Cell]) -> list[ast.stmt]:
    described = 1 if is_docstring(func.body[0]) else 0
    return [*func.body[:described], guard(func, [*opened, *func.body[described:]], cells)]


def entry_guard(stmt: ast.stmt) -> bool:
    test = stmt.test if isinstance(stmt, ast.If) else None
    return isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "__name__"


def imports_own(body: list[ast.stmt]) -> bool:
    return any(
        isinstance(s, ast.ImportFrom) and s.module == "typethon" and any(a.name == "own" for a in s.names) for s in body
    )


def block_of(stmt: ast.AST, parents: Parents) -> list[ast.stmt]:
    fields = vars(parents[stmt]).values()
    return next(block for block in fields if is_block(block) and any(s is stmt for s in block))


def home_of(func: Function, creation: ast.stmt, used: list[ast.Name], parents: Parents) -> ast.stmt:
    at = creation
    while parents[at] is not func:
        block = block_of(at, parents)
        inside = {id(n) for s in block[block.index(at) :] for n in walk(s)}
        if all(id(u) in inside for u in used):
            return at
        above = parents[at]
        while not isinstance(above, ast.stmt):
            above = parents[above]
        at = above
    return at


def waits(node: ast.AST, parents: Parents) -> bool:
    while not isinstance(node, ast.stmt):
        node = parents[node]
        if isinstance(node, ast.Await | ast.AsyncWith | ast.AsyncFor):
            return True
    return False


def scope_of(func: Function, node: ast.AST, parents: Parents) -> ast.AST:
    while node is not func and not isinstance(node, (*FUNCTIONS, ast.Lambda)):
        node = parents[node]
    return node


def is_call_of(node: ast.AST | None, func: ast.AST) -> TypeGuard[ast.Call]:
    return isinstance(node, ast.Call) and node.func is func


def kept_closure(func: Function, closure: ast.AST, parents: Parents) -> bool:
    if isinstance(closure, ast.Lambda):
        above = parents[closure]
        keyed = isinstance(above, ast.keyword) and above.arg == "key"
        return not (keyed or called_name(above) in ("map", "filter"))
    if not isinstance(closure, ast.FunctionDef):
        return False
    read = [n for n in walk(func) if named(n, (closure.name,))]
    return any(not is_call_of(parents[n], n) or scope_of(func, n, parents) is not func for n in read)


def outlived(func: Function, used: list[ast.Name], parents: Parents) -> bool:
    around = {n for u in used for n in ancestors(u, parents)} - {func}
    return any(kept_closure(func, n, parents) for n in around)


def mentions(tree: ast.AST, gone: list[Function], modules: set[str]) -> set[str]:
    skipped = {id(n) for n in nodes_in(gone)}
    left = [n for n in walk(tree) if id(n) not in skipped]
    members = {n.attr for n in left if isinstance(n, ast.Attribute) and not named(n.value, modules)}
    return members | set(plain_names(left))


def class_names(cls: ast.ClassDef) -> set[str]:
    return {n.id for s in cls.body for n in own_nodes(s) if is_store(n)} | {s.name for s in cls.body if defines(s)}


def liftable(cls: ast.ClassDef, method: Function) -> bool:
    names = loaded_names(method)
    hidden = [n for n in walk(method) if isinstance(n, ast.Attribute) and n.attr.startswith("__")]
    signature = loaded_names(method.args) | (loaded_names(method.returns) if method.returns is not None else set())
    plain = not method.decorator_list and bool(method.args.args) and not method.args.posonlyargs
    bound = method.name.startswith("__") or bool(names & {"super", "__class__"})
    return plain and not bound and not hidden and not signature & class_names(cls)


def initial_shapes(cls: ast.ClassDef) -> dict[str, ast.expr]:
    fields = [s for s in cls.body if isinstance(s, ast.AnnAssign)]
    found = {s.target.id: s.annotation for s in fields if isinstance(s.target, ast.Name)}
    init = initializer(cls)
    params = {} if init is None else {p.arg: p.annotation for p in fixed_parameters(init.args)}
    for s in [] if init is None else own_nodes(init):
        if not isinstance(s, ast.Assign | ast.AnnAssign) or not isinstance(target_of(s), ast.Attribute):
            continue
        value = s.value.func if isinstance(s.value, ast.Call) else None
        if isinstance(s.value, ast.Name):
            value = params.get(s.value.id)
        shape = s.annotation if isinstance(s, ast.AnnAssign) else value
        target = target_of(s)
        if shape is not None and isinstance(target, ast.Attribute):
            found[target.attr] = shape
    return found


@dataclass
class Scene:
    func: Function
    parents: Parents
    shapes: dict[str, str]
    cells: dict[str, Cell]


@dataclass
class Plan:
    cells: dict[str, Cell]
    creations: dict[Creation, str]
    homes: dict[ast.stmt, list[str]]
    opened: dict[str, list[ast.stmt]]

    def slot(self, name: str) -> str:
        return f"asyncio_slot{self.cells[name].n}"

    def created(self, stmt: ast.stmt, name: str) -> ast.stmt:
        assert isinstance(stmt, ast.Assign | ast.AnnAssign) and stmt.value is not None
        return placed(ast.Assign([target_of(stmt)], called(self.cells[name].new, [stmt.value], stmt)), stmt)

    def moved_in(self, stmt: ast.stmt, name: str) -> list[ast.stmt]:
        slot = self.slot(name)
        release = placed(ast.Expr(called(self.cells[name].release, [loaded(slot, stmt)], stmt)), stmt)
        return [self.created(stmt, name), release, assigning(slot, loaded(name, stmt), stmt), *self.opened[name]]


class Slots(Transformer):
    def __init__(self, tables: dict[int, str], fields: dict[int, str]) -> None:
        self.tables = tables
        self.fields = fields

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        name = self.fields.get(id(node))
        if name is not None:
            return loaded(name, node)
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        table = self.tables.get(id(node))
        if table is None:
            return node
        index = placed(ast.Name(node.id, ast.Load()), node)
        return placed(ast.Subscript(loaded(table, node), index, node.ctx), node)


class Sharing:
    def __init__(self, tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
        self.tree, self.libraries = tree, libraries
        self.errors = errors
        self.functions = {s.name: s for s in tree.body if isinstance(s, FUNCTIONS) and not s.decorator_list}
        self.classes = {s.name: s for s in tree.body if isinstance(s, ast.ClassDef)}
        self.originals: dict[str, tuple[ast.stmt, Function]] = {n: (f, f) for n, f in self.functions.items()}
        self.replaced = {
            n.attr
            for f in walk(tree)
            if isinstance(f, FUNCTIONS) and f.name != "__init__"
            for n in own_nodes(f)
            if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load)
        }
        self.modules = {local_name(a) for s in tree.body if isinstance(s, ast.Import) for a in s.names}
        self.cells: list[Cell] = []
        self.clones: dict[tuple[str, tuple[tuple[str, int], ...]], str] = {}
        self.needs: dict[str, set[str]] = {}

    def run(self) -> None:
        self.take_methods()
        self.learn_needs()
        for func in [n for n in walk(self.tree) if isinstance(n, FUNCTIONS)]:
            self.scan(func)
        if self.cells:
            self.retire()
            self.declare()

    def take_methods(self) -> None:
        based = {root_name(b) for n in walk(self.tree) if isinstance(n, ast.ClassDef) for b in n.bases}
        for cls in self.classes.values():
            if cls.name in based or cls.bases or cls.keywords or getattr(cls, "type_params", []) or not self.plain(cls):
                continue
            for method in [m for m in cls.body if isinstance(m, FUNCTIONS) and liftable(cls, m)]:
                made = renamed("Self", cls.name).visit(copied(method))
                made.name = f"{cls.name}.{method.name}"
                receiver = made.args.args[0]
                receiver.annotation = receiver.annotation or loaded(cls.name, method)
                self.functions[made.name] = made
                self.originals[made.name] = cls, method

    def learn_needs(self) -> None:
        scenes = [(func, self.shapes_in(func, parents_in(func))) for func in self.functions.values()]
        grown = True
        while grown:
            grown = False
            for func, shapes in scenes:
                known = self.needs.get(func.name, set())
                found = self.needed(func, shapes) - known
                if found:
                    self.needs[func.name] = known | found
                    grown = True

    def needed(self, func: Function, shapes: dict[str, str]) -> set[str]:
        params = {p.arg for p in fixed_parameters(func.args) if self.passes_cell(func, p)}
        calls = calls_within(func) if params else []
        holders = {name: h for name, h in nested_async(func).items() if callable_only(func, h)}
        found: set[str] = set()
        for call in calls:
            found |= self.given_cells(func, self.view(call, shapes), False)
            for target in spawned_calls(call):
                holder = holders.get(called_name(target) or "")
                found |= self.given_cells(func, self.view(target, shapes), True) if holder is None else reads(holder)
        return found & params

    def given_cells(self, func: Function, call: ast.Call, spawned: bool) -> set[str]:
        callee = self.callee(func, call)
        if callee is None:
            return set()
        needs = self.needs.get(callee.name, set())
        given = [(p, a.id) for p, a in matched_arguments(callee, call) if isinstance(a, ast.Name)]
        return {name for p, name in given if p.arg in needs or (spawned and self.passes_cell(callee, p))}

    def shapes_in(self, func: Function, parents: Parents) -> dict[str, str]:
        found: dict[str, str] = {}
        for param in fixed_parameters(func.args):
            shape = self.shared_annotation(param.annotation)
            if shape is not None:
                found[param.arg] = root_name(shape) or ""
        receivers = [c.func.value for c in calls_within(func) if isinstance(c.func, ast.Attribute)]
        for name in set(plain_names(receivers)) - set(found):
            creation = self.creation(func, name, parents)
            shape = None if creation is None else self.declared(creation)
            if shape is not None:
                found[name] = root_name(shape) or ""
        return found

    def view(self, call: ast.Call, shapes: dict[str, str]) -> ast.Call:
        f = call.func
        if not isinstance(f, ast.Attribute) or not isinstance(f.value, ast.Name) or f.value.id not in shapes:
            return call
        name = f"{shapes[f.value.id]}.{f.attr}"
        if name not in self.functions:
            return call
        return placed(ast.Call(loaded(name, f), [f.value, *call.args], call.keywords), call)

    def retire(self) -> None:
        cloned = {name for name, _ in self.clones}
        gone = {name for name in self.needs if name in cloned}
        kept = gone
        while kept:
            read = mentions(self.tree, [self.originals[name][1] for name in gone], self.modules)
            kept = {name for name in gone if name.rpartition(".")[2] in read}
            gone = gone - kept
        for name in gone:
            home, node = self.originals[name]
            body = home.body if isinstance(home, ast.ClassDef) else self.tree.body
            body[:] = [s for s in body if s is not node]

    def declare(self) -> None:
        body = self.tree.body
        at = after_imports(body)
        anchor = anchor_of(body[at:] or body)
        if not imports_own(body):
            body[at:at] = built("from typethon import own\n", anchor)
        end = len(body) - 1 if body and entry_guard(body[-1]) else len(body)
        body[end:end] = built("\n\n".join(cell_source(c) for c in self.cells), anchor)

    def scan(self, func: Function) -> None:
        cells = self.discover(func)
        if cells:
            self.rewrite(func, cells, False)

    def discover(self, func: Function) -> dict[str, Cell]:
        parents = parents_in(func)
        scene = Scene(func, parents, self.shapes_in(func, parents), {})
        for call in calls_within(func):
            self.share_arguments(scene, self.view(call, scene.shapes), False)
            for target in spawned_calls(call):
                self.share_arguments(scene, self.view(target, scene.shapes), True)
                self.share_captures(scene, target)
        for holder in nested_async(func).values():
            if not callable_only(func, holder):
                for name in reads(holder):
                    scene.cells.pop(name, None)
        return scene.cells

    def callee(self, func: Function, call: ast.Call) -> Function | None:
        found = self.functions.get(called_name(call) or "")
        if found is None or (isinstance(found, ast.FunctionDef) and found.name not in self.needs):
            return None
        local = {n.name for n in own_nodes(func) if defines(n)} | parameter_names(func.args)
        return None if found.name in local or has_yield(list(walk(found))) else found

    def share_arguments(self, scene: Scene, target: ast.Call, spawned: bool) -> None:
        callee = self.callee(scene.func, target)
        given = [] if callee is None else matched_arguments(callee, target)
        needs = set() if callee is None else self.needs.get(callee.name, set())
        receiver = given[0][1] if given and callee is not None and "." in callee.name else None
        for param, arg in given:
            shape = self.shared_annotation(param.annotation)
            if not isinstance(arg, ast.Name) or arg.id in scene.cells or shape is None:
                continue
            creation = self.creation(scene.func, arg.id, scene.parents)
            if creation is None:
                continue
            needed = param.arg in needs or (spawned and arg is receiver)
            later = spawned and arg is not receiver and self.used_later(scene.func, arg, creation, scene.parents)
            if later or (needed and self.stays(scene, arg.id, shape)):
                scene.cells[arg.id] = self.new_cell(arg.id, creation, shape)

    def stays(self, scene: Scene, name: str, shape: ast.expr) -> bool:
        used = uses(scene.func, name)
        return root_name(shape) not in self.classes or all(is_store(u) or self.lends(scene, u) for u in used)

    def lends(self, scene: Scene, use: ast.Name) -> bool:
        parent = scene.parents[use]
        if isinstance(parent, ast.Attribute | ast.Subscript):
            return parent.value is use
        call = scene.parents[parent] if isinstance(parent, ast.keyword) else parent
        if not isinstance(call, ast.Call) or call.func is use:
            return False
        callee = self.functions.get(called_name(call) or "")
        if callee is None:
            return called_name(call) in PRINTING
        taken = [p.annotation for p, a in matched_arguments(callee, call) if a is use]
        return bool(taken) and all(a is not None and mode_of(a) != OWN for a in taken)

    def share_captures(self, scene: Scene, target: ast.Call) -> None:
        holder = nested_async(scene.func).get(called_name(target) or "")
        for name in sorted(reads(holder)) if holder is not None else []:
            creation = self.creation(scene.func, name, scene.parents)
            shape = None if creation is None else self.declared(creation)
            if name not in scene.cells and creation is not None and shape is not None and self.mutable(shape):
                scene.cells[name] = self.new_cell(name, creation, shape)

    def new_cell(self, name: str, creation: Creation, shape: ast.expr) -> Cell:
        given = creation.annotation if isinstance(creation, ast.AnnAssign) else shape
        cell = Cell(len(self.cells) + 1, copied(given))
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

    def is_handle(self, name: str) -> bool:
        return immutable(self.libraries.object_type(name))

    def plain(self, cls: ast.ClassDef) -> bool:
        frozen = any(
            isinstance(d, ast.Call)
            and any(
                k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is True for k in d.keywords
            )
            for d in cls.decorator_list
        )
        handle = cls.name.startswith(PREFIX) or self.is_handle(cls.name)
        return not (handle or frozen or {root_name(b) for b in cls.bases} & VALUE_BASES)

    def shared_annotation(self, annotation: ast.expr | None) -> ast.expr | None:
        shape = strip_mode(annotation)
        if shape is None or mode_of(shape) == OWN or not self.mutable(shape):
            return None
        return shape

    def creation(self, func: Function, name: str, parents: Parents) -> Creation | None:
        rebound = global_names(walk(func), ast.Global) | global_names(walk(func), ast.Nonlocal)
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
        plan = Plan(cells, {}, {}, {name: [] for name in cells})
        for name, cell in cells.items():
            if outlived(func, targets[name], parents):
                plan.opened[name].append(placed(ast.Expr(called(cell.hold, [loaded(name, func)], func)), func))
        fields = self.read_ahead(func, plan, targets, parents)
        self.receive(func, cells, targets, parents)
        if not owned:
            self.place(func, plan, targets, parents)
        skip = {id(target_of(creation)) for creation in plan.creations}
        for call in calls_within(func):
            self.redirect(func, call, cells, targets, skip)
        self.hand_over(func, cells, targets)
        tables = {id(u): cells[n].table for n in cells for u in targets[n] if id(u) not in skip}
        Slots(tables, fields).visit(func)
        opened = [s for name in cells for s in plan.opened[name]]
        func.body = guarded(func, opened, cells) if owned else self.wrap(func.body, plan)

    def place(self, func: Function, plan: Plan, targets: dict[str, list[ast.Name]], parents: Parents) -> None:
        for name in plan.cells:
            creation = self.creation(func, name, parents)
            assert creation is not None
            plan.creations[creation] = name
            used = [u for u in targets[name] if u is not target_of(creation)]
            home = home_of(func, creation, used, parents)
            plan.homes.setdefault(home, []).insert(0 if home is creation else len(plan.cells), name)

    def receive(
        self, func: Function, cells: dict[str, Cell], targets: dict[str, list[ast.Name]], parents: Parents
    ) -> None:
        for name, cell in cells.items():
            shapes = {name: root_name(cell.annotation) or ""}
            for f in [parents[use] for use in targets[name]]:
                call = parents.get(f)
                if not is_call_of(call, f):
                    continue
                made = self.view(call, shapes)
                callee = None if made is call else self.callee(func, made)
                if callee is not None and self.passes_cell(callee, callee.args.args[0]):
                    call.func, call.args = made.func, made.args

    def handles(self, cell: Cell) -> set[str]:
        cls = self.classes.get(root_name(cell.annotation) or "")
        shapes = {} if cls is None else initial_shapes(cls)
        return {name for name, shape in shapes.items() if self.is_handle(root_name(shape) or "")} - self.replaced

    def read_ahead(
        self, func: Function, plan: Plan, targets: dict[str, list[ast.Name]], parents: Parents
    ) -> dict[int, str]:
        found: dict[int, str] = {}
        made: set[tuple[ast.AST, str]] = set()
        for name, cell in plan.cells.items():
            handles = self.handles(cell)
            for part in [parents[use] for use in targets[name]]:
                if not isinstance(part, ast.Attribute) or part.attr not in handles or not waits(part, parents):
                    continue
                scope, local = scope_of(func, part, parents), f"{KEY_LOCAL}{name}_{part.attr}"
                found[id(part)] = local
                if (scope, local) in made:
                    continue
                made.add((scope, local))
                held = placed(ast.Subscript(loaded(cell.table, part), loaded(name, part), ast.Load()), part)
                opening = assigning(local, placed(ast.Attribute(held, part.attr, ast.Load()), part), part)
                nested = isinstance(scope, ast.AsyncFunctionDef) and scope is not func
                (scope.body if nested else plan.opened[name]).insert(0, opening)
        return found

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
        holders = nested_async(func)
        reading = through_calls(holders, {name: used_in(h, targets) for name, h in holders.items()})
        for holder in holders.values():
            read = sorted(reading[holder.name])
            if not read:
                continue
            for call in calls_within(func):
                if called_name(call) == holder.name:
                    call.args[0:0] = [called(cells[n].hold, [loaded(n, call)], call) for n in read]
            holder.args.args[0:0] = [placed(ast.arg(n, loaded("int", holder)), holder) for n in read]
            holder.body = guarded(holder, [], {n: cells[n] for n in read})

    def clone(self, callee: Function, chosen: dict[str, Cell]) -> str:
        key = (callee.name, tuple(sorted((p, c.n) for p, c in chosen.items())))
        known = self.clones.get(key)
        if known is not None:
            return known
        name = f"{callee.name.replace('.', '_')}_asyncio{len(self.clones) + 1}"
        self.clones[key] = name
        made = copied(callee)
        made.name = name
        for param in fixed_parameters(made.args):
            if param.arg in chosen:
                param.annotation = loaded("int", param)
        self.tree.body.insert(self.tree.body.index(self.originals[callee.name][0]) + 1, made)
        self.errors.renames[name] = callee.name
        self.rewrite(made, dict(chosen), True)
        self.scan(made)
        return name

    def wrap(self, body: list[ast.stmt], plan: Plan) -> list[ast.stmt]:
        made: list[ast.stmt] = []
        for i, stmt in enumerate(body):
            name = plan.creations.get(stmt) if isinstance(stmt, ast.Assign | ast.AnnAssign) else None
            waiting = plan.homes.get(stmt)
            if waiting:
                first = waiting.pop()
                if first == name:
                    rest = [*plan.opened[first], *self.wrap(body[i + 1 :], plan)]
                    return [*made, plan.created(stmt, first), guard(stmt, rest, {first: plan.cells[first]})]
                nowhere = minus_one(stmt)
                rest = self.wrap(body[i:], plan)
                closing = guard(stmt, rest, {plan.slot(first): plan.cells[first]})
                return [*made, assigning(plan.slot(first), nowhere, stmt), closing]
            if name is None:
                self.descend(stmt, plan)
                made.append(stmt)
            else:
                made += plan.moved_in(stmt, name)
        return made

    def descend(self, stmt: ast.stmt, plan: Plan) -> None:
        if isinstance(stmt, DEFINITIONS):
            return
        for field in ("body", "orelse", "finalbody"):
            block = getattr(stmt, field, None)
            if is_block(block):
                setattr(stmt, field, self.wrap(block, plan))
        for nested in [*getattr(stmt, "handlers", []), *getattr(stmt, "cases", [])]:
            nested.body = self.wrap(nested.body, plan)


def share_locals(tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
    if any(isinstance(n, ast.Attribute) and n.attr in SPAWNING for n in walk(tree)):
        Sharing(tree, errors, libraries).run()

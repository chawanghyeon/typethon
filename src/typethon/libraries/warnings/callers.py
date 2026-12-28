import ast
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from typethon.syntax.astutil import parsed_at, placed
from typethon.syntax.expressions import access_path, dotted_name
from typethon.syntax.import_forms import reads_module
from typethon.syntax.imports import imports_in
from typethon.syntax.scopes import holder, names_module, scope_table, scopes_in
from typethon.syntax.walk import own_nodes, walk

CALLER = "warnings_caller"
PLACE = "tuple[str, int, str, str]"
BUILTIN_TYPES = (str, bytes, int, float, list, dict, set, tuple)
KEPT_DECORATORS = {"staticmethod", "classmethod"}
UNCLEAR = (
    "`stacklevel=2` names the line that called this function, which typethon knows only for a plain function, or a "
    "method with a name of its own, that the program calls by its name"
)
UNCLEAR_ADVICE = "leave `stacklevel` out here, or warn in a plain function that is called by its name"


@dataclass
class Callers:
    functions: set[str] = field(default_factory=set)
    methods: set[str] = field(default_factory=set)
    told: set[ast.AST] = field(default_factory=set)
    unclear: list[ast.AST] = field(default_factory=list)
    others: set[ast.AST] = field(default_factory=set)

    def tells(self, call: ast.Call) -> bool:
        if call.func in self.others:
            return False
        if isinstance(call.func, ast.Name):
            return call.func.id in self.functions
        return isinstance(call.func, ast.Attribute) and call.func.attr in self.methods


@dataclass(frozen=True)
class Uses:
    methods: list[str]
    bases: set[str | None]
    values: set[str]
    attributes: set[str]

    def names_line(self, func: ast.FunctionDef, owner: ast.ClassDef | None) -> bool:
        if any(dotted_name(d) not in KEPT_DECORATORS for d in func.decorator_list):
            return False
        if any(isinstance(n, ast.Yield | ast.YieldFrom) for n in own_nodes(func)):
            return False
        if owner is None:
            return func.name not in self.values
        if func.name == "__init__":
            return owner.name not in self.bases
        shared = any(hasattr(t, func.name) for t in BUILTIN_TYPES) or self.methods.count(func.name) > 1
        return not shared and func.name not in self.attributes


def definitions(tree: ast.Module) -> Iterator[tuple[ast.FunctionDef, ast.ClassDef | None]]:
    for stmt in tree.body:
        if isinstance(stmt, ast.FunctionDef):
            yield stmt, None
        elif isinstance(stmt, ast.ClassDef):
            yield from ((s, stmt) for s in stmt.body if isinstance(s, ast.FunctionDef))


def of_module(node: ast.AST, modules: set[str]) -> bool:
    root = access_path(node)[0] if isinstance(node, ast.Attribute) else None
    if not isinstance(root, ast.Name):
        return False
    return names_module(root) or (root.id in modules and reads_module(root, root.id))


def named_elsewhere(tree: ast.Module) -> set[ast.AST]:
    top = scope_table(tree)
    modules = {i.local for i in imports_in(tree) if i.whole}
    reads = ((name, holder(scope, name.id)) for scope in scopes_in(top) for name in scope.reads)
    local: set[ast.AST] = {name for name, held in reads if held is not None and held is not top}
    return local | {n for n in walk(tree) if of_module(n, modules)}


def uses_in(tree: ast.Module, others: set[ast.AST]) -> Uses:
    nodes = [n for n in walk(tree) if n not in others]
    called = {id(n.func) for n in nodes if isinstance(n, ast.Call)}
    return Uses(
        [f.name for f, owner in definitions(tree) if owner is not None],
        {dotted_name(b) for n in nodes if isinstance(n, ast.ClassDef) for b in n.bases},
        {n.id for n in nodes if isinstance(n, ast.Name) and id(n) not in called},
        {n.attr for n in nodes if isinstance(n, ast.Attribute) and id(n) not in called},
    )


def find_callers(tree: ast.Module, asks: Callable[[ast.AST], bool]) -> Callers:
    found = Callers(others=named_elsewhere(tree))
    uses = uses_in(tree, found.others)
    for func, owner in definitions(tree):
        if not any(asks(n) for n in own_nodes(func)):
            continue
        if not uses.names_line(func, owner):
            found.unclear.append(func)
        elif owner is None or func.name == "__init__":
            found.functions.add(func.name if owner is None else owner.name)
        else:
            found.methods.add(func.name)
        found.told.add(func)
    return found


def take_caller(func: ast.FunctionDef) -> None:
    func.args.kwonlyargs.append(placed(ast.arg(CALLER, parsed_at(PLACE, func)), func))
    func.args.kw_defaults.append(None)

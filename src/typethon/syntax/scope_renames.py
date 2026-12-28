import ast
import builtins
import re
from collections.abc import Iterator
from dataclasses import dataclass

from typethon.diagnostics.private_names import written_tree
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.calls import calls_within
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import named
from typethon.syntax.imports import imported_by, imports_in
from typethon.syntax.rebinding import FUNCTIONS, Position, end, mentions, outside_texts, renames, start, unused_name
from typethon.syntax.scopes import Block, Scope, holder, own_parameters, scope_table, within
from typethon.syntax.walk import walk

Named = ast.Name | ast.arg
DEFINED = re.compile(r"(?:async\s+)?def\s+")
HANDED_FIRST = ("partial", "register")
METHOD_MARKS = ("staticmethod", "classmethod", "override", "abstractmethod")


@dataclass(frozen=True)
class Renaming:
    new: str
    called: str
    parts: list[tuple[ast.AST, str]]
    parameter: bool
    certain: bool


def every_scope(scope: Scope) -> Iterator[Scope]:
    yield scope
    for child in scope.children:
        yield from every_scope(child)


def sites_of(scope: Scope, name: str) -> list[Named]:
    return [n for n in scope.sites.get(name, []) if isinstance(n, Named)]


def outer_values(node: Block) -> list[ast.expr]:
    if not isinstance(node, FUNCTIONS):
        return []
    decorators = [] if isinstance(node, ast.Lambda) else node.decorator_list
    return [*node.args.defaults, *(d for d in node.args.kw_defaults if d is not None), *decorators]


def uses_of(root: Scope, home: Scope, name: str) -> list[Named] | None:
    scopes, sites = list(every_scope(root)), sites_of(home, name)
    outer = [value for s in scopes if s is not root for value in outer_values(s.node)]
    unclear = any(name in s.outer for s in scopes) or any(mentions(value, name) for value in outer)
    if unclear or len(sites) < len(home.sites[name]):
        return None
    types = {n for a in walk(root.node) if isinstance(a, ast.AnnAssign) for n in walk(a.annotation)}
    reads = [n for s in scopes for n in s.reads if n.id == name and holder(s, name) is home]
    return [*sites, *(n for n in reads if n not in types)]


def name_of_use(node: Named | ast.keyword, name: str) -> ast.Name:
    line, col = node.lineno, node.col_offset
    after = col + len(name.encode())
    return ast.Name(name, ast.Load(), lineno=line, col_offset=col, end_lineno=line, end_col_offset=after)


def written_uses(root: ast.AST, uses: list[Named], name: str) -> list[ast.AST] | None:
    chosen = set[ast.AST](uses)
    texts = [n for n in outside_texts(root) if isinstance(n, ast.JoinedStr)]
    touched = [t for t in texts if not chosen.isdisjoint(mentions(t, name))]
    if any(not chosen.issuperset(mentions(t, name)) for t in touched):
        return None
    held = {n for t in touched for n in mentions(t, name)}
    return [*(name_of_use(n, name) for n in uses if n not in held), *touched]


def called_as(tree: ast.Module, function: Block) -> str:
    if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
        return ""
    owners = [c.name for c in walk(tree) if isinstance(c, ast.ClassDef) and function in c.body]
    return owners[0] if owners and function.name == "__init__" else function.name


def takes(node: ast.AST, called: str, name: str) -> bool:
    if isinstance(node, ast.ClassDef):
        return node.name == called
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) or node.name != called:
        return False
    return any(arg.arg == name for arg in own_parameters(node.args))


def has_other_decorators(function: Block) -> bool:
    if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
        return False
    return any(last_name(d) not in METHOD_MARKS for d in function.decorator_list)


def handed_over(tree: ast.Module, called: str) -> bool:
    given = [last_name(a) for n in calls_within(tree) for a in [*n.args, *(k.value for k in n.keywords)]]
    return bool(called) and called in given


def called_by(call: ast.Call) -> str | None:
    name = last_name(call.func)
    return last_name(call.args[0]) if name in HANDED_FIRST and call.args else name


def makers(tree: ast.Module, function: Block, called: str) -> set[str]:
    if not isinstance(function, ast.FunctionDef) or function.name != "__init__":
        return set()
    heirs = {called}
    for node in walk(tree):
        bases = [b.value if isinstance(b, ast.Subscript) else b for b in getattr(node, "bases", ())]
        if isinstance(node, ast.ClassDef) and any(last_name(b) in heirs for b in bases):
            heirs.add(node.name)
    return {*heirs, "__init__", "cls"}


def is_value(tree: ast.Module, function: Block, called: str) -> bool:
    direct = {n.func for n in calls_within(tree)}
    reads = (n for n in walk(tree) if isinstance(n, ast.Name | ast.Attribute) and last_name(n) == called)
    return not called or has_other_decorators(function) or any(n not in direct for n in reads)


def variables_called(tree: ast.Module, calls: list[ast.Call]) -> list[ast.Call]:
    declared = {n.name for n in walk(tree) if defines(n)} | {i.local for i in imports_in(tree)} | {*dir(builtins)}
    return [n for n in calls if isinstance(n.func, ast.Name) and n.func.id not in declared]


def is_quoted(tree: ast.Module, name: str) -> bool:
    return any(isinstance(n, ast.Constant) and n.value == name for n in walk(tree))


def passed_by_name(tree: ast.Module, function: Block, called: str, name: str) -> tuple[list[ast.AST], bool] | None:
    calls = [(n, k) for n in calls_within(tree) for k in n.keywords if k.arg in (name, None)]
    ours = [k for n, k in calls if called_by(n) == called]
    others = [n for n, k in calls if k.arg == name and called_by(n) != called]
    outside, spread = set(outside_texts(tree)), any(k.arg is None for k in ours)
    alone = sum(takes(n, called, name) for n in walk(tree)) == 1
    known = [k for k in ours if alone and k.arg is not None and k in outside]
    made = makers(tree, function, called)
    held = variables_called(tree, others) if is_value(tree, function, called) else []
    lost = any(k.arg is not None and k not in known for k in ours) or (spread and (is_quoted(tree, name) or others))
    if lost or held or any(called_by(n) in made for n in others):
        return None
    certain = not spread and not others and not has_other_decorators(function) and not handed_over(tree, called)
    return [name_of_use(k, name) for k in known], certain


def reached_by_name(source: str, called: str, name: str) -> bool:
    tree = written_tree(source)
    return handed_over(tree, called) or any(isinstance(n, ast.keyword) and n.arg == name for n in walk(tree))


def called_with(source: str, called: str, name: str) -> bool:
    calls = calls_within(written_tree(source))
    return any(called_by(n) == called and any(k.arg == name for k in n.keywords) for n in calls)


def reads_member(source: str, name: str) -> bool:
    tree = written_tree(source)
    imported = [i for n in walk(tree) for i in imported_by(n)]
    whole = {i.local for i in imported}
    parts = (n for n in walk(tree) if isinstance(n, ast.Attribute) and n.attr == name)
    return any(i.name == name and not i.whole for i in imported) or any(named(n.value, whole) for n in parts)


def renamed_everywhere(source: str, place: Position, name: str) -> Renaming | None:
    tree = written_tree(source)
    around = [f for f in walk(tree) if isinstance(f, FUNCTIONS) and start(f) <= place < end(f)]
    if not around:
        return None
    root = scope_table(min(around, key=start))
    home = next((s for s in every_scope(root) if any(start(n) == place for n in sites_of(s, name))), None)
    uses = None if home is None else uses_of(root, home, name)
    written = None if uses is None else written_uses(root.node, uses, name)
    if home is None or uses is None or written is None:
        return None
    parameter = any(isinstance(n, ast.arg) for n in uses)
    called = called_as(tree, home.node) if parameter else ""
    passed = passed_by_name(tree, home.node, called, name) if parameter else ([], True)
    if passed is None:
        return None
    calls, certain = passed
    found = renames(source, [*written, *calls], name, unused_name(tree, home.node, name, ""))
    return None if found is None else Renaming(found[0], called, found[1], parameter, certain)


def name_defined(source: str, node: ast.AST, name: str) -> ast.AST:
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return node
    written = DEFINED.match(ast.get_source_segment(source, node) or "")
    line, col = node.lineno, node.col_offset + (written.end() if written else 0)
    return ast.Name(name, ast.Store(), lineno=line, col_offset=col, end_lineno=line, end_col_offset=col)


def definition_renamed(source: str, name: str) -> Renaming | None:
    tree = written_tree(source)
    root = scope_table(tree)
    if name not in root.sites:
        return None
    root.sites[name] = [name_defined(source, n, name) for n in root.sites[name]]
    uses = uses_of(root, root, name)
    first = min((start(n) for n in sites_of(root, name)), default=(0, 0))
    if uses is None or any(n in uses and start(n) < first for s in within(root) for n in s.reads):
        return None
    written = written_uses(tree, uses, name)
    found = None if written is None else renames(source, written, name, unused_name(tree, root.node, name, ""))
    return None if found is None else Renaming(found[0], name, found[1], False, not is_quoted(tree, name))

import ast

from typethon.diagnostics.private_names import written_tree
from typethon.syntax.astutil import tree_text
from typethon.syntax.call_effects import Effects
from typethon.syntax.expressions import dotted_name, named, same_expression
from typethon.syntax.names import names_within
from typethon.syntax.rebinding import Position, path_to, renames, start
from typethon.syntax.scope_renames import Named, every_scope, uses_of, written_uses
from typethon.syntax.scopes import Scope, global_names, holder, scope_table
from typethon.syntax.walk import parents_in, walk

Written = list[tuple[ast.AST, str]]
MOVES_ITEMS = ("pop", "popitem", "insert", "remove", "clear", "sort", "reverse", "update")
NamedMethod = tuple[ast.Assign, str, ast.Attribute]


def named_method(s: ast.AST, place: Position) -> NamedMethod | None:
    if not isinstance(s, ast.Assign) or len(s.targets) != 1:
        return None
    target, value = s.targets[0], s.value
    if not isinstance(target, ast.Name) or not isinstance(value, ast.Attribute) or start(value) != place:
        return None
    return s, target.id, value


def called_only(tree: ast.Module, uses: list[Named], target: ast.expr) -> bool:
    parents = parents_in(tree)
    reads = [n for n in uses if n is not target]
    calls = [parents.get(n) for n in reads]
    return bool(reads) and all(isinstance(c, ast.Call) and c.func is n for n, c in zip(reads, calls, strict=True))


def path_changes(scope: Scope, path: str, at: Position) -> bool:
    stored = [n for n in walk(scope.node) if isinstance(getattr(n, "ctx", None), ast.Store) and isinstance(n, ast.expr)]
    parts = path.split(".")
    held = {".".join(parts[:k]) for k in range(1, len(parts) + 1)}
    return any(dotted_name(n) in held and start(n) > at for n in stored)


def alone_on_its_lines(source: str, s: ast.stmt) -> bool:
    lines = source.split("\n")
    before = lines[s.lineno - 1].encode()[: s.col_offset]
    after = lines[(s.end_lineno or s.lineno) - 1].encode()[s.end_col_offset or 0 :].strip()
    return not before.strip() and (not after or after.startswith(b"#"))


def reads_the_same(tree: ast.Module, home: Scope, s: ast.stmt, path: ast.expr, uses: list[Named]) -> bool:
    reads = {n for n in uses if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    scopes = [scope for scope in every_scope(home) if not reads.isdisjoint(scope.reads)]
    if any(holder(scope, n.id) is not holder(home, n.id) for scope in scopes for n in names_within(path)):
        return False
    *outer, own = path_to(tree, start(s))
    loop = next((step.stmt for step in outer if isinstance(step.stmt, ast.For | ast.AsyncFor | ast.While)), None)
    later = {n for after in own.block[own.index + 1 :] for n in walk(after)}
    return loop is None or later.issuperset(reads) or not stored_again(home, path, start(loop))


def used_everywhere(tree: ast.Module, target: ast.expr, name: str) -> tuple[Scope, list[Named]] | None:
    root = scope_table(tree)
    home = next((scope for scope in every_scope(root) if target in scope.sites.get(name, [])), None)
    uses = None if home is None or len(home.sites[name]) != 1 else uses_of(root, home, name)
    return None if home is None or uses is None else (home, list(uses))


def is_fixed_path(e: ast.expr) -> bool:
    if isinstance(e, ast.Subscript):
        return isinstance(e.slice, ast.Constant | ast.Name) and is_fixed_path(e.value)
    return isinstance(e, ast.Name) or (isinstance(e, ast.Attribute) and is_fixed_path(e.value))


def stored_again(scope: Scope, path: ast.expr, at: Position) -> bool:
    parts = [n for n in walk(path) if isinstance(n, ast.Name | ast.Attribute | ast.Subscript)]
    changed = (ast.Store, ast.Del)
    stored = [n for n in walk(scope.node) if isinstance(n, ast.expr) and isinstance(getattr(n, "ctx", None), changed)]
    called = [n.func for n in walk(scope.node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    moved = [n.value for n in called if n.attr in MOVES_ITEMS]
    return any(start(n) > at and same_expression(n, part) for n in [*stored, *moved] for part in parts)


def same_part(n: ast.AST, part: ast.AST, shared: set[str]) -> bool:
    if isinstance(n, ast.Subscript) and isinstance(part, ast.Subscript):
        known = isinstance(n.slice, ast.Constant) and isinstance(part.slice, ast.Constant)
        return not known or same_expression(n.slice, part.slice)
    if isinstance(n, ast.Attribute):
        return isinstance(part, ast.Attribute) and n.attr == part.attr
    return isinstance(n, ast.Name) and n.id in shared and named(part, (n.id,))


def changed_by_calls(tree: ast.Module, scope: Scope, path: ast.expr, at: Position) -> bool:
    calls = [n for n in walk(scope.node) if isinstance(n, ast.Call) and start(n) > at]
    reached = list(Effects(tree, scope.node).reached(calls))
    changed = [n for n in reached if isinstance(getattr(n, "ctx", None), ast.Store | ast.Del)]
    called = [n.func for n in reached if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    held = any(isinstance(part, ast.Subscript) for part in walk(path))
    moved = [n.value for n in called if held and n.attr in MOVES_ITEMS]
    shared = global_names(reached)
    return any(same_part(n, part, shared) for n in [*changed, *moved] for part in walk(path))


def part_written(source: str, place: Position) -> tuple[str, Written, ast.stmt] | None:
    tree = written_tree(source)
    given = [n for n in walk(tree) if isinstance(n, ast.Assign) and len(n.targets) == 1]
    s = next((n for n in given if start(n.targets[0]) == place), None)
    target = None if s is None else s.targets[0]
    if s is None or not isinstance(target, ast.Name) or not isinstance(s.value, ast.Subscript | ast.Attribute):
        return None
    found = used_everywhere(tree, target, target.id)
    if found is None or not is_fixed_path(s.value) or stored_again(found[0], s.value, place):
        return None
    if changed_by_calls(tree, found[0], s.value, place):
        return None
    written = written_uses(tree, [n for n in found[1] if n is not target], target.id)
    text = ast.get_source_segment(source, s.value)
    if text is None or "\n" in text or not written or not alone_on_its_lines(source, s):
        return None
    if any(isinstance(n, ast.JoinedStr) for n in written) or not reads_the_same(tree, found[0], s, s.value, found[1]):
        return None
    return text, [(n, text) for n in written], s


def method_calls_written(source: str, place: Position) -> tuple[str, Written, ast.stmt | None] | None:
    tree = written_tree(source)
    found = next((m for n in walk(tree) if (m := named_method(n, place)) is not None), None)
    if found is None:
        return None
    s, name, value = found
    held = used_everywhere(tree, s.targets[0], name)
    if held is None or not called_only(tree, held[1], s.targets[0]):
        return None
    home, uses = held
    if dotted_name(value.value) is not None and not reads_the_same(tree, home, s, value.value, uses):
        return None
    written = written_uses(tree, [n for n in uses if n is not s.targets[0]], name)
    path = dotted_name(value.value)
    called = f"{name if path is None else path}.{value.attr}"
    texts = None if written is None else renames(source, written, name, called)
    changed = path is not None and (path_changes(home, path, place) or changed_by_calls(tree, home, value.value, place))
    if texts is None or changed or (path is not None and not alone_on_its_lines(source, s)):
        return None
    receiver = ast.get_source_segment(source, value.value) or tree_text(value.value)
    kept = [] if path is not None else [(value, receiver)]
    return called, [*texts[1], *kept], None if path is None else s

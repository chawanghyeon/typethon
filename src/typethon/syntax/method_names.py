import ast

from typethon.syntax.astutil import tree_text
from typethon.syntax.expressions import dotted_name
from typethon.syntax.rebinding import Position, renames, start
from typethon.syntax.scope_renames import every_scope, uses_of, written_uses
from typethon.syntax.scopes import Scope, scope_table
from typethon.syntax.walk import parents_in, walk

Written = list[tuple[ast.AST, str]]
NamedMethod = tuple[ast.Assign, str, ast.Attribute]


def named_method(s: ast.AST, place: Position) -> NamedMethod | None:
    if not isinstance(s, ast.Assign) or len(s.targets) != 1:
        return None
    target, value = s.targets[0], s.value
    if not isinstance(target, ast.Name) or not isinstance(value, ast.Attribute) or start(value) != place:
        return None
    return s, target.id, value


def called_only(tree: ast.Module, uses: list[ast.AST], target: ast.expr) -> bool:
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


def method_calls_written(source: str, place: Position) -> tuple[str, Written, ast.stmt | None] | None:
    tree = ast.parse(source)
    found = next((m for n in walk(tree) if (m := named_method(n, place)) is not None), None)
    if found is None:
        return None
    s, name, value = found
    root = scope_table(tree)
    home = next((scope for scope in every_scope(root) if s.targets[0] in scope.sites.get(name, [])), None)
    uses = None if home is None or len(home.sites[name]) != 1 else uses_of(root, home, name)
    if home is None or uses is None or not called_only(tree, list(uses), s.targets[0]):
        return None
    written = written_uses(tree, [n for n in uses if n is not s.targets[0]], name)
    path = dotted_name(value.value)
    called = f"{name if path is None else path}.{value.attr}"
    texts = None if written is None else renames(source, written, name, called)
    if texts is None or (path is not None and (path_changes(home, path, place) or not alone_on_its_lines(source, s))):
        return None
    receiver = ast.get_source_segment(source, value.value) or tree_text(value.value)
    kept = [] if path is not None else [(value, receiver)]
    return called, [*texts[1], *kept], None if path is None else s

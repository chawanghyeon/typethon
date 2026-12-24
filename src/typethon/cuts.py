import ast
from collections.abc import Callable, Set
from dataclasses import dataclass, field, replace

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.program import UNKNOWN
from typethon.syntax.astutil import placed
from typethon.syntax.flow import has_yield
from typethon.syntax.names import names_within, read_names
from typethon.syntax.new_nodes import called
from typethon.syntax.scopes import bound_names
from typethon.syntax.statements import assigned_value, is_block
from typethon.syntax.walk import children, own_nodes

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
Loop = ast.For | ast.AsyncFor
Around = ast.With | ast.AsyncWith


def covered(span: Span, held: Span) -> bool:
    start, end = (held.line, held.col), (held.end_line, held.end_col)
    return held.file == span.file and start <= (span.line, span.col) < end


def whole_span(node: ast.AST) -> Span:
    own = span_of(node)
    first = min([own, *map(span_of, getattr(node, "decorator_list", []))], key=lambda s: (s.line, s.col))
    return replace(own, line=first.line, col=first.col - (first is not own))


def signature_parts(node: ast.stmt) -> list[ast.AST]:
    return [part for part in children(node) if not isinstance(part, ast.stmt)]


def is_special(s: ast.stmt) -> bool:
    return isinstance(s, FunctionNode) and s.name.startswith("__") and s.name.endswith("__")


def can_go(node: ast.ClassDef, s: ast.stmt, imported: Set[str]) -> bool:
    if any(read_names(base) & imported for base in node.bases):
        return False
    if isinstance(s, FunctionNode):
        return not is_special(s)
    return not node.bases and not node.decorator_list and assigned_value(s) is not None


def held_parts(node: ast.stmt, imported: Set[str]) -> list[Span]:
    if isinstance(node, FunctionNode):
        return [whole_span(s) for s in node.body]
    if not isinstance(node, ast.ClassDef) or any(read_names(base) & imported for base in node.bases):
        return []
    specials = [s for s in node.body if is_special(s)]
    going = [whole_span(s) for s in node.body if can_go(node, s, imported)]
    return [*going, *(part for s in specials for part in held_parts(s, imported))]


def needed_parts(node: ast.stmt, imported: Set[str]) -> list[ast.AST]:
    if isinstance(node, FunctionNode):
        return signature_parts(node)
    if not isinstance(node, ast.ClassDef):
        return [node]
    kept = [s for s in node.body if not can_go(node, s, imported)]
    parts = [part for s in kept for part in (signature_parts(s) if is_special(s) else [s])]
    return [*signature_parts(node), *parts]


def unknown(node: ast.AST) -> ast.Call:
    return called(UNKNOWN, [], node)


def failed_stores(s: ast.stmt) -> list[ast.stmt]:
    stored = {n.id: n for n in names_within(s) if isinstance(n.ctx, ast.Store)}
    return [placed(ast.Assign([n], unknown(s)), s) for n in stored.values()] or [placed(ast.Expr(unknown(s)), s)]


def gutted(node: FunctionNode) -> list[ast.stmt]:
    if has_yield(list(own_nodes(node))):
        return [placed(ast.Expr(placed(ast.Yield(unknown(node.body[0])), node.body[0])), node.body[0])]
    return [placed(ast.Return(unknown(node.body[0])), node.body[0])]


@dataclass
class Cutter:
    imported: Set[str]
    spans: list[Span]
    stopped: list[Span]
    gone: set[str]
    members: set[str] = field(default_factory=set)
    hidden: set[str] = field(default_factory=set)
    building: bool = False

    def hurts(self, node: ast.AST) -> bool:
        whole = whole_span(node)
        return any(covered(span, whole) for span in self.spans) or bool(read_names(node) & (self.gone - self.hidden))

    def heads_hurt(self, node: FunctionNode) -> bool:
        bodies, whole = held_parts(node, self.imported), whole_span(node)
        own = [span for span in [*self.spans, *self.stopped] if covered(span, whole)]
        lost = any(not any(covered(span, body) for body in bodies) for span in own)
        return lost or any(map(self.hurts, signature_parts(node)))

    def function(self, node: FunctionNode) -> bool:
        if self.heads_hurt(node):
            return False
        if any(covered(span, whole_span(node)) for span in self.stopped):
            node.body = gutted(node)
            return node.name != "__init__"
        outer = self.hidden, self.building
        self.hidden, self.building = self.hidden | bound_names(node), node.name == "__init__"
        node.body = self.block(node.body)
        self.hidden, self.building = outer
        return True

    def block(self, body: list[ast.stmt]) -> list[ast.stmt]:
        return [made for s in body for made in self.statement(s)]

    def statement(self, s: ast.stmt) -> list[ast.stmt]:
        cut: Callable[[ast.stmt], list[ast.stmt]] | None = getattr(self, f"stmt_{type(s).__name__}", None)
        if cut is not None:
            return cut(s)
        return self.simple(s) if self.hurts(s) else [s]

    def simple(self, s: ast.stmt) -> list[ast.stmt]:
        if isinstance(s, ast.Return):
            s.value = unknown(s)
            return [s]
        if isinstance(s, ast.Global | ast.Nonlocal):
            return [s]
        if isinstance(s, ast.Assign) and self.building and not any(map(self.hurts, s.targets)):
            s.value = unknown(s)
            return [s]
        return failed_stores(s)

    def inner(self, s: ast.stmt) -> list[ast.stmt]:
        for name, value in ast.iter_fields(s):
            if is_block(value):
                setattr(s, name, self.block(value))
        return [s]

    def stmt_FunctionDef(self, s: FunctionNode) -> list[ast.stmt]:
        if self.function(s):
            return [s]
        return [placed(ast.Assign([placed(ast.Name(s.name, ast.Store()), s)], unknown(s)), s)]

    stmt_AsyncFunctionDef = stmt_FunctionDef

    def stmt_If(self, s: ast.If | ast.While) -> list[ast.stmt]:
        if self.hurts(s.test):
            s.test = unknown(s.test)
        return self.inner(s)

    stmt_While = stmt_If

    def stmt_For(self, s: Loop) -> list[ast.stmt]:
        if self.hurts(s.target):
            return failed_stores(s)
        if self.hurts(s.iter):
            s.iter = unknown(s.iter)
        return self.inner(s)

    stmt_AsyncFor = stmt_For

    def stmt_With(self, s: Around) -> list[ast.stmt]:
        self.inner(s)
        if not any(map(self.hurts, s.items)):
            return [s]
        named = [item.optional_vars for item in s.items if item.optional_vars is not None]
        return [*(placed(ast.Assign([target], unknown(s)), s) for target in named), *s.body]

    stmt_AsyncWith = stmt_With

    def stmt_Try(self, s: ast.Try | ast.TryStar) -> list[ast.stmt]:
        s.handlers = [h for h in s.handlers if h.type is None or not self.hurts(h.type)]
        for handler in s.handlers:
            handler.body = self.block(handler.body)
        self.inner(s)
        return [s] if s.handlers or s.finalbody else [*s.body, *s.orelse]

    stmt_TryStar = stmt_Try

    def stmt_Match(self, s: ast.Match) -> list[ast.stmt]:
        return failed_stores(s) if self.hurts(s) else [s]


def member_names(s: ast.stmt) -> set[str]:
    return {s.name} if isinstance(s, FunctionNode) else {n.id for n in names_within(s) if isinstance(n.ctx, ast.Store)}


def lost_members(cutter: Cutter, node: ast.ClassDef) -> list[ast.stmt]:
    going = [s for s in node.body if can_go(node, s, cutter.imported)]
    outer, lost = cutter.gone, []
    while True:
        cutter.gone = outer.union(*map(member_names, lost))
        more = [s for s in going if (cutter.heads_hurt(s) if isinstance(s, FunctionNode) else cutter.hurts(s))]
        if len(more) == len(lost):
            cutter.gone = outer
            return lost
        lost = more


def cut_class(cutter: Cutter, node: ast.ClassDef) -> bool:
    lost = lost_members(cutter, node)
    cutter.members.update(*map(member_names, lost))
    node.body = [s for s in node.body if s not in lost] or [placed(ast.Pass(), node)]
    return all([cutter.function(s) for s in node.body if isinstance(s, FunctionNode)])


def cut_item(cutter: Cutter, node: ast.stmt) -> bool:
    if isinstance(node, ast.ClassDef):
        return cut_class(cutter, node)
    return not isinstance(node, FunctionNode) or cutter.function(node)

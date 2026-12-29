import ast
import collections.abc
from collections.abc import Callable, Set
from dataclasses import dataclass, field, replace

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.function_names import UNKNOWN
from typethon.syntax.annotation_parts import named_base
from typethon.syntax.astutil import keep_whole, placed, whole_function
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.flow import has_yield
from typethon.syntax.names import is_dunder, names_within, read_names
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.scopes import bound_names, own_parameters
from typethon.syntax.statements import assigned_target, assigned_value, is_block
from typethon.syntax.walk import Transformer, children, copied, own_nodes, walk
from typethon.validate.generator_types import iterated_type

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
Annotated = ast.arg | FunctionNode | ast.AnnAssign
Loop = ast.For | ast.AsyncFor
Around = ast.With | ast.AsyncWith
PLAIN_BASES = {"ABC", "Generic", "Protocol", *collections.abc.__all__}
PLAIN = {"staticmethod", "classmethod", "property", "abstractmethod", "override"}


def covered(span: Span, held: Span) -> bool:
    start, end = (held.line, held.col), (held.end_line, held.end_col)
    return held.file == span.file and start <= (span.line, span.col) < end


def whole_span(node: ast.AST) -> Span:
    own = span_of(node)
    first = min([own, *map(span_of, getattr(node, "decorator_list", []))], key=lambda s: (s.line, s.col))
    return replace(own, line=first.line, col=first.col - (first is not own))


def is_special(s: ast.stmt) -> bool:
    return isinstance(s, FunctionNode) and is_dunder(s.name)


def extends_library(node: ast.ClassDef, imported: Set[str]) -> bool:
    return any(named_base(base) not in PLAIN_BASES and read_names(base) & imported for base in node.bases)


def can_go(node: ast.ClassDef, s: ast.stmt, imported: Set[str]) -> bool:
    if extends_library(node, imported):
        return False
    if isinstance(s, FunctionNode):
        return not is_special(s)
    return not node.bases and not node.decorator_list and assigned_value(s) is not None


def sets_property(decorator: ast.expr) -> bool:
    return isinstance(decorator, ast.Attribute) and decorator.attr == "setter"


def type_parts(e: ast.expr) -> list[ast.expr]:
    if isinstance(e, ast.Subscript):
        return type_parts(e.slice) if isinstance(e.slice, ast.Tuple) else [e.slice]
    if isinstance(e, ast.BinOp):
        return [e.left, e.right]
    return e.elts if isinstance(e, ast.Tuple | ast.List) else []


def annotated_parts(node: ast.stmt) -> list[Annotated]:
    if isinstance(node, ast.AnnAssign):
        return [node]
    if not isinstance(node, FunctionNode) or any(
        not named(d, PLAIN) and not sets_property(d) for d in node.decorator_list
    ):
        return []
    return [*(a for a in own_parameters(node.args) if a.annotation), *([node] if node.returns else [])]


def annotation_of(part: Annotated) -> ast.expr:
    written = part.returns if isinstance(part, FunctionNode) else part.annotation
    assert written is not None
    return written


def annotation_spans(node: ast.stmt) -> list[Span]:
    return [whole_span(written) for written in map(annotation_of, annotated_parts(node)) if not is_none(written)]


def signature_parts(node: ast.stmt) -> list[ast.AST]:
    if isinstance(node, FunctionNode) and annotated_parts(node):
        return [*node.decorator_list, *node.args.defaults, *(d for d in node.args.kw_defaults if d is not None)]
    if isinstance(node, ast.AnnAssign):
        return [] if node.value is None else [node.value]
    return [part for part in children(node) if not isinstance(part, ast.stmt)]


def held_parts(node: ast.stmt, imported: Set[str]) -> list[Span]:
    if isinstance(node, FunctionNode):
        return [*map(whole_span, node.body), *annotation_spans(node)]
    if not isinstance(node, ast.ClassDef) or extends_library(node, imported):
        return []
    kept = [s for s in node.body if not can_go(node, s, imported)]
    inner = [part for s in kept if is_special(s) for part in held_parts(s, imported)]
    fields = [part for s in kept if isinstance(s, ast.AnnAssign) for part in annotation_spans(s)]
    return [*(whole_span(s) for s in node.body if s not in kept), *inner, *fields]


def needed_parts(node: ast.stmt, imported: Set[str]) -> list[ast.AST]:
    if isinstance(node, FunctionNode):
        return signature_parts(node)
    if not isinstance(node, ast.ClassDef):
        return [node]
    if extends_library(node, imported):
        return [node]
    kept = [s for s in node.body if not can_go(node, s, imported)]
    return [
        *signature_parts(node),
        *(p for s in kept for p in (signature_parts(s) if is_special(s) or isinstance(s, ast.AnnAssign) else [s])),
    ]


def unknown(node: ast.AST) -> ast.Call:
    return called(UNKNOWN, [], node)


def failed_stores(s: ast.stmt) -> list[ast.stmt]:
    stored = {n.id: n for n in names_within(s) if isinstance(n.ctx, ast.Store)}
    return [placed(ast.Assign([n], unknown(s)), s) for n in stored.values()] or [placed(ast.Expr(unknown(s)), s)]


def gutted(node: FunctionNode) -> list[ast.stmt]:
    iterates = (
        node.returns is not None and iterated_type(node.returns, isinstance(node, ast.AsyncFunctionDef)) is not None
    )
    if iterates or has_yield(list(own_nodes(node))):
        return [placed(ast.Expr(placed(ast.Yield(unknown(node.body[0])), node.body[0])), node.body[0])]
    return [placed(ast.Return(unknown(node.body[0])), node.body[0])]


class Lost(Transformer):
    def __init__(self, types: set[ast.expr]) -> None:
        self.types = types

    def visit(self, node: ast.AST) -> ast.AST:
        return loaded(UNKNOWN, node) if node in self.types else self.generic_visit(node)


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
        bodies, whole = held_parts(whole_function(node), self.imported), whole_span(node)
        own = [span for span in [*self.spans, *self.stopped] if covered(span, whole)]
        lost = any(not any(covered(span, body) for body in bodies) for span in own)
        return lost or any(map(self.hurts, signature_parts(node)))

    def unknown_types(self, e: ast.expr) -> list[ast.expr]:
        if not self.hurts(e) and not any(covered(span, whole_span(e)) for span in self.stopped):
            return []
        apart = [part for part in type_parts(e) if span_of(part) != span_of(e)]
        return [found for part in apart for found in self.unknown_types(part)] or [e]

    def mend(self, node: ast.stmt) -> None:
        for part in annotated_parts(node):
            written = annotation_of(part)
            if is_none(written):
                continue
            lost = Lost(set(self.unknown_types(written))).visit(written)
            setattr(part, "returns" if isinstance(part, FunctionNode) else "annotation", lost)

    def function(self, node: FunctionNode) -> bool:
        if self.heads_hurt(node):
            return False
        self.mend(node)
        if any(covered(span, whole_span(node)) for span in self.stopped):
            keep_whole(node)
            node.body = gutted(node) if node.name != "__init__" else self.fields_alone(node)
            return bool(node.body)
        outer = self.hidden, self.building
        self.hidden, self.building = self.hidden | bound_names(node), node.name == "__init__"
        node.body = self.block(node.body)
        self.hidden, self.building = outer
        return True

    def fields_alone(self, node: FunctionNode) -> list[ast.stmt]:
        if any(called_name(n) == "super" for n in walk(node)):
            return []
        receiver, first = node.args.args[0].arg, dict[str, ast.stmt]()
        for s in own_nodes(node):
            target = assigned_target(s) if isinstance(s, ast.Assign | ast.AnnAssign) else None
            if isinstance(target, ast.Attribute) and named(target.value, (receiver,)):
                first.setdefault(target.attr, self.unknown_field(copied(s)))
        return [*first.values()]

    def unknown_field(self, s: ast.AST) -> ast.stmt:
        assert isinstance(s, ast.Assign | ast.AnnAssign)
        s.value = unknown(s)
        if isinstance(s, ast.AnnAssign) and read_names(s.annotation) & self.imported:
            s.annotation = loaded(UNKNOWN, s.annotation)
        return s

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
        if self.keeps_targets(s):
            assert isinstance(s, ast.Assign | ast.AnnAssign)
            self.mend(s)
            s.value = unknown(s)
            return [s]
        return failed_stores(s)

    def keeps_targets(self, s: ast.stmt) -> bool:
        if isinstance(s, ast.AnnAssign):
            return s.value is not None and not self.hurts(s.target)
        return isinstance(s, ast.Assign) and self.building and not any(map(self.hurts, s.targets))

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
    for s in node.body:
        if isinstance(s, ast.AnnAssign):
            cutter.mend(s)
    return all([cutter.function(s) for s in node.body if isinstance(s, FunctionNode)])


def cut_item(cutter: Cutter, node: ast.stmt) -> bool:
    if isinstance(node, ast.ClassDef):
        return cut_class(cutter, node)
    return not isinstance(node, FunctionNode) or cutter.function(node)

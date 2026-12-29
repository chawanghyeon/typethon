import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    NEXT_LINE,
    Applicability,
    CompileError,
    Fix,
    error_at,
    help_only,
    line_before,
    span_of,
)
from typethon.diagnostics.private_names import written_tree
from typethon.lowering.dataclass_init import POST_INIT, post_init
from typethon.lowering.lowered import Lowered, Untyped
from typethon.middle.function_names import FIELD_LOCAL, UNFINISHED, UNKNOWN, field_local
from typethon.syntax.annotation_parts import annotation_members, last_name
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, sole_argument
from typethon.syntax.declarations import decorated_by, field_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.field_order import fields_first
from typethon.syntax.free_methods import start_before, without_receiver
from typethon.syntax.loose_types import loose_annotation
from typethon.syntax.names import stored_attributes, typed_names
from typethon.syntax.new_nodes import annotated_assign, called, loaded
from typethon.syntax.rebinding import Position, start
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import asked_by_try, is_docstring
from typethon.syntax.substitution import renamed
from typethon.syntax.walk import Transformer, copied, own_nodes, parents_in, walk
from typethon.validate.class_shape import INIT_RETURNS, is_field, members


class FieldLocals(Transformer):
    def __init__(self, receiver: str) -> None:
        self.receiver = receiver
        self.assigned: dict[str, ast.Attribute] = {}
        self.outer: dict[str, None] | None = None

    def names_class(self, node: ast.Attribute) -> bool:
        call = node.value
        if not isinstance(call, ast.Call) or called_name(call) != "type" or node.attr != "__name__":
            return False
        return named(sole_argument(call), (self.receiver,))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if self.names_class(node):
            assert isinstance(node.value, ast.Call)
            node.value.args = [loaded(UNFINISHED, node)]
            return node
        if not named(node.value, (self.receiver,)):
            self.generic_visit(node)
            return node
        if isinstance(node.ctx, ast.Store) and self.outer is not None:
            self.outer[field_local(node.attr)] = None
        elif isinstance(node.ctx, ast.Store):
            first = self.assigned.setdefault(node.attr, node)
            if (node.lineno, node.col_offset) < (first.lineno, first.col_offset):
                self.assigned[node.attr] = node
        return placed(ast.Name(field_local(node.attr), node.ctx), node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        if self.receiver in {arg.arg for arg in own_parameters(node.args)}:
            return node
        around, self.outer = self.outer, {}
        self.generic_visit(node)
        if self.outer:
            node.body.insert(0, placed(ast.Nonlocal(list(self.outer)), node))
        self.outer = around
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == self.receiver:
            raise error_at(
                node,
                Code.UNBOUND_VARIABLE,
                f"`{node.id}` is used whole before `__init__` returns",
                help_only("read its fields instead"),
            )
        return node


NEW_OBJECT = FIELD_LOCAL


def own_returns(body: ast.AST) -> list[ast.Return]:
    return [node for node in own_nodes(body) if isinstance(node, ast.Return)]


def empty_returns(init: ast.FunctionDef) -> None:
    for node in own_returns(init):
        if node.value is not None and not is_none(node.value):
            raise error_at(node.value, Code.INVALID_RETURN_TYPE, INIT_RETURNS)
        node.value = None


class Assembled(Transformer):
    def __init__(self, cls: str, fields: list[str], assembled: set[ast.Call], post_init: bool) -> None:
        self.cls = cls
        self.fields = fields
        self.assembled = assembled
        self.post_init = post_init

    def built(self, node: ast.AST) -> ast.Call:
        call = ast.Call(
            func=loaded(self.cls, node), args=[loaded(field_local(f), node) for f in self.fields], keywords=[]
        )
        self.assembled.add(call)
        return placed(call, node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return node

    def visit_Return(self, node: ast.Return) -> ast.stmt | list[ast.stmt]:
        built = self.built(node)
        if not self.post_init:
            node.value = built
            return node
        call = ast.Call(
            func=placed(ast.Attribute(loaded(NEW_OBJECT, node), POST_INIT, ast.Load()), node), args=[], keywords=[]
        )
        node.value = loaded(NEW_OBJECT, node)
        return [
            placed(ast.Assign([placed(ast.Name(NEW_OBJECT, ast.Store()), node)], built), node),
            placed(ast.Expr(placed(call, node)), node),
            node,
        ]


def through_class(cls: ast.ClassDef, init: ast.FunctionDef, receiver: str) -> None:
    free = {name for name, method in members(cls).items() if decorated_by(method, "staticmethod")}
    for node in walk(init):
        if isinstance(node, ast.Attribute) and node.attr in free and named(node.value, (receiver,)):
            node.value = loaded(cls.name, node.value)


KEPT_IN_ARGS = "an exception keeps the arguments of `super().__init__` in `args`, so it cannot be one of them"


def uses_whole(stmt: ast.stmt, receiver: str, methods: Container[str]) -> bool:
    parents = parents_in(stmt)
    for node in walk(stmt):
        if not named(node, (receiver,)):
            continue
        parent = parents.get(node)
        if isinstance(parent, ast.Call) and called_name(parent) == "type":
            continue
        if not isinstance(parent, ast.Attribute) or parent.attr in methods:
            return True
    return False


def split_at_whole_use(cls: ast.ClassDef, init: ast.FunctionDef, receiver: str) -> list[ast.stmt]:
    methods = {name for name in members(cls) if name != "__init__"}
    at = next((k for k, s in enumerate(init.body) if uses_whole(s, receiver, methods)), len(init.body))
    tail = init.body[at:]
    init.body = init.body[:at]
    return tail


def before_whole_use(source: str, place: Position, late: list[str], file: int | None) -> Fix:
    found = fields_first(source, place, late, file) or without_receiver(source, place, file)
    return found or start_before(source, place, late[0])


def receiver_stores(stmt: ast.stmt, receiver: str) -> list[ast.Attribute]:
    return [n for n in stored_attributes(stmt) if named(n.value, (receiver,))]


def unknown_start(stmt: ast.stmt, target: ast.Attribute) -> ast.stmt:
    value, place = called(UNKNOWN, [], stmt), copied(target)
    if isinstance(stmt, ast.AnnAssign):
        return placed(ast.AnnAssign(place, copied(stmt.annotation), value, 0), stmt)
    return placed(ast.Assign([place], value), stmt)


def start_late(cls: ast.ClassDef, init: ast.FunctionDef, tail: list[ast.stmt], receiver: str, lowered: Lowered) -> None:
    known = {*members(cls), *(n.attr for s in init.body for n in receiver_stores(s, receiver))}
    late = {n.attr: (s, n) for s in reversed(tail) for n in receiver_stores(s, receiver) if n.attr not in known}
    names = sorted(late)
    if not names:
        return
    if names[0].startswith("$"):
        raise error_at(tail[0], Code.UNBOUND_VARIABLE, KEPT_IN_ARGS, help_only("leave the object out of the arguments"))
    message = f"field `self.{names[0]}` is first assigned after this statement, which uses the whole object"
    fix = before_whole_use(lowered.text_at(tail[0]), start(tail[0]), names, span_of(tail[0]).file)
    lowered.record(error_at(tail[0], Code.UNBOUND_VARIABLE, message, fix))
    init.body += [unknown_start(stmt, target) for stmt, target in late.values()]


def plain_store(stmt: ast.stmt, receiver: str) -> ast.stmt:
    if not isinstance(stmt, ast.AnnAssign) or stmt.value is None or not receiver_stores(stmt, receiver):
        return stmt
    return placed(ast.Assign([stmt.target], stmt.value), stmt)


def finished_tail(tail: list[ast.stmt], receiver: str) -> list[ast.stmt]:
    at = tail[-1]
    made = [renamed(receiver, NEW_OBJECT).visit(plain_store(s, receiver)) for s in tail]
    for node in own_returns(ast.Module(made, [])):
        if node.value is None:
            node.value = loaded(NEW_OBJECT, node)
    end = placed(ast.Return(loaded(NEW_OBJECT, at)), at)
    return [*made, end]


def untyped_fields(
    init: ast.FunctionDef, first: dict[str, ast.Attribute], unpacked: set[ast.Assign]
) -> dict[str, Untyped]:
    statements = [s for s in walk(init) if isinstance(s, ast.Assign | ast.AnnAssign)]
    typed = typed_names(statements)
    typed |= {n.id for s in unpacked for t in s.targets for n in walk(t) if isinstance(n, ast.Name)}
    alone = {span_of(s.targets[0]) for s in statements if isinstance(s, ast.Assign) and len(s.targets) == 1}
    return {name: Untyped(at, span_of(at) in alone) for name, at in first.items() if field_local(name) not in typed}


def takes_none(annotation: ast.expr) -> bool:
    named_so = isinstance(annotation, ast.Subscript) and last_name(annotation.value) == "Optional"
    return named_so or any(map(is_none, annotation_members(annotation)))


def never_assigned(missing: list[ast.AnnAssign], receiver: str, first: ast.stmt | None) -> CompileError:
    name = field_name(missing[0])
    message = f"field `self.{name}` is not assigned in `__init__`"
    empty = [f"{receiver}.{field_name(item)} = None" for item in missing if takes_none(item.annotation)]
    if len(empty) != len(missing) or first is None or isinstance(first, ast.FunctionDef | ast.Pass):
        return error_at(missing[0], Code.UNBOUND_VARIABLE, message, help_only(f"assign `self.{name}` in `__init__`"))
    edit = line_before(first, NEXT_LINE.join(empty))
    advice = f"start it empty: `{empty[0]}`; CPython has no field until one is assigned"
    return error_at(missing[0], Code.UNBOUND_VARIABLE, message, Fix(advice, Applicability.UNSAFE, (edit,)))


def lower_constructor(cls: ast.ClassDef, init: ast.FunctionDef, lowered: Lowered) -> None:
    receiver, written = init.args.args.pop(0).arg, init.body[is_docstring(init.body[0]) :]
    through_class(cls, init, receiver)
    empty_returns(init)
    tail = split_at_whole_use(cls, init, receiver)
    if tail and not cls.decorator_list:
        start_late(cls, init, tail, receiver, lowered)
    locals_ = FieldLocals(receiver)
    locals_.generic_visit(init)
    declared = {field_name(item): item for item in cls.body if is_field(item)}
    fields = sorted(
        locals_.assigned, key=lambda name: (locals_.assigned[name].lineno, locals_.assigned[name].col_offset)
    )
    undeclared = [name for name in fields if name not in declared]
    if cls.decorator_list and undeclared:
        raise error_at(
            locals_.assigned[undeclared[0]],
            Code.INVALID_CLASS_DEFINITION,
            f"field `self.{undeclared[0]}` of a dataclass needs an annotation in the class body",
            help_only("the repr and `==` that `@dataclass` writes read only the annotated fields"),
        )
    if cls.decorator_list:
        fields = list(declared)
    missing = [item for name, item in declared.items() if name not in fields]
    if missing:
        source = written_tree(lowered.text_at(cls))
        asked = any(asked_by_try(source, field_name(item)) for item in missing)
        raise never_assigned(missing, receiver, written[0] if written and not asked else None)
    spelled = {name: item.annotation for name, item in declared.items() if loose_annotation(item.target) is None}
    DeclaredFields(spelled).visit(init)
    lowered.fields[cls.name] = fields
    first = {name: locals_.assigned[name] for name in undeclared}
    lowered.untyped[cls.name] = untyped_fields(init, first, lowered.unpacked)
    if not tail and (not init.body or not isinstance(init.body[-1], ast.Return | ast.Raise)):
        end = ast.Return(None, lineno=init.lineno, end_lineno=init.lineno)
        end.col_offset, end.end_col_offset = init.col_offset + 4, init.col_offset + 4 + len(init.name)
        init.body.append(end)
    assembled = Assembled(cls.name, fields, lowered.assembled, post_init(cls) is not None)
    assembled.generic_visit(init)
    if tail:
        made = placed(
            ast.Assign([placed(ast.Name(NEW_OBJECT, ast.Store()), tail[0])], assembled.built(tail[0])), tail[0]
        )
        init.body += [made, *finished_tail(tail, receiver)]
    init.returns = loaded("Self", init.returns or init)
    init.decorator_list = [loaded("staticmethod", init)]


class DeclaredFields(Transformer):
    def __init__(self, declared: dict[str, ast.expr]) -> None:
        self.declared = declared
        self.seen: set[str] = set()

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt:
        self.seen.add(field_name(node))
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        self.generic_visit(node)
        target = node.targets[0]
        if not isinstance(target, ast.Name) or len(node.targets) > 1 or target.id in self.seen:
            return node
        field_name = target.id.removeprefix(FIELD_LOCAL)
        if field_name == target.id or field_name not in self.declared:
            return node
        self.seen.add(target.id)
        return annotated_assign(node, copied(self.declared[field_name]))

import ast

from typethon.diagnostics.errors import Fix, help_only, span_of
from typethon.middle.contracts import nameable, type_advice
from typethon.middle.program import FIELD_LOCAL, INIT, Func, Param, ParamKind
from typethon.middle.types import NONE, PRIMS, STR, EnumT, FnT, RefinedT, TupleT, Type
from typethon.syntax.astutil import tree_text
from typethon.syntax.expressions import access_path, dotted_name, is_not, named
from typethon.syntax.names import free_name
from typethon.syntax.rebinding import outside_texts, start
from typethon.syntax.scopes import bound_names, names_module, own_parameters
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import parents_in, walk
from typethon.typeck.lineage import PENDING, method_named, pending
from typethon.typeck.state import FnCtxt

SHOWN = 60
TEXT_ONLY = {("open", 1), ("open", 2), ("int", 2)}
TEXT_METHODS = set(dir(str)) - set(dir(bytes)) - set(dir(list))
SHARED_METHODS = set(dir(str)) - set(dir(list)) - set(dir(dict))
Handed = list[tuple[ast.expr, Type]]


def literal_type(cx: FnCtxt, value: ast.expr | None) -> Type | None:
    if isinstance(value, ast.Constant):
        return NONE if value.value is None else PRIMS.get(type(value.value).__name__)
    if isinstance(value, ast.UnaryOp):
        return None if is_not(value) else literal_type(cx, value.operand)
    if isinstance(value, ast.Attribute) and named(value.value, cx.enums):
        return EnumT(value.value.id)
    if not isinstance(value, ast.Tuple) or not value.elts:
        return None
    parts = [t for t in (literal_type(cx, part) for part in value.elts) if t is not None and t != NONE]
    return TupleT(tuple(parts)) if len(parts) == len(value.elts) else None


def receiver_of(func: Func) -> str:
    first = own_parameters(func.node.args)[:1]
    return first[0].arg if first and func.receiver else ""


def module_method(cx: FnCtxt, name: str, method: str) -> Func | None:
    init = cx.funcs.get(INIT)
    var = init.vars.get(name) if init is not None and name in cx.module.values else None
    return None if var is None else method_named(cx, var.type, method)


def callee_of(cx: FnCtxt, func: Func, e: ast.Call, local: set[str]) -> Func | None:
    f = e.func
    if free_name(f, local):
        return None if f.id in cx.generic_classes else cx.funcs.get(f"{f.id}.__init__" if f.id in cx.classes else f.id)
    if not isinstance(f, ast.Attribute) or not isinstance(f.value, ast.Name) or names_module(f.value):
        return None
    if f.value.id == receiver_of(func):
        return cx.funcs.get(f"{func.owner}.{f.attr}")
    return None if f.value.id in local else module_method(cx, f.value.id, f.attr)


def handed_to_function(callee: Func, e: ast.Call, args: list[ast.expr]) -> Handed:
    params = callee.params[1:] if callee.receiver else callee.params
    by_position = [p for p in params if p.kind is ParamKind.POSITIONAL]
    by_name = {p.name: p for p in params if p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD)}
    given = [*zip(args, by_position, strict=False)]
    given += [(kw.value, by_name[kw.arg]) for kw in e.keywords if kw.arg in by_name]
    return [(a, p.type) for a, p in given]


def handed_to_library(cx: FnCtxt, e: ast.Call, args: list[ast.expr], local: set[str]) -> Handed:
    path = dotted_name(e.func)
    first = access_path(e.func)[0]
    if path is None or (named(first, local) and not names_module(first)) or path in cx.funcs:
        return []
    if (path, len(e.args)) in TEXT_ONLY:
        return [(a, STR) for a in args[:1]]
    derived = cx.libraries.derived
    found = derived.get(f"{path}/{len(e.args)}") or derived.get(path)
    return [] if found is None else [(a, t) for a, t in zip(args, found.takes, strict=False) if t is not None]


def handed(cx: FnCtxt, func: Func, e: ast.Call, local: set[str]) -> Handed:
    star = next((i for i, a in enumerate(e.args) if isinstance(a, ast.Starred)), len(e.args))
    callee = callee_of(cx, func, e, local)
    if callee is None:
        return handed_to_library(cx, e, e.args[:star], local)
    if callee.patterns or callee.template is not None:
        return []
    return handed_to_function(callee, e, e.args[:star])


def stored_field(target: ast.expr | None, receiver: str) -> str | None:
    if isinstance(target, ast.Name) and target.id.startswith(FIELD_LOCAL):
        return target.id.removeprefix(FIELD_LOCAL)
    if isinstance(target, ast.Attribute) and named(target.value, (receiver,)):
        return target.attr
    return None


def stored(cx: FnCtxt, func: Func) -> Handed:
    owner = cx.classes.get(func.owner or "")
    if owner is None:
        return []
    untyped = cx.lowered.untyped.get(owner.node.name, {})
    found: Handed = []
    for s in [n for n in walk(func.node) if isinstance(n, ast.Assign | ast.AnnAssign)]:
        value, name = assigned_value(s), stored_field(assigned_target(s), receiver_of(func))
        held = None if name is None or name in untyped else owner.fields.get(name)
        if value is not None and held is not None:
            found.append((value, held))
    return found


def usable(t: Type) -> bool:
    return not (t == PENDING or isinstance(t, RefinedT) or not nameable(t))


def type_from_uses(cx: FnCtxt, func: Func, name: str) -> Type | None:
    local = bound_names(func.node) - {name}
    calls = [pair for n in walk(func.node) if isinstance(n, ast.Call) for pair in handed(cx, func, n, local)]
    given = [(a, t) for a, t in [*calls, *stored(cx, func)] if named(a, (name,)) and cx.bindings.key(a) == name]
    found = [t for _, t in given if usable(t)]
    return found[0] if found and all(t == found[0] for t in found) else None


def is_text(e: ast.AST) -> bool:
    return isinstance(e, ast.Constant) and isinstance(e.value, str)


def used_as_text(n: ast.AST, name: str, methods: set[str]) -> bool:
    if isinstance(n, ast.Compare):
        others = n.comparators[0]
        parts = others.elts if isinstance(others, ast.Tuple) else [others]
        return named(n.left, (name,)) and bool(parts) and all(map(is_text, parts))
    if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute) or not named(n.func.value, (name,)):
        return False
    called = n.func.attr
    alone = called in TEXT_METHODS or (called in SHARED_METHODS and any(map(is_text, n.args)))
    return alone and called not in methods


def type_from_operations(cx: FnCtxt, func: Func, name: str) -> Type | None:
    methods = {f.node.name for f in cx.funcs.values() if f.owner is not None}
    nodes = list(walk(func.node))
    stored = any(named(n, (name,)) and isinstance(n.ctx, ast.Store) for n in nodes)
    return STR if not stored and any(used_as_text(n, name, methods) for n in nodes) else None


def operation(source: str, parent: ast.AST | None, around: ast.AST | None, use: ast.Name) -> str:
    if isinstance(parent, ast.For | ast.AsyncFor | ast.comprehension) and parent.iter is use:
        return f"for {tree_text(parent.target)} in {use.id}"
    called = isinstance(parent, ast.Attribute) and isinstance(around, ast.Call) and around.func is parent
    if called or isinstance(parent, ast.keyword | ast.Slice):
        parent = around
    text = ast.get_source_segment(source, parent) if isinstance(parent, ast.expr) else None
    return "" if text is None or "\n" in text or len(text) > SHOWN else text


def first_operation(cx: FnCtxt, arg: ast.arg) -> str:
    span, source = span_of(arg), cx.errors.text_at(arg)
    functions = [n for n in walk(ast.parse(source)) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    place = (span.line, span.col)
    function = next((f for f in functions if any(start(a) == place for a in own_parameters(f.args))), None)
    if function is None:
        return ""
    parents = parents_in(function)
    uses = [n for s in function.body for n in outside_texts(s) if named(n, (arg.arg,))]
    shown = [operation(source, parents.get(n), parents.get(parents[n]), n) for n in sorted(uses, key=start)]
    return next((text for text in shown if text), "")


def note_passed(cx: FnCtxt, func: Func, name: str, t: Type) -> None:
    where = next(span_of(arg) for arg in own_parameters(func.node.args) if arg.arg == name)
    cx.passed_types.setdefault(where, []).append(t)


def note_taken(cx: FnCtxt, func: Func, own: list[Param], wanted: FnT) -> None:
    for p, t in zip(own, wanted.params, strict=False):
        if pending(p):
            note_passed(cx, func, p.name, t)


def written_by_hand(cx: FnCtxt, func: Func, arg: ast.arg, optional: bool) -> Fix:
    stars = "*" if arg is func.node.args.vararg else "**" if arg is func.node.args.kwarg else ""
    each = ", the type of each value it takes" if stars else ""
    found = "" if stars else first_operation(cx, arg)
    body = f"; the body uses it in `{found}`" if found else ""
    return help_only(f"{type_advice(stars + arg.arg, optional)}{each}{body}")

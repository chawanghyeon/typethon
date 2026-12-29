import ast
from dataclasses import replace

from typethon.diagnostics.errors import Fix, Span, help_only, span_of
from typethon.diagnostics.private_names import written_tree
from typethon.middle.contracts import nameable, type_advice
from typethon.middle.function_names import FIELD_LOCAL, INIT
from typethon.middle.library import Derived
from typethon.middle.program import Func, Param, ParamKind
from typethon.middle.types import JSONV, STR, ClassT, DictT, FnT, ListT, RefinedT, Type, members_of, present, show
from typethon.syntax.astutil import tree_text, whole_function
from typethon.syntax.calls import before_star, calls_builtin
from typethon.syntax.expressions import access_path, dotted_name, named
from typethon.syntax.names import free_name
from typethon.syntax.rebinding import outside_texts, start
from typethon.syntax.scopes import bound_names, names_module, own_parameters
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import parents_in, walk
from typethon.typeck.lineage import awaits_type, method_named, pending
from typethon.typeck.state import FnCtxt

SHOWN = 60
TEXT_ONLY = {("open", 1), ("open", 2), ("int", 2)}
BUILTIN_KINDS = ("str", "bytes", "int", "float", "bool", "list", "dict", "tuple", "set")
Handed = list[tuple[ast.expr, Type]]


def receiver_of(func: Func) -> str:
    first = own_parameters(func.node.args)[:1]
    return first[0].arg if first and func.receiver else ""


def module_method(cx: FnCtxt, name: str, method: str) -> Func | None:
    init = cx.funcs.get(INIT)
    var = init.vars.get(name) if init is not None and name in cx.module.values else None
    return None if var is None else method_named(cx, var.type, method)


def method_of_program(cx: FnCtxt, t: Type | None, method: str) -> Func | None:
    found = None if t is None else method_named(cx, t, method)
    return found if found is not None and found.node.lineno > 0 else None


def unbound_method(cx: FnCtxt, name: str, method: str) -> Func | None:
    known = name in cx.classes and name not in cx.generic_classes
    found = method_of_program(cx, ClassT(name), method) if known else None
    return None if found is None or found.receiver else found


def receiver_type(cx: FnCtxt, func: Func, e: ast.expr) -> Type | None:
    field = stored_field(e, receiver_of(func))
    if field is not None:
        owner = cx.classes.get(func.owner or "")
        return None if owner is None else present(owner.fields.get(field))
    var = func.vars.get(cx.bindings.key(e)) if isinstance(e, ast.Name) else None
    return None if var is None else present(var.type)


def callee_of(cx: FnCtxt, func: Func, e: ast.Call, local: set[str]) -> Func | None:
    f = e.func
    if e in cx.assembled:
        return None
    if free_name(f, local):
        return None if f.id in cx.generic_classes else cx.funcs.get(f"{f.id}.__init__" if f.id in cx.classes else f.id)
    if not isinstance(f, ast.Attribute) or names_module(f.value):
        return None
    if named(f.value, (receiver_of(func),)):
        return cx.funcs.get(f"{func.owner}.{f.attr}")
    if free_name(f.value, local):
        return unbound_method(cx, f.value.id, f.attr) or module_method(cx, f.value.id, f.attr)
    return method_of_program(cx, receiver_type(cx, func, f.value), f.attr)


def paired(callee: Func, e: ast.Call, args: list[ast.expr]) -> list[tuple[ast.expr, Param]]:
    params = callee.params[1:] if callee.receiver else callee.params
    by_position = [p for p in params if p.kind is ParamKind.POSITIONAL]
    by_name = {p.name: p for p in params if p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD)}
    given = [*zip(args, by_position, strict=False)]
    return [*given, *((kw.value, by_name[kw.arg]) for kw in e.keywords if kw.arg in by_name)]


def handed_to_library(cx: FnCtxt, e: ast.Call, args: list[ast.expr], local: set[str]) -> Handed:
    path = library_path(cx, e, local)
    if path is None:
        return []
    if (path, len(e.args)) in TEXT_ONLY:
        return [(a, STR) for a in args[:1]]
    if path in cx.libraries.writes_json:
        return [(a, JSONV) for a in args[:1]]
    found = library_entry(cx, e, path)
    return [] if found is None else [(a, t) for a, t in zip(args, found.takes, strict=False) if t is not None]


def text_made_into(cx: FnCtxt, e: ast.Call, local: set[str]) -> Handed:
    kind = cx.libraries.distinct_named(library_path(cx, e, local) or "")
    return [(e.args[0], STR)] if kind is not None and kind.newtype == STR and len(e.args) == 1 else []


def library_path(cx: FnCtxt, e: ast.Call, local: set[str]) -> str | None:
    path = dotted_name(e.func)
    first = access_path(e.func)[0]
    return None if (named(first, local) and not names_module(first)) or path in cx.funcs else path


def library_entry(cx: FnCtxt, e: ast.Call, path: str) -> Derived | None:
    derived = cx.libraries.derived
    return derived.get(f"{path}/{len(e.args)}") or derived.get(path)


def library_result(cx: FnCtxt, e: ast.Call, local: set[str]) -> Type | None:
    path = library_path(cx, e, local)
    found = None if path is None else library_entry(cx, e, path)
    return None if found is None else found.gives


def kind_name(name: str) -> str:
    return "number" if name in ("int", "float", "bool") else name


def other_kinds(body: ast.AST, name: str, held: Type) -> bool:
    if present(held) == JSONV:
        return False
    tests = [n for n in walk(body) if isinstance(n, ast.expr) and calls_builtin(n, "isinstance") and len(n.args) == 2]
    asked = [part for n in tests if named(n.args[0], (name,)) for part in walk(n.args[1]) if named(part, BUILTIN_KINDS)]
    held_kinds = {kind_name(show(t).partition("[")[0]) for t in members_of(present(held) or held)}
    return any(isinstance(part, ast.Name) and kind_name(part.id) not in held_kinds for part in asked)


def param_place(func: Func, name: str) -> Span:
    at, arg = next((at, arg) for at, arg in enumerate(own_parameters(func.node.args)) if arg.arg == name)
    where = span_of(arg)
    return replace(where, end_col=-1 - at) if where == span_of(func.node) else where


def guessed(cx: FnCtxt, func: Func, p: Param) -> Type | None:
    written = any(arg.arg == p.name for arg in own_parameters(func.node.args))
    return cx.guessed.get(param_place(func, p.name)) if written and pending(p) else None


def handed(cx: FnCtxt, func: Func, e: ast.Call, local: set[str], *, guess: bool = False) -> Handed:
    callee = callee_of(cx, func, e, local)
    if callee is None:
        named_text = text_made_into(cx, e, local) if guess else []
        return named_text or handed_to_library(cx, e, before_star(e), local)
    if callee.patterns or callee.template is not None:
        return []
    found = [(a, (guessed(cx, callee, p) if guess else None) or p.type) for a, p in paired(callee, e, before_star(e))]
    return [*found, *gathered(cx, callee, e)] if guess else found


def gathered(cx: FnCtxt, callee: Func, e: ast.Call) -> Handed:
    names = {p.name for p in callee.params if p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD)}
    kinds = [guessed(cx, callee, p) or each_value(p.kind, p.type) for p in callee.params if p.kind is ParamKind.KWARGS]
    rest = [kw.value for kw in e.keywords if kw.arg is not None and kw.arg not in names]
    return [(value, t) for t in kinds if t is not None for value in rest]


def each_value(kind: ParamKind, t: Type) -> Type | None:
    if kind is ParamKind.PACKED:
        return t.elem if isinstance(t, ListT) else None
    if kind is ParamKind.KWARGS:
        return t.value if isinstance(t, DictT) else None
    return t


def handed_on(cx: FnCtxt, func: Func, e: ast.Call, local: set[str], name: str) -> list[Type]:
    star = next((i for i, a in enumerate(e.args) if isinstance(a, ast.Starred) and named(a.value, (name,))), None)
    spread = any(kw.arg is None and named(kw.value, (name,)) for kw in e.keywords)
    callee = callee_of(cx, func, e, local) if spread or star is not None else None
    if callee is None or callee.patterns or callee.template is not None:
        return []
    params = callee.params[1:] if callee.receiver else callee.params
    fixed = [p for p in params if p.kind is ParamKind.POSITIONAL][star:] if star is not None else []
    rest = [p for p in params if p.kind is (ParamKind.KWARGS if spread else ParamKind.PACKED)]
    found = [guessed(cx, callee, p) or each_value(p.kind, p.type) for p in [*fixed, *rest]]
    return [t for t in found if t is not None and not awaits_type(t)]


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
    for s in [n for n in walk(whole_function(func.node)) if isinstance(n, ast.Assign | ast.AnnAssign)]:
        value, name = assigned_value(s), stored_field(assigned_target(s), receiver_of(func))
        held = None if name is None or name in untyped else owner.fields.get(name)
        if value is not None and held is not None:
            found.append((value, held))
    return found


def usable(t: Type) -> bool:
    return not (awaits_type(t) or isinstance(t, RefinedT) or not nameable(t))


def only_one(found: list[Type | None]) -> Type | None:
    return found[0] if found and all(t == found[0] for t in found) else None


def type_from_uses(cx: FnCtxt, func: Func, name: str) -> Type | None:
    body = whole_function(func.node)
    local = bound_names(body) - {name}
    calls = [pair for n in walk(body) if isinstance(n, ast.Call) for pair in handed(cx, func, n, local)]
    given = [(a, t) for a, t in [*calls, *stored(cx, func)] if named(a, (name,)) and cx.bindings.key(a) == name]
    held = only_one([t for _, t in given if usable(t)])
    kind = next((p.kind for p in func.params if p.name == name), ParamKind.POSITIONAL)
    return None if held is None or other_kinds(body, name, held) else each_value(kind, held)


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
    functions = [n for n in walk(written_tree(source)) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    place = (span.line, span.col)
    function = next((f for f in functions if any(start(a) == place for a in own_parameters(f.args))), None)
    if function is None:
        return ""
    parents = parents_in(function)
    uses = [n for s in function.body for n in outside_texts(s) if named(n, (arg.arg,))]
    shown = [operation(source, parents.get(n), parents.get(parents[n]), n) for n in sorted(uses, key=start)]
    return next((text for text in shown if text), "")


def note_passed(cx: FnCtxt, func: Func, name: str, t: Type) -> None:
    cx.passed_types.setdefault(param_place(func, name), []).append(t)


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

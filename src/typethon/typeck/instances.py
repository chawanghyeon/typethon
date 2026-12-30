import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Note, already_named, error_at, help_only, span_of
from typethon.lowering.inherit import duplicate
from typethon.lowering.lower import lower_class, method_templates
from typethon.middle.function_names import LOCALS
from typethon.middle.program import Class, Func
from typethon.middle.types import (
    NONE,
    PARAMETER,
    ClassT,
    DynT,
    OptT,
    ParamT,
    Type,
    UnionT,
    alike_parts,
    components,
    show,
)
from typethon.resolve.resolve import defined_before, inline_class_body, resolve_scopes
from typethon.syntax.annotation_parts import generic_name, last_name, named_base, type_arguments
from typethon.syntax.astutil import source_text
from typethon.syntax.walk import walk
from typethon.typeck.annotations import resolve
from typethon.typeck.dispatch import protocol_problem
from typethon.typeck.lineage import class_type, generic_in, made_instance, parameter_mark
from typethon.typeck.refinements import joined
from typethon.typeck.state import ClassInstance, FnCtxt
from typethon.validate.class_shape import base_name, members
from typethon.validate.dataclass_shape import class_options
from typethon.validate.markers import PROTOCOL_BUILT, abstract_message

DEPTH = 32


def settle_names(cx: FnCtxt, node: ast.FunctionDef) -> None:
    cx.free[node] = resolve_scopes(node, cx.fresh, cx.bindings)


def contains(t: Type, part: Type) -> bool:
    return t == part or any(contains(c, part) for c in components(t))


def within_bound(cx: FnCtxt, name: str, got: Type, at: ast.AST) -> None:
    limit = cx.bounds.get(name)
    if limit is not None and not descends(cx, got, limit):
        raise error_at(at, Code.INVALID_ARGUMENT_TYPE, out_of_bound(cx, name, got, limit))


def settle_bounds(cx: FnCtxt) -> None:
    waiting, cx.unsigned = cx.unsigned or [], None
    for name, got, at in waiting:
        with cx.errors.within():
            within_bound(cx, name, got, at)


def bind_type_var(cx: FnCtxt, name: str, got: Type, bound: dict[str, Type], at: ast.AST) -> None:
    if got == NONE:
        raise error_at(
            at,
            Code.INVALID_GENERIC,
            f"`None` does not say what `{name}` is",
            help_only(f"annotate `{name} | None`"),
        )
    if cx.unsigned is not None and cx.bounds.get(name) in cx.module.markers.protocols:
        cx.unsigned.append((name, got, at))
    else:
        within_bound(cx, name, got, at)
    if name in bound and bound[name] != got:
        raise error_at(
            at,
            Code.INVALID_ARGUMENT_TYPE,
            f"`{name}` is {show(bound[name])} from an earlier argument, but this argument is {show(got)}",
        )
    bound[name] = joined(bound[name], got) if name in bound else got


def out_of_bound(cx: FnCtxt, name: str, got: Type, limit: str) -> str:
    problem = protocol_problem(cx, got, limit) if limit in cx.module.markers.protocols else None
    if problem is not None:
        return f"`{show(got)}` does not fit the protocol `{limit}`: {problem}"
    return f"`{name}` is bound to `{limit}`, but this argument is {show(got)}"


def check_implements(cx: FnCtxt) -> None:
    markers = cx.module.markers
    for cls, bases in markers.implements.items():
        if markers.abstract.get(cls):
            continue
        for base in bases:
            proto = named_base(base) or ""
            problem = protocol_problem(cx, ClassT(cls), proto)
            if problem is not None:
                with cx.errors.within():
                    raise error_at(base, Code.INVALID_CLASS_DEFINITION, f"`{cls}` does not fit `{proto}`: {problem}")


def require_concrete(cx: FnCtxt, e: ast.Call) -> None:
    f = e.func
    name = f.id if isinstance(f, ast.Name) else generic_name(f) if isinstance(f, ast.Subscript) else None
    if name is None or name not in cx.classes or e in cx.assembled or e in cx.base_calls:
        return
    markers = cx.module.markers
    if name in markers.protocols:
        raise error_at(e, Code.INVALID_CALL, PROTOCOL_BUILT)
    left = markers.abstract.get(name, ())
    if left:
        help_text = f"build a subclass that defines {', '.join(f'`{n}`' for n in left)}"
        raise error_at(e, Code.INVALID_CALL, abstract_message(name, left), help_only(help_text))


def has_members(cx: FnCtxt, t: Type, proto: str) -> bool:
    found = cx.classes.get(t.name) if isinstance(t, ClassT | DynT) else None
    return found is not None and set(members(cx.classes[proto].node)) <= set(members(found.node))


def descends(cx: FnCtxt, t: Type, limit: str) -> bool:
    own = cx.bounds.get(t.name) if isinstance(t, ParamT) else None
    if own is not None:
        return own == limit or descends(cx, ClassT(own), limit)
    if limit in cx.module.markers.protocols:
        return has_members(cx, t, limit) if cx.unsigned is not None else protocol_problem(cx, t, limit) is None
    name = t.name if isinstance(t, ClassT | DynT) and not isinstance(t, ParamT) else None
    while name is not None and name != limit:
        name = cx.classes[name].base if name in cx.classes else None
    return name == limit


def unfit_argument(pattern: ast.expr | Type, got: Type, at: ast.expr) -> CompileError:
    if isinstance(pattern, ast.Subscript) and pattern.lineno == 0:
        message = f"this argument is {show(got)}, which is no `{last_name(pattern.value)}`"
        return error_at(at, Code.INVALID_ARGUMENT_TYPE, message)
    shown = source_text(pattern) if isinstance(pattern, ast.expr) else show(pattern)
    return error_at(at, Code.INVALID_ARGUMENT_TYPE, f"this argument is {show(got)}, which does not fit `{shown}`")


def resolve_copies(cx: FnCtxt, made: list[ast.FunctionDef], before: set[str], note: Note) -> None:
    for node in [*made, *(cx.lowered.lifted[n].node for n in set(cx.lowered.lifted) - before)]:
        settle_names(cx, node)
        cx.copies[node] = note


def stands_for(cx: FnCtxt, copy: ClassT, limit: str) -> bool:
    unfilled = limit in cx.module.markers.protocols and generic_in(cx, copy)
    return not unfilled and descends(cx, copy, limit)


def copies_held(cx: FnCtxt, name: str, t: Type | None) -> list[str]:
    inner = t.inner if isinstance(t, OptT) else t
    members = inner.members if isinstance(inner, UnionT) else (inner,)
    copies = [inst for inst, made in cx.instances.items() if made.template == name and inst != name]
    named = [m.name for m in members if isinstance(m, ClassT | DynT)]
    found = [m for m in named if m in cx.instances and cx.instances[m].template == name]
    return [*found, *(inst for m in named for inst in copies if inst != m and stands_for(cx, ClassT(inst), m))]


def copy_wanted(cx: FnCtxt, name: str, expected: Type | None) -> str | None:
    found = copies_held(cx, name, expected)
    return found[0] if len(found) == 1 else None


def instance_named(cx: FnCtxt, name: str, t: Type | None, at: ast.AST) -> str | None:
    if name not in cx.generic_classes:
        return None
    found = copies_held(cx, name, t)
    if len(found) > 1:
        raise error_at(
            at,
            Code.INVALID_GENERIC,
            f"this value may be `{found[0]}` or `{found[1]}`, and a `{name}` test cannot tell copies of one "
            "generic class apart",
            help_only("give each copy a class of its own, or keep them in separate variables"),
        )
    return found[0] if found else None


def type_depth(cx: FnCtxt, t: Type) -> int:
    made = made_instance(cx, t)
    return 1 + max((type_depth(cx, c) for c in [*components(t), *(made.args if made else ())]), default=0)


def class_instance(cx: FnCtxt, node: ast.Subscript) -> ClassT | DynT:
    name = generic_name(node) or ""
    params = cx.generic_classes[name]
    parts = type_arguments(node, params)
    args = tuple(resolve(cx, p) for p in parts)
    for param, part, t in zip(params, parts, args, strict=True):
        bind_type_var(cx, param, t, {}, part)
    return instance_of(cx, name, args, node)


def instance_of(cx: FnCtxt, name: str, args: tuple[Type, ...], at: ast.AST) -> ClassT | DynT:
    params = cx.generic_classes[name]
    if args == tuple(map(ParamT, params)):
        return class_type(cx, name)
    bound: dict[str, Type] = {}
    for param, t in zip(params, args, strict=True):
        bind_type_var(cx, param, t, bound, at)
    inst = f"{name}[{', '.join(map(show, args))}]{parameter_mark(cx, args)}"
    if inst not in cx.classes:
        if max(type_depth(cx, c) for c in args) > DEPTH or class_grows(cx, name, args):
            raise error_at(
                at,
                Code.LIMIT_EXCEEDED,
                f"`{name}` names itself with a larger type argument, so it would need endless copies, one per type",
            )
        made = ClassInstance(name, args, Note(span_of(at), f"in `{inst.removesuffix(PARAMETER)}`"))
        if fitting_subclasses(cx, made):
            cx.open_names.add(inst)
        instantiate_class(cx, made, inst)
        subclass_copies(cx, inst, at)
    return class_type(cx, inst)


def subclass_copies(cx: FnCtxt, inst: str, at: ast.AST) -> None:
    made = cx.instances[inst]
    for sub, args in fitting_subclasses(cx, made) if inst != made.template else []:
        instance_of(cx, sub, args, at)


def fitting_subclasses(cx: FnCtxt, made: ClassInstance) -> list[tuple[str, tuple[Type, ...]]]:
    found: list[tuple[str, tuple[Type, ...]]] = []
    for sub, params in cx.generic_classes.items():
        pattern = cx.instances.get(cx.classes[sub].base or "")
        bound: dict[str, Type] = {}
        if pattern is None or pattern.template != made.template:
            continue
        if all(fits_pattern(cx, p, t, bound) for p, t in zip(pattern.args, made.args, strict=True)):
            found.append((sub, tuple(bound[p] for p in params)))
    return found


def fits_pattern(cx: FnCtxt, pattern: Type, got: Type, bound: dict[str, Type]) -> bool:
    if isinstance(pattern, ParamT):
        limit = cx.bounds.get(pattern.name)
        if limit is not None and not descends(cx, got, limit):
            return False
        return bound.setdefault(pattern.name, got) == got
    if not generic_in(cx, pattern):
        return pattern == got
    pairs = paired_parts(cx, pattern, got)
    return pairs is not None and all(fits_pattern(cx, p, t, bound) for p, t in pairs)


def link_base(cx: FnCtxt, node: ast.ClassDef) -> None:
    base = node.bases[0] if node.bases else None
    if not isinstance(base, ast.Subscript):
        return
    outer, cx.type_args = cx.type_args, cx.class_args.get(node.name, {})
    try:
        name = class_instance(cx, base).name
    finally:
        cx.type_args = outer
    cx.classes[node.name].base = name
    cx.open_names.add(name)


def instantiate_class(cx: FnCtxt, made: ClassInstance, inst: str) -> None:
    node = duplicate(cx.lowered.class_templates[made.template], cx.unpacked)
    node.name = inst
    free = set(cx.type_vars) - set(cx.generic_classes[made.template])
    cx.lowered.templates |= method_templates(node, free)
    before, note = set(cx.lowered.lifted), made.note
    assert note is not None
    with cx.errors.within(node, note):
        resolve_copies(cx, lower_class(node, cx.lowered, cx.fresh), before, note)
    inline_class_body(node, defined_before(cx.constant_values, cx.module.constants, node))
    cx.instances[inst] = made
    cx.class_args[inst] = dict(zip(cx.generic_classes[made.template], made.args, strict=True))
    declare_class(cx, node)
    link_base(cx, node)
    cx.class_nodes.append(node)
    with cx.aside():
        for phase in cx.phases:
            class_phase(cx, phase, node)


def class_phase(cx: FnCtxt, phase: Callable[[FnCtxt, ast.ClassDef], None], node: ast.ClassDef) -> None:
    outer = cx.type_args, cx.phase_class
    cx.type_args, cx.phase_class = cx.class_args.get(node.name, {}), node.name
    made = cx.instances.get(node.name)
    try:
        with cx.errors.within(None, made.note if made else None):
            phase(cx, node)
    finally:
        cx.type_args, cx.phase_class = outer


def class_grows(cx: FnCtxt, name: str, args: tuple[Type, ...]) -> bool:
    owner = cx.phase_class or (cx.func.owner if cx.func else None)
    around = cx.instances.get(owner or "")
    if around is None or around.template != name:
        return False
    return any(t != a and contains(t, a) for t, a in zip(args, around.args, strict=True))


def unify_type(cx: FnCtxt, pattern: Type, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
    if not generic_in(cx, pattern):
        return
    if isinstance(pattern, ParamT):
        bind_type_var(cx, pattern.name, got, bound, at)
    elif isinstance(pattern, OptT):
        if got != NONE:
            unify_type(cx, pattern.inner, got.inner if isinstance(got, OptT) else got, bound, at)
    else:
        pairs = paired_parts(cx, pattern, got)
        if pairs is None:
            raise unfit_argument(pattern, got, at)
        for p, g in pairs:
            unify_type(cx, p, g, bound, at)


def paired_parts(cx: FnCtxt, pattern: Type, got: Type) -> list[tuple[Type, Type]] | None:
    made, given = made_instance(cx, pattern), made_instance(cx, got)
    if made is not None:
        if given is None or given.template != made.template:
            return None
        return list(zip(made.args, given.args, strict=True))
    return alike_parts(pattern, got)


def emitted(cx: FnCtxt, func: Func) -> bool:
    if func.patterns and func.template is None:
        return False
    head = func.name.split(LOCALS)[0]
    owner = cx.funcs.get(head)
    if owner is not None and owner is not func:
        return emitted(cx, owner)
    used = [n for n in walk(func.node) if isinstance(n, ast.expr) and n in cx.types]
    types = [*(p.type for p in func.params), func.ret, *(v.type for v in func.vars.values())]
    return not any(generic_in(cx, t) for t in [*types, *(cx.types[n] for n in used)])


def declare_class(cx: FnCtxt, node: ast.ClassDef) -> None:
    if node.name in cx.reserved or node.name in cx.classes:
        raise already_named(node, node.name, "class")
    base = base_name(node) if node.bases and isinstance(node.bases[0], ast.Name) else None
    options = class_options(node)
    frozen = (options is not None and options.frozen) or (base in cx.classes and cx.classes[base].frozen)
    left = cx.module.markers.abstract.get(node.name, ())
    cx.classes[node.name] = Class(
        node.name,
        {},
        node,
        dataclass=options is not None,
        eq=options is None or options.eq,
        order=options is not None and options.order,
        base=base,
        frozen=frozen,
        abstract=left,
        thrown=node.name in cx.module.thrown.bases,
        typed=node.name in cx.module.typed_dicts,
        protocol=node.name in cx.module.markers.protocols,
    )

import ast
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    Applicability,
    CompileError,
    Fix,
    already_named,
    error_at,
    error_in,
    help_only,
    replaced,
)
from typethon.lowering.dataclass_init import ordered_fields
from typethon.lowering.lowered import Untyped
from typethon.middle.contracts import with_none
from typethon.middle.function_names import MADE_FROM, field_local, public, shown_name
from typethon.middle.held_classes import boxed_classes, held_classes
from typethon.middle.program import Func, Param, ParamKind
from typethon.middle.special import CHANGING, SPECIAL, nearest_dataclass
from typethon.middle.types import (
    INFERRED,
    JSONV,
    LOST,
    NONE,
    STR,
    AsyncIterT,
    BoxFnT,
    ClassT,
    CoroT,
    DictT,
    DynT,
    FnT,
    IterT,
    Kind,
    Mode,
    OpaqueT,
    OptT,
    ParamT,
    Type,
    VarTupleT,
    held_function,
    immutable,
    is_copy,
    may_return,
    members_of,
    present,
    show,
)
from typethon.syntax.annotation_parts import type_names, unquoted
from typethon.syntax.astutil import is_coroutine, placed, source_text
from typethon.syntax.calls import empty_table, gives_stream
from typethon.syntax.contracts import lends_result, written_contract
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import dotted_name, is_literal, is_none, named
from typethon.syntax.loose_types import loose_annotation
from typethon.syntax.new_nodes import loaded, part_of, tuple_of
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import copied, walk
from typethon.typeck.annotations import abstract_type, callable_type, concrete_fix, constant_value, resolve, result_type
from typethon.typeck.lineage import PENDING, can_lend, lineage, unresolved
from typethon.typeck.open_types import needs_optional
from typethon.typeck.renames import free_of_definition
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import declare
from typethon.validate.annotation_names import is_callable
from typethon.validate.builtin_names import BUILTINS
from typethon.validate.class_shape import method_decorator
from typethon.validate.dataclass_shape import Factory, factory_expr, field_info
from typethon.validate.function_rules import values_returned
from typethon.validate.generator_types import iterated_type, result_part, yields
from typethon.validate.type_names import ABSTRACT, is_generic

KEPT = SPECIAL.keys() - {"__getitem__", "__call__"}
KEPT_FROM_PYTHON = "return a copy, or keep it from Python with a name that starts with `_` or an `__all__` without it"
MODE_KIND = {Mode.READ: Kind.READ, Mode.INOUT: Kind.INOUT, Mode.OWN: Kind.OWN}


def abstract_name(ann: ast.expr | None) -> str | None:
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in (*ABSTRACT, "Mapping"):
        return ann.value.id
    return None


@dataclass(frozen=True)
class Instance:
    type_args: dict[str, Type]
    given: dict[str, Type]


def check_main(cx: FnCtxt) -> None:
    main = cx.funcs.get("main")
    if main is None:
        raise error_in(FILE_START, Code.INVALID_ENTRY_POINT, "missing `def main() -> None`")
    if main.coroutine != cx.async_entry:
        how = f"runs `{cx.libraries.runner}(main())`" if main.coroutine else "calls `main()`"
        raise error_at(main.node, Code.INVALID_ENTRY_POINT, f"`main` is `async def`, so the guard {how}")


def known_type(cx: FnCtxt, node: ast.AST, read: Callable[[], Type]) -> Type:
    try:
        return read()
    except CompileError as e:
        cx.errors.record_signature(e, node)
        return LOST


def class_fields(cx: FnCtxt, node: ast.ClassDef) -> None:
    cls = cx.classes[node.name]
    for item in ordered_fields(node):
        name, info = field_name(item), field_info(item)
        if loose_annotation(item.target) is None:
            cls.fields[name] = known_type(cx, item, partial(resolve, cx, item.annotation))
        else:
            cls.fields[name] = PENDING
            cx.lowered.untyped.setdefault(node.name, {})[name] = Untyped(item.target, True)
        cls.fields[name] = absent_by_default(cx, item, item.annotation, info.default, cls.fields[name])
        if info.default is not None:
            cls.defaults[name] = default_of(cx, node.name, info.default, cls.fields[name], name)
        if info.factory is not None:
            cls.factories[name] = factory_expr(info.factory)
        if info.kw_only:
            cls.keyword_only.add(name)
        if not info.compare:
            cls.uncompared.add(name)
        if not info.shown:
            cls.unshown.add(name)


def written_fields(cx: FnCtxt, node: ast.ClassDef) -> None:
    init, cls = cx.funcs.get(f"{node.name}.__init__"), cx.classes[node.name]
    if init is None or node.name not in cx.constructed:
        return
    above = None if cls.dataclass else nearest_dataclass(cx.classes, cls.base)
    kept = [] if above is None else [name for name in cx.constructed[node.name] if name in above.fields]
    if above is not None and kept == list(above.fields):
        beyond = {name for name in cx.constructed[node.name] if name not in above.fields}
        cls.dataclass_above, cls.eq = True, above.eq
        cls.uncompared, cls.unshown = above.uncompared | beyond, above.unshown | beyond
    names = {field_local(name): name for name in cx.constructed[node.name]}
    base = {} if cls.base is None else cx.classes[cls.base].fields
    cls.fields |= {name: base[name] for name in names.values() if name in base and name not in cls.fields}
    for s in walk(init.node):
        if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name) and s.target.id in names:
            name = names[s.target.id]
            if name in cls.fields:
                continue
            cls.fields[name] = LOST
            with suppress(CompileError):
                cls.fields[name] = resolve(cx, s.annotation)


def holds_itself(cx: FnCtxt, name: str) -> CompileError:
    advice = help_only(f"make the field `{name} | None`, which holds it on the heap, or hold it in a list")
    message = f"class `{name}` contains itself by value"
    return error_at(cx.classes[name].node, Code.INVALID_CLASS_DEFINITION, message, advice)


def class_order(cx: FnCtxt) -> list[str]:
    order: list[str] = []
    state: dict[str, str] = {}
    boxed = boxed_classes({name: c.fields for name, c in cx.classes.items()})

    def visit(name: str) -> None:
        state[name] = "active"
        for field, t in cx.classes[name].fields.items():
            for target in [target for target, optional in held_classes(t) if not (optional and target in boxed)]:
                if state.get(target) == "active":
                    cx.errors.record_signature(holds_itself(cx, target), cx.classes[target].node)
                    cx.classes[name].fields[field] = LOST
                    break
                if target not in state:
                    visit(target)
        state[name] = "done"
        order.append(name)

    for name in cx.classes:
        if name not in state:
            visit(name)
    return order


def return_type(cx: FnCtxt, node: ast.FunctionDef, name: str) -> Type:
    asynchronous = is_coroutine(node)
    iterator = AsyncIterT if asynchronous else IterT
    if node.returns is None:
        if yields(node):
            ends = not asynchronous and not all(map(is_none, values_returned(node)))
            return IterT(name, INFERRED, INFERRED) if ends else iterator(name, INFERRED)
        return CoroT(name, INFERRED) if asynchronous else INFERRED
    item = iterated_type(unquoted(node.returns), asynchronous)
    if item is None or (asynchronous and not yields(node)):
        ret = known_type(cx, node, partial(result_type, cx, node.returns))
        return iterator(name, ret) if yields(node) else CoroT(name, ret) if asynchronous else ret
    t = known_type(cx, node, partial(resolve, cx, item, allow_none=True))
    if t == NONE:
        kind = "AsyncIterator" if asynchronous else "Iterator"
        raise error_at(item, Code.INVALID_GENERATOR, f"`{name}` yields values; an `{kind}[None]` yields nothing")
    given = None if asynchronous else result_part(unquoted(node.returns))
    result = NONE if given is None else known_type(cx, node, partial(result_type, cx, given))
    return AsyncIterT(name, t) if asynchronous else IterT(name, t, result)


def method_signatures(cx: FnCtxt, node: ast.ClassDef) -> None:
    fields = cx.classes[node.name].fields
    for item in node.body:
        if not isinstance(item, ast.FunctionDef):
            continue
        if item.name in fields:
            raise field_conflict(item, node.name)
        if f"{node.name}.{item.name}" in cx.funcs:
            raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has a method `{item.name}`")
        func = signature(cx, item, node.name)
        if item.name in SPECIAL and node.name not in cx.generic_classes:
            special_signature(cx, func, item)


def special_signature(cx: FnCtxt, func: Func, node: ast.FunctionDef) -> None:
    name, special = node.name, SPECIAL[node.name]
    for param in [] if name in CHANGING else func.params:
        if param.mode is not Mode.READ:
            raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"`{name}` takes `{param.name}` as read only")
    if special.result is not None and func.ret not in (special.result, LOST):
        raise error_at(
            node.returns or node,
            Code.INVALID_RETURN_TYPE,
            f"`{name}` returns {show(special.result)}, as CPython requires",
        )
    if special.takes is not None and func.params[1].type not in (special.takes, LOST):
        param, taken = node.args.args[1], show(special.takes)
        raise error_at(
            param,
            Code.INVALID_CLASS_DEFINITION,
            f"`{name}` takes {taken}, as CPython calls it",
            Fix(f"annotate it as `{taken}`", Applicability.SAFE, (replaced(param.annotation or param, taken),)),
        )
    other = func.params[1].type if special.same_class and not unresolved(func) else None
    other = None if other == LOST else other
    owners = lineage(cx, func.owner) if func.owner is not None else []
    if isinstance(other, DynT) and func.owner is not None:
        cx.boxings.add((func.owner, other.name))
    if other is not None and not (isinstance(other, ClassT | DynT) and other.name in owners):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            f"`{name}` takes another `{func.owner}`, as typethon compares and orders objects of one class",
            help_only("annotate the parameter with the class itself, or `Self` in a class others inherit from"),
        )


def field_conflict(item: ast.FunctionDef, owner: str) -> CompileError:
    return error_at(
        item,
        Code.NAME_CONFLICT,
        f"`{item.name}` is already a field of `{owner}`",
        help_only("choose another method name"),
    )


def signature(
    cx: FnCtxt,
    node: ast.FunctionDef,
    owner: str | None = None,
    captured: tuple[Type, ...] = (),
    made: Instance | None = None,
) -> Func:
    name = node.name if owner is None else f"{owner}.{node.name}"
    if owner is None and (name in cx.reserved or name in cx.classes or name in cx.funcs):
        raise already_named(node, name, "function", free_of_definition(cx, node, name))
    outer, given, receiver = cx.type_args, cx.given, cx.self_type
    cx.self_type = receiver if owner is None else cx.libraries.object_type(owner)
    free = set(cx.type_vars) - set(cx.class_args.get(owner or "", {}))
    generic = name not in cx.lifted and is_generic(node, free)
    if made is not None:
        cx.type_args, cx.given = made.type_args, made.given
    else:
        cx.type_args, cx.given = type_parameters(cx, node, free) if generic else dict(outer), {}
    try:
        lends = lends_result(node)
        func = Func(name, [], return_type(cx, node, name), node, owner=owner, decorator=method_decorator(node))
        if func.ret == INFERRED and owner is not None and node.name in SPECIAL:
            func.ret = SPECIAL[node.name].result or INFERRED
        func.type_args = cx.type_args
        func.borrows = lends and written_borrow(cx, func, node)
        func.lends = func.borrows
        func.lendable = node.name not in KEPT and can_lend(cx, func)
        if generic:
            func.patterns = written_patterns(node, free)
        return signed(cx, func, node, captured)
    finally:
        cx.type_args, cx.given, cx.self_type = outer, given, receiver


def written_patterns(node: ast.FunctionDef, free: set[str]) -> dict[str, ast.expr]:
    found = {
        arg.arg: written_contract(arg.annotation)[1]
        for arg in [*node.args.args, *node.args.kwonlyargs]
        if arg.annotation is not None and type_names(arg.annotation) & free.union(ABSTRACT)
    }
    packs = ((node.args.vararg, packed_items), (node.args.kwarg, packed_keywords))
    return found | {
        arg.arg: made(arg.annotation)
        for arg, made in packs
        if arg is not None and arg.annotation is not None and type_names(arg.annotation) & free
    }


def packed_items(ann: ast.expr) -> ast.expr:
    items = tuple_of([ann, placed(ast.Constant(...), ann)], ann)
    return placed(ast.Subscript(loaded("tuple", ann), items, ast.Load()), ann)


def packed_keywords(ann: ast.expr) -> ast.expr:
    entry = tuple_of([loaded("str", ann), ann], ann)
    return placed(ast.Subscript(loaded("dict", ann), entry, ast.Load()), ann)


def written_borrow(cx: FnCtxt, func: Func, node: ast.FunctionDef) -> bool:
    if func.returned == NONE or immutable(func.returned):
        return False
    where, name = node.returns or node, shown_name(func.name)
    if func.generator or isinstance(func.ret, AsyncIterT):
        message = f"the iterator `{name}` gives already borrows what `{name}` reads"
        raise error_at(where, Code.INVALID_GENERATOR, message, help_only("leave out `borrow[...]`"))
    if not can_lend(cx, func):
        message = f"Python calls `{name}`, and it cannot hold a borrow"
        raise error_at(where, Code.INVALID_EXPORT, message, help_only(KEPT_FROM_PYTHON))
    return True


def concrete_parameters(cx: FnCtxt, node: ast.FunctionDef) -> Fix:
    written = [arg.annotation for arg in own_parameters(node.args)]
    fixes = [concrete_fix(cx, ann) for ann in written if isinstance(ann, ast.Subscript) and abstract_name(ann)]
    if not fixes or not all(fix.edits for fix in fixes):
        return help_only("list the type variable in `Generic[...]` of the class, or take a `list`")
    said = " and ".join(dict.fromkeys(fix.message.removeprefix("write ") for fix in fixes))
    return Fix(f"take {said}", Applicability.UNSAFE, tuple(e for fix in fixes for e in fix.edits))


def type_parameters(cx: FnCtxt, node: ast.FunctionDef, free: set[str]) -> dict[str, Type]:
    if node.name == "__init__":
        raise error_at(
            node,
            Code.INVALID_GENERIC,
            "`__init__` cannot take a type variable or an abstract collection, as each field has one type",
            concrete_parameters(cx, node),
        )
    used = set().union(*(type_names(arg.annotation) for arg in own_parameters(node.args)))
    missing = sorted(type_names(node.returns) & free - used)
    if missing:
        raise error_at(
            node.returns or node,
            Code.INVALID_GENERIC,
            f"`{missing[0]}` appears only in the return type, so no argument says what it is",
            help_only(f"take a parameter of a type that uses `{missing[0]}`"),
        )
    return cx.type_args | {tv: ParamT(tv) for tv in sorted(used & free)}


def signed(cx: FnCtxt, func: Func, node: ast.FunctionDef, captured: tuple[Type, ...]) -> Func:
    a = node.args
    defaults: list[ast.expr | None] = [None] * (len(a.args) - len(a.defaults))
    for i, (arg, default) in enumerate(zip(a.args, [*defaults, *a.defaults], strict=True)):
        if i < len(captured):
            add_param(cx, func, arg, Param(arg.arg, captured[i], captured_mode(cx, func, arg.arg), captured=True))
        else:
            parameter(cx, func, arg, default, ParamKind.POSITIONAL)
    if a.vararg is not None:
        parameter(cx, func, a.vararg, None, ParamKind.PACKED)
    for arg, default in zip(a.kwonlyargs, a.kw_defaults, strict=True):
        parameter(cx, func, arg, default, ParamKind.KEYWORD)
    if a.kwarg is not None:
        parameter(cx, func, a.kwarg, None, ParamKind.KWARGS)
    cx.funcs[func.name] = func
    return func


def captured_mode(cx: FnCtxt, func: Func, name: str) -> Mode:
    if isinstance(func.ret, AsyncIterT):
        return Mode.OWN
    lifted = cx.lifted.get(func.name)
    return Mode.INOUT if lifted is not None and name in lifted.changes else Mode.READ


def check_contract(arg: ast.arg, ann: ast.expr | None, mode: Mode, kind: ParamKind) -> None:
    if mode is not Mode.READ:
        if kind is ParamKind.PACKED:
            raise error_at(
                arg.annotation or arg,
                Code.INVALID_INOUT,
                f"`*{arg.arg}` is a new tuple of the extra arguments; it is not `inout` or `own`",
            )
        if kind is ParamKind.KWARGS:
            raise error_at(
                arg.annotation or arg,
                Code.INVALID_INOUT,
                f"`**{arg.arg}` is a new dict of the extra keywords; it is not `inout` or `own`",
            )
        if is_callable(ann) and mode is Mode.INOUT:
            raise error_at(ann, Code.LENT_FUNCTION, "a function value is never changed; it is not `inout`")


def packed_type(t: Type, kind: ParamKind) -> Type:
    if t == LOST or kind not in (ParamKind.PACKED, ParamKind.KWARGS):
        return t
    held = held_function(t)
    return VarTupleT(held) if kind is ParamKind.PACKED else DictT(STR, held)


def parameter(cx: FnCtxt, func: Func, arg: ast.arg, default: ast.expr | None, kind: ParamKind) -> None:
    written, ann = written_contract(arg.annotation) if arg.annotation is not None else (None, None)
    mode = Mode.READ if written is None else Mode(written)
    check_contract(arg, ann, mode, kind)
    abstract = abstract_name(ann)
    if isinstance(ann, ast.Subscript) and abstract is not None:
        if mode is not Mode.READ:
            raise error_at(
                ann, Code.INVALID_GENERIC, f"a `{abstract}` parameter is read-only; it is not `{mode.value}`"
            )
        tupled = isinstance(default, ast.Tuple)
        t = known_type(cx, func.node, partial(abstract_type, cx, func, arg, ann, "Sequence" if tupled else abstract))
    elif is_callable(ann):
        t = known_type(cx, func.node, partial(parameter_function, cx, func, arg, ann, mode))
    else:
        t = unwritten(cx, func, arg) if ann is None else known_type(cx, func.node, partial(resolve, cx, ann))
    assert t is not None
    if func.receiver and not func.params and t not in (cx.self_type, LOST):
        raise error_at(
            arg,
            Code.INVALID_TYPE_FORM,
            f"`self` is a `{func.owner}`",
            Fix("annotate it as `Self`", Applicability.SAFE, (replaced(ann, "Self"),), (("typing", "Self"),))
            if ann and func.owner
            else None,
        )
    if default is not None and mode == Mode.INOUT and not gives_stream(default):
        message = "an `inout` parameter has no default; it changes the caller's variable"
        raise error_at(default, Code.INVALID_INOUT, message)
    t = absent_by_default(cx, func.node, arg.annotation and ann, default, t)
    t = packed_type(t, kind)
    keywords = kind is ParamKind.KWARGS
    taken = Mode.OWN if keywords else mode
    value = default
    if default is not None and arg.arg not in cx.given:
        value = parameter_default(cx, func, arg.arg, default, (t, mode))
    only = bool(vars(arg).get("positional_only"))
    param = Param(arg.arg, t, taken, value, kind, only=only)
    add_param(cx, func, arg, param)


def parameter_default(cx: FnCtxt, func: Func, name: str, default: ast.expr, taken: tuple[Type, Mode]) -> ast.expr:
    t, mode = taken
    displayed = empty_table(default) or (mode is Mode.OWN and isinstance(default, ast.List | ast.Dict | ast.Set))
    held = mode is Mode.OWN and named(default, cx.module.values) and t not in (PENDING, LOST) and not immutable(t)
    return new_at_each_call(func, default, mode) if displayed or held else default_of(cx, func.name, default, t, name)


def absent_by_default(cx: FnCtxt, node: ast.AST, written: ast.expr | None, default: ast.expr | None, t: Type) -> Type:
    if written is None or default is None or not is_none(default):
        return t
    if isinstance(t, OptT) or t in (JSONV, NONE, PENDING, LOST):
        return t
    text = with_none(written)
    fix = Fix(f"write `{text}`", Applicability.SAFE, (replaced(written, text),))
    cx.errors.record_signature(needs_optional(default, fix), node)
    return OptT(t)


def unwritten(cx: FnCtxt, func: Func, arg: ast.arg) -> Type | None:
    if func.receiver and not func.params:
        return cx.self_type
    return PENDING


def parameter_function(cx: FnCtxt, func: Func, arg: ast.arg, ann: ast.Subscript, mode: Mode) -> FnT | BoxFnT:
    sig = callable_type(cx, ann)
    owned = mode is Mode.OWN
    return BoxFnT(may_return(sig)) if owned else sig


def new_at_each_call(func: Func, default: ast.expr, mode: Mode) -> ast.expr:
    if mode is Mode.READ and not lends_result(func.node):
        return default
    does = "lends" if mode is Mode.READ else "keeps"
    raise error_at(
        default,
        Code.INVALID_CONSTANT,
        f"CPython makes this value once and every call shares it, so a function that {does} it has no such default",
        help_only("take the value from each caller, or `None` as the default and make the value in the function"),
    )


def gives_function(cx: FnCtxt, default: ast.expr) -> bool:
    of_library = cx.libraries.gives_function(dotted_name(default) or "", cx.module.brought)
    return of_library or named(default, {*cx.module.definitions(), *BUILTINS})


def passed_function(cx: FnCtxt, owner: str, default: ast.expr) -> ast.expr:
    if cx.module.executable or not exported(cx, owner):
        return default
    shown = source_text(default)
    message = f"`{owner}` is exported and cannot default to the function `{shown}`, which Python callers cannot pass"
    raise error_at(default, Code.INVALID_CONSTANT, message, help_only("take `None` as the default and test for it"))


def exported(cx: FnCtxt, owner: str) -> bool:
    exports = cx.module.exports
    return public(owner) and (exports is None or owner in exports)


def shared_field(cx: FnCtxt, owner: str, default: ast.Name) -> CompileError:
    made = cx.errors.shown.get(default.id)
    message = f"every `{owner}` would share the one `{default.id}`, and CPython rejects a list, dict or set here"
    new = f"{default.id}.copy()" if made is None else made
    advice = help_only(f"write `field(default_factory=lambda: {new})`")
    return error_at(default, Code.INVALID_CONSTANT, message, advice)


def kept_from_callers(cx: FnCtxt, owner: str, default: ast.expr) -> ast.expr:
    if cx.module.executable or not exported(cx, owner):
        return default
    message = f"`{owner}` is exported and cannot default to the module-level value `{source_text(default)}`, which "
    message += "Python callers cannot pass"
    advice = help_only(f"list in `__all__` only what Python calls, without `{owner}`")
    raise error_at(default, Code.INVALID_CONSTANT, message, advice)


def constant_of(made: ast.expr | None, t: Type) -> ast.expr | None:
    held = present(t) or t
    member = made.func if isinstance(made, ast.Call) and not made.args and not made.keywords else made
    if not isinstance(held, OpaqueT) or not isinstance(member, ast.Attribute):
        return None
    owner = dotted_name(member.value) or ""
    return part_of(loaded(show(held), member), member.attr, member) if owner.endswith(show(held)) else None


def made_of_constants(cx: FnCtxt, default: ast.expr, t: Type) -> bool:
    made = assigned_value(cx.module.values[default.id]) if isinstance(default, ast.Name) else None
    constant = constant_of(made, t)
    if constant is not None:
        vars(default)[MADE_FROM] = constant
        return True
    if not isinstance(made, ast.Call) or not named(made.func, [show(m) for m in members_of(present(t) or t)]):
        return False
    if not all(is_literal(a) for a in (*made.args, *(kw.value for kw in made.keywords))):
        return False
    vars(default)[MADE_FROM] = copied(made)
    return True


def default_of(cx: FnCtxt, owner: str, default: ast.expr, t: Type, name: str) -> ast.expr:
    if isinstance(default, Factory):
        return default.value
    if t in (PENDING, LOST):
        return default
    if isinstance(present(t), FnT | BoxFnT) and gives_function(cx, default):
        return passed_function(cx, owner, default)
    if gives_stream(default):
        return kept_from_callers(cx, owner, default)
    if not named(default, cx.module.values):
        return constant_value(cx, default, t, name)
    if owner in cx.classes and not immutable(t):
        raise shared_field(cx, owner, default)
    free = immutable(t) and (owner not in cx.classes or made_of_constants(cx, default, t))
    return default if free else kept_from_callers(cx, owner, default)


def add_param(cx: FnCtxt, func: Func, arg: ast.arg, param: Param) -> None:
    if (
        (func.generator or func.coroutine)
        and param.mode is Mode.READ
        and param.name not in func.patterns
        and immutable(param.type)
        and not is_copy(param.type)
    ):
        param.mode = Mode.OWN
    func.params.append(param)
    borrowed = param.captured and param.mode is Mode.READ
    declare(cx, func, arg, Kind.CAPTURE if borrowed else MODE_KIND[param.mode], param.type)

import ast
from dataclasses import dataclass
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    Note,
    error_at,
    help_only,
    inside_library,
    replaced,
    span_of,
)
from typethon.lowering.iterables import loop_only, require_unread
from typethon.lowering.lower import lower_function
from typethon.middle.callables import callable_of, future_of_call, value_result
from typethon.middle.library import MAPPING, MAYBE, SAME_CLASS, sibling_name
from typethon.middle.program import Func, FunctionValue, Param, ParamKind
from typethon.middle.types import (
    BOOL,
    BYTES,
    INFERRED,
    INT,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    components,
    immutable,
    item_type,
    may_return,
    parts_of,
    refined_slot,
    required_type,
    sequenced,
    show,
)
from typethon.resolve.resolve import defined_before, inline_defaults
from typethon.syntax.annotation_parts import awaited_part, generic_name, subscripts, type_names, union_parts, unquoted
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import called_name, calls_builtin, is_method
from typethon.syntax.comprehensions import items_written
from typethon.syntax.contracts import contract_of
from typethon.syntax.expressions import dotted_name, is_none, named, string_literal
from typethon.syntax.new_nodes import called
from typethon.syntax.walk import children, copied, walk
from typethon.typeck.annotations import callable_type, given_none, pair, resolve, varying
from typethon.typeck.arguments import arity, bind_call, called_result, names_of, passed_mode
from typethon.typeck.collect import Instance, abstract_name, signature
from typethon.typeck.dispatch import callback_fix, stand_in
from typethon.typeck.distinct import kept_apart, require_fit
from typethon.typeck.function_values import defined, lambda_return, require_concrete_function, signature_of
from typethon.typeck.instances import DEPTH, bind_type_var, contains, resolve_copies, unfit_argument
from typethon.typeck.iteration import dict_view, listed_argument, listed_over, walked
from typethon.typeck.library_objects import held_by_library
from typethon.typeck.lineage import of_library, parameter_mark, seen_as, template_of
from typethon.typeck.method_values import function_from, plan_of
from typethon.typeck.narrowing import narrowed_type
from typethon.typeck.places import variable_place
from typethon.typeck.refinements import Given, admits, is_written, settle
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import known_missing, require_settled, visible
from typethon.validate.annotation_names import is_callable
from typethon.validate.builtin_names import BUILTINS
from typethon.validate.type_names import ABSTRACT, BY_INDEX

CONSUMERS = ("sorted", "set", "frozenset", "sum", "min", "max", "any", "all", "enumerate", "zip")
SIGNATURE = "a `Callable` lists its parameter types and its return type"
SCANNED: dict[Type, Type] = {STR: STR, BYTES: INT}
PACKS = {ParamKind.PACKED: 0, ParamKind.KWARGS: 1}
CONTAINERS = {"list": ListT, "set": SetT, "frozenset": FrozenSetT}
KNOWN_FUNCTION = 1


def shown_args(types: dict[str, Type]) -> str:
    return ", ".join(map(show, types.values()))


def consumed(parent: ast.AST, node: ast.Name) -> bool:
    if isinstance(parent, ast.For | ast.comprehension):
        return parent.iter is node
    if not isinstance(parent, ast.Call):
        return False
    if is_method(parent, "join"):
        return parent.args[:1] == [node]
    if called_name(parent) not in BUILTINS and node in (*parent.args, *(kw.value for kw in parent.keywords)):
        return True
    return named(parent.func, ("zip",)) or (named(parent.func, CONSUMERS) and parent.args[:1] == [node])


def given_arguments(cx: FnCtxt, e: ast.Call, params: list[Param], name: str, names: tuple[str, str]) -> list[ast.expr]:
    what = f"`{name}`"
    given = bind_call(cx, e, params, what, names)
    arity(e, given, len(params), what)
    return given


@dataclass(frozen=True)
class GenericCall:
    what: str
    patterns: dict[str, ast.expr]
    bound: dict[str, Type]
    got: dict[str, Type]


def unread_receiver(e: ast.Call, generic: Func, given: list[ast.expr]) -> None:
    if not isinstance(e.func, ast.Attribute) or not (of_library(generic) and generic.receiver):
        return
    for a in given if generic.params[0].mode is Mode.INOUT else ():
        require_unread(e.func.value, a)


def call_generic(cx: FnCtxt, e: ast.Call, generic: Func, params: list[Param]) -> Type:
    what = f"`{generic.name}`"
    given = given_arguments(cx, e, params, generic.name, names_of(cx, generic))
    unread_receiver(e, generic, given)
    got: dict[str, Type] = {}
    generic, done = sibling_chosen(cx, e, generic, params, got)
    if done is not None:
        return done
    call = GenericCall(what, generic.patterns, dict(cx.class_args.get(generic.owner or "", {})), got)
    given[:] = [a if p.name in got else items_read(cx, generic, a, p) for a, p in zip(given, params, strict=True)]
    pairs = list(zip(given, params, strict=True))
    first = bind_arguments(cx, call, pairs)
    types = {p.name: instance_type(cx, call, a, p) for a, p in pairs}
    for a, p in pairs:
        want = types[p.name]
        if (p.name in first or got[p.name] != want) and passed_as(cx, a, got[p.name], want, p) not in (want, NONE):
            raise unfit_argument(want, got[p.name], a)
    func = instantiate(cx, generic, call.bound, types, e)
    taken = {p.name: p for p in func.params}
    for a, p in ((a, taken[p.name]) for a, p in pairs):
        if p.mode is Mode.OWN and cx.uses.get(a) is Mode.READ and immutable(p.type):
            cx.uses[a] = Mode.OWN
    return called_result(cx, e, func)


def bind_arguments(cx: FnCtxt, call: GenericCall, pairs: list[tuple[ast.expr, Param]]) -> set[str]:
    fixed = dict(call.bound)
    turns = sorted((binding_turn(cx, call.patterns, a, p), i) for i, (a, p) in enumerate(pairs))
    first = [pairs[i] for turn, i in turns if turn <= KNOWN_FUNCTION]
    flows = {p.name: flow for a, p in first if (flow := binding(cx, call, a, p)) is not None}
    settle(cx.types, list(flows.values()), call.bound)
    call.bound.update(fixed)
    for a, p in (pairs[i] for turn, i in turns if turn >= KNOWN_FUNCTION):
        call.got[p.name] = later_argument(cx, call, a, p)
    return set(flows)


def binding_turn(cx: FnCtxt, patterns: dict[str, ast.expr], a: ast.expr, p: Param) -> int:
    pattern = patterns.get(p.name)
    if pattern is None:
        return 0
    if p.kind in PACKS or (isinstance(a, ast.List) and not a.elts):
        return 2
    if not waits(cx, a, pattern):
        return 0
    return KNOWN_FUNCTION if known_signature(cx, a) is not None else 3


def waits(cx: FnCtxt, a: ast.expr, pattern: ast.expr) -> bool:
    if isinstance(a, FunctionValue):
        return True
    return callable_part(pattern) is not None and (known_signature(cx, a) is not None or plan_of(cx, a) is not None)


def binding(cx: FnCtxt, call: GenericCall, a: ast.expr, p: Param) -> Given | None:
    pattern = call.patterns.get(p.name)
    if pattern is None:
        call.got[p.name] = argument(cx, a, p.type, p, call.what)
        return None
    if waits(cx, a, pattern):
        ann, known = callable_part(pattern), known_signature(cx, a)
        if ann is None or known is None:
            return None
        flow = Given(a, known, False, partial(unify_callable, cx, ann, known, at=a))
    else:
        got = call.got[p.name] if p.name in call.got else pattern_argument(cx, a, pattern, p, call.bound)
        call.got[p.name] = got
        written = abstract_name(pattern) is None and is_written(a)
        flow = Given(a, got, written, partial(unify, cx, pattern, based(cx, pattern, got), at=a))
    flow.bind(call.bound)
    return flow


def based(cx: FnCtxt, pattern: ast.expr, got: Type) -> Type:
    part = sole_part(pattern)
    return seen_as(cx, got, None if part is None else generic_name(part))


def later_argument(cx: FnCtxt, call: GenericCall, a: ast.expr, p: Param) -> Type:
    if p.kind in PACKS:
        return packed_argument(cx, call, a, p)
    pattern = call.patterns[p.name]
    if waits(cx, a, pattern):
        return function_argument(cx, a, p, pattern, call.bound)
    binding(cx, call, a, p)
    return call.got[p.name]


def passed_as(cx: FnCtxt, a: ast.expr, got: Type, want: Type, p: Param) -> Type:
    slot = want if got == want else required_type(want)
    refined = got == slot and show(got) != show(slot) and is_written(a) and not inside_library(a)
    if refined or (got != want and (is_none(a) or isinstance(a, ast.IfExp))):
        return lent_argument(cx, a, want, p)
    if not inside_library(a):
        kept_apart(cx, a, got, want)
        require_fit(cx, a, got if p.mode is Mode.INOUT else refined_slot(a, got, want), want, p.mode)
    return want if got == want else cx.enter.coerce(cx, a, stand_in(cx, a, got, want, p.mode), want, p.mode)


def packed_argument(cx: FnCtxt, call: GenericCall, a: ast.expr, p: Param) -> Type:
    pattern = call.patterns[p.name]
    assert isinstance(pattern, ast.Subscript)
    item = subscripts(pattern)[PACKS[p.kind]]
    for value, spread in packed_parts(a):
        if not unbound(cx, item, call.bound) or says_nothing(value):
            continue
        t = cx.enter.expr(cx, value, None, p.mode if value is a else Mode.READ if spread else Mode.OWN)
        part = spread_item(t, p) if spread else t
        if part is not None:
            unify(cx, item, part, call.bound, value)
    return argument(cx, a, substituted(cx, pattern, call.bound, a), p, call.what)


def packed_parts(a: ast.expr) -> list[tuple[ast.expr, bool]]:
    if isinstance(a, ast.Dict):
        return [(value, key is None) for key, value in zip(a.keys, a.values, strict=True)]
    if isinstance(a, ast.Tuple):
        return [(e.value, True) if isinstance(e, ast.Starred) else (e, False) for e in a.elts]
    return [(a, True)]


def says_nothing(value: ast.expr) -> bool:
    empty = isinstance(value, ast.List | ast.Tuple) and not value.elts
    return empty or is_none(value) or (isinstance(value, ast.Dict) and not value.keys)


def spread_item(t: Type, p: Param) -> Type | None:
    if p.kind is ParamKind.KWARGS:
        return t.value if isinstance(t, DictT) else None
    return next(iter(t.elems), None) if type(t) is TupleT else item_type(t)


def collected(cx: FnCtxt, generic: Func, a: ast.expr) -> ast.expr:
    name = cx.errors.shown.get(generic.name, generic.node.name)
    if isinstance(a, ast.GeneratorExp) and not cx.libraries.gathers(generic.name):
        return a
    a = listed_argument(cx, a, name)
    if isinstance(a, ast.List | ast.ListComp):
        return a
    held = held_by_library(cx, a)
    if held is not a and isinstance(variable_place(cx, held), ListT):
        return held
    cx.pinned.add(a)
    t = cx.enter.expr(cx, a, None, Mode.READ)
    kept = isinstance(t, ListT) or (isinstance(t, IterT) and not cx.libraries.gathers(generic.name))
    return a if kept else listed_over(cx, a, t, name)


def floats_given(given: ast.expr) -> Fix:
    each = given.elt if isinstance(given, ast.ListComp | ast.GeneratorExp) else given
    text = f"[float(x) for x in {source_text(given)}]" if each is given else f"float({source_text(each)})"
    return Fix(f"give it floats: `{text}`", Applicability.UNSAFE, (replaced(each, text),))


def as_floats(cx: FnCtxt, generic: Func, a: ast.expr, given: ast.expr) -> ast.expr:
    cx.pinned.add(a)
    got = cx.enter.expr(cx, a, None, Mode.READ)
    if not isinstance(got, ListT) or got.elem not in (INT, BOOL):
        return a
    told = cx.libraries.whole_of(generic.name)
    if told is not None:
        raise error_at(given, Code.INVALID_ARGUMENT_TYPE, told, floats_given(given))
    each = listed_over(cx, a, got, generic.node.name)
    each.elt = called("float", [each.elt], a)
    return each


def sequence_listed(cx: FnCtxt, a: ast.expr, name: str) -> ast.expr:
    if calls_builtin(a, "range"):
        return listed_argument(cx, a, name)
    if string_literal(a) is None and variable_place(cx, a) != STR:
        return a
    cx.pinned.add(a)
    return listed_over(cx, a, cx.enter.expr(cx, a, None, Mode.READ), name)


def items_read(cx: FnCtxt, generic: Func, a: ast.expr, p: Param) -> ast.expr:
    pattern = generic.patterns.get(p.name)
    if pattern is not None and waits(cx, a, pattern):
        return a
    if of_library(generic) and walked(cx, a, variable_place(cx, a)) is not None:
        return listed_argument(cx, a, cx.errors.shown.get(generic.name, generic.node.name))
    kind = abstract_name(pattern)
    listed = kind == "Sequence" or (isinstance(pattern, ast.Subscript) and generic_name(pattern) == "list")
    if listed and p.mode is Mode.READ and of_library(generic):
        a = sequence_listed(cx, a, cx.errors.shown.get(generic.name, generic.node.name))
    if kind == "Collection":
        given, a = a, collected(cx, generic, a)
        assert isinstance(pattern, ast.Subscript)
        return as_floats(cx, generic, a, given) if named(subscripts(pattern)[0], ("float",)) else a
    if kind != "Iterable" and (kind != "Sequence" or generic.name not in cx.errors.shown):
        return a
    if kind == "Iterable" and (of_library(generic) or calls_builtin(a, "range") or dict_view(cx, a) is not None):
        a = listed_argument(cx, a, cx.errors.shown.get(generic.name, generic.node.name))
    held = held_by_library(cx, a)
    return a if held is a or (kind == "Sequence" and not isinstance(variable_place(cx, held), ListT)) else held


def sibling_chosen(
    cx: FnCtxt, e: ast.Call, generic: Func, params: list[Param], got: dict[str, Type]
) -> tuple[Func, Type | None]:
    given = cx.arguments.get(e, e.args)
    siblings = {t: cx.funcs.get(sibling_name(generic.name, t)) for t in (MAPPING, SAME_CLASS, MAYBE)}
    pattern = generic.patterns.get(params[0].name) if params else None
    if not any(siblings.values()) or pattern is None or isinstance(given[0], FunctionValue):
        return generic, None
    if loop_only(given[0]):
        given[0] = listed_argument(cx, given[0], cx.errors.shown.get(generic.name, generic.node.name))
    given[0] = items_written(given[0]) if of_library(generic) else given[0]
    first = pattern_argument(cx, given[0], pattern, params[0], {})
    if siblings[MAPPING] is not None and not of_same_class(cx, generic, first):
        held = held_by_library(cx, given[0])
        if held is not given[0] and isinstance(variable_place(cx, held), DictT):
            given[0], first = held, pattern_argument(cx, held, pattern, params[0], {})
    got[params[0].name] = first
    variant = siblings[MAPPING] if isinstance(first, DictT) else siblings[MAYBE] if isinstance(first, OptT) else None
    if of_same_class(cx, generic, first):
        variant = siblings[SAME_CLASS]
    if variant is None or variant.patterns:
        return variant or generic, None
    wanted = variant.params[len(variant.params) - len(params)].type
    if len(params) != 1 or first != wanted:
        raise unfit_argument(wanted, first, given[0])
    return variant, called_result(cx, e, variant)


def of_same_class(cx: FnCtxt, generic: Func, got: Type) -> bool:
    if not isinstance(got, ClassT | DynT):
        return False
    made = template_of(cx, generic.ret)
    return got.name == generic.owner or (made is not None and template_of(cx, got) == made)


def pattern_argument(cx: FnCtxt, a: ast.expr, pattern: ast.expr, p: Param, bound: dict[str, Type]) -> Type:
    if given_none(cx, a):
        return NONE
    got = lent_argument(cx, a, listed(cx, a, pattern, bound), p)
    if abstract_name(pattern) not in ABSTRACT:
        return got
    if isinstance(a, ast.Tuple) and isinstance(got, TupleT) and got.elems and len(set(got.elems)) == 1:
        return lent_argument(cx, a, VarTupleT(item_slot(cx, a, pattern, bound) or got.elems[0]), p)
    slot = item_slot(cx, a, pattern, bound) if isinstance(a, ast.Set) else None
    return got if slot is None else lent_argument(cx, a, SetT(slot), p)


def item_slot(cx: FnCtxt, a: ast.Tuple | ast.Set, pattern: ast.expr, bound: dict[str, Type]) -> Type | None:
    ann = unquoted(pattern)
    if not isinstance(ann, ast.Subscript) or unbound(cx, ann, bound) or any(isinstance(e, ast.Starred) for e in a.elts):
        return None
    item = substituted(cx, subscripts(ann)[0], bound, a)
    return item if all(cx.types[e] == item and admits(cx.types, item, e) for e in a.elts) else None


def listed(cx: FnCtxt, a: ast.expr, pattern: ast.expr, bound: dict[str, Type]) -> Type | None:
    ann = unquoted(pattern)
    empty = isinstance(a, ast.Tuple) and not a.elts
    if not (isinstance(a, ast.List) or empty) or abstract_name(pattern) not in ABSTRACT or unbound(cx, ann, bound):
        return None
    if not isinstance(ann, ast.Subscript):
        return None
    item = substituted(cx, subscripts(ann)[0], bound, a)
    return VarTupleT(item) if empty else ListT(item)


def lent_argument(cx: FnCtxt, a: ast.expr, t: Type | None, p: Param) -> Type:
    return cx.enter.expr(cx, a, t, passed_mode(cx, a, p))


def argument(cx: FnCtxt, a: ast.expr, t: Type, p: Param, what: str) -> Type:
    got = lent_argument(cx, a, t, p)
    if got != t:
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of {what} must be {show(t)}, got {show(got)}")
    return got


def is_lambda(cx: FnCtxt, a: ast.expr) -> bool:
    return isinstance(a, FunctionValue) and a.func in cx.lifted and cx.lifted[a.func].lam


def sole_part(pattern: ast.expr) -> ast.expr | None:
    ann = unquoted(pattern)
    parts = union_parts(ann) or (
        subscripts(ann) if isinstance(ann, ast.Subscript) and generic_name(ann) == "Optional" else [ann]
    )
    rest = [part for part in map(unquoted, parts) if not is_none(part)]
    return rest[0] if len(rest) == 1 else None


def callable_part(pattern: ast.expr) -> ast.Subscript | None:
    part = sole_part(pattern)
    return part if part is not None and is_callable(part) else None


def known_signature(cx: FnCtxt, a: ast.expr) -> FnT | None:
    if isinstance(a, ast.Name):
        var = visible(cx, a)
        return None if var is None else signature_of(narrowed_type(cx, a, var.type))
    if not isinstance(a, FunctionValue) or is_lambda(cx, a):
        return None
    known_missing(cx, a.func)
    func = defined(cx, a.func, a.captures) if a.func in cx.lifted else cx.funcs[a.func]
    require_settled(cx, func, a)
    require_concrete_function(a, func)
    own = func.params[len(a.captures) :]
    return callable_of([(p.type, p.mode) for p in own if p.kind is ParamKind.POSITIONAL], value_result(func.ret))


def function_argument(cx: FnCtxt, a: ast.expr, p: Param, pattern: ast.expr, bound: dict[str, Type]) -> Type:
    ann = callable_part(pattern)
    if ann is None:
        bound_to = cx.bounds.get(pattern.id) if isinstance(pattern, ast.Name) else None
        message = f"`{p.name}` does not take a function"
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message, callback_fix(cx, bound_to))
    bind_result(cx, a, ann, bound)
    expected = taken_type(cx, pattern, p, bound, a)
    got = lent_argument(cx, a, expected, p)
    if got != expected:
        raise error_at(
            a, Code.INVALID_ARGUMENT_TYPE, f"`{source_text(a)}` is {show(got)}, but `{p.name}` takes {show(expected)}"
        )
    return got


def bind_result(cx: FnCtxt, a: ast.expr, ann: ast.Subscript, bound: dict[str, Type]) -> None:
    params, ret = pair(ann, SIGNATURE)
    if known_signature(cx, a) is None and isinstance(params, ast.List) and unbound(cx, ret, bound):
        taken = [contract_of(unquoted(part)) for part in params.elts]
        given = [(substituted(cx, part, bound, a), Mode(mode or Mode.READ.value)) for mode, part in taken]
        open_result = INFERRED if awaited_part(ret) is None else future_of_call(INFERRED)
        unify(cx, ret, result_given(cx, a, callable_of(given, open_result)), bound, a)


def result_given(cx: FnCtxt, a: ast.expr, given: FnT) -> Type:
    if isinstance(a, FunctionValue):
        return lambda_return(cx, a, given)
    made = function_from(cx, a, given, Mode.READ)
    if not isinstance(made, ClosureT) or made.sig.ret in (INFERRED, future_of_call(INFERRED)):
        raise CompileError()
    return made.sig.ret


def unify_callable(cx: FnCtxt, ann: ast.Subscript, got: FnT, bound: dict[str, Type], at: ast.expr) -> None:
    params, ret = pair(ann, SIGNATURE)
    taken = params.elts if isinstance(params, ast.List) else []
    parts = [contract_of(unquoted(part))[1] for part in taken]
    for part, t in [*zip(parts, got.params, strict=False), (ret, got.ret)]:
        if type_names(part) & set(cx.type_vars):
            unify(cx, part, t, bound, at)


def unify(cx: FnCtxt, pattern: ast.expr, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
    ann = unquoted(pattern)
    if isinstance(ann, ast.Name) and ann.id in cx.type_vars:
        bind_type_var(cx, ann.id, got, bound, at)
    elif union_parts(ann) is not None:
        unify_optional(cx, optional_part(ann, union_parts(ann) or []), got, bound, at)
    elif isinstance(got, CoroT) and (waited := awaited_part(ann)) is not None:
        unify(cx, waited, got.result, bound, at)
    elif isinstance(ann, ast.Subscript) and generic_name(ann) is not None:
        unify_generic(cx, ann, got, bound, at)
    elif not (type_names(ann) & set(cx.type_vars) or library_generic(cx, ann)):
        return
    else:
        raise unfit_argument(pattern, got, at)


def library_generic(cx: FnCtxt, ann: ast.expr) -> bool:
    return isinstance(ann, ast.Subscript) and dotted_name(ann.value) in cx.libraries.generics


def optional_part(ann: ast.expr, parts: list[ast.expr]) -> ast.expr:
    rest = [p for p in parts if not is_none(p)]
    if len(rest) != 1 or len(parts) != 2:
        raise error_at(
            ann, Code.INVALID_GENERIC, "a type variable may appear in `T | None` but not in a wider union yet"
        )
    return rest[0]


def unify_optional(cx: FnCtxt, part: ast.expr, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
    if got != NONE:
        unify(cx, part, got.inner if isinstance(got, OptT) else got, bound, at)


def scanned(t: Type) -> Type | None:
    return components(t)[0] if isinstance(t, ListT | SetT | DictT) else SCANNED.get(t)


def unify_generic(cx: FnCtxt, ann: ast.Subscript, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
    name, parts = generic_name(ann) or "", subscripts(ann)
    if name == "Optional":
        unify_optional(cx, optional_part(ann, [ann.slice, ast.Constant(None)]), got, bound, at)
    elif name in CONTAINERS and type(got) is CONTAINERS[name]:
        unify(cx, parts[0], components(got)[0], bound, at)
    elif name in BY_INDEX and isinstance(got, ListT):
        unify(cx, parts[0], got.elem, bound, at)
    elif name == "Iterable" and (item := scanned(got)) is not None:
        unify(cx, parts[0], item, bound, at)
    elif name in ("dict", "Mapping") and isinstance(got, DictT) and len(parts) == 2:
        unify(cx, parts[0], got.key, bound, at)
        unify(cx, parts[1], got.value, bound, at)
    elif name == "tuple":
        unify_tuple(cx, ann, got, bound, at)
    elif is_callable(ann) and (sig := signature_of(got)) is not None:
        unify_callable(cx, ann, sig, bound, at)
    elif name in cx.generic_classes and template_of(cx, got) == name:
        assert isinstance(got, ClassT | DynT)
        for part, t in zip(parts, cx.instances[got.name].args, strict=False):
            unify(cx, part, t, bound, at)
    else:
        raise unfit_argument(ann, got, at)


def unify_tuple(cx: FnCtxt, ann: ast.Subscript, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
    parts = subscripts(ann)
    if varying(parts):
        if not isinstance(got, VarTupleT):
            raise unfit_argument(ann, got, at)
        unify(cx, parts[0], got.elem, bound, at)
    elif sequenced(got) and len(parts_of(got)) == len(parts):
        for part, t in zip(parts, parts_of(got), strict=True):
            unify(cx, part, t, bound, at)
    else:
        raise unfit_argument(ann, got, at)


def unbound(cx: FnCtxt, pattern: ast.expr, bound: dict[str, Type]) -> list[str]:
    return sorted(type_names(pattern) & set(cx.type_vars) - set(bound))


def instance_type(cx: FnCtxt, call: GenericCall, a: ast.expr, p: Param) -> Type:
    pattern = call.patterns.get(p.name)
    if pattern is None:
        return p.type
    return call.got[p.name] if abstract_name(pattern) is not None else taken_type(cx, pattern, p, call.bound, a)


def taken_type(cx: FnCtxt, pattern: ast.expr, p: Param, bound: dict[str, Type], at: ast.expr) -> Type:
    t = substituted(cx, pattern, bound, at)
    return BoxFnT(may_return(t)) if isinstance(t, FnT) and p.mode is Mode.OWN else t


def substituted(cx: FnCtxt, pattern: ast.expr, bound: dict[str, Type], at: ast.expr) -> Type:
    missing = unbound(cx, pattern, bound)
    if missing:
        raise error_at(
            at,
            Code.INVALID_GENERIC,
            f"no argument says what `{missing[0]}` is",
            help_only(f"pass a value whose type names `{missing[0]}`, such as a variable annotated with it"),
        )
    outer = cx.type_args
    cx.type_args = bound
    try:
        ann = unquoted(pattern)
        return callable_type(cx, ann) if is_callable(ann) else resolve(cx, ann)
    finally:
        cx.type_args = outer


def instantiate(cx: FnCtxt, generic: Func, bound: dict[str, Type], types: dict[str, Type], call: ast.Call) -> Func:
    name = f"{generic.name}({shown_args(types)}){parameter_mark(cx, types.values())}"
    if name in cx.funcs:
        return cx.funcs[name]
    depth = cx.depths.get(cx.current().name, 0) + 1
    if grows(cx, generic, types) or depth > DEPTH:
        raise error_at(
            call,
            Code.LIMIT_EXCEEDED,
            f"`{generic.name}` calls itself with a larger type than it was called with, so it would need endless "
            "copies, one per type",
        )
    cx.depths[name] = depth
    node = copied(cx.lowered.templates[generic.name])
    node.name = name.removeprefix(f"{generic.owner}.") if generic.owner else name
    before = set(cx.lowered.lifted)
    assert cx.lowered.scope is not None
    outer = cx.copies.get(cx.func.node) if inside_library(call) and cx.func is not None else None
    note = outer or Note(span_of(call), f"in `{generic.name}` called with {shown_args(types)}")
    with cx.errors.within(node, note):
        lower_function(node, name, cx.lowered.scope, cx.lowered, cx.fresh)
        resolve_copies(cx, [node], before, note)
    inline_defaults(node, defined_before(cx.constant_values, cx.module.constants, generic.node))
    given = {name: t for name, t in types.items() if abstract_name(generic.patterns.get(name)) in ABSTRACT}
    func = signature(cx, node, generic.owner, (), Instance(bound, given))
    func.template = generic.name
    return func


def grows(cx: FnCtxt, generic: Func, types: dict[str, Type]) -> bool:
    caller = cx.current()
    if generic.name not in (caller.name, caller.template):
        return False
    before = {p.name: p.type for p in caller.params}
    return any(t != before[name] and contains(t, before[name]) for name, t in types.items() if name in before)


def iterable_uses(func: Func) -> None:
    names = {p for p, ann in func.patterns.items() if abstract_name(ann) == "Iterable"}
    if not names:
        return
    parents = {child: parent for parent in walk(func.node) for child in children(parent)}
    for node in walk(func.node):
        if isinstance(node, ast.Name) and node.id in names and not consumed(parents[node], node):
            raise error_at(
                node,
                Code.INVALID_GENERIC,
                f"`{node.id}` is an `Iterable`, so it can only be looped over",
                help_only("loop over it with `for`, a comprehension, or sum, sorted, min, max, any, all or join"),
            )

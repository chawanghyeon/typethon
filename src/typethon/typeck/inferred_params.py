import ast
from collections.abc import Callable, Collection, Iterator
from contextlib import suppress
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostic,
    Edit,
    Fix,
    Span,
    Types,
    error_at,
    help_only,
    inside_library,
    line_before,
    replaced,
    span_of,
    written_after,
)
from typethon.lowering.lowered import Untyped
from typethon.middle.contracts import (
    DESCRIBE,
    described,
    in_signature,
    missing_param,
    missing_type,
    nameable,
    result_error,
    type_advice,
    type_fix,
    typed_target,
)
from typethon.middle.function_names import INIT, LAMBDA, shown_name
from typethon.middle.program import Class, Func, NestedDef, Param, ParamKind
from typethon.middle.special import SPECIAL
from typethon.middle.types import (
    EXCEPTION,
    FLOAT,
    INT,
    JSON_VALUE,
    JSONV,
    LOST,
    NONE,
    PRIMS,
    STR,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    EnumT,
    FnT,
    ListT,
    LitT,
    Mode,
    NewT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    json_native,
    json_shaped,
    members_of,
    present,
    show,
)
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.arguments import defaults_by_name
from typethon.syntax.astutil import stands_for, whole_function
from typethon.syntax.calls import call_args, called_name, calls_builtin, empty_table, gives_stream, method_call
from typethon.syntax.contracts import lends_unwritten
from typethon.syntax.declarations import annotated_fields
from typethon.syntax.expressions import is_none, is_place, named
from typethon.syntax.flow import has_yield, may_fall_off
from typethon.syntax.loose_types import loose_annotation
from typethon.syntax.rebinding import start
from typethon.syntax.scopes import own_parameters
from typethon.syntax.shown import values_shown
from typethon.syntax.statements import targets_given
from typethon.syntax.walk import children, own_nodes, walk
from typethon.typeck.bare_types import bare_parameter
from typethon.typeck.built_fields import built_field
from typethon.typeck.called_params import from_given_lambdas
from typethon.typeck.caller_evidence import Callers
from typethon.typeck.collect import gives_function
from typethon.typeck.field_evidence import field_from_start, field_of, float_fields, reads_float, type_from_field
from typethon.typeck.filled_fields import filled_field
from typethon.typeck.json_evidence import tested_any, type_from_json
from typethon.typeck.lambda_tables import loose_functions, report_tables
from typethon.typeck.library_objects import read_items
from typethon.typeck.lineage import (
    PENDING,
    awaits_type,
    common_base,
    lineage,
    method_named,
    overrides,
    pending,
    record_names,
    unresolved,
    written_class,
)
from typethon.typeck.mixed_displays import record_type
from typethon.typeck.never_returns import overrides_give, returning
from typethon.typeck.open_objects import holds_open, package_parameter
from typethon.typeck.open_types import holder, several, table_holder
from typethon.typeck.packed_keywords import unfilled
from typethon.typeck.param_evidence import literal_type, only, plain, type_from_operations
from typethon.typeck.param_uses import each_value, note_passed, only_one, param_place, type_from_uses, written_by_hand
from typethon.typeck.state import FnCtxt
from typethon.validate.function_rules import gives_none, values_returned

Written = ast.FunctionDef | ast.AsyncFunctionDef
UNTOLD = help_only("write the type it returns, one that the result of each override fits")
READ_WITH_DEFAULT = ("get", "pop", "setdefault")
INNER = (
    ast.stmt,
    ast.excepthandler,
    ast.match_case,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def header_calls(node: ast.AST) -> Iterator[ast.Call]:
    for child in children(node):
        if isinstance(child, ast.Call):
            yield child
        if not isinstance(child, INNER):
            yield from header_calls(child)


def written_here(name: str) -> bool:
    return not name.startswith("$") and shown_name(name) != LAMBDA


def default_of(func: Func, arg: ast.arg) -> ast.expr | None:
    return next((p.default for p in func.params if p.name == arg.arg), None)


def any_length(default: ast.expr | None, t: Type) -> Type:
    short = isinstance(default, ast.Tuple) and len(default.elts) < 2
    return VarTupleT(t.elems[0]) if short and type(t) is TupleT and len({*t.elems}) == 1 else t


def listed_default(cx: FnCtxt, func: Func, arg: ast.arg, t: Type, fix: Fix) -> Fix:
    default = default_of(func, arg)
    if type(t) is not ListT or not isinstance(default, ast.Tuple) or len(fix.edits) != 1:
        return fix
    inner = (ast.get_source_segment(cx.errors.text_at(default), default) or "")[1:-1].rstrip(" ,")
    whole = replaced(default, f"[{inner}]")
    edit, text = fix.edits[0], fix.edits[0].content.removesuffix(" = ")
    if loose_annotation(arg) is not None:
        edits = (replace(edit, content=text), whole)
    else:
        span = replace(whole.span, line=edit.span.line, col=edit.span.col)
        edits = (Edit(span, f"{text} = {whole.content}"),)
    message = f"{fix.message}, with a list as its default, `{whole.content}`"
    return replace(fix, message=message, edits=edits, applicability=Applicability.UNSAFE)


def param_edit(func: Func, arg: ast.arg, text: str) -> Edit:
    loose = loose_annotation(arg)
    if loose is not None:
        return replaced(loose, text)
    after = written_after(arg, f": {text}")
    default = default_of(func, arg)
    if default is None or (default.lineno, default.col_offset) != (after.span.line, after.span.col + 1):
        return after
    return Edit(replace(after.span, end_col=after.span.col + 1), f": {text} = ")


def first_written(cls: ast.ClassDef) -> ast.stmt:
    own = [s for s in cls.body if cls.lineno < s.lineno <= (cls.end_lineno or cls.lineno)]
    return min(own, key=lambda s: s.lineno)


def default_type(cx: FnCtxt, default: ast.expr | None) -> Type | None:
    if gives_stream(default):
        opener = cx.funcs.get(called_name(default) or "")
        return None if opener is None else opener.ret
    if named(default, cx.module.values) and INIT in cx.funcs:
        var = cx.funcs[INIT].vars.get(default.id)
        t = None if var is None else plain(var.type)
        return t.sig if isinstance(t, BoxFnT) else t
    return literal_type(cx, default)


def default_types(cx: FnCtxt, func: Func, name: str) -> list[Type]:
    held = [default_type(cx, p.default) for p in func.params if p.name == name]
    return [t for t in held if t is not None]


def called_by_default(cx: FnCtxt, p: Param, t: Type | None) -> Type | None:
    misfit = p.default is not None and gives_function(cx, p.default) and not isinstance(present(t), FnT | BoxFnT)
    return None if misfit or t is None else any_length(p.default, t)


def given_values(p: Param, a: ast.expr) -> list[ast.expr]:
    if p.kind is ParamKind.PACKED and isinstance(a, ast.Tuple):
        return a.elts
    if p.kind is ParamKind.KWARGS and isinstance(a, ast.Dict) and None not in a.keys:
        return a.values
    return [a]


def passed_type(cx: FnCtxt, p: Param, a: ast.expr, whole: ast.expr) -> Type:
    t = cx.enter.expr(cx, a, None, Mode.READ)
    if p.kind is ParamKind.POSITIONAL or p.kind is ParamKind.KEYWORD or a is not whole:
        return t
    return t.value if isinstance(t, DictT) else t.elem if isinstance(t, ListT) else t


def unread_method(cx: FnCtxt, a: ast.expr) -> bool:
    if not isinstance(a, ast.Attribute) or not is_place(a.value):
        return False
    with suppress(CompileError):
        callee = method_named(cx, cx.enter.expr(cx, cx.bindings.copied(a.value), None, Mode.READ), a.attr)
        return callee is not None and callee.decorator != "property"
    return False


def learn_argument(cx: FnCtxt, callee: Func, p: Param, a: ast.expr, whole: ast.expr) -> list[Diagnostic]:
    if unread_method(cx, a) or (isinstance(a, ast.Name) and (cx.current().name, cx.bindings.key(a)) in cx.retyped):
        return []
    try:
        got = NONE if is_none(a) else passable(a, p, callee, passed_type(cx, p, a, whole))
        got = FLOAT if got == INT and reads_float(cx, a) else got
    except CompileError as e:
        record = record_type(cx, a)
        if record is None:
            return e.diagnostics
        got = record
    if empty_table(a):
        cx.passed_empties.setdefault(param_place(callee, p.name), []).append(got)
    else:
        note_passed(cx, callee, p.name, got)
    return []


def learn_arguments(cx: FnCtxt, callee: Func, params: list[Param], given: list[ast.expr]) -> None:
    pairs = [(a, p) for a, p in zip(given, params, strict=False) if pending(p)]
    asked = [(a, p, whole) for whole, p in pairs for a in given_values(p, whole)]
    failed = [d for a, p, whole in asked for d in learn_argument(cx, callee, p, a, whole)]
    if pairs:
        raise CompileError(*failed)


def learn_later_calls(cx: FnCtxt, s: ast.stmt) -> None:
    waiting = [f for f in cx.funcs.values() if unresolved(f) or any(bare_parameter(cx, f, p) for p in f.params)]
    names = {part for f in waiting for part in (f.node.name, f.owner)}
    for call in header_calls(s) if names else []:
        f = call.func
        if (f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None) in names:
            with suppress(CompileError):
                cx.enter.expr(cx, call, None, Mode.READ)


def inner_statements(s: ast.stmt) -> list[ast.stmt]:
    handled = [c for h in children(s) if isinstance(h, ast.ExceptHandler) for c in h.body]
    return [] if isinstance(s, NestedDef) else [*(c for c in children(s) if isinstance(c, ast.stmt)), *handled]


def learn_inner(cx: FnCtxt, s: ast.stmt) -> None:
    untyped = any(map(unresolved, cx.funcs.values())) or any(PENDING in c.fields.values() for c in cx.classes.values())
    waiting = untyped or (INIT in cx.funcs and bool(cx.funcs[INIT].waiting))
    for inner in inner_statements(s) if waiting else []:
        cx.strict += 1
        try:
            cx.enter.stmt(cx, inner)
        except CompileError:
            learn_inner(cx, inner)
        finally:
            cx.strict -= 1


def passable(a: ast.expr, p: Param, callee: Func, got: Type) -> Type:
    t = PRIMS[got.name] if isinstance(got, LitT) else got.sig if isinstance(got, ClosureT | BoxFnT) else got
    if not nameable(t) and not isinstance(t, FnT):
        raise error_at(
            a,
            Code.MISSING_ANNOTATION,
            f"parameter `{p.name}` of `{callee.node.name}` needs a type annotation: "
            f"this call passes {show(t)}, which does not name a type to give it",
            help_only(type_advice(p.name)),
        )
    return t


def no_call_fills(cx: FnCtxt, func: Func, arg: ast.arg) -> Fix | None:
    packed = {func.node.args.vararg: "*", func.node.args.kwarg: "**"}
    return unfilled(cx, arg, packed[arg]) if arg in packed else None


def passed_to(cx: FnCtxt, func: Func, arg: ast.arg) -> list[Type]:
    given = cx.passed_types.get(span_of(arg), [])
    given = given if held_types(cx, given) else [*given, *cx.passed_empties.get(span_of(arg), [])]
    defaults = default_types(cx, func, arg.arg)
    items = {part for t in defaults if type(t) is TupleT for part in t.elems}
    listed = any(isinstance(t, ListT) and items == {t.elem} for t in given)
    passed = [t for t in given if t not in defaults] if listed else [*given, *defaults]
    return passed + ([] if held_types(cx, passed) else overriding_types(cx, func, arg))


def tested_kinds(callers: Callers, func: Func, p: Param) -> Type | None:
    tested = tested_any(callers.of(func), p, [call for _, call in callers.calls.get("isinstance", [])])
    return None if tested is None or misfits(callers, func, p, tested) else tested


def known_already(callers: Callers, func: Func, p: Param, arg: ast.arg) -> Type | None:
    cx, evidence = callers.cx, callers.of(func)
    passed, given = passed_to(cx, func, arg), callers.passed(func, p)
    held, tested = joined_types(cx, passed), tested_kinds(callers, func, p)
    if p.kind is ParamKind.KWARGS and None in given and JSON_VALUE in cx.classes and all(map(json_native, held)):
        return JSONV
    if held == [JSONV] and tested is None:
        shown = type_from_operations(evidence, p)
        if shown is not None and shown != JSONV and json_native(shown):
            return optional_with(shown, passed)
    if held and (tested is None or not {None, JSONV}.intersection(given)):
        whole = widened(callers, func, p, held[0]) if len(held) == 1 else None
        return told_apart(cx, func, p.name, whole, [*passed, *given])
    known = evidence.distinct_with(evidence.uses(arg.arg)) or tested
    if known is not None:
        return known
    asked = type_from_uses(cx, func, arg.arg)
    return None if asked is None or isinstance(present(asked), UnionT) else agreed(callers, func, p, asked)


def related(cx: FnCtxt, base: Type, name: str) -> bool:
    if not isinstance(base, ClassT | DynT):
        return name in cx.module.thrown.bases
    if base.name not in cx.classes or name not in cx.classes or cx.classes[base.name].protocol:
        return True
    return base.name in lineage(cx, name)


def fits(cx: FnCtxt, wanted: Type, given: Type) -> bool:
    t, got = present(wanted) or wanted, present(given) or given
    if t == got or (t, got) == (FLOAT, INT) or got == JSONV or isinstance(t, FnT) or isinstance(got, EnumT):
        return True
    if t == JSONV:
        return json_shaped(got, record_names(cx))
    if isinstance(t, UnionT) or isinstance(got, UnionT):
        return all(any(fits(cx, member, part) for member in members_of(t)) for part in members_of(got))
    if isinstance(got, ClassT | DynT) and (t == EXCEPTION or isinstance(t, ClassT | DynT)):
        return related(cx, t, got.name)
    if isinstance(t, VarTupleT) and type(got) is TupleT:
        return all(fits(cx, t.elem, part) for part in got.elems)
    inside, held = components(t), components(got)
    same = type(t) is type(got) and 0 < len(inside) == len(held)
    return same and all(fits(cx, a, b) for a, b in zip(inside, held, strict=True))


def misfits(callers: Callers, func: Func, p: Param, t: Type) -> list[Type]:
    given = [present(got) or got for got in callers.passed(func, p) if got is not None and got != NONE]
    return [got for got in given if not awaits_type(got) and not fits(callers.cx, t, got)]


def widened(callers: Callers, func: Func, p: Param, t: Type) -> Type:
    cx, given = callers.cx, [t, *misfits(callers, func, p, t)]
    held = joined_types(cx, given)
    return json_mix(cx, given) or (held[0] if len(held) == 1 else PENDING)


def agreed(callers: Callers, func: Func, p: Param, t: Type) -> Type:
    cx, others = callers.cx, misfits(callers, func, p, t)
    if not others:
        return t
    given = from_callers(cx, [*callers.passed(func, p)])
    looped = type(t) is ListT and isinstance(present(given), SetT | DictT | VarTupleT)
    if given is not None and (looped or fits(cx, given, t)):
        return given
    return json_mix(cx, [t, *others]) or PENDING


def json_mix(cx: FnCtxt, held: list[Type]) -> Type | None:
    kinds = {ListT if isinstance(t, ListT | TupleT) else type(t) for t in held}
    mixed = len(kinds) > 1 and any(isinstance(t, DictT | ListT) for t in held)
    plain_json = all(json_native(t) and not isinstance(t, NewT) for t in held)
    return JSONV if mixed and JSON_VALUE in cx.classes and plain_json else None


def optional_with(t: Type, given: Collection[Type]) -> Type:
    return OptT(t) if NONE in given and not isinstance(t, OptT) else t


def from_callers(cx: FnCtxt, given: list[Type | None]) -> Type | None:
    known = [t for t in given if t is not None]
    held = joined_types(cx, known)
    names = {show(present(t) or t) for t in known if t != NONE}
    mixed = len(names) > 1 and any(isinstance(present(t), NewT) for t in known)
    if len(held) != 1 or isinstance(present(held[0]), UnionT) or mixed:
        return None
    return optional_with(held[0], known)


def from_every_caller(callers: Callers, func: Func, p: Param) -> Type | None:
    given = callers.passed(func, p)
    t = None if None in given else from_callers(callers.cx, given)
    return None if present(t) == JSONV else told_apart(callers.cx, func, p.name, t, given)


def from_body(callers: Callers, func: Func, p: Param) -> Type | None:
    evidence = callers.of(func)
    shown = type_from_operations(evidence, p)
    if shown == INT and evidence.number(p.name) is not None:
        return None
    t = shown or type_from_field(evidence, p.name) or type_from_json(evidence, p)
    return None if t is None else agreed(callers, func, p, t)


def from_some_caller(callers: Callers, func: Func, p: Param) -> Type | None:
    given = callers.passed(func, p)
    return told_apart(callers.cx, func, p.name, from_callers(callers.cx, given), given)


def from_wide_use(callers: Callers, func: Func, p: Param) -> Type | None:
    asked = type_from_uses(callers.cx, func, p.name)
    return None if asked is None else agreed(callers, func, p, asked)


def from_arithmetic(callers: Callers, func: Func, p: Param) -> Type | None:
    evidence = callers.of(func)
    t = evidence.number(p.name) if type_from_operations(evidence, p) == INT else None
    return None if t is None else agreed(callers, func, p, t)


def from_callable(callers: Callers, func: Func, p: Param) -> Type | None:
    at = func.params.index(p)
    taken = [t.params[at - held] for t, held in callers.lent(func) if 0 <= at - held < len(t.params)]
    return only_one([*taken])


def from_unread_file(callers: Callers, func: Func, p: Param) -> Type | None:
    t = callers.of(func).unread_file(p.name)
    return None if t is None else agreed(callers, func, p, t)


GUESSES: tuple[Callable[[Callers, Func, Param], Type | None], ...] = (
    from_every_caller,
    from_callable,
    from_body,
    from_given_lambdas,
    from_some_caller,
    from_wide_use,
    from_arithmetic,
    from_unread_file,
)


def guess_pending(cx: FnCtxt) -> None:
    loose = cx.loose = loose_functions(cx)
    every = [*cx.funcs.values(), *loose.values()]
    waiting = {param_place(f, p.name): (f, p) for f in every for p in f.params if waits(f, p)}
    if not waiting and not cx.lambda_tables:
        return
    callers = Callers(cx, loose)
    for place, (func, p) in waiting.items():
        arg = next(a for a in own_parameters(func.node.args) if a.arg == p.name)
        keep_guess(cx, place, called_by_default(cx, p, known_already(callers, func, p, arg)))
        if held_types(cx, passed_to(cx, func, arg)):
            cx.guessed.setdefault(place, PENDING)
    found = True
    while found:
        waiting = {place: held for place, held in waiting.items() if place not in cx.guessed}
        found = any(guess_with(callers, guess, waiting) for guess in GUESSES)
    report_tables(callers)


def waits(func: Func, p: Param) -> bool:
    return pending(p) and func.node.lineno > 0 and any(a.arg == p.name for a in own_parameters(func.node.args))


def guess_with(
    callers: Callers, guess: Callable[[Callers, Func, Param], Type | None], waiting: dict[Span, tuple[Func, Param]]
) -> bool:
    cx = callers.cx
    found = {place: (f, p, guess(callers, f, p)) for place, (f, p) in waiting.items()}
    answers = {place: called_by_default(cx, p, maybe_none(callers, f, p, t)) for place, (f, p, t) in found.items()}
    unread = {place for place, t in answers.items() if t is not None and None in callers.passed(*waiting[place])}
    early = {*answers} if cx.early_guesses else unread
    for place, t in answers.items():
        if t is not None and place in unread and present(t) == FLOAT:
            cx.early_floats[place] = t
        else:
            keep_guess(cx, place, t)
    cx.early_guesses |= early.intersection(cx.guessed)
    return any(place in cx.guessed for place in answers)


def maybe_none(callers: Callers, func: Func, p: Param, t: Type | None) -> Type | None:
    if t is None or t in (JSONV, PENDING) or not callers.of(func).asked_none(p.name):
        return t
    return optional_with(t, (NONE,)) if None in callers.passed(func, p) else t


def keep_guess(cx: FnCtxt, place: Span, t: Type | None) -> None:
    if t is not None and (nameable(present(t) or t) or isinstance(present(t), FnT)):
        cx.guessed[place] = t


def report_entered(cx: FnCtxt) -> None:
    managers = None if cx.lowered.scope is None else cx.lowered.scope.managers
    if managers is None:
        return
    for name, node in managers.inlined.items():
        waiting = [a for a in own_parameters(node.args) if a.annotation is None and node.lineno > 0]
        defaults = defaults_by_name(node.args)
        func = Func(name, [Param(a.arg, PENDING, Mode.READ, defaults.get(a.arg)) for a in waiting], NONE, node)
        for param, value in managers.given.get(name, []):
            t = NONE if is_none(value) else cx.types.get(value)
            if t is not None and (t == NONE or nameable(t)):
                note_passed(cx, func, param, t)
        for arg in waiting:
            with cx.errors.within():
                raise missing_param(arg, param_fix(cx, func, arg))


def certainty(cx: FnCtxt, place: Span) -> Types:
    if place in cx.early_floats and place not in cx.guessed:
        return Types.WIDENED
    return Types.GUESSED if place in cx.early_guesses else Types.FOUND


def report_pending(cx: FnCtxt) -> None:
    guess_pending(cx)
    report_entered(cx)
    for func in [f for f in cx.funcs.values() if unresolved(f)]:
        names = {p.name for p in func.params if pending(p)}
        for arg in [a for a in own_parameters(func.node.args) if a.arg in names]:
            with cx.errors.within(func.node):
                outside = package_parameter(cx, func, arg, passed_to(cx, func, arg))
                found = replace(param_fix(cx, func, arg), types=certainty(cx, span_of(arg)))
                raise outside or missing_param(arg, no_call_fills(cx, func, arg) or found)


def settle_result(cx: FnCtxt, func: Func) -> None:
    if cx.choices.result is not None:
        func.ret = returning(func, cx.choices.result)


def plainly_given(cx: FnCtxt, func: Func) -> Type | None:
    body = whole_function(func.node)
    given, ends = [value for value in values_returned(body) if not is_none(value)], may_fall_off(body.body)
    if has_yield(own_nodes(body)):
        return None
    if not given:
        return NONE if ends else None
    whole = not ends and len(given) == len(values_returned(body))
    return only([literal_type(cx, value) for value in given]) if whole else None


def left_out_result(cx: FnCtxt, func: Func) -> Type | None:
    if gives_none(func.node):
        return NONE
    known = func.name in cx.checked and func.node not in cx.errors.broken and not func.unsettled
    if func.node.returns is not None or not (known or written_here(func.name)):
        return None
    held = None if known else read_items(cx, func)
    if held is not None or not isinstance(stands_for(func.node), ast.FunctionDef | ast.AsyncFunctionDef):
        return held
    if func.lam or lends_unwritten(func.node):
        return None
    if not known:
        return plainly_given(cx, func)
    return func.ret.result if isinstance(func.ret, CoroT) else func.ret


def unwritten_result(cx: FnCtxt, func: Func, t: Type) -> CompileError:
    found = result_error(cx.errors, func, t)
    if t != NONE or not overrides_give(cx, func):
        return found
    return CompileError(*(replace(d, fix=UNTOLD) for d in found.diagnostics))


def report_results(cx: FnCtxt) -> None:
    for func in [f for f in cx.funcs.values() if f.node.lineno > 0 and written_here(f.name)]:
        t = left_out_result(cx, func)
        if t is not None:
            func.untyped_result = True
            with cx.errors.within(note=cx.copies.get(func.node)):
                raise unwritten_result(cx, func, t)


def untyped_fields(cx: FnCtxt) -> dict[Span, tuple[Class, str, Untyped]]:
    owners = [(cx.classes[c], untyped) for c, untyped in cx.lowered.untyped.items() if written_class(cx, c)]
    found = [(owner, name, first) for owner, untyped in owners for name, first in untyped.items()]
    for owner, name, _ in found:
        if owner.fields.get(name, LOST) == LOST:
            owner.fields[name] = field_from_start(cx, owner.name, name) or LOST
    known = [(c, n, f) for c, n, f in reversed(found) if c.fields.get(n, LOST) != LOST and not inside_library(f.at)]
    return {span_of(f.at): (c, n, f) for c, n, f in known}


def report_fields(cx: FnCtxt) -> None:
    unbuilt = [f"{name}.__init__" for name, c in cx.classes.items() if PENDING in c.fields.values()]
    cx.errors.broken |= {cx.funcs[init].node for init in unbuilt if init in cx.funcs}
    for owner, name, first in untyped_fields(cx).values():
        if holds_open(owner.fields[name]):
            continue
        with cx.errors.within():
            message = f"field `self.{name}` needs a type annotation"
            raise missing_type(first.at, f"field `self.{name}`", message, field_fix(cx, owner, name, first))


def report_loose_records(cx: FnCtxt) -> None:
    for (owner, name), item in cx.loose_records.items():
        t = built_field(cx, owner, list(cx.records[owner].names), name)
        with cx.errors.within():
            fix = help_only(DESCRIBE) if t is None else typed_target(cx.errors, item.target, t, "the type it holds")
            raise missing_type(item.target, f"field `{name}` of `{owner}`", "", fix)


def held_types(cx: FnCtxt, passed: list[Type]) -> list[Type]:
    held = list(dict.fromkeys(t for t in passed if t != NONE and not awaits_type(t)))
    if {*held} == {INT, FLOAT}:
        return [FLOAT]
    base = common_base(cx, held) if len(held) > 1 else None
    return held if base is None else [base]


def one_container(cx: FnCtxt, held: list[Type]) -> Type | None:
    kinds, items = {type(t) for t in held}, [part for t in held for part in components(t)]
    if kinds <= {TupleT, VarTupleT}:
        return VarTupleT(items[0]) if len(set(items)) == 1 else None
    base = common_base(cx, items) if kinds == {ListT} else None
    return None if base is None else ListT(base)


def joined_types(cx: FnCtxt, passed: list[Type], stored: bool = False) -> list[Type]:
    held = held_types(cx, passed)
    together = (holder(cx, held) or one_container(cx, held)) if len(held) > 1 else None
    if len(held) > 1 and together is None:
        table = table_holder(cx, held)
        whole = stored or table in (DictT(STR, JSONV), ListT(JSONV))
        together = table if whole else json_mix(cx, held)
    return held if together is None else [together]


def fits_loosely(target: ast.expr, t: Type) -> bool:
    return described(loose_annotation(target), t) is not None


def field_fix(cx: FnCtxt, owner: Class, name: str, first: Untyped) -> Fix:
    t = owner.fields[name]
    if t == PENDING:
        passed = [t for t in cx.passed_types.get(span_of(first.at), []) if t == NONE or fits_loosely(first.at, t)]
        used = field_of(cx, owner.node.name, name) if not held_types(cx, passed) else None
        held = joined_types(cx, passed, stored=True) if used is None else [used]
        if len(held) != 1:
            if held:
                return several(cx, held, "it is given")
            loose = loose_annotation(first.at) is not None
            built = built_field(cx, owner.node.name, list(owner.fields), name) if loose else None
            if built is not None:
                return field_type_fix(cx, owner, name, first, built)
            filled = None if loose else filled_field(cx, owner.node.name, name, cx.started.get(span_of(first.at)))
            if filled is not None:
                fix = field_type_fix(cx, owner, name, first, optional_with(filled, passed))
                return replace(fix, applicability=Applicability.UNSAFE)
            return help_only(DESCRIBE if loose else type_advice(f"self.{name}", NONE in passed))
        t = optional_with(held[0], passed)
    elif awaits_type(t):
        return help_only(type_advice(f"self.{name}"))
    t = PRIMS[t.name] if isinstance(t, LitT) else t
    return field_type_fix(cx, owner, name, first, t)


def class_default(owner: Class, name: str) -> ast.expr | None:
    return next((s.value for s in annotated_fields(owner.node) if named(s.target, (name,))), None)


def field_type_fix(cx: FnCtxt, owner: Class, name: str, first: Untyped, t: Type) -> Fix:
    t = FLOAT if t == INT and (owner.node.name, name) in float_fields(cx) else any_length(class_default(owner, name), t)
    if first.alone:
        return typed_target(cx.errors, first.at, t, "the type it holds")
    text = cx.errors.show(show(t))
    edit = line_before(first_written(owner.node), f"{name}: {text}")
    return type_fix(cx.errors, edit, "the type it holds in the class body")


def compared_class(func: Func, arg: ast.arg) -> str | None:
    method = func.node.name
    if func.owner is None or method not in SPECIAL or not SPECIAL[method].same_class or arg is func.node.args.args[0]:
        return None
    tested = any(isinstance(n, ast.Call) and calls_builtin(n, "isinstance") for n in walk(func.node))
    return "object" if tested else func.owner


def overriding_types(cx: FnCtxt, func: Func, arg: ast.arg) -> list[Type]:
    at = next(i for i, own in enumerate(own_parameters(func.node.args)) if own is arg)
    found: list[Type] = []
    for other in overrides(cx, func):
        p, there = other.params[at], own_parameters(other.node.args)[at]
        written = each_value(p.kind, p.type)
        found += cx.passed_types.get(span_of(there), []) if pending(p) or written is None else [written]
    return found


def options_read(cx: FnCtxt, func: Func, name: str) -> Iterator[Type]:
    for n in walk(func.node):
        call = method_call(n) if isinstance(n, ast.Call) else None
        if call is not None and call[1].attr in READ_WITH_DEFAULT and named(call[1].value, (name,)):
            default = call[0].args[1] if len(call[0].args) > 1 else None
            t = JSONV if isinstance(default, ast.List | ast.Dict) else literal_type(cx, default)
            if t not in (None, NONE):
                yield t


def hands_on(func: Func, name: str) -> bool:
    return any(isinstance(n, ast.keyword) and n.arg is None and named(n.value, (name,)) for n in walk(func.node))


def option_types(cx: FnCtxt, func: Func, arg: ast.arg, passed: list[Type]) -> set[Type]:
    if arg is not func.node.args.kwarg:
        return set()
    each = [t for t in passed if t != NONE and not awaits_type(t)]
    held = each if hands_on(func, arg.arg) else held_types(cx, passed)
    return {*held, *options_read(cx, func, arg.arg)}


def from_operations(cx: FnCtxt, func: Func, arg: ast.arg, optional: bool) -> Fix:
    guess = plain(cx.guessed.get(span_of(arg), cx.early_floats.get(span_of(arg))))
    t = None if guess is None else described(loose_annotation(arg), any_length(default_of(func, arg), guess))
    if t is None or awaits_type(t) or not (nameable(t) or isinstance(present(t), FnT)):
        return written_by_hand(cx, func, arg, optional)
    text = in_signature(cx.errors, func, OptT(t) if optional and not isinstance(t, OptT) else t)
    found = type_fix(cx.errors, param_edit(func, arg, text), "the type its body reads it as")
    return listed_default(cx, func, arg, t, replace(found, applicability=Applicability.UNSAFE))


def number_tested(func: Func, name: str) -> bool:
    for n in walk(func.node):
        if isinstance(n, ast.Call) and calls_builtin(n, "isinstance") and len(n.args) == 2:
            asked, classes = n.args[0], n.args[1:]
        elif isinstance(n, ast.Compare) and calls_builtin(n.left, "type") and len(call_args(n.left)) == 1:
            asked, classes = call_args(n.left)[0], n.comparators
        else:
            continue
        if named(asked, (name,)) and any(named(c, ("int", "float")) for c in classes):
            return True
    return False


def reads_after(function: Written, everywhere: list[ast.AST], use: ast.AST) -> list[ast.AST]:
    nodes = [*walk(function)]
    if any(isinstance(s, ast.Return) and s.value is use for s in nodes):
        return [n for n in everywhere if isinstance(n, ast.Call) and last_name(n.func) == function.name]
    kept = targets_given(nodes, use)
    fields = {t.attr for t in kept if isinstance(t, ast.Attribute)}
    return [n for n in everywhere if isinstance(n, ast.Attribute) and n.attr in fields and n not in kept]


def only_shown(cx: FnCtxt, func: Func, name: str) -> bool:
    everywhere, at = cx.errors.written_nodes(), start(func.node)
    here = [n for n in everywhere if isinstance(n, Written) and start(n) == at and n.name == func.node.name]
    if len(here) != 1 or overrides(cx, func):
        return False
    shown = {e for n in everywhere for e in values_shown(n)}
    used = [n for n in walk(here[0]) if named(n, (name,))]
    after = [reads_after(here[0], everywhere, n) for n in used if n not in shown]
    return bool(used) and all(reads and shown.issuperset(reads) for reads in after)


def told_apart(cx: FnCtxt, func: Func, name: str, t: Type | None, given: Collection[Type | None]) -> Type | None:
    if present(t) != FLOAT or INT not in given or not (number_tested(func, name) or only_shown(cx, func, name)):
        return t
    both = UnionT((INT, FLOAT))
    return OptT(both) if isinstance(t, OptT) else both


def param_fix(cx: FnCtxt, func: Func, arg: ast.arg) -> Fix:
    compared = compared_class(func, arg)
    if compared is not None:
        text = cx.errors.show(compared)
        return type_fix(cx.errors, param_edit(func, arg, text), "the class it compares with")
    passed = passed_to(cx, func, arg)
    options = option_types(cx, func, arg, passed)
    if len(options) > 1 and all(json_shaped(t, record_names(cx)) for t in options):
        return type_fix(cx.errors, param_edit(func, arg, show(JSONV)), "the type of options that differ in type")
    held = joined_types(cx, passed)
    if len(held) > 1:
        return several(cx, held, "its calls pass")
    told = cx.guessed.get(span_of(arg))
    t = held[0] if held else None if isinstance(told, NewT) else type_from_uses(cx, func, arg.arg)
    t = told_apart(cx, func, arg.arg, t, passed)
    if t is None or (told is not None and told != t):
        return from_operations(cx, func, arg, NONE in passed)
    t = described(loose_annotation(arg), any_length(default_of(func, arg), t))
    if t is None:
        return written_by_hand(cx, func, arg, NONE in passed)
    text = in_signature(cx.errors, func, OptT(t) if NONE in passed and not isinstance(t, OptT) else t)
    each = (
        "the type of each value its calls pass"
        if arg in (func.node.args.vararg, func.node.args.kwarg)
        else "the type its calls pass"
    )
    return listed_default(cx, func, arg, t, type_fix(cx.errors, param_edit(func, arg, text), each))

import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.key_calls import defaulted_get
from typethon.middle.near_names import written_names
from typethon.middle.program import FunctionValue, Rewrite
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    LOST,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DynT,
    EnumT,
    FnT,
    IterT,
    LitT,
    Mode,
    NeverT,
    OpaqueT,
    OptT,
    ParamT,
    TaskT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    falsy_when_empty,
    has_error,
    immutable,
    is_copy,
    leaves_64_bits,
    may_be_empty,
    member_for,
    member_help,
    members_of,
    parts_of,
    present,
    refined_slot,
    required_type,
    sequenced,
    show,
    sized,
    stored,
    wrapped_by,
    zero_is_false,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import called_name, empty_set, empty_table
from typethon.syntax.expressions import access_path, is_none
from typethon.syntax.new_nodes import called, conjunction, is_present
from typethon.typeck.annotations import PINNED, converted_fix
from typethon.typeck.any_conversions import any_conversion, forget_conversion, json_conversion, json_hint, mixed_display
from typethon.typeck.any_copies import note_shown, note_taken
from typethon.typeck.any_paths import any_owned
from typethon.typeck.any_values import opening, rewrap
from typethon.typeck.arguments import read_again
from typethon.typeck.assignments import assign_value, note_change
from typethon.typeck.attributes import infer_Attribute
from typethon.typeck.awaits import infer_Await, unconsumed
from typethon.typeck.callee import infer_Call
from typethon.typeck.conditions import each_branch, narrowing, union_truth
from typethon.typeck.constant_tests import stands_as_test, without_truth
from typethon.typeck.copying import copied_value, owner_first
from typethon.typeck.dispatch import member_target, moved_whole, opened, rebased, stand_in, takes_whole, widened
from typethon.typeck.displays import (
    infer_Dict,
    infer_DictComp,
    infer_GeneratorExp,
    infer_ListComp,
    infer_Set,
    infer_SetComp,
    infer_Tuple,
)
from typethon.typeck.distinct import kept_apart, require_fit
from typethon.typeck.exception_values import exception_conversion
from typethon.typeck.fstrings import infer_JoinedStr
from typethon.typeck.function_values import infer_FunctionValue, lent_function, unlent
from typethon.typeck.joined_lists import infer_joined, infer_listed
from typethon.typeck.joins import any_beside, branches_joined, compared_too, either_type, item_joined, sides
from typethon.typeck.lineage import method_named, no_truth_method
from typethon.typeck.method_calls import operator_call
from typethon.typeck.method_values import function_from
from typethon.typeck.mixed_displays import as_any
from typethon.typeck.mixins import stub_fix
from typethon.typeck.narrowing import end_picked, kill_assigned, kill_paths, narrow, path_key, told_values
from typethon.typeck.never_returns import require_ending
from typethon.typeck.open_objects import is_open
from typethon.typeck.open_steps import give_left, refuse_kept, refuse_one_open, tell_choices
from typethon.typeck.open_types import PARTIALS, asked_early, fill_expected, needs_optional
from typethon.typeck.operators import infer_Compare, infer_UnaryOp
from typethon.typeck.places import (
    gives_place,
    holds_none,
    is_variable_place,
    kept_by_owner,
    lost_change,
    name_type,
    reads_of,
    variable_place,
)
from typethon.typeck.refinements import joined
from typethon.typeck.returns import VIEWED
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.typeck.union_members import of_each_member
from typethon.typeck.variables import held_read

DISPLAYS: dict[type, str] = {ast.List: "list", ast.Dict: "dict", ast.Set: "set", ast.Tuple: "tuple"}
COMPREHENSIONS: dict[type, str] = {ast.ListComp: "list", ast.DictComp: "dict", ast.SetComp: "set"}
ATOMS = ast.Name | ast.Attribute | ast.Call | ast.Subscript | ast.Constant


def infer_Starred(cx: FnCtxt, e: ast.Starred, expected: Type | None, use: Mode) -> Type:
    raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`*` unpacks a tuple only into the `*args` parameter of a function")


def displayed(e: ast.expr, expected: Type | None) -> Type | None:
    return member_for(DISPLAYS.get(type(e), called_name(e) or "set"), expected)


def lent_moved(cx: FnCtxt, e: ast.expr, t: Type) -> CompileError:
    text = source_text(e.func if isinstance(e, ast.Call) else e)
    if defaulted_get(e, cx.calls):
        message = f"`{text}` with a default gives the stored value or a default made here, so it cannot be moved"
    else:
        message = f"`{text}` lends a value stored elsewhere, as CPython returns the stored object, "
        message += "so it cannot be moved"
    fix = owner_first(cx, e) or copied_value(cx, e, t) or help_only("bind it to a new name and read it")
    return error_at(e, Code.MOVE_OUT_OF_BORROW, message, fix)


def copied_as_json(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None) -> bool:
    return e in cx.discarded | cx.given_back or (present(expected) == JSONV and present(t) != JSONV)


def always_answered(cx: FnCtxt, test: ast.expr, t: Type) -> Fix:
    known = t == NONE or (isinstance(t, ClassT | DynT | EnumT | OpaqueT) and tests_presence(cx, t))
    fix = without_truth(cx, test, t != NONE, not isinstance(t, DynT)) if known else None
    return fix or help_only("remove the test, or compare the value")


def false_member(cx: FnCtxt, t: Type | None) -> str | None:
    enum = cx.enums[t.name] if isinstance(t, EnumT) else None
    if t is None or enum is None or not enum.mixin:
        return None
    held = zip(enum.members, enum.values, strict=True)
    return next((f"{show(t)}.{name}" for name, value in held if not value), None)


def compared_with_false(cx: FnCtxt, test: ast.expr, t: Type) -> Fix | None:
    operand = source_text(test) if isinstance(test, ATOMS) else f"({source_text(test)})"
    member = false_member(cx, present(t))
    if member is not None:
        tested = f"{operand} not in (None, {member})" if isinstance(t, OptT) else f"{operand} != {member}"
        kind, message = Applicability.SAFE, f"compare it with what is false: `{tested}`"
    elif isinstance(t, OptT):
        tested = f"{operand} is not None"
        kind, message = Applicability.UNSAFE, f"test for None: `{tested}`"
    else:
        return member_help(t)
    unnamed = member is not None and not written_names(cx.errors, test, [member.partition(".")[0]])
    apart = unnamed or isinstance(present(t), UnionT) or not stands_as_test(cx, test)
    return help_only(message) if apart else Fix(message, kind, (replaced(test, tested),))


def condition_error(cx: FnCtxt, test: ast.expr, t: Type) -> CompileError:
    if isinstance(t, OptT | UnionT) or false_member(cx, t) is not None:
        message = f"typethon does not test whether {show(t)} is true"
        return error_at(test, Code.IMPLICIT_TRUTHINESS, message, compared_with_false(cx, test, t))
    always = "false" if t == NONE else "true"
    message = f"a condition must be a value that can be false, and every {show(t)} is {always}"
    return error_at(test, Code.IMPLICIT_TRUTHINESS, message, always_answered(cx, test, t))


def condition(cx: FnCtxt, test: ast.expr) -> None:
    if isinstance(test, ast.BoolOp):
        cx.tests.add(test)
    cx.hinted.add(test)
    if asked_early(cx, test):
        return
    t = expr(cx, test, BOOL, Mode.READ)
    if zero_is_false(t) or sized(t) or (isinstance(t, OptT) and tests_presence(cx, t.inner)):
        cx.truthy.add(test)
    elif object_truth(cx, test, t) or optional_truth(cx, test, t) or union_truth(cx, test, t) or t == BOOL:
        return
    elif isinstance(t, UnionT) and may_be_empty(t) and tests_presence(cx, t):
        cx.truthy.add(test)
    else:
        raise condition_error(cx, test, t)


def tests_presence(cx: FnCtxt, t: Type) -> bool:
    if isinstance(t, EnumT):
        enum = cx.enums[t.name]
        return not enum.mixin or all(enum.values)
    if isinstance(t, ClassT | DynT):
        return no_truth_method(cx, t)
    if isinstance(t, UnionT):
        return all(tests_presence(cx, m) for m in t.members)
    return isinstance(t, OpaqueT | FnT | BoxFnT | TaskT) or falsy_when_empty(t)


def optional_truth(cx: FnCtxt, test: ast.expr, t: Type) -> bool:
    if not isinstance(t, OptT) or no_truth_method(cx, t.inner):
        return False
    if isinstance(test, ast.NamedExpr):
        first, again = read_again(cx, test), read_again(cx, test.target)
    else:
        first, again = reads_of(cx, test, 2) if path_key(cx, test) is not None else held_read(cx, test, 2)
    present = is_present(first, test)
    both = conjunction([present, again], test)
    condition(cx, both)
    cx.truths[test] = Rewrite(both)
    return True


def object_truth(cx: FnCtxt, test: ast.expr, t: Type) -> bool:
    if is_open(t):
        made = called("bool", [test], test)
        expr(cx, made, None, Mode.READ)
        cx.truths[test] = Rewrite(made)
        return True
    for name in ("__bool__", "__len__"):
        if method_named(cx, t, name) is not None:
            call, _ = operator_call(cx, test, name, [test], t)
            sized_object = name == "__len__"
            cx.truths[test] = Rewrite(call, nonzero=sized_object, length=sized_object)
            return True
    return False


def given_to_lost(cx: FnCtxt, e: ast.expr, use: Mode) -> Type:
    cx.errors.broken.add(cx.current().node)
    read = isinstance(e, ast.Call | ast.Name | ast.Attribute | ast.Subscript | ast.JoinedStr)
    defined = isinstance(e, ast.Name) and (e.id in cx.funcs or e.id in cx.classes)
    if read and not defined and not empty_table(e):
        infer(cx, e, None, use)
    return LOST


def lent_to_refill(cx: FnCtxt, e: ast.expr, expected: OptT | UnionT | LitT) -> None:
    key = path_key(cx, e)
    held = None if key is None else cx.narrowed.get(key)
    kill_paths(cx, {key}, set())
    cx.refilled.add(e)
    known = held == expected or (isinstance(expected, UnionT) and held in expected.members)
    if key is not None and known and variable_place(cx, e) == OptT(expected):
        narrow(cx, {key: expected})


def expr(cx: FnCtxt, e: ast.expr, expected: Type | None, use: Mode) -> Type:
    if expected == LOST:
        return given_to_lost(cx, e, use)
    if use is Mode.INOUT and isinstance(expected, OptT | UnionT | LitT):
        lent_to_refill(cx, e, expected)
    if use is Mode.READ and isinstance(e, VIEWED):
        cx.viewable.add(e)
    if expected is not None:
        forget_conversion(cx, e)
    note_shown(cx, e, use)
    t = infer(cx, e, cx.declared.get(e) if expected is None else expected, use)
    t = absent_as(cx, e, of_each_member(cx, e, t, expected, use), expected, use)
    end_picked(cx, e)
    if cx.errors.found and has_error(t):
        raise CompileError()
    if isinstance(t, IterT) and e not in cx.pinned and t.item != LOST:
        raise error_at(
            e,
            Code.PINNED_ITERATOR,
            "an iterator can only be stored in a variable, looped over with `for` or passed to `next`",
            help_only(PINNED),
        )
    if isinstance(t, CoroT):
        unconsumed(cx, e)
    refuse_kept(cx, e, t, use)
    t = any_owned(cx, e, t, expected, use)
    if e in cx.lookups and use is Mode.OWN and not copied_as_json(cx, e, t, expected):
        raise lent_moved(cx, e, t)
    cx.types[e] = t
    cx.uses[e] = use
    if isinstance(t, NeverT):
        cx.never.add(e)
        return t
    t = stand_in(cx, e, t, member_target(cx, t, expected), use)
    kept_apart(cx, e, t, expected)
    t = t if use is Mode.INOUT or not awaits_literal(t, expected) else told_values(cx, e) or t
    given, t = t, refined_slot(e, t, expected)
    require_fit(cx, e, given if use is Mode.INOUT else t, expected, use)
    t = json_conversion(cx, e, t, expected, use) or coerce(cx, e, t, expected, use)
    note_taken(cx, e, use)
    return t


def awaits_literal(t: Type, expected: Type | None) -> bool:
    held = [] if expected is None else [expected, *members_of(required_type(expected))]
    return any(isinstance(m, LitT) and m == t for m in held)


def absent_as(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
    cx.absent.discard(e)
    lent = use is Mode.OWN and not immutable(t) and kept_by_owner(cx, e)
    fits = expected == NONE or (isinstance(expected, OptT) and (expected != t or lent))
    if expected is None or not fits or use is Mode.INOUT or not isinstance(t, OptT) or takes_whole(t, expected):
        return t
    if not holds_none(cx, e, {}):
        return t
    cx.absent.add(e)
    return expected


def converted_type(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    require_ending(e, t, expected)
    exception = exception_conversion(cx, e, t, expected, use)
    if exception is not None:
        return exception
    if e in cx.opened_reads and expected is not None and wrapped_by(t, expected):
        return rewrap(cx, e, expected)
    changed = widened(cx, e, t, expected, use) or rebased(cx, e, t, expected, use)
    return changed or opened(cx, e, t, expected, use)


def read_as_value(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
    if not isinstance(t, EnumT) or use is Mode.INOUT or not cx.enums[t.name].stands_for(expected):
        return t
    cx.value_reads[e] = cx.enums[t.name].value_type()
    return cx.value_reads[e]


def coerce(cx: FnCtxt, e: ast.expr, given: Type, expected: Type | None, use: Mode) -> Type:
    t = read_as_value(cx, e, given, expected, use)
    converted = converted_type(cx, e, t, expected, use)
    if converted is not None:
        return converted
    if isinstance(t, ParamT) and isinstance(expected, ClassT | DynT) and cx.bounds.get(t.name) == expected.name:
        return expected
    if isinstance(t, ClosureT | BoxFnT) and isinstance(expected, FnT):
        return lent_function(cx, e, t, expected)
    if wrapped_by(t, expected) and use is not Mode.INOUT:
        assert isinstance(expected, OptT | UnionT)
        lent = gives_place(cx, e) or e in cx.lookups
        if (use is Mode.READ and not is_copy(t) and lent) or e in cx.views:
            cx.views[e] = expected
        else:
            cx.wraps[e] = expected
        return expected
    if use is Mode.INOUT and defaulted_get(e, cx.calls):
        raise error_at(
            e,
            Code.INVALID_INOUT,
            "a change through `get` with a default reaches the stored value only when the key exists",
            help_only("use `setdefault(k, default)`, which stores the default, or bind the result to a name first"),
        )
    if use is Mode.INOUT and not is_variable_place(cx, e) and e not in cx.lookups:
        if e in cx.temporaries:
            return t
        message = "an inout argument must be a variable, a field or a list element"
        raise error_at(e, Code.INVALID_INOUT, message, lost_change(cx, access_path(e)[0]))
    if use is Mode.INOUT:
        note_change(cx, e)
    return t


def infer(cx: FnCtxt, e: ast.expr, expected: Type | None, use: Mode) -> Type:
    handler = EXPRESSIONS.get(type(e))
    if handler is None:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported expression `{source_text(e)}`")
    if isinstance(e, ast.List | ast.Dict | ast.Set | ast.Tuple) or empty_set(e):
        expected = displayed(e, json_hint(cx, e, expected))
    if isinstance(e, ast.ListComp | ast.DictComp | ast.SetComp):
        expected = member_for(COMPREHENSIONS[type(e)], expected)
    if expected is None and isinstance(e, ast.List | ast.Dict):
        return mixed_display(cx, e, lambda hint: handler(cx, e, hint, use))
    opened = opening(cx, e, expected, use)
    if opened is not None:
        handler(cx, e, None, Mode.READ)
        return any_conversion(cx, e, *opened)
    return handler(cx, e, expected, use)


def infer_Constant(cx: FnCtxt, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
    if e.value is not None:
        return type_of_constant(cx, e)
    if isinstance(expected, OptT):
        return expected
    if expected in (JSONV, NONE):
        return NONE
    raise needs_optional(e, as_any(cx, e))


def infer_Name(cx: FnCtxt, e: ast.Name, expected: Type | None, use: Mode) -> Type:
    made = function_from(cx, e, expected, use)
    if made is not None:
        return made
    if expected is not None and expected != BOOL:
        fill_expected(cx, e, expected)
    t = name_type(cx, e)
    unlent(cx, e, t, expected, use)
    if t == EXCEPTION and use is Mode.OWN:
        cx.handed.setdefault(cx.bindings.key(e), []).append(e)
    return moved_whole(cx, e, t, expected) if use is Mode.OWN else t


def infer_NamedExpr(cx: FnCtxt, e: ast.NamedExpr, expected: Type | None, use: Mode) -> Type:
    assign_value(cx, e.target, e.value, cx.hints.get(e))
    kill_paths(cx, {path_key(cx, e.target)}, set())
    cx.uses[e.target] = use
    return infer_Name(cx, e.target, expected, use)


def infer_BoolOp(cx: FnCtxt, e: ast.BoolOp, expected: Type | None, use: Mode) -> Type:
    saved = dict(cx.narrowed)
    for v in e.values:
        bool_operand(cx, e, v)
        when_true, when_false = narrowing(cx, v)
        narrow(cx, when_true if isinstance(e.op, ast.And) else when_false)
    cx.narrowed = saved
    kill_assigned(cx, [e])
    return BOOL


def bool_operand(cx: FnCtxt, e: ast.BoolOp, v: ast.expr) -> None:
    if e in cx.tests:
        condition(cx, v)
        return
    cx.hinted.add(v)
    if expr(cx, v, BOOL, Mode.READ) == BOOL:
        return
    first = source_text(e.values[0])
    if isinstance(e.op, ast.Or):
        raise error_at(
            v,
            Code.IMPLICIT_TRUTHINESS,
            "`or` gives back one of its operands in CPython",
            compared_too(e) or help_only(f"write `{first} if {first} else ...`"),
        )
    raise error_at(
        v,
        Code.IMPLICIT_TRUTHINESS,
        "`and` gives back one of its operands in CPython",
        help_only(f"write `... if {first} else {first}`"),
    )


def infer_IfExp(cx: FnCtxt, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
    t = type_of_branches(cx, e, expected, use)
    kill_assigned(cx, [e])
    return t


def type_of_branches(cx: FnCtxt, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
    tell_choices(cx, e, expected)
    condition(cx, e.test)
    if expected is not None:
        give_left(cx, e, expected)
    narrowed = narrowing(cx, e.test)
    if e in cx.mixed:
        cx.mixed |= {e.body, e.orelse}
    expected = expected or spread(cx, e, narrowed) or beside_empty(cx, e, use, narrowed) or tuple_branches(cx, e)
    optional = None if expected is not None else optional_branches(cx, e, use, narrowed)
    if optional is not None:
        return optional
    body = branch_type(cx, e.body, expected, use, narrowed[0])
    apart = isinstance(body, NeverT) or (e in cx.mixed and isinstance(e.orelse, ast.IfExp))
    apart = apart or not admitted_beside(e.orelse, body)
    wanted = body if unfit_beside(cx, e.orelse, body, expected) else expected or (None if apart else body)
    orelse = branch_type(cx, e.orelse, wanted, use, narrowed[1])
    if expected is None and any_beside(cx, e.orelse, body):
        return infer_IfExp(cx, e, JSONV, use)
    return joined_branches(cx, e, (body, orelse), expected, use)


def admitted_beside(e: ast.expr, beside: Type) -> bool:
    return not isinstance(beside, LitT) or (isinstance(e, ast.Constant) and e.value in beside.values)


def unfit_beside(cx: FnCtxt, e: ast.expr, beside: Type, expected: Type | None) -> bool:
    if expected is None or not empty_table(e) or not isinstance(beside, PARTIALS[type(e)][0]):
        return False
    return not isinstance(displayed(e, json_hint(cx, e, expected)), type(beside))


def joined_branches(cx: FnCtxt, e: ast.IfExp, types: tuple[Type, Type], expected: Type | None, use: Mode) -> Type:
    body, orelse = types
    if body != orelse and orelse == OptT(body):
        return coerce(cx, e.body, body, orelse, use)
    if expected is not None and orelse != JSONV and body == OptT(orelse):
        return coerce(cx, e.orelse, orelse, body, use)
    if isinstance(body, NeverT) or isinstance(orelse, NeverT):
        return orelse if isinstance(body, NeverT) else body
    if body == orelse:
        return body if expected is not None else joined(body, orelse)
    either = one_of_both(cx, e, body, orelse) if expected is None else None
    if either is not None:
        return infer_IfExp(cx, e, either, use)
    message = f"{sides(e)} must have one type, got {show(body)} and {show(orelse)}"
    fix = compared_too(e) or converted_fix(e.orelse, orelse, body) or converted_fix(e.body, body, orelse)
    raise error_at(e, Code.MISMATCHED_TYPES, message, fix)


def empty_tuple(e: ast.expr) -> bool:
    return isinstance(e, ast.Tuple) and not e.elts


def spread(cx: FnCtxt, e: ast.IfExp, narrowed: tuple[Narrowed, Narrowed]) -> Type | None:
    other = e.orelse if empty_tuple(e.body) else e.body if empty_tuple(e.orelse) else None
    if not isinstance(other, ast.Tuple) or not other.elts:
        return None
    t = branch_type(cx, other, None, Mode.READ, narrowed[0] if other is e.body else narrowed[1])
    items = set(parts_of(t)) if sequenced(t) else set()
    return VarTupleT(items.pop()) if len(items) == 1 else None


def tuple_branches(cx: FnCtxt, e: ast.IfExp) -> Type | None:
    rows = [branch.elts for branch in (e.body, e.orelse) if isinstance(branch, ast.Tuple)]
    items = [item for row in rows for item in row]
    if len(rows) != 2 or len(rows[0]) != len(rows[1]) or not any(map(is_none, items)):
        return None
    if any(isinstance(item, ast.Starred) or empty_table(item) for item in items):
        return None

    def types_of(branch: ast.expr) -> list[Type]:
        held = branch.elts if isinstance(branch, ast.Tuple) else []
        return [NONE if is_none(item) else stored(expr(cx, item, None, Mode.READ), item) for item in held]

    body, orelse = each_branch(cx, e, types_of)
    joined = [slot_type(cx, one, other) for one, other in zip(body, orelse, strict=True)]
    known = [t for t in joined if t is not None]
    return TupleT(tuple(known)) if len(known) == len(joined) else None


def slot_type(cx: FnCtxt, one: Type, other: Type) -> Type | None:
    if NONE in (one, other):
        held = other if one == NONE else one
        return None if held == NONE else held if isinstance(held, OptT) else OptT(held)
    return one if one == other else item_joined(cx, one, other)


def one_of_both(cx: FnCtxt, e: ast.IfExp, body: Type, orelse: Type) -> Type | None:
    refuse_one_open(e, body, orelse)
    if e in cx.mixed:
        return JSONV if JSONV in (present(body), present(orelse)) else either_type(cx, e, body, orelse)
    wider = any_length(body, orelse)
    if wider is not None and isinstance(e.body if wider == orelse else e.orelse, ast.Tuple):
        return wider
    return branches_joined(cx, e, body, orelse)


def beside_empty(cx: FnCtxt, e: ast.IfExp, use: Mode, narrowed: tuple[Narrowed, Narrowed]) -> Type | None:
    if not empty_table(e.body) or empty_table(e.orelse) or is_none(e.orelse):
        return None
    return stored(branch_type(cx, e.orelse, None, use, narrowed[1]), e.orelse)


def any_length(one: Type, other: Type) -> Type | None:
    for fixed, wide in ((one, other), (other, one)):
        if isinstance(fixed, TupleT) and isinstance(wide, VarTupleT) and set(fixed.elems) <= {wide.elem}:
            return wide
    return None


def optional_branches(cx: FnCtxt, e: ast.IfExp, use: Mode, narrowed: tuple[Narrowed, Narrowed]) -> Type | None:
    nones = [b for b, names in zip((e.body, e.orelse), narrowed, strict=True) if holds_none(cx, b, names)]
    if len(nones) != 1:
        return None
    other = e.orelse if nones[0] is e.body else e.body
    t = stored(branch_type(cx, other, None, use, narrowed[0] if other is e.body else narrowed[1]), other)
    optional = t if isinstance(t, OptT) else OptT(t)
    coerce(cx, other, t, optional, use)
    branch_type(cx, nones[0], optional, use, narrowed[0] if nones[0] is e.body else narrowed[1])
    return optional


def branch_type(cx: FnCtxt, e: ast.expr, expected: Type | None, use: Mode, names: Narrowed) -> Type:
    saved = dict(cx.narrowed)
    narrow(cx, names)
    t = expr(cx, e, expected, use)
    cx.narrowed = saved
    return t


def infer_Yield(cx: FnCtxt, e: ast.Yield, expected: Type | None, use: Mode) -> Type:
    raise error_at(
        e,
        Code.INVALID_GENERATOR,
        "`yield` is a statement of its own; a generator takes no value sent in",
    )


def infer_Lambda(cx: FnCtxt, e: ast.Lambda, expected: Type | None, use: Mode) -> Type:
    raise error_at(
        e, Code.UNSUPPORTED_SYNTAX, "a lambda is supported only as the `key` of sorted, list.sort, min and max"
    )


def type_of_constant(cx: FnCtxt, e: ast.Constant) -> Type:
    v = e.value
    if isinstance(v, bool):
        return BOOL
    if isinstance(v, int):
        if leaves_64_bits(v):
            raise error_at(e, Code.INTEGER_OVERFLOW, "integer literal does not fit in 64 bits")
        return INT
    if isinstance(v, float):
        return FLOAT
    if isinstance(v, str):
        return STR
    if isinstance(v, bytes):
        return BYTES
    raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported literal `{source_text(e)}`", stub_fix(cx, e))


EXPRESSIONS: dict[type[ast.expr], Callable[..., Type]] = {
    ast.Attribute: infer_Attribute,
    ast.Await: infer_Await,
    ast.BinOp: infer_joined,
    ast.BoolOp: infer_BoolOp,
    ast.Call: infer_Call,
    ast.Compare: infer_Compare,
    ast.Constant: infer_Constant,
    ast.Dict: infer_Dict,
    ast.DictComp: infer_DictComp,
    FunctionValue: infer_FunctionValue,
    ast.GeneratorExp: infer_GeneratorExp,
    ast.IfExp: infer_IfExp,
    ast.JoinedStr: infer_JoinedStr,
    ast.Lambda: infer_Lambda,
    ast.List: infer_listed,
    ast.ListComp: infer_ListComp,
    ast.Name: infer_Name,
    ast.NamedExpr: infer_NamedExpr,
    ast.Set: infer_Set,
    ast.SetComp: infer_SetComp,
    ast.Starred: infer_Starred,
    ast.Subscript: infer_Attribute,
    ast.Tuple: infer_Tuple,
    ast.UnaryOp: infer_UnaryOp,
    ast.Yield: infer_Yield,
}

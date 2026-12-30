import ast
from collections.abc import Sequence
from functools import partial
from typing import NoReturn

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CompileError,
    Edit,
    Fix,
    error_at,
    help_only,
    readonly_fix,
    readonly_value,
    replaced,
)
from typethon.middle.function_names import FIELD_LOCAL, INIT, KEY_LOCAL
from typethon.middle.natives import COPIED
from typethon.middle.program import FnDef, Func, Var
from typethon.middle.shared_copies import copied_items
from typethon.middle.special import family, frozen_field
from typethon.middle.types import (
    FLOAT,
    INT,
    JSONV,
    NONE,
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    VarTupleT,
    immutable,
    is_copy,
    kept_nothing,
    lendable_type,
    lent_empty,
    misfit,
    present,
    sequenced,
    show,
)
from typethon.syntax.annotation_parts import subscripted_name
from typethon.syntax.astutil import hand_on, source_text, stands_for
from typethon.syntax.comprehensions import filtered_list
from typethon.syntax.expressions import (
    access_path,
    dotted_name,
    is_none,
    leaves,
    named,
    same_expression,
    takes_slice,
)
from typethon.syntax.new_nodes import called
from typethon.syntax.rebinding import start, statement_at
from typethon.syntax.walk import children, own_nodes, walk
from typethon.typeck.annotations import unassignable
from typethon.typeck.choices import Again
from typethon.typeck.conditions import each_branch, each_leaf
from typethon.typeck.copying import copied_value
from typethon.typeck.exception_values import names_owner
from typethon.typeck.instance_tests import read_as
from typethon.typeck.mixed_displays import stored_as_any
from typethon.typeck.narrowing import is_opened, kill_paths, path_key
from typethon.typeck.none_arguments import filled_bounds
from typethon.typeck.open_steps import tell_choices
from typethon.typeck.open_types import (
    awaiting,
    fill_by_assignment,
    fill_dict,
    loosen,
    partial_kind,
    starts_partial,
    stored_value,
)
from typethon.typeck.places import (
    awaited_lender,
    called_function,
    is_variable_place,
    lends,
    lends_default,
    name_type,
    only_lends,
    owner_type,
    place_type,
    remember_optional,
    slice_bounds,
    unknown,
)
from typethon.typeck.renames import NEW, misdeclared, reassigned, rebinding, redeclared, rename, turned_float
from typethon.typeck.returns import is_view, lendable, lent_value
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.typeck.variables import declare, module_value, named_variable, variable, visible

TABLES = (ListT, DictT, SetT)
STORED = "a field or a list element"
AS_GIVEN = "as_given"


def read_from(value: ast.AST) -> list[ast.Name]:
    if isinstance(value, ast.Name):
        return [value]
    parts = [value.value] if isinstance(value, ast.Subscript) else children(value)
    return [name for part in parts for name in read_from(part)]


def binding(n: ast.AST) -> tuple[ast.expr | None, ast.expr | None]:
    if isinstance(n, ast.For | ast.comprehension):
        return n.target, n.iter
    if isinstance(n, ast.Assign):
        return n.targets[0], n.value
    return (n.target, n.value) if isinstance(n, ast.AnnAssign) else (None, None)


def quiet(e: ast.expr) -> bool:
    nodes = list(walk(e))
    calls = [n.func for n in nodes if isinstance(n, ast.Call)]
    return not any(isinstance(n, ast.Await) for n in nodes) and all(
        named(f, ("len", "str", "int", "sum")) for f in calls
    )


def held_among(found: Sequence[Type | None]) -> Type | None:
    return next((present(t) for t in found if t != NONE), None)


def assign_value(cx: FnCtxt, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
    if isinstance(target, ast.Name):
        assign_name(cx, target, value, annot)
        return
    assign_place(cx, target, value)


def same_kind(t: Type, declared: Type) -> bool:
    return t == declared and show(t) == show(declared)


def called_alone(cx: FnCtxt, target: ast.Name, value: ast.expr) -> tuple[Edit, ...]:
    call, s = stands_for(value), statement_at(cx.errors.text_at(target), start(target))
    changed = call.func.value if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) else None
    alone = isinstance(s, ast.Assign) and same_expression(s.targets, [changed])
    return (replaced(s, source_text(value)),) if s is not None and alone else ()


def result_kept(cx: FnCtxt, target: ast.Name, value: ast.expr, expected: Type | None) -> Type:
    t = cx.enter.expr(cx, value, expected, Mode.OWN)
    if t == NONE:
        raise kept_nothing(value, called_alone(cx, target, value))
    return t


def given_value(cx: FnCtxt, target: ast.Name, value: ast.expr, expected: Type | None) -> Type:
    try:
        return result_kept(cx, target, lendable(cx, value), expected)
    except CompileError:
        if expected is None:
            raise
        t = new_type_of(cx, value)
        if t is None or same_kind(t, expected):
            raise
        turns_optional(cx, target, t, expected)
        raise rebinding(cx, target, value, t, expected) from None


def turns_optional(cx: FnCtxt, target: ast.Name, given: Type, held: Type) -> None:
    var = variable(cx, target)[1]
    if var is not None and given == OptT(held):
        becomes_none(cx, target, var)


def new_type_of(cx: FnCtxt, value: ast.expr) -> Type | None:
    try:
        return stored_value(cx, lendable(cx, value), None)
    except CompileError:
        return None


def starts_as_none(cx: FnCtxt, target: ast.Name) -> bool:
    func, name = cx.current(), cx.bindings.key(target)
    waiting = func.waiting.get(name) if func.name == INIT else awaiting(cx, target, name)
    return waiting is not None and is_none(waiting[1])


def note_given(cx: FnCtxt, target: ast.Name, given: Type | None) -> None:
    cx.given_values.setdefault(cx.bindings.key(target), []).append(given)


def note_value(cx: FnCtxt, target: ast.Name, value: ast.expr) -> None:
    if starts_as_none(cx, target) and not is_none(value):
        note_given(cx, target, new_type_of(cx, value))


def require_replaceable(target: ast.Name, var: Var | None) -> None:
    if var is not None and var.kind is Kind.INOUT and isinstance(var.type, DynT):
        raise error_at(
            target,
            Code.INVALID_ASSIGNMENT,
            f"inout `{target.id}` may be a subclass object the caller passed as `{var.type.name}`, "
            "so it changes field by field and is not replaced whole",
            help_only(f"assign the fields of `{target.id}`"),
        )


def assign_name(cx: FnCtxt, target: ast.Name, value: ast.expr, annot: Type | None) -> None:
    note_value(cx, target, value)
    var = variable(cx, target)[1] or module_value(cx, target)
    if annot is not None:
        cx.choices.declared.add(cx.bindings.key(target))
    annot = annot or learned_type(cx, target, var)
    if starts_none(cx, target, value, var, annot) or starts_partial(cx, target, value, var, annot):
        return
    if var is None and annot is None and cx.bindings.key(target) in cx.partial:
        fill_by_assignment(cx, target, value)
        return
    if var is not None and annot is not None and annot != var.type:
        raise redeclared(cx, target, annot, var.type)
    require_replaceable(target, var)
    tell_choices(cx, value, annot or (var.type if var else None))
    if borrows_slot(cx, target):
        borrow_slot(cx, target, value, annot or (var.type if var else None))
        return
    if not target.id.startswith((FIELD_LOCAL, KEY_LOCAL)) and borrows(cx, var, value, annot):
        borrow_name(cx, target, value, var)
        return
    learn_borrow(cx, target, value)
    note_change(cx, target)
    note_recut(cx, target, value)
    if isinstance(value, ast.Call):
        cx.pinned.add(value)
    bind_local(cx, target, var, new_value(cx, target, value, var, annot), list_kind(cx, target, var, value))
    if isinstance(value, ast.Dict) and annot is None:
        cx.displays[cx.bindings.key(target)] = value


def new_value(cx: FnCtxt, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> Type:
    expected = annot or (var.type if var else None)
    t = given_value(cx, target, value, expected) if annot is None else stored_value(cx, lendable(cx, value), expected)
    if expected is not None and t != expected:
        turns_optional(cx, target, t, expected)
        raise rebinding(cx, target, value, t, expected) if annot is None else misdeclared(cx, target, value, t, annot)
    if var is not None and var.kind is Kind.READ and not immutable(var.type):
        raise reassigned(cx, target, var.type)
    return expected or t


def borrows_slot(cx: FnCtxt, target: ast.Name) -> bool:
    return cx.choices.borrows(cx.bindings.key(target))


def starts_none(cx: FnCtxt, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
    func, name = cx.current(), cx.bindings.key(target)
    if var is not None and var.type == NONE and annot is None and not is_none(value):
        learn_optional(cx, target, value)
    if var is not None and annot is None and is_none(value):
        becomes_none(cx, target, var)
    if var is None and annot is None and is_none(value) and func.name == INIT and name in cx.module.values:
        func.waiting[name] = (target, value)
        cx.poisoned.add(name)
        return True
    if annot is not None or not is_none(value) or func.name == INIT or (var is not None and var.type != NONE):
        return False
    cx.nones.setdefault(name, value)
    bind_local(cx, target, var, read_as(cx, value, NONE))
    return True


def learned_type(cx: FnCtxt, target: ast.Name, var: Var | None) -> Type | None:
    name = cx.bindings.key(target)
    if var is not None or name in cx.partial:
        return None
    found = cx.choices.optional.get(name)
    return OptT(found) if found is not None else cx.choices.tables.get(name)


def becomes_none(cx: FnCtxt, target: ast.Name, var: Var) -> None:
    if var.kind is Kind.LOCAL and not isinstance(var.type, OptT) and cx.bindings.key(target) not in cx.choices.declared:
        remember_optional(cx, target, var.type)


def learn_optional(cx: FnCtxt, target: ast.Name, value: ast.expr) -> None:
    name = cx.bindings.key(target)
    given = [end for end in leaves(value) if not is_none(end)] if reads_key(cx, value, name) else []
    for end in given:
        t = None if reads_key(cx, end, name) else new_type_of(cx, end)
        if t is not None:
            remember_optional(cx, target, t)
    remember_optional(cx, target, stored_value(cx, value, None))


def reads_key(cx: FnCtxt, e: ast.expr, name: str) -> bool:
    return any(isinstance(n, ast.Name) and cx.bindings.key(n) == name for n in walk(e))


def note_recut(cx: FnCtxt, target: ast.expr, value: ast.expr) -> None:
    source = value.value if takes_slice(value) else filtered_list(value)
    if source is None or dotted_name(source) is None or not same_expression(source, target):
        return
    var = named_variable(cx, target) if isinstance(target, ast.Name) else None
    if not isinstance(target, ast.Name) or (var is not None and var.kind in (Kind.LOCAL, Kind.OWN)):
        cx.recut.add(value)


def list_kind(cx: FnCtxt, target: ast.Name, var: Var | None, value: ast.expr) -> Kind:
    held = named_variable(cx, value) if isinstance(value, ast.Name) and var is not None else None
    passed = held is not None and held.kind is Kind.VIEW
    lent = lent_value(cx, value) or passed
    if var is not None and (var.kind is Kind.VIEW) != lent:
        raise item_ownership(cx, target, value, lent)
    if passed:
        hand_on(value)
    return Kind.VIEW if lent else Kind.LOCAL


def lendable_part(cx: FnCtxt, value: ast.expr) -> bool:
    if isinstance(value, ast.Name):
        var = named_variable(cx, value)
        return var is not None and var.kind in (Kind.LOOP, Kind.BORROW) and lendable_type(name_type(cx, value))
    if isinstance(value, ast.Attribute | ast.Subscript):
        return is_member(cx, value) and immovable(cx, value) and lendable_type(place_type(cx, value))
    callee = called_function(cx, value) if isinstance(value, ast.Call) else awaited_lender(cx, value)
    return callee is not None and callee.lends and lendable_type(callee.returned)


def borrowed_part(cx: FnCtxt, value: ast.expr) -> bool:
    return is_view(cx, value) or lendable_part(cx, value)


def copy_borrowed(cx: FnCtxt, e: ast.Call, init: Func | None) -> None:
    owned = None if init is None else [p.name for p in init.params if p.mode is Mode.OWN]
    names = [None] * len(e.args) if init is None else [p.name for p in init.params]
    held = [*zip(names, e.args, strict=False), *((kw.arg, kw.value) for kw in e.keywords)]
    copied: dict[ast.expr, ast.expr] = {}
    for i, (name, value) in enumerate(held):
        stored = owned is None or name in owned
        if stored and all(quiet(later) for _, later in held[i + 1 :]) and borrowed_part(cx, value):
            copied[value] = called(COPIED, [value], value)
    e.args = [copied.get(a, a) for a in e.args]
    for kw in e.keywords:
        kw.value = copied.get(kw.value, kw.value)


def immovable(cx: FnCtxt, value: ast.expr) -> bool:
    path = access_path(value)
    indexed = any(isinstance(p, ast.Subscript) and isinstance(cx.types.get(p.value), TABLES) for p in path)
    return not names_owner(cx, path[0]) or indexed


def item_ownership(cx: FnCtxt, target: ast.Name, value: ast.expr, lent: bool) -> CompileError:
    held = "borrows its items" if lent else "owns its items"
    text = f"`{target.id}` holds a list that {'owns' if lent else 'borrows'} its items, and this one {held}"
    named_apart = rename(cx, target, NEW, "the two lists cannot share a name")
    copied = copied_value(cx, value, cx.types[value]) if lent else None
    return error_at(
        target, Code.BORROWED_MUTATION, text, named_apart or copied or help_only("give the new list another name")
    )


def bind_local(cx: FnCtxt, target: ast.Name, var: Var | None, t: Type, kind: Kind = Kind.LOCAL) -> None:
    if var is None:
        declare(cx, cx.current(), target, kind, t)
    cx.types[target] = t


def assign_place(cx: FnCtxt, target: ast.expr, value: ast.expr) -> None:
    if isinstance(target, ast.Subscript) and (name := partial_kind(cx, target.value, ast.Dict)) is not None:
        fill_dict(cx, target, name, value)
        return
    if takes_slice(target):
        assign_slice(cx, target, value)
        return
    place = writable_place(cx, target)
    require_same_target(cx, target, value)
    note_recut(cx, target, value)
    try:
        got = cx.enter.expr(cx, value, place, Mode.OWN)
        require_assignable(value, got, place, turned_float(cx, target) if (place, got) == (INT, FLOAT) else None)
    except CompileError as error:
        root = subscripted_name(target)
        shown = None if root is None else cx.displays.get(cx.bindings.key(root))
        if shown is not None:
            loosen(cx, shown)
            raise error.advised(stored_as_any(cx, shown, value)) from None
        raise


def require_same_target(cx: FnCtxt, target: ast.expr, value: ast.expr) -> None:
    root = access_path(target)[0]
    if not isinstance(root, ast.Name) or not gives_another(cx, root, value):
        return
    if any(isinstance(part, ast.expr) and part in cx.unwrapped for part in walk(target)):
        raise error_at(
            value,
            Code.INVALID_ASSIGNMENT,
            f"this gives `{root.id}` another value, so `{source_text(target)}` is no longer the one tested",
            help_only(f"assign `{root.id}` in a statement of its own, and test it again"),
        )


def gives_another(cx: FnCtxt, name: ast.Name, value: ast.expr) -> bool:
    return is_among(cx, name, [n.target for n in walk(value) if isinstance(n, ast.NamedExpr)])


def is_among(cx: FnCtxt, name: ast.Name, others: list[ast.Name]) -> bool:
    return any(cx.bindings.key(other) == cx.bindings.key(name) for other in others)


def changed_owner(cx: FnCtxt, target: ast.Subscript) -> Type:
    t = cx.enter.expr(cx, target.value, None, Mode.INOUT)
    check_writable(cx, target)
    return t


def slice_target(cx: FnCtxt, target: ast.Subscript) -> ListT:
    t = changed_owner(cx, target)
    if not isinstance(t, ListT):
        raise error_at(target, Code.INVALID_INDEX, f"only a list changes through a slice, got {show(t)}")
    if isinstance(target.slice, ast.Slice):
        filled_bounds(cx, target.slice)
    slice_bounds(cx, target.slice, "list")
    cx.types[target] = t
    return t


def assign_slice(cx: FnCtxt, target: ast.Subscript, value: ast.expr) -> None:
    t = slice_target(cx, target)
    lent = only_lends(cx, t, value)
    got = cx.enter.expr(cx, value, t, Mode.READ if lent else Mode.OWN)
    require_assignable(value, got, t)
    if lent:
        copied_items(t, value, f"`{source_text(target)} = {source_text(value)}`")


def check_writable(cx: FnCtxt, target: ast.expr) -> None:
    base = cx.types.get(target.value) if isinstance(target, ast.Subscript) else None
    if base is not None and (isinstance(base, VarTupleT) or sequenced(base)):
        raise error_at(
            target, Code.INVALID_ASSIGNMENT, "a tuple cannot be changed in place", help_only("build a new tuple")
        )


def share_mutability(cx: FnCtxt, func: Func) -> None:
    sources = borrowed_sources(cx, func)
    module = {name for name, var in func.vars.items() if var.kind is Kind.GLOBAL}
    aliases = [*cx.aliases, *((t, s) for t, names in sources.items() for s in names & module)]
    aliases += parts_of_borrows(cx, func)
    changed = True
    while changed:
        grown = {source for target, source in aliases if target in func.mutable_borrows}
        changed = not grown <= func.mutable_borrows
        func.mutable_borrows |= grown


def parts_of_borrows(cx: FnCtxt, func: Func) -> list[tuple[str, str]]:
    borrowed = {name for name, var in func.vars.items() if var.kind in (Kind.LOOP, Kind.BORROW)}
    bound = [(target, value) for target, value in map(binding, own_nodes(func.node)) if target and value]
    return [
        (name, source)
        for target, value in bound
        for source in {cx.bindings.key(n) for n in lent_names(cx, value)} & borrowed
        for name in cx.bindings.targets(target)
    ]


def share_captures(cx: FnCtxt, func: Func) -> None:
    held = {p.name: p for p in func.params if func.vars[p.name].kind is Kind.CAPTURE and not immutable(p.type)}
    if not held:
        return
    reached, sources = cx.choices.changes | func.mutable_borrows, borrowed_sources(cx, func)
    while not (more := {s for name in reached for s in sources.get(name, ())} | reached) <= reached:
        reached = more
    for name in held.keys() & reached:
        held[name].mode, func.vars[name].kind = Mode.INOUT, Kind.INOUT
    if held.keys() & reached:
        raise Again()


def lent_names(cx: FnCtxt, value: ast.expr) -> list[ast.Name]:
    if isinstance(value, ast.Name):
        return [value]
    if isinstance(value, ast.IfExp):
        return [*lent_names(cx, value.body), *lent_names(cx, value.orelse)]
    if isinstance(value, ast.Attribute | ast.Subscript | ast.Await):
        return lent_names(cx, value.value)
    if not isinstance(value, ast.Call):
        return []
    target = cx.calls.get(value)
    lender = isinstance(target, FnDef) and cx.funcs[target.name].lends
    found = lent_names(cx, value.func.value) if isinstance(value.func, ast.Attribute) else []
    for part in value.args if lender or named(value.func, ("enumerate", "zip", "reversed")) else []:
        found += lent_names(cx, part)
    return found


def borrowed_sources(cx: FnCtxt, func: Func) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for n in own_nodes(func.node):
        target, value = binding(n)
        if target is None or value is None:
            continue
        names = {cx.bindings.key(v) for v in read_from(value)}
        for name in cx.bindings.targets(target):
            found.setdefault(name, set()).update(names)
    return found


def is_reference(cx: FnCtxt, value: ast.expr) -> bool:
    var = named_variable(cx, value)
    if var is None or is_copy(var.type) or is_opened(cx, value):
        return False
    return var.kind in (Kind.LOOP, Kind.BORROW, Kind.INOUT, Kind.READ, Kind.CAPTURE, Kind.GLOBAL)


def changes_module_value(cx: FnCtxt, e: ast.expr, root: ast.Name) -> bool:
    built = cx.current().name == INIT and root.id in cx.module.values and cx.bindings.key(root) == root.id
    return built and cx.initializing and not rebinds(cx, e)


def rebinds(cx: FnCtxt, e: ast.expr) -> bool:
    return isinstance(e, ast.Name) and cx.uses.get(e) is not Mode.INOUT


def borrows(cx: FnCtxt, var: Var | None, value: ast.expr, annot: Type | None) -> bool:
    if cx.current().name == INIT:
        return False
    if var is not None:
        return var.kind is Kind.BORROW and (annot is None or not lends(cx, value))
    return is_lent(cx, value) if annot is None else lent_as(cx, value, annot)


def is_lent(cx: FnCtxt, value: ast.expr) -> bool:
    referenced = is_view(cx, value) or (refers(cx, value) and is_reference(cx, value))
    return borrowable(cx, value, False) or referenced or is_stored(cx, value)


def refers(cx: FnCtxt, value: ast.expr) -> bool:
    if not isinstance(value, ast.Name) or named_variable(cx, value) is None:
        return False
    return not immutable(name_type(cx, value))


def lent_as(cx: FnCtxt, value: ast.expr, annot: Type) -> bool:
    try:
        t = cx.enter.expr(cx, value, None, Mode.READ) if is_lent(cx, value) else None
    except CompileError:
        return False
    if t is None:
        return False
    return t == annot or (annot == JSONV and present(t) == JSONV)


def is_stored(cx: FnCtxt, value: ast.expr) -> bool:
    return is_member(cx, value) and not immutable(place_type(cx, value))


def is_member(cx: FnCtxt, value: ast.expr) -> bool:
    return isinstance(value, ast.Attribute | ast.Subscript) and is_variable_place(cx, value)


def learn_borrow(cx: FnCtxt, target: ast.Name, value: ast.expr) -> None:
    name = cx.bindings.key(target)
    fixed = cx.current().name == INIT or name.startswith(FIELD_LOCAL) or name in cx.choices.owning
    if not fixed and lent_leaf(cx, value):
        cx.choices.borrowing.add(name)
        raise Again()


def lent_leaf(cx: FnCtxt, value: ast.expr) -> bool:
    if any(each_leaf(cx, value, lambda leaf: borrowable(cx, leaf, False))):
        return True
    return (
        isinstance(value, ast.IfExp)
        and any(each_leaf(cx, value, partial(shared_reference, cx)))
        and any(each_leaf(cx, value, partial(made_here, cx)))
    )


def shared_reference(cx: FnCtxt, value: ast.expr) -> bool:
    var = named_variable(cx, value)
    return var is not None and is_reference(cx, value) and lendable_type(present(var.type) or var.type)


def borrow_slot(cx: FnCtxt, target: ast.Name, value: ast.expr, declared: Type | None) -> None:
    found = borrowed_types(cx, target, value, declared)
    inner = held_among(found)
    t = declared if declared is not None or inner is None else inner if set(found) == {inner} else OptT(inner)
    if t is None or immutable(t) or any(got not in (t, present(t), NONE) or misfit(value, got, t) for got in found):
        own_slot(cx, target)
    if isinstance(value, ast.IfExp):
        read_as(cx, value, t)
    bind_borrow(cx, target, value, t)


def own_slot(cx: FnCtxt, target: ast.Name) -> NoReturn:
    cx.choices.owning.add(cx.bindings.key(target))
    raise Again()


def borrowed_types(cx: FnCtxt, target: ast.Name, value: ast.expr, declared: Type | None) -> list[Type]:
    if isinstance(value, ast.IfExp):
        return branch_types(cx, target, value, declared)
    if is_none(value):
        return [read_as(cx, value, NONE)]
    if unknown(cx, value) or not borrowable(cx, value, True):
        own_slot(cx, target)
    if isinstance(value, ast.Name):
        note_alias(cx, target, value)
    return [cx.enter.expr(cx, value, None, Mode.READ)]


def borrowable(cx: FnCtxt, value: ast.expr, places: bool) -> bool:
    return lends(cx, value) or lends_default(cx, value) or (places and is_variable_place(cx, value))


def branch_types(cx: FnCtxt, target: ast.Name, value: ast.IfExp, declared: Type | None) -> list[Type]:
    made: list[tuple[ast.expr, Narrowed]] = []

    def visit(branch: ast.expr) -> list[Type]:
        if made_here(cx, branch):
            made.append((branch, dict(cx.narrowed)))
            return []
        return borrowed_types(cx, target, branch, declared)

    found = [t for part in each_branch(cx, value, visit) for t in part]
    if made and all(t == NONE for t in found):
        own_slot(cx, target)
    expected = present(declared) or held_among(found)
    for branch, names in made:
        saved, cx.narrowed = cx.narrowed, names
        found.append(stored_value(cx, branch, expected))
        cx.narrowed = saved
    return found


def made_here(cx: FnCtxt, branch: ast.expr) -> bool:
    if isinstance(branch, ast.IfExp) or is_none(branch) or unknown(cx, branch):
        return False
    return not borrowable(cx, branch, True)


def note_alias(cx: FnCtxt, target: ast.Name, source: ast.Name) -> None:
    cx.aliases.append((cx.bindings.key(target), cx.bindings.key(source)))


def borrow_name(cx: FnCtxt, target: ast.Name, value: ast.expr, var: Var | None) -> None:
    declared = None if var is None else var.type
    t = borrowed_or_made(cx, target, value, declared)
    if declared is not None and (t not in (declared, present(declared)) or misfit(value, t, declared)):
        raise rebinding(cx, target, value, t, declared)
    bind_borrow(cx, target, value, declared or t)


def borrowed_or_made(cx: FnCtxt, target: ast.Name, value: ast.expr, declared: Type | None) -> Type:
    if declared is not None and isinstance(value, ast.IfExp):
        name = cx.bindings.key(target)
        if name not in cx.choices.owning | cx.choices.borrowing:
            cx.choices.borrowing.add(name)
            raise Again()
        raise error_at(
            target,
            Code.BORROWED_MUTATION,
            f"`{target.id}` borrows {STORED}",
            rename(cx, target, NEW, f"it borrows {STORED}") or help_only("give the new value another name"),
        )
    if declared is not None and made_here(cx, value):
        return stored_value(cx, value, present(declared))
    if isinstance(value, ast.Name) and is_reference(cx, value):
        note_alias(cx, target, value)
    t = cx.enter.expr(cx, value, declared if is_none(value) else None, Mode.READ)
    return t if declared is None or t in (declared, present(declared)) else stored_value(cx, value, declared)


def bind_borrow(cx: FnCtxt, target: ast.Name, value: ast.expr, t: Type) -> None:
    assert not immutable(t), source_text(value)
    kill_paths(cx, set(), {path_key(cx, leaf) for leaf in leaves(value)})
    if variable(cx, target)[1] is None:
        declare(cx, cx.current(), target, Kind.BORROW, t)
    if lent_empty(t):
        cx.current().lent.add(cx.bindings.key(target))
    cx.types[target] = t


def frozen_class(cx: FnCtxt, place: ast.expr) -> str | None:
    t, name = owner_type(cx, place), place.attr if isinstance(place, ast.Attribute) else ""
    if not isinstance(t, ClassT | DynT):
        return None
    return next((n for n in [t.name, *family(cx.classes, t)] if frozen_field(cx.classes, n, name)), None)


def require_unfrozen(cx: FnCtxt, e: ast.expr) -> None:
    for node in access_path(e):
        frozen = frozen_class(cx, node)
        if frozen is not None:
            raise error_at(
                node,
                Code.INVALID_ASSIGNMENT,
                f"cannot change `{source_text(node)}`: `{frozen}` is a frozen dataclass",
                help_only(f"build a new `{frozen}` with the changed value"),
            )


def note_contract(cx: FnCtxt, e: ast.expr, root: ast.Name, var: Var | None) -> None:
    name = cx.bindings.key(root)
    if var is not None and var.kind is Kind.CAPTURE:
        cx.choices.changes.add(name)
    if any(isinstance(n, ast.Attribute) and n.attr in cx.module.attributes for n in walk(e)):
        return
    grown = var is not None and e in cx.grown and isinstance(var.type, ListT | DictT | SetT)
    if var is not None and var.kind is Kind.READ and (grown or not rebinds(cx, e)):
        cx.current().changed.setdefault(name, root)


def note_change(cx: FnCtxt, e: ast.expr) -> None:
    if AS_GIVEN not in vars(e):
        kill_paths(cx, set(), {path_key(cx, e)})
    root = access_path(e)[0]
    if not is_variable_place(cx, e) or not isinstance(root, ast.Name):
        return
    require_unfrozen(cx, e)
    name = cx.bindings.key(root)
    var = visible(cx, root)
    if var is not None and var.kind is Kind.GLOBAL:
        if not is_copy(var.type):
            cx.current().mutable_borrows.add(name)
        return
    if changes_module_value(cx, e, root):
        raise error_at(e, Code.READONLY_GLOBAL, readonly_value(root.id, "changed"), readonly_fix(root.id))
    note_contract(cx, e, root, var)
    if var is None or var.kind not in (Kind.LOOP, Kind.BORROW):
        return
    if rebinds(cx, e) and var.kind is Kind.LOOP:
        raise error_at(
            e, Code.BORROWED_MUTATION, f"cannot change loop variable `{var.name}`; it borrows a list element"
        )
    if rebinds(cx, e):
        text = f"cannot change `{var.name}`; it borrows a field or a list element"
        raise error_at(e, Code.BORROWED_MUTATION, text, typed_start(var))
    if not immutable(var.type):
        cx.current().mutable_borrows.add(name)


def typed_start(var: Var) -> Fix | None:
    if var.type != JSONV:
        return None
    return help_only(f"give `{var.name}` a type where it starts, as `{var.name}: int = ...`, which checks the value")


def require_assignable(node: ast.AST, t: Type, place: Type, fix: Fix | None = None) -> None:
    if t != place:
        raise unassignable(node, t, place, "a place").advised(fix)


def writable_place(cx: FnCtxt, target: ast.expr) -> Type:
    note_change(cx, target)
    check_writable(cx, target)
    return place_type(cx, target)

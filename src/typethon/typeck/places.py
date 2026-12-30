import ast
from typing import NoReturn

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.lowering.class_attributes import CONSTANT_ASSIGNED
from typethon.middle.contracts import contract_passed
from typethon.middle.exceptions import ancestors
from typethon.middle.function_names import shown_name
from typethon.middle.near_names import near_fix
from typethon.middle.program import Enumeration, FnDef, Func, FunctionValue, Var
from typethon.middle.special import HAS_NOTES, NOTES, family, reached_types
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    EXIT_CODE,
    FLOAT,
    GROUPS,
    INT,
    JSONV,
    LOST,
    NONE,
    STR,
    TEXTS,
    ClassT,
    DictT,
    DynT,
    EnumT,
    Kind,
    ListT,
    Mode,
    NamedT,
    OpaqueT,
    OptT,
    Prim,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    holds_loans,
    immutable,
    item_type,
    lendable_type,
    member_help,
    named_fields,
    of_any_length,
    parts_of,
    present,
    repeated_item,
    sequenced,
    shared_items,
    show,
    stored,
)
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import awaited_call, method_call
from typethon.syntax.contracts import CONTRACTS
from typethon.syntax.expressions import access_path, impure, int_literal, is_none
from typethon.syntax.new_nodes import called_method
from typethon.syntax.walk import Transformer, own_nodes
from typethon.typeck.annotations import kept_class
from typethon.typeck.arguments import read_again, typed_argument
from typethon.typeck.choices import Again
from typethon.typeck.distinct import distinct_of
from typethon.typeck.late_fields import late_field
from typethon.typeck.lineage import PENDING, getter_of, method_named, of_library_class, typed_decl, unbuilt
from typethon.typeck.missing_members import missing_field, no_fields, other_spelling
from typethon.typeck.narrowing import is_opened, known_none, narrowed_type
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_types import partial_kind
from typethon.typeck.renames import called_in_place
from typethon.typeck.state import FnCtxt, LaterValue, Narrowed
from typethon.typeck.tables import as_table
from typethon.typeck.typed_dict_calls import typed_key
from typethon.typeck.variables import (
    held_read,
    known_missing,
    named_variable,
    names_value,
    not_type_var,
    require_known,
    undefined_name,
    visible,
)
from typethon.validate.builtin_names import BUILTINS

CHANGED_IN_PLACE = {
    STR: ("a string cannot be changed in place", "build a new string"),
    BYTES: (
        "bytes cannot be changed in place, as in CPython",
        "build a new bytes, or change a `list[int]` and call `bytes(items)`",
    ),
}
ATTRIBUTES: dict[str, Type] = {
    "args": VarTupleT(STR),
    NOTES: ListT(STR),
    HAS_NOTES: BOOL,
    "__cause__": OptT(EXCEPTION),
    "__context__": OptT(EXCEPTION),
    "__suppress_context__": BOOL,
    "errno": OptT(INT),
    "strerror": OptT(STR),
    "filename": OptT(STR),
    "start": INT,
    "end": INT,
    "reason": STR,
    "encoding": STR,
    "code": EXIT_CODE,
    "message": STR,
    "exceptions": VarTupleT(EXCEPTION),
}
OS_ATTRIBUTES = ("errno", "strerror", "filename")
CODEC_ERRORS = ("UnicodeDecodeError", "UnicodeEncodeError")
OWNERS: dict[str, tuple[str, ...]] = {
    "code": ("SystemExit",),
    "message": GROUPS,
    "exceptions": GROUPS,
    **dict.fromkeys(("start", "end", "reason", "encoding"), CODEC_ERRORS),
}
RECORD_FIELDS = "_fields"


def is_variable_place(cx: FnCtxt, e: ast.expr) -> bool:
    if is_opened(cx, e):
        return False
    return isinstance(e, ast.Name) or (isinstance(e, ast.Attribute | ast.Subscript) and place_base(cx, e) is not None)


def only_lends(cx: FnCtxt, taken: Type, value: ast.expr) -> bool:
    if not shared_items(taken):
        return True
    var = named_variable(cx, value)
    handed_over = var is not None and var.kind in (Kind.LOCAL, Kind.OWN) and var.type == taken
    return is_variable_place(cx, value) and not handed_over


def gives_place(cx: FnCtxt, e: ast.expr) -> bool:
    made = isinstance(e, ast.Attribute | ast.Subscript) and not is_opened(cx, e)
    return made or isinstance(e, ast.NamedExpr) or is_variable_place(cx, e)


def holds_none(cx: FnCtxt, e: ast.expr, names: Narrowed) -> bool:
    if isinstance(e, ast.IfExp):
        return any(holds_none(cx, branch, names) for branch in (e.body, e.orelse))
    return is_none(e) or (known_none(cx, e, names) and is_variable_place(cx, e))


def kept_by_owner(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, access_path(e)[0])
    if var is None or var.kind is Kind.GLOBAL:
        return False
    return isinstance(e, ast.Attribute) or var.kind not in (Kind.LOCAL, Kind.OWN)


def settled(cx: FnCtxt, e: ast.expr) -> bool:
    return is_variable_place(cx, e) and not impure(e)


def reads_of(cx: FnCtxt, e: ast.expr, times: int) -> list[ast.expr]:
    if settled(cx, e):
        return [read_again(cx, e) for _ in range(times)]
    return held_read(cx, e, times)


def names_whole_module(cx: FnCtxt, e: ast.expr) -> bool:
    return isinstance(e, ast.Name) and e.id in cx.module.imported and visible(cx, e) is None


def place_base(cx: FnCtxt, e: ast.Attribute | ast.Subscript) -> Type | None:
    if enum_named(cx, e) is not None or record_named(cx, e) is not None or names_whole_module(cx, e.value):
        return None
    base = variable_place(cx, e.value)
    if base is None or computed(cx, e, base):
        return None
    if isinstance(e, ast.Subscript) and (base in TEXTS or isinstance(e.slice, ast.Slice)):
        return None
    if isinstance(e, ast.Subscript) and isinstance(base, ClassT | DynT) and typed_decl(cx, base) is None:
        return None
    return base


LONGEST_PICKED = 64


def picks_item(e: ast.expr, base: TupleT) -> bool:
    if not isinstance(e, ast.Subscript) or not isinstance(e.ctx, ast.Load) or isinstance(e.slice, ast.Slice):
        return False
    return int_literal(e.slice) is None and len(base.elems) <= LONGEST_PICKED and repeated_item(base) is not None


def computed(cx: FnCtxt, e: ast.Attribute | ast.Subscript, base: Type) -> bool:
    if isinstance(base, EnumT) or base in (INT, FLOAT, EXCEPTION) or distinct_of(cx, base) is not None:
        return True
    if isinstance(base, UnionT):
        return isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load)
    if isinstance(base, OpaqueT):
        rules = base.rules
        return not rules.fields or bool(rules.attributes) or reads_property(e, base)
    if isinstance(base, NamedT) and isinstance(e, ast.Attribute):
        return e.attr not in base.names
    if isinstance(base, TupleT):
        return picks_item(e, base)
    thrown = isinstance(e, ast.Attribute) and exception_object(cx, e, base)
    return thrown or getter_of(cx, e, base) is not None


def reads_property(e: ast.expr, base: OpaqueT) -> bool:
    return isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load) and e.attr in base.rules.properties


def variable_place(cx: FnCtxt, e: ast.expr) -> Type | None:
    if is_opened(cx, e):
        return None
    if isinstance(e, ast.Name):
        return place_type(cx, e)
    if not isinstance(e, ast.Attribute | ast.Subscript) or (base := place_base(cx, e)) is None:
        if not lends(cx, e):
            return None
        return cx.types[e] if e in cx.lookups else cx.enter.expr(cx, e, None, Mode.READ)
    cx.types[e] = member_type(cx, e, base)
    return cx.types[e]


def owner_type(cx: FnCtxt, e: ast.expr) -> Type | None:
    return variable_place(cx, e.value) if isinstance(e, ast.Attribute | ast.Subscript) else None


def lost_change(cx: FnCtxt, root: ast.expr) -> Fix | None:
    maker = called_function(cx, root)
    if maker is None or maker.lends:
        return None
    name = shown_name(maker.name)
    return help_only(f"`{name}` hands its result over; one that returns a stored value says `-> borrow[...]`")


def function_attribute(e: ast.expr, func: FunctionValue, name: str) -> CompileError:
    kept = f"{shown_name(func.func)}_{name.strip('_')}"
    if name.startswith("__"):
        fix = help_only("a function keeps the name, the types and the docstring of its `def`")
    else:
        fix = help_only(f"keep it in a module value, as `{kept}`; a function that changes that names it in `global`")
    message = f"a function holds no attributes, so `{func.text}` has no `{name}`"
    return error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, fix)


def no_place(cx: FnCtxt, e: ast.expr) -> CompileError:
    root, *steps = access_path(e)
    named = next((p.attr for p in steps if isinstance(p, ast.Attribute)), None)
    if isinstance(root, FunctionValue) and named is not None:
        return function_attribute(e, root, named)
    if isinstance(root, ast.Call):
        cx.enter.expr(cx, root, None, Mode.READ)
    message = "can only assign to a variable, a field or a list element"
    return error_at(e, Code.INVALID_ASSIGNMENT, message, lost_change(cx, root))


def place_type(cx: FnCtxt, e: ast.expr) -> Type:
    if isinstance(e, ast.Name):
        t = name_type(cx, e)
    elif isinstance(e, ast.Attribute | ast.Subscript) and (base := variable_place(cx, e.value)) is not None:
        t = member_type(cx, e, base)
    else:
        raise no_place(cx, e)
    cx.types[e] = t
    return t


KEPT = "`{name}` is kept as a value only where its type is written"
CALLABLE = help_only("annotate where it goes, as `f: Callable[[str], int] = int` or `dict[str, Callable[[str], int]]`")


def name_type(cx: FnCtxt, e: ast.Name) -> Type:
    require_known(cx, e)
    name = cx.bindings.key(e)
    if name in cx.partial:
        cx.early.setdefault(name, e)
        raise CompileError()
    var = visible(cx, e)
    if var is not None:
        if var.type == NONE and isinstance(e.ctx, ast.Load):
            learn_ahead(cx, name)
            if name in cx.unlearned:
                raise CompileError()
        return narrowed_type(cx, e, var.type)
    not_type_var(cx, e)
    made = any(e.id in held for held in (cx.classes, cx.record_nodes, cx.generic_classes))
    if made or names_value(cx, e.id):
        advice = help_only(f"call it, or {kept_class(cx, e.id)}")
        raise error_at(e, Code.LENT_FUNCTION, KEPT.format(name=e.id), advice)
    if e.id in cx.funcs or e.id in BUILTINS or cx.libraries.gives_function(e.id, cx.module.brought):
        raise error_at(e, Code.LENT_FUNCTION, KEPT.format(name=e.id), CALLABLE)
    if e.id in cx.module.imported:
        raise error_at(e, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is a module, so only its functions and values are used")
    if e.id in CONTRACTS:
        raise contract_passed(cx.errors, e)
    known_missing(cx, e.id)
    raise undefined_name(cx, e)


def bounded_help(name: str, limit: str) -> Fix:
    if name == limit:
        return help_only(f"any class that fits `{limit}` may stand here, so only what `{limit}` declares can be read")
    return help_only(f"`{name}` stands for `{limit}` or any subclass, so it has only the fields of `{limit}`")


def nested_dataclass(cx: FnCtxt, base: ClassT | DynT) -> Type | None:
    held = [t for name in family(cx.classes, base) for t in cx.classes[name].fields.values()]
    parts = [p for t in held for p in reached_types(cx.classes, t) if isinstance(p, ClassT) and p.name in cx.classes]
    return next((p for p in parts if p != JSONV and cx.classes[p.name].dataclass), None)


def written_table(cx: FnCtxt, e: ast.Attribute, base: Type) -> Fix:
    if not isinstance(base, ClassT | DynT) or not cx.classes[base.name].dataclass or not isinstance(e.ctx, ast.Load):
        return help_only("read the fields by name")
    nested, text = nested_dataclass(cx, base), f"asdict({source_text(e.value)})"
    if nested is not None:
        return help_only(f"read the fields by name, as `{text}` also makes a dict of each {show(nested)} in it")
    return Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(e, text),), (("dataclasses", "asdict"),))


def attribute_table(cx: FnCtxt, e: ast.Attribute, base: Type) -> CompileError:
    message = f"{show(base)} holds no dict of attributes"
    return error_at(e, Code.UNRESOLVED_ATTRIBUTE, message, written_table(cx, e, base))


def unheld(cx: FnCtxt, e: ast.Attribute, base: Type) -> Fix | None:
    return called_in_place(cx, e) or other_spelling(e, base)


def unknown_field(cx: FnCtxt, e: ast.Attribute, base: ClassT | DynT) -> Fix | None:
    limit = cx.bounds.get(base.name)
    if limit:
        return bounded_help(show(base), limit)
    return unheld(cx, e, base) or missing_field(cx, e, base.name)


def field_type(cx: FnCtxt, e: ast.Attribute, base: Type) -> Type:
    if e.attr == "__dict__":
        raise attribute_table(cx, e, base)
    if isinstance(base, NamedT) or named_fields(base):
        return record_field(cx, e, base)
    if isinstance(base, EnumT):
        raise error_at(e, Code.INVALID_ASSIGNMENT, f"the `{e.attr}` of an enum member cannot be changed")
    if not isinstance(base, ClassT | DynT):
        raise no_fields(e, base, unheld(cx, e, base))
    fields = cx.classes[base.name].fields
    if getter_of(cx, e, base) is not None:
        constant = e.attr in cx.module.attributes
        message = CONSTANT_ASSIGNED.format(name=e.attr) if constant else f"property `{e.attr}` has no setter"
        raise error_at(e, Code.INVALID_ASSIGNMENT, message)
    if e.attr not in fields and (e.attr in cx.errors.members or unbuilt(cx, base.name)):
        raise CompileError()
    if e.attr not in fields:
        stored = isinstance(e.ctx, ast.Store) and base.name in cx.constructed
        first = stored and not of_library_class(cx, base.name)
        raise error_at(
            e,
            Code.UNRESOLVED_ATTRIBUTE,
            f"`{show(base)}` has no field `{e.attr}`",
            late_field(cx, e) if first else unknown_field(cx, e, base),
        )
    if fields[e.attr] in (PENDING, LOST):
        raise CompileError()
    return fields[e.attr]


def record_field(cx: FnCtxt, e: ast.Attribute, base: Type) -> Type:
    fields, name = named_fields(base), show(base)
    if e.attr not in fields:
        fix = near_fix(cx.errors, e, e.attr, fields)
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`{name}` has no field `{e.attr}`", fix)
    if not isinstance(e.ctx, ast.Load):
        raise error_at(
            e,
            Code.INVALID_ASSIGNMENT,
            f"the fields of NamedTuple `{name}` cannot be changed, as in CPython",
            help_only(f"build a new `{name}`, or make it a `@dataclass` class"),
        )
    cx.tuple_indexes[e] = list(fields).index(e.attr)
    return fields[e.attr]


def member_type(cx: FnCtxt, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
    require_value(cx, base, e, e.value)
    if isinstance(e, ast.Subscript) and e in cx.entered:
        return entry_type(cx, e, base)
    decl = typed_decl(cx, base)
    if isinstance(e, ast.Subscript) and decl is not None:
        typed_key(e, decl)
    return stored_type(cx, e, base)


def stored_type(cx: FnCtxt, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
    if isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load):
        return narrowed_type(cx, e, field_type(cx, e, base))
    if isinstance(e, ast.Attribute):
        return field_type(cx, e, base)
    if isinstance(base, Prim) and base in TEXTS:
        message, advice = CHANGED_IN_PLACE[base]
        raise error_at(e, Code.INVALID_ASSIGNMENT, message, help_only(advice))
    if isinstance(base, TupleT):
        part = base.elems[tuple_index(cx, e, base)]
        return narrowed_type(cx, e, part) if isinstance(e.ctx, ast.Load) else part
    keyed = e.slice if isinstance(e.slice, ast.Call) and e.slice in cx.keyed else None
    item = item_type(base)
    if isinstance(base, SetT | DictT) and keyed is not None and item is not None:
        return list_item(cx, ListT(item), keyed)
    if isinstance(base, DictT):
        key_of(cx, base, e.slice)
        return base.value
    if not isinstance(base, ListT):
        if keyed is not None:
            raise error_at(
                keyed,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{source_text(keyed.func)}` with a key takes a list, got {show(base)}",
            )
        raise error_at(e, Code.INVALID_INDEX, unindexed(cx, base))
    if isinstance(e.slice, ast.Slice):
        raise error_at(
            e,
            Code.UNSUPPORTED_SYNTAX,
            "a slice can be assigned or deleted, and not changed with an operator",
            help_only("write `xs[a:b] = xs[a:b] + ys`"),
        )
    return list_item(cx, base, e.slice)


def unindexed(cx: FnCtxt, base: Type) -> str:
    if not isinstance(base, ClassT | DynT):
        return f"{show(base)} has no items to read by an index or a key"
    missing = "__getitem__" if method_named(cx, base, "__getitem__") is None else "__setitem__"
    return f"`{show(base)}` has no method `{missing}`"


def wrong_index(cx: FnCtxt, index: ast.expr, got: Type, kind: str) -> CompileError:
    computed = got == FLOAT and not isinstance(index, ast.Constant)
    advice = help_only("`/` gives a float, also of two ints; divide with `//` for an index")
    advice = advice if computed else held_help(cx, index, got)
    return error_at(index, Code.INVALID_INDEX, f"a {kind} index must be int, got {show(got)}", advice)


def list_item(cx: FnCtxt, t: ListT, index: ast.expr) -> Type:
    got = cx.enter.expr(cx, index, INT, Mode.READ)
    if got != INT:
        raise wrong_index(cx, index, got, "list")
    return t.elem


def tuple_index(cx: FnCtxt, e: ast.Subscript, base: TupleT) -> int:
    i = int_literal(e.slice)
    if i is None:
        why = "can change" if len(set(base.elems)) == 1 else "have different types"
        message = f"the index of {show(base)} must be an int literal, as its items {why}"
        raise error_at(e, Code.INVALID_INDEX, message, as_table(cx, e.value, base))
    if not -len(base.elems) <= i < len(base.elems):
        raise error_at(e, Code.INVALID_INDEX, f"tuple index {i} is out of range for {show(base)}")
    cx.tuple_indexes[e] = i % len(base.elems)
    return cx.tuple_indexes[e]


def enum_named(cx: FnCtxt, e: ast.Attribute | ast.Subscript) -> Enumeration | None:
    return cx.enums.get(e.value.id) if isinstance(e.value, ast.Name) else None


def record_named(cx: FnCtxt, e: ast.Attribute | ast.Subscript) -> str | None:
    base = e.value
    return base.id if isinstance(base, ast.Name) and base.id in cx.record_nodes and unknown(cx, base) else None


def slice_bounds(cx: FnCtxt, part: ast.expr, kind: str) -> None:
    bounds = [part]
    if isinstance(part, ast.Slice):
        bounds = [b for b in (part.lower, part.upper, part.step) if b is not None]
    for b in bounds:
        got = cx.enter.expr(cx, b, INT, Mode.READ)
        if got != INT:
            raise wrong_index(cx, b, got, kind)


def exception_object(cx: FnCtxt, e: ast.Attribute, base: Type) -> bool:
    return (
        isinstance(base, ClassT)
        and base.name in cx.module.thrown.bases
        and e.attr in ATTRIBUTES
        and e.attr not in OWNERS
        and (e.attr not in OS_ATTRIBUTES or "OSError" in ancestors(base.name, cx.exceptions))
        and e.attr not in cx.classes[base.name].fields
        and method_named(cx, base, e.attr) is None
    )


def remember_optional(cx: FnCtxt, target: ast.Name, t: Type) -> None:
    name, known = cx.bindings.key(target), cx.choices.optional
    if t != NONE and not holds_loans(t) and name not in known:
        known[name] = present(t) or t
        raise Again()


def learn_ahead(cx: FnCtxt, name: str) -> None:
    func = cx.current()
    if not isinstance(func.node, ast.FunctionDef) or name in cx.looking:
        return
    stores = [n for n in own_nodes(func.node) if isinstance(n, ast.Assign) and len(n.targets) == 1]
    later = sorted(stores, key=lambda n: (n.lineno, n.col_offset))
    cx.looking.add(name)
    try:
        for given in [part for n in later for part in given_parts(n.targets[0], n.value)]:
            learn_from(cx, given, name)
    finally:
        cx.looking.discard(name)


def learn_late(cx: FnCtxt) -> None:
    for name, given in cx.unlearned.items():
        cx.poisoned.discard(name)
        with cx.errors.within(cx.current().node):
            learn_from(cx, given, name)


def given_parts(target: ast.expr, value: ast.expr) -> list[LaterValue]:
    if not isinstance(target, ast.Tuple):
        return [(target, value, None)]
    if isinstance(value, ast.Tuple) and len(value.elts) == len(target.elts):
        return [
            found for part, given in zip(target.elts, value.elts, strict=True) for found in given_parts(part, given)
        ]
    return [(part, value, at) for at, part in enumerate(target.elts)]


def learn_from(cx: FnCtxt, given: LaterValue, name: str) -> None:
    target, value, at = given
    known = isinstance(value, ast.Name | ast.Attribute | ast.Subscript | ast.Call | ast.Constant)
    if not isinstance(target, ast.Name) or cx.bindings.key(target) != name or not known or is_none(value):
        return
    try:
        t = stored(cx.enter.expr(cx, value, None, Mode.READ), value)
    except CompileError:
        if name in cx.unlearned:
            raise
        cx.unlearned[name] = given
        return
    found = t if at is None else part_at(t, at)
    if found is not None:
        remember_optional(cx, target, found)


def part_at(t: Type, at: int) -> Type | None:
    if of_any_length(t):
        return t.elem
    return parts_of(t)[at] if sequenced(t) and at < len(parts_of(t)) else None


def gathers_lent(cx: FnCtxt, value: ast.expr) -> bool:
    return value in cx.comprehensions and cx.comprehensions[value][0] in cx.lent_gathers


def awaited_lender(cx: FnCtxt, value: ast.expr) -> Func | None:
    call = awaited_call(value)
    callee = None if call is None else callee_named(cx, call.func)
    lent = callee is not None and callee.coroutine and callee.lends and not callee.patterns
    return callee if lent else None


def lends(cx: FnCtxt, value: ast.expr) -> bool:
    if isinstance(value, ast.Await):
        return awaited_lender(cx, value) is not None
    if isinstance(value, ast.Subscript) and value in cx.rewrites:
        value = cx.rewrites[value].call
    callee = called_function(cx, value)
    if callee is not None and callee.lends:
        return True
    call = method_call(value)
    if call is None or call[1].attr != "get" or len(call[0].args) != 1:
        return False
    table = variable_place(cx, call[1].value)
    return isinstance(table, DictT) and not immutable(table.value)


def lends_default(cx: FnCtxt, value: ast.expr) -> bool:
    call = method_call(value)
    if call is None or call[1].attr != "get" or len(call[0].args) != 2:
        return False
    if unknown(cx, access_path(call[1].value)[0]):
        return False
    table = variable_place(cx, call[1].value)
    return isinstance(table, DictT) and lendable_type(table.value)


def called_function(cx: FnCtxt, value: ast.expr) -> Func | None:
    if not isinstance(value, ast.Call):
        return reader(cx, value) if isinstance(value, ast.Attribute | ast.Subscript) else None
    callee = callee_named(cx, value.func)
    if callee is None or callee.template is not None:
        return callee
    others = [cx.funcs[name] for name, _ in cx.libraries.variants_of(callee.name) if name in cx.funcs]
    if not callee.patterns and not any(f.lends for f in others):
        return callee
    if callee.patterns and not callee.borrows:
        return None
    cx.enter.expr(cx, value, None, Mode.READ)
    target = cx.calls[value]
    return cx.funcs[target.name] if isinstance(target, FnDef) else None


def unknown(cx: FnCtxt, e: ast.expr) -> bool:
    return isinstance(e, ast.Name) and named_variable(cx, e) is None


def reader(cx: FnCtxt, value: ast.Attribute | ast.Subscript) -> Func | None:
    root = access_path(value)[0]
    if unknown(cx, root) or (isinstance(value, ast.Subscript) and value.slice in cx.keyed):
        return None
    base = variable_place(cx, value.value)
    if base is None:
        return None
    if value in cx.entered and base != JSONV and isinstance(base, ClassT | DynT):
        called_on_object(cx, value)
    return getter_of(cx, value, base) if isinstance(value, ast.Attribute) else method_named(cx, base, "__getitem__")


def callee_named(cx: FnCtxt, f: ast.expr) -> Func | None:
    if isinstance(f, ast.Name):
        return cx.funcs.get(f.id) if named_variable(cx, f) is None else None
    if not isinstance(f, ast.Attribute):
        return None
    owner, var = static_owner(cx, f.value)
    if owner is not None and var is None:
        return cx.funcs.get(f"{owner}.{f.attr}")
    root = access_path(f.value)[0]
    held = lends(cx, root) if isinstance(root, ast.Call) else named_variable(cx, root) is not None
    base = variable_place(cx, f.value) if held else None
    return None if base is None else method_named(cx, base, f.attr)


class MethodCalls(Transformer):
    def __init__(self, entry: ast.expr) -> None:
        self.entry = entry

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        if node is not self.entry or not isinstance(node.slice, ast.Tuple):
            return node
        return called_method(node.value, "setdefault", node.slice.elts, node)


def called_on_object(cx: FnCtxt, e: ast.expr) -> NoReturn:
    MethodCalls(e).visit(cx.current().node)
    raise Again()


def entry_type(cx: FnCtxt, e: ast.Subscript, base: Type) -> Type:
    assert isinstance(e.slice, ast.Tuple)
    if base != JSONV and isinstance(base, ClassT | DynT):
        called_on_object(cx, e)
    key, default = e.slice.elts
    if not isinstance(base, DictT):
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`setdefault` needs a dict, got {show(base)}")
    if default in cx.types:
        return base.value
    cx.enter.expr(cx, e.value, None, Mode.INOUT)
    for i, (a, wanted) in enumerate([(key, (base.key, Mode.READ)), (default, (base.value, Mode.OWN))]):
        typed_argument(cx, a, wanted, i, "`setdefault`")
    return base.value


def static_owner(cx: FnCtxt, base: ast.expr) -> tuple[str | None, Var | None]:
    if isinstance(base, ast.Subscript) and generic_name(base) in cx.generic_classes:
        return cx.enter.class_instance(cx, base).name, None
    if not isinstance(base, ast.Name) or partial_kind(cx, base, ast.expr) is not None:
        return None, None
    var = visible(cx, base)
    if var is not None:
        return (var.type.name if isinstance(var.type, ClassT) else None), var
    return (base.id if base.id in cx.classes else None), None


def require_value(cx: FnCtxt, t: Type, node: ast.AST, held: ast.expr | None = None) -> None:
    if isinstance(t, OptT):
        fix = member_help(t) if held is None else held_help(cx, held, t)
        raise error_at(node, Code.OPTIONAL_VALUE, f"this value is {show(t)}", fix)
    if isinstance(t, UnionT):
        raise error_at(node, Code.UNSUPPORTED_OPERATOR, f"this value may be any of {show(t)}", member_help(t))


def key_of(cx: FnCtxt, t: DictT, key: ast.expr) -> None:
    if cx.enter.expr(cx, key, t.key, Mode.READ) != t.key:
        raise error_at(key, Code.INVALID_INDEX, f"a key of {show(t)} must be {show(t.key)}")

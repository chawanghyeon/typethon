import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.lowering.class_attributes import CONSTANT_ASSIGNED
from typethon.middle.program import INIT, Enumeration, Rewrite, Var
from typethon.middle.types import (
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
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
    Prim,
    SetT,
    TupleT,
    Type,
    copied_items,
    item_type,
    lendable_type,
    named_fields,
    parted,
    parts_of,
    shared_items,
    show,
)
from typethon.syntax.astutil import access_path, called_method, int_literal, source_text, takes_slice
from typethon.typeck.assignments import partial_hint
from typethon.typeck.context import CheckContext
from typethon.typeck.operators import require_value
from typethon.validate.syntax import BUILTINS, Module, undefined

CHANGED_IN_PLACE = {
    STR: ("a string cannot be changed in place", "build a new string"),
    BYTES: (
        "bytes cannot be changed in place, as in CPython",
        "build a new bytes, or change a `list[int]` and call `bytes(items)`",
    ),
}


class Places(CheckContext):
    module: Module
    errors: Diagnostics
    free: dict[ast.FunctionDef, list[ast.Name]]
    constructed: dict[str, list[str]]
    fresh_subscripts: set[ast.Subscript]
    partial: dict[str, tuple[ast.Name, ast.expr]]

    def is_variable_place(self, e: ast.expr) -> bool:
        if self.opened(e):
            return False
        return isinstance(e, ast.Name) or (
            isinstance(e, ast.Attribute | ast.Subscript) and self.place_base(e) is not None
        )

    def place_base(self, e: ast.Attribute | ast.Subscript) -> Type | None:
        if self.enum_named(e) is not None:
            return None
        base = self.variable_place(e.value)
        if base is None or self.computed(e, base):
            return None
        if isinstance(e, ast.Subscript) and (base in TEXTS or isinstance(e.slice, ast.Slice)):
            return None
        if isinstance(e, ast.Subscript) and isinstance(base, ClassT | DynT) and self.typed_decl(base) is None:
            return None
        return base

    def computed(self, e: ast.Attribute | ast.Subscript, base: Type) -> bool:
        if isinstance(base, EnumT) or base in (INT, FLOAT, EXCEPTION) or self.distinct_of(base) is not None:
            return True
        if isinstance(base, OpaqueT):
            rules = base.rules
            return not rules.fields or bool(rules.attributes) or self.reads_property(e, base)
        thrown = isinstance(e, ast.Attribute) and self.exception_object(e, base)
        return thrown or self.getter(e, base) is not None

    def reads_property(self, e: ast.expr, base: OpaqueT) -> bool:
        return isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load) and e.attr in base.rules.properties

    def variable_place(self, e: ast.expr) -> Type | None:
        if self.opened(e):
            return None
        if isinstance(e, ast.Name):
            return self.place_type(e)
        if not isinstance(e, ast.Attribute | ast.Subscript) or (base := self.place_base(e)) is None:
            if not self.lends(e):
                return None
            return self.types[e] if e in self.lookups else self.expr(e, None, Mode.READ)
        self.types[e] = self.member_type(e, base)
        return self.types[e]

    def owner_type(self, e: ast.expr) -> Type | None:
        return self.variable_place(e.value) if isinstance(e, ast.Attribute | ast.Subscript) else None

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and (base := self.variable_place(e.value)) is not None:
            t = self.member_type(e, base)
        else:
            root = access_path(e)[0]
            if isinstance(root, ast.Call):
                self.expr(root, None, Mode.READ)
            raise error_at(e, Code.INVALID_ASSIGNMENT, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        self.require_known(e)
        name = self.bindings.key(e)
        if name in self.partial:
            raise error_at(
                e,
                Code.MISSING_ANNOTATION,
                f"`{e.id}` is used before its item type is known; {partial_hint(*self.partial[name], True)}",
            )
        var = self.visible(e)
        if var is not None:
            if var.type == NONE and isinstance(e.ctx, ast.Load):
                self.learn_ahead(name)
            return self.narrowed_type(e, var.type)
        self.not_type_var(e)
        if e.id in self.funcs or e.id in self.classes:
            raise error_at(e, Code.INVALID_CALL, f"`{e.id}` must be called")
        if e.id in BUILTINS:
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                f"the builtin `{e.id}` is not a function value",
                help_only(f"pass a lambda that calls it, like `lambda x: {e.id}(x)`"),
            )
        if e.id in self.module.imported:
            raise error_at(
                e, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is a module, so only its functions and values are used"
            )
        raise undefined(e, e.id, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is not defined")

    def visible(self, e: ast.Name) -> Var | None:
        return self.current().vars.get(self.bindings.key(e)) or self.module_value(e)

    def module_value(self, e: ast.Name) -> Var | None:
        func, init = self.current(), self.funcs.get(INIT)
        if init is None or func is init or e.id not in self.module.values or self.bindings.key(e) != e.id:
            return None
        if e not in self.defaulted and not any(n.id == e.id for n in self.free[func.node]):
            return None
        if self.bindings.key(e) not in init.vars:
            self.check_aside(init)
        built = init.vars.get(e.id)
        if built is None and e.id in init.waiting:
            raise CompileError()
        if built is None:
            assert init.node in self.errors.broken
            raise CompileError()
        func.vars[e.id] = Var(Kind.GLOBAL, built.type, e.id)
        return func.vars[e.id]

    def field_type(self, e: ast.Attribute, base: Type) -> Type:
        if isinstance(base, NamedT) or named_fields(base):
            return self.record_field(e, base)
        if isinstance(base, EnumT):
            raise error_at(e, Code.INVALID_ASSIGNMENT, f"the `{e.attr}` of an enum member cannot be changed")
        if not isinstance(base, ClassT | DynT):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"{show(base)} has no fields")
        fields = self.classes[base.name].fields
        if self.getter(e, base) is not None:
            constant = e.attr in self.module.attributes
            message = CONSTANT_ASSIGNED.format(name=e.attr) if constant else f"property `{e.attr}` has no setter"
            raise error_at(e, Code.INVALID_ASSIGNMENT, message)
        if e.attr not in fields and self.unbuilt(base.name):
            raise CompileError()
        if e.attr not in fields:
            first = isinstance(e.ctx, ast.Store) and base.name in self.constructed
            limit = self.bounds.get(base.name)
            raise error_at(
                e,
                Code.UNRESOLVED_ATTRIBUTE,
                f"`{show(base)}` has no field `{e.attr}`",
                help_only(f"assign `self.{e.attr}` in `__init__` first")
                if first
                else help_only(
                    f"`{base.name}` stands for `{limit}` or any subclass, so it has only the fields of `{limit}`"
                )
                if limit
                else None,
            )
        return fields[e.attr]

    def record_field(self, e: ast.Attribute, base: Type) -> Type:
        fields, name = named_fields(base), show(base)
        if e.attr not in fields:
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`{name}` has no field `{e.attr}`")
        if not isinstance(e.ctx, ast.Load):
            raise error_at(
                e,
                Code.INVALID_ASSIGNMENT,
                f"the fields of NamedTuple `{name}` cannot be changed, as in CPython",
                help_only(f"build a new `{name}`, or make it a `@dataclass` class"),
            )
        self.tuple_indexes[e] = list(fields).index(e.attr)
        return fields[e.attr]

    def member_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        require_value(base, e)
        if isinstance(e, ast.Subscript) and e in self.entered:
            return self.entry_type(e, base)
        decl = self.typed_decl(base)
        if isinstance(e, ast.Subscript) and decl is not None:
            return self.typed_key(e, base, decl)
        return self.stored_type(e, base)

    def stored_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        if isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load):
            return self.narrowed_type(e, self.field_type(e, base))
        if isinstance(e, ast.Attribute):
            return self.field_type(e, base)
        if isinstance(base, Prim) and base in TEXTS:
            message, advice = CHANGED_IN_PLACE[base]
            raise error_at(e, Code.INVALID_ASSIGNMENT, message, help_only(advice))
        if isinstance(base, TupleT):
            return base.elems[self.tuple_index(e, base)]
        keyed = e.slice if isinstance(e.slice, ast.Call) and e.slice in self.keyed else None
        item = item_type(base)
        if isinstance(base, SetT | DictT) and keyed is not None and item is not None:
            return self.list_item(ListT(item), keyed)
        if isinstance(base, DictT):
            self.key_of(base, e.slice)
            return base.value
        if not isinstance(base, ListT):
            if keyed is not None:
                raise error_at(
                    keyed,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{source_text(keyed.func)}` with a key takes a list, got {show(base)}",
                )
            raise error_at(e, Code.INVALID_INDEX, self.unindexed(base))
        if isinstance(e.slice, ast.Slice):
            raise error_at(
                e,
                Code.UNSUPPORTED_SYNTAX,
                "a slice can be assigned or deleted, and not changed with an operator",
                help_only("write `xs[a:b] = xs[a:b] + ys`"),
            )
        return self.list_item(base, e.slice)

    def unindexed(self, base: Type) -> str:
        if not isinstance(base, ClassT | DynT):
            return f"{show(base)} has no items to read by an index or a key"
        missing = "__getitem__" if self.method_of(base, "__getitem__") is None else "__setitem__"
        return f"`{show(base)}` has no method `{missing}`"

    def list_item(self, t: ListT, index: ast.expr) -> Type:
        if self.expr(index, INT, Mode.READ) != INT:
            raise error_at(index, Code.INVALID_INDEX, "a list index must be int")
        return t.elem

    def tuple_slice(self, e: ast.Subscript, base: Type) -> Type:
        assert isinstance(e.slice, ast.Slice)
        values = [self.literal_bound(b) for b in (e.slice.lower, e.slice.upper, e.slice.step)]
        if values[2] == 0:
            raise error_at(e, Code.INVALID_INDEX, "slice step cannot be zero")
        parts = parts_of(base)
        kept = tuple(range(len(parts))[slice(*values)])
        if not kept:
            raise error_at(
                e,
                Code.INVALID_INDEX,
                f"this slice of {show(base)} has no items, and a tuple of fixed length is never empty",
                help_only("use a `tuple[T, ...]`, which can be empty"),
            )
        picked = TupleT(tuple(parts[i] for i in kept))
        self.tuple_slices[e] = kept
        self.fresh_subscripts.add(e)
        return copied_items(picked, e, "`t[a:b]`")

    def literal_bound(self, b: ast.expr | None) -> int | None:
        if b is None:
            return None
        value = int_literal(b)
        if value is None:
            raise error_at(
                b,
                Code.INVALID_INDEX,
                "a slice of a tuple needs int literals, as its length is its type",
                help_only("annotate it `tuple[T, ...]` to slice with any int"),
            )
        return value

    def tuple_index(self, e: ast.Subscript, base: TupleT) -> int:
        i = int_literal(e.slice)
        if i is None:
            raise error_at(e, Code.INVALID_INDEX, "a tuple index must be an int literal")
        if not -len(base.elems) <= i < len(base.elems):
            raise error_at(e, Code.INVALID_INDEX, f"tuple index {i} is out of range for {show(base)}")
        self.tuple_indexes[e] = i % len(base.elems)
        return self.tuple_indexes[e]

    def infer_Attribute(self, e: ast.Attribute | ast.Subscript, expected: Type | None, use: Mode) -> Type:
        named = self.named_attribute(e)
        if named is None:
            named = self.function_from(e, expected, use)
        if named is not None:
            return named
        if isinstance(e, ast.Subscript):
            e.value = self.keyed_by_loop(e)
        base = self.base_type(e.value)
        made = self.made_attribute(e, base)
        if made is not None:
            return made
        if isinstance(e, ast.Subscript) and base in TEXTS and e not in self.entered:
            self.index_bounds(e, "string" if base == STR else "bytes")
            return base if isinstance(e.slice, ast.Slice) else item_type(base) or base
        if takes_slice(e) and isinstance(base, ListT):
            self.index_bounds(e, "list")
            apart = e in self.only_read or e.value in self.opened_reads
            return base if apart or self.lends_slice(e, base) else copied_items(base, e, "`xs[a:b]`")
        if takes_slice(e) and parted(base):
            return self.tuple_slice(e, base)
        found = self.member_type(e, base)
        return self.typed_read(e, base, found) if isinstance(e, ast.Attribute) else found

    infer_Subscript = infer_Attribute

    def lends_slice(self, e: ast.Subscript, base: ListT) -> bool:
        part = e.slice
        if e not in self.viewable or not isinstance(part, ast.Slice) or part.step is not None:
            return False
        if type(base) is not ListT or not shared_items(base) or not lendable_type(base.elem):
            return False
        if not (self.gathers_lent(e.value) or self.is_variable_place(e.value)):
            return False
        self.lent_items.add(e)
        return True

    def enum_named(self, e: ast.Attribute | ast.Subscript) -> Enumeration | None:
        return self.enums.get(e.value.id) if isinstance(e.value, ast.Name) else None

    def named_attribute(self, e: ast.expr) -> Type | None:
        if not isinstance(e, ast.Attribute):
            return None
        if e.attr == "__name__" and self.is_type_call(e.value):
            return self.type_name(e)
        enum = self.enum_named(e)
        return None if enum is None else self.enum_member(e, enum)

    def made_attribute(self, e: ast.expr, base: Type) -> Type | None:
        kind = self.distinct_of(base)
        if isinstance(e, ast.Attribute) and kind is not None:
            return self.distinct_attribute(e, base, kind)
        getter = self.getter(e, base)
        if isinstance(e, ast.Subscript) and self.method_of(base, "__getitem__") is not None:
            return self.item_call(e, base)
        if not isinstance(e, ast.Attribute):
            return None
        if getter is not None:
            return self.rewrite_lent(e, self.operator_call(e, e.attr, e.value, [], base)[0])
        return self.value_attribute(e, base)

    def value_attribute(self, e: ast.Attribute, base: Type) -> Type | None:
        if isinstance(base, OpaqueT):
            return self.opaque_attribute(e, base)
        if base == EXCEPTION or self.exception_object(e, base):
            return self.exception_attribute(e, base)
        return self.enum_attribute(e, base) if isinstance(base, EnumT) else self.number_attribute(e, base)

    def opaque_attribute(self, e: ast.Attribute, base: OpaqueT) -> Type | None:
        rules = base.rules
        if self.reads_property(e, base):
            return self.rewritten_call(e, called_method(e.value, rules.properties[e.attr], [], e))
        if not rules.attributes or e.attr in rules.fields:
            return None
        step = rules.attributes.get(e.attr)
        if step is None:
            has = rules.holds or f"a {base.name} has {' and '.join(f'`{name}`' for name in rules.attributes)}"
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"{has}, not `{e.attr}`")
        self.expr(e.value, None, Mode.READ)
        return step[0]

    def item_call(self, e: ast.Subscript, base: Type) -> Type:
        if isinstance(e.slice, ast.Slice):
            raise error_at(e, Code.INVALID_INDEX, "`__getitem__` takes one key, not a slice")
        call, _ = self.operator_call(e, "__getitem__", e.value, [e.slice], base)
        self.fresh_subscripts.add(e)
        return self.rewrite_lent(e, call)

    def rewrite_lent(self, e: ast.expr, call: ast.Call) -> Type:
        self.lookups |= {e} if call in self.lookups else set()
        return self.rewrite_as(e, Rewrite(call))

    def enum_member(self, e: ast.Attribute, enum: Enumeration) -> Type:
        if e.attr not in enum.members:
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`{enum.name}` has no member `{e.attr}`")
        if not isinstance(e.ctx, ast.Load):
            raise error_at(e, Code.INVALID_ASSIGNMENT, f"`{enum.name}.{e.attr}` is a member and cannot be changed")
        self.members[e] = enum.members.index(e.attr)
        return EnumT(enum.name)

    def enum_attribute(self, e: ast.Attribute, base: EnumT) -> Type:
        made = self.enum_property(e, base)
        if made is not None:
            return made
        if e.attr not in ("name", "value"):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"an enum member has `name` and `value`, not `{e.attr}`")
        self.expr(e.value, None, Mode.READ)
        return STR if e.attr == "name" else self.enums[base.name].value_type()

    def index_bounds(self, e: ast.Subscript, kind: str) -> None:
        self.slice_bounds(e.slice, kind)
        self.fresh_subscripts.add(e)

    def slice_bounds(self, part: ast.expr, kind: str) -> None:
        bounds = [part]
        if isinstance(part, ast.Slice):
            bounds = [b for b in (part.lower, part.upper, part.step) if b is not None]
        for b in bounds:
            if self.expr(b, INT, Mode.READ) != INT:
                raise error_at(b, Code.INVALID_INDEX, f"a {kind} index must be int")

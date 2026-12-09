import ast

from typethon.astutil import access_path, method_call
from typethon.callee import Callee
from typethon.codes import Code
from typethon.collect import RESERVED, mismatch
from typethon.context import Narrowed
from typethon.dispatch import Dispatch
from typethon.displays import Displays
from typethon.errors import Applicability, CompileError, Diagnostics, Fix, already_named, error_at, help_only, replaced
from typethon.format_spec import FormatField, field
from typethon.loops import Loops
from typethon.lower import Lowered
from typethon.narrow import Narrowing
from typethon.operators import Operators, require_value
from typethon.program import (
    FIELD_LOCAL,
    CallTarget,
    Class,
    Destructure,
    FnDef,
    ForLoop,
    Fresh,
    Func,
    Gather,
    Program,
    Var,
    field_local,
    public,
)
from typethon.resolve import (
    Resolved,
    defined_before,
    inline_class_body,
    inline_constants,
    inline_defaults,
    resolve_constants,
)
from typethon.statements import Statements, require_assignable
from typethon.syntax import (
    Module,
    base_name,
    empty_set,
    frozen_displays,
    is_none,
)
from typethon.types import (
    BOOL,
    EXCEPTION,
    FLOAT,
    INT,
    NUMBERS,
    SCALARS,
    STR,
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    components,
    copied_items,
    immutable,
    is_copy,
    leaves_64_bits,
    present,
    printable,
    show,
    sized,
    stored,
)


def condition_error(test: ast.expr, t: Type) -> CompileError:
    text = ast.unparse(test)
    operand = text if isinstance(test, ATOMS) else f"({text})"
    message = f"a condition must be bool, got {show(t)}"
    if isinstance(t, OptT):
        tested = f"{operand} is not None"
        fix = Fix(f"test for None: `{tested}`", Applicability.UNSAFE, (replaced(test, tested),))
        return error_at(test, Code.IMPLICIT_TRUTHINESS, message, fix)
    if t in NUMBERS:
        compared = f"{operand} != 0"
        fix = Fix(f"compare it with zero: `{compared}`", Applicability.SAFE, (replaced(test, compared),))
        return error_at(test, Code.IMPLICIT_TRUTHINESS, message, fix)
    return error_at(test, Code.IMPLICIT_TRUTHINESS, message)


ATOMS = ast.Name | ast.Attribute | ast.Call | ast.Subscript | ast.Constant


PARTIALS: dict[type[ast.expr], tuple[type, str, str]] = {
    ast.List: (ListT, "append to it", "list[int] = []"),
    ast.Dict: (DictT, "set a key", "dict[str, int] = {}"),
    ast.Call: (SetT, "add to it", "set[int] = set()"),
}


def partial_hint(target: ast.Name, literal: ast.expr, first: bool) -> str:
    _, how, example = PARTIALS[type(literal)]
    return f"{how}{' first' if first else ''} or annotate it like `{target.id}: {example}`"


class Checker(Narrowing, Loops, Callee, Operators, Displays, Statements, Dispatch):
    def __init__(self, module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> None:
        self.errors = errors
        self.module = module
        self.exceptions = module.bases()
        self.classes: dict[str, Class] = {}
        self.funcs: dict[str, Func] = {}
        self.types: dict[ast.expr, Type] = {}
        self.uses: dict[ast.expr, Mode] = {}
        self.calls: dict[ast.Call, CallTarget] = {}
        self.arguments: dict[ast.Call, list[ast.expr]] = {}
        self.tuple_indexes: dict[ast.Subscript, int] = {}
        self.destructures: dict[ast.Assign, Destructure] = {}
        self.fresh_subscripts: set[ast.Subscript] = set()
        self.wraps: dict[ast.expr, OptT] = {}
        self.start_dispatch()
        self.unwrapped, self.lookups = {}, set()
        self.for_loops: dict[ast.For, ForLoop] = {}
        self.truthy: set[ast.expr] = set()
        self.tests: set[ast.BoolOp] = set()
        self.comprehensions: dict[ast.expr, tuple[str, ast.For, Gather]] = {}
        self.collected: dict[str, Type | None] = {}
        self.generators: dict[ast.GeneratorExp, Gather] = {}
        self.fresh = fresh
        self.bindings = resolved.bindings
        self.free = resolved.free
        self.keyed = lowered.keyed
        self.copied_calls = lowered.copied_calls
        self.chained = lowered.chained
        self.constructed = lowered.fields
        self.assembled = lowered.assembled
        self.unpacked = lowered.unpacked
        self.copies = lowered.copies
        self.checked: set[str] = set()
        self.formats: dict[ast.FormattedValue, FormatField] = {}
        self.receivers: set[ast.Call] = set()
        self.frozen: set[ast.Set] = set()
        self.constant_values: dict[str, ast.expr] = {}
        self.partial: dict[str, tuple[ast.Name, ast.expr]] = {}
        self.aliases: list[tuple[str, str]] = []
        self.narrowed: dict[str, Type] = {}
        self.killed: list[set[str]] = []
        self.math = module.math
        self.copy_module = module.copy
        self.import_line = module.import_line
        self.func: Func | None = None
        self.self_type: ClassT | None = None
        self.loops = 0
        self.handling = 0
        self.exception_reads: set[ast.Name] = set()
        self.raises: dict[ast.Raise, tuple[str, ast.expr | None]] = {}
        self.catches: dict[ast.ExceptHandler, tuple[str, ...]] = {}

    def run(self) -> Program:
        order = self.collect_items()
        self.check_all([f for f in self.funcs.values() if f.node not in self.copies])
        if not self.module.executable:
            for func in [f for f in self.funcs.values() if f.node in self.copies and public(f.name)]:
                self.trial(func)
        with self.errors.within():
            self.check_dispatch()
        self.funcs = {name: f for name, f in self.funcs.items() if name in self.checked}
        return Program(
            classes=self.classes,
            class_order=order,
            funcs=self.funcs,
            types=self.types,
            uses=self.uses,
            calls=self.calls,
            arguments=self.arguments,
            tuple_indexes=self.tuple_indexes,
            destructures=self.destructures,
            fresh_subscripts=self.fresh_subscripts,
            wraps=self.wraps,
            unwrapped=self.unwrapped,
            for_loops=self.for_loops,
            truthy=self.truthy,
            comprehensions=self.comprehensions,
            formats=self.formats,
            receivers=self.receivers,
            frozen=self.frozen,
            bindings=self.bindings,
            keyed=self.keyed,
            raises=self.raises,
            catches=self.catches,
            exports=self.module.exports,
            exceptions=self.exceptions,
            postponed=self.module.postponed,
            boxes=self.boxes,
            views=self.views,
            lookups=self.lookups,
            boxings=self.boxings,
        )

    def check_once(self, func: Func) -> None:
        if func.node in self.errors.broken or func.name in self.checked:
            return
        self.checked.add(func.name)
        with self.errors.within(func.node, self.copies.get(func.node)):
            self.check_body(func)

    def check_all(self, pending: list[Func]) -> None:
        while pending:
            for func in pending:
                self.check_once(func)
            found = {f.name: f for f in [*self.called_copies(pending), *self.dispatched()]}
            pending = list(found.values())

    def called_copies(self, funcs: list[Func]) -> list[Func]:
        targets = [self.calls.get(n) for f in funcs for n in ast.walk(f.node) if isinstance(n, ast.Call)]
        called = dict.fromkeys(t.name for t in targets if isinstance(t, FnDef))
        return [self.funcs[name] for name in called if name in self.funcs and name not in self.checked]

    def trial(self, func: Func) -> None:
        errors, before = self.errors, set(self.checked)
        self.errors = Diagnostics()
        self.check_all([func])
        if self.errors.found:
            self.checked = before
        self.errors = errors

    def collect_items(self) -> list[str]:
        class_nodes, func_nodes = self.module.classes, self.module.funcs
        for node in class_nodes:
            with self.errors.within():
                self.declare_class(node)
        self.open_names = {c.base for c in self.classes.values() if c.base is not None}
        with self.errors.within():
            self.constants(func_nodes, class_nodes)
        self.errors.abort_if_errors()
        for node in class_nodes:
            with self.errors.within():
                self.class_fields(node)
        self.errors.abort_if_errors()
        for node in func_nodes:
            with self.errors.within():
                self.signature(node)
        for node in class_nodes:
            with self.errors.within():
                self.method_signatures(node)
        if self.module.guard:
            with self.errors.within():
                self.check_main()
        self.errors.abort_if_errors()
        for node in class_nodes:
            if node.name in self.constructed:
                self.constructor_fields(node)
        self.errors.abort_if_errors()
        return self.class_order()

    def plain_class(self, t: Type, node: ast.expr) -> str | None:
        work, seen = [t], set()
        while work:
            t = work.pop()
            work += components(t)
            if isinstance(t, DynT):
                self.shown_dyn.setdefault(t.name, node)
            if isinstance(t, ClassT | DynT) and t.name not in seen:
                seen.add(t.name)
                if not self.classes[t.name].dataclass:
                    return t.name
                work += self.classes[t.name].fields.values()
        return None

    def require_shown(self, t: Type, node: ast.expr, code: Code) -> None:
        name = self.plain_class(t, node)
        if name is not None:
            raise error_at(
                node,
                code,
                f"cannot show `{name}`: CPython prints its address",
                help_only("add `@dataclass` for a repr"),
            )

    def constructor_fields(self, node: ast.ClassDef) -> None:
        func = self.funcs[f"{node.name}.__init__"]
        with self.errors.within(func.node):
            self.check_body(func)
            self.checked.add(func.name)
            spelled = {var.name: var.type for var in func.vars.values()}
            fields = {name: spelled[field_local(name)] for name in self.constructed[node.name]}
            self.classes[node.name].fields = fields
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name in fields:
                    raise self.field_conflict(item, node.name)

    def declare_class(self, node: ast.ClassDef) -> None:
        if node.name in RESERVED or node.name in self.classes:
            raise already_named(node, node.name, "class")
        base = base_name(node) if node.bases else None
        self.classes[node.name] = Class(node.name, {}, node, dataclass=bool(node.decorator_list), base=base)

    def check_body(self, func: Func) -> None:
        self.func = func
        self.self_type = ClassT(func.owner) if func.owner else None
        self.loops = 0
        self.handling = 0
        self.partial = {}
        self.aliases = []
        self.narrowed = {}
        self.killed = []
        inline_constants(func.node, self.free[func.node], self.constant_values)
        self.block(func.node.body)
        self.unfilled()
        self.share_mutability(func)

    def constants(self, func_nodes: list[ast.FunctionDef], class_nodes: list[ast.ClassDef]) -> None:
        declared = self.module.constants
        for node in [*func_nodes, *class_nodes]:
            self.frozen |= frozen_displays(node)
        values = resolve_constants({name: c.value for name, c in declared.items()})
        for name, value in values.items():
            if name in RESERVED or name in self.classes or name in [f.name for f in func_nodes]:
                raise already_named(declared[name].value, name, "constant")
            annotation = declared[name].annotation
            values[name] = self.constant_value(value, None if annotation is None else self.resolve(annotation), name)
        for cls in class_nodes:
            inline_class_body(cls, defined_before(values, declared, cls))
        for func in func_nodes:
            inline_defaults(func, defined_before(values, declared, func))
        self.constant_values = values

    def is_variable_place(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) or (
            isinstance(e, ast.Attribute | ast.Subscript) and self.place_base(e) is not None
        )

    def place_base(self, e: ast.Attribute | ast.Subscript) -> Type | None:
        base = self.variable_place(e.value)
        if base is None or (isinstance(e, ast.Subscript) and (base == STR or isinstance(e.slice, ast.Slice))):
            return None
        return base

    def variable_place(self, e: ast.expr) -> Type | None:
        if isinstance(e, ast.Name):
            return self.place_type(e)
        if not isinstance(e, ast.Attribute | ast.Subscript) or (base := self.place_base(e)) is None:
            return None
        self.types[e] = self.member_type(e, base)
        return self.types[e]

    def check_name(self, name: str, node: ast.AST) -> None:
        if name in RESERVED or name in self.classes or (name in self.funcs and self.func is not None):
            raise already_named(node, name, "variable")

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def loop(self, body: list[ast.stmt], names: Narrowed | None = None) -> None:
        self.kill_assigned(body, lent=True)
        self.loops += 1
        self.narrowed_block(body, names or {})
        self.loops -= 1

    def condition(self, test: ast.expr) -> None:
        if isinstance(test, ast.BoolOp):
            self.tests.add(test)
        t = self.expr(test, BOOL, Mode.READ)
        if sized(t):
            self.truthy.add(test)
        elif t != BOOL:
            raise condition_error(test, t)

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        if isinstance(target, ast.Name):
            self.assign_name(target, value, annot)
            return
        self.assign_place(target, value)

    def variable(self, target: ast.Name) -> tuple[Func, Var | None]:
        func = self.current()
        return func, func.vars.get(self.bindings.key(target))

    def assign_name(self, target: ast.Name, value: ast.expr, annot: Type | None) -> None:
        func, var = self.variable(target)
        if self.starts_partial(target, value, var, annot):
            return
        if var is None and annot is None and self.bindings.key(target) in self.partial:
            self.fill_by_assignment(target, value)
            return
        if var is not None and annot is not None and annot != var.type:
            raise error_at(target, Code.INVALID_ASSIGNMENT, f"`{target.id}` was already declared as {show(var.type)}")
        if var is not None and var.kind is Kind.INOUT and isinstance(var.type, DynT):
            raise error_at(
                target,
                Code.INVALID_ASSIGNMENT,
                f"inout `{target.id}` may be a subclass object the caller passed as `{var.type.name}`, "
                "so it changes field by field and is not replaced whole",
                help_only(f"assign the fields of `{target.id}`"),
            )
        if not target.id.startswith(FIELD_LOCAL) and self.borrows(var, value, annot):
            self.borrow(target, value, var)
            return
        self.note_change(target)
        expected = annot or (var.type if var else None)
        t = self.stored_value(value, expected)
        if expected is not None and t != expected:
            raise mismatch(value, t, target.id, expected)
        self.bind_local(func, target, var, t)

    def bind_local(self, func: Func, target: ast.Name, var: Var | None, t: Type) -> None:
        if var is None:
            self.declare(func, target, Kind.LOCAL, t)
        self.types[target] = t

    def starts_partial(self, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
        empty = (
            (isinstance(value, ast.List) and not value.elts)
            or (isinstance(value, ast.Dict) and not value.keys)
            or empty_set(value)
        )
        if var is not None or annot is not None or not empty or self.bindings.key(target) in self.partial:
            return False
        self.check_name(target.id, target)
        self.partial[self.bindings.key(target)] = (target, value)
        return True

    def fill_by_assignment(self, target: ast.Name, value: ast.expr) -> None:
        name = self.bindings.key(target)
        literal = self.partial[name][1]
        t = self.stored_value(value, None)
        if not isinstance(t, PARTIALS[type(literal)][0]):
            raise error_at(
                value,
                Code.INVALID_ASSIGNMENT,
                f"`{target.id}` started as `{ast.unparse(literal)}`, so it cannot hold {show(t)}",
            )
        self.fill(name, t)
        self.types[target] = t

    def unfilled(self) -> None:
        for target, literal in self.partial.values():
            raise error_at(
                target,
                Code.MISSING_ANNOTATION,
                f"cannot infer the type of `{target.id}`; {partial_hint(target, literal, False)}",
            )

    def assign_place(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and (name := self.partial_kind(target.value, ast.Dict)) is not None:
            self.fill_dict(target, name, value)
            return
        place = self.writable_place(target)
        require_assignable(value, self.expr(value, place, Mode.OWN), place)

    def check_writable(self, target: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and isinstance(self.types.get(target.value), TupleT):
            raise error_at(
                target, Code.INVALID_ASSIGNMENT, "a tuple cannot be changed in place", help_only("build a new tuple")
            )

    def share_mutability(self, func: Func) -> None:
        changed = True
        while changed:
            grown = {source for target, source in self.aliases if target in func.mutable_borrows}
            changed = not grown <= func.mutable_borrows
            func.mutable_borrows |= grown

    def is_reference(self, value: ast.expr) -> bool:
        var = self.variable(value)[1] if isinstance(value, ast.Name) else None
        if var is None or is_copy(var.type):
            return False
        return var.kind in (Kind.LOOP, Kind.BORROW, Kind.INOUT, Kind.READ)

    def lends(self, value: ast.expr) -> bool:
        call = method_call(value)
        if call is None or call[1].attr != "get" or len(call[0].args) != 1:
            return False
        table = self.variable_place(call[1].value)
        return isinstance(table, DictT) and not immutable(table.value)

    def borrows(self, var: Var | None, value: ast.expr, annot: Type | None) -> bool:
        if self.lends(value):
            return annot is None and (var is None or var.kind is Kind.BORROW)
        if var is not None:
            return var.kind is Kind.BORROW
        if annot is None and self.is_reference(value):
            return True
        if (
            annot is not None
            or not isinstance(value, ast.Attribute | ast.Subscript)
            or not self.is_variable_place(value)
        ):
            return False
        return not is_copy(self.place_type(value))

    def borrow(self, target: ast.Name, value: ast.expr, var: Var | None) -> None:
        key, lent = self.bindings.key(target), self.lends(value)
        lent_names = self.current().lent
        if var is not None and (key in lent_names) != lent:
            what = "a value stored in a dict" if key in lent_names else "a field or a list element"
            raise error_at(
                target,
                Code.BORROWED_MUTATION,
                f"`{target.id}` borrows {what}",
                help_only("give the new value another name"),
            )
        if lent:
            lent_names.add(key)
        elif isinstance(value, ast.Name) and self.is_reference(value):
            self.aliases.append((self.bindings.key(target), self.bindings.key(value)))
        elif not (isinstance(value, ast.Attribute | ast.Subscript) and self.is_variable_place(value)):
            raise error_at(
                target,
                Code.BORROWED_MUTATION,
                f"`{target.id}` borrows a field or a list element",
                help_only("give the new value another name"),
            )
        t = self.expr(value, var.type if var else None, Mode.READ)
        self.kill_paths(set(), {self.path_key(value)})
        if var is None:
            self.declare(self.current(), target, Kind.BORROW, t)
        elif t != var.type:
            raise mismatch(value, t, target.id, var.type)
        self.types[target] = t

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and (base := self.variable_place(e.value)) is not None:
            t = self.member_type(e, base)
        else:
            raise error_at(e, Code.INVALID_ASSIGNMENT, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        name = self.bindings.key(e)
        if name in self.partial:
            raise error_at(
                e,
                Code.MISSING_ANNOTATION,
                f"`{e.id}` is used before its item type is known; {partial_hint(*self.partial[name], True)}",
            )
        var = self.current().vars.get(name)
        if var is not None:
            return self.narrowed_type(e, var.type)
        if e.id in self.funcs or e.id in self.classes:
            raise error_at(e, Code.INVALID_CALL, f"`{e.id}` must be called")
        raise error_at(e, Code.UNRESOLVED_REFERENCE, f"`{e.id}` is not defined")

    def field_type(self, e: ast.Attribute, base: Type) -> Type:
        if not isinstance(base, ClassT | DynT):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"{show(base)} has no fields")
        fields = self.classes[base.name].fields
        if e.attr not in fields:
            first = isinstance(e.ctx, ast.Store) and base.name in self.constructed
            raise error_at(
                e,
                Code.UNRESOLVED_ATTRIBUTE,
                f"`{base.name}` has no field `{e.attr}`",
                help_only(f"assign `self.{e.attr}` in `__init__` first") if first else None,
            )
        return fields[e.attr]

    def member_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        require_value(base, e)
        if isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load):
            return self.narrowed_type(e, self.field_type(e, base))
        if isinstance(e, ast.Attribute):
            return self.field_type(e, base)
        if base == STR:
            raise error_at(
                e, Code.INVALID_ASSIGNMENT, "a string cannot be changed in place", help_only("build a new string")
            )
        if isinstance(base, TupleT):
            return base.elems[self.tuple_index(e, base)]
        if isinstance(base, DictT):
            self.key_of(base, e.slice)
            return base.value
        keyed = e.slice if isinstance(e.slice, ast.Call) and e.slice in self.keyed else None
        if isinstance(base, SetT) and keyed is not None:
            return self.list_item(ListT(base.elem), keyed)
        if not isinstance(base, ListT):
            if keyed is not None:
                raise error_at(
                    keyed,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{ast.unparse(keyed.func)}` with a key takes a list, got {show(base)}",
                )
            raise error_at(e, Code.INVALID_INDEX, f"only lists can be indexed, got {show(base)}")
        if isinstance(e.slice, ast.Slice):
            raise error_at(
                e,
                Code.UNSUPPORTED_SYNTAX,
                "slices are not supported as assignment targets",
                help_only("build a new list"),
            )
        return self.list_item(base, e.slice)

    def list_item(self, t: ListT, index: ast.expr) -> Type:
        if self.expr(index, INT, Mode.READ) != INT:
            raise error_at(index, Code.INVALID_INDEX, "a list index must be int")
        return t.elem

    def tuple_index(self, e: ast.Subscript, base: TupleT) -> int:
        part = e.slice
        if not (isinstance(part, ast.Constant) and type(part.value) is int):
            raise error_at(e, Code.INVALID_INDEX, "a tuple index must be an int literal")
        if not -len(base.elems) <= part.value < len(base.elems):
            raise error_at(e, Code.INVALID_INDEX, f"tuple index {part.value} is out of range for {show(base)}")
        self.tuple_indexes[e] = part.value % len(base.elems)
        return self.tuple_indexes[e]

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        if use is Mode.INOUT and isinstance(expected, OptT):
            self.kill_paths({self.path_key(e)}, set())
        t = self.infer(e, expected, use)
        self.types[e] = t
        self.uses[e] = use
        t = self.stand_in(e, t, expected, use)
        return self.coerce(e, t, expected, use)

    def coerce(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
        if isinstance(expected, OptT) and t == expected.inner and use is not Mode.INOUT:
            if use is Mode.READ and not is_copy(t) and self.is_variable_place(e):
                self.views[e] = expected
            else:
                self.wraps[e] = expected
            return expected
        if use is Mode.INOUT and not self.is_variable_place(e):
            raise error_at(e, Code.INVALID_INOUT, "an inout argument must be a variable, a field or a list element")
        if use is Mode.INOUT:
            self.note_change(e)
        return t

    def note_change(self, e: ast.expr) -> None:
        self.kill_paths(set(), {self.path_key(e)})
        root = access_path(e)[0]
        if not self.is_variable_place(e) or not isinstance(root, ast.Name):
            return
        name = self.bindings.key(root)
        var = self.current().vars.get(name)
        if var is None or var.kind not in (Kind.LOOP, Kind.BORROW):
            return
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT and var.kind is Kind.LOOP:
            raise error_at(
                e, Code.BORROWED_MUTATION, f"cannot change loop variable `{var.name}`; it borrows a list element"
            )
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT:
            raise error_at(
                e, Code.BORROWED_MUTATION, f"cannot change `{var.name}`; it borrows a field or a list element"
            )
        inner = present(var.type)
        if isinstance(inner, ClassT | ListT | DictT):
            self.current().mutable_borrows.add(name)

    def infer(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        handler = getattr(self, f"infer_{type(e).__name__}", None)
        if handler is None:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported expression `{ast.unparse(e)}`")
        if isinstance(expected, OptT) and (isinstance(e, ast.List | ast.Dict | ast.Set | ast.Tuple) or empty_set(e)):
            expected = expected.inner
        return handler(e, expected, use)

    def infer_Constant(self, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
        if e.value is None and isinstance(expected, OptT):
            return expected
        return self.constant(e)

    def infer_Name(self, e: ast.Name, expected: Type | None, use: Mode) -> Type:
        t = self.name_type(e)
        if t == EXCEPTION and e not in self.exception_reads:
            raise error_at(
                e,
                Code.INVALID_EXCEPT,
                f"the caught exception `{e.id}` can only be printed, passed to `str()`, put in an f-string or raised",
            )
        return self.moved_whole(e, t, expected) if use is Mode.OWN else t

    def infer_Attribute(self, e: ast.Attribute | ast.Subscript, expected: Type | None, use: Mode) -> Type:
        base = self.base_type(e.value)
        if isinstance(e, ast.Subscript) and base == STR:
            self.index_bounds(e, "string")
            return STR
        if isinstance(e, ast.Subscript) and isinstance(base, ListT) and isinstance(e.slice, ast.Slice):
            self.index_bounds(e, "list")
            return copied_items(base, e, "`xs[a:b]`")
        return self.member_type(e, base)

    infer_Subscript = infer_Attribute

    def index_bounds(self, e: ast.Subscript, kind: str) -> None:
        part = e.slice
        bounds = [part]
        if isinstance(part, ast.Slice):
            bounds = [b for b in (part.lower, part.upper, part.step) if b is not None]
        for b in bounds:
            if self.expr(b, INT, Mode.READ) != INT:
                raise error_at(b, Code.INVALID_INDEX, f"a {kind} index must be int")
        self.fresh_subscripts.add(e)

    def infer_BoolOp(self, e: ast.BoolOp, expected: Type | None, use: Mode) -> Type:
        saved = dict(self.narrowed)
        for v in e.values:
            self.bool_operand(e, v)
            when_true, when_false = self.narrowing(v)
            self.narrow(when_true if isinstance(e.op, ast.And) else when_false)
        self.narrowed = saved
        return BOOL

    def bool_operand(self, e: ast.BoolOp, v: ast.expr) -> None:
        if e in self.tests:
            self.condition(v)
            return
        if self.expr(v, BOOL, Mode.READ) == BOOL:
            return
        first = ast.unparse(e.values[0])
        if isinstance(e.op, ast.Or):
            raise error_at(
                v,
                Code.IMPLICIT_TRUTHINESS,
                "`or` gives back one of its operands in CPython",
                help_only(f"write `{first} if {first} else ...`"),
            )
        raise error_at(
            v,
            Code.IMPLICIT_TRUTHINESS,
            "`and` gives back one of its operands in CPython",
            help_only(f"write `... if {first} else {first}`"),
        )

    def infer_JoinedStr(self, e: ast.JoinedStr, expected: Type | None, use: Mode) -> Type:
        for v in e.values:
            if isinstance(v, ast.FormattedValue):
                self.formatted(v)
        return STR

    def formatted(self, v: ast.FormattedValue) -> None:
        if v.conversion not in (-1, ord("s")):
            raise error_at(v, Code.INVALID_FORMAT, "an f-string field takes only the `!s` and `!r` conversions")
        self.reads_exception(v.value)
        t = self.expr(v.value, None, Mode.READ)
        spec = v.format_spec
        if t == EXCEPTION and spec is not None:
            raise error_at(
                spec, Code.INVALID_FORMAT, "a caught exception takes no format spec, as CPython's exceptions do not"
            )
        compound = t not in (*SCALARS, EXCEPTION)
        if compound and not printable(t):
            raise error_at(v.value, Code.INVALID_FORMAT, f"an f-string field cannot show {show(t)}")
        self.require_shown(t, v.value, Code.INVALID_FORMAT)
        if compound and spec is not None and v.conversion != ord("s"):
            raise error_at(
                spec,
                Code.INVALID_FORMAT,
                f"{show(t)} takes no format spec, as in CPython",
                help_only("write `!s` to format its text"),
            )
        assert spec is None or isinstance(spec, ast.JoinedStr)
        if spec is not None and not all(isinstance(p, ast.Constant) for p in spec.values):
            raise error_at(spec, Code.INVALID_FORMAT, "a format spec cannot contain `{...}`")
        text = "".join(str(p.value) for p in spec.values if isinstance(p, ast.Constant)) if spec else ""
        try:
            self.formats[v] = field(t, compound or v.conversion == ord("s"), text)
        except ValueError as err:
            raise error_at(v, Code.INVALID_FORMAT, str(err)) from None

    def infer_IfExp(self, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
        self.condition(e.test)
        narrowed = self.narrowing(e.test)
        optional = None if expected is not None else self.optional_branches(e, use, narrowed)
        if optional is not None:
            return optional
        body = self.branch(e.body, expected, use, narrowed[0])
        orelse = self.branch(e.orelse, expected or body, use, narrowed[1])
        if body != orelse:
            raise error_at(
                e, Code.MISMATCHED_TYPES, f"both branches must have one type, got {show(body)} and {show(orelse)}"
            )
        return body

    def optional_branches(self, e: ast.IfExp, use: Mode, narrowed: tuple[Narrowed, Narrowed]) -> Type | None:
        nones = [b for b in (e.body, e.orelse) if is_none(b)]
        if len(nones) != 1:
            return None
        other = e.orelse if nones[0] is e.body else e.body
        t = stored(self.branch(other, None, use, narrowed[0] if other is e.body else narrowed[1]), other)
        optional = t if isinstance(t, OptT) else OptT(t)
        self.coerce(other, t, optional, use)
        self.branch(nones[0], optional, use, narrowed[0] if nones[0] is e.body else narrowed[1])
        return optional

    def branch(self, e: ast.expr, expected: Type | None, use: Mode, names: Narrowed) -> Type:
        saved = dict(self.narrowed)
        self.narrow(names)
        t = self.expr(e, expected, use)
        self.narrowed = saved
        return t

    def infer_Call(self, e: ast.Call, expected: Type | None, use: Mode) -> Type:
        if empty_set(e):
            if not isinstance(expected, SetT):
                raise error_at(
                    e,
                    Code.MISSING_ANNOTATION,
                    "cannot infer the type of `set()`",
                    help_only("annotate it like `s: set[int] = set()`"),
                )
            self.calls[e] = expected
            return expected
        t = self.call(e)
        if e in self.lookups and use is Mode.OWN:
            raise error_at(
                e,
                Code.MOVE_OUT_OF_BORROW,
                "`get` lends the value the dict stores, as CPython returns the stored object, so it cannot be moved",
                help_only("bind it to a new name without an annotation, or copy it with `copy.deepcopy(...)`"),
            )
        return t

    def infer_Lambda(self, e: ast.Lambda, expected: Type | None, use: Mode) -> Type:
        raise error_at(
            e, Code.UNSUPPORTED_SYNTAX, "a lambda is supported only as the `key` of sorted, list.sort, min and max"
        )

    def constant(self, e: ast.Constant) -> Type:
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
        if v is None:
            raise error_at(e, Code.OPTIONAL_VALUE, "`None` needs a `T | None` type here")
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, f"unsupported literal `{ast.unparse(e)}`")


def check_types(module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> Program:
    return Checker(module, lowered, resolved, fresh, errors).run()

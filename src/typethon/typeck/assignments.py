import ast
from collections.abc import Sequence
from typing import NoReturn

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only, readonly_fix, readonly_value
from typethon.middle.program import (
    FIELD_LOCAL,
    INIT,
    KEY_LOCAL,
    FnDef,
    Func,
    RefMode,
    Var,
)
from typethon.middle.types import (
    NONE,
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
    VarTupleT,
    copied_items,
    holds_loans,
    holds_views,
    immutable,
    is_copy,
    lendable_type,
    lent_empty,
    present,
    shared_items,
    show,
    stored,
)
from typethon.syntax.astutil import (
    access_path,
    awaited_call,
    called,
    empty_set,
    is_none,
    leaves,
    method_call,
    named,
    only_name,
    own_nodes,
    source_text,
    subscripted_name,
    takes_slice,
)
from typethon.syntax.walk import children, walk
from typethon.typeck.collect import (
    mismatch,
)
from typethon.typeck.context import CheckContext, Narrowed
from typethon.typeck.statements import require_assignable

VIEWED = (ast.ListComp, ast.DictComp, ast.List, ast.Subscript, ast.Call)
TABLES = (ListT, DictT, SetT)
PARTIALS: dict[type[ast.expr], tuple[type, str, str]] = {
    ast.List: (ListT, "append to it", "list[int] = []"),
    ast.Dict: (DictT, "set a key", "dict[str, int] = {}"),
    ast.Call: (SetT, "add to it", "set[int] = set()"),
}


BORROWED_PARTS = "a tuple that holds items the call borrows"
UNPACK_FIX = help_only("unpack the tuple into variables, as `items, total = ...`")
NO_VIEW = help_only("return a list of `copy.deepcopy` of each item")
MIXED = help_only("return only lists of borrowed items, or `[]`, or collect `copy.deepcopy` of each item everywhere")
OWNED = "a list that owns its items"


def empty_display(e: ast.expr) -> bool:
    return (isinstance(e, ast.List) and not e.elts) or (isinstance(e, ast.Dict) and not e.keys)


def empty_table(e: ast.expr) -> bool:
    return empty_display(e) or empty_set(e, ("set",))


def partial_hint(target: ast.Name, literal: ast.expr, first: bool) -> str:
    _, how, example = PARTIALS[type(literal)]
    return f"{how}{' first' if first else ''} or annotate it like `{target.id}: {example}`"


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


def needs_optional(literal: ast.expr) -> CompileError:
    return error_at(literal, Code.OPTIONAL_VALUE, "`None` needs a `T | None` type here")


STORED = "a field or a list element"


def quiet(e: ast.expr) -> bool:
    nodes = list(walk(e))
    calls = [n.func for n in nodes if isinstance(n, ast.Call)]
    return not any(isinstance(n, ast.Await) for n in nodes) and all(
        named(f, ("len", "str", "int", "sum")) for f in calls
    )


def held_among(found: Sequence[Type | None]) -> Type | None:
    return next((present(t) for t in found if t != NONE), None)


class Assignments(CheckContext):
    aliases: list[tuple[str, str]]
    uses: dict[ast.expr, Mode]
    partial: dict[str, tuple[ast.Name, ast.expr]]
    nones: dict[str, ast.expr]

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        if isinstance(target, ast.Name):
            self.assign_name(target, value, annot)
            return
        self.assign_place(target, value)

    def assign_name(self, target: ast.Name, value: ast.expr, annot: Type | None) -> None:
        func, var = self.variable(target)
        var = var or self.module_value(target)
        annot = annot or self.learned_optional(func, target, var) or self.learned_table(func, target, var, value)
        if self.starts_none(target, value, var, annot) or self.starts_partial(target, value, var, annot):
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
        if self.borrows_slot(target):
            self.borrow_slot(target, value, annot or (var.type if var else None))
            return
        taken = self.module.modes.takes(func.name, self.bindings.key(target))
        if not taken and not target.id.startswith((FIELD_LOCAL, KEY_LOCAL)) and self.borrows(var, value, annot):
            self.borrow(target, value, var)
            return
        self.learn_borrow(target, value)
        self.note_change(target)
        if isinstance(value, ast.Call):
            self.pinned.add(value)
        expected = annot or (var.type if var else None)
        t = self.stored_value(self.lendable(value), expected)
        if expected is not None and t != expected:
            raise mismatch(value, t, target.id, expected)
        self.bind_local(func, target, var, expected or t, self.list_kind(target, var, value))
        if isinstance(value, ast.Dict) and annot is None:
            self.displays[self.bindings.key(target)] = value

    def borrows_slot(self, target: ast.Name) -> bool:
        return self.module.modes.borrows(self.current().name, self.bindings.key(target))

    def starts_none(self, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
        func = self.current()
        if var is not None and var.type == NONE and annot is None and not is_none(value):
            self.learn_optional(func, target, value)
        if annot is not None or not is_none(value) or func.name == INIT or (var is not None and var.type != NONE):
            return False
        if self.borrows_slot(target):
            return False
        self.nones.setdefault(self.bindings.key(target), value)
        self.bind_local(func, target, var, self.read_as(value, NONE))
        return True

    def learned_optional(self, func: Func, target: ast.Name, var: Var | None) -> Type | None:
        found = self.module.modes.optional.get((func.name, self.bindings.key(target)))
        return OptT(found) if found is not None and var is None else None

    def learn_optional(self, func: Func, target: ast.Name, value: ast.expr) -> None:
        self.remember_optional(func, target, self.stored_value(value, None))

    def remember_optional(self, func: Func, target: ast.Name, t: Type) -> None:
        slot, known = (func.name, self.bindings.key(target)), self.module.modes.optional
        if t != NONE and not holds_loans(t) and slot not in known:
            known[slot] = present(t) or t
            raise CompileError()

    def learn_ahead(self, name: str) -> None:
        func = self.current()
        if not isinstance(func.node, ast.FunctionDef) or name in self.looking:
            return
        later = [n for n in own_nodes(func.node) if isinstance(n, ast.Assign) and self.gives_value_to(n, name)]
        self.looking.add(name)
        try:
            for n in sorted(later, key=lambda n: (n.lineno, n.col_offset)):
                self.learn_from(func, n)
        finally:
            self.looking.discard(name)

    def learn_from(self, func: Func, s: ast.Assign) -> None:
        try:
            t = stored(self.expr(s.value, None, Mode.READ), s.value)
        except CompileError:
            return
        self.remember_optional(func, only_name(s), t)

    def gives_value_to(self, s: ast.Assign, name: str) -> bool:
        target = s.targets[0]
        known = isinstance(s.value, ast.Name | ast.Attribute | ast.Subscript | ast.Call | ast.Constant)
        return (
            len(s.targets) == 1
            and isinstance(target, ast.Name)
            and known
            and self.bindings.key(target) == name
            and not is_none(s.value)
        )

    def lendable(self, value: ast.expr) -> ast.expr:
        if isinstance(value, VIEWED):
            self.viewable.add(value)
        return value

    def gathers_lent(self, value: ast.expr) -> bool:
        return value in self.comprehensions and self.comprehensions[value][0] in self.lent_gathers

    def view_parts(self, value: ast.expr, ret: Type) -> list[ast.expr]:
        if isinstance(value, ast.IfExp):
            return [*self.view_parts(value.body, ret), *self.view_parts(value.orelse, ret)]
        if type(ret) is TupleT:
            if not isinstance(value, ast.Tuple) or len(value.elts) != len(ret.elems):
                return [value]
            pairs = zip(value.elts, ret.elems, strict=True)
            return [p for part, t in pairs if holds_views(t) for p in self.view_parts(part, t)]
        return [value] if holds_views(ret) else []

    def lent_value(self, value: ast.expr) -> bool:
        return value in self.lent_items or self.gathers_lent(value) or value in self.borrowed

    def is_view(self, value: ast.expr) -> bool:
        var = self.named_variable(value)
        return var is not None and var.kind is Kind.VIEW

    def lent_form(self, part: ast.expr) -> bool:
        return self.is_view(part) if isinstance(part, ast.Name) else self.lent_value(part)

    def view_return(self, func: Func, value: ast.expr, ret: Type) -> Type:
        parts = self.view_parts(value, ret)
        for part in parts:
            self.lendable(part)
        t = self.expr(value, ret, Mode.OWN)
        lent = [part for part in parts if self.lent_form(part)]
        owned = [part for part in parts if part not in lent and not empty_display(part)]
        if lent and not func.viewing and not self.module.modes.view(func):
            raise error_at(lent[0], Code.MOVE_OUT_OF_BORROW, f"`{func.name}` cannot return items it borrows", NO_VIEW)
        if lent and not func.viewing:
            raise CompileError()
        if func.viewing and owned:
            raise error_at(owned[0], Code.SHARED_REFERENCE, f"`{func.name}` returns borrowed items, not {OWNED}", MIXED)
        return t

    def list_kind(self, target: ast.Name, var: Var | None, value: ast.expr) -> Kind:
        lent = self.lent_value(value)
        if value in self.borrowed and type(self.types[value]) is TupleT:
            raise error_at(target, Code.MOVE_OUT_OF_BORROW, f"`{target.id}` would hold {BORROWED_PARTS}", UNPACK_FIX)
        if var is not None and (var.kind is Kind.VIEW) != lent:
            raise self.item_ownership(target, lent)
        return Kind.VIEW if lent else Kind.LOCAL

    def lendable_part(self, value: ast.expr) -> bool:
        if isinstance(value, ast.Name):
            var = self.named_variable(value)
            return var is not None and var.kind in (Kind.LOOP, Kind.BORROW) and lendable_type(var.type)
        if isinstance(value, ast.Attribute | ast.Subscript):
            return self.is_member(value) and self.immovable(value) and lendable_type(self.place_type(value))
        callee = self.called_function(value) if isinstance(value, ast.Call) else self.awaited_lender(value)
        return callee is not None and callee.lends is not RefMode.NEVER and lendable_type(callee.returned)

    def borrowed_part(self, value: ast.expr) -> bool:
        callee = None if isinstance(value, ast.Name) else self.called_function(value) or self.awaited_lender(value)
        return self.is_view(value) or self.lendable_part(value) or (callee is not None and callee.viewing)

    def copy_borrowed(self, e: ast.Call, init: Func | None) -> None:
        owned = None if init is None else [p.name for p in init.params if p.mode is Mode.OWN]
        names = [None] * len(e.args) if init is None else [p.name for p in init.params]
        held = [*zip(names, e.args, strict=False), *((kw.arg, kw.value) for kw in e.keywords)]
        copied: dict[ast.expr, ast.expr] = {}
        for i, (name, value) in enumerate(held):
            stored = owned is None or name in owned
            if stored and all(quiet(later) for _, later in held[i + 1 :]) and self.borrowed_part(value):
                copied[value] = called("$web_copy", [value], value)
        e.args = [copied.get(a, a) for a in e.args]
        for kw in e.keywords:
            kw.value = copied.get(kw.value, kw.value)

    def immovable(self, value: ast.expr) -> bool:
        path = access_path(value)
        indexed = any(isinstance(p, ast.Subscript) and isinstance(self.types.get(p.value), TABLES) for p in path)
        return not self.names_owner(path[0]) or indexed

    def item_ownership(self, target: ast.Name, lent: bool) -> CompileError:
        held = "borrows its items" if lent else "owns its items"
        text = f"`{target.id}` holds a list that {'owns' if lent else 'borrows'} its items, and this one {held}"
        return error_at(target, Code.BORROWED_MUTATION, text, help_only("give the new list another name"))

    def bind_local(self, func: Func, target: ast.Name, var: Var | None, t: Type, kind: Kind = Kind.LOCAL) -> None:
        if var is None:
            self.declare(func, target, kind, t)
        self.types[target] = t

    def starts_partial(self, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
        if var is not None or annot is not None or not empty_table(value) or self.bindings.key(target) in self.partial:
            return False
        if isinstance(value, ast.List | ast.Dict) and self.loosened(value):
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
                f"`{target.id}` started as `{source_text(literal)}`, so it cannot hold {show(t)}",
            )
        self.fill(name, t)
        self.types[target] = t

    def unfilled(self) -> None:
        for literal in self.nones.values():
            raise needs_optional(literal)
        for name, (target, literal) in self.partial.items():
            if self.current().name != INIT or name not in self.module.values:
                raise self.uninferred(target, literal)
            self.current().waiting[name] = (target, literal)

    def uninferred(self, target: ast.Name, literal: ast.expr) -> CompileError:
        message = f"cannot infer the type of `{target.id}`; {partial_hint(target, literal, False)}"
        return error_at(target, Code.MISSING_ANNOTATION, message)

    def learned_table(self, func: Func, target: ast.Name, var: Var | None, value: ast.expr) -> Type | None:
        found = self.module.modes.tables.get(self.bindings.key(target))
        return found if func.name == INIT and var is None and empty_table(value) else None

    def report_unsettled(self) -> None:
        init = self.funcs.get(INIT)
        if self.module.modes.size == self.known_modes and init is not None:
            for target, literal in init.waiting.values():
                with self.errors.within(init.node):
                    raise self.uninferred(target, literal)
        self.report_pending()

    def assign_place(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and (name := self.partial_kind(target.value, ast.Dict)) is not None:
            self.fill_dict(target, name, value)
            return
        if takes_slice(target):
            self.assign_slice(target, value)
            return
        place = self.writable_place(target)
        self.require_same_target(target, value)
        try:
            require_assignable(value, self.expr(value, place, Mode.OWN), place)
        except CompileError:
            root = subscripted_name(target)
            shown = None if root is None else self.displays.get(self.bindings.key(root))
            if shown is not None:
                self.loosen(shown)
            raise

    def require_same_target(self, target: ast.expr, value: ast.expr) -> None:
        root = access_path(target)[0]
        if not isinstance(root, ast.Name) or not self.gives_another(root, value):
            return
        if any(isinstance(part, ast.expr) and part in self.unwrapped for part in walk(target)):
            raise error_at(
                value,
                Code.INVALID_ASSIGNMENT,
                f"this gives `{root.id}` another value, so `{source_text(target)}` is no longer the one tested",
                help_only(f"assign `{root.id}` in a statement of its own, and test it again"),
            )

    def gives_another(self, name: ast.Name, value: ast.expr) -> bool:
        return self.is_among(name, [n.target for n in walk(value) if isinstance(n, ast.NamedExpr)])

    def is_among(self, name: ast.Name, others: list[ast.Name]) -> bool:
        return any(self.bindings.key(other) == self.bindings.key(name) for other in others)

    def changed(self, target: ast.Subscript) -> Type:
        t = self.expr(target.value, None, Mode.INOUT)
        self.check_writable(target)
        return t

    def slice_target(self, target: ast.Subscript) -> ListT:
        t = self.changed(target)
        if not isinstance(t, ListT):
            raise error_at(target, Code.INVALID_INDEX, f"only a list changes through a slice, got {show(t)}")
        self.slice_bounds(target.slice, "list")
        self.types[target] = t
        return t

    def assign_slice(self, target: ast.Subscript, value: ast.expr) -> None:
        t = self.slice_target(target)
        lent = not shared_items(t) or self.is_variable_place(value)
        got = self.expr(value, t, Mode.READ if lent else Mode.OWN)
        require_assignable(value, got, t)
        if lent:
            copied_items(t, value, f"`{source_text(target)} = {source_text(value)}`")

    def check_writable(self, target: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and isinstance(self.types.get(target.value), TupleT | VarTupleT):
            raise error_at(
                target, Code.INVALID_ASSIGNMENT, "a tuple cannot be changed in place", help_only("build a new tuple")
            )

    def share_mutability(self, func: Func) -> None:
        sources = self.sources(func)
        self.own_copies(func, sources)
        module = {name for name, var in func.vars.items() if var.kind is Kind.GLOBAL}
        aliases = [*self.aliases, *((t, s) for t, names in sources.items() for s in names & module)]
        aliases += self.parts_of_borrows(func)
        changed = True
        while changed:
            grown = {source for target, source in aliases if target in func.mutable_borrows}
            changed = not grown <= func.mutable_borrows
            func.mutable_borrows |= grown

    def parts_of_borrows(self, func: Func) -> list[tuple[str, str]]:
        borrowed = {name for name, var in func.vars.items() if var.kind in (Kind.LOOP, Kind.BORROW)}
        bound = [(target, value) for target, value in map(binding, own_nodes(func.node)) if target and value]
        return [
            (name, source)
            for target, value in bound
            for source in {self.bindings.key(n) for n in self.lent_names(value)} & borrowed
            for name in self.bindings.targets(target)
        ]

    def lent_names(self, value: ast.expr) -> list[ast.Name]:
        if isinstance(value, ast.Name):
            return [value]
        if isinstance(value, ast.IfExp):
            return [*self.lent_names(value.body), *self.lent_names(value.orelse)]
        if isinstance(value, ast.Attribute | ast.Subscript | ast.Await):
            return self.lent_names(value.value)
        if not isinstance(value, ast.Call):
            return []
        target = self.calls.get(value)
        lender = isinstance(target, FnDef) and self.funcs[target.name].lends is not RefMode.NEVER
        found = self.lent_names(value.func.value) if isinstance(value.func, ast.Attribute) else []
        for part in value.args if lender or named(value.func, ("enumerate", "zip", "reversed")) else []:
            found += self.lent_names(part)
        return found

    def sources(self, func: Func) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {}
        for n in own_nodes(func.node):
            target, value = binding(n)
            if target is None or value is None:
                continue
            names = {self.bindings.key(v) for v in read_from(value)}
            for name in self.bindings.targets(target):
                found.setdefault(name, set()).update(names)
        return found

    def own_copies(self, func: Func, sources: dict[str, set[str]]) -> None:
        for name, names in sources.items():
            var = func.vars.get(name)
            if var is None or var.kind is not Kind.BORROW or not immutable(var.type) or name in func.lent:
                continue
            if any(func.vars[root].kind is Kind.GLOBAL for root in names if root in func.vars):
                var.kind = Kind.LOCAL

    def named_variable(self, value: ast.expr) -> Var | None:
        return self.variable(value)[1] if isinstance(value, ast.Name) else None

    def is_reference(self, value: ast.expr) -> bool:
        var = self.named_variable(value)
        if var is None or is_copy(var.type) or self.opened(value):
            return False
        return var.kind in (Kind.LOOP, Kind.BORROW, Kind.INOUT, Kind.READ, Kind.CAPTURE, Kind.GLOBAL)

    def changes_module_value(self, e: ast.expr, root: ast.Name, var: Var | None) -> bool:
        if var is not None and var.kind is Kind.GLOBAL:
            return True
        built = self.current().name == INIT and root.id in self.module.values and self.bindings.key(root) == root.id
        return built and self.initializing and not self.rebinds(e)

    def rebinds(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT

    def awaited_lender(self, value: ast.expr) -> Func | None:
        call = awaited_call(value)
        callee = None if call is None else self.callee_named(call.func)
        lent = callee is not None and callee.coroutine and callee.lends is not RefMode.NEVER and not callee.patterns
        return callee if lent else None

    def lends(self, value: ast.expr) -> bool:
        if isinstance(value, ast.Await):
            return self.awaited_lender(value) is not None
        if isinstance(value, ast.Subscript) and value in self.rewrites:
            value = self.rewrites[value].call
        callee = self.called_function(value)
        if callee is not None and callee.lends is not RefMode.NEVER:
            return True
        call = method_call(value)
        if call is None or call[1].attr != "get" or len(call[0].args) != 1:
            return False
        table = self.variable_place(call[1].value)
        return isinstance(table, DictT) and not immutable(table.value)

    def called_function(self, value: ast.expr) -> Func | None:
        if not isinstance(value, ast.Call):
            return self.reader(value) if isinstance(value, ast.Attribute | ast.Subscript) else None
        callee = self.callee_named(value.func)
        if callee is None or not callee.patterns or callee.template is not None:
            return callee
        if not self.module.modes.lends_some(callee):
            return None
        self.expr(value, None, Mode.READ)
        target = self.calls[value]
        return self.funcs[target.name] if isinstance(target, FnDef) else None

    def unknown(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) and self.named_variable(e) is None

    def reader(self, value: ast.Attribute | ast.Subscript) -> Func | None:
        root = access_path(value)[0]
        if self.unknown(root):
            return None
        base = self.variable_place(value.value)
        if base is None:
            return None
        return self.getter(value, base) if isinstance(value, ast.Attribute) else self.method_of(base, "__getitem__")

    def callee_named(self, f: ast.expr) -> Func | None:
        if isinstance(f, ast.Name):
            return self.funcs.get(f.id) if self.named_variable(f) is None else None
        if not isinstance(f, ast.Attribute):
            return None
        owner, var = self.static_owner(f.value)
        if owner is not None and var is None:
            return self.funcs.get(f"{owner}.{f.attr}")
        root = access_path(f.value)[0]
        held = self.lends(root) if isinstance(root, ast.Call) else self.named_variable(root) is not None
        base = self.variable_place(f.value) if held else None
        return None if base is None else self.method_of(base, f.attr)

    def borrows(self, var: Var | None, value: ast.expr, annot: Type | None) -> bool:
        if self.current().name == INIT:
            return False
        if var is not None:
            return var.kind is Kind.BORROW and (annot is None or not self.lends(value))
        return annot is None and (self.borrowable(value, False) or self.is_reference(value) or self.is_stored(value))

    def is_stored(self, value: ast.expr) -> bool:
        return self.is_member(value) and not is_copy(self.place_type(value))

    def is_member(self, value: ast.expr) -> bool:
        return isinstance(value, ast.Attribute | ast.Subscript) and self.is_variable_place(value)

    def learn_borrow(self, target: ast.Name, value: ast.expr) -> None:
        modes, slot = self.module.modes, (self.current().name, self.bindings.key(target))
        if slot[0] != INIT and slot not in modes.owning and self.lent_leaf(value):
            modes.borrowing.add(slot)
            raise CompileError()

    def lent_leaf(self, value: ast.expr) -> bool:
        parts = leaves(value)
        if any(self.borrowable(leaf, False) for leaf in parts):
            return True
        return len(parts) > 1 and any(map(self.shared_reference, parts)) and any(map(self.made_here, parts))

    def shared_reference(self, value: ast.expr) -> bool:
        var = self.named_variable(value)
        return var is not None and self.is_reference(value) and lendable_type(present(var.type) or var.type)

    def borrow_slot(self, target: ast.Name, value: ast.expr, declared: Type | None) -> None:
        found = self.borrowed_types(target, value, declared)
        inner = held_among(found)
        t = declared if declared is not None or inner is None else inner if set(found) == {inner} else OptT(inner)
        if t is None or immutable(t) or any(got not in (t, present(t), NONE) for got in found):
            self.own_slot(target)
        if lent_empty(t):
            self.current().lent.add(self.bindings.key(target))
        if isinstance(value, ast.IfExp):
            self.read_as(value, t)
        self.bind_borrow(target, value, t)

    def own_slot(self, target: ast.Name) -> NoReturn:
        self.module.modes.owning.add((self.current().name, self.bindings.key(target)))
        raise CompileError()

    def borrowed_types(self, target: ast.Name, value: ast.expr, declared: Type | None) -> list[Type]:
        if isinstance(value, ast.IfExp):
            return self.branch_types(target, value, declared)
        if is_none(value):
            return [self.read_as(value, NONE)]
        if self.unknown(value) or not self.borrowable(value, True):
            self.own_slot(target)
        if isinstance(value, ast.Name):
            self.alias(target, value)
        return [self.expr(value, None, Mode.READ)]

    def borrowable(self, value: ast.expr, places: bool) -> bool:
        return self.lends(value) or self.lends_default(value) or (places and self.is_variable_place(value))

    def lends_default(self, value: ast.expr) -> bool:
        call = method_call(value)
        if call is None or call[1].attr != "get" or len(call[0].args) != 2:
            return False
        if self.unknown(access_path(call[1].value)[0]):
            return False
        table = self.variable_place(call[1].value)
        return isinstance(table, DictT) and lendable_type(table.value)

    def branch_types(self, target: ast.Name, value: ast.IfExp, declared: Type | None) -> list[Type]:
        made: list[tuple[ast.expr, Narrowed]] = []

        def visit(branch: ast.expr) -> list[Type]:
            if self.made_here(branch):
                made.append((branch, dict(self.narrowed)))
                return []
            return self.borrowed_types(target, branch, declared)

        found = [t for part in self.each_branch(value, visit) for t in part]
        if made and all(t == NONE for t in found):
            self.own_slot(target)
        expected = present(declared) or held_among(found)
        for branch, names in made:
            saved, self.narrowed = self.narrowed, names
            found.append(self.stored_value(branch, expected))
            self.narrowed = saved
        return found

    def made_here(self, branch: ast.expr) -> bool:
        if isinstance(branch, ast.IfExp) or is_none(branch) or self.unknown(branch):
            return False
        return not self.borrowable(branch, True)

    def alias(self, target: ast.Name, source: ast.Name) -> None:
        self.aliases.append((self.bindings.key(target), self.bindings.key(source)))

    def lends_optional(self, value: ast.expr) -> bool:
        callee = self.awaited_lender(value) or self.called_function(value)
        return callee is None or callee.lends is RefMode.NEVER or lent_empty(callee.returned)

    def borrow(self, target: ast.Name, value: ast.expr, var: Var | None) -> None:
        self.check_borrowed(target, value, var)
        t = self.expr(value, var.type if var else None, Mode.READ)
        if var is not None and t != var.type:
            raise mismatch(value, t, target.id, var.type)
        self.bind_borrow(target, value, t)

    def bind_borrow(self, target: ast.Name, value: ast.expr, t: Type) -> None:
        self.kill_paths(set(), {self.path_key(leaf) for leaf in leaves(value)})
        if self.variable(target)[1] is None:
            self.declare(self.current(), target, Kind.BORROW, t)
        self.types[target] = t

    def check_borrowed(self, target: ast.Name, value: ast.expr, var: Var | None) -> None:
        key, lent = self.bindings.key(target), self.lends(value)
        lent_names = self.current().lent
        if var is not None and (key in lent_names) != (lent and self.lends_optional(value)):
            raise self.rebinds_borrow(target, var, "a value stored in a dict" if key in lent_names else STORED)
        if lent:
            lent_names |= {key} if self.lends_optional(value) else set()
        elif isinstance(value, ast.Name) and self.is_reference(value):
            self.alias(target, value)
        elif not (self.is_member(value) or self.lends_default(value)):
            raise self.rebinds_borrow(target, var, STORED)

    def takes_copy(self, target: ast.Name, var: Var | None) -> bool:
        slot = (self.current().name, self.bindings.key(target))
        if var is None or not immutable(var.type) or slot in self.module.modes.taking:
            return False
        self.module.modes.taking.add(slot)
        return True

    def rebinds_borrow(self, target: ast.Name, var: Var | None, what: str) -> CompileError:
        if self.takes_copy(target, var):
            return CompileError()
        return error_at(
            target,
            Code.BORROWED_MUTATION,
            f"`{target.id}` borrows {what}",
            help_only("give the new value another name"),
        )

    def require_unfrozen(self, e: ast.expr) -> None:
        for node in access_path(e):
            base = self.owner_type(node)
            if isinstance(base, ClassT | DynT) and self.classes[base.name].frozen:
                raise error_at(
                    node,
                    Code.INVALID_ASSIGNMENT,
                    f"cannot change `{source_text(node)}`: `{base.name}` is a frozen dataclass",
                    help_only(f"build a new `{base.name}` with the changed value"),
                )

    def note_change(self, e: ast.expr) -> None:
        self.kill_paths(set(), {self.path_key(e)})
        root = access_path(e)[0]
        if not self.is_variable_place(e) or not isinstance(root, ast.Name):
            return
        self.require_unfrozen(e)
        name = self.bindings.key(root)
        var = self.visible(root)
        if var is not None and var.kind is Kind.GLOBAL and self.module.executable:
            if not is_copy(var.type):
                self.current().mutable_borrows.add(name)
            return
        if self.changes_module_value(e, root, var):
            raise error_at(e, Code.READONLY_GLOBAL, readonly_value(root.id, "changed"), readonly_fix(root.id))
        if var is None or var.kind not in (Kind.LOOP, Kind.BORROW):
            return
        if self.rebinds(e) and var.kind is Kind.LOOP:
            raise error_at(
                e, Code.BORROWED_MUTATION, f"cannot change loop variable `{var.name}`; it borrows a list element"
            )
        if self.rebinds(e):
            if self.takes_copy(root, var):
                raise CompileError()
            raise error_at(
                e, Code.BORROWED_MUTATION, f"cannot change `{var.name}`; it borrows a field or a list element"
            )
        if not immutable(var.type):
            self.current().mutable_borrows.add(name)

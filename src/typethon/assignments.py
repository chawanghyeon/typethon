import ast

from typethon.astutil import access_path, empty_set, leaves, method_call, source_text, takes_slice
from typethon.codes import Code
from typethon.collect import (
    mismatch,
)
from typethon.context import CheckContext
from typethon.errors import error_at, help_only, readonly_fix, readonly_value
from typethon.program import (
    FIELD_LOCAL,
    INIT,
    FnDef,
    Func,
    RefMode,
    Var,
)
from typethon.statements import require_assignable
from typethon.syntax import own_nodes
from typethon.types import (
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    Mode,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    copied_items,
    immutable,
    is_copy,
    lent_empty,
    shared_items,
    show,
)

PARTIALS: dict[type[ast.expr], tuple[type, str, str]] = {
    ast.List: (ListT, "append to it", "list[int] = []"),
    ast.Dict: (DictT, "set a key", "dict[str, int] = {}"),
    ast.Call: (SetT, "add to it", "set[int] = set()"),
}


def partial_hint(target: ast.Name, literal: ast.expr, first: bool) -> str:
    _, how, example = PARTIALS[type(literal)]
    return f"{how}{' first' if first else ''} or annotate it like `{target.id}: {example}`"


def binding(n: ast.AST) -> tuple[ast.expr | None, ast.expr | None]:
    if isinstance(n, ast.For | ast.comprehension):
        return n.target, n.iter
    if isinstance(n, ast.Assign):
        return n.targets[0], n.value
    return (n.target, n.value) if isinstance(n, ast.AnnAssign) else (None, None)


class Assignments(CheckContext):
    aliases: list[tuple[str, str]]
    uses: dict[ast.expr, Mode]
    partial: dict[str, tuple[ast.Name, ast.expr]]

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        if isinstance(target, ast.Name):
            self.assign_name(target, value, annot)
            return
        self.assign_place(target, value)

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
        if isinstance(value, ast.Call):
            self.pinned.add(value)
        expected = annot or (var.type if var else None)
        t = self.stored_value(value, expected)
        if expected is not None and t != expected:
            raise mismatch(value, t, target.id, expected)
        self.bind_local(func, target, var, expected or t)

    def bind_local(self, func: Func, target: ast.Name, var: Var | None, t: Type) -> None:
        if var is None:
            self.declare(func, target, Kind.LOCAL, t)
        self.types[target] = t

    def starts_partial(self, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
        empty = (
            (isinstance(value, ast.List) and not value.elts)
            or (isinstance(value, ast.Dict) and not value.keys)
            or empty_set(value, ("set",))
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
                f"`{target.id}` started as `{source_text(literal)}`, so it cannot hold {show(t)}",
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
        if takes_slice(target):
            self.assign_slice(target, value)
            return
        place = self.writable_place(target)
        require_assignable(value, self.expr(value, place, Mode.OWN), place)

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
        changed = True
        while changed:
            grown = {source for target, source in aliases if target in func.mutable_borrows}
            changed = not grown <= func.mutable_borrows
            func.mutable_borrows |= grown

    def sources(self, func: Func) -> dict[str, set[str]]:
        found: dict[str, set[str]] = {}
        for n in own_nodes(func.node):
            target, value = binding(n)
            if target is None or value is None:
                continue
            names = {self.bindings.key(v) for v in ast.walk(value) if isinstance(v, ast.Name)}
            for name in self.bindings.targets(target):
                found.setdefault(name, set()).update(names)
        return found

    def own_copies(self, func: Func, sources: dict[str, set[str]]) -> None:
        for name, names in sources.items():
            var = func.vars.get(name)
            if var is None or var.kind is not Kind.BORROW or not immutable(var.type) or name in func.lent:
                continue
            roots = {root for root in names if root in func.vars}
            if roots & func.changed or any(func.vars[root].kind is Kind.GLOBAL for root in roots):
                var.kind = Kind.LOCAL

    def named_variable(self, value: ast.expr) -> Var | None:
        return self.variable(value)[1] if isinstance(value, ast.Name) else None

    def is_reference(self, value: ast.expr) -> bool:
        var = self.named_variable(value)
        if var is None or is_copy(var.type):
            return False
        return var.kind in (Kind.LOOP, Kind.BORROW, Kind.INOUT, Kind.READ, Kind.CAPTURE, Kind.GLOBAL)

    def changes_module_value(self, e: ast.expr, root: ast.Name, var: Var | None) -> bool:
        if var is not None and var.kind is Kind.GLOBAL:
            return True
        built = self.current().name == INIT and root.id in self.module.values and self.bindings.key(root) == root.id
        return built and not self.rebinds(e)

    def rebinds(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT

    def lends(self, value: ast.expr) -> bool:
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
        if isinstance(value, ast.IfExp):
            return annot is None and (var is None or var.kind is Kind.BORROW) and self.picks_stored(value)
        if var is not None:
            return var.kind is Kind.BORROW and (annot is None or not self.lends(value))
        return annot is None and (self.lends(value) or self.is_reference(value) or self.is_stored(value))

    def is_stored(self, value: ast.expr) -> bool:
        return self.is_member(value) and not is_copy(self.place_type(value))

    def is_member(self, value: ast.expr) -> bool:
        return isinstance(value, ast.Attribute | ast.Subscript) and self.is_variable_place(value)

    def picks_stored(self, value: ast.IfExp) -> bool:
        if not all(isinstance(leaf, ast.Name | ast.Attribute | ast.Subscript | ast.Call) for leaf in leaves(value)):
            return False
        found = self.stored_leaves(value)
        return len({leaf[:2] for leaf in found}) == 1 and not all(plain for *_, plain in found)

    def stored_leaves(self, value: ast.expr) -> set[tuple[Type | None, bool, bool]]:
        if isinstance(value, ast.IfExp):
            return {found for part in self.each_branch(value, self.stored_leaves) for found in part}
        lent = self.lends(value)
        if self.unknown(value) or not (lent or self.is_variable_place(value)):
            return {(None, False, True)}
        t = self.expr(value, None, Mode.READ) if lent else self.place_type(value)
        owned = isinstance(value, ast.Name) and not self.is_reference(value)
        return {(t, lent and self.lends_optional(value), owned or immutable(t))}

    def lends_optional(self, value: ast.expr) -> bool:
        callee = self.called_function(value)
        return callee is None or callee.lends is RefMode.NEVER or lent_empty(callee.ret)

    def borrow(self, target: ast.Name, value: ast.expr, var: Var | None) -> None:
        for leaf in leaves(value):
            self.borrow_one(target, leaf, var, leaf is not value)
        t = self.expr(value, var.type if var else None, Mode.READ)
        self.kill_paths(set(), {self.path_key(leaf) for leaf in leaves(value)})
        if var is None:
            self.declare(self.current(), target, Kind.BORROW, t)
        elif t != var.type:
            raise mismatch(value, t, target.id, var.type)
        self.types[target] = t

    def borrow_one(self, target: ast.Name, value: ast.expr, var: Var | None, picked: bool) -> None:
        key, lent = self.bindings.key(target), self.lends(value)
        lent_names = self.current().lent
        if var is not None and (key in lent_names) != (lent and self.lends_optional(value)):
            what = "a value stored in a dict" if key in lent_names else "a field or a list element"
            raise error_at(
                target,
                Code.BORROWED_MUTATION,
                f"`{target.id}` borrows {what}",
                help_only("give the new value another name"),
            )
        if lent:
            lent_names |= {key} if self.lends_optional(value) else set()
        elif isinstance(value, ast.Name) and (picked or self.is_reference(value)):
            self.aliases.append((self.bindings.key(target), self.bindings.key(value)))
        elif not self.is_member(value):
            raise error_at(
                target,
                Code.BORROWED_MUTATION,
                f"`{target.id}` borrows a field or a list element",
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
        self.current().changed.add(name)
        var = self.current().vars.get(name)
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
            raise error_at(
                e, Code.BORROWED_MUTATION, f"cannot change `{var.name}`; it borrows a field or a list element"
            )
        if not immutable(var.type):
            self.current().mutable_borrows.add(name)

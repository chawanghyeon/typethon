import ast
from collections import Counter
from collections.abc import Callable, Iterable

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.program import (
    Bindings,
    FnDef,
    Intrinsic,
    Once,
    RefMode,
    defaulted_get,
)
from typethon.middle.types import (
    EXCEPTION,
    INT,
    UUID,
    ZONEINFO,
    ClassT,
    DictT,
    DynT,
    EnumT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    components,
    holds_views,
    immutable,
    is_copy,
    lent_empty,
    wrapping,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    BinaryOp,
    Copy,
    Deref,
    Downcast,
    Field,
    Index,
    Keep,
    Local,
    LocalDecl,
    Lookup,
    Operand,
    Place,
    Ref,
    RefKind,
    Use,
    indexed,
)
from typethon.mir.build_loops import moved
from typethon.mir.build_raises import RaiseBuilder
from typethon.syntax.astutil import (
    E,
    access_path,
    call_args,
    impure,
    is_none,
    is_place,
    leaves,
    method_call,
    source_text,
)
from typethon.syntax.walk import walk

MEMBER = (ast.Name, ast.Attribute, ast.Subscript, ast.NamedExpr)
KEYED = ("__getitem__", "__delitem__")
Reader = Callable[[ast.expr], Operand]


def may_overlap(a: ast.expr, b: ast.expr, bindings: Bindings) -> bool:
    for x, y in zip(access_path(a), access_path(b), strict=False):
        if isinstance(x, ast.Name) and isinstance(y, ast.Name) and bindings.key(x) == bindings.key(y):
            continue
        if isinstance(x, ast.Attribute) and isinstance(y, ast.Attribute):
            if x.attr != y.attr:
                return False
            continue
        if not isinstance(x, ast.Subscript) or not isinstance(y, ast.Subscript):
            return False
    return True


def owner_of(target: ast.expr) -> ast.expr | None:
    path = access_path(target)
    return path[-2] if len(path) > 1 else None


class PlaceBuilder(RaiseBuilder):
    def wrapped_part(self, at: ast.expr, part: Operand, t: Type, wrap: OptT | UnionT) -> Operand:
        for outer in reversed([wrap, *wrapping(wrap, t)]):
            inner = self.temp(outer, at)
            self.push(Assign(Place(inner), Aggregate(outer, (part,)), span_of(at)))
            part = moved(Place(inner), outer)
        return part

    def borrow(self, value: ast.expr, held: Place, where: Span) -> None:
        decl = self.locals[held.local]
        kind = decl.ref or RefKind.SHARED
        if isinstance(value, ast.IfExp):
            self.branches(value, lambda branch: self.borrow(branch, held, where))
        elif is_none(value):
            self.push(Assign(held, Aggregate(decl.ty, ()), where))
        elif self.prog.uses.get(value) is Mode.OWN:
            self.push(Assign(held, Ref(Place(self.hold_new(value, where)), kind), where))
        elif decl.nullable and isinstance(self.prog.types[value], OptT) and value not in self.prog.lookups:
            place = self.place(value)
            has, inner = Copy(place.project(Field("has"))), Ref(place.project(Field("val")), kind)
            none = Assign(held, Aggregate(decl.ty, ()), where)
            self.diamond(has, lambda: self.push(Assign(held, inner, where)), lambda: self.push(none), where)
        else:
            self.borrow_stored(value, held, kind, where)

    def borrow_stored(self, value: ast.expr, held: Place, kind: RefKind, where: Span) -> None:
        if value not in self.prog.lookups:
            self.push(Assign(held, Ref(self.place(value), kind), where))
        elif isinstance(value, ast.Await):
            self.awaiting(value, held)
        elif defaulted_get(value, self.prog.calls):
            self.lookup_default(value, held, kind, where)
        elif isinstance(self.prog.calls[self.lender(value)], FnDef):
            self.call_expr(self.lender(value), held)
        else:
            self.look_up(value, kind, held, where)

    def hold_new(self, value: ast.expr, where: Span) -> Local:
        hidden = self.temp(self.ty(value), value)
        self.drop_owned(hidden, where)
        depth = len(self.scope)
        self.into(value, Place(hidden))
        self.release_since(depth, hidden, where)
        return hidden

    def lookup_default(self, e: ast.Call, held: Place, kind: RefKind, where: Span) -> None:
        default, t = e.args[1], self.prog.types[e]
        found = len(self.locals)
        self.locals.append(LocalDecl(OptT(t), Kind.TEMP, source_text(e), None, kind, None, True))
        early = self.look_up(e, kind, Place(found), where, self.prog.uses[default] is Mode.OWN and impure(default))
        stored = Place(found, (Deref(),))

        def stored_arm() -> None:
            self.push(Assign(held, Ref(stored.project(Field("val")), kind), where))

        def default_arm() -> None:
            if early is None:
                self.borrow(default, held, where)
            else:
                self.push(Assign(held, Ref(Place(early), kind), where))

        self.diamond(Copy(stored.project(Field("has"))), stored_arm, default_arm, where)

    def lender(self, e: ast.expr) -> ast.Call:
        e = e.value if isinstance(e, ast.Await) else e
        call = self.prog.rewrites[e].call if e in self.prog.rewrites else e
        assert isinstance(call, ast.Call)
        return call

    def lent_kind(self, lender: str) -> RefKind:
        return RefKind.MUT if self.prog.funcs[lender].lends is RefMode.CHANGE else RefKind.SHARED

    def is_place(self, e: ast.expr) -> bool:
        prog = self.prog
        made = e in prog.fresh_subscripts or e in prog.rewrites or e in prog.value_reads or self.type_named(e)
        made = made or e in prog.bound_values
        read = (
            self.prog.value_reads.get(e.value) or self.prog.types.get(e.value) if isinstance(e, ast.Attribute) else None
        )
        made = made or read in (UUID, EXCEPTION) or (read == ZONEINFO and getattr(e, "attr", "") == "key")
        return isinstance(e, MEMBER) and not made and not self.enum_read(e)

    def enum_read(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Attribute) and (e in self.prog.members or isinstance(self.ty(e.value), EnumT))

    def ty(self, e: ast.expr) -> Type:
        return self.prog.wraps.get(e) or self.prog.boxes.get(e) or self.read_type(e)

    def place(self, e: ast.expr) -> Place:
        if isinstance(e, ast.NamedExpr):
            self.assign_value(e.target, e.value)
            return self.place(e.target)
        if isinstance(e, ast.Name) or e in self.prog.lookups:
            return self.narrowed_place(e, self.var_place(e)) if isinstance(e, ast.Name) else self.address(e)
        assert isinstance(e, ast.Attribute | ast.Subscript)
        self.hold_twins(e)
        base = self.address(e.value)
        if isinstance(e, ast.Attribute):
            index = self.prog.tuple_indexes.get(e)
            return self.narrowed_place(e, base.project(Field(e.attr if index is None else str(index))))
        d = self.prog.types[e.value]
        if isinstance(d, TupleT):
            return base.project(Field(str(self.prog.tuple_indexes[e])))
        index = self.temp(INT, e.slice)
        self.locals[index].element = source_text(e)
        if isinstance(d, DictT | SetT):
            return self.slot_place(e, base, d, index)
        if isinstance(e.value, ast.Subscript) and isinstance(self.prog.types[e.value.value], ListT):
            for items, at in indexed(base)[-1:]:
                self.check_bounds(items, at)
        items = self.guarded(e, base)
        self.into(e.slice, Place(index))
        length = self.length_of_place(items, span_of(e))
        self.push(Assign(Place(index), BinaryOp("IndexFrom", Copy(Place(index)), length, e.lineno), span_of(e)))
        return base.project(Index(index, e.lineno))

    def narrowed_place(self, e: ast.Name | ast.Attribute, place: Place) -> Place:
        declared = self.prog.unwrapped.get(e)
        if declared is None:
            return place
        if isinstance(declared, OptT):
            place, declared = place.project(Field("val")), declared.inner
        t = self.prog.types[e]
        if isinstance(declared, UnionT) and t in declared.members:
            place, declared = place.project(Field(f"m{declared.members.index(t)}")), t
        return place if t == declared or not isinstance(t, ClassT | DynT) else place.project(Downcast(t))

    def guarded(self, e: ast.Subscript, base: Place) -> Place:
        guard = self.found_by(e.value, base, e.slice, span_of(e))
        return base if guard is None else guard.place

    def found_by(self, source: ast.expr, base: Place, key: ast.expr, where: Span) -> Keep | None:
        named = isinstance(source, ast.Name) and self.reaches_name(source, key)
        if not impure(key) or not (named or isinstance(source, ast.Attribute | ast.Subscript)):
            return None
        return self.waiting(source, base, where)

    def keyed(self, e: ast.Subscript, table: Place, kind: RefKind, where: Span) -> tuple[int, list[Operand]]:
        call, t = self.next_call(), self.prog.types[e.value]
        parts = e.slice.elts if e in self.prog.entered and isinstance(e.slice, ast.Tuple) else [e.slice]
        guard = self.found_by(e.value, table, e.slice, where)
        if guard is None:
            return call, [self.ref_to(table, t, kind, call, where), *(self.operand(part, call) for part in parts)]
        keys = [self.operand(part, call) for part in parts]
        self.push(guard)
        return call, [self.ref_to(table, t, kind, call, where), *keys]

    def argument_order(self, e: ast.Call, order: list[ast.expr]) -> tuple[list[ast.expr], list[ast.expr]]:
        stored = e in self.prog.reflected
        keys = order[1:-1] if stored else order[1:]
        late = any(impure(key) and key not in self.given for key in keys)
        by_key = isinstance(e.func, ast.Attribute) and e.func.attr in KEYED and e in self.prog.receivers
        if not stored and not (by_key and late):
            return order, []
        stepped = any(isinstance(part, ast.Subscript) for part in access_path(order[0]))
        if not self.is_place(order[0]) or impure(order[0]) or (late and stepped):
            return ([order[-1], *order[:-1]] if stored else order), []
        return order[::-1], keys

    def after_keys(self, order: list[ast.expr], keys: list[ast.expr], read: Reader) -> list[Operand]:
        ops: list[Operand] = []
        for part in order:
            guard = self.guard(order[-1], part) if part in keys else None
            ops.append(read(part))
            if guard is not None:
                self.push(guard)
        return ops

    def in_order(self, parts: list[ast.expr], read: Reader, call: int | None = None) -> list[Operand]:
        made: dict[int, Operand] = {}
        guards: list[Keep] = []
        crossing = self.crossing(parts)
        for i, part in enumerate(parts):
            later = parts[i + 1 :] if part in crossing else []
            if later and self.taken_last(part, later):
                guards.append(self.waiting_on(part))
            elif part in crossing and self.changed_beside(part, parts, later):
                made[i] = self.copied(part, call)
            else:
                made[i] = read(part)
        for guard in guards:
            self.push(guard)
        return [made[i] if i in made else read(part) for i, part in enumerate(parts)]

    def crossing(self, parts: list[ast.expr]) -> set[ast.expr]:
        stored = [leaf for part in parts for leaf in leaves(part) if self.lendable(leaf)]
        if len(parts) < 2 or all(is_copy(self.ty(leaf)) for leaf in stored):
            return set()
        key = self.prog.bindings.key
        named = {part: {key(n) for n in walk(part) if isinstance(n, ast.Name)} for part in parts}
        given = Counter(name for names in named.values() for name in names)
        crossed = {name for name, count in given.items() if count > 1 or self.is_global(self.vars.get(name))}
        return {part for part, names in named.items() if names & crossed}

    def lendable(self, e: ast.expr) -> bool:
        return self.is_place(e) or e in self.prog.lookups

    def enclosed(self, e: ast.expr) -> bool:
        return e in self.prog.wraps or e in self.prog.boxes

    def is_global(self, local: Local | None) -> bool:
        return local is not None and self.locals[local].kind is Kind.GLOBAL

    def taken_last(self, part: ast.expr, later: list[ast.expr]) -> bool:
        path = access_path(part)
        local = self.local_named(path[0])
        found = all(isinstance(step, ast.Name | ast.Attribute) and self.stands(step) for step in path)
        if local is None or not found or self.holding_of(part) is not None or immutable(self.ty(part)):
            return False
        if self.prog.uses.get(part) is Mode.OWN:
            return self.moved_last(part, local, later)
        if self.enclosed(part):
            return False
        running = any(map(impure, later))
        return running and (self.is_global(local) or self.overlaps_any(part, self.changed_in(later)))

    def stands(self, e: ast.expr) -> bool:
        return self.is_place(e) and e not in self.prog.lookups and e not in self.given

    def moved_last(self, name: ast.expr, local: Local, later: list[ast.expr]) -> bool:
        decl = self.locals[local]
        parts = [n for part in later for n in walk(part) if is_place(n)]
        again = self.overlapping(name, parts)
        if not again or not isinstance(name, ast.Name) or decl.kind not in (Kind.LOCAL, Kind.OWN):
            return False
        if decl.ref is not None or any(not isinstance(n.ctx, ast.Load) or self.takes(n) for n in again):
            return False
        lent = [leaf for part in later for leaf in leaves(part) if not immutable(self.ty(leaf))]
        return not self.overlaps_any(name, [source for leaf in lent for source in self.lent_sources(leaf)])

    def takes(self, e: ast.expr) -> bool:
        return self.prog.uses.get(e) is Mode.OWN and not immutable(self.ty(e))

    def overlaps_any(self, e: ast.expr, others: Iterable[ast.expr]) -> bool:
        return bool(self.overlapping(e, others))

    def overlapping(self, e: ast.expr, others: Iterable[E]) -> list[E]:
        return [other for other in others if may_overlap(other, e, self.prog.bindings)]

    def changed_in(self, parts: list[ast.expr]) -> list[ast.expr]:
        inside = [n for part in parts if impure(part) for n in walk(part) if isinstance(n, ast.expr)]
        return [n for n in inside if self.prog.uses.get(n) is Mode.INOUT]

    def changed_beside(self, part: ast.expr, parts: list[ast.expr], later: list[ast.expr]) -> bool:
        prog, t = self.prog, self.ty(part)
        remade = self.enclosed(part) or part in prog.value_reads or part in self.given
        if prog.uses.get(part) is not Mode.READ or remade or is_copy(t) or not immutable(t):
            return False
        if part in prog.lookups and lent_empty(t):
            return False
        beside = [p for p in parts if p is not part and (prog.uses.get(p) is Mode.INOUT or self.takes(p))]
        changed = [*beside, *self.changed_in(later)]
        return any(self.overlaps_any(source, changed) for leaf in leaves(part) for source in self.lent_sources(leaf))

    def lent_sources(self, e: ast.expr) -> list[ast.expr]:
        if e not in self.prog.lookups:
            return [e] if self.is_place(e) else []
        call = self.lender(e)
        given = [*([call.func.value] if isinstance(call.func, ast.Attribute) else []), *call_args(call)]
        return [source for part in given for leaf in leaves(part) for source in self.lent_sources(leaf)]

    def copied(self, e: ast.expr, call: int | None) -> Operand:
        t, view, where = self.ty(e), self.prog.views.get(e), span_of(e)
        made, ref = self.temp(t, e), self.temp(view or t, e, RefKind.SHARED)
        self.push(Assign(Place(made), Use(Copy(self.address(e))), where))
        self.scope.append(made)
        self.push(Assign(Place(ref), Ref(Place(made), RefKind.SHARED, call, view), where))
        return Copy(Place(ref))

    def slot_place(self, e: ast.Subscript, base: Place, d: DictT | SetT, index: Local) -> Place:
        entered = e in self.prog.entered
        call, args = self.keyed(e, base, RefKind.MUT if entered else RefKind.SHARED, span_of(e))
        valued = isinstance(d, DictT) and e.slice not in self.prog.keyed
        indexed_by = Intrinsic.DICT_INDEX if valued else Intrinsic.NTH
        self.emit_call(Intrinsic.SETDEFAULT if entered else indexed_by, args, Place(index), call, span_of(e))
        return base.project(Field("vals" if valued else "keys")).project(Index(index, e.lineno, checked=False))

    def held_ref(self, e: ast.expr) -> Local:
        held = self.temp(self.ty(e), e, RefKind.SHARED)
        self.borrow_into(e, held, None)
        return held

    def address(self, e: ast.expr) -> Place:
        if e in self.given:
            wrapped = self.enclosed(e) and not self.is_place(e)
            return self.temp_place(e) if wrapped else self.given[e]
        if e in self.prog.lookups:
            t, held, target = self.ty(e), len(self.locals), self.prog.calls[self.lender(e)]
            kind = self.lent_kind(target.name) if isinstance(target, FnDef) else RefKind.SHARED
            self.locals.append(LocalDecl(t, Kind.TEMP, source_text(e), None, kind, None, lent_empty(t)))
            self.borrow_stored(e, Place(held), kind, span_of(e))
            return Place(held, (Deref(),))
        if isinstance(e, ast.IfExp) and not is_copy(self.ty(e)):
            return Place(self.held_ref(e), (Deref(),))
        return self.place(e) if self.is_place(e) else self.temp_place(e)

    def look_up(self, e: ast.expr, kind: RefKind, held: Place, where: Span, early: bool = False) -> Local | None:
        call = method_call(e)
        assert call is not None
        source, args = call[1].value, call[0].args
        base = self.address(source)
        guard = self.waiting(source, base, where) if early or impure(args[0]) else None
        key = self.operand(args[0])
        made = self.hold_new(args[1], where) if early else None
        if guard is not None:
            self.push(guard)
        self.push(Assign(held, Lookup(base, key, kind), where))
        return made

    def waiting_on(self, e: ast.expr) -> Keep:
        return self.waiting(e, self.place(e), span_of(e))

    def waiting(self, source: ast.expr, base: Place, where: Span) -> Keep:
        stored = any(isinstance(step, Index) for step in base.projection)
        guard = self.temp(self.prog.types[source], source, RefKind.SHARED, Kind.INDEXED if stored else Kind.NAMED)
        self.push(Assign(Place(guard), Ref(base, RefKind.SHARED), where))
        return Keep(guard, Place(guard, (Deref(),)), where)

    def steadied(self, place: Place, e: ast.expr, kind: RefKind = RefKind.MUT) -> Place:
        if not any(isinstance(step, Index) for step in place.projection):
            return place
        held = Place(self.temp(self.prog.types[e], e, kind, Kind.UPDATE if kind is RefKind.MUT else Kind.TEMP))
        self.push(Assign(held, Ref(place, kind, self.next_call()), span_of(e)))
        return held.project(Deref())

    def hold_twins(self, e: ast.expr) -> None:
        once = self.prog.once.get(e)
        if once is not None:
            self.hold_objects(once)

    def hold_objects(self, once: Once) -> None:
        kind = RefKind.MUT if once.changed else RefKind.SHARED
        for same in once.objects:
            self.forget(same)
            held = self.steadied(self.address(same[0]), same[0], kind)
            if self.locals[held.local].ref is RefKind.MUT and same[0] in self.prog.lookups:
                self.locals[held.local].kind = Kind.UPDATE
            self.given.update(dict.fromkeys(same, held))

    def forget(self, same: Iterable[ast.expr]) -> None:
        for e in same:
            self.given.pop(e, None)

    def settle(self, target: ast.expr, value: ast.expr, once: Once) -> None:
        self.forget([value, *(e for same in (*once.objects, *once.keys) for e in same)])
        guard = self.guard(owner_of(target), value)
        self.hold_objects(once)
        for same in once.keys:
            waits = self.guard(owner_of(target), same[0])
            self.given.update(dict.fromkeys(same, self.settled(same[0], value)))
            if waits is not None:
                self.push(waits)
        if guard is not None:
            self.given[value] = self.worked_out(value)
            self.push(guard)

    def settled(self, key: ast.expr, value: ast.expr) -> Place:
        t = self.read_type(key)
        if is_copy(t) or not self.lendable(key):
            return self.worked_out(key)
        if isinstance(key, ast.Name) and self.rebinds(self.variable(key), value):
            copied = self.detached(key, span_of(key))
            assert isinstance(copied, Copy)
            return copied.place.project(Deref())
        held = Place(self.temp(t, key, RefKind.SHARED))
        self.push(Assign(held, Ref(self.address(key), RefKind.SHARED), span_of(key)))
        return held.project(Deref())

    def worked_out(self, e: ast.expr) -> Place:
        tmp, depth = self.temp(self.read_type(e), e), len(self.scope)
        if e in self.prog.value_reads:
            self.into_value(e, Place(tmp))
        else:
            self.converted(e, Place(tmp), [])
        return self.made_since(depth, tmp, span_of(e))

    def outlives_owner(self, place: Place, t: Type) -> bool:
        owned = place.projection and place.local in self.scope and not is_copy(t)
        if not owned or not self.ends_with_code(self.locals[place.local].ty):
            return False
        return immutable(t) or (isinstance(t, ListT | SetT | DictT) and all(map(immutable, components(t))))

    def copy_out(self, place: Place, t: Type, dest: Place, where: Span) -> None:
        self.emit_call(Intrinsic.COPY, [self.ref_to(place, t, RefKind.SHARED, None, where)], dest, None, where)

    def standing(self, e: ast.expr) -> Place:
        depth = len(self.scope)
        place, t = self.address(e), self.prog.types[e]
        if not self.outlives_owner(place, t):
            return place
        made = self.temp(t, e)
        self.copy_out(place, t, Place(made), span_of(e))
        return self.made_since(depth, made, span_of(e))

    def made_since(self, depth: int, made: Local, where: Span) -> Place:
        self.release_since(depth, made, where)
        if self.locals[made].owns_heap:
            self.scope.append(made)
        return Place(made)

    def detached(self, e: ast.expr, where: Span) -> Operand:
        t = self.ty(e)
        tmp = self.temp(t, e)
        self.emit_call(Intrinsic.COPY, [self.operand(e)], Place(tmp), None, where)
        self.scope.append(tmp)
        return self.ref_to(Place(tmp), t, RefKind.SHARED, None, where)

    def guard(self, e: ast.expr | None, value: ast.expr) -> Keep | None:
        named = self.named_part(e, value) if e is not None and impure(value) else None
        return None if named is None else self.waiting_on(named)

    def named_part(self, e: ast.expr, value: ast.expr) -> ast.expr | None:
        found: ast.expr | None = None
        for part in access_path(e):
            if not isinstance(part, ast.Name | ast.Attribute) or not self.is_place(part) or part in self.prog.lookups:
                break
            found = part
        return None if isinstance(found, ast.Name) and not self.reaches_name(found, value) else found

    def reaches_name(self, name: ast.Name, value: ast.expr) -> bool:
        local = self.variable(name)
        return self.locals[local].kind is Kind.GLOBAL or self.rebinds(local, value)

    def rebinds(self, local: Local, value: ast.expr) -> bool:
        changed = [
            n.target if isinstance(n, ast.NamedExpr) else n
            for n in walk(value)
            if isinstance(n, ast.NamedExpr) or (isinstance(n, ast.Name) and self.prog.uses.get(n) is Mode.INOUT)
        ]
        return any(self.local_named(n) == local for n in changed)

    def temp_place(self, e: ast.expr) -> Place:
        tmp, depth = self.temp(self.ty(e), e), len(self.scope)
        self.into(e, Place(tmp))
        return self.made_since(depth, tmp, span_of(e))

    def borrow_into(self, e: ast.expr, ref: Local, call: int | None) -> None:
        if isinstance(e, ast.IfExp):
            self.branches(e, lambda branch: self.borrow_into(branch, ref, call))
            return
        source = self.standing(e)
        self.push(Assign(Place(ref), Ref(source, RefKind.SHARED, call, self.prog.views.get(e)), span_of(e)))

    def branches(self, e: ast.IfExp, build_branch: Callable[[ast.expr], None]) -> None:
        cond = self.test(e.test)
        self.diamond(cond, lambda: build_branch(e.body), lambda: build_branch(e.orelse), span_of(e))

    def returned_view(self, e: ast.expr) -> None:
        if isinstance(e, ast.IfExp):
            self.branches(e, self.returned_view)
        elif isinstance(e, ast.Tuple):
            ops = [
                self.view_operand(part) if holds_views(self.prog.types[part]) else self.value(part) for part in e.elts
            ]
            self.aggregate(e, ops, Place(0))
        else:
            self.into(e, Place(0))

    def view_operand(self, e: ast.expr) -> Operand:
        t = self.prog.types[e]
        held = Place(self.temp(t, e))
        decl = self.locals[held.local]
        decl.borrowing, decl.kind = True, Kind.VIEW if isinstance(t, ListT | DictT) else decl.kind
        self.into(e, held)
        return moved(held, decl.ty)

    def read_type(self, e: ast.expr) -> Type:
        return self.prog.value_reads.get(e) or self.prog.types[e]

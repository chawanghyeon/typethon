import ast
from collections.abc import Callable

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.program import (
    FnDef,
    Intrinsic,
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
    holds_views,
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
    indexed,
)
from typethon.mir.build_loops import moved
from typethon.mir.build_raises import RaiseBuilder
from typethon.syntax.astutil import (
    impure,
    is_none,
    method_call,
    source_text,
)

MEMBER = (ast.Name, ast.Attribute, ast.Subscript, ast.NamedExpr)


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
        self.into(value, Place(hidden))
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
        named = isinstance(e.value, ast.Name) and self.locals[base.local].kind is Kind.GLOBAL
        if not impure(e.slice) or not (named or isinstance(e.value, ast.Attribute | ast.Subscript)):
            return base
        guard = self.waiting(e.value, base, Kind.NAMED if named else Kind.INDEXED, span_of(e))
        return Place(guard, (Deref(),))

    def slot_place(self, e: ast.Subscript, base: Place, d: DictT | SetT, index: Local) -> Place:
        entered = e in self.prog.entered
        call, args = self.keyed(e, base, RefKind.MUT if entered else RefKind.SHARED)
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
            return self.given[e]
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
        stored = any(isinstance(step, Index) for step in base.projection)
        waits = Kind.INDEXED if stored else Kind.NAMED
        guard = self.waiting(source, base, waits, where) if early or impure(args[0]) else None
        key = self.operand(args[0])
        made = self.hold_new(args[1], where) if early else None
        if guard is not None:
            self.push(Keep(guard, Place(guard, (Deref(),)), where))
        self.push(Assign(held, Lookup(base, key, kind), where))
        return made

    def waiting(self, source: ast.expr, base: Place, kind: Kind, where: Span) -> Local:
        guard = self.temp(self.prog.types[source], source, RefKind.SHARED, kind)
        self.push(Assign(Place(guard), Ref(base, RefKind.SHARED), where))
        return guard

    def temp_place(self, e: ast.expr) -> Place:
        tmp = self.temp(self.ty(e), e)
        self.into(e, Place(tmp))
        if self.locals[tmp].owns_heap:
            self.scope.append(tmp)
        return Place(tmp)

    def borrow_into(self, e: ast.expr, ref: Local, call: int | None) -> None:
        if isinstance(e, ast.IfExp):
            self.branches(e, lambda branch: self.borrow_into(branch, ref, call))
            return
        source = self.address(e)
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

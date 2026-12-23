import ast
from collections.abc import Callable, Sequence
from functools import partial

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.conversions import conversion
from typethon.middle.datetimes import binary, c_name, ordering, unary
from typethon.middle.program import (
    FOLDED,
    IN_PLACE,
    SET_OPERATORS,
    UNFINISHED,
    CallTarget,
    DerivedFn,
    Destructure,
    Extern,
    FunctionValue,
    Inline,
    InstanceOf,
    Intrinsic,
    NestedDef,
    NewException,
    Program,
    Rewrite,
)
from typethon.middle.special import SHOWING, recurses, runs_user_code
from typethon.middle.types import (
    BOOL,
    BYTES,
    CHANGED_KIND,
    EXCEPTION,
    FLOAT,
    INT,
    INT_MAX,
    JSONV,
    NONE,
    STR,
    TEXTS,
    ZONEINFO,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FrozenSetT,
    Kind,
    ListT,
    Mode,
    NamedT,
    NeverT,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    class_name,
    diverges,
    is_copy,
    opaque_rules,
    temporal,
    wrapping,
)
from typethon.middle.web_model import parametrized
from typethon.mir.body import (
    Aggregate,
    Assign,
    BasicBlock,
    BinaryOp,
    BlockId,
    Body,
    ClassTest,
    Constant,
    Copy,
    Downcast,
    Drop,
    Field,
    Fits,
    Goto,
    Index,
    Keep,
    Make,
    MissingReturn,
    Move,
    Operand,
    Place,
    Raise,
    Ref,
    RefKind,
    Resume,
    Return,
    SwitchInt,
    UnaryOp,
    Use,
    Yield,
)
from typethon.mir.build_loops import moved
from typethon.mir.build_places import PlaceBuilder, owner_of
from typethon.mir.build_raises import EXCEPTION_ATTRIBUTES
from typethon.syntax.astutil import (
    access_path,
    call_args,
    compares_identity,
    named,
    same_expression,
    source_text,
    takes_slice,
)

IDENTITY = {"Is": "Eq", "IsNot": "NotEq"}


def holds_member(op: str, tested: Place, member: int, line: int) -> BinaryOp:
    return BinaryOp(op, Copy(tested.project(Field("tag"))), Constant(member, INT), line)


def tuple_targets(s: ast.Assign | ast.AnnAssign) -> tuple[list[ast.expr], ast.expr]:
    assert isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Tuple)
    return s.targets[0].elts, s.value


def concatenation(t: Type) -> Intrinsic:
    return Intrinsic.TUPLE_CONCAT if isinstance(t, TupleT) else Intrinsic.CONCAT


def changed_in_place(op: ast.operator, t: Type) -> bool:
    if isinstance(t, FrozenSetT):
        return False
    return isinstance(t, SetT | DictT) or (isinstance(op, ast.Add) and (isinstance(t, ListT) or t in TEXTS))


def rebinding(s: ast.AugAssign, t: Type, given: Type) -> Intrinsic | Inline:
    if isinstance(t, SetT):
        return SET_OPERATORS[type(s.op)][0]
    step = t.rules.binary(s.op, t, given) if isinstance(t, OpaqueT) else None
    if step is not None:
        return Inline(step[1])
    return Intrinsic.REPEAT if isinstance(s.op, ast.Mult) else concatenation(t)


def op_name(op: ast.AST) -> str:
    return type(op).__name__


def operator_target(op: ast.operator, left: Type, right: Type) -> Intrinsic | Extern | Inline | None:
    if isinstance(left, SetT):
        return SET_OPERATORS[type(op)][0]
    rules = opaque_rules(left, right)
    step = None if rules is None else rules.binary(op, left, right)
    if step is not None:
        return Inline(step[1])
    if temporal(left) or temporal(right):
        found = binary(op, left, right)
        return None if found is None else Extern(c_name(found[0]))
    joins = isinstance(op, ast.Add) and (left in TEXTS or isinstance(left, ListT | TupleT))
    return concatenation(left) if joins else None


def library_unary(op: ast.unaryop, t: Type) -> Extern | Inline | None:
    step = t.rules.unary(op) if isinstance(t, OpaqueT) else None
    if step is not None:
        return Inline(step[1])
    found = unary(op, t) if temporal(t) else None
    return None if found is None else Extern(c_name(found[0]))


class Builder(PlaceBuilder):
    def run(self) -> Body:
        node = self.func.node
        self.assert_holds(
            Fits("Stack", ()), "stack", "maximum recursion depth exceeded", span_of(node), "RecursionError"
        )
        self.block(node.body)
        if self.func.returned == NONE and not diverges(self.func.ret):
            self.returns.append(self.current)
        else:
            self.terminate(MissingReturn(span_of(node)))
        self.current = self.jump_to_new(self.returns)
        owned = [local for local, decl in enumerate(self.locals) if decl.owns_heap]
        drops = [Drop(Place(local), span_of(node)) for local in self.released(owned)]
        kept = [d for d in drops if self.locals[d.place.local].kind not in (Kind.GLOBAL, Kind.RETURN)]
        self.blocks[self.current].statements += kept
        self.terminate(Return())
        self.check_all_bounds()
        if self.unwind is not None:
            self.blocks[self.unwind] = BasicBlock(list(drops), Resume())
        return Body(self.func.name, self.locals, len(self.func.params), self.blocks, span_of(node))

    def stmt_Assign(self, s: ast.Assign | ast.AnnAssign) -> None:
        target = s.targets[0] if isinstance(s, ast.Assign) else s.target
        assert s.value is not None
        kind = self.prog.destructures.get(s)
        if kind is Destructure.SWAP:
            self.swap(s)
            return
        if kind is Destructure.UNPACK:
            self.unpack(s)
            return
        if kind is Destructure.SPLIT:
            self.split(s)
            return
        once = self.prog.once.get(s)
        if once is not None:
            self.settle(target, s.value, once)
        if target in self.prog.rewrites:
            self.call_expr(self.prog.rewrites[target].call, None)
        else:
            self.assign_value(target, s.value)
        self.keep_scope(target)
        self.end_statement(s)

    def assign_value(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Name) and self.locals[self.variable(target)].kind is Kind.BORROW:
            self.borrow(value, Place(self.variable(target)), span_of(target))
            return
        if takes_slice(target):
            self.store_slice(value, target)
            return
        self.store(target, self.value(value), self.read_type(value))

    stmt_AnnAssign = stmt_Assign

    def store_slice(self, value: ast.expr, target: ast.Subscript) -> None:
        assert isinstance(target.slice, ast.Slice)
        call = self.next_call()
        apart = self.detached_from(target.value, [value])
        source = apart.get(value) or self.operand(value, call)
        items = self.operand(target.value, call)
        change = Intrinsic.SPLICE_MOVE if self.prog.uses[value] is Mode.OWN else Intrinsic.SPLICE
        self.emit_call(change, [items, *self.slice_operands(target.slice), source], None, call, span_of(target))

    def store(self, target: ast.expr, op: Operand, t: Type) -> None:
        if not (isinstance(target, ast.Subscript) and isinstance(self.prog.types[target.value], DictT)):
            dest = self.place(target)
            end = dest.projection[-1:]
            if end and isinstance(end[0], Index):
                dest = Place(dest.local, (*dest.projection[:-1], Index(end[0].local, end[0].line, store=True)))
            self.overwrite(dest, op, t, span_of(target))
            return
        call, args = self.keyed(target, self.address(target.value), RefKind.MUT, span_of(target))
        self.emit_call(Intrinsic.DICT_SET, [*args, op], None, call, span_of(target))

    def stmt_Delete(self, s: ast.Delete) -> None:
        for target in s.targets:
            if isinstance(target, ast.Name):
                self.delete(self.variable(target), span_of(s), True)
                self.scope += self.sources.pop(target.id, [])
                continue
            assert isinstance(target, ast.Subscript)
            if target in self.prog.rewrites:
                self.call_expr(self.prog.rewrites[target].call, None)
            else:
                self.delete_item(target, span_of(s))
        self.end_statement(s)

    def delete_item(self, target: ast.Subscript, where: Span) -> None:
        if isinstance(target.slice, ast.Slice):
            call = self.next_call()
            items = self.operand(target.value, call)
            self.emit_call(Intrinsic.LIST_DEL_SLICE, [items, *self.slice_operands(target.slice)], None, call, where)
            return
        call, ops = self.keyed(target, self.address(target.value), RefKind.MUT, span_of(target.value))
        removed = self.typed_temp(target)
        name = Intrinsic.LIST_DEL if isinstance(self.prog.types[target.value], ListT) else Intrinsic.DICT_POP
        self.emit_call(name, ops, Place(removed), call, where)
        self.drop_owned(removed, where)

    def swap(self, s: ast.Assign | ast.AnnAssign) -> None:
        (left, right), _ = tuple_targets(s)
        t = self.prog.types[left]
        call = self.next_call()
        a, b = self.place(left), self.place(right)
        if (
            isinstance(left, ast.Subscript)
            and isinstance(right, ast.Subscript)
            and isinstance(self.prog.types[left.value], ListT | DictT)
            and same_expression(left.value, right.value)
        ):
            i, j = a.projection[-1], b.projection[-1]
            assert isinstance(i, Index) and isinstance(j, Index)
            whole = a.outer
            for index in (k for k in (i, j) if k.checked):
                self.check_bounds(whole, index)
            items = self.ref_to(whole, ListT(t), RefKind.MUT, call, span_of(left))
            args = [items, Copy(Place(i.local)), Copy(Place(j.local))]
            self.emit_call(Intrinsic.LIST_SWAP, args, None, call, span_of(s))
        else:
            args = [self.ref_to(p, t, RefKind.MUT, call, span_of(e)) for p, e in ((a, left), (b, right))]
            self.emit_call(Intrinsic.SWAP, args, None, call, span_of(s))
        self.end_statement(s)

    def split(self, s: ast.Assign | ast.AnnAssign) -> None:
        targets, value = tuple_targets(s)
        assert isinstance(value, ast.Tuple)
        for target, part in zip(targets, value.elts, strict=True):
            self.assign_value(target, part)
        self.end_statement(s)

    def unpack(self, s: ast.Assign | ast.AnnAssign) -> None:
        targets, value = tuple_targets(s)
        whole = self.typed_temp(value)
        self.into(value, Place(whole))
        source = self.prog.types[value]
        names = list(self.prog.classes[source.name].fields) if isinstance(source, ClassT) else None
        for j, target in enumerate(targets):
            t = self.prog.types[target]
            part = moved(Place(whole, (Field(names[j] if names else str(j)),)), t)
            wrap = self.prog.wraps.get(target)
            if wrap is not None:
                part, t = self.wrapped_part(target, part, t, wrap), wrap
            self.store(target, part, t)
        self.end_statement(s)

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        t = self.prog.types[s.target]
        dest = self.steadied(self.place(s.target), s.target)
        where = span_of(s.target)
        guard = self.guard(owner_of(s.target) if is_copy(t) else s.target, s.value)
        if is_copy(t):
            old = self.temp(t, s.target)
            self.push(Assign(Place(old), Use(Copy(dest)), where))
            v = self.guarded_operand(s.value, guard)
            found = binary(s.op, t, self.read_type(s.value)) if temporal(t) else None
            if found is not None:
                self.emit_call(Extern(c_name(found[0])), [Copy(Place(old)), v], dest, None, where)
            else:
                if (t, self.read_type(s.value)) == (INT, INT):
                    self.guard_int(op_name(s.op), (Copy(Place(old)), v), s, where)
                self.push(Assign(dest, BinaryOp(op_name(s.op), Copy(Place(old)), v, s.lineno), where))
        elif changed_in_place(s.op, t):
            apart = self.detached_from(s.target, [s.value])
            if not apart and self.borrowed_beside(dest, s.value):
                apart = {s.value: self.detached(s.value, span_of(s.value))}
            v = self.guarded_operand(s.value, guard, apart)
            target = self.ref_to(dest, t, RefKind.MUT, None, where)
            poured = Intrinsic.ABSORB if self.prog.uses[s.value] is Mode.OWN else Intrinsic.EXTEND
            change = SET_OPERATORS[type(s.op)][1] if isinstance(t, SetT) else poured
            self.emit_call(change, [target, v], None, None, where)
        else:
            v = self.guarded_operand(s.value, guard)
            joined = self.temp(t, s.target)
            left = self.ref_to(dest, t, RefKind.SHARED, None, where)
            self.emit_call(rebinding(s, t, self.ty(s.value)), [left, v], Place(joined), None, where)
            self.push(Drop(dest, where))
            self.push(Assign(dest, Use(Move(Place(joined))), where))
        self.end_statement(s)

    def guarded_operand(
        self, value: ast.expr, guard: Keep | None, apart: dict[ast.expr, Operand] | None = None
    ) -> Operand:
        op = (apart or {}).get(value) or self.operand(value)
        if guard is not None:
            self.push(guard)
        return op

    def detached_from(self, target: ast.expr, values: list[ast.expr]) -> dict[ast.expr, Operand]:
        return {v: self.detached(v, span_of(v)) for v in self.overlapping(target, values)}

    def borrowed_beside(self, dest: Place, value: ast.expr) -> bool:
        root = self.local_named(access_path(value)[0]) if self.is_place(value) else None
        if root is None or self.prog.uses[value] is Mode.OWN or self.locals[dest.local].kind is not Kind.UPDATE:
            return False
        return self.locals[root].kind in (Kind.LOOP, Kind.BORROW) and self.shares_source(root, dest.local)

    def stay_open(self, where: Span) -> None:
        resumed = self.func.asynchronous or self.func.name in self.prog.thrown_into()
        with self.landing_at(len(self.landings) if resumed else 0):
            self.assert_holds(Fits("Open", ()), "open", "generator ignored GeneratorExit", where, "GeneratorExit")

    def stmt_Expr(self, s: ast.Expr) -> None:
        if isinstance(s.value, ast.Yield):
            assert s.value.value is not None
            value = self.value(s.value.value)
            self.end_statement(s)
            self.stay_open(span_of(s))
            target = self.new_block()
            self.terminate(Yield(value, target, span_of(s), self.cleanup()))
            self.current = target
            return
        t = self.prog.types[s.value]
        if s.value in self.prog.entered:
            self.place(s.value)
        elif s.value in self.prog.lookups:
            self.address(s.value)
        elif t == NONE and isinstance(s.value, ast.Call):
            self.call_expr(s.value, None)
        else:
            self.temp_place(s.value)
        self.end_statement(s)
        if isinstance(t, NeverT):
            self.dead_end()

    def stmt_If(self, s: ast.If) -> None:
        if self.always(s.test):
            self.end_statement(s)
            self.block(s.body)
            return
        cond = self.condition(s)
        self.diamond(cond, lambda: self.block(s.body), lambda: self.block(s.orelse), span_of(s))

    def always(self, e: ast.expr) -> bool:
        if isinstance(e, ast.BoolOp):
            return isinstance(e.op, ast.And) and all(map(self.always, e.values))
        target = self.prog.calls.get(e) if isinstance(e, ast.Call) else None
        tested = isinstance(target, InstanceOf) and target.always and not target.optional
        return tested or (isinstance(e, ast.Constant) and e.value is True)

    def condition(self, s: ast.If | ast.While | ast.Assert) -> Operand:
        cond = self.test(s.test)
        self.end_statement(s)
        return cond

    def stmt_Assert(self, s: ast.Assert) -> None:
        cond = self.condition(s)
        if s.msg is None:
            self.assert_that(cond, f"assertion failed: {source_text(s.test)}", span_of(s))
            return
        message = s.msg

        def fail() -> None:
            self.emit_call(Raise("AssertionError"), [self.operand(message)], None, None, span_of(s))
            self.end_statement(s)

        self.diamond(cond, lambda: None, fail, span_of(s))

    def diamond(self, cond: Operand, then_arm: Callable[[], None], else_arm: Callable[[], None], where: Span) -> None:
        head = self.current
        then = self.current = self.new_block()
        then_arm()
        then_end = self.current
        orelse = self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(cond, then, orelse, where)
        else_arm()
        self.current = self.jump_to_new([then_end, self.current])

    def stmt_Return(self, s: ast.Return) -> None:
        if self.func.returned == NONE:
            pass
        elif s.value is not None and self.func.lends:
            self.borrow(s.value, Place(0), span_of(s.value))
        elif s.value is not None:
            self.overwrite(Place(0), self.value(s.value), self.func.returned, span_of(s))
        self.end_statement(s)
        outer, self.returning = self.returning, True
        self.leave_scopes(0)
        self.returning = outer
        self.returns.append(self.current)
        self.current = self.new_block()

    def stmt_Pass(self, s: ast.Pass | NestedDef) -> None:
        pass

    stmt_NestedDef = stmt_Pass

    def into_FunctionValue(self, e: FunctionValue, dest: Place) -> None:
        self.aggregate_of(e, e.captures, dest, e.func)

    def operand(self, e: ast.expr, call: int | None = None) -> Operand:
        use = self.prog.uses[e]
        t = self.ty(e)
        view = self.prog.views.get(e)
        if view is not None:
            kind = RefKind.MUT if use is Mode.INOUT else RefKind.SHARED
            source = self.place(e) if use is Mode.INOUT else self.address(e)
            ref = self.temp(view, e, kind)
            self.push(Assign(Place(ref), Ref(source, kind, call, view), span_of(e)))
            return Copy(Place(ref))
        if use is Mode.INOUT:
            return self.ref_to(self.address(e), t, RefKind.MUT, call, span_of(e))
        if use is Mode.READ and not is_copy(t):
            ref = self.temp(t, e, RefKind.SHARED)
            self.borrow_into(e, ref, call)
            return Copy(Place(ref))
        return self.value(e)

    def value(self, e: ast.expr) -> Operand:
        t = self.ty(e)
        converted = e in self.prog.wraps or e in self.prog.value_reads
        if isinstance(e, ast.Constant) and not converted and e.value is not None:
            return Constant(e.value, t)
        tmp, depth = self.temp(t, e), len(self.scope)
        self.into(e, Place(tmp))
        if self.shallow_name(e):
            self.viewing(Place(tmp))
        self.release_since(depth, tmp, span_of(e))
        return moved(Place(tmp), t)

    def shallow_name(self, e: ast.expr) -> bool:
        local = self.local_named(e)
        return local is not None and self.locals[local].shallow

    def test(self, e: ast.expr) -> Operand:
        if e in self.prog.truths:
            flag = self.temp(BOOL, e)
            self.rewritten(self.prog.truths[e], Place(flag))
            return Copy(Place(flag))
        if e not in self.prog.truthy:
            return self.value(e)
        flag = self.temp(BOOL, e)
        self.emit_call(Intrinsic.NONEMPTY, [self.operand(e)], Place(flag), None, span_of(e))
        return Copy(Place(flag))

    def into_json(self, e: ast.expr, converter: Intrinsic | Extern | DerivedFn, dest: Place) -> None:
        wanted, use, call = self.prog.value_reads.pop(e), self.prog.uses[e], self.next_call()
        taken = e in self.prog.taken_in and not self.shallow_name(e)
        self.prog.uses[e] = Mode.OWN if taken or converter is Intrinsic.EXC_MADE else Mode.READ
        read = self.prog.types[e]
        if e in self.prog.opened:
            self.prog.types[e] = JSONV
        held = self.holding_of(e) if converter is Intrinsic.EXC_HELD else None
        source = self.converted_from(e, taken) if held is None else Place(held)
        if source is not None:
            t = self.prog.types[e] if held is None else EXCEPTION
            given = [self.ref_to(source, t, RefKind.SHARED, call, span_of(e))]
        else:
            given = [] if self.prog.types[e] == NONE else [self.operand(e, call)]
        self.prog.value_reads[e], self.prog.uses[e] = wanted, use
        self.prog.types[e] = read
        self.emit_call(converter, given, dest, call, span_of(e))

    def converted_from(self, e: ast.expr, taken: bool) -> Place | None:
        if taken:
            return self.temp_place(e)
        return self.address(e).project(Downcast(JSONV)) if e in self.prog.opened and self.is_place(e) else None

    def into_value(self, e: ast.expr, dest: Place) -> None:
        if e in self.prog.json_calls:
            self.into_json(e, self.prog.json_calls[e], dest)
            return
        member = self.typed_temp(e)
        getattr(self, f"into_{type(e).__name__}")(e, Place(member))
        self.emit_call(Intrinsic.ENUM_VALUE, [Copy(Place(member))], dest, None, span_of(e))

    def into(self, e: ast.expr, dest: Place) -> None:
        if e in self.prog.value_reads and e not in self.given:
            self.into_value(e, dest)
            return
        wrap = self.prog.wraps.get(e)
        steps = [t for t in (wrap, *wrapping(wrap, self.prog.types[e]), self.prog.boxes.get(e)) if t is not None]
        self.converted(e, dest, steps)

    def converted(self, e: ast.expr, dest: Place, steps: list[OptT | UnionT | DynT]) -> None:
        if not steps and e in self.given:
            self.push(Assign(dest, Use(moved(self.given[e], self.read_type(e))), span_of(e)))
            return
        if not steps and e in self.prog.rewrites:
            self.rewritten(self.prog.rewrites[e], dest)
            return
        if not steps and e in self.prog.bound_values:
            self.into_FunctionValue(self.prog.bound_values[e], dest)
            return
        if not steps:
            getattr(self, f"into_{type(e).__name__}")(e, dest)
            return
        outer, *rest = steps
        inner_type = rest[0] if rest else self.prog.types[e]
        inner = self.temp(inner_type, e)
        self.converted(e, Place(inner), rest)
        self.push(Assign(dest, Aggregate(outer, (moved(Place(inner), inner_type),)), span_of(e)))

    def into_Constant(self, e: ast.Constant, dest: Place) -> None:
        t = self.prog.types[e]
        if e.value is None:
            self.push(Assign(dest, Aggregate(t, ()), span_of(e)))
            return
        self.push(Assign(dest, Use(Constant(e.value, t)), span_of(e)))

    def into_NamedExpr(self, e: ast.NamedExpr, dest: Place) -> None:
        self.assign_value(e.target, e.value)
        self.into_Name(e.target, dest)

    def into_Name(self, e: ast.expr, dest: Place) -> None:
        place, t = self.place(e), self.prog.types[e]
        if self.outlives_owner(place, t):
            self.copy_out(place, t, dest, span_of(e))
            return
        op = moved(place, t, span_of(e))
        self.push(Assign(dest, Use(op), span_of(e)))

    def type_named(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Attribute) and e.attr == "__name__"

    def into_type_name(self, e: ast.Attribute, dest: Place) -> None:
        assert isinstance(e.value, ast.Call)
        arg = e.value.args[0]
        if self.prog.types[arg] == NONE:
            self.push(Assign(dest, Use(Constant("NoneType", STR)), span_of(e)))
            return
        held = self.holding_of(arg)
        if held is not None:
            self.name_of(Place(held), EXCEPTION, dest, span_of(e))
            return
        place = Place(0) if named(arg, (UNFINISHED,)) else self.address(arg)
        self.name_of(place, self.prog.types[arg], dest, span_of(e))

    def name_of(self, place: Place, t: Type, dest: Place, where: Span) -> None:
        if isinstance(t, OptT):
            has, none = Copy(place.project(Field("has"))), Constant("NoneType", STR)
            held = partial(self.name_of, place.project(Field("val")), t.inner, dest, where)
            self.diamond(has, held, lambda: self.push(Assign(dest, Use(none), where)), where)
        elif isinstance(t, UnionT):
            self.member_name(place, t, 0, dest, where)
        elif isinstance(t, DynT) or t == EXCEPTION:
            name = Intrinsic.CLASS_NAME if isinstance(t, DynT) else Intrinsic.EXCEPTION_NAME
            self.emit_call(name, [self.ref_to(place, t, RefKind.SHARED, None, where)], dest, None, where)
        else:
            shown = parametrized(t.name) if isinstance(t, ClassT) and t.name in self.prog.models else class_name(t)
            shown = self.prog.class_names.get(shown, shown)
            self.push(Assign(dest, Use(Constant(shown, STR)), where))

    def member_name(self, place: Place, t: UnionT, i: int, dest: Place, where: Span) -> None:
        held = partial(self.name_of, place.project(Field(f"m{i}")), t.members[i], dest, where)
        if i == len(t.members) - 1:
            held()
            return
        is_member = self.temp(BOOL, "the member held")
        tag = BinaryOp("Eq", Copy(place.project(Field("tag"))), Constant(i, INT), where.line)
        self.push(Assign(Place(is_member), tag, where))
        self.diamond(
            Copy(Place(is_member)),
            held,
            partial(self.member_name, place, t, i + 1, dest, where),
            where,
        )

    def into_Attribute(self, e: ast.Attribute, dest: Place) -> None:
        if self.type_named(e):
            self.into_type_name(e, dest)
        elif e in self.prog.members:
            self.push(Assign(dest, Use(Constant(self.prog.members[e], self.prog.types[e])), span_of(e)))
        elif self.enum_read(e):
            read = Intrinsic.ENUM_NAME if e.attr == "name" else Intrinsic.ENUM_VALUE
            self.emit_call(read, [self.operand(e.value)], dest, None, span_of(e))
        elif isinstance(held := self.ty(e.value), OpaqueT):
            self.emit_call(Inline(held.rules.attributes[e.attr][1]), [self.operand(e.value)], dest, None, span_of(e))
        elif self.ty(e.value) == EXCEPTION:
            self.emit_call(EXCEPTION_ATTRIBUTES[e.attr], [self.operand(e.value)], dest, None, span_of(e))
        elif self.ty(e.value) == ZONEINFO and e.attr == "key":
            self.emit_call(Extern(c_name("zoneinfo_key")), [self.operand(e.value)], dest, None, span_of(e))
        else:
            self.into_Name(e, dest)

    def into_Subscript(self, e: ast.Subscript, dest: Place) -> None:
        if e in self.prog.tuple_slices:
            self.tuple_slice_into(e, dest)
            return
        if e not in self.prog.fresh_subscripts:
            self.into_Name(e, dest)
            return
        if isinstance(e.slice, ast.Slice) and e in self.prog.lent_items:
            self.lent_slice_into(e, dest)
            return
        self.hold_twins(e)
        call = self.next_call()
        t = self.prog.types[e.value]
        seq = self.temp(t, e.value, RefKind.SHARED)
        self.borrow_into(e.value, seq, call)
        part = e.slice
        if isinstance(part, ast.Slice) and part.step is not None:
            name = Intrinsic.STR_STEP if t in TEXTS else Intrinsic.LIST_STEP
            self.emit_call(name, [Copy(Place(seq)), *self.slice_operands(part)], dest, call, span_of(e))
        elif isinstance(part, ast.Slice):
            name = Intrinsic.STR_SLICE if t in TEXTS else Intrinsic.LIST_SLICE
            self.emit_call(name, [Copy(Place(seq)), *self.slice_ends(part)], dest, call, span_of(e))
        else:
            self.emit_call(Intrinsic.STR_INDEX, [Copy(Place(seq)), self.value(part)], dest, call, span_of(e))

    def lent_slice_into(self, e: ast.Subscript, dest: Place) -> None:
        part, where, call = e.slice, span_of(e), self.next_call()
        assert isinstance(part, ast.Slice)
        if e.value in self.prog.comprehensions:
            source, name = self.value(e.value), Intrinsic.LIST_VIEW_TAKE
        else:
            seq = self.temp(self.prog.types[e.value], e.value, RefKind.SHARED)
            self.borrow_into(e.value, seq, call)
            source, name = Copy(Place(seq)), Intrinsic.LIST_VIEW
        self.emit_call(name, [source, *self.slice_ends(part)], dest, call, where)
        self.viewing(dest)

    def slice_ends(self, part: ast.Slice) -> list[Operand]:
        lower = Constant(0, INT) if part.lower is None else self.value(part.lower)
        return [lower, Constant(INT_MAX, INT) if part.upper is None else self.value(part.upper)]

    def slice_operands(self, part: ast.Slice) -> list[Operand]:
        given = (part.lower is not None) + 2 * (part.upper is not None)
        bounds = (part.lower, part.upper, part.step)
        defaults = (0, 0, 1)
        parts = [Constant(d, INT) if b is None else self.value(b) for b, d in zip(bounds, defaults, strict=True)]
        return [*parts, Constant(given, INT)]

    def tuple_slice_into(self, e: ast.Subscript, dest: Place) -> None:
        whole = self.address(e.value)
        t = self.prog.types[e.value]
        assert isinstance(t, TupleT)
        kept = self.prog.tuple_slices[e]
        self.aggregate(e, [moved(whole.project(Field(str(i))), t.elems[i], span_of(e)) for i in kept], dest)

    def into_BinOp(self, e: ast.BinOp, dest: Place) -> None:
        left, right = self.in_order([e.left, e.right], self.operand)
        types = (self.read_type(e.left), self.read_type(e.right))
        target = operator_target(e.op, *types)
        if isinstance(types[0], DictT):
            target = Intrinsic.DICT_MERGE if self.prog.uses[e.left] is Mode.OWN else Intrinsic.DICT_UNION
        if target is not None:
            self.emit_call(target, [left, right], dest, None, span_of(e))
        elif isinstance(e.op, ast.Mult) and any(t in TEXTS or isinstance(t, ListT) for t in types):
            seq_first = types[1] == INT
            self.emit_call(Intrinsic.REPEAT, [left, right] if seq_first else [right, left], dest, None, span_of(e))
        elif types == (INT, INT) and not (isinstance(e.op, ast.Pow) and self.prog.types[e] == FLOAT):
            self.arithmetic(op_name(e.op), (left, right), dest, e, span_of(e))
        else:
            if types == (INT, INT):
                base = self.temp(FLOAT, e.left)
                self.emit_call(Intrinsic.FLOAT, [left], Place(base), None, span_of(e))
                left = Copy(Place(base))
            self.push(Assign(dest, BinaryOp(op_name(e.op), left, right, e.lineno), span_of(e)))

    def into_Compare(self, e: ast.Compare, dest: Place) -> None:
        if compares_identity(e) and not isinstance(self.prog.types[e.left], EnumT):
            base = self.address(e.left)
            has = Copy(base.project(Field("has")))
            rv = Use(has) if isinstance(e.ops[0], ast.IsNot) else UnaryOp("Not", has)
            self.push(Assign(dest, rv, span_of(e)))
            return
        left, *made = self.in_order([e.left, e.comparators[0]], self.operand)
        previous, previous_type = [left], [self.read_type(e.left)]

        def link(op: ast.cmpop, part: ast.expr) -> Callable[[], None]:
            def run() -> None:
                right = made.pop() if made else self.operand(part)
                name = IDENTITY.get(op_name(op), op_name(op))
                types = (previous_type[0], self.read_type(part))
                self.compare_into(name, (previous[0], right), types, dest, e)
                previous[0] = right
                previous_type[0] = types[1]

            return run

        links = [link(op, part) for op, part in zip(e.ops, e.comparators, strict=True)]
        self.short_circuit(links, dest, True, span_of(e))

    def short_circuit(self, parts: Sequence[Callable[[], None]], dest: Place, continue_when: bool, where: Span) -> None:
        parts[0]()
        heads: list[tuple[BlockId, BlockId]] = []
        for part in parts[1:]:
            head = self.current
            self.current = self.new_block()
            heads.append((head, self.current))
            part()
        last = self.current
        end = self.new_block()
        for head, nxt in heads:
            then, orelse = (nxt, end) if continue_when else (end, nxt)
            self.blocks[head].terminator = SwitchInt(Copy(dest), then, orelse, where)
        self.blocks[last].terminator = Goto(end)
        self.current = end

    def equality_raises(self, types: tuple[Type, Type]) -> bool:
        left, right = types
        if runs_user_code(self.prog.funcs, self.prog.classes, right, ("__eq__",)):
            return True
        return left == right and recurses(self.prog.classes, right)

    def compare_into(
        self, name: str, operands: tuple[Operand, Operand], types: tuple[Type, Type], dest: Place, e: ast.Compare
    ) -> None:
        left, right = operands
        where = span_of(e)
        ordered_by = ordering(name, types[1])
        if ordered_by is not None:
            self.emit_call(Extern(c_name(ordered_by)), [left, right], dest, None, where)
            return
        if name in ("Eq", "NotEq") and self.equality_raises(types):
            equal = Place(self.temp(BOOL, e))
            self.emit_call(Intrinsic.VALUE_EQ, [left, right], equal, None, where)
            self.push(Assign(dest, Use(Copy(equal)) if name == "Eq" else UnaryOp("Not", Copy(equal), e.lineno), where))
            return
        if name in ("In", "NotIn") and types == (INT, BYTES):
            self.assert_holds(Fits("Byte", (left,)), e, "byte must be in range(0, 256)", where, "ValueError")
        self.push(Assign(dest, BinaryOp(name, left, right, e.lineno), where))

    def into_UnaryOp(self, e: ast.UnaryOp, dest: Place) -> None:
        operand = self.test(e.operand) if isinstance(e.op, ast.Not) else self.operand(e.operand)
        library = library_unary(e.op, self.prog.types[e.operand])
        if library is not None:
            self.emit_call(library, [operand], dest, None, span_of(e))
            return
        if self.prog.types[e.operand] == INT:
            self.guard_int(op_name(e.op), (operand,), e, span_of(e))
        self.push(Assign(dest, UnaryOp(op_name(e.op), operand, e.lineno), span_of(e)))

    def test_into(self, e: ast.expr, dest: Place) -> None:
        if e in self.prog.truthy or e in self.prog.truths:
            self.push(Assign(dest, Use(self.test(e)), span_of(e)))
        else:
            self.into(e, dest)

    def into_BoolOp(self, e: ast.BoolOp, dest: Place) -> None:
        parts = [partial(self.test_into, v, dest) for v in e.values]
        self.short_circuit(parts, dest, isinstance(e.op, ast.And), span_of(e))

    def into_IfExp(self, e: ast.IfExp, dest: Place) -> None:
        self.branches(e, lambda branch: self.into(branch, dest))

    def rewritten(self, rewrite: Rewrite, dest: Place) -> None:
        call, where = rewrite.call, span_of(rewrite.call)
        result = dest
        if rewrite.negate or rewrite.nonzero:
            result = Place(self.temp(self.prog.types[call], call))
        self.call_expr(call, result)
        if rewrite.length:
            counted = BinaryOp("GtE", Copy(result), Constant(0, INT), call.lineno)
            self.assert_holds(counted, call, "__len__() should return >= 0", where, "ValueError")
        if rewrite.nonzero:
            self.push(Assign(dest, BinaryOp("NotEq", Copy(result), Constant(0, INT), call.lineno), where))
        if rewrite.negate:
            self.push(Assign(dest, UnaryOp("Not", Copy(result), call.lineno), where))

    def into_Call(self, e: ast.Call, dest: Place) -> None:
        self.call_expr(e, dest)

    def call_expr(self, e: ast.Call, dest: Place | None) -> None:
        target = self.prog.calls[e]
        if target is Intrinsic.JOIN and isinstance(e.args[0], ast.GeneratorExp):
            self.join_items(e, dest)
            return
        keyed = self.prog.keyed.get(e)
        if keyed is not None and keyed.hidden is not None:
            self.hide(*keyed.hidden)
        self.hold_twins(e)
        if target is Intrinsic.SORTED_BY and e in self.prog.lent_items:
            self.viewing(dest)
        if self.built_apart(e, target, dest):
            return
        assert not isinstance(target, InstanceOf)
        call = self.next_call()
        receiver = [e.func.value] if isinstance(e.func, ast.Attribute) and e in self.prog.receivers else []
        args = [*receiver, *self.prog.arguments.get(e, e.args)]
        evaluated = self.detached_from(receiver[0], args[1:]) if receiver and target in IN_PLACE else {}
        written = [a for a in [*receiver, *call_args(e)] if a in args]
        order = [*written, *(a for a in args if a not in written)]
        order, keys = self.argument_order(e, order)
        left = [a for a in dict.fromkeys(order) if a not in evaluated]
        read = partial(self.shown if target in SHOWING else self.operand, call=call)
        made = self.after_keys(left, keys, read) if keys else self.in_order(left, read, call)
        evaluated.update(zip(left, made, strict=True))
        ops = [evaluated[a] for a in args]
        if isinstance(target, ClassT | SetT | NamedT):
            assert dest is not None
            self.push(Assign(dest, Aggregate(target, tuple(ops)), span_of(e)))
            return
        if isinstance(target, EnumT):
            self.emit_call(Intrinsic.ENUM_OF, ops, dest, call, span_of(e))
            return
        found = conversion(target, *(self.read_type(a) for a in args)) if args else None
        if found is not None and found.guard is not None:
            self.guard_int(found.guard, tuple(ops), e, span_of(e))
        self.emit_call(target, ops, dest, call, span_of(e))

    def built_apart(self, e: ast.Call, target: CallTarget, dest: Place | None) -> bool:
        if target is Intrinsic.SET_OF and isinstance(e.args[0], ast.GeneratorExp):
            assert dest is not None
            self.into(e.args[0], dest)
        elif target is Intrinsic.SORTED and isinstance(e.args[0], ast.GeneratorExp):
            self.sorted_apart(e, dest)
        elif e.args and isinstance(e.args[0], ast.GeneratorExp) and self.prog.comprehensions[e.args[0]][2] in FOLDED:
            self.fold(e, dest)
        elif isinstance(target, InstanceOf):
            self.instance_test(e, target, dest)
        elif isinstance(target, NewException):
            self.make_exception(e, target, dest)
        elif target is Intrinsic.NEXT:
            self.next_into(e, dest)
        elif target is Intrinsic.GATHER_OF:
            self.gather_into(e, dest)
        else:
            return False
        return True

    def next_into(self, e: ast.Call, dest: Place | None) -> None:
        where = span_of(e)
        ref, held = self.iterator_ref(e.args[0], Kind.TEMP)
        if held is not None:
            self.scope.append(held)
        item, more = self.advance(ref, e, where)
        t, item_type = self.ty(e), self.locals[item].ty
        default = e.args[1:]

        def taken() -> None:
            if dest is None:
                self.drop_owned(item, where)
                return
            value = moved(Place(item), item_type)
            wrapped = isinstance(t, OptT) and t != item_type
            self.push(Assign(dest, Aggregate(t, (value,)) if wrapped else Use(value), where))

        def ended() -> None:
            self.drop_owned(item, where)
            if not default:
                self.emit_call(Raise("StopIteration"), [], None, None, where)
                self.dead_end()
            elif dest is not None and self.ty(default[0]) == NONE:
                self.push(Assign(dest, Aggregate(t, ()), where))
            elif dest is not None:
                self.push(Assign(dest, Use(self.value(default[0])), where))

        self.diamond(Copy(Place(more)), taken, ended, where)

    def make_exception(self, e: ast.Call, target: NewException, dest: Place | None) -> None:
        made = self.result_place(dest, EXCEPTION, e)
        call = self.next_call()
        given = [self.operand(a, call) for a in e.args]
        self.emit_call(Make(target.error), given, made, call, span_of(e))

    def instance_test(self, e: ast.Call, target: InstanceOf, dest: Place | None) -> None:
        if dest is None:
            return
        where = span_of(e)
        if target.never:
            self.push(Assign(dest, Use(Constant(False, BOOL)), where))
            return
        if target.always and not target.optional:
            self.push(Assign(dest, Use(Constant(True, BOOL)), where))
            return
        tested = self.address(e.args[0])
        if not target.optional:
            self.class_test(tested, target, dest, where)
            return
        present = Copy(tested.project(Field("has")))
        self.push(Assign(dest, Use(present), where))
        if not target.always:
            test = partial(self.class_test, tested.project(Field("val")), target, dest, where)
            self.diamond(Copy(dest), test, lambda: None, where)

    def class_test(self, tested: Place, target: InstanceOf, dest: Place, where: Span) -> None:
        if not target.variants:
            self.push(Assign(dest, ClassTest(tested, target.cls), where))
            return
        for member in target.ruled_out:
            unchanged = holds_member("NotEq", tested, member, where.line)
            self.assert_holds(unchanged, "the member held", CHANGED_KIND, where, "RuntimeError")
        first, *others = [holds_member("Eq", tested, member, where.line) for member in target.variants]
        self.push(Assign(dest, first, where))
        for other in others:
            self.diamond(Copy(dest), lambda: None, partial(self.push, Assign(dest, other, where)), where)

    def hide(self, name: str, source: ast.expr) -> None:
        local = self.vars[name]
        self.push(Drop(Place(local), span_of(source)))
        if self.prog.uses[source] is Mode.OWN:
            self.into(source, Place(local))
        elif self.locals[local].shallow:
            self.view_into(source, Place(local))
        else:
            self.emit_call(Intrinsic.COPY, [self.operand(source)], Place(local), None, span_of(source))

    def view_into(self, source: ast.expr, dest: Place) -> None:
        call, where = self.next_call(), span_of(source)
        seq = self.temp(self.prog.types[source], source, RefKind.SHARED)
        self.borrow_into(source, seq, call)
        whole: list[Operand] = [Copy(Place(seq)), Constant(0, INT), Constant(INT_MAX, INT)]
        self.emit_call(Intrinsic.LIST_VIEW, whole, dest, call, where)

    def sorted_apart(self, e: ast.Call, dest: Place | None) -> None:
        source, reverse = self.prog.arguments[e]
        t = self.prog.types[e]
        assert isinstance(t, ListT)
        dest = self.result_place(dest, t, e)
        self.into(source, dest)
        call, where = self.next_call(), span_of(e)
        items = self.ref_to(dest, t, RefKind.MUT, call, where)
        self.emit_call(Intrinsic.SORT, [items, self.operand(reverse, call)], None, call, where)


def build(prog: Program, broken: set[ast.AST]) -> list[Body]:
    return [Builder(prog, func).run() for func in prog.funcs.values() if func.node not in broken]

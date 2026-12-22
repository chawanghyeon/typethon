import ast
from collections.abc import Callable, Sequence
from functools import partial

from typethon.astutil import (
    access_path,
    call_args,
    compares_identity,
    impure,
    method_call,
    same_expression,
    source_text,
    takes_slice,
)
from typethon.build_await import AwaitBuilder
from typethon.build_loops import moved
from typethon.conversions import CONVERSIONS
from typethon.errors import Span, span_of
from typethon.mir import (
    Aggregate,
    Assign,
    BasicBlock,
    BinaryOp,
    BlockId,
    Body,
    Call,
    Catch,
    ClassTest,
    Constant,
    Copy,
    Deref,
    Downcast,
    Drop,
    Field,
    Fits,
    Goto,
    Index,
    Local,
    LocalDecl,
    Lookup,
    MissingReturn,
    Move,
    Operand,
    Place,
    Raise,
    Ref,
    RefKind,
    Resume,
    Return,
    Statement,
    SwitchInt,
    UnaryOp,
    Unreachable,
    Use,
    Yield,
    indexed,
)
from typethon.program import (
    FOLDED,
    IN_PLACE,
    SET_OPERATORS,
    Bindings,
    CallTarget,
    Destructure,
    FunctionValue,
    InstanceOf,
    Intrinsic,
    NestedDef,
    Program,
    Rewrite,
)
from typethon.special import runs_user_code
from typethon.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    INT_MAX,
    NONE,
    STR,
    TEXTS,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FrozenSetT,
    Kind,
    ListT,
    Mode,
    NamedT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    class_name,
    is_copy,
    wrapping,
)

MEMBER = (ast.Name, ast.Attribute, ast.Subscript, ast.NamedExpr)
IDENTITY = {"Is": "Eq", "IsNot": "NotEq"}


def class_test(tested: Place, target: InstanceOf, line: int) -> ClassTest | BinaryOp:
    if target.variant is None:
        return ClassTest(tested, target.cls)
    return BinaryOp("Eq", Copy(tested.project(Field("tag"))), Constant(target.variant, INT), line)


def tuple_targets(s: ast.Assign | ast.AnnAssign) -> tuple[list[ast.expr], ast.expr]:
    assert isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Tuple)
    return s.targets[0].elts, s.value


def may_overlap(a: ast.expr, b: ast.expr, bindings: Bindings) -> bool:
    for x, y in zip(access_path(a), access_path(b), strict=False):
        if isinstance(x, ast.Name) and isinstance(y, ast.Name) and bindings.key(x) == bindings.key(y):
            continue
        if isinstance(x, ast.Attribute) and isinstance(y, ast.Attribute):
            if x.attr != y.attr:
                return False
            continue
        return isinstance(x, ast.Subscript) and isinstance(y, ast.Subscript)
    return True


def concatenation(t: Type) -> Intrinsic:
    return Intrinsic.TUPLE_CONCAT if isinstance(t, TupleT) else Intrinsic.CONCAT


def changed_in_place(op: ast.operator, t: Type) -> bool:
    if isinstance(t, FrozenSetT):
        return False
    return isinstance(t, SetT | DictT) or (isinstance(op, ast.Add) and (isinstance(t, ListT) or t in TEXTS))


def rebinding(s: ast.AugAssign, t: Type) -> Intrinsic:
    if isinstance(t, SetT):
        return SET_OPERATORS[type(s.op)][0]
    return Intrinsic.REPEAT if isinstance(s.op, ast.Mult) else concatenation(t)


def op_name(op: ast.AST) -> str:
    return type(op).__name__


class Builder(AwaitBuilder):
    def run(self) -> Body:
        node = self.func.node
        self.assert_holds(
            Fits("Stack", ()), "stack", "maximum recursion depth exceeded", span_of(node), "RecursionError"
        )
        self.block(node.body)
        if self.func.returned == NONE:
            self.returns.append(self.current)
        else:
            self.terminate(MissingReturn(span_of(node)))
        self.current = self.jump_to_new(self.returns)
        drops = [
            Drop(Place(local), span_of(node)) for local, decl in enumerate(self.locals) if local and decl.owns_heap
        ]
        kept = [d for d in drops if self.locals[d.place.local].kind is not Kind.GLOBAL]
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
        if target in self.prog.rewrites:
            self.call_expr(self.prog.rewrites[target].call, None)
        else:
            self.assign_value(target, s.value)
        self.end_statement(s)

    def assign_value(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Name) and self.locals[self.variable(target)].kind is Kind.BORROW:
            ref = self.locals[self.variable(target)].ref or RefKind.SHARED
            lent = self.lookup(value, ref) if value in self.prog.lookups else Ref(self.place(value), ref)
            self.push(Assign(Place(self.variable(target)), lent, span_of(target)))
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
        call, args = self.keyed(target, self.place(target.value), RefKind.MUT)
        self.emit_call(Intrinsic.DICT_SET, [*args, op], None, call, span_of(target))

    def keyed(self, e: ast.Subscript, table: Place, kind: RefKind) -> tuple[int, list[Operand]]:
        call = self.next_call()
        ref = self.ref_to(table, self.prog.types[e.value], kind, call, span_of(e))
        parts = e.slice.elts if e in self.prog.entered and isinstance(e.slice, ast.Tuple) else [e.slice]
        return call, [ref, *(self.operand(part, call) for part in parts)]

    def stmt_Delete(self, s: ast.Delete) -> None:
        for target in s.targets:
            assert isinstance(target, ast.Subscript)
            if target in self.prog.rewrites:
                self.call_expr(self.prog.rewrites[target].call, None)
            else:
                self.delete_item(target, span_of(s))
        self.end_statement(s)

    def delete_item(self, target: ast.Subscript, where: Span) -> None:
        call = self.next_call()
        if isinstance(target.slice, ast.Slice):
            items = self.operand(target.value, call)
            self.emit_call(Intrinsic.LIST_DEL_SLICE, [items, *self.slice_operands(target.slice)], None, call, where)
            return
        ops = [self.operand(target.value, call), self.operand(target.slice, call)]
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
            items = self.ref_to(Place(a.local, a.projection[:-1]), ListT(t), RefKind.MUT, call, span_of(left))
            args = [items, Copy(Place(i.local)), Copy(Place(j.local))]
            self.emit_call(Intrinsic.LIST_SWAP, args, None, call, span_of(s))
        else:
            args = [self.ref_to(p, t, RefKind.MUT, call, span_of(e)) for p, e in ((a, left), (b, right))]
            self.emit_call(Intrinsic.SWAP, args, None, call, span_of(s))
        self.end_statement(s)

    def unpack(self, s: ast.Assign | ast.AnnAssign) -> None:
        targets, value = tuple_targets(s)
        whole = self.typed_temp(value)
        self.into(value, Place(whole))
        source = self.prog.types[value]
        names = list(self.prog.classes[source.name].fields) if isinstance(source, ClassT) else None
        for j, target in enumerate(targets):
            t = self.prog.types[target]
            self.store(target, moved(Place(whole, (Field(names[j] if names else str(j)),)), t), t)
        self.end_statement(s)

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        t = self.prog.types[s.target]
        dest = self.place(s.target)
        where = span_of(s.target)
        if any(isinstance(step, Index) for step in dest.projection):
            held = self.temp(t, s.target, RefKind.MUT, Kind.UPDATE)
            self.push(Assign(Place(held), Ref(dest, RefKind.MUT, self.next_call()), where))
            dest = Place(held, (Deref(),))
        if is_copy(t):
            old = self.temp(t, s.target)
            self.push(Assign(Place(old), Use(Copy(dest)), where))
            v = self.operand(s.value)
            if (t, self.read_type(s.value)) == (INT, INT):
                self.guard_int(op_name(s.op), (Copy(Place(old)), v), s, where)
            self.push(Assign(dest, BinaryOp(op_name(s.op), Copy(Place(old)), v, s.lineno), where))
        elif changed_in_place(s.op, t):
            v = self.detached_from(s.target, [s.value]).get(s.value) or self.operand(s.value)
            target = self.ref_to(dest, t, RefKind.MUT, None, where)
            poured = Intrinsic.ABSORB if self.prog.uses[s.value] is Mode.OWN else Intrinsic.EXTEND
            change = SET_OPERATORS[type(s.op)][1] if isinstance(t, SetT) else poured
            self.emit_call(change, [target, v], None, None, where)
        else:
            v = self.operand(s.value)
            joined = self.temp(t, s.target)
            left = self.ref_to(dest, t, RefKind.SHARED, None, where)
            self.emit_call(rebinding(s, t), [left, v], Place(joined), None, where)
            self.push(Drop(dest, where))
            self.push(Assign(dest, Use(Move(Place(joined))), where))
        self.end_statement(s)

    def detached_from(self, target: ast.expr, values: list[ast.expr]) -> dict[ast.expr, Operand]:
        apart = [v for v in values if may_overlap(v, target, self.prog.bindings)]
        return {v: self.detached(v, span_of(v)) for v in apart}

    def detached(self, e: ast.expr, where: Span) -> Operand:
        t = self.ty(e)
        tmp = self.temp(t, e)
        self.emit_call(Intrinsic.COPY, [self.operand(e)], Place(tmp), None, where)
        self.scope.append(tmp)
        return self.ref_to(Place(tmp), t, RefKind.SHARED, None, where)

    def stmt_Expr(self, s: ast.Expr) -> None:
        if isinstance(s.value, ast.Yield):
            assert s.value.value is not None
            value = self.value(s.value.value)
            self.end_statement(s)
            target = self.new_block()
            self.terminate(Yield(value, target, span_of(s), self.cleanup()))
            self.current = target
            return
        t = self.prog.types[s.value]
        if s.value in self.prog.entered:
            self.place(s.value)
        elif t == NONE and isinstance(s.value, ast.Call):
            self.call_expr(s.value, None)
        else:
            self.temp_place(s.value)
        self.end_statement(s)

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
        if s.value is not None:
            self.push(Assign(Place(0), Use(self.value(s.value)), span_of(s)))
        self.end_statement(s)
        self.leave_scopes(0)
        self.leave_handlers(0)
        self.returns.append(self.current)
        self.current = self.new_block()

    def stmt_Pass(self, s: ast.Pass | NestedDef) -> None:
        pass

    stmt_NestedDef = stmt_Pass

    def into_FunctionValue(self, e: FunctionValue, dest: Place) -> None:
        self.aggregate_of(e, e.captures, dest)

    def stmt_Try(self, s: ast.Try) -> None:
        landing, first = self.new_block(), len(self.locals)
        if s in self.prog.scopes:
            self.exits.append((s.orelse, len(self.loops), len(self.landings)))
        self.landings.append(landing)
        self.current = self.jump_to_new([self.current])
        self.block(s.body)
        self.landings.pop()
        if s in self.prog.scopes:
            self.exits.pop()
        owned: list[Statement] = [
            Drop(Place(t), span_of(s)) for t in range(first, len(self.locals)) if self.locals[t].owns_heap
        ]
        self.current = self.jump_to_new([self.current])
        self.block(s.orelse)
        ends, test = [self.current], self.new_block()
        self.blocks[landing] = BasicBlock(owned, Goto(test))
        for k, handler in enumerate(s.handlers):
            self.current, body = test, self.new_block()
            test = self.new_block() if k + 1 < len(s.handlers) else self.cleanup()
            held = self.handled(handler)
            self.push(Drop(Place(held), span_of(handler)))
            catch = Catch(self.prog.catches[handler])
            self.terminate(Call(catch, (), Place(held), body, self.next_call(), span_of(handler), test))
            self.current = body
            self.handling.append(held)
            self.handler_body(handler)
            self.handling.pop()
            self.push(Drop(Place(held), span_of(handler)))
            ends.append(self.current)
        self.current = self.jump_to_new(ends)

    def handler_body(self, handler: ast.ExceptHandler) -> None:
        if handler.name is not None:
            self.bind_caught(self.vars[self.prog.bindings.handlers[handler]], span_of(handler))
        if handler.name not in self.vars:
            self.block(handler.body)
            return
        local, outer, leaving = self.vars[handler.name], self.cleanup(), self.new_block()
        self.landings.append(leaving)
        self.deleting.append((local, span_of(handler), len(self.loops)))
        self.block(handler.body)
        self.deleting.pop()
        self.landings.pop()
        self.delete(local, span_of(handler))
        end = self.current
        self.current = leaving
        self.delete(local, span_of(handler))
        self.terminate(Goto(outer))
        self.current = end

    def bind_caught(self, local: Local, where: Span) -> None:
        t, held = self.locals[local].ty, self.handling[-1]
        if isinstance(t, ClassT):
            self.push(Assign(Place(local), Ref(Place(held, (Downcast(t),)), RefKind.SHARED), where))
            self.holding[local] = held

    def handled(self, handler: ast.ExceptHandler) -> Local:
        held = self.temp(EXCEPTION, handler.name or "the exception being handled")
        key = self.prog.bindings.handlers[handler] if handler.name is not None else None
        if key is not None and self.func.vars[key].type == EXCEPTION:
            self.vars[key] = held
        return held

    def stmt_Raise(self, s: ast.Raise) -> None:
        named = self.vars.get(self.prog.bindings.key(s.exc)) if isinstance(s.exc, ast.Name) else None
        if s.exc is None or named in self.holding:
            source = self.handling[-1] if named not in self.holding else self.holding[named]
            held = self.ref_to(Place(source), EXCEPTION, RefKind.SHARED, None, span_of(s))
            self.emit_call(Raise(None), [held], None, None, span_of(s))
        elif s in self.prog.thrown:
            self.emit_call(Raise(self.prog.thrown[s]), [self.operand(s.exc)], None, None, span_of(s))
        elif self.prog.types.get(s.exc) == EXCEPTION:
            self.emit_call(Raise(None), [self.operand(s.exc)], None, None, span_of(s))
        else:
            name, arg = self.prog.raises[s]
            self.emit_call(Raise(name), [] if arg is None else [self.operand(arg)], None, None, span_of(s))
        self.end_statement(s)
        self.terminate(Unreachable())
        self.current = self.new_block()

    def is_place(self, e: ast.expr) -> bool:
        prog = self.prog
        made = e in prog.fresh_subscripts or e in prog.rewrites or e in prog.value_reads or self.type_named(e)
        return isinstance(e, MEMBER) and not made and not self.enum_read(e)

    def enum_read(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Attribute) and (e in self.prog.members or isinstance(self.ty(e.value), EnumT))

    def ty(self, e: ast.expr) -> Type:
        return self.prog.wraps.get(e) or self.prog.boxes.get(e) or self.read_type(e)

    def place(self, e: ast.expr) -> Place:
        if isinstance(e, ast.NamedExpr):
            self.assign_value(e.target, e.value)
            return self.place(e.target)
        if isinstance(e, ast.Name):
            return self.narrowed_place(e, self.var_place(e))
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
            self.check_bounds(*indexed(base)[-1])
        items = self.guarded(e, base, d)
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

    def guarded(self, e: ast.Subscript, base: Place, d: Type) -> Place:
        if not isinstance(e.value, ast.Attribute | ast.Subscript) or not impure(e.slice):
            return base
        guard = self.temp(d, e.value, RefKind.SHARED, Kind.INDEXED)
        self.push(Assign(Place(guard), Ref(base, RefKind.SHARED), span_of(e)))
        return Place(guard, (Deref(),))

    def slot_place(self, e: ast.Subscript, base: Place, d: DictT | SetT, index: Local) -> Place:
        entered = e in self.prog.entered
        call, args = self.keyed(e, base, RefKind.MUT if entered else RefKind.SHARED)
        valued = isinstance(d, DictT) and e.slice not in self.prog.keyed
        indexed_by = Intrinsic.DICT_INDEX if valued else Intrinsic.NTH
        self.emit_call(Intrinsic.SETDEFAULT if entered else indexed_by, args, Place(index), call, span_of(e))
        return base.project(Field("vals" if valued else "keys")).project(Index(index, e.lineno, checked=False))

    def address(self, e: ast.expr) -> Place:
        if isinstance(e, ast.Call) and e in self.prog.lookups:
            lent = self.lookup(e, RefKind.SHARED)
            self.locals.append(LocalDecl(self.ty(e), Kind.TEMP, source_text(e), None, RefKind.SHARED, None, True))
            self.push(Assign(Place(len(self.locals) - 1), lent, span_of(e)))
            return Place(len(self.locals) - 1, (Deref(),))
        return self.place(e) if self.is_place(e) else self.temp_place(e)

    def lookup(self, e: ast.expr, kind: RefKind) -> Lookup:
        call = method_call(e)
        assert call is not None
        return Lookup(self.address(call[1].value), self.operand(call[0].args[0]), kind)

    def temp_place(self, e: ast.expr) -> Place:
        tmp = self.temp(self.ty(e), e)
        self.into(e, Place(tmp))
        if self.locals[tmp].owns_heap:
            self.scope.append(tmp)
        return Place(tmp)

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
        if isinstance(e, ast.Constant) and e not in self.prog.wraps and e.value is not None:
            return Constant(e.value, t)
        tmp = self.temp(t, e)
        self.into(e, Place(tmp))
        return moved(Place(tmp), t)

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

    def borrow_into(self, e: ast.expr, ref: Local, call: int | None) -> None:
        if isinstance(e, ast.IfExp):
            self.branches(e, lambda branch: self.borrow_into(branch, ref, call))
            return
        source = self.address(e)
        self.push(Assign(Place(ref), Ref(source, RefKind.SHARED, call, self.prog.views.get(e)), span_of(e)))

    def branches(self, e: ast.IfExp, build_branch: Callable[[ast.expr], None]) -> None:
        cond = self.test(e.test)
        self.diamond(cond, lambda: build_branch(e.body), lambda: build_branch(e.orelse), span_of(e))

    def read_type(self, e: ast.expr) -> Type:
        return self.prog.value_reads.get(e) or self.prog.types[e]

    def into_value(self, e: ast.expr, dest: Place) -> None:
        member = self.typed_temp(e)
        getattr(self, f"into_{type(e).__name__}")(e, Place(member))
        self.emit_call(Intrinsic.ENUM_VALUE, [Copy(Place(member))], dest, None, span_of(e))

    def into(self, e: ast.expr, dest: Place) -> None:
        if e in self.prog.value_reads:
            self.into_value(e, dest)
            return
        wrap = self.prog.wraps.get(e)
        steps = [t for t in (wrap, *wrapping(wrap, self.prog.types[e]), self.prog.boxes.get(e)) if t is not None]
        self.converted(e, dest, steps)

    def converted(self, e: ast.expr, dest: Place, steps: list[OptT | UnionT | DynT]) -> None:
        if not steps and e in self.prog.rewrites:
            self.rewritten(self.prog.rewrites[e], dest)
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
        place = self.place(e)
        op = moved(place, self.prog.types[e], span_of(e))
        self.push(Assign(dest, Use(op), span_of(e)))

    def type_named(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Attribute) and e.attr == "__name__"

    def into_type_name(self, e: ast.Attribute, dest: Place) -> None:
        assert isinstance(e.value, ast.Call)
        arg = e.value.args[0]
        if self.prog.types[arg] == NONE:
            self.push(Assign(dest, Use(Constant("NoneType", STR)), span_of(e)))
            return
        self.name_of(self.address(arg), self.prog.types[arg], dest, span_of(e))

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
            self.push(Assign(dest, Use(Constant(class_name(t), STR)), where))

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
        else:
            self.into_Name(e, dest)

    def into_Subscript(self, e: ast.Subscript, dest: Place) -> None:
        if e in self.prog.tuple_slices:
            self.tuple_slice_into(e, dest)
            return
        if e not in self.prog.fresh_subscripts:
            self.into_Name(e, dest)
            return
        call = self.next_call()
        t = self.prog.types[e.value]
        seq = self.temp(t, e.value, RefKind.SHARED)
        self.borrow_into(e.value, seq, call)
        part = e.slice
        if isinstance(part, ast.Slice) and part.step is not None:
            name = Intrinsic.STR_STEP if t in TEXTS else Intrinsic.LIST_STEP
            self.emit_call(name, [Copy(Place(seq)), *self.slice_operands(part)], dest, call, span_of(e))
        elif isinstance(part, ast.Slice):
            lower = Constant(0, INT) if part.lower is None else self.value(part.lower)
            upper = Constant(INT_MAX, INT) if part.upper is None else self.value(part.upper)
            name = Intrinsic.STR_SLICE if t in TEXTS else Intrinsic.LIST_SLICE
            self.emit_call(name, [Copy(Place(seq)), lower, upper], dest, call, span_of(e))
        else:
            self.emit_call(Intrinsic.STR_INDEX, [Copy(Place(seq)), self.value(part)], dest, call, span_of(e))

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
        left = self.operand(e.left)
        right = self.operand(e.right)
        types = (self.read_type(e.left), self.read_type(e.right))
        if isinstance(e.op, ast.Mult) and any(t in TEXTS or isinstance(t, ListT) for t in types):
            seq_first = types[1] == INT
            self.emit_call(Intrinsic.REPEAT, [left, right] if seq_first else [right, left], dest, None, span_of(e))
        elif types[0] in TEXTS or isinstance(types[0], ListT | TupleT):
            self.emit_call(concatenation(types[0]), [left, right], dest, None, span_of(e))
        elif isinstance(types[0], SetT):
            self.emit_call(SET_OPERATORS[type(e.op)][0], [left, right], dest, None, span_of(e))
        elif isinstance(types[0], DictT):
            merge = Intrinsic.DICT_MERGE if self.prog.uses[e.left] is Mode.OWN else Intrinsic.DICT_UNION
            self.emit_call(merge, [left, right], dest, None, span_of(e))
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
        previous = [self.operand(e.left)]
        previous_type = [self.read_type(e.left)]

        def link(op: ast.cmpop, part: ast.expr) -> Callable[[], None]:
            def run() -> None:
                right = self.operand(part)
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

    def compare_into(
        self, name: str, operands: tuple[Operand, Operand], types: tuple[Type, Type], dest: Place, e: ast.Compare
    ) -> None:
        left, right = operands
        where = span_of(e)
        if name in ("Eq", "NotEq") and runs_user_code(self.prog.funcs, self.prog.classes, types[1], ("__eq__",)):
            equal = Place(self.temp(BOOL, e))
            self.emit_call(Intrinsic.VALUE_EQ, [left, right], equal, None, where)
            self.push(Assign(dest, Use(Copy(equal)) if name == "Eq" else UnaryOp("Not", Copy(equal), e.lineno), where))
            return
        if name in ("In", "NotIn") and types == (INT, BYTES):
            self.assert_holds(Fits("Byte", (left,)), e, "byte must be in range(0, 256)", where, "ValueError")
        self.push(Assign(dest, BinaryOp(name, left, right, e.lineno), where))

    def into_UnaryOp(self, e: ast.UnaryOp, dest: Place) -> None:
        operand = self.test(e.operand) if isinstance(e.op, ast.Not) else self.operand(e.operand)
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
        if self.built_apart(e, target, dest):
            return
        assert not isinstance(target, InstanceOf)
        call = self.next_call()
        receiver = [e.func.value] if isinstance(e.func, ast.Attribute) and e in self.prog.receivers else []
        args = [*receiver, *self.prog.arguments.get(e, e.args)]
        evaluated = self.detached_from(receiver[0], args[1:]) if receiver and target in IN_PLACE else {}
        written = [a for a in [*receiver, *call_args(e)] if a in args]
        order = [*written, *(a for a in args if a not in written)]
        for a in order[::-1] if e in self.prog.reflected else order:
            evaluated[a] = evaluated.get(a) or self.operand(a, call)
        ops = [evaluated[a] for a in args]
        if isinstance(target, ClassT | SetT | NamedT):
            assert dest is not None
            self.push(Assign(dest, Aggregate(target, tuple(ops)), span_of(e)))
            return
        if isinstance(target, EnumT):
            self.emit_call(Intrinsic.ENUM_OF, ops, dest, call, span_of(e))
            return
        conversion = CONVERSIONS.get((target, *(self.read_type(a) for a in args)))
        if conversion is not None and conversion.guard is not None:
            self.guard_int(conversion.guard, tuple(ops), e, span_of(e))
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
            if dest is not None:
                self.instance_test(e, target, dest)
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
                self.terminate(Unreachable())
                self.current = self.new_block()
            elif dest is not None and self.ty(default[0]) == NONE:
                self.push(Assign(dest, Aggregate(t, ()), where))
            elif dest is not None:
                self.push(Assign(dest, Use(self.value(default[0])), where))

        self.diamond(Copy(Place(more)), taken, ended, where)

    def instance_test(self, e: ast.Call, target: InstanceOf, dest: Place) -> None:
        where = span_of(e)
        if target.always and not target.optional:
            self.push(Assign(dest, Use(Constant(True, BOOL)), where))
            return
        tested = self.address(e.args[0])
        if not target.optional:
            self.push(Assign(dest, class_test(tested, target, e.lineno), where))
            return
        has = Copy(tested.project(Field("has")))
        self.push(Assign(dest, Use(has), where))
        if not target.always:
            test = class_test(tested.project(Field("val")), target, e.lineno)
            self.diamond(has, lambda: self.push(Assign(dest, test, where)), lambda: None, where)

    def hide(self, name: str, source: ast.expr) -> None:
        local = self.vars[name]
        self.push(Drop(Place(local), span_of(source)))
        if self.prog.uses[source] is Mode.OWN:
            self.into(source, Place(local))
        else:
            self.emit_call(Intrinsic.COPY, [self.operand(source)], Place(local), None, span_of(source))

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

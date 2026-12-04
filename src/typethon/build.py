import ast
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import partial

from typethon.check import root_name
from typethon.mir import (
    Aggregate,
    Assert,
    Assign,
    BasicBlock,
    BinaryOp,
    BlockId,
    Body,
    Call,
    Constant,
    Copy,
    Deref,
    Drop,
    Field,
    Goto,
    Index,
    Len,
    Local,
    LocalDecl,
    MissingReturn,
    Move,
    Operand,
    Place,
    Ref,
    RefKind,
    Return,
    Span,
    SwitchInt,
    UnaryOp,
    Use,
)
from typethon.program import Collect, Func, Program, Var
from typethon.syntax import call_args, compares_identity, print_keywords
from typethon.types import BOOL, INT, NONE, STR, ClassT, DictT, Kind, ListT, Mode, OptT, TupleT, Type, is_copy

MEMBER = (ast.Name, ast.Attribute, ast.Subscript)


def span(node: ast.AST) -> Span:
    return (getattr(node, "lineno", 0), getattr(node, "col_offset", -1) + 1)


def container_kind(t: Type) -> str:
    if isinstance(t, DictT):
        return "dict"
    if isinstance(t, ListT):
        return "list"
    return "tuple" if isinstance(t, TupleT) else "str"


def tuple_targets(s: ast.Assign | ast.AnnAssign) -> tuple[list[ast.expr], ast.expr]:
    assert isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Tuple)
    return s.targets[0].elts, s.value


def moved(place: Place, t: Type) -> Operand:
    return Copy(place) if is_copy(t) else Move(place)


def reads_target(s: ast.AugAssign) -> bool:
    return isinstance(s.value, MEMBER) and root_name(s.value) == root_name(s.target)


def concat_name(t: Type) -> str:
    return "tuple_concat" if isinstance(t, TupleT) else "concat"


def op_name(op: ast.AST) -> str:
    return type(op).__name__


@dataclass
class Loop:
    continues: list[BlockId] = field(default_factory=list)
    breaks: list[BlockId] = field(default_factory=list)


class Builder:
    def __init__(self, prog: Program, func: Func) -> None:
        self.prog = prog
        self.func = func
        self.locals = [LocalDecl(func.ret, Kind.RETURN)]
        self.vars: dict[str, Local] = {}
        for name, var in func.vars.items():
            self.vars[name] = len(self.locals)
            self.locals.append(self.declare(name, var))
        self.blocks = [BasicBlock()]
        self.current: BlockId = 0
        self.scope: list[Local] = []
        self.loops: list[Loop] = []
        self.returns: list[BlockId] = []
        self.calls = 0
        self.joins: dict[str, tuple[Operand, Local]] = {}

    def declare(self, name: str, var: Var) -> LocalDecl:
        kind = var.kind
        ref = None
        if var.kind is Kind.INOUT or (var.kind in (Kind.LOOP, Kind.BORROW) and name in self.func.mutable_borrows):
            ref = RefKind.MUT
        elif var.kind in (Kind.LOOP, Kind.BORROW) or (var.kind is Kind.READ and not is_copy(var.type)):
            ref = RefKind.SHARED
        return LocalDecl(var.type, kind, name, ref)

    def run(self) -> Body:
        node = self.func.node
        self.block(node.body)
        if self.func.ret == NONE:
            self.returns.append(self.current)
        else:
            self.terminate(MissingReturn(span(node)))
        self.current = self.jump_to_new(self.returns)
        for local, decl in enumerate(self.locals):
            if local and decl.owns_heap:
                self.push(Drop(Place(local), span(node)))
        self.terminate(Return())
        return Body(self.func.name, self.locals, len(self.func.params), self.blocks, span(node))

    def push(self, stmt: Assign | Drop) -> None:
        self.blocks[self.current].statements.append(stmt)

    def terminate(self, term: Goto | SwitchInt | Call | Assert | Return | MissingReturn) -> None:
        self.blocks[self.current].terminator = term

    def new_block(self) -> BlockId:
        self.blocks.append(BasicBlock())
        return len(self.blocks) - 1

    def jump_to_new(self, sources: list[BlockId]) -> BlockId:
        target = self.new_block()
        for b in sources:
            self.blocks[b].terminator = Goto(target)
        return target

    def next_call(self) -> int:
        self.calls += 1
        return self.calls

    def temp(self, ty: Type, ref: RefKind | None = None, kind: Kind = Kind.TEMP) -> Local:
        self.locals.append(LocalDecl(ty, kind, None, ref))
        return len(self.locals) - 1

    def overwrite(self, dest: Place, op: Operand, t: Type, where: Span) -> None:
        if not is_copy(t):
            self.push(Drop(dest, where))
        self.push(Assign(dest, Use(op), where))

    def end_statement(self, node: ast.AST) -> None:
        for local in self.scope:
            self.push(Drop(Place(local), span(node)))
        self.scope = []

    def block(self, body: list[ast.stmt]) -> None:
        for s in body:
            getattr(self, f"stmt_{type(s).__name__}")(s)

    def stmt_Assign(self, s: ast.Assign | ast.AnnAssign) -> None:
        target = s.targets[0] if isinstance(s, ast.Assign) else s.target
        assert s.value is not None
        if s in self.prog.swaps:
            self.swap(s)
            return
        if s in self.prog.unpacks:
            self.unpack(s)
            return
        t = self.prog.types[s.value]
        if isinstance(target, ast.Name) and self.locals[self.vars[target.id]].kind is Kind.BORROW:
            ref = self.locals[self.vars[target.id]].ref or RefKind.SHARED
            self.push(Assign(Place(self.vars[target.id]), Ref(self.place(s.value), ref), span(target)))
            self.end_statement(s)
            return
        if isinstance(target, ast.Subscript) and isinstance(self.prog.types[target.value], DictT):
            self.dict_set(target, s.value)
            return
        op = self.value(s.value)
        self.overwrite(self.place(target), op, t, span(target))
        self.end_statement(s)

    stmt_AnnAssign = stmt_Assign

    def dict_set(self, target: ast.Subscript, value: ast.expr) -> None:
        call = self.next_call()
        op = self.value(value)
        d = self.prog.types[target.value]
        table = self.ref_to(self.place(target.value), d, RefKind.MUT, call, span(target))
        key = self.operand(target.slice, call)
        self.emit_call(("builtin", "dict_set"), [table, key, op], None, call, span(target))
        self.end_statement(target)

    def stmt_Delete(self, s: ast.Delete) -> None:
        target = s.targets[0]
        assert isinstance(target, ast.Subscript)
        call = self.next_call()
        ops = [self.operand(target.value, call), self.operand(target.slice, call)]
        removed = self.temp(self.prog.types[target])
        name = "list_del" if isinstance(self.prog.types[target.value], ListT) else "dict_pop"
        self.emit_call(("method", name), ops, Place(removed), call, span(s))
        if self.locals[removed].owns_heap:
            self.push(Drop(Place(removed), span(s)))
        self.end_statement(s)

    def swap(self, s: ast.Assign | ast.AnnAssign) -> None:
        (left, right), _ = tuple_targets(s)
        t = self.prog.types[left]
        a, b = self.place(left), self.place(right)
        call = self.next_call()
        ends = (a.projection[-1:], b.projection[-1:])
        if (
            a.local == b.local
            and a.projection[:-1] == b.projection[:-1]
            and all(isinstance(end[0], Index) for end in ends if end)
            and all(ends)
        ):
            i, j = (end[0] for end in ends)
            assert isinstance(i, Index) and isinstance(j, Index)
            items = self.ref_to(Place(a.local, a.projection[:-1]), ListT(t), RefKind.MUT, call, span(left))
            args = [items, Copy(Place(i.local)), Copy(Place(j.local))]
            self.emit_call(("builtin", "list_swap"), args, None, call, span(s))
        else:
            args = [self.ref_to(a, t, RefKind.MUT, call, span(left)), self.ref_to(b, t, RefKind.MUT, call, span(right))]
            self.emit_call(("builtin", "swap"), args, None, call, span(s))
        self.end_statement(s)

    def unpack(self, s: ast.Assign | ast.AnnAssign) -> None:
        names, value = tuple_targets(s)
        whole = self.temp(self.prog.types[value])
        self.into(value, Place(whole))
        for j, name in enumerate(names):
            t = self.prog.types[name]
            dest = self.place(name)
            part = Place(whole, (Field(str(j)),))
            self.overwrite(dest, moved(part, t), t, span(name))
        self.end_statement(s)

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        t = self.prog.types[s.target]
        dest = self.place(s.target)
        where = span(s.target)
        if is_copy(t):
            old = self.temp(t)
            self.push(Assign(Place(old), Use(Copy(dest)), where))
            v = self.operand(s.value)
            self.push(Assign(dest, BinaryOp(op_name(s.op), Copy(Place(old)), v, s.lineno), where))
        elif isinstance(s.op, ast.Add) and (isinstance(t, ListT) or t == STR):
            v = self.detached(s.value, where) if reads_target(s) else self.operand(s.value)
            target = self.ref_to(dest, t, RefKind.MUT, None, where)
            self.emit_call(("builtin", "extend"), [target, v], None, None, where)
        else:
            v = self.operand(s.value)
            joined = self.temp(t)
            left = self.ref_to(dest, t, RefKind.SHARED, None, where)
            name = "repeat" if isinstance(s.op, ast.Mult) else concat_name(t)
            self.emit_call(("builtin", name), [left, v], Place(joined), None, where)
            self.push(Drop(dest, where))
            self.push(Assign(dest, Use(Move(Place(joined))), where))
        self.end_statement(s)

    def detached(self, e: ast.expr, where: Span) -> Operand:
        t = self.ty(e)
        tmp = self.temp(t)
        self.emit_call(("builtin", "deepcopy"), [self.operand(e)], Place(tmp), None, where)
        self.scope.append(tmp)
        return self.ref_to(Place(tmp), t, RefKind.SHARED, None, where)

    def stmt_Expr(self, s: ast.Expr) -> None:
        t = self.prog.types[s.value]
        if t == NONE:
            assert isinstance(s.value, ast.Call)
            self.call_expr(s.value, None)
        else:
            self.temp_place(s.value)
        self.end_statement(s)

    def stmt_If(self, s: ast.If) -> None:
        cond = self.condition(s)
        self.diamond(cond, lambda: self.block(s.body), lambda: self.block(s.orelse))

    def condition(self, s: ast.If | ast.While | ast.Assert) -> Operand:
        cond = self.test(s.test)
        self.end_statement(s)
        return cond

    def stmt_Assert(self, s: ast.Assert) -> None:
        cond = self.condition(s)
        if s.msg is None:
            target = self.new_block()
            self.terminate(Assert(cond, f"assertion failed: {ast.unparse(s.test)}", target, span(s)))
            self.current = target
            return
        message = s.msg

        def fail() -> None:
            self.emit_call(("builtin", "assert_fail"), [self.value(message)], None, None, span(s))
            self.end_statement(s)

        self.diamond(cond, lambda: None, fail)

    def diamond(self, cond: Operand, then_arm: Callable[[], None], else_arm: Callable[[], None]) -> None:
        head = self.current
        then = self.current = self.new_block()
        then_arm()
        then_end = self.current
        orelse = self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(cond, then, orelse)
        else_arm()
        self.current = self.jump_to_new([then_end, self.current])

    def stmt_While(self, s: ast.While) -> None:
        header = self.jump_to_new([self.current])
        self.current = header
        cond = self.condition(s)
        self.loop_body(s, cond, header, lambda: None)

    def loop_body(
        self,
        s: ast.For | ast.While,
        cond: Operand,
        latch_target: BlockId,
        enter: Callable[[], None],
        step: tuple[Local, Operand] | None = None,
    ) -> None:
        head = self.current
        loop = Loop()
        self.loops.append(loop)
        start = self.current = self.new_block()
        enter()
        self.block(s.body)
        self.loops.pop()
        self.current = self.jump_to_new([self.current, *loop.continues])
        if step is not None:
            counter, amount = step
            self.push(Assign(Place(counter), BinaryOp("Add", Copy(Place(counter)), amount, 0), (0, 0)))
        self.terminate(Goto(latch_target))
        exit_block = self.new_block()
        endless = isinstance(cond, Constant) and cond.value is True
        self.blocks[head].terminator = Goto(start) if endless else SwitchInt(cond, start, exit_block)
        self.current = exit_block
        if s.orelse:
            self.block(s.orelse)
            self.current = self.jump_to_new([self.current])
        for b in loop.breaks:
            self.blocks[b].terminator = Goto(self.current)

    def stmt_For(self, s: ast.For) -> None:
        how = self.prog.tuple_loops.get(s)
        if how == "enumerate":
            self.enumerate_loop(s)
        elif how is not None:
            self.tuple_loop(s, how)
        elif s in self.prog.range_loops:
            self.range_loop(s)
        elif s in self.prog.dict_loops:
            self.list_loop(s)
        elif self.prog.types[self.loop_source(s)] == STR:
            self.str_loop(s)
        else:
            self.list_loop(s)

    def loop_source(self, s: ast.For) -> ast.expr:
        if s in self.prog.reversed_loops:
            assert isinstance(s.iter, ast.Call)
            return s.iter.args[0]
        return s.iter

    def position(self, s: ast.For, counter: Local, length: Callable[[], Operand]) -> Local:
        if s not in self.prog.reversed_loops:
            return counter
        index = self.temp(INT)
        self.push(Assign(Place(index), BinaryOp("Sub", length(), Constant(1, INT), 0), (0, 0)))
        self.push(Assign(Place(index), BinaryOp("Sub", Copy(Place(index)), Copy(Place(counter)), 0), (0, 0)))
        return index

    def range_loop(self, s: ast.For) -> None:
        it = self.loop_source(s)
        assert isinstance(it, ast.Call) and isinstance(s.target, ast.Name)
        ops = [self.value(a) for a in it.args]
        start: Operand = Constant(0, INT)
        step: Operand = Constant(1, INT)
        if len(ops) == 1:
            (stop,) = ops
        elif len(ops) == 2:
            start, stop = ops
        else:
            start, stop, step = ops
            ok = self.temp(BOOL)
            self.push(Assign(Place(ok), BinaryOp("NotEq", step, Constant(0, INT), s.lineno), span(s)))
            target = self.new_block()
            self.terminate(Assert(Copy(Place(ok)), "range() step must not be zero", target, span(s)))
            self.current = target
        self.end_statement(s)
        if len(ops) == 3 or s in self.prog.reversed_loops:
            self.stepped_range(s, start, stop, step)
            return
        target = self.var_place(s.target.id)

        def enter(counter: Local) -> None:
            self.push(Assign(target, Use(Copy(Place(counter))), span(s.target)))

        self.counted_loop(s, start, lambda: stop, enter, True)

    def counted_loop(
        self,
        s: ast.For,
        start: Operand,
        bound: Callable[[], Operand],
        enter: Callable[[Local], None],
        stepped: bool,
    ) -> None:
        counter = self.temp(INT)
        self.push(Assign(Place(counter), Use(start), (0, 0)))
        header = self.current = self.jump_to_new([self.current])
        below = self.temp(BOOL)
        self.push(Assign(Place(below), BinaryOp("Lt", Copy(Place(counter)), bound(), 0), (0, 0)))
        step = (counter, Constant(1, INT)) if stepped else None
        self.loop_body(s, Copy(Place(below)), header, lambda: enter(counter), step)

    def stepped_range(self, s: ast.For, start: Operand, stop: Operand, step: Operand) -> None:
        assert isinstance(s.target, ast.Name)
        count = self.temp(INT)
        self.emit_call(("builtin", "range_len"), [start, stop, step], Place(count), None, span(s))
        target = self.var_place(s.target.id)

        def enter(k: Local) -> None:
            at = self.position(s, k, lambda: Copy(Place(count)))
            self.emit_call(("builtin", "range_at"), [start, step, Copy(Place(at))], target, None, span(s.target))

        self.counted_loop(s, Constant(0, INT), lambda: Copy(Place(count)), enter, True)

    def element_ref(self, local: Local, element: Place, where: Span) -> None:
        kind = self.locals[local].ref
        assert kind is not None
        self.push(Assign(Place(local), Ref(element, kind), where))

    def item_at(self, s: ast.For, items: Local, counter: Local) -> Place:
        index = self.position(s, counter, lambda: self.length_of(items))
        return Place(items, (Deref(), Index(index, s.lineno)))

    def next_char(self, char: Place, text: Local, offset: Local, where: Span) -> None:
        cursor = self.ref_to(Place(offset), INT, RefKind.MUT, None, where)
        self.push(Drop(char, where))
        self.emit_call(("builtin", "str_next"), [Copy(Place(text)), cursor], char, None, where)

    def list_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        elem = self.vars[s.target.id]
        kind = self.locals[elem].ref
        assert kind is not None
        view = self.prog.dict_loops.get(s)
        iterable = self.loop_source(s)
        if view is not None and isinstance(iterable, ast.Call):
            assert isinstance(iterable.func, ast.Attribute)
            iterable = iterable.func.value

        def enter(items: list[Local], counter: Local) -> None:
            self.element_ref(elem, self.item_at(s, items[0], counter), span(s.target))

        self.sequence_loop(s, [(iterable, view, kind)], enter, True)

    def str_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        char = self.var_place(s.target.id)

        def enter(items: list[Local], offset: Local) -> None:
            self.next_char(char, items[0], offset, span(s.target))

        self.sequence_loop(s, [(s.iter, None, RefKind.SHARED)], enter, False)

    def loop_names(self, s: ast.For) -> list[Local]:
        assert isinstance(s.target, ast.Tuple)
        return [self.vars[n.id] for n in s.target.elts if isinstance(n, ast.Name)]

    def enumerate_loop(self, s: ast.For) -> None:
        assert isinstance(s.iter, ast.Call)
        first, second = self.loop_names(s)
        args = call_args(s.iter)
        where = span(s.target)
        number = self.temp(INT)
        self.push(Assign(Place(number), Use(self.value(args[1]) if len(args) == 2 else Constant(0, INT)), where))

        def count() -> None:
            self.push(Assign(Place(first), Use(Copy(Place(number))), where))
            self.push(Assign(Place(number), BinaryOp("Add", Copy(Place(number)), Constant(1, INT), 0), where))

        def enter_text(items: list[Local], offset: Local) -> None:
            count()
            self.next_char(Place(second), items[0], offset, where)

        def enter_list(items: list[Local], counter: Local) -> None:
            count()
            self.element_ref(second, self.item_at(s, items[0], counter), where)

        text = self.prog.types[args[0]] == STR
        kind = self.locals[second].ref or RefKind.SHARED
        self.sequence_loop(s, [(args[0], None, kind)], enter_text if text else enter_list, not text)

    def tuple_loop(self, s: ast.For, how: str) -> None:
        names = self.loop_names(s)
        kinds = [self.locals[n].ref for n in names]
        sources = self.tuple_sources(self.loop_source(s), how, kinds)

        def enter(items: list[Local], counter: Local) -> None:
            for j, local in enumerate(names):
                element = self.item_at(s, items[0 if how == "list" else j], counter)
                if how == "list":
                    element = element.project(Field(str(j)))
                self.element_ref(local, element, span(s.target))

        self.sequence_loop(s, sources, enter, True)

    def tuple_sources(
        self, it: ast.expr, how: str, kinds: list[RefKind | None]
    ) -> list[tuple[ast.expr, str | None, RefKind]]:
        if how == "items":
            assert isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute)
            d = it.func.value
            return [(d, "keys", RefKind.SHARED), (d, "vals", kinds[-1] or RefKind.SHARED)]
        if how == "zip":
            assert isinstance(it, ast.Call)
            return [(a, None, k or RefKind.SHARED) for a, k in zip(it.args, kinds, strict=True)]
        return [(it, None, RefKind.MUT if RefKind.MUT in kinds else RefKind.SHARED)]

    def length_of(self, items: Local) -> Operand:
        length = self.temp(INT)
        self.push(Assign(Place(length), Len(Place(items, (Deref(),))), (0, 0)))
        return Copy(Place(length))

    def sequence_loop(
        self,
        s: ast.For,
        sources: list[tuple[ast.expr, str | None, RefKind]],
        enter: Callable[[list[Local], Local], None],
        stepped: bool,
    ) -> None:
        outer, self.scope = self.scope, []
        places = {iterable: self.address(iterable) for iterable, _, _ in sources}
        owned, self.scope = self.scope, outer
        items: list[Local] = []
        heads: dict[ast.expr, Local] = {}
        for iterable, view, kind in sources:
            place, ty = places[iterable], self.prog.types[iterable]
            if view is not None:
                assert isinstance(ty, DictT)
                place, ty = place.project(Field(view)), ListT(ty.key if view == "keys" else ty.value)
            items.append(self.temp(ty, kind, Kind.ITER))
            self.push(Assign(Place(items[-1]), Ref(place, kind), span(iterable)))
            heads.setdefault(iterable, items[-1])
        self.end_statement(s)
        first, *others = heads.values()

        def bound() -> Operand:
            length = self.length_of(first)
            for other in others:
                shorter = self.temp(INT)
                self.emit_call(("builtin", "min"), [length, self.length_of(other)], Place(shorter), None, span(s))
                length = Copy(Place(shorter))
            return length

        self.counted_loop(s, Constant(0, INT), bound, lambda counter: enter(items, counter), stepped)
        for local in owned:
            self.push(Drop(Place(local), span(s)))

    def stmt_Return(self, s: ast.Return) -> None:
        if s.value is not None:
            self.push(Assign(Place(0), Use(self.value(s.value)), span(s)))
        self.end_statement(s)
        self.returns.append(self.current)
        self.current = self.new_block()

    def stmt_Break(self, s: ast.Break) -> None:
        self.loops[-1].breaks.append(self.current)
        self.current = self.new_block()

    def stmt_Continue(self, s: ast.Continue) -> None:
        self.loops[-1].continues.append(self.current)
        self.current = self.new_block()

    def stmt_Pass(self, s: ast.Pass) -> None:
        pass

    def is_place(self, e: ast.expr) -> bool:
        return isinstance(e, MEMBER) and e not in self.prog.fresh_subscripts

    def var_place(self, name: str) -> Place:
        local = self.vars[name]
        return Place(local, (Deref(),)) if self.locals[local].ref else Place(local)

    def ty(self, e: ast.expr) -> Type:
        return self.prog.wraps.get(e) or self.prog.types[e]

    def place(self, e: ast.expr) -> Place:
        if isinstance(e, ast.Name) and e in self.prog.unwrapped:
            return self.var_place(e.id).project(Field("val"))
        if isinstance(e, ast.Name):
            return self.var_place(e.id)
        assert isinstance(e, ast.Attribute | ast.Subscript)
        base = self.address(e.value)
        if isinstance(e, ast.Attribute):
            return base.project(Field(e.attr))
        d = self.prog.types[e.value]
        if isinstance(d, TupleT):
            return base.project(Field(str(self.tuple_index(e.slice, len(d.elems)))))
        index = self.temp(INT)
        if isinstance(d, DictT):
            call = self.next_call()
            table = self.ref_to(base, d, RefKind.SHARED, call, span(e))
            key = self.operand(e.slice, call)
            self.emit_call(("builtin", "dict_index"), [table, key], Place(index), call, span(e))
            return base.project(Field("vals")).project(Index(index, e.lineno))
        self.into(e.slice, Place(index))
        return base.project(Index(index, e.lineno))

    def address(self, e: ast.expr) -> Place:
        return self.place(e) if self.is_place(e) else self.temp_place(e)

    def temp_place(self, e: ast.expr) -> Place:
        tmp = self.temp(self.ty(e))
        self.into(e, Place(tmp))
        if self.locals[tmp].owns_heap:
            self.scope.append(tmp)
        return Place(tmp)

    def operand(self, e: ast.expr, call: int | None = None) -> Operand:
        use = self.prog.uses[e]
        t = self.prog.types[e]
        if use is Mode.INOUT:
            return self.ref_to(self.place(e), t, RefKind.MUT, call, span(e))
        if use is Mode.READ and not is_copy(t):
            ref = self.temp(t, RefKind.SHARED)
            self.borrow_into(e, ref, call)
            return Copy(Place(ref))
        return self.value(e)

    def value(self, e: ast.expr) -> Operand:
        t = self.ty(e)
        if isinstance(e, ast.Constant) and e not in self.prog.wraps and e.value is not None:
            return Constant(e.value, t)
        tmp = self.temp(t)
        self.into(e, Place(tmp))
        return moved(Place(tmp), t)

    def test(self, e: ast.expr) -> Operand:
        if e not in self.prog.truthy:
            return self.value(e)
        flag = self.temp(BOOL)
        self.emit_call(("builtin", "nonempty"), [self.operand(e)], Place(flag), None, span(e))
        return Copy(Place(flag))

    def ref_to(self, place: Place, t: Type, kind: RefKind, call: int | None, where: Span) -> Operand:
        ref = self.temp(t, kind)
        self.locals[ref].source = self.locals[place.local].source or self.locals[place.local].name or ""
        self.push(Assign(Place(ref), Ref(place, kind, call), where))
        return Copy(Place(ref))

    def borrow_into(self, e: ast.expr, ref: Local, call: int | None) -> None:
        if isinstance(e, ast.IfExp):
            self.branches(e, lambda branch: self.borrow_into(branch, ref, call))
            return
        source = self.address(e)
        self.locals[ref].source = ast.unparse(e)
        self.push(Assign(Place(ref), Ref(source, RefKind.SHARED, call), span(e)))

    def branches(self, e: ast.IfExp, build_branch: Callable[[ast.expr], None]) -> None:
        cond = self.test(e.test)
        self.diamond(cond, lambda: build_branch(e.body), lambda: build_branch(e.orelse))

    def into(self, e: ast.expr, dest: Place) -> None:
        decl = self.locals[dest.local]
        if not dest.projection and decl.kind is Kind.TEMP and not decl.source:
            decl.source = ast.unparse(e)
        wrap = self.prog.wraps.get(e)
        if wrap is None:
            getattr(self, f"into_{type(e).__name__}")(e, dest)
            return
        inner = self.temp(wrap.inner)
        getattr(self, f"into_{type(e).__name__}")(e, Place(inner))
        op = moved(Place(inner), wrap.inner)
        self.push(Assign(dest, Aggregate(wrap, (op,)), span(e)))

    def into_Constant(self, e: ast.Constant, dest: Place) -> None:
        t = self.prog.types[e]
        if e.value is None:
            self.push(Assign(dest, Aggregate(t, ()), span(e)))
            return
        self.push(Assign(dest, Use(Constant(e.value, t)), span(e)))

    def into_Name(self, e: ast.expr, dest: Place) -> None:
        place = self.place(e)
        op = moved(place, self.prog.types[e])
        self.push(Assign(dest, Use(op), span(e)))

    into_Attribute = into_Name

    def into_Subscript(self, e: ast.Subscript, dest: Place) -> None:
        if e not in self.prog.fresh_subscripts:
            self.into_Name(e, dest)
            return
        call = self.next_call()
        t = self.prog.types[e.value]
        seq = self.temp(t, RefKind.SHARED)
        self.borrow_into(e.value, seq, call)
        part = e.slice
        if isinstance(part, ast.Slice):
            lower = Constant(0, INT) if part.lower is None else self.value(part.lower)
            upper = Constant(2**63 - 1, INT) if part.upper is None else self.value(part.upper)
            name = "str_slice" if t == STR else "list_slice"
            self.emit_call(("builtin", name), [Copy(Place(seq)), lower, upper], dest, call, span(e))
        else:
            self.emit_call(("builtin", "str_index"), [Copy(Place(seq)), self.value(part)], dest, call, span(e))

    def into_BinOp(self, e: ast.BinOp, dest: Place) -> None:
        left = self.operand(e.left)
        right = self.operand(e.right)
        types = (self.prog.types[e.left], self.prog.types[e.right])
        if isinstance(e.op, ast.Mult) and any(t == STR or isinstance(t, ListT) for t in types):
            seq_first = types[1] == INT
            self.emit_call(("builtin", "repeat"), [left, right] if seq_first else [right, left], dest, None, span(e))
        elif types[0] == STR or isinstance(types[0], ListT | TupleT):
            self.emit_call(("builtin", concat_name(types[0])), [left, right], dest, None, span(e))
        else:
            self.push(Assign(dest, BinaryOp(op_name(e.op), left, right, e.lineno), span(e)))

    def into_Compare(self, e: ast.Compare, dest: Place) -> None:
        if compares_identity(e):
            base = self.address(e.left)
            has = Copy(base.project(Field("has")))
            rv = Use(has) if isinstance(e.ops[0], ast.IsNot) else UnaryOp("Not", has)
            self.push(Assign(dest, rv, span(e)))
            return
        previous = [self.operand(e.left)]

        def link(op: ast.cmpop, part: ast.expr) -> Callable[[], None]:
            def run() -> None:
                right = self.operand(part)
                self.compare_into(op_name(op), (previous[0], right), self.prog.types[part], dest, e)
                previous[0] = right

            return run

        self.short_circuit([link(op, part) for op, part in zip(e.ops, e.comparators, strict=True)], dest, True)

    def short_circuit(self, parts: Sequence[Callable[[], None]], dest: Place, continue_when: bool) -> None:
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
            self.blocks[head].terminator = SwitchInt(Copy(dest), then, orelse)
        self.blocks[last].terminator = Goto(end)
        self.current = end

    def compare_into(
        self, name: str, operands: tuple[Operand, Operand], right_type: Type, dest: Place, e: ast.Compare
    ) -> None:
        left, right = operands
        if name in ("In", "NotIn"):
            self.emit_call(("builtin", f"{container_kind(right_type)}_{name}"), [right, left], dest, None, span(e))
        elif right_type == STR:
            self.emit_call(("builtin", f"str_{name}"), [left, right], dest, None, span(e))
        elif isinstance(right_type, ListT | TupleT | ClassT | DictT | OptT):
            self.emit_call(("builtin", f"value_{name}"), [left, right], dest, None, span(e))
        else:
            self.push(Assign(dest, BinaryOp(name, left, right, e.lineno), span(e)))

    def into_UnaryOp(self, e: ast.UnaryOp, dest: Place) -> None:
        operand = self.test(e.operand) if isinstance(e.op, ast.Not) else self.operand(e.operand)
        self.push(Assign(dest, UnaryOp(op_name(e.op), operand, e.lineno), span(e)))

    def test_into(self, e: ast.expr, dest: Place) -> None:
        if e in self.prog.truthy:
            self.push(Assign(dest, Use(self.test(e)), span(e)))
        else:
            self.into(e, dest)

    def into_BoolOp(self, e: ast.BoolOp, dest: Place) -> None:
        parts = [partial(self.test_into, v, dest) for v in e.values]
        self.short_circuit(parts, dest, isinstance(e.op, ast.And))

    def into_IfExp(self, e: ast.IfExp, dest: Place) -> None:
        self.branches(e, lambda branch: self.into(branch, dest))

    def into_ListComp(self, e: ast.ListComp | ast.GeneratorExp, dest: Place) -> None:
        name, loop, mode = self.prog.comprehensions[e]
        local = self.vars[name]
        t = self.locals[local].ty
        saved, self.scope = self.scope, []
        start = Aggregate(t, ()) if mode == "list" else Use(Constant("" if mode == "join" else mode == "all", t))
        self.push(Assign(Place(local), start, span(e)))
        self.stmt_For(loop)
        self.scope = saved
        self.push(Assign(dest, Use(moved(Place(local), t)), span(e)))

    into_GeneratorExp = into_ListComp

    def stmt_Collect(self, s: Collect) -> None:
        local = self.vars[s.target]
        if s.mode == "join":
            self.join_item(s, Place(local))
            return
        if s.mode != "list":
            self.found(s, local)
            return
        call = self.next_call()
        value = self.operand(s.value)
        ref = self.ref_to(Place(local), self.locals[local].ty, RefKind.MUT, call, span(s))
        self.emit_call(("method", "append"), [ref, value], None, call, span(s))
        self.end_statement(s)

    def join_items(self, e: ast.Call, dest: Place | None) -> None:
        assert isinstance(e.func, ast.Attribute)
        sep = self.operand(e.func.value)
        flag = self.temp(BOOL)
        self.push(Assign(Place(flag), Use(Constant(True, BOOL)), span(e)))
        generator = e.args[0]
        self.joins[self.prog.comprehensions[generator][0]] = (sep, flag)
        self.into(generator, dest or Place(self.temp(STR)))

    def join_item(self, s: Collect, acc: Place) -> None:
        sep, flag = self.joins[s.target]
        head = self.current
        rest = self.new_block()
        self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(Copy(Place(flag)), rest, self.current)
        self.emit_call(
            ("builtin", "str_push"), [self.ref_to(acc, STR, RefKind.MUT, None, span(s)), sep], None, None, span(s)
        )
        self.terminate(Goto(rest))
        self.current = rest
        self.push(Assign(Place(flag), Use(Constant(False, BOOL)), span(s)))
        call = self.next_call()
        item = self.operand(s.value, call)
        ref = self.ref_to(acc, STR, RefKind.MUT, call, span(s))
        self.emit_call(("builtin", "str_push"), [ref, item], None, call, span(s))
        self.end_statement(s)

    def found(self, s: Collect, local: Local) -> None:
        hit = self.test(s.value)
        if s.mode == "all":
            miss = self.temp(BOOL)
            self.push(Assign(Place(miss), UnaryOp("Not", hit), span(s)))
            hit = Copy(Place(miss))
        self.end_statement(s)
        head = self.current
        then = self.current = self.new_block()
        self.push(Assign(Place(local), Use(Constant(s.mode == "any", BOOL)), span(s)))
        self.loops[-1].breaks.append(then)
        self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(hit, then, self.current)

    def into_JoinedStr(self, e: ast.JoinedStr, dest: Place) -> None:
        pieces: list[Local] = []
        for v in e.values:
            piece = self.temp(STR)
            if isinstance(v, ast.FormattedValue):
                self.emit_call(("format", self.prog.formats[v]), [self.operand(v.value)], Place(piece), None, span(v))
            else:
                assert isinstance(v, ast.Constant)
                self.push(Assign(Place(piece), Use(Constant(v.value, STR)), span(e)))
            pieces.append(piece)
        if not pieces:
            self.push(Assign(dest, Use(Constant("", STR)), span(e)))
            return
        text = pieces[0]
        for piece in pieces[1:]:
            joined = self.temp(STR)
            parts = [self.ref_to(Place(p), STR, RefKind.SHARED, None, span(e)) for p in (text, piece)]
            self.emit_call(("builtin", "concat"), parts, Place(joined), None, span(e))
            self.scope += [text, piece]
            text = joined
        self.push(Assign(dest, Use(Move(Place(text))), span(e)))

    def into_List(self, e: ast.List | ast.Tuple, dest: Place) -> None:
        ops = tuple(self.operand(el) for el in e.elts)
        self.push(Assign(dest, Aggregate(self.prog.types[e], ops), span(e)))

    def tuple_index(self, part: ast.expr, size: int) -> int:
        if isinstance(part, ast.UnaryOp):
            assert isinstance(part.operand, ast.Constant) and isinstance(part.operand.value, int)
            return -part.operand.value % size
        assert isinstance(part, ast.Constant) and isinstance(part.value, int)
        return part.value % size

    into_Tuple = into_List

    def into_Dict(self, e: ast.Dict, dest: Place) -> None:
        ops: list[Operand] = []
        for k, v in zip(e.keys, e.values, strict=True):
            assert k is not None
            ops += [self.operand(k), self.operand(v)]
        self.push(Assign(dest, Aggregate(self.prog.types[e], tuple(ops)), span(e)))

    def into_Call(self, e: ast.Call, dest: Place) -> None:
        self.call_expr(e, dest)

    def call_expr(self, e: ast.Call, dest: Place | None) -> None:
        kind, name = self.prog.calls[e]
        if name == "join_items":
            self.join_items(e, dest)
            return
        call = self.next_call()
        args = (
            [*e.args, *(kw.value for kw in print_keywords(e))]
            if kind == "builtin" and name.startswith("print")
            else list(e.args)
        )
        if kind == "method" or "." in name:
            assert isinstance(e.func, ast.Attribute)
            args.insert(0, e.func.value)
        ops = [self.operand(a, call) for a in args]
        if kind == "ctor":
            assert dest is not None
            self.push(Assign(dest, Aggregate(ClassT(name), tuple(ops)), span(e)))
            return
        self.emit_call((kind, name), ops, dest, call, span(e))

    def emit_call(
        self, callee: tuple[str, str], args: list[Operand], dest: Place | None, call: int | None, where: Span
    ) -> None:
        if call is None:
            call = self.next_call()
        target = self.new_block()
        self.terminate(Call(callee, tuple(args), dest, target, call, where))
        self.current = target


def build(prog: Program) -> list[Body]:
    return [Builder(prog, func).run() for func in prog.funcs.values()]

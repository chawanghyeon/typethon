import ast
from collections.abc import Callable
from dataclasses import dataclass, field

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
    LocalKind,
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
from typethon.types import BOOL, INT, NONE, STR, ClassT, DictT, Kind, ListT, Mode, TupleT, Type, is_copy

VAR_KINDS = {
    Kind.LOCAL: LocalKind.LOCAL,
    Kind.READ: LocalKind.READ,
    Kind.INOUT: LocalKind.INOUT,
    Kind.OWN: LocalKind.OWN,
    Kind.LOOP: LocalKind.LOOP,
    Kind.BORROW: LocalKind.BORROW,
}


MEMBER = (ast.Name, ast.Attribute, ast.Subscript)


def span(node: ast.AST) -> Span:
    return (getattr(node, "lineno", 0), getattr(node, "col_offset", -1) + 1)


def container_kind(t: Type) -> str:
    if isinstance(t, DictT):
        return "dict"
    if isinstance(t, ListT):
        return "list"
    return "tuple" if isinstance(t, TupleT) else "str"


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
        self.locals = [LocalDecl(func.ret, LocalKind.RETURN)]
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
        kind = VAR_KINDS[var.kind]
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

    def temp(self, ty: Type, ref: RefKind | None = None, kind: LocalKind = LocalKind.TEMP) -> Local:
        self.locals.append(LocalDecl(ty, kind, None, ref))
        return len(self.locals) - 1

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
        if isinstance(target, ast.Name) and self.locals[self.vars[target.id]].kind is LocalKind.BORROW:
            ref = self.locals[self.vars[target.id]].ref or RefKind.SHARED
            self.push(Assign(Place(self.vars[target.id]), Ref(self.place(s.value), ref), span(target)))
            self.end_statement(s)
            return
        if isinstance(target, ast.Subscript) and isinstance(self.prog.types[target.value], DictT):
            self.dict_set(target, s.value)
            return
        op = self.value(s.value)
        dest = self.place(target)
        if not is_copy(t):
            self.push(Drop(dest, span(target)))
        self.push(Assign(dest, Use(op), span(target)))
        self.end_statement(s)

    stmt_AnnAssign = stmt_Assign

    def dict_set(self, target: ast.Subscript, value: ast.expr) -> None:
        self.calls += 1
        call = self.calls
        op = self.value(value)
        d = self.prog.types[target.value]
        table = self.ref_to(self.place(target.value), d, RefKind.MUT, call, span(target))
        key = self.operand(target.slice, call)
        self.emit_call(("builtin", "dict_set"), [table, key, op], None, call, span(target))
        self.end_statement(target)

    def stmt_Delete(self, s: ast.Delete) -> None:
        target = s.targets[0]
        assert isinstance(target, ast.Subscript)
        self.calls += 1
        call = self.calls
        ops = [self.operand(target.value, call), self.operand(target.slice, call)]
        removed = self.temp(self.prog.types[target])
        self.emit_call(("method", "dict_pop"), ops, Place(removed), call, span(s))
        if self.locals[removed].owns_heap:
            self.push(Drop(Place(removed), span(s)))
        self.end_statement(s)

    def swap(self, s: ast.Assign | ast.AnnAssign) -> None:
        assert isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Tuple)
        left, right = s.targets[0].elts
        t = self.prog.types[left]
        a, b = self.place(left), self.place(right)
        self.calls += 1
        call = self.calls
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
        assert isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Tuple)
        whole = self.temp(self.prog.types[s.value])
        self.into(s.value, Place(whole))
        for j, name in enumerate(s.targets[0].elts):
            t = self.prog.types[name]
            dest = self.place(name)
            part = Place(whole, (Field(str(j)),))
            if not is_copy(t):
                self.push(Drop(dest, span(name)))
            self.push(Assign(dest, Use(Copy(part) if is_copy(t) else Move(part)), span(name)))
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
        elif isinstance(t, ListT) and isinstance(s.op, ast.Add):
            v = self.operand(s.value)
            target = self.ref_to(dest, t, RefKind.MUT, None, where)
            self.emit_call(("builtin", "extend"), [target, v], None, None, where)
        else:
            v = self.operand(s.value)
            joined = self.temp(t)
            left = self.ref_to(dest, t, RefKind.SHARED, None, where)
            name = "repeat" if isinstance(s.op, ast.Mult) else "concat"
            self.emit_call(("builtin", name), [left, v], Place(joined), None, where)
            self.push(Drop(dest, where))
            self.push(Assign(dest, Use(Move(Place(joined))), where))
        self.end_statement(s)

    def stmt_Expr(self, s: ast.Expr) -> None:
        t = self.prog.types[s.value]
        if t == NONE:
            assert isinstance(s.value, ast.Call)
            self.call_expr(s.value, None)
        else:
            tmp = self.temp(t)
            self.into(s.value, Place(tmp))
            if self.locals[tmp].owns_heap:
                self.scope.append(tmp)
        self.end_statement(s)

    def stmt_If(self, s: ast.If) -> None:
        cond = self.test(s.test)
        self.end_statement(s)
        head = self.current
        then = self.current = self.new_block()
        self.block(s.body)
        then_end = self.current
        orelse = self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(cond, then, orelse)
        self.block(s.orelse)
        self.current = self.jump_to_new([then_end, self.current])

    def stmt_While(self, s: ast.While) -> None:
        header = self.jump_to_new([self.current])
        self.current = header
        cond = self.test(s.test)
        self.end_statement(s)
        self.loop_body(s.body, cond, header, lambda: None)

    def loop_body(
        self,
        body: list[ast.stmt],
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
        self.block(body)
        self.loops.pop()
        self.current = self.jump_to_new([self.current, *loop.continues])
        if step is not None:
            counter, amount = step
            self.push(Assign(Place(counter), BinaryOp("Add", Copy(Place(counter)), amount, 0), (0, 0)))
        self.terminate(Goto(latch_target))
        exit_block = self.new_block()
        endless = isinstance(cond, Constant) and cond.value is True
        self.blocks[head].terminator = Goto(start) if endless else SwitchInt(cond, start, exit_block)
        for b in loop.breaks:
            self.blocks[b].terminator = Goto(exit_block)
        self.current = exit_block

    def stmt_For(self, s: ast.For) -> None:
        if s in self.prog.tuple_loops:
            self.tuple_loop(s)
        elif s in self.prog.range_loops:
            self.range_loop(s)
        elif s in self.prog.dict_loops:
            self.list_loop(s)
        elif self.prog.types[s.iter] == STR:
            self.str_loop(s)
        else:
            self.list_loop(s)

    def range_loop(self, s: ast.For) -> None:
        assert isinstance(s.iter, ast.Call) and isinstance(s.target, ast.Name)
        ops = [self.value(a) for a in s.iter.args]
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
        if len(ops) == 3:
            self.stepped_range(s, start, stop, step)
            return
        counter = self.temp(INT)
        self.push(Assign(Place(counter), Use(start), span(s)))
        header = self.current = self.jump_to_new([self.current])
        below = self.temp(BOOL)
        self.push(Assign(Place(below), BinaryOp("Lt", Copy(Place(counter)), stop, 0), (0, 0)))
        enter = Assign(self.var_place(s.target.id), Use(Copy(Place(counter))), span(s.target))
        self.loop_body(s.body, Copy(Place(below)), header, lambda: self.push(enter), (counter, Constant(1, INT)))

    def stepped_range(self, s: ast.For, start: Operand, stop: Operand, step: Operand) -> None:
        assert isinstance(s.target, ast.Name)
        count, k = self.temp(INT), self.temp(INT)
        self.emit_call(("builtin", "range_len"), [start, stop, step], Place(count), None, span(s))
        self.push(Assign(Place(k), Use(Constant(0, INT)), span(s)))
        header = self.current = self.jump_to_new([self.current])
        below = self.temp(BOOL)
        self.push(Assign(Place(below), BinaryOp("Lt", Copy(Place(k)), Copy(Place(count)), 0), (0, 0)))
        target = self.var_place(s.target.id)

        def enter() -> None:
            self.emit_call(("builtin", "range_at"), [start, step, Copy(Place(k))], target, None, span(s.target))

        self.loop_body(s.body, Copy(Place(below)), header, enter, (k, Constant(1, INT)))

    def list_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        elem = self.vars[s.target.id]
        kind = self.locals[elem].ref
        assert kind is not None
        view = self.prog.dict_loops.get(s)
        iterable = s.iter
        if view is not None and isinstance(iterable, ast.Call):
            assert isinstance(iterable.func, ast.Attribute)
            iterable = iterable.func.value

        def enter(items: list[Local], counter: Local) -> None:
            element = Place(items[0], (Deref(), Index(counter, s.lineno)))
            self.push(Assign(Place(elem), Ref(element, kind), span(s.target)))

        self.sequence_loop(s, iterable, [(view, kind)], enter, Constant(1, INT))

    def str_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        char = self.var_place(s.target.id)
        where = span(s.target)

        def enter(items: list[Local], offset: Local) -> None:
            cursor = self.ref_to(Place(offset), INT, RefKind.MUT, None, where)
            self.push(Drop(char, where))
            self.emit_call(("builtin", "str_next"), [Copy(Place(items[0])), cursor], char, None, where)

        self.sequence_loop(s, s.iter, [(None, RefKind.SHARED)], enter, None)

    def tuple_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Tuple) and isinstance(s.iter, ast.expr)
        how = self.prog.tuple_loops[s]
        names = [self.vars[n.id] for n in s.target.elts if isinstance(n, ast.Name)]
        kinds = [self.locals[n].ref for n in names]
        iterable, views = self.tuple_source(s.iter, how, kinds)

        def enter(items: list[Local], counter: Local) -> None:
            where = span(s.target)
            for j, (local, kind) in enumerate(zip(names, kinds, strict=True)):
                if how == "enumerate" and j == 0:
                    self.push(Assign(Place(local), Use(Copy(Place(counter))), where))
                    continue
                source = items[j] if how == "items" else items[0]
                element = Place(source, (Deref(), Index(counter, s.lineno)))
                if how == "list":
                    element = element.project(Field(str(j)))
                assert kind is not None
                self.push(Assign(Place(local), Ref(element, kind), where))

        self.sequence_loop(s, iterable, views, enter, Constant(1, INT))

    def tuple_source(
        self, it: ast.expr, how: str, kinds: list[RefKind | None]
    ) -> tuple[ast.expr, list[tuple[str | None, RefKind]]]:
        second = kinds[-1] or RefKind.SHARED
        if how == "items":
            assert isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute)
            return it.func.value, [("keys", RefKind.SHARED), ("vals", second)]
        if how == "enumerate":
            assert isinstance(it, ast.Call)
            return it.args[0], [(None, second)]
        return it, [(None, RefKind.MUT if RefKind.MUT in kinds else RefKind.SHARED)]

    def sequence_loop(
        self,
        s: ast.For,
        iterable: ast.expr,
        views: list[tuple[str | None, RefKind]],
        enter: Callable[[list[Local], Local], None],
        step: Operand | None,
    ) -> None:
        outer, self.scope = self.scope, []
        source = self.place(iterable) if self.is_place(iterable) else self.temp_place(iterable)
        owned, self.scope = self.scope, outer
        t = self.prog.types[iterable]
        items = []
        for view, kind in views:
            place, ty = source, t
            if view is not None:
                assert isinstance(t, DictT)
                place, ty = source.project(Field(view)), ListT(t.key if view == "keys" else t.value)
            items.append(self.temp(ty, kind, LocalKind.ITER))
            self.push(Assign(Place(items[-1]), Ref(place, kind), span(iterable)))
        self.end_statement(s)
        counter = self.temp(INT)
        self.push(Assign(Place(counter), Use(Constant(0, INT)), span(s)))
        header = self.current = self.jump_to_new([self.current])
        length, cond = self.temp(INT), self.temp(BOOL)
        self.push(Assign(Place(length), Len(Place(items[0], (Deref(),))), span(s)))
        self.push(Assign(Place(cond), BinaryOp("Lt", Copy(Place(counter)), Copy(Place(length)), 0), span(s)))
        latch = None if step is None else (counter, step)
        self.loop_body(s.body, Copy(Place(cond)), header, lambda: enter(items, counter), latch)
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
        return isinstance(e, MEMBER) and e not in self.prog.substrings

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
        base = self.place(e.value) if self.is_place(e.value) else self.temp_place(e.value)
        if isinstance(e, ast.Attribute):
            return base.project(Field(e.attr))
        d = self.prog.types[e.value]
        if isinstance(d, TupleT):
            return base.project(Field(str(self.tuple_index(e.slice, len(d.elems)))))
        index = self.temp(INT)
        if isinstance(d, DictT):
            self.calls += 1
            table = self.ref_to(base, d, RefKind.SHARED, self.calls, span(e))
            key = self.operand(e.slice, self.calls)
            self.emit_call(("builtin", "dict_index"), [table, key], Place(index), self.calls, span(e))
            return base.project(Field("vals")).project(Index(index, e.lineno))
        self.into(e.slice, Place(index))
        return base.project(Index(index, e.lineno))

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
        return Copy(Place(tmp)) if is_copy(t) else Move(Place(tmp))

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
        source = self.place(e) if self.is_place(e) else self.temp_place(e)
        self.locals[ref].source = ast.unparse(e)
        self.push(Assign(Place(ref), Ref(source, RefKind.SHARED, call), span(e)))

    def branches(self, e: ast.IfExp, build_branch: Callable[[ast.expr], None]) -> None:
        cond = self.test(e.test)
        head = self.current
        then = self.current = self.new_block()
        build_branch(e.body)
        then_end = self.current
        orelse = self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(cond, then, orelse)
        build_branch(e.orelse)
        self.current = self.jump_to_new([then_end, self.current])

    def into(self, e: ast.expr, dest: Place) -> None:
        decl = self.locals[dest.local]
        if not dest.projection and decl.kind is LocalKind.TEMP and not decl.source:
            decl.source = ast.unparse(e)
        wrap = self.prog.wraps.get(e)
        if wrap is None:
            getattr(self, f"into_{type(e).__name__}")(e, dest)
            return
        inner = self.temp(wrap.inner)
        getattr(self, f"into_{type(e).__name__}")(e, Place(inner))
        op = Copy(Place(inner)) if is_copy(wrap.inner) else Move(Place(inner))
        self.push(Assign(dest, Aggregate(wrap, (op,)), span(e)))

    def into_Constant(self, e: ast.Constant, dest: Place) -> None:
        t = self.prog.types[e]
        if e.value is None:
            self.push(Assign(dest, Aggregate(t, ()), span(e)))
            return
        self.push(Assign(dest, Use(Constant(e.value, t)), span(e)))

    def into_Name(self, e: ast.expr, dest: Place) -> None:
        place = self.place(e)
        op = Copy(place) if is_copy(self.prog.types[e]) else Move(place)
        self.push(Assign(dest, Use(op), span(e)))

    into_Attribute = into_Name

    def into_Subscript(self, e: ast.Subscript, dest: Place) -> None:
        if e not in self.prog.substrings:
            self.into_Name(e, dest)
            return
        self.calls += 1
        call = self.calls
        text = self.temp(STR, RefKind.SHARED)
        self.borrow_into(e.value, text, call)
        part = e.slice
        if isinstance(part, ast.Slice):
            lower = Constant(0, INT) if part.lower is None else self.value(part.lower)
            upper = Constant(2**63 - 1, INT) if part.upper is None else self.value(part.upper)
            self.emit_call(("builtin", "str_slice"), [Copy(Place(text)), lower, upper], dest, call, span(e))
        else:
            self.emit_call(("builtin", "str_index"), [Copy(Place(text)), self.value(part)], dest, call, span(e))

    def into_BinOp(self, e: ast.BinOp, dest: Place) -> None:
        left = self.operand(e.left)
        right = self.operand(e.right)
        types = (self.prog.types[e.left], self.prog.types[e.right])
        if isinstance(e.op, ast.Mult) and any(t == STR or isinstance(t, ListT) for t in types):
            seq_first = types[1] == INT
            self.emit_call(("builtin", "repeat"), [left, right] if seq_first else [right, left], dest, None, span(e))
        elif types[0] == STR or isinstance(types[0], ListT):
            self.emit_call(("builtin", "concat"), [left, right], dest, None, span(e))
        else:
            self.push(Assign(dest, BinaryOp(op_name(e.op), left, right, e.lineno), span(e)))

    def into_Compare(self, e: ast.Compare, dest: Place) -> None:
        if isinstance(e.ops[0], ast.Is | ast.IsNot):
            base = self.place(e.left) if self.is_place(e.left) else self.temp_place(e.left)
            has = Copy(base.project(Field("has")))
            rv = Use(has) if isinstance(e.ops[0], ast.IsNot) else UnaryOp("Not", has)
            self.push(Assign(dest, rv, span(e)))
            return
        left = self.operand(e.left)
        heads: list[tuple[BlockId, BlockId]] = []
        for i, (op, part) in enumerate(zip(e.ops, e.comparators, strict=True)):
            if i:
                head = self.current
                self.current = self.new_block()
                heads.append((head, self.current))
            right = self.operand(part)
            self.compare_into(op_name(op), (left, right), self.prog.types[part], dest, e)
            left = right
        last = self.current
        end = self.new_block()
        for head, nxt in heads:
            self.blocks[head].terminator = SwitchInt(Copy(dest), nxt, end)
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
        self.test_into(e.values[0], dest)
        heads: list[tuple[BlockId, BlockId]] = []
        for v in e.values[1:]:
            head = self.current
            self.current = self.new_block()
            heads.append((head, self.current))
            self.test_into(v, dest)
        last = self.current
        end = self.new_block()
        for head, nxt in heads:
            then, orelse = (nxt, end) if isinstance(e.op, ast.And) else (end, nxt)
            self.blocks[head].terminator = SwitchInt(Copy(dest), then, orelse)
        self.blocks[last].terminator = Goto(end)
        self.current = end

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
        self.push(Assign(dest, Use(Copy(Place(local)) if is_copy(t) else Move(Place(local))), span(e)))

    into_GeneratorExp = into_ListComp

    def stmt_Collect(self, s: Collect) -> None:
        local = self.vars[s.target]
        if s.mode == "join":
            self.join_item(s, Place(local))
            return
        if s.mode != "list":
            self.found(s, local)
            return
        self.calls += 1
        value = self.operand(s.value)
        ref = self.ref_to(Place(local), self.locals[local].ty, RefKind.MUT, self.calls, span(s))
        self.emit_call(("method", "append"), [ref, value], None, self.calls, span(s))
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
        self.calls += 1
        item = self.operand(s.value, self.calls)
        ref = self.ref_to(acc, STR, RefKind.MUT, self.calls, span(s))
        self.emit_call(("builtin", "str_push"), [ref, item], None, self.calls, span(s))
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

    def into_List(self, e: ast.List, dest: Place) -> None:
        ops = tuple(self.operand(el) for el in e.elts)
        self.push(Assign(dest, Aggregate(self.prog.types[e], ops), span(e)))

    def tuple_index(self, part: ast.expr, size: int) -> int:
        if isinstance(part, ast.UnaryOp):
            assert isinstance(part.operand, ast.Constant) and isinstance(part.operand.value, int)
            return -part.operand.value % size
        assert isinstance(part, ast.Constant) and isinstance(part.value, int)
        return part.value % size

    def into_Tuple(self, e: ast.Tuple, dest: Place) -> None:
        ops = tuple(self.operand(el) for el in e.elts)
        self.push(Assign(dest, Aggregate(self.prog.types[e], ops), span(e)))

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
        self.calls += 1
        call = self.calls
        args = list(e.args)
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
            self.calls += 1
            call = self.calls
        target = self.new_block()
        self.terminate(Call(callee, tuple(args), dest, target, call, where))
        self.current = target


def build(prog: Program) -> list[Body]:
    return [Builder(prog, func).run() for func in prog.funcs.values()]

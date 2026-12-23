import ast
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TypeVar

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.format_spec import FormatField
from typethon.middle.program import (
    ASYNC_SOURCE,
    INIT,
    DictView,
    Extern,
    FnDef,
    Func,
    Intrinsic,
    LoopKind,
    NewException,
    Program,
    RefMode,
    SystemFn,
    Var,
)
from typethon.middle.special import reached_types
from typethon.middle.types import (
    BOOL,
    EXCEPTION,
    INT,
    BoxFnT,
    ClassT,
    DictT,
    DynT,
    IterT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    UnionT,
    dict_fields,
    holds_views,
    immutable,
    is_copy,
    lent_empty,
)
from typethon.mir.body import (
    Assert,
    Assign,
    Await,
    BasicBlock,
    BinaryOp,
    BlockId,
    Call,
    Catch,
    Constant,
    Copy,
    Delete,
    Deref,
    Drop,
    Field,
    Fits,
    Goto,
    Index,
    Keep,
    Len,
    Local,
    LocalDecl,
    Make,
    MissingReturn,
    Move,
    Operand,
    Place,
    Projection,
    Raise,
    Ref,
    RefKind,
    Return,
    Rvalue,
    Statement,
    SwitchInt,
    Terminator,
    Unreachable,
    Use,
    Yield,
    indexed,
    node_places,
)
from typethon.mir.loans import lenders, reached_from, release_order
from typethon.syntax.astutil import method_call, own_nodes, source_text

ZERO_DIVISION = (
    dict.fromkeys(("FloorDiv", "Mod", "Div"), "division by zero")
    if sys.version_info >= (3, 14)
    else {"FloorDiv": "integer division or modulo by zero", "Mod": "integer modulo by zero", "Div": "division by zero"}
)
NONNEGATIVE = {
    "LShift": "negative shift count",
    "RShift": "negative shift count",
    "Pow": "an int to a negative power is a float; convert the base with float()",
}
OVERFLOWING = ("Add", "Sub", "Mult", "FloorDiv", "LShift", "USub", "Pow")
TOO_BIG = "integer result does not fit in 64 bits"

R = TypeVar("R")


def moved(place: Place, t: Type, where: Span | None = None) -> Operand:
    return Copy(place) if is_copy(t) else Move(place, where)


@dataclass
class Sources:
    items: list[Local]
    heads: list[Local]
    owned: list[Local]


@dataclass
class Loop:
    continues: list[BlockId] = field(default_factory=list)
    breaks: list[BlockId] = field(default_factory=list)


@dataclass
class Exit:
    leave: Callable[[], None]
    loops: int
    landed: int
    handled: int


CHANGEABLE = (Kind.LOOP, Kind.BORROW, Kind.GLOBAL)


class BuildContext(ABC):
    @abstractmethod
    def temp_place(self, e: ast.expr) -> Place: ...

    @abstractmethod
    def value(self, e: ast.expr) -> Operand: ...

    @abstractmethod
    def address(self, e: ast.expr) -> Place: ...

    @abstractmethod
    def standing(self, e: ast.expr) -> Place: ...

    @abstractmethod
    def is_place(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def hold_twins(self, e: ast.expr) -> None: ...

    @abstractmethod
    def held_ref(self, e: ast.expr) -> Local: ...

    @abstractmethod
    def borrow_into(self, e: ast.expr, ref: Local, call: int | None) -> None: ...

    @abstractmethod
    def condition(self, s: ast.If | ast.While | ast.Assert) -> Operand: ...

    @abstractmethod
    def diamond(
        self, cond: Operand, then_arm: Callable[[], None], else_arm: Callable[[], None], where: Span
    ) -> None: ...

    @abstractmethod
    def ty(self, e: ast.expr) -> Type: ...

    @abstractmethod
    def operand(self, e: ast.expr, call: int | None = None) -> Operand: ...

    @abstractmethod
    def in_order(
        self, parts: list[ast.expr], read: Callable[[ast.expr], Operand], call: int | None = None
    ) -> list[Operand]: ...

    @abstractmethod
    def test(self, e: ast.expr) -> Operand: ...

    @abstractmethod
    def lent_kind(self, lender: str) -> RefKind: ...

    @abstractmethod
    def assign_value(self, target: ast.expr, value: ast.expr) -> None: ...

    @abstractmethod
    def type_named(self, e: ast.expr) -> bool: ...

    @abstractmethod
    def call_expr(self, e: ast.Call, dest: Place | None) -> None: ...

    @abstractmethod
    def into(self, e: ast.expr, dest: Place) -> None: ...

    @abstractmethod
    def into_value(self, e: ast.expr, dest: Place) -> None: ...

    @abstractmethod
    def converted(self, e: ast.expr, dest: Place, steps: list[OptT | UnionT | DynT]) -> None: ...


class LoopBuilder(BuildContext):
    def __init__(self, prog: Program, func: Func) -> None:
        self.prog = prog
        self.func = func
        self.locals = [LocalDecl(func.returned, Kind.RETURN, f"the value {func.name} returns", borrowing=func.viewing)]
        if func.lends is not RefMode.NEVER:
            self.locals[0].ref = self.lent_kind(func.name)
            self.locals[0].nullable = lent_empty(func.returned)
        self.vars: dict[str, Local] = {}
        for name, var in func.vars.items():
            self.vars[name] = len(self.locals)
            self.locals.append(self.declare(name, var))
        self.blocks = [BasicBlock()]
        self.current: BlockId = 0
        for name in self.rebound():
            self.start_own(name)
        self.scope: list[Local] = []
        self.sources: dict[str, list[Local]] = {}
        self.loops: list[Loop] = []
        self.returns: list[BlockId] = []
        self.calls = 0
        self.joins: dict[str, tuple[Operand, Local]] = {}
        self.unwind: BlockId | None = None
        self.landings: list[BlockId] = []
        self.caught_by: dict[BlockId, list[ast.ExceptHandler]] = {}
        self.handling: list[Local] = []
        self.holding: dict[Local, Local] = {}
        self.exits: list[Exit] = []
        self.returning = False
        self.landing_of: dict[BlockId, BlockId] = {}
        self.gone: dict[Local, Local] = {}
        self.finishing: Callable[[], None] | None = None
        self.missed: list[BlockId] = []
        self.given: dict[ast.expr, Place] = {}
        self.finalizing = any(f"{name}.__del__" in prog.funcs for name in prog.classes)

    def rebound(self) -> list[str]:
        node = self.func.node
        stored = {
            self.prog.bindings.key(n)
            for n in own_nodes(node)
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
        }
        held = [p.name for p in self.func.params if p.mode is Mode.READ and p.name in stored and not p.captured]
        return [name for name in held if immutable(self.func.vars[name].type) and self.locals[self.vars[name]].ref]

    def start_own(self, name: str) -> None:
        var, lent, where = self.func.vars[name], self.vars[name], span_of(self.func.node)
        self.vars[name] = len(self.locals)
        self.locals.append(LocalDecl(var.type, Kind.LOCAL, var.name, var.name))
        self.push(Assign(Place(self.vars[name]), Use(Copy(Place(lent, (Deref(),)))), where))

    def variable(self, n: ast.Name) -> Local:
        return self.vars[self.prog.bindings.key(n)]

    def var_place(self, n: ast.Name) -> Place:
        local = self.variable(n)
        return Place(local, (Deref(),)) if self.locals[local].ref else Place(local)

    def ref_to(self, place: Place, t: Type, kind: RefKind, call: int | None, where: Span) -> Operand:
        ref = self.temp(t, self.locals[place.local].text, kind)
        self.push(Assign(Place(ref), Ref(place, kind, call), where))
        return Copy(Place(ref))

    def declare(self, name: str, var: Var) -> LocalDecl:
        kind = var.kind
        ref = None
        if var.kind is Kind.INOUT or (var.kind in CHANGEABLE and name in self.func.mutable_borrows):
            ref = RefKind.MUT
        elif var.kind in (Kind.LOOP, Kind.BORROW) or (self.reads_only(var.kind) and not is_copy(var.type)):
            ref = RefKind.SHARED
        return LocalDecl(var.type, kind, var.name, var.name, ref, name in self.func.lent)

    def reads_only(self, kind: Kind) -> bool:
        return kind in (Kind.READ, Kind.CAPTURE) or (kind is Kind.GLOBAL and self.func.name != INIT)

    def push(self, stmt: Statement) -> None:
        self.blocks[self.current].statements.append(stmt)

    def drop_owned(self, local: Local, where: Span) -> None:
        if self.locals[local].owns_heap:
            self.push(Drop(Place(local), where))

    def delete(self, local: Local, where: Span, explicit: bool = False) -> None:
        self.drop_owned(local, where)
        self.push(Delete(Place(local), where, explicit))

    @contextmanager
    def landing_at(self, depth: int) -> Generator[None]:
        inside, self.landings = self.landings, self.landings[:depth]
        try:
            yield
        finally:
            self.landings = inside

    @contextmanager
    def leaving_with(self, leave: Callable[[], None]) -> Generator[None]:
        self.exits.append(Exit(leave, len(self.loops), len(self.landings), len(self.handling)))
        yield
        self.exits.pop()

    def leave_scopes(self, depth: int) -> None:
        exits, handling = self.exits, self.handling
        for i in range(len(exits) - 1, -1, -1):
            if exits[i].loops >= depth:
                self.exits, self.handling = exits[:i], handling[: exits[i].handled]
                with self.landing_at(exits[i].landed):
                    exits[i].leave()
        self.exits, self.handling = exits, handling

    def local_named(self, e: ast.expr) -> Local | None:
        return self.vars.get(self.prog.bindings.key(e)) if isinstance(e, ast.Name) else None

    def holding_of(self, e: ast.expr) -> Local | None:
        local = self.local_named(e)
        return None if local is None else self.holding.get(local)

    def exception_ref(self, source: Local, at: ast.AST) -> Operand:
        ref = self.temp(EXCEPTION, self.locals[source].text, RefKind.SHARED)
        self.push(Assign(Place(ref), Ref(Place(source), RefKind.SHARED), span_of(at)))
        if isinstance(at, ast.Name) and self.local_named(at) in self.holding:
            self.push(Keep(ref, self.var_place(at), span_of(at)))
        return Copy(Place(ref))

    def shown(self, e: ast.expr, call: int | None = None) -> Operand:
        held = self.holding_of(e)
        return self.operand(e, call) if held is None else self.exception_ref(held, e)

    def terminate(
        self, term: Goto | SwitchInt | Call | Assert | Yield | Await | Return | MissingReturn | Unreachable
    ) -> None:
        self.blocks[self.current].terminator = term

    def new_block(self) -> BlockId:
        self.blocks.append(BasicBlock())
        if self.landings:
            self.landing_of[len(self.blocks) - 1] = self.landings[-1]
        return len(self.blocks) - 1

    def jump(self, sources: list[BlockId], target: BlockId) -> None:
        for b in sources:
            self.blocks[b].terminator = Goto(target)

    def enter_new_block(self) -> BlockId:
        self.current = self.jump_to_new([self.current])
        return self.current

    def jump_to_new(self, sources: list[BlockId]) -> BlockId:
        target = self.new_block()
        self.jump(sources, target)
        return target

    def dead_end(self) -> None:
        self.terminate(Unreachable())
        self.current = self.new_block()

    def cleanup(self) -> BlockId:
        if self.landings:
            return self.landings[-1]
        if self.unwind is None:
            self.unwind = self.new_block()
        return self.unwind

    def next_call(self) -> int:
        self.calls += 1
        return self.calls

    def temp(self, ty: Type, origin: ast.AST | str, ref: RefKind | None = None, kind: Kind = Kind.TEMP) -> Local:
        text = origin if isinstance(origin, str) else source_text(origin)
        held = kind is Kind.TEMP and ref is None and isinstance(origin, ast.expr) and origin in self.prog.borrowed
        held = held and holds_views(ty)
        kind = Kind.VIEW if held and isinstance(ty, ListT | DictT) else kind
        self.locals.append(LocalDecl(ty, kind, text, None, ref, borrowing=held))
        return len(self.locals) - 1

    def typed_temp(self, e: ast.expr) -> Local:
        return self.temp(self.prog.types[e], e)

    def keep_scope(self, target: ast.expr | None) -> None:
        if isinstance(target, ast.Name) and target.id.startswith(ASYNC_SOURCE):
            self.sources[target.id], self.scope = self.scope, []

    def released(self, owned: list[Local]) -> list[Local]:
        return release_order(owned, self.locals, self.blocks)

    def ends_with_code(self, t: Type) -> bool:
        parts = list(reached_types(self.prog.classes, t)) if self.finalizing else []
        named = {f"{part.name}.__del__" for part in parts if isinstance(part, ClassT)}
        return not named.isdisjoint(self.prog.funcs) or any(isinstance(part, BoxFnT) for part in parts)

    def release_since(self, depth: int, made: Local, where: Span) -> None:
        loud = [local for local in self.scope[depth:] if self.ends_with_code(self.locals[local].ty)]
        if not loud:
            return
        lent = lenders(self.locals, self.blocks)
        held = [made, *(place.local for place in self.given.values()), *(t for t in self.scope if t not in loud)]
        kept = {source for local in held for source in reached_from(local, lent)}
        ended = [local for local in loud if local not in kept]
        self.scope = [local for local in self.scope if local not in ended]
        for local in self.released(ended):
            self.push(Drop(Place(local), where))

    def shares_source(self, a: Local, b: Local) -> bool:
        lent = lenders(self.locals, self.blocks)
        return not reached_from(a, lent).isdisjoint(reached_from(b, lent))

    def end_statement(self, node: ast.AST) -> None:
        for local in self.released(self.scope):
            self.push(Drop(Place(local), span_of(node)))
        self.scope = []

    def block(self, body: list[ast.stmt]) -> None:
        for s in body:
            getattr(self, f"stmt_{type(s).__name__}")(s)

    def stmt_While(self, s: ast.While) -> None:
        header = self.enter_new_block()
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
        finish, self.finishing = self.finishing, None
        missed, self.missed = self.missed, []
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
            self.push(Assign(Place(counter), BinaryOp("Add", Copy(Place(counter)), amount, s.lineno), span_of(s)))
        self.terminate(Goto(latch_target))
        exit_block = self.new_block()
        endless = isinstance(cond, Constant) and cond.value is True
        self.blocks[head].terminator = Goto(start) if endless else SwitchInt(cond, start, exit_block, span_of(s))
        self.jump(missed, exit_block)
        self.current = exit_block
        if finish is not None:
            finish()
        if s.orelse:
            self.block(s.orelse)
            self.current = self.jump_to_new([self.current])
        self.jump(loop.breaks, self.current)

    def stmt_For(self, s: ast.For) -> None:
        how = self.prog.for_loops[s].kind
        if how in (LoopKind.ROWS, LoopKind.ITEMS):
            self.tuple_loop(s, how)
        elif how is LoopKind.RANGE:
            self.range_loop(s)
        elif how is LoopKind.STR:
            self.str_loop(s)
        elif how is LoopKind.MEMBERS:
            self.member_loop(s)
        elif how is LoopKind.ITERATOR:
            self.iterator_loop(s)
        elif how is LoopKind.CONSUME:
            self.consume_loop(s)
        else:
            self.list_loop(s)

    def loop_source(self, s: ast.For) -> ast.expr:
        return self.prog.for_loops[s].source

    def position(self, s: ast.For, counter: Local, length: Callable[[], Operand]) -> Local:
        if not self.prog.for_loops[s].backward:
            return counter
        index = self.temp(INT, s.iter)
        self.push(Assign(Place(index), BinaryOp("Sub", length(), Constant(1, INT), s.lineno), span_of(s)))
        self.push(Assign(Place(index), BinaryOp("Sub", Copy(Place(index)), Copy(Place(counter)), s.lineno), span_of(s)))
        return index

    def range_bounds(self, s: ast.For, it: ast.expr) -> tuple[Operand, Operand, Operand, int]:
        assert isinstance(it, ast.Call)
        ops = [self.value(a) for a in it.args]
        start: Operand = Constant(0, INT)
        step: Operand = Constant(1, INT)
        if len(ops) == 1:
            (stop,) = ops
        elif len(ops) == 2:
            start, stop = ops
        else:
            start, stop, step = ops
            nonzero = BinaryOp("NotEq", step, Constant(0, INT), s.lineno)
            self.assert_holds(nonzero, it, "range() step must not be zero", span_of(s), "ValueError")
        return start, stop, step, len(ops)

    def range_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        start, stop, step, given = self.range_bounds(s, self.loop_source(s))
        self.end_statement(s)
        if given == 3 or self.prog.for_loops[s].backward:
            self.stepped_range(s, start, stop, step)
            return
        self.counted_into(s, self.var_place(s.target), start, stop)

    def member_loop(self, s: ast.For) -> None:
        it = self.loop_source(s)
        assert isinstance(it, ast.Name) and isinstance(s.target, ast.Name)
        size = Constant(len(self.prog.enums[it.id].members), INT)
        self.end_statement(s)
        self.counted_into(s, self.var_place(s.target), Constant(0, INT), size)

    def counted_into(self, s: ast.For, target: Place, start: Operand, stop: Operand) -> None:
        def enter(counter: Local) -> None:
            self.push(Assign(target, Use(Copy(Place(counter))), span_of(s.target)))

        self.counted_loop(s, start, lambda: stop, enter, True)

    def counted_loop(
        self,
        s: ast.For,
        start: Operand,
        bound: Callable[[], Operand],
        enter: Callable[[Local], None],
        stepped: bool,
    ) -> None:
        counter = self.temp(INT, s.iter)
        self.push(Assign(Place(counter), Use(start), span_of(s)))
        header = self.current = self.jump_to_new([self.current])
        below = self.temp(BOOL, s.iter)
        self.push(Assign(Place(below), BinaryOp("Lt", Copy(Place(counter)), bound(), s.lineno), span_of(s)))
        step = (counter, Constant(1, INT)) if stepped else None
        self.loop_body(s, Copy(Place(below)), header, lambda: enter(counter), step)

    def stepped_range(self, s: ast.For, start: Operand, stop: Operand, step: Operand) -> None:
        assert isinstance(s.target, ast.Name)
        count = self.temp(INT, s.iter)
        self.emit_call(Intrinsic.RANGE_LEN, [start, stop, step], Place(count), None, span_of(s))
        target = self.var_place(s.target)

        def enter(k: Local) -> None:
            at = self.position(s, k, lambda: Copy(Place(count)))
            self.emit_call(Intrinsic.RANGE_AT, [start, step, Copy(Place(at))], target, None, span_of(s.target))

        self.counted_loop(s, Constant(0, INT), lambda: Copy(Place(count)), enter, True)

    def element_ref(self, local: Local, element: Place, where: Span) -> None:
        kind = self.locals[local].ref
        if kind is None:
            self.overwrite(Place(local), Copy(element), self.locals[local].ty, where)
        else:
            self.push(Assign(Place(local), Ref(element, kind), where))

    def item_at(self, s: ast.For, items: Local, counter: Local) -> Place:
        if isinstance(self.locals[items].ty, SetT):
            self.skip_unless(s, Intrinsic.SET_LIVE, items, counter)
            return self.loop_slot(items, counter, s.lineno)
        if items in self.gone:
            self.skip_unless(s, Intrinsic.DICT_LIVE, self.gone[items], counter)
        index = self.position(s, counter, lambda: self.length_of(items, span_of(s)))
        return self.loop_slot(items, index, s.lineno)

    def loop_slot(self, items: Local, index: Local, line: int) -> Place:
        return Place(items, (*self.stored_items(items), Index(index, line, checked=False)))

    def stored_items(self, items: Local) -> tuple[Projection, ...]:
        return (Deref(), Field("keys")) if isinstance(self.locals[items].ty, SetT) else (Deref(),)

    def owning_loop(
        self, s: ast.For, more: Local, header: BlockId, enter: Callable[[], None], owned: Callable[[], list[Local]]
    ) -> None:
        def release() -> None:
            for local in self.released(owned()):
                self.drop_owned(local, span_of(s))

        with self.leaving_with(release):
            self.loop_body(s, Copy(Place(more)), header, enter)
        release()

    def skip_unless(self, s: ast.For, live: Intrinsic, entries: Local, counter: Local) -> None:
        flag = self.temp(BOOL, s.iter)
        self.emit_call(live, [Copy(Place(entries)), Copy(Place(counter))], Place(flag), None, span_of(s))
        body, skip = self.new_block(), self.new_block()
        self.terminate(SwitchInt(Copy(Place(flag)), body, skip, span_of(s)))
        self.loops[-1].continues.append(skip)
        self.current = body

    def next_char(self, char: Place, text: Local, offset: Local, where: Span, backward: bool = False) -> None:
        cursor = self.ref_to(Place(offset), INT, RefKind.MUT, None, where)
        if not is_copy(self.locals[char.local].ty):
            self.push(Drop(char, where))
        step = Intrinsic.STR_LAST if backward else Intrinsic.STR_NEXT
        self.emit_call(step, [Copy(Place(text)), cursor], char, None, where)

    def list_loop(self, s: ast.For) -> None:
        loop, where = self.prog.for_loops[s], span_of(s.target)
        target = s.target
        assert isinstance(target, ast.Name)
        elem = self.variable(target)
        viewed = method_call(loop.source) if loop.view is not None else None
        iterable = loop.source if viewed is None else viewed[1].value

        def enter(items: list[Local], counter: Local) -> None:
            self.element_ref(elem, self.item_at(s, items[0], counter), where)

        kind = self.locals[elem].ref or RefKind.SHARED
        self.sequence_loop(s, [(iterable, loop.view, kind)], enter, True)

    def str_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        char = self.var_place(s.target)
        backward = self.prog.for_loops[s].backward

        def enter(items: list[Local], offset: Local) -> None:
            self.next_char(char, items[0], offset, span_of(s.target), backward)

        self.sequence_loop(s, [(self.loop_source(s), None, RefKind.SHARED)], enter, False)

    def iterator_ref(self, source: ast.expr, kind: Kind) -> tuple[Local, Local | None]:
        t = self.prog.types[source]
        held = None
        if isinstance(source, ast.Name):
            place = self.var_place(source)
        else:
            held = self.temp(t, source, kind=kind)
            self.into(source, Place(held))
            place = Place(held)
        ref = self.temp(t, source, RefKind.MUT, kind)
        self.push(Assign(Place(ref), Ref(place, RefKind.MUT), span_of(source)))
        return ref, held

    def advance(self, ref: Local, origin: ast.expr, where: Span) -> tuple[Local, Local]:
        t = self.locals[ref].ty
        assert isinstance(t, IterT)
        item, more = self.temp(t.item, origin), self.temp(BOOL, origin)
        self.emit_call(Intrinsic.NEXT, [Copy(Place(ref))], Place(item), None, where)
        self.emit_call(Intrinsic.YIELDED, [Copy(Place(ref))], Place(more), None, where)
        return item, more

    def loop_owned(self, s: ast.For, make: Callable[[], R]) -> tuple[R, list[Local]]:
        outer, self.scope = self.scope, []
        made = make()
        owned, self.scope = self.scope, outer
        self.end_statement(s)
        return made, owned

    def iterator_loop(self, s: ast.For) -> None:
        source = self.loop_source(s)
        (ref, held), owned = self.loop_owned(s, lambda: self.iterator_ref(source, Kind.ITER))
        header = self.current = self.jump_to_new([self.current])
        item, more = self.advance(ref, source, span_of(s))
        targets = s.target.elts if isinstance(s.target, ast.Tuple) else [s.target]

        def enter() -> None:
            for j, target in enumerate(targets):
                assert isinstance(target, ast.Name)
                part = Place(item) if len(targets) == 1 else Place(item, (Field(str(j)),))
                self.overwrite(
                    self.var_place(target),
                    moved(part, self.prog.types[target]),
                    self.prog.types[target],
                    span_of(target),
                )

        self.owning_loop(s, more, header, enter, lambda: [item, *owned, *([held] if held is not None else [])])

    def consume_loop(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        source, elem, where = self.loop_source(s), self.prog.types[s.target], span_of(s.target)
        t, var = self.prog.types[source], self.var_place(s.target)
        made, owned = self.loop_owned(s, lambda: self.value(source))
        assert isinstance(made, Move)
        held = made.place.local

        def change(how: Intrinsic, dest: Place | None) -> None:
            self.emit_call(how, [self.ref_to(Place(held), t, RefKind.MUT, None, where)], dest, None, where)

        change(Intrinsic.REVERSE, None)
        header = self.current = self.jump_to_new([self.current])
        more, item = self.temp(BOOL, source), self.temp(elem, source)
        remaining = self.length_of_place(Place(held), where)
        self.push(Assign(Place(more), BinaryOp("Gt", remaining, Constant(0, INT), s.lineno), where))

        def enter() -> None:
            change(Intrinsic.POP, Place(item))
            self.overwrite(var, moved(Place(item), elem), elem, where)

        self.owning_loop(s, more, header, enter, lambda: [item, *owned, held])

    def overwrite(self, dest: Place, op: Operand, t: Type, where: Span) -> None:
        if not is_copy(t):
            self.push(Drop(dest, where))
        self.push(Assign(dest, Use(op), where))

    def loop_names(self, s: ast.For) -> list[Local]:
        assert isinstance(s.target, ast.Tuple)
        return [self.variable(n) for n in s.target.elts if isinstance(n, ast.Name)]

    def tuple_loop(self, s: ast.For, how: LoopKind) -> None:
        names = self.loop_names(s)
        kinds = [self.locals[n].ref for n in names]
        sources = self.tuple_sources(self.loop_source(s), how, kinds)

        def enter(items: list[Local], counter: Local) -> None:
            row = self.item_at(s, items[0], counter) if how is LoopKind.ROWS else None
            for j, local in enumerate(names):
                element = self.item_at(s, items[j], counter) if row is None else row.project(Field(str(j)))
                self.element_ref(local, element, span_of(s.target))

        self.sequence_loop(s, sources, enter, True)

    def tuple_sources(
        self, it: ast.expr, how: LoopKind, kinds: list[RefKind | None]
    ) -> list[tuple[ast.expr, DictView | None, RefKind]]:
        if how is LoopKind.ITEMS:
            view = method_call(it)
            assert view is not None
            d = view[1].value
            return [(d, DictView.KEYS, RefKind.SHARED), (d, DictView.VALS, kinds[-1] or RefKind.SHARED)]
        return [(it, None, RefKind.MUT if RefKind.MUT in kinds else RefKind.SHARED)]

    def length_of(self, items: Local, where: Span) -> Operand:
        return self.length_of_place(Place(items, self.stored_items(items)), where)

    def length_of_place(self, items: Place, where: Span) -> Operand:
        length = self.temp(INT, f"len({self.locals[items.local].text})")
        self.push(Assign(Place(length), Len(items), where))
        return Copy(Place(length))

    def sequence_loop(
        self,
        s: ast.For,
        sources: list[tuple[ast.expr, DictView | None, RefKind]],
        enter: Callable[[list[Local], Local], None],
        stepped: bool,
    ) -> None:
        self.iterate(s, self.loop_sources(sources), enter, stepped)

    def loop_sources(self, sources: list[tuple[ast.expr, DictView | None, RefKind]]) -> Sources:
        outer, self.scope = self.scope, []
        places = {iterable: self.standing(iterable) for iterable in dict.fromkeys(source[0] for source in sources)}
        owned, self.scope = self.scope, outer
        items: list[Local] = []
        heads: dict[ast.expr, Local] = {}
        for iterable, view, kind in sources:
            place, ty = places[iterable], self.prog.types[iterable]
            gone = None
            if view is not None:
                assert isinstance(ty, DictT)
                if iterable not in heads:
                    entries = place.project(Field("gone"))
                    gone = self.iterated(entries, dict_fields(ty)["gone"], iterable, RefKind.SHARED)
                place, ty = place.project(Field(view.value)), dict_fields(ty)[view.value]
            items.append(self.iterated(place, ty, iterable, kind))
            if gone is not None:
                self.gone[items[-1]] = gone
            heads.setdefault(iterable, items[-1])
        return Sources(items, list(heads.values()), owned)

    def iterated(self, place: Place, ty: Type, iterable: ast.expr, kind: RefKind) -> Local:
        local = self.temp(ty, iterable, kind, Kind.ITER)
        self.push(Assign(Place(local), Ref(place, kind), span_of(iterable)))
        return local

    def iterate(self, s: ast.For, sources: Sources, enter: Callable[[list[Local], Local], None], stepped: bool) -> None:
        self.end_statement(s)
        items = sources.items
        first, *others = sources.heads

        def bound() -> Operand:
            length = self.length_of(first, span_of(s))
            for other in others:
                shorter = self.temp(INT, s.iter)
                self.emit_call(
                    Intrinsic.MIN, [length, self.length_of(other, span_of(s))], Place(shorter), None, span_of(s)
                )
                length = Copy(Place(shorter))
            return length

        self.counted_loop(s, Constant(0, INT), bound, lambda counter: enter(items, counter), stepped)
        for local in self.released(sources.owned):
            self.push(Drop(Place(local), span_of(s)))

    def stmt_Break(self, s: ast.Break) -> None:
        self.leave_scopes(len(self.loops))
        self.break_loop()

    def break_loop(self) -> None:
        self.loops[-1].breaks.append(self.current)
        self.current = self.new_block()

    def assert_that(self, cond: Operand, message: str, where: Span, error: str = "AssertionError") -> None:
        target = self.new_block()
        self.terminate(Assert(cond, message, target, where, self.cleanup(), error))
        self.current = target

    def assert_holds(self, rv: Rvalue, origin: ast.AST | str, message: str, where: Span, error: str) -> None:
        ok = self.temp(BOOL, origin)
        self.push(Assign(Place(ok), rv, where))
        self.assert_that(Copy(Place(ok)), message, where, error)

    def guard_int(self, op: str, operands: tuple[Operand, ...], origin: ast.AST, where: Span) -> None:
        if op in ZERO_DIVISION:
            nonzero = BinaryOp("NotEq", operands[1], Constant(0, INT), where.line)
            self.assert_holds(nonzero, origin, ZERO_DIVISION[op], where, "ZeroDivisionError")
        if op in NONNEGATIVE:
            counted = BinaryOp("GtE", operands[1], Constant(0, INT), where.line)
            self.assert_holds(counted, origin, NONNEGATIVE[op], where, "ValueError")
        if op in OVERFLOWING:
            self.assert_holds(Fits(op, operands), origin, TOO_BIG, where, "OverflowError")

    def check_bounds(self, items: Place, index: Index) -> None:
        where = Span(index.line, 0, index.line, 0)
        inside = Fits("Index", (Copy(Place(index.local)), self.length_of_place(items, where)))
        message = "list assignment index out of range" if index.store else "list index out of range"
        self.assert_holds(inside, f"{self.locals[index.local].text} in range", message, where, "IndexError")

    def check_node_bounds(self, node: Statement | Terminator) -> None:
        reads, written = node_places(node)
        for place in [*reads, *([] if written is None else [written])]:
            for items, index in indexed(place):
                self.check_bounds(items, index)

    def check_all_bounds(self) -> None:
        for b in range(len(self.blocks)):
            block = self.blocks[b]
            statements, term, self.current = block.statements, block.terminator, b
            self.landings = [self.landing_of[b]] if b in self.landing_of else []
            block.statements = []
            for stmt in statements:
                self.check_node_bounds(stmt)
                self.push(stmt)
            self.check_node_bounds(term)
            self.blocks[self.current].terminator = term
        self.landings = []

    def arithmetic(self, op: str, operands: tuple[Operand, Operand], dest: Place, origin: ast.AST, where: Span) -> None:
        self.guard_int(op, operands, origin, where)
        self.push(Assign(dest, BinaryOp(op, *operands, where.line), where))

    def stmt_Continue(self, s: ast.Continue) -> None:
        self.leave_scopes(len(self.loops))
        self.loops[-1].continues.append(self.current)
        self.current = self.new_block()

    def result_place(self, dest: Place | None, t: Type, e: ast.expr) -> Place:
        if dest is not None:
            return dest
        place = Place(self.temp(t, e))
        self.scope.append(place.local)
        return place

    def emit_call(
        self,
        callee: Intrinsic | FnDef | Extern | SystemFn | NewException | FormatField | Raise | Make | Catch,
        args: list[Operand],
        dest: Place | None,
        call: int | None,
        where: Span,
    ) -> None:
        if call is None:
            call = self.next_call()
        target = self.new_block()
        self.terminate(Call(callee, tuple(args), dest, target, call, where, self.cleanup()))
        self.current = target

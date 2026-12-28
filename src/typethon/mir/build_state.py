import ast
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.program import Func, Program
from typethon.middle.types import BOOL, Kind, Type, is_copy
from typethon.mir.body import (
    Assert,
    Assign,
    Await,
    BasicBlock,
    BlockId,
    Call,
    Callee,
    Copy,
    Delete,
    Drop,
    Goto,
    Local,
    LocalDecl,
    MissingReturn,
    Move,
    Named,
    Operand,
    Place,
    Ref,
    RefKind,
    Return,
    Rvalue,
    Statement,
    SwitchInt,
    Unreachable,
    Use,
    Yield,
)


def moved(place: Place, t: Type, at: ast.expr | None = None) -> Operand:
    if is_copy(t):
        return Copy(place)
    return Move(place) if at is None else Move(place, span_of(at), at)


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


@dataclass(frozen=True)
class Entries:
    statement: Callable[["BodyBuilder", ast.stmt], None]
    expression: Callable[["BodyBuilder", ast.expr, Place], None]
    assign_value: Callable[["BodyBuilder", ast.expr, ast.expr], None]
    give_none: Callable[["BodyBuilder", ast.expr], None]


@dataclass
class BodyBuilder:
    prog: Program
    func: Func
    enter: Entries
    locals: list[LocalDecl]
    vars: dict[str, Local]
    finalizing: bool
    blocks: list[BasicBlock] = field(default_factory=lambda: [BasicBlock()])
    current: BlockId = 0
    scope: list[Local] = field(default_factory=list)
    sources: dict[str, list[Local]] = field(default_factory=dict)
    loops: list[Loop] = field(default_factory=list)
    returns: list[BlockId] = field(default_factory=list)
    calls: int = 0
    joins: dict[str, tuple[Operand, Local]] = field(default_factory=dict)
    unwind: BlockId | None = None
    landings: list[BlockId] = field(default_factory=list)
    caught_by: dict[BlockId, list[ast.ExceptHandler]] = field(default_factory=dict)
    handling: list[Local] = field(default_factory=list)
    holding: dict[Local, Local] = field(default_factory=dict)
    exits: list[Exit] = field(default_factory=list)
    returning: bool = False
    landing_of: dict[BlockId, BlockId] = field(default_factory=dict)
    gone: dict[Local, Local] = field(default_factory=dict)
    given: dict[ast.expr, Place] = field(default_factory=dict)
    cycles: set[str] | None = None
    behind: set[Local] = field(default_factory=set)
    gathered: list[Local] = field(default_factory=list)
    ended: Local | None = None
    delegated: set[ast.stmt] = field(default_factory=set)
    sourced: dict[ast.AST, Callable[[], None]] = field(default_factory=dict)
    asides: set[Local] = field(default_factory=set)

    def push(self, stmt: Statement) -> None:
        self.blocks[self.current].statements.append(stmt)

    def drop_owned(self, local: Local, where: Span) -> None:
        if self.locals[local].owns_heap:
            self.push(Drop(Place(local), where))

    def delete(self, local: Local, where: Span, explicit: bool = False, hidden: bool = False) -> None:
        self.drop_owned(local, where)
        self.push(Delete(Place(local), where, explicit, hidden))

    def overwrite(self, dest: Place, op: Operand, t: Type, where: Span) -> None:
        if not is_copy(t):
            self.push(Drop(dest, where))
        self.push(Assign(dest, Use(op), where))

    def temp(self, ty: Type, origin: Named, ref: RefKind | None = None, kind: Kind = Kind.TEMP) -> Local:
        self.locals.append(LocalDecl(ty, kind, origin, None, ref))
        return len(self.locals) - 1

    def typed_temp(self, e: ast.expr) -> Local:
        return self.temp(self.prog.types[e], e)

    def ref_to(self, place: Place, t: Type, kind: RefKind, call: int | None, where: Span) -> Operand:
        ref = self.temp(t, self.locals[place.local].named_by, kind)
        self.push(Assign(Place(ref), Ref(place, kind, call), where))
        return Copy(Place(ref))

    def result_place(self, dest: Place | None, t: Type, e: ast.expr) -> Place:
        if dest is not None:
            return dest
        place = Place(self.temp(t, e))
        self.scope.append(place.local)
        return place

    def next_call(self) -> int:
        self.calls += 1
        return self.calls

    def new_block(self) -> BlockId:
        self.blocks.append(BasicBlock())
        if self.landings:
            self.landing_of[len(self.blocks) - 1] = self.landings[-1]
        return len(self.blocks) - 1

    def terminate(
        self, term: Goto | SwitchInt | Call | Assert | Yield | Await | Return | MissingReturn | Unreachable
    ) -> None:
        self.blocks[self.current].terminator = term

    def jump(self, sources: Iterable[BlockId], target: BlockId) -> None:
        for source in sources:
            self.blocks[source].terminator = Goto(target)

    def jump_to_new(self, sources: list[BlockId]) -> BlockId:
        target = self.new_block()
        self.jump(sources, target)
        return target

    def enter_new_block(self) -> BlockId:
        self.current = self.jump_to_new([self.current])
        return self.current

    def dead_end(self) -> None:
        self.terminate(Unreachable())
        self.current = self.new_block()

    def diamond(self, cond: Operand, then_arm: Callable[[], None], else_arm: Callable[[], None], where: Span) -> None:
        head = self.current
        then = self.current = self.new_block()
        then_arm()
        then_end = self.current
        orelse = self.current = self.new_block()
        self.blocks[head].terminator = SwitchInt(cond, then, orelse, where)
        else_arm()
        self.current = self.jump_to_new([then_end, self.current])

    def cleanup(self) -> BlockId:
        if self.landings:
            return self.landings[-1]
        if self.unwind is None:
            self.unwind = self.new_block()
        return self.unwind

    def emit_call(
        self,
        callee: Callee,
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

    def assert_that(self, cond: Operand, message: str, where: Span, error: str = "AssertionError") -> None:
        target = self.new_block()
        self.terminate(Assert(cond, message, target, where, self.cleanup(), error))
        self.current = target

    def assert_holds(self, rv: Rvalue, origin: Named, message: str, where: Span, error: str) -> None:
        ok = self.temp(BOOL, origin)
        self.push(Assign(Place(ok), rv, where))
        self.assert_that(Copy(Place(ok)), message, where, error)

    @contextmanager
    def landing_at(self, depth: int) -> Generator[None]:
        inside, self.landings = self.landings, self.landings[:depth]
        try:
            yield
        finally:
            self.landings = inside

    @contextmanager
    def leaving_with(self, leave: Callable[[], None], passed: int = 0) -> Generator[None]:
        self.exits.append(Exit(leave, len(self.loops), len(self.landings) - passed, len(self.handling)))
        yield
        self.exits.pop()

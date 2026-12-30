import ast
from collections.abc import Callable, Container
from dataclasses import dataclass, field
from enum import Enum
from itertools import pairwise
from typing import cast

from typethon.diagnostics.errors import Span
from typethon.middle.format_spec import FormatField
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DerivedFn, FnDef, Inline, Native, NewException
from typethon.middle.types import (
    NONE,
    ClassT,
    DictT,
    DynT,
    Fields,
    FnT,
    Kind,
    ListT,
    OptT,
    SetT,
    Type,
    UnionT,
    dict_fields,
    is_copy,
    parted,
    parts_of,
    show,
    variant_fields,
    variant_type,
)
from typethon.syntax.astutil import source_text

Local = int
BlockId = int


class RefKind(Enum):
    SHARED = "shared"
    MUT = "mut"


Named = ast.AST | str | Callable[[], str]


@dataclass
class LocalDecl:
    ty: Type
    kind: Kind
    origin: Named
    name: str | None = None
    ref: RefKind | None = None
    nullable: bool = False
    element: ast.expr | None = None

    def __post_init__(self) -> None:
        assert self.origin, "every local names the expression it holds"

    @property
    def owns_heap(self) -> bool:
        return self.ref is None and self.ty != NONE and not is_copy(self.ty)

    @property
    def shallow(self) -> bool:
        return self.kind in (Kind.VIEW, Kind.GATHER)

    @property
    def text(self) -> str:
        return self.name or self.source

    @property
    def named_by(self) -> Named:
        return self.name or self.origin

    @property
    def source(self) -> str:
        if not isinstance(self.origin, str):
            self.origin = source_text(self.origin) if isinstance(self.origin, ast.AST) else self.origin()
        return self.origin


@dataclass(frozen=True, slots=True)
class Deref:
    pass


@dataclass(frozen=True, slots=True)
class Field:
    name: str


@dataclass(frozen=True, slots=True)
class Index:
    local: Local
    line: int = field(compare=False)
    store: bool = field(default=False, compare=False)
    checked: bool = field(default=True, compare=False)


@dataclass(frozen=True, slots=True)
class Downcast:
    ty: ClassT | DynT


Projection = Deref | Field | Index | Downcast


@dataclass(frozen=True, slots=True)
class Place:
    local: Local
    projection: tuple[Projection, ...] = ()

    def project(self, elem: Projection) -> "Place":
        return Place(self.local, (*self.projection, elem))

    @property
    def outer(self) -> "Place":
        return Place(self.local, self.projection[:-1])

    def locals(self) -> list[Local]:
        return [self.local, *(p.local for p in self.projection if isinstance(p, Index))]


@dataclass(frozen=True, slots=True)
class Copy:
    place: Place


@dataclass(frozen=True, slots=True)
class Move:
    place: Place
    span: Span | None = field(default=None, compare=False)
    written: ast.expr | None = field(default=None, compare=False)


@dataclass(frozen=True, slots=True)
class Constant:
    value: object
    ty: Type


Operand = Copy | Move | Constant


@dataclass(frozen=True, slots=True)
class Use:
    operand: Operand


@dataclass(frozen=True, slots=True)
class Ref:
    place: Place
    kind: RefKind
    call: int | None = None
    view: OptT | DynT | UnionT | FnT | None = None


@dataclass(frozen=True, slots=True)
class BinaryOp:
    op: str
    left: Operand
    right: Operand
    line: int


@dataclass(frozen=True, slots=True)
class UnaryOp:
    op: str
    operand: Operand
    line: int = 0


@dataclass(frozen=True, slots=True)
class Aggregate:
    ty: Type
    operands: tuple[Operand, ...]
    func: str | None = None


@dataclass(frozen=True, slots=True)
class Len:
    place: Place


@dataclass(frozen=True, slots=True)
class Fits:
    op: str
    operands: tuple[Operand, ...]


@dataclass(frozen=True, slots=True)
class ClassTest:
    place: Place
    cls: str


@dataclass(frozen=True, slots=True)
class Lookup:
    place: Place
    key: Operand
    kind: RefKind
    call: int | None = None


Rvalue = Use | Ref | Lookup | BinaryOp | UnaryOp | Aggregate | Len | ClassTest | Fits


@dataclass(frozen=True, slots=True)
class Step:
    operands: tuple[Operand, ...] = field(init=False, repr=False, compare=False)
    uses: tuple[Local, ...] = field(init=False, repr=False, compare=False)
    written: Place | None = field(init=False, repr=False, compare=False)
    defined: Local | None = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        node = cast(Statement | Terminator, self)
        object.__setattr__(self, "operands", operands_of(node))
        object.__setattr__(self, "uses", uses_of(node))
        target = target_of(node)
        object.__setattr__(self, "written", target)
        object.__setattr__(self, "defined", None if target is None else whole(target))


@dataclass(frozen=True, slots=True)
class Assign(Step):
    place: Place
    rvalue: Rvalue
    span: Span


@dataclass(frozen=True, slots=True)
class Drop(Step):
    place: Place
    span: Span
    flag: Local | None = None


@dataclass(frozen=True, slots=True)
class Delete(Step):
    place: Place
    span: Span
    explicit: bool = False
    hidden: bool = False


@dataclass(frozen=True, slots=True)
class Keep(Step):
    holder: Local
    place: Place
    span: Span


Statement = Assign | Drop | Delete | Keep


@dataclass(frozen=True, slots=True)
class Goto(Step):
    target: BlockId


@dataclass(frozen=True, slots=True)
class SwitchInt(Step):
    discr: Operand
    then: BlockId
    orelse: BlockId
    span: Span


@dataclass(frozen=True, slots=True)
class Raise:
    error: str | None
    chain: str = ""
    bare: bool = False


@dataclass(frozen=True, slots=True)
class Make:
    error: str


@dataclass(frozen=True, slots=True)
class Catch:
    errors: tuple[str, ...]
    guard: DerivedFn | None = None


Callee = Intrinsic | FnDef | Native | NewException | FormatField | Raise | Make | Catch


@dataclass(frozen=True, slots=True)
class Call(Step):
    callee: Callee
    args: tuple[Operand, ...]
    destination: Place | None
    target: BlockId
    id: int
    span: Span
    unwind: BlockId | None = None


@dataclass(frozen=True, slots=True)
class Assert(Step):
    cond: Operand
    message: str
    target: BlockId
    span: Span
    unwind: BlockId | None = None
    error: str = "AssertionError"


@dataclass(frozen=True, slots=True)
class Yield(Step):
    value: Operand
    target: BlockId
    span: Span
    unwind: BlockId | None = None
    delegated: bool = False


@dataclass(frozen=True, slots=True)
class Await(Step):
    future: Place
    timeout: Place | None
    destination: Place | None
    target: BlockId
    span: Span
    unwind: BlockId | None = None
    id: int = 0

    @property
    def args(self) -> tuple[Operand, ...]:
        return tuple(Copy(p) for p in (self.future, self.timeout) if p is not None)


@dataclass(frozen=True, slots=True)
class Resume(Step):
    pass


@dataclass(frozen=True, slots=True)
class Return(Step):
    pass


@dataclass(frozen=True, slots=True)
class MissingReturn(Step):
    span: Span


@dataclass(frozen=True, slots=True)
class Unreachable(Step):
    pass


Unwinding = Call | Assert | Yield | Await
Terminator = Goto | SwitchInt | Unwinding | Resume | Return | MissingReturn | Unreachable
Node = Statement | Terminator


@dataclass
class BasicBlock:
    statements: list[Statement] = field(default_factory=list)
    terminator: Terminator = field(default_factory=Unreachable)


@dataclass
class Body:
    name: str
    locals: list[LocalDecl]
    arg_count: int
    blocks: list[BasicBlock]
    span: Span
    asides: set[Local] = field(default_factory=set)
    finalized: frozenset[str] = frozenset()

    @property
    def ret(self) -> Type:
        return self.locals[0].ty


def project_type(ty: Type, proj: Projection, fields: Fields) -> Type:
    if isinstance(proj, Deref | Downcast):
        return proj.ty if isinstance(proj, Downcast) else ty
    if isinstance(proj, Index):
        assert isinstance(ty, ListT)
        return ty.elem
    if parted(ty):
        return parts_of(ty)[int(proj.name)]
    if isinstance(ty, OptT | UnionT):
        return variant_type(ty, proj.name)
    if isinstance(ty, SetT):
        ty = DictT(ty.elem, ty.elem)
    if isinstance(ty, DictT):
        return dict_fields(ty)[proj.name]
    assert isinstance(ty, ClassT | DynT)
    return fields[ty.name][proj.name]


def projected(ty: Type, place: Place, fields: Fields) -> Type:
    for proj in place.projection:
        ty = project_type(ty, proj, fields)
    return ty


def place_type(body: "Body", place: Place, fields: Fields) -> Type:
    return projected(body.locals[place.local].ty, place, fields)


def is_reference(body: "Body", place: Place) -> bool:
    return body.locals[place.local].ref is not None and not place.projection


def successors(term: Terminator) -> list[BlockId]:
    if isinstance(term, Goto):
        return [term.target]
    if isinstance(term, SwitchInt):
        return [term.then, term.orelse]
    if isinstance(term, Unwinding):
        return [term.target, *[u for u in [term.unwind] if u is not None]]
    return []


def unwind_of(term: Terminator) -> BlockId | None:
    return term.unwind if isinstance(term, Unwinding) else None


def operand_places(op: Operand) -> list[Place]:
    return [op.place] if isinstance(op, Copy | Move) else []


def rvalue_operands(rv: Rvalue) -> tuple[Operand, ...]:
    if isinstance(rv, Use):
        return (rv.operand,)
    if isinstance(rv, BinaryOp):
        return (rv.left, rv.right)
    if isinstance(rv, UnaryOp):
        return (rv.operand,)
    if isinstance(rv, Aggregate | Fits):
        return rv.operands
    return (rv.key,) if isinstance(rv, Lookup) else ()


def node_operands(node: Statement | Terminator) -> tuple[Operand, ...]:
    return node.operands


def operands_of(node: Statement | Terminator) -> tuple[Operand, ...]:
    if isinstance(node, Assign):
        return rvalue_operands(node.rvalue)
    if isinstance(node, SwitchInt):
        return (node.discr,)
    if isinstance(node, Call | Await):
        return node.args
    if isinstance(node, Assert):
        return (node.cond,)
    return (node.value,) if isinstance(node, Yield) else ()


def borrow_of(node: Statement | Terminator) -> Ref | Lookup | None:
    return node.rvalue if isinstance(node, Assign) and isinstance(node.rvalue, Ref | Lookup) else None


def lent_to_change(blocks: list[BasicBlock]) -> set[Local]:
    borrowed = [borrow_of(s) for block in blocks for s in block.statements]
    return {b.place.local for b in borrowed if b is not None and b.kind is RefKind.MUT}


def called_function(node: Statement | Terminator) -> str | None:
    return node.callee.name if isinstance(node, Call) and isinstance(node.callee, FnDef) else None


def target_of(node: Statement | Terminator) -> Place | None:
    if isinstance(node, Assign):
        return node.place
    return node.destination if isinstance(node, Call | Await) else None


def node_places(node: Statement | Terminator) -> tuple[tuple[Place, ...], Place | None]:
    reads = [p for op in node_operands(node) for p in operand_places(op)]
    if isinstance(node, Assign) and isinstance(node.rvalue, Ref | Lookup | Len | ClassTest):
        reads.append(node.rvalue.place)
    if isinstance(node, Keep):
        reads.append(node.place)
    return tuple(reads), node.place if isinstance(node, Drop | Delete) else target_of(node)


def indexed(place: Place) -> list[tuple[Place, Index]]:
    return [
        (Place(place.local, place.projection[:k]), proj)
        for k, proj in enumerate(place.projection)
        if isinstance(proj, Index) and proj.checked
    ]


def show_place(p: Place) -> str:
    text = f"_{p.local}"
    for proj in p.projection:
        if isinstance(proj, Deref):
            text = f"(*{text})"
        elif isinstance(proj, Field):
            text = f"{text}.{proj.name}"
        elif isinstance(proj, Downcast):
            text = f"({text} as {show(proj.ty)})"
        else:
            text = f"{text}[_{proj.local}]"
    return text


def show_operand(op: Operand) -> str:
    if isinstance(op, Copy):
        return f"copy {show_place(op.place)}"
    if isinstance(op, Move):
        return f"move {show_place(op.place)}"
    return f"const {op.value!r}"


def show_rvalue(rv: Rvalue) -> str:
    if isinstance(rv, Ref | Lookup):
        prefix = "&mut " if rv.kind is RefKind.MUT else "&"
        key = f"[{show_operand(rv.key)}]?" if isinstance(rv, Lookup) else ""
        return prefix + show_place(rv.place) + key
    if isinstance(rv, Len | ClassTest):
        place = show_place(rv.place)
        return f"Len({place})" if isinstance(rv, Len) else f"IsInstance({place}, {rv.cls})"
    if isinstance(rv, Aggregate | Fits):
        name = show(rv.ty) if isinstance(rv, Aggregate) else f"Fits{rv.op}"
        return f"{name}({', '.join(map(show_operand, rv.operands))})"
    if isinstance(rv, BinaryOp):
        return f"{rv.op}({show_operand(rv.left)}, {show_operand(rv.right)})"
    if isinstance(rv, UnaryOp):
        return f"{rv.op}({show_operand(rv.operand)})"
    return show_operand(rv.operand)


def edges(normal: str, term: Unwinding) -> str:
    if term.unwind is None:
        return f"bb{term.target}"
    return f"[{normal}: bb{term.target}, unwind: bb{term.unwind}]"


def show_suspension(term: Yield | Await) -> str:
    if isinstance(term, Yield):
        return f"yield({show_operand(term.value)}) -> {edges('resume', term)}"
    dest = f"{show_place(term.destination)} = " if term.destination else ""
    limit = f" within {show_place(term.timeout)}" if term.timeout else ""
    return f"{dest}await {show_place(term.future)}{limit} -> {edges('ready', term)}"


def show_callee(term: Call) -> str:
    callee = term.callee
    if isinstance(callee, FormatField | Intrinsic):
        return "format" if isinstance(callee, FormatField) else callee.value
    if isinstance(callee, Raise):
        return f"raise {callee.error or ''}".rstrip()
    if isinstance(callee, Make | NewException):
        return f"make {callee.error}"
    if isinstance(callee, Inline):
        return callee.c
    return f"catch {' | '.join(callee.errors)}" if isinstance(callee, Catch) else callee.name


def show_terminator(term: Terminator) -> str:
    if isinstance(term, Call):
        dest = f"{show_place(term.destination)} = " if term.destination else ""
        args = ", ".join(map(show_operand, term.args))
        return f"{dest}{show_callee(term)}({args}) -> {edges('return', term)}"
    if isinstance(term, SwitchInt):
        return f"switchInt({show_operand(term.discr)}) -> [true: bb{term.then}, false: bb{term.orelse}]"
    if isinstance(term, Assert):
        return f"assert({show_operand(term.cond)}) -> {edges('success', term)}"
    if isinstance(term, Yield | Await):
        return show_suspension(term)
    if isinstance(term, Goto):
        return f"goto -> bb{term.target}"
    return type(term).__name__.lower()


def show_body(body: Body) -> str:
    lines = [f"fn {body.name}"]
    for i, decl in enumerate(body.locals):
        ref = {RefKind.SHARED: "&", RefKind.MUT: "&mut "}[decl.ref] if decl.ref else ""
        lines.append(f"    let _{i}: {ref}{show(decl.ty)}; {decl.kind.name.lower()} {decl.name or ''}".rstrip())
    for b, block in enumerate(body.blocks):
        lines.append(f"    bb{b}: {{")
        for stmt in block.statements:
            if isinstance(stmt, Drop):
                when = "" if stmt.flag is None else f" if _{stmt.flag}"
                lines.append(f"        drop({show_place(stmt.place)}){when};")
            elif isinstance(stmt, Delete):
                lines.append(f"        delete({show_place(stmt.place)});")
            elif isinstance(stmt, Keep):
                lines.append(f"        keep(_{stmt.holder}, {show_place(stmt.place)});")
            else:
                lines.append(f"        {show_place(stmt.place)} = {show_rvalue(stmt.rvalue)};")
        lines.append(f"        {show_terminator(block.terminator)};")
        lines.append("    }")
    return "\n".join(lines)


def narrowed_whole(body: Body, place: Place) -> bool:
    projection = place.projection[1:] if place.projection[:1] == (Deref(),) else place.projection
    return moves_whole(body, Place(place.local, projection)) and bool(projection)


def moves_whole(body: Body, place: Place) -> bool:
    ty, steps = body.locals[place.local].ty, place.projection
    if isinstance(ty, OptT) and steps[:1] == (Field("val"),):
        ty, steps = ty.inner, steps[1:]
    return not steps or (isinstance(ty, UnionT) and len(steps) == 1 and steps[0] in map(Field, variant_fields(ty)))


def movable(body: Body, place: Place) -> bool:
    decl = body.locals[place.local]
    temporary = decl.kind is Kind.TEMP and decl.ref is None and not isinstance(decl.ty, DynT)
    return moves_whole(body, place) or (temporary and all(isinstance(p, Field) for p in place.projection))


def moves_part(body: Body, place: Place, fields: Fields) -> bool:
    decl = body.locals[place.local]
    if decl.ref is not None or decl.kind not in (Kind.LOCAL, Kind.OWN) or not place.projection:
        return False
    holders = [place_type(body, Place(place.local, place.projection[:k]), fields) for k in range(len(place.projection))]
    held = all(parted(t) or (isinstance(t, ClassT) and t.name not in body.finalized) for t in holders)
    return held and all(isinstance(p, Field) for p in place.projection)


def ending_at(statements: list[Statement], k: int) -> Local | None:
    place = node_places(statements[k])[1] if isinstance(statements[k], Drop | Delete) else None
    ended = any(isinstance(s, Delete) and s.hidden and s.place == place for s in statements[k : k + 2])
    return None if place is None or not ended else place.local


def lasting(blocks: list[BasicBlock], held: Container[Local | None]) -> None:
    for block in blocks:
        stated = block.statements
        block.statements = [s for k, s in enumerate(stated) if ending_at(stated, k) not in held]


def whole(place: Place) -> Local | None:
    return place.local if not place.projection else None


def uses_of(node: Statement | Terminator) -> tuple[Local, ...]:
    if isinstance(node, Drop | Delete) and not node.place.projection:
        return ()
    places, target = node_places(node)
    used = {local for p in places for local in p.locals()}
    return tuple(used.union(target.locals()) if target is not None and target.projection else used)


def span_of_node(node: Statement | Terminator) -> Span:
    assert not isinstance(node, Goto | Resume | Return | Unreachable)
    return node.span


def replaced(locals: list[LocalDecl], statements: list[Statement]) -> set[int]:
    return {
        k
        for k, (old, new) in enumerate(pairwise(statements), 1)
        if isinstance(old, Drop) and isinstance(new, Assign) and isinstance(new.rvalue, Use)
        if old.flag is None and old.place == new.place and locals[new.place.local].kind is Kind.GLOBAL
    }


def nodes(body: Body) -> list[Node]:
    return [node for block in body.blocks for node in [*block.statements, block.terminator]]


def assigns(body: Body) -> list[Assign]:
    return [node for node in nodes(body) if isinstance(node, Assign)]

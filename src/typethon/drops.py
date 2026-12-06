import dataclasses

from typethon.borrowck import moves_whole
from typethon.dataflow import solve, states_before
from typethon.mir import (
    Assign,
    BasicBlock,
    BlockId,
    Body,
    Call,
    Constant,
    Drop,
    Field,
    Goto,
    Local,
    LocalDecl,
    Move,
    Place,
    Statement,
    Terminator,
    Use,
    place_type,
    rvalue_operands,
    unwind_of,
)
from typethon.types import BOOL, ClassT, Fields, Kind, OptT, TupleT, Type, is_copy

Path = tuple[Local, tuple[str, ...]]
Paths = frozenset[Path]
State = tuple[Paths, Paths] | None
Tree = dict[tuple[object, ...], BlockId]


def field_path(place: Place) -> Path | None:
    if all(isinstance(p, Field) for p in place.projection):
        return place.local, tuple(p.name for p in place.projection if isinstance(p, Field))
    return None


def moved_path(body: Body, place: Place) -> Path | None:
    return (place.local, ()) if moves_whole(body, place) else field_path(place)


def within(path: Path, root: Path) -> bool:
    return path[0] == root[0] and path[1][: len(root[1])] == root[1]


def path_place(path: Path) -> Place:
    return Place(path[0], tuple(Field(name) for name in path[1]))


def moves(body: Body, node: Statement | Terminator) -> list[Path]:
    if isinstance(node, Drop):
        return [p for p in [field_path(node.place)] if p is not None]
    ops = (
        rvalue_operands(node.rvalue) if isinstance(node, Assign) else list(node.args) if isinstance(node, Call) else []
    )
    return [p for op in ops if isinstance(op, Move) for p in [moved_path(body, op.place)] if p is not None]


def assigns(node: Statement | Terminator) -> list[Path]:
    place = node.place if isinstance(node, Assign) else node.destination if isinstance(node, Call) else None
    path = None if place is None else field_path(place)
    return [] if path is None else [path]


def tracked_paths(body: Body) -> Paths:
    owned = {i for i, decl in enumerate(body.locals) if i and decl.owns_heap}
    paths: set[Path] = {(i, ()) for i in owned}
    for block in body.blocks:
        for node in [*block.statements, block.terminator]:
            for local, names in moves(body, node):
                if local in owned:
                    paths.update((local, names[:k]) for k in range(len(names) + 1))
    return frozenset(paths)


class MaybeInit:
    backward = False

    def __init__(self, body: Body, paths: Paths) -> None:
        self.body = body
        self.paths = paths

    def under(self, roots: list[Path]) -> Paths:
        return frozenset(p for p in self.paths for root in roots if within(p, root))

    def bottom(self) -> State:
        return None

    def boundary(self) -> State:
        params = frozenset(p for p in self.paths if 1 <= p[0] <= self.body.arg_count)
        return params, self.paths - params

    def join(self, a: State, b: State) -> State:
        if a is None or b is None:
            return a or b
        return a[0] | b[0], a[1] | b[1]

    def transfer(self, state: State, node: Statement | Terminator) -> State:
        return self.effect(state, node, assigns(node))

    def unwind(self, state: State, node: Terminator, cleanup: BlockId) -> State:
        return self.effect(state, node, [])

    def effect(self, state: State, node: Statement | Terminator, assigned: list[Path]) -> State:
        if state is None:
            return None
        killed, born = self.under(moves(self.body, node)), self.under(assigned)
        return (state[0] - killed) | born, (state[1] | killed) - born


class DropElaborator:
    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields
        self.analysis = MaybeInit(body, tracked_paths(body))
        self.entry = solve(body, self.analysis)
        self.flags: dict[Path, Local] = {}

    def flag(self, path: Path) -> Local:
        if path not in self.flags:
            source = f"whether {self.body.locals[path[0]].text} still needs a drop"
            self.body.locals.append(LocalDecl(BOOL, Kind.TEMP, source))
            self.flags[path] = len(self.body.locals) - 1
        return self.flags[path]

    def members(self, path: Path) -> list[tuple[str, Type]]:
        ty = place_type(self.body, path_place(path), self.fields)
        if isinstance(ty, TupleT):
            return [(str(i), e) for i, e in enumerate(ty.elems)]
        if isinstance(ty, OptT):
            return [("val", ty.inner)]
        assert isinstance(ty, ClassT)
        return list(self.fields[ty.name].items())

    def open(self, path: Path, state: tuple[Paths, Paths], drop: Drop) -> list[Statement]:
        inited, uninited = state
        if path not in inited:
            return []
        flag = self.flag(path) if path in uninited else None
        below = self.analysis.under([path]) - {path}
        if not below & uninited:
            return [Drop(path_place(path), drop.span, flag)]
        out: list[Statement] = []
        for name, t in self.members(path):
            child = (path[0], (*path[1], name))
            if child in self.analysis.paths:
                out += self.open(child, state, drop)
            elif not is_copy(t):
                out.append(Drop(path_place(child), drop.span, flag))
        return out

    def elaborate(self, drop: Drop, state: State) -> list[Statement]:
        root = field_path(drop.place)
        if state is None:
            return []
        if root is None or root not in self.analysis.paths:
            return [drop]
        return self.open(root, state, drop)

    def updates(self, killed: list[Path], born: list[Path]) -> list[Statement]:
        clear = [(f, False) for path, f in self.flags.items() if any(within(path, root) for root in killed)]
        mark = [(f, True) for path, f in self.flags.items() if any(within(path, root) for root in born)]
        return [Assign(Place(f), Use(Constant(value, BOOL)), self.body.span) for f, value in [*clear, *mark]]

    def rewrite(self, block: BasicBlock, states: list[State]) -> None:
        out: list[Statement] = []
        for stmt, state in zip(block.statements, states, strict=False):
            if isinstance(stmt, Drop):
                out += self.elaborate(stmt, state)
                out += self.updates(moves(self.body, stmt), [])
            else:
                out += [stmt, *self.updates(moves(self.body, stmt), assigns(stmt))]
        out += self.updates(moves(self.body, block.terminator), [])
        block.statements = out
        born = self.updates([], assigns(block.terminator))
        if born and isinstance(block.terminator, Call):
            self.body.blocks.append(BasicBlock(born, Goto(block.terminator.target)))
            block.terminator = dataclasses.replace(block.terminator, target=len(self.body.blocks) - 1)

    def unwind_states(self) -> list[tuple[BasicBlock, BlockId, State]]:
        edges: list[tuple[BasicBlock, BlockId, State]] = []
        for b, block in enumerate(self.body.blocks):
            cleanup = unwind_of(block.terminator)
            if cleanup is not None:
                before = states_before(self.body, self.analysis, self.entry, b)[-1]
                edges.append((block, cleanup, self.analysis.unwind(before, block.terminator, cleanup)))
        return edges

    def drop_tree(self, live: list[Drop], base: BlockId, state: tuple[Paths, Paths], tree: Tree) -> BlockId:
        target, key = base, ()
        for drop in live:
            local = drop.place.local
            key = (*key, local, *(frozenset(p for p in part if p[0] == local) for part in state))
            if key not in tree:
                self.body.blocks.append(BasicBlock([drop], Goto(target)))
                tree[key] = len(self.body.blocks) - 1
            target = tree[key]
        return target

    def build_drop_trees(self) -> None:
        edges = self.unwind_states()
        bases = list(dict.fromkeys(base for _, base, _ in edges))
        pending = {base: [d for d in self.body.blocks[base].statements if isinstance(d, Drop)] for base in bases}
        for base in bases:
            self.body.blocks[base].statements = []
        rank: dict[Local, int] = {}
        trees: dict[BlockId, Tree] = {base: {} for base in bases}
        for block, base, state in edges:
            if state is not None:
                live = [d for d in pending[base] if (d.place.local, ()) in state[0]]
                for d in live:
                    rank.setdefault(d.place.local, len(rank))
                live.sort(key=lambda d: rank[d.place.local])
                unwind = self.drop_tree(live, base, state, trees[base])
                block.terminator = dataclasses.replace(block.terminator, unwind=unwind)
        if edges:
            self.entry = solve(self.body, self.analysis)

    def run(self) -> None:
        self.build_drop_trees()
        blocks = list(enumerate(self.body.blocks))
        staged = [(block, states_before(self.body, self.analysis, self.entry, b)) for b, block in blocks]
        for block, states in staged:
            for stmt, state in zip(block.statements, states, strict=False):
                if isinstance(stmt, Drop):
                    self.elaborate(stmt, state)
        for block, states in staged:
            self.rewrite(block, states)
        start = self.analysis.boundary()
        assert start is not None
        entry = [
            Assign(Place(f), Use(Constant(path in start[0], BOOL)), self.body.span) for path, f in self.flags.items()
        ]
        self.body.blocks[0].statements[:0] = entry


def elaborate_drops(bodies: list[Body], fields: Fields) -> None:
    for body in bodies:
        DropElaborator(body, fields).run()

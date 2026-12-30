import dataclasses

from typethon.middle.types import BOOL, ClassT, Fields, IterT, Kind, OptT, Type, UnionT, is_copy, parted, parts_of
from typethon.mir.body import (
    Assign,
    Await,
    BasicBlock,
    BlockId,
    Body,
    Call,
    Constant,
    Delete,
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
    moves_whole,
    node_operands,
    place_type,
    unwind_of,
)
from typethon.mir.dataflow import join_reached, solve, states_before

Path = tuple[Local, tuple[str, ...]]
Paths = int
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
    if isinstance(node, Drop | Delete):
        return [p for p in [field_path(node.place)] if p is not None]
    return [
        p for op in node_operands(node) if isinstance(op, Move) for p in [moved_path(body, op.place)] if p is not None
    ]


def assigns(node: Statement | Terminator) -> list[Path]:
    place = node.written
    path = None if place is None else field_path(place)
    return [] if path is None else [path]


def opened_names(body: Body, node: Statement | Terminator, path: Path, fields: Fields) -> tuple[str, ...]:
    if isinstance(node, Drop | Delete):
        for k in range(len(path[1])):
            if isinstance(place_type(body, path_place((path[0], path[1][:k])), fields), OptT | UnionT):
                return path[1][:k]
    return path[1]


def tracked_paths(body: Body, fields: Fields) -> list[Path]:
    owned = {i for i, decl in enumerate(body.locals) if decl.owns_heap}
    paths: dict[Path, None] = {(i, ()): None for i in sorted(owned)}
    for block in body.blocks:
        for node in [*block.statements, block.terminator]:
            for path in moves(body, node):
                local, names = path[0], opened_names(body, node, path, fields)
                if local in owned:
                    paths.update(((local, names[:k]), None) for k in range(len(names) + 1))
    return list(paths)


def set_bits(mask: int) -> list[int]:
    bits: list[int] = []
    while mask:
        low = mask & -mask
        bits.append(low.bit_length() - 1)
        mask ^= low
    return bits


def after(state: tuple[Paths, Paths], killed: Paths, born: Paths) -> tuple[Paths, Paths]:
    if not killed | born:
        return state
    return (state[0] & ~killed) | born, (state[1] | killed) & ~born


class MaybeInit:
    backward = False

    def __init__(self, body: Body, paths: list[Path]) -> None:
        self.body = body
        self.paths = paths
        self.bit = {path: 1 << i for i, path in enumerate(paths)}
        self.by_local: dict[Local, list[Path]] = {}
        for path in paths:
            self.by_local.setdefault(path[0], []).append(path)
        self.masks: dict[Path, Paths] = {}
        self.known: dict[int, tuple[Paths, Paths]] = {}
        self.everything = (1 << len(paths)) - 1

    def has(self, mask: Paths, path: Path) -> bool:
        return bool(mask & self.bit.get(path, 0))

    def local_mask(self, local: Local) -> Paths:
        return self.under([(local, ())])

    def under(self, roots: list[Path]) -> Paths:
        mask = 0
        for root in roots:
            if root not in self.masks:
                self.masks[root] = sum(self.bit[p] for p in self.by_local.get(root[0], []) if within(p, root))
            mask |= self.masks[root]
        return mask

    def bottom(self) -> State:
        return None

    def boundary(self) -> State:
        params = sum(self.bit[p] for p in self.paths if 1 <= p[0] <= self.body.arg_count)
        return params, self.everything & ~params

    def join(self, a: State, b: State) -> State:
        return join_reached(a, b, lambda x, y: (x[0] | y[0], x[1] | y[1]))

    def transfer(self, state: State, node: Statement | Terminator) -> State:
        return self.effect(state, node, assigns(node))

    def unwind(self, state: State, node: Terminator, cleanup: BlockId) -> State:
        return self.effect(state, node, [])

    def effect(self, state: State, node: Statement | Terminator, assigned: list[Path]) -> State:
        if state is None:
            return None
        return after(state, self.under(moves(self.body, node)), self.under(assigned))

    def summary(self, state: State, block: BasicBlock) -> State:
        if state is None:
            return None
        found = self.known.get(id(block))
        if found is None:
            killed = born = 0
            for node in block.statements:
                gone, made = self.under(moves(self.body, node)), self.under(assigns(node))
                killed, born = killed | gone, (born & ~gone) | made
            found = self.known[id(block)] = (killed, born)
        return after(state, *found)


class DropElaborator:
    def __init__(self, body: Body, fields: Fields) -> None:
        self.body = body
        self.fields = fields
        self.analysis = MaybeInit(body, tracked_paths(body, fields))
        self.entry = solve(body, self.analysis)
        self.flags: dict[Path, Local] = {}

    def flag(self, path: Path) -> Local:
        if path not in self.flags:
            held = self.body.locals[path[0]]
            self.body.locals.append(LocalDecl(BOOL, Kind.TEMP, lambda: f"whether {held.text} still needs a drop"))
            self.flags[path] = len(self.body.locals) - 1
        return self.flags[path]

    def members(self, path: Path) -> list[tuple[str, Type]]:
        ty = place_type(self.body, path_place(path), self.fields)
        if parted(ty):
            return [(str(i), e) for i, e in enumerate(parts_of(ty))]
        if isinstance(ty, OptT):
            return [("val", ty.inner)]
        assert isinstance(ty, ClassT)
        return list(self.fields[ty.name].items())

    def open(self, path: Path, state: tuple[Paths, Paths], drop: Drop) -> list[Statement]:
        inited, uninited = state
        if not self.analysis.has(inited, path):
            return []
        flag = self.flag(path) if self.analysis.has(uninited, path) else None
        below = self.analysis.under([path]) & ~self.analysis.bit[path]
        if not below & uninited:
            return [Drop(path_place(path), drop.span, flag)]
        out: list[Statement] = []
        for name, t in self.members(path):
            child = (path[0], (*path[1], name))
            if child in self.analysis.bit:
                out += self.open(child, state, drop)
            elif not is_copy(t):
                out.append(Drop(path_place(child), drop.span, flag))
        return out

    def elaborate(self, drop: Drop, state: State) -> list[Statement]:
        root = field_path(drop.place)
        if state is None:
            return []
        if root is None or root not in self.analysis.bit:
            return [drop]
        return self.open(root, state, drop)

    def updates(self, killed: list[Path], born: list[Path]) -> list[Statement]:
        clear = [(f, False) for path, f in self.flags.items() if any(within(path, root) for root in killed)]
        mark = [(f, True) for path, f in self.flags.items() if any(within(path, root) for root in born)]
        return [Assign(Place(f), Use(Constant(value, BOOL)), self.body.span) for f, value in [*clear, *mark]]

    def opened(self, block: BasicBlock, states: list[State]) -> list[list[Statement] | None]:
        pairs = zip(block.statements, states, strict=False)
        return [self.elaborate(stmt, state) if isinstance(stmt, Drop) else None for stmt, state in pairs]

    def rewrite(self, block: BasicBlock, opened: list[list[Statement] | None]) -> None:
        out: list[Statement] = []
        for stmt, drops in zip(block.statements, opened, strict=True):
            if drops is not None:
                out += drops
                out += self.updates(moves(self.body, stmt), [])
            else:
                out += [stmt, *self.updates(moves(self.body, stmt), assigns(stmt))]
        out += self.updates(moves(self.body, block.terminator), [])
        block.statements = out
        born = self.updates([], assigns(block.terminator))
        if born and isinstance(block.terminator, Call | Await):
            self.body.blocks.append(BasicBlock(born, Goto(block.terminator.target)))
            block.terminator = dataclasses.replace(block.terminator, target=len(self.body.blocks) - 1)

    def cleanup_edges(self) -> list[tuple[BasicBlock, BlockId, State]]:
        bases = {unwind_of(block.terminator) for block in self.body.blocks}
        edges: list[tuple[BasicBlock, BlockId, State]] = []
        for b, block in enumerate(self.body.blocks):
            term = block.terminator
            cleanup = term.target if isinstance(term, Goto) and term.target in bases else unwind_of(term)
            if cleanup is not None:
                before = states_before(self.body, self.analysis, self.entry, b)[-1]
                edges.append((block, cleanup, self.analysis.unwind(before, term, cleanup)))
        return edges

    def drop_tree(self, live: list[Drop], base: BlockId, state: tuple[Paths, Paths], tree: Tree) -> BlockId:
        target, key = base, ()
        for drop in live:
            local = drop.place.local
            key = (*key, local, *(part & self.analysis.local_mask(local) for part in state))
            if key not in tree:
                self.body.blocks.append(BasicBlock([drop], Goto(target)))
                tree[key] = len(self.body.blocks) - 1
            target = tree[key]
        return target

    def pending_drops(self, base: BlockId) -> dict[int, list[tuple[int, Drop]]]:
        by_bit: dict[int, list[tuple[int, Drop]]] = {}
        for i, d in enumerate(self.body.blocks[base].statements):
            root = (d.place.local, ())
            if isinstance(d, Drop) and root in self.analysis.bit:
                by_bit.setdefault(self.analysis.bit[root].bit_length() - 1, []).append((i, d))
        return by_bit

    def build_drop_trees(self) -> None:
        edges = self.cleanup_edges()
        bases = list(dict.fromkeys(base for _, base, _ in edges))
        pending = {base: self.pending_drops(base) for base in bases}
        for base in bases:
            taken = {i for drops in pending[base].values() for i, _ in drops}
            kept = self.body.blocks[base].statements
            self.body.blocks[base].statements = [s for i, s in enumerate(kept) if i not in taken]
        rank: dict[Local, int] = {}
        trees: dict[BlockId, Tree] = {base: {} for base in bases}
        for block, base, state in edges:
            if state is not None:
                live = [d for _, d in sorted(d for bit in set_bits(state[0]) for d in pending[base].get(bit, []))]
                for d in live:
                    rank.setdefault(d.place.local, len(rank))
                live.sort(key=lambda d: (isinstance(self.body.locals[d.place.local].ty, IterT), rank[d.place.local]))
                entry = self.drop_tree(live, base, state, trees[base])
                name = "target" if isinstance(block.terminator, Goto) else "unwind"
                block.terminator = dataclasses.replace(block.terminator, **{name: entry})
        if edges:
            self.entry = solve(self.body, self.analysis)

    def run(self) -> None:
        self.build_drop_trees()
        blocks = list(self.body.blocks)
        opened = [
            self.opened(block, states_before(self.body, self.analysis, self.entry, b)) for b, block in enumerate(blocks)
        ]
        for block, drops in zip(blocks, opened, strict=True):
            self.rewrite(block, drops)
        start = self.analysis.boundary()
        assert start is not None
        entry = [
            Assign(Place(f), Use(Constant(self.analysis.has(start[0], path), BOOL)), self.body.span)
            for path, f in self.flags.items()
        ]
        self.body.blocks[0].statements[:0] = entry


def elaborate_drops(bodies: list[Body], fields: Fields) -> None:
    for body in bodies:
        DropElaborator(body, fields).run()

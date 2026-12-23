import ast

from typethon.diagnostics.errors import span_of
from typethon.middle.format_spec import AS_IS, given_argument
from typethon.middle.program import (
    FOLD_ENDS,
    FOLDED,
    GATHERED,
    Collect,
    Gather,
    Intrinsic,
    Steps,
)
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    STR,
    EnumT,
    Kind,
    Mode,
    OptT,
    TupleT,
    immutable,
    is_copy,
)
from typethon.mir.body import (
    Aggregate,
    Assign,
    Constant,
    Copy,
    Deref,
    Keep,
    Local,
    Operand,
    Place,
    RefKind,
    Rvalue,
    UnaryOp,
    Use,
)
from typethon.mir.build_cursors import CursorBuilder
from typethon.mir.build_loops import moved


class DisplayBuilder(CursorBuilder):
    def into_ListComp(self, e: ast.expr, dest: Place) -> None:
        name, _, mode = self.prog.comprehensions[e]
        t = self.locals[self.vars[name]].ty
        start = (
            Aggregate(t, ())
            if mode in GATHERED
            else Use(Constant("" if mode is Gather.JOIN else mode is Gather.ALL, t))
        )
        local = self.comprehend(e, start)
        self.push(Assign(dest, Use(moved(Place(local), t)), span_of(e)))
        if self.locals[local].kind is Kind.GATHER:
            self.viewing(dest)

    def viewing(self, dest: Place | None) -> None:
        if dest is not None and not dest.projection and self.locals[dest.local].kind is Kind.TEMP:
            self.locals[dest.local].kind = Kind.VIEW

    def comprehend(self, e: ast.expr, start: Rvalue) -> Local:
        name, loop, _ = self.prog.comprehensions[e]
        local = self.vars[name]
        saved, self.scope = self.scope, []
        self.drop_owned(local, span_of(e))
        self.push(Assign(Place(local), start, span_of(e)))
        self.block([loop])
        self.scope = saved
        return local

    def fold(self, e: ast.Call, dest: Place | None) -> None:
        generator = e.args[0]
        assert isinstance(generator, ast.GeneratorExp)
        name, _, mode = self.prog.comprehensions[generator]
        acc, t = self.locals[self.vars[name]].ty, self.prog.types[e]
        start = self.operand(e.args[1]) if len(e.args) == 2 else Constant(0, INT)
        default = [self.operand(kw.value) for kw in e.keywords]
        begin = (
            Aggregate(acc, ())
            if isinstance(acc, OptT)
            else Aggregate(acc, (start, Constant(0.0, FLOAT)))
            if isinstance(acc, TupleT)
            else Use(start)
        )
        total, where = moved(Place(self.comprehend(generator, begin)), acc), span_of(e)
        dest = self.result_place(dest, t, e)
        if acc == t:
            self.push(Assign(dest, Use(total), where))
            return
        end = Intrinsic.FOLD_OR if default else FOLD_ENDS[mode]
        self.emit_call(end, [total, *default], dest, None, where)

    def stmt_Steps(self, s: Steps) -> None:
        self.block(s.body)

    def add_to(self, s: Collect, acc: Place, change: Intrinsic, parts: list[ast.expr]) -> None:
        call = self.next_call()
        ops = [*(self.apart(part, call) for part in parts[:-1]), self.operand(parts[-1], call)]
        ref = self.ref_to(acc, self.locals[acc.local].ty, RefKind.MUT, call, span_of(s))
        self.emit_call(change, [ref, *ops], None, call, span_of(s))
        self.end_statement(s)

    def apart(self, e: ast.expr, call: int) -> Operand:
        if self.prog.uses[e] is Mode.OWN:
            return self.value(e)
        t = self.ty(e)
        return self.value(e) if is_copy(t) else self.ref_to(self.temp_place(e), t, RefKind.SHARED, call, span_of(e))

    def lent_ref(self, value: ast.expr) -> Local:
        if isinstance(value, ast.Name):
            return self.variable(value)
        return self.held_ref(value)

    def lend_item(self, s: Collect, acc: Local) -> None:
        *keys, value = s.parts()
        where, call = span_of(s), self.next_call()
        ops = [self.apart(key, call) for key in keys]
        item = self.lent_ref(value)
        self.push(Keep(acc, Place(item, (Deref(),)), where))
        ref = self.ref_to(Place(acc), self.locals[acc].ty, RefKind.MUT, call, where)
        how = Intrinsic.DICT_SET_LENT if keys else Intrinsic.APPEND_LENT
        self.emit_call(how, [ref, *ops, Copy(Place(item))], None, call, where)
        self.end_statement(s)

    def stmt_Collect(self, s: Collect) -> None:
        local = self.vars[s.target]
        if s.parts()[-1] in self.prog.lent_items:
            self.lend_item(s, local)
            return
        if s.mode in (Gather.POUR, Gather.MERGE):
            moved_in = self.prog.uses[s.value] is Mode.OWN
            self.add_to(s, Place(local), Intrinsic.ABSORB if moved_in else Intrinsic.EXTEND, [s.value])
            return
        if s.mode is Gather.UNITE:
            self.add_to(s, Place(local), Intrinsic.UPDATE, [s.value])
            return
        if s.mode is Gather.JOIN:
            self.join_item(s, Place(local))
            return
        steps = GATHERED | FOLDED
        if s.mode not in steps:
            self.found(s, local)
            return
        self.add_to(s, Place(local), steps[s.mode], s.parts())

    def join_items(self, e: ast.Call, dest: Place | None) -> None:
        assert isinstance(e.func, ast.Attribute)
        sep = self.operand(e.func.value)
        flag = self.temp(BOOL, e)
        self.push(Assign(Place(flag), Use(Constant(True, BOOL)), span_of(e)))
        generator = e.args[0]
        self.joins[self.prog.comprehensions[generator][0]] = (sep, flag)
        self.into(generator, dest or Place(self.temp(STR, e)))

    def join_item(self, s: Collect, acc: Place) -> None:
        sep, flag = self.joins[s.target]

        def separate() -> None:
            target = self.ref_to(acc, STR, RefKind.MUT, None, span_of(s))
            self.emit_call(Intrinsic.STR_PUSH, [target, sep], None, None, span_of(s))

        self.diamond(Copy(Place(flag)), lambda: None, separate, span_of(s))
        self.push(Assign(Place(flag), Use(Constant(False, BOOL)), span_of(s)))
        self.add_to(s, acc, Intrinsic.STR_PUSH, [s.value])

    def found(self, s: Collect, local: Local) -> None:
        hit = self.test(s.value)
        if s.mode is Gather.ALL:
            miss = self.temp(BOOL, s.value)
            self.push(Assign(Place(miss), UnaryOp("Not", hit), span_of(s)))
            hit = Copy(Place(miss))
        self.end_statement(s)

        def stop() -> None:
            self.push(Assign(Place(local), Use(Constant(s.mode is Gather.ANY, BOOL)), span_of(s)))
            self.break_loop()

        self.diamond(hit, stop, lambda: None, span_of(s))

    def into_JoinedStr(self, e: ast.JoinedStr, dest: Place) -> None:
        roots = [(v, root) for v in e.values if (root := given_argument(v)) is not None]
        made = [k for k, (_, root) in enumerate(roots) if not isinstance(root, ast.Name | ast.Constant)]
        first = roots[: made[-1] + 1] if made and made[-1] else []
        early = {v: self.shown_piece(v, e) for v, root in first if not self.hold_given(root)}
        parts = [early.get(v) or self.shown_piece(v, e) for v in e.values]
        for _, root in first:
            self.given.pop(root, None)
        self.emit_call(Intrinsic.STR_BUILD, parts, dest, None, span_of(e))

    def shown_piece(self, v: ast.expr, e: ast.JoinedStr) -> Operand:
        return self.ref_to(self.piece(v), STR, RefKind.SHARED, None, span_of(e))

    def hold_given(self, root: ast.expr) -> bool:
        if root not in self.prog.types:
            return False
        t = self.ty(root)
        if immutable(t) and not isinstance(t, EnumT):
            return False
        place = self.temp_place(root) if is_copy(t) else self.address(root)
        if self.is_place(root) and not is_copy(t):
            held = self.ref_to(place, t, RefKind.SHARED, None, span_of(root))
            assert isinstance(held, Copy)
            place = held.place.project(Deref())
        self.given[root] = place
        return True

    def piece(self, v: ast.expr) -> Place:
        if isinstance(v, ast.FormattedValue) and self.prog.formats[v] == AS_IS and self.ty(v.value) == STR:
            return self.address(v.value)
        piece = self.temp(STR, v)
        if isinstance(v, ast.FormattedValue):
            self.emit_call(self.prog.formats[v], [self.shown(v.value)], Place(piece), None, span_of(v))
        else:
            assert isinstance(v, ast.Constant)
            self.push(Assign(Place(piece), Use(Constant(v.value, STR)), span_of(v)))
        self.scope.append(piece)
        return Place(piece)

    def into_List(self, e: ast.List | ast.Tuple | ast.Set, dest: Place) -> None:
        if not self.gathered(e, dest):
            self.aggregate_of(e, e.elts, dest)

    def gathered(self, e: ast.expr, dest: Place) -> bool:
        spread = e in self.prog.comprehensions
        if spread:
            self.into_ListComp(e, dest)
        return spread

    def aggregate_of(self, e: ast.expr, parts: list[ast.expr], dest: Place, func: str | None = None) -> None:
        self.aggregate(e, [self.operand(part) for part in parts], dest, func)

    def aggregate(self, e: ast.expr, ops: list[Operand], dest: Place, func: str | None = None) -> None:
        self.push(Assign(dest, Aggregate(self.prog.types[e], tuple(ops), func), span_of(e)))

    def into_Set(self, e: ast.Set, dest: Place) -> None:
        if e not in self.prog.frozen:
            self.into_List(e, dest)
            return
        t = self.prog.types[e]
        items = self.temp(t, e)
        self.into_List(e, Place(items))
        frozen = self.ref_to(Place(items), t, RefKind.SHARED, None, span_of(e))
        self.emit_call(Intrinsic.FROZEN_SET, [frozen], dest, None, span_of(e))
        self.scope.append(items)

    def into_Dict(self, e: ast.Dict, dest: Place) -> None:
        if self.gathered(e, dest):
            return
        ops: list[Operand] = []
        for k, v in zip(e.keys, e.values, strict=True):
            assert k is not None
            ops += [self.operand(k), self.operand(v)]
        self.aggregate(e, ops, dest)

    into_GeneratorExp = into_ListComp
    into_SetComp = into_ListComp
    into_DictComp = into_ListComp

    into_Tuple = into_List

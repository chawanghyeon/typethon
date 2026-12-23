import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.lower import loop_only
from typethon.middle.natives import COPIED
from typethon.middle.program import (
    FOLDED,
    GATHERED,
    Collect,
    Gather,
    Steps,
    Taking,
    accumulator,
    taken_from,
)
from typethon.middle.types import (
    BOOL,
    JSONV,
    STR,
    DictT,
    FrozenSetT,
    Kind,
    ListT,
    Mode,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    copied_items,
    dict_type,
    item_type,
    set_type,
    shared_items,
    show,
)
from typethon.syntax.astutil import (
    access_path,
    all_leaves,
    called,
    leaves,
    loaded,
    named,
    placed,
    source_text,
    starred,
    store_name,
)
from typethon.syntax.comprehensions import each_of, stored_pair
from typethon.syntax.scopes import Comprehension
from typethon.typeck.collect import float_fix
from typethon.typeck.context import CheckContext
from typethon.validate.syntax import (
    collected,
)

COLLECTED: dict[Gather, Type] = {Gather.ANY: BOOL, Gather.ALL: BOOL, Gather.JOIN: STR}
SPREAD_WHOLE: dict[type | None, Gather] = {
    ListT: Gather.POUR,
    **dict.fromkeys((SetT, FrozenSetT, DictT), Gather.UNITE),
}
SPREAD_INTO = {Gather.LIST: (Gather.POUR,), Gather.SET: (Gather.UNITE,)}


def held_any(t: Type) -> Type:
    return t.value if isinstance(t, DictT) else t


def comprehension_loop(e: Comprehension, name: str, mode: Gather) -> ast.For:
    value = collected(e)
    inner: ast.stmt = Collect(name, value, mode, value)
    for g in reversed(e.generators):
        for c in reversed(g.ifs):
            inner = placed(ast.If(test=c, body=[inner], orelse=[]), c)
        inner = placed(ast.For(target=g.target, iter=g.iter, body=[inner], orelse=[]), e)
    assert isinstance(inner, ast.For)
    return inner


class Displays(CheckContext):
    def start_displays(self) -> None:
        self.viewable, self.lenders, self.lent_items, self.lent_gathers = set(), set(), set(), set()
        self.displays, self.taken_once = {}, {}
        self.lending = set()
        self.only_read = set()

    def infer_ListComp(self, e: ast.ListComp, expected: Type | None, use: Mode) -> Type:
        return self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, Gather.LIST)

    def infer_GeneratorExp(self, e: ast.GeneratorExp, expected: Type | None, use: Mode) -> Type:
        mode = self.generators.get(e)
        if mode is None:
            raise error_at(
                e,
                Code.INVALID_CALL,
                "a generator expression can only be passed to sum, min, max, any, all, sorted, set or join",
            )
        return self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, mode)

    def infer_SetComp(self, e: ast.SetComp, expected: Type | None, use: Mode) -> Type:
        return self.comprehension(e, expected.elem if isinstance(expected, SetT) else None, Gather.SET)

    def infer_DictComp(self, e: ast.DictComp, expected: Type | None, use: Mode) -> Type:
        return self.comprehension(e, expected if isinstance(expected, DictT) else None, Gather.DICT)

    def comprehension(self, e: Comprehension, elem: Type | None, mode: Gather) -> Type:
        if any(g.is_async for g in e.generators):
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, "async comprehensions are not supported")
        if mode in (Gather.ANY, Gather.ALL) and len(e.generators) != 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{mode.value}` takes a generator with one `for`")
        name = f"$c{self.fresh()}"
        if len(e.generators) == 1 and isinstance(e.generators[0].target, ast.Name):
            self.taken_once[name] = e.generators[0].target.id
        return self.lending_in(
            self.lent_parts(e, mode), lambda: self.gathered(e, name, comprehension_loop(e, name, mode), mode, elem)
        )

    def lending_in(self, parts: list[ast.expr], build: Callable[[], Type]) -> Type:
        names, held = self.lenders, self.lending
        self.lenders, self.lending = {*names, *(p.id for p in parts if isinstance(p, ast.Name))}, {*held, *parts}
        try:
            return build()
        finally:
            self.lenders, self.lending = names, held

    def lent_parts(self, e: Comprehension, mode: Gather) -> list[ast.expr]:
        if e not in self.viewable:
            return []
        if mode is Gather.LIST and isinstance(e, ast.ListComp):
            return leaves(e.elt)
        return leaves(e.value) if mode is Gather.DICT and isinstance(e, ast.DictComp) else []

    def gathered(self, e: ast.expr, name: str, steps: ast.stmt, mode: Gather, elem: Type | None) -> Type:
        self.collected[name] = COLLECTED.get(mode, elem)
        self.strict += 1
        try:
            self.stmt(steps)
        finally:
            self.strict -= 1
        t = self.collected.pop(name)
        assert t is not None
        result = ListT(t) if mode is Gather.LIST else set_type(t, e) if mode is Gather.SET else t
        kind = Kind.GATHER if name in self.lent_gathers else Kind.LOCAL
        self.define_local(name, accumulator(mode, result), source_text(e), kind)
        self.comprehensions[e] = (name, steps, mode)
        return result

    def stmt_Steps(self, s: Steps) -> None:
        self.block(s.body)

    def spread(self, e: ast.List | ast.Set | ast.Dict, elem: Type | None, mode: Gather) -> Type:
        name = f"$c{self.fresh()}"
        if isinstance(e, ast.Dict):
            body = [self.spread_entry(name, k, v) for k, v in zip(e.keys, e.values, strict=True)]
        else:
            body = [self.spread_item(name, part, mode) for part in e.elts]
        return self.gathered(e, name, Steps(body, e), mode, elem)

    def spread_entry(self, name: str, key: ast.expr | None, value: ast.expr) -> ast.stmt:
        if key is None:
            return Collect(name, value, Gather.MERGE, value)
        return Collect(name, placed(ast.Tuple([key, value], ast.Load()), key), Gather.DICT, key)

    def spread_item(self, name: str, part: ast.expr, mode: Gather) -> ast.stmt:
        if not isinstance(part, ast.Starred):
            return Collect(name, part, mode, part)
        value = part.value
        whole = SPREAD_WHOLE.get(self.spread_kind(value))
        if whole is not None and whole in SPREAD_INTO[mode]:
            return Collect(name, value, whole, part)
        item = self.starred_item(part, value)
        add = Collect(name, loaded(item, part), mode, part)
        return placed(ast.For(store_name(item, part), value, [add], []), part)

    def starred_item(self, part: ast.AST, value: ast.expr) -> str:
        item = f"$s{self.fresh()}"
        self.taken |= {item: taken_from(part, value, Taking.LISTS)}
        return item

    def spread_kind(self, value: ast.expr) -> type | None:
        if isinstance(value, ast.Tuple) or loop_only(value) or named(value, self.enums):
            return None
        t = self.iterated(value)
        self.prechecked.add(value)
        return type(t)

    def unite(self, s: Collect) -> None:
        prior, t = self.collected[s.target], self.iterated(s.value)
        elem = item_type(t)
        if prior in (None, elem):
            self.collected[s.target] = elem
            self.uses[s.value] = Mode.READ
            return
        s.value = self.item_by_item(s)
        self.expr(s.value, ListT(prior), Mode.READ)

    def item_by_item(self, s: Collect) -> ast.ListComp:
        item = self.starred_item(s, s.value)
        loop = [each_of(item, s.value, s)]
        return placed(ast.ListComp(loaded(item, s), loop), s)

    def entry_by_entry(self, s: Collect) -> ast.DictComp:
        key, value = self.starred_item(s, s.value), self.starred_item(s, s.value)
        pair = stored_pair(key, value, s)
        entries = placed(ast.Call(placed(ast.Attribute(s.value, "items", ast.Load()), s), [], []), s)
        loop = [ast.comprehension(pair, entries, [], 0)]
        return placed(ast.DictComp(loaded(key, s), loaded(value, s), loop), s)

    def pour(self, s: Collect) -> None:
        prior = self.collected[s.target]
        merge = s.mode is Gather.MERGE
        t = self.iterated(s.value)
        if merge and t == JSONV:
            s.value = called("$json_entries", [s.value], s.value)
            t = self.iterated(s.value)
        if merge and isinstance(t, DictT):
            elem: Type = t
        elif not merge and isinstance(t, ListT) and not isinstance(t, VarTupleT):
            elem = t.elem
        else:
            what = "`**` takes a dict" if merge else "`*` takes a list"
            raise error_at(s, Code.INVALID_ARGUMENT_TYPE, f"{what}, got {show(t)}")
        if prior is not None and elem != prior:
            if held_any(prior) != JSONV:
                message = f"items must share one type, got {show(prior)} and {show(elem)}"
                raise error_at(s, Code.MISMATCHED_TYPES, message)
            s.value = self.entry_by_entry(s) if merge else self.item_by_item(s)
            self.expr(s.value, prior if merge else ListT(prior), Mode.OWN)
            return
        self.collected[s.target] = elem
        lent = not shared_items(t) or self.is_variable_place(s.value)
        self.uses[s.value] = Mode.READ if lent else Mode.OWN
        if lent:
            copied_items(t, s, f"`{'**' if merge else '*'}{source_text(s.value)}`")

    def stmt_Collect(self, s: Collect) -> None:
        if s.mode in (Gather.POUR, Gather.MERGE):
            self.pour(s)
            return
        if s.mode is Gather.UNITE:
            self.unite(s)
            return
        if s.mode is Gather.JOIN:
            t = self.expr(s.value, STR, Mode.READ)
            if t != STR:
                raise error_at(s.value, Code.INVALID_ARGUMENT_TYPE, f"`join` takes str items, got {show(t)}")
            return
        if s.mode in FOLDED:
            t = self.expr(s.value, None, Mode.READ)
            self.reduced_item(s.value, s.mode.value, t)
            self.collected[s.target] = t
            return
        if s.mode not in GATHERED:
            self.condition(s.value)
            return
        if s.mode is Gather.DICT:
            self.collect_entry(s)
            return
        prior = self.collected[s.target]
        t = self.collected_item(s, prior)
        if prior is not None and t != prior:
            raise error_at(
                s.value, Code.MISMATCHED_TYPES, f"items must share one type, got {show(prior)} and {show(t)}"
            )
        self.collected[s.target] = t

    def collected_item(self, s: Collect, prior: Type | None) -> Type:
        lent = self.lent_item(s, s.value) if s.mode is Gather.LIST else None
        return self.stored_value(s.value, prior) if lent is None else lent

    def lent_item(self, s: Collect, value: ast.expr) -> Type | None:
        parts = leaves(value)
        if not all(p in self.lending and self.lendable_part(p) and not self.opened(p) for p in parts):
            return None
        if any(self.dies_with_item(s, p) for p in parts):
            return self.copied_out(s, value)
        self.lent_items.add(value)
        self.lent_gathers.add(s.target)
        return self.lent_type(value)

    def copied_out(self, s: Collect, value: ast.expr) -> Type:
        made = called(COPIED, [value], value)
        if s.mode is Gather.DICT:
            s.parts()[-1] = made
        else:
            s.value = made
        return self.stored_value(made, None)

    def dies_with_item(self, s: Collect, part: ast.expr) -> bool:
        root = access_path(part)[0]
        if not isinstance(root, ast.Name) or self.taken_once.get(s.target) != root.id:
            return False
        var = self.named_variable(root)
        return var is not None and var.kind is Kind.LOCAL

    def lent_type(self, value: ast.expr) -> Type:
        if not isinstance(value, ast.IfExp):
            return self.expr(value, None, Mode.READ)
        found = set(self.each_branch(value, self.lent_type))
        if len(found) != 1:
            raise error_at(value, Code.MISMATCHED_TYPES, "both branches must have one type")
        self.types[value], self.uses[value] = next(iter(found)), Mode.READ
        return self.types[value]

    def collect_entry(self, s: Collect) -> None:
        key, value = s.parts()
        prior = self.collected[s.target]
        assert prior is None or isinstance(prior, DictT)
        k = self.expr(key, None if prior is None else prior.key, Mode.READ)
        lent = self.lent_item(s, value)
        t = dict_type(
            k, self.stored_value(value, None if prior is None else prior.value) if lent is None else lent, key
        )
        if prior is not None and t != prior:
            raise error_at(
                s.value, Code.MISMATCHED_TYPES, f"entries must share one type, got {show(prior)} and {show(t)}"
            )
        self.collected[s.target] = t

    def infer_Tuple(self, e: ast.Tuple, expected: Type | None, use: Mode) -> Type:
        if isinstance(expected, VarTupleT):
            return VarTupleT(self.list_literal(e, expected).elem)
        if not e.elts:
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, "the empty tuple is not supported")
        known = expected.elems if isinstance(expected, TupleT) and len(expected.elems) == len(e.elts) else None
        hints = known or [None] * len(e.elts)
        return TupleT(tuple(self.stored_value(el, hint) for el, hint in zip(e.elts, hints, strict=True)))

    def infer_List(self, e: ast.List, expected: Type | None, use: Mode) -> Type:
        elem = expected.elem if isinstance(expected, ListT) else None
        if starred(e.elts):
            return self.spread(e, elem, Gather.LIST)
        if self.borrows_every_item(e):
            return self.lending_in(all_leaves(e.elts), lambda: self.spread(e, elem, Gather.LIST))
        return self.list_literal(e, expected)

    def borrows_every_item(self, e: ast.List) -> bool:
        return e in self.viewable and bool(e.elts) and all(map(self.lendable_part, all_leaves(e.elts)))

    def infer_Dict(self, e: ast.Dict, expected: Type | None, use: Mode) -> Type:
        typed = self.typed_display(e, expected, use)
        if typed is not None:
            return typed
        if not e.keys:
            if not isinstance(expected, DictT):
                raise error_at(
                    e,
                    Code.MISSING_ANNOTATION,
                    "cannot infer the type of `{}`",
                    help_only("annotate it like `d: dict[str, int] = {}`"),
                )
            return expected
        if None in e.keys:
            return self.spread(e, expected if isinstance(expected, DictT) else None, Gather.DICT)
        key_t = expected.key if isinstance(expected, DictT) else None
        value_t = expected.value if isinstance(expected, DictT) else None
        for k, v in zip(e.keys, e.values, strict=True):
            assert k is not None
            key_t = self.literal_part(k, key_t, "keys")
            value_t = self.literal_part(v, value_t, "values")
        assert key_t is not None and value_t is not None
        return dict_type(key_t, value_t, e)

    def literal_part(self, e: ast.expr, expected: Type | None, what: str) -> Type:
        t = self.stored_value(e, expected)
        if expected is not None:
            self.one_type(e, t, expected, f"dict {what}")
        return t

    def one_type(self, e: ast.expr, t: Type, expected: Type, what: str) -> None:
        if t != expected:
            message = f"{what} must share one type, got {show(expected)} and {show(t)}"
            raise error_at(e, Code.MISMATCHED_TYPES, message, float_fix(e, t, expected))

    def infer_Set(self, e: ast.Set, expected: Type | None, use: Mode) -> Type:
        elem = expected.elem if isinstance(expected, SetT) else None
        if starred(e.elts):
            return self.spread(e, elem, Gather.SET)
        for el in e.elts:
            t = self.stored_value(el, elem)
            if elem is not None:
                self.one_type(el, t, elem, "set items")
            elem = t
        assert elem is not None
        return set_type(elem, e)

    def list_literal(self, e: ast.List | ast.Tuple, expected: Type | None) -> ListT:
        if not e.elts:
            if not isinstance(expected, ListT):
                raise error_at(
                    e,
                    Code.MISSING_ANNOTATION,
                    "cannot infer the type of `[]`",
                    help_only("annotate it like `xs: list[int] = []`"),
                )
            return expected
        elem = expected.elem if isinstance(expected, ListT) else None
        kind = "tuple items" if isinstance(e, ast.Tuple) else "list elements"
        start = self.stored_value(e.elts[0], elem)
        first = elem if elem is not None and float_fix(e.elts[0], start, elem) is not None else start
        for el in e.elts:
            t = start if el is e.elts[0] else self.stored_value(el, first)
            self.one_type(el, t, first, kind)
        return ListT(first)

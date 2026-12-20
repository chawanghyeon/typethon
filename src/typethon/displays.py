import ast

from typethon.astutil import Comprehension
from typethon.codes import Code
from typethon.context import CheckContext
from typethon.errors import error_at, help_only
from typethon.program import (
    FOLDED,
    GATHERED,
    Collect,
    Gather,
    accumulator,
)
from typethon.syntax import (
    collected,
)
from typethon.types import (
    BOOL,
    STR,
    DictT,
    ListT,
    Mode,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    copied_items,
    dict_type,
    set_type,
    show,
)

COLLECTED: dict[Gather, Type] = {Gather.ANY: BOOL, Gather.ALL: BOOL, Gather.JOIN: STR}


def comprehension_loop(e: Comprehension, name: str, mode: Gather) -> ast.For:
    value = collected(e)
    inner: ast.stmt = Collect(name, value, mode, value)
    for g in reversed(e.generators):
        for c in reversed(g.ifs):
            inner = ast.copy_location(ast.If(test=c, body=[inner], orelse=[]), c)
        inner = ast.copy_location(ast.For(target=g.target, iter=g.iter, body=[inner], orelse=[]), e)
    assert isinstance(inner, ast.For)
    return inner


class Displays(CheckContext):
    def infer_ListComp(self, e: ast.ListComp, expected: Type | None, use: Mode) -> Type:
        return self.copied(
            e, self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, Gather.LIST)
        )

    def copied(self, e: ast.expr, t: Type) -> Type:
        if e in self.copied_calls:
            assert isinstance(t, ListT | DictT)
            copied_items(t, e, f"`{self.copied_calls[e]}`")
        return t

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
        return self.copied(e, self.comprehension(e, expected if isinstance(expected, DictT) else None, Gather.DICT))

    def comprehension(self, e: Comprehension, elem: Type | None, mode: Gather) -> Type:
        if any(g.is_async for g in e.generators):
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, "async comprehensions are not supported")
        if mode in (Gather.ANY, Gather.ALL) and len(e.generators) != 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{mode.value}` takes a generator with one `for`")
        name = f"$c{self.fresh()}"
        loop = comprehension_loop(e, name, mode)
        self.collected[name] = COLLECTED.get(mode, elem)
        self.stmt(loop)
        t = self.collected.pop(name)
        assert t is not None
        result = ListT(t) if mode is Gather.LIST else set_type(t, e) if mode is Gather.SET else t
        self.define_local(name, accumulator(mode, result), ast.unparse(e))
        self.comprehensions[e] = (name, loop, mode)
        return result

    def stmt_Collect(self, s: Collect) -> None:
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
        t = self.stored_value(s.value, prior)
        if prior is not None and t != prior:
            raise error_at(
                s.value, Code.MISMATCHED_TYPES, f"items must share one type, got {show(prior)} and {show(t)}"
            )
        self.collected[s.target] = t

    def collect_entry(self, s: Collect) -> None:
        key, value = s.parts()
        prior = self.collected[s.target]
        assert prior is None or isinstance(prior, DictT)
        k = self.expr(key, None if prior is None else prior.key, Mode.READ)
        t = dict_type(k, self.stored_value(value, None if prior is None else prior.value), key)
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
        return self.list_literal(e, expected)

    def infer_Dict(self, e: ast.Dict, expected: Type | None, use: Mode) -> Type:
        if not e.keys:
            if not isinstance(expected, DictT):
                raise error_at(
                    e,
                    Code.MISSING_ANNOTATION,
                    "cannot infer the type of `{}`",
                    help_only("annotate it like `d: dict[str, int] = {}`"),
                )
            return expected
        key_t = expected.key if isinstance(expected, DictT) else None
        value_t = expected.value if isinstance(expected, DictT) else None
        for k, v in zip(e.keys, e.values, strict=True):
            if k is None:
                raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`**` in a dict literal is not supported")
            key_t = self.literal_part(k, key_t, "keys")
            value_t = self.literal_part(v, value_t, "values")
        assert key_t is not None and value_t is not None
        return dict_type(key_t, value_t, e)

    def literal_part(self, e: ast.expr, expected: Type | None, what: str) -> Type:
        t = self.stored_value(e, expected)
        if expected is not None and t != expected:
            raise error_at(
                e, Code.MISMATCHED_TYPES, f"dict {what} must share one type, got {show(expected)} and {show(t)}"
            )
        return t

    def infer_Set(self, e: ast.Set, expected: Type | None, use: Mode) -> Type:
        elem = expected.elem if isinstance(expected, SetT) else None
        for el in e.elts:
            if isinstance(el, ast.Starred):
                raise error_at(el, Code.UNSUPPORTED_SYNTAX, "`*` in a set display is not supported")
            t = self.stored_value(el, elem)
            if elem is not None and t != elem:
                raise error_at(
                    el, Code.MISMATCHED_TYPES, f"set items must share one type, got {show(elem)} and {show(t)}"
                )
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
        first = self.stored_value(e.elts[0], elem)
        for el in e.elts[1:]:
            t = self.stored_value(el, first)
            if t != first:
                message = f"{kind} must share one type, got {show(first)} and {show(t)}"
                raise error_at(el, Code.MISMATCHED_TYPES, message)
        return ListT(first)

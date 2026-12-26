import ast
from collections.abc import Mapping

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at
from typethon.middle.library import Site
from typethon.middle.program import FunctionValue
from typethon.middle.types import (
    BOOL,
    BYTES,
    INT,
    JSONV,
    STR,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FrozenSetT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    ordered,
    runtime_class,
    show,
)
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import called, constant_list, loaded, part_of

UNSORTED = (
    "CPython sorts {what} by type name and address where it has no order of its own; "
    "give `pprint` a collection of `str`, `int`, `bytes` or tuples of them"
)
UNTOLD = "`pprint` cannot tell the members of {what} apart; test the value and print each member on its own"
TYPED_DICT = "`pprint` cannot split {what}, whose keys are fields; print each key on its own"
PARTS: tuple[tuple[type, str], ...] = (
    (OptT, "optional_node"),
    (VarTupleT, "varied_node"),
    (ListT, "list_node"),
)


def function_named(e: ast.expr) -> str:
    assert isinstance(e, FunctionValue)
    return e.func


def testable(t: Type) -> bool:
    return not isinstance(t, EnumT) and "[" not in runtime_class(t)


class NodeBuilder:
    def __init__(self, site: Site, at: ast.Call, names: Mapping[str, str], sort: ast.expr) -> None:
        self.site = site
        self.at = at
        self.names = names
        self.sort = sort

    def again(self, value: ast.expr) -> ast.expr:
        return self.site.read_again(value)

    def call(self, helper: str, *args: ast.expr) -> ast.Call:
        return called(self.names[helper], [*args], self.at)

    def sorting(self, helper: str, *args: ast.expr) -> ast.Call:
        return self.call(helper, *args, self.again(self.sort))

    def text(self, value: ast.expr) -> ast.Call:
        return called("repr", [self.again(value)], self.at)

    def field(self, value: ast.expr, name: str) -> ast.Attribute:
        return part_of(self.again(value), name, self.at)

    def item(self, value: ast.expr, index: int) -> ast.Subscript:
        position = placed(ast.Constant(index), self.at)
        return placed(ast.Subscript(self.again(value), position, ast.Load()), self.at)

    def refusal(self, reason: str, t: Type) -> CompileError:
        return error_at(self.at, Code.INVALID_ARGUMENT_TYPE, reason.format(what=show(t)))

    def node(self, value: ast.expr, t: Type) -> ast.expr:
        if isinstance(t, UnionT):
            return self.union(value, t)
        if isinstance(t, ClassT | DynT) and t != JSONV:
            return self.object(value, t)
        if isinstance(t, DictT):
            return self.table(value, t)
        if isinstance(t, SetT):
            return self.unique(value, t)
        if type(t) is TupleT:
            return self.call("tuple_node", self.listed([self.item(value, i) for i in range(len(t.elems))]))
        return self.plain(value, t)

    def listed(self, values: list[ast.expr]) -> ast.List:
        return placed(ast.List([self.sorting("part_of", value) for value in values], ast.Load()), self.at)

    def plain(self, value: ast.expr, t: Type) -> ast.Call:
        helper = "any_node" if t == JSONV else next((name for kind, name in PARTS if isinstance(t, kind)), None)
        if helper is not None:
            return self.sorting(helper, self.again(value))
        if t in (STR, BYTES):
            return self.call("text_node" if t == STR else "bytes_node", self.text(value), self.again(value))
        return self.call("number_node" if t == INT else "leaf_node", self.text(value))

    def table(self, value: ast.expr, t: DictT) -> ast.Call:
        if ordered(t.key):
            return self.sorting("dict_node", self.again(value))
        if not isinstance(t.key, EnumT) or not self.site.enum_mixin(t.key.name):
            raise self.refusal(UNSORTED, t)
        return self.sorting("enum_dict_node", self.again(value))

    def unique(self, value: ast.expr, t: SetT) -> ast.Call:
        if not ordered(t.elem):
            raise self.refusal(UNSORTED, t)
        helper = "frozenset_node" if isinstance(t, FrozenSetT) else "set_node"
        return self.sorting(helper, self.text(value), self.again(value))

    def unless(self, value: ast.expr, cls: str, other: ast.expr) -> ast.expr:
        test = called("isinstance", [self.again(value), loaded(cls, self.at)], self.at)
        return placed(ast.IfExp(test, self.sorting("part_of", self.again(value)), other), self.at)

    def union(self, value: ast.expr, t: UnionT) -> ast.expr:
        others = sorted(t.members, key=lambda m: (testable(m), m == BOOL))[1:]
        if not all(map(testable, others)):
            raise self.refusal(UNTOLD, t)
        made: ast.expr = self.sorting("part_of", self.again(value))
        for member in others:
            made = self.unless(value, runtime_class(member), made)
        return made

    def object(self, value: ast.expr, t: ClassT | DynT) -> ast.expr:
        held = self.collection(value, self.site.library_class(t.name))
        if held is not None:
            return held
        made = self.whole(value, t.name)
        for name in self.site.subclasses(t.name):
            if "[" in name:
                raise self.refusal(UNTOLD, t)
            made = self.unless(value, name, made)
        return made

    def whole(self, value: ast.expr, name: str) -> ast.expr:
        if self.site.is_typed_dict(name):
            raise self.refusal(TYPED_DICT, ClassT(name))
        fields = self.site.shown_fields(name)
        if fields is None:
            return self.call("leaf_node", self.text(value))
        items = self.listed([self.field(value, field) for field in fields])
        return self.call("class_node", self.text(value), constant_list(fields, self.at), items)

    def collection(self, value: ast.expr, name: str) -> ast.expr | None:
        if name == "deque":
            held = [self.field(value, part) for part in ("$items", "$limit")]
            return self.sorting("deque_node", self.text(value), *held)
        if name == "Counter":
            return self.sorting("counter_node", self.text(value), self.field(value, "$counts"))
        if name == "OrderedDict":
            return self.sorting("ordered_node", self.text(value), self.field(value, "$data"))
        made = self.mapping(value, name)
        if made is None:
            return None
        return self.call("relabeled", made, placed(ast.Constant(name), self.at), self.text(value))

    def mapping(self, value: ast.expr, name: str) -> ast.expr | None:
        if name == "ChainMap":
            return self.sorting("list_node", self.field(value, "maps"))
        if name != "defaultdict":
            return None
        data = self.field(value, "$data")
        t = self.site.expr(data, None, Mode.READ)
        assert isinstance(t, DictT)
        return self.table(data, t)

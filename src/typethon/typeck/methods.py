import ast
from collections.abc import Sequence
from typing import NoReturn

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.conversions import STR_CASES, STR_PREDICATES
from typethon.middle.program import (
    INIT,
    SET_CHANGES,
    SET_MANY,
    SET_METHODS,
    SET_RESULTS,
    CallTarget,
    DictView,
    Gather,
    Intrinsic,
    Taken,
    Taking,
    taken_from,
)
from typethon.middle.types import (
    BOOL,
    INT,
    INT_MAX,
    KEY_KINDS,
    NONE,
    STR,
    DictT,
    FrozenSetT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    copied_items,
    dict_type,
    hashable,
    immutable,
    item_type,
    lendable_type,
    set_type,
    shared_items,
    show,
    stored,
)
from typethon.syntax.arguments import defaults_to_none
from typethon.syntax.astutil import (
    as_list,
    is_method,
    is_none,
    loaded,
    named,
    placed,
    sole_argument,
    source_text,
    store_name,
)
from typethon.typeck.files import Files
from typethon.typeck.number_methods import FLOAT_NAMES, INT_NAMES

SPLITS = ("split", "rsplit")
SPLIT_PARAMS = (("sep", STR), ("maxsplit", INT))
KEYWORD_METHODS = ("sort", *SPLITS, "encode", "decode", "quantize", "splitlines", "to_bytes", "translate")
STR_OPTIONAL: dict[str, tuple[list[Type], Intrinsic, Intrinsic]] = {
    **{name: ([], Intrinsic(f"{name}_chars"), Intrinsic(name)) for name in ("strip", "lstrip", "rstrip")},
    **{name: ([INT], Intrinsic(name), Intrinsic(f"{name}_space")) for name in ("ljust", "rjust", "center")},
}
STR_SIGNATURES: dict[str, tuple[list[Type], Type]] = {
    **{name: ([], BOOL) for name in STR_PREDICATES},
    "removeprefix": ([STR], STR),
    "removesuffix": ([STR], STR),
    "zfill": ([INT], STR),
    **{name: ([], STR) for name in STR_CASES},
    "replace": ([STR, STR], STR),
    "partition": ([STR], TupleT((STR, STR, STR))),
    "rpartition": ([STR], TupleT((STR, STR, STR))),
}
STR_HANDLERS = {"encode": "str_encode", "splitlines": "splitlines", "translate": "translate"}
AFFIXES = ("startswith", "endswith")
STR_RANGED: dict[str, tuple[int, int, Type]] = {
    **{name: (1, 2, INT) for name in ("find", "rfind", "index", "rindex", "count")},
    **{name: (1, 2, BOOL) for name in AFFIXES},
    "expandtabs": (0, 1, STR),
}
LIST_METHODS = {"append", "pop", "insert", "reverse", "sort", "clear", "extend", "index", "count", "remove"}
LIST_SEARCHES = {
    "index": (Intrinsic.LIST_INDEX, INT),
    "count": (Intrinsic.LIST_COUNT, INT),
    "remove": (Intrinsic.LIST_REMOVE, NONE),
}
DICT_VIEWS = {"keys": DictView.KEYS, "values": DictView.VALS}
TUPLE_METHODS = ("count", "index")
METHOD_OWNERS = {
    "list": LIST_METHODS,
    "str": {*STR_OPTIONAL, *STR_SIGNATURES, *STR_RANGED, *SPLITS, "join", "encode", "splitlines", "translate"},
    "int": INT_NAMES,
    "float": FLOAT_NAMES,
    "dict": {"get", "pop", "popitem", "clear", "update", "setdefault", "items", *DICT_VIEWS},
    "set": {"add", "discard", "remove", "pop", "clear", *SET_METHODS},
}
POURS = {
    (False, True): Intrinsic.EXTEND,
    (False, False): Intrinsic.ABSORB,
    (True, True): Intrinsic.UPDATE_PAIRS,
    (True, False): Intrinsic.ABSORB_PAIRS,
}
SET_CHANGING = {"add", "discard", "remove", "pop", "clear", *(i.value for i in SET_CHANGES)}
SET_UPDATES = {"add": Intrinsic.SET_ADD, "discard": Intrinsic.DISCARD, "remove": Intrinsic.SET_REMOVE}


def pair_iterator(e: ast.expr) -> bool:
    return isinstance(e, ast.GeneratorExp) or (
        isinstance(e, ast.Call) and (named(e.func, ("zip", "enumerate")) or is_method(e, "items"))
    )


def iterator_update(arg: ast.expr, name: str) -> CompileError:
    written = f"dict({source_text(arg)})"
    message = f"`{name}` takes a dict or a list of pairs; an iterator would add its entries one by one as it runs"
    if isinstance(arg, ast.GeneratorExp):
        return error_at(arg, Code.INVALID_ARGUMENT_TYPE, message, help_only("write `dict(...)` around it"))
    fix = Fix(f"write `{written}`", Applicability.UNSAFE, (replaced(arg, written),))
    return error_at(arg, Code.INVALID_ARGUMENT_TYPE, message, fix)


def is_maketrans(e: ast.Call) -> bool:
    return isinstance(e.func, ast.Attribute) and e.func.attr == "maketrans" and named(e.func.value, ("str",))


def no_keywords(e: ast.Call) -> None:
    if e.keywords:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "keyword arguments are not supported")


class Methods(Files):
    calls: dict[ast.Call, CallTarget]
    lookups: set[ast.expr]
    generators: dict[ast.GeneratorExp, Gather]
    arguments: dict[ast.Call, list[ast.expr]]
    partial: dict[str, tuple[ast.Name, ast.expr]]
    free: dict[ast.FunctionDef, list[ast.Name]]

    def looped(self, e: ast.Call, t: Type, mode: Gather) -> ast.GeneratorExp:
        name, loop = self.over(e.args[0], t, f"`{source_text(e.func)}`", taken_from(e, e.args[0], Taking.READS))
        generator = placed(ast.GeneratorExp(name, [loop]), e.args[0])
        e.args[0] = generator
        self.generators[generator] = mode
        return generator

    def loopable(self, t: Type) -> bool:
        return item_type(t) is not None or self.method_of(t, "__iter__") is not None

    def over(self, source: ast.expr, t: Type, what: str, by: Taken) -> tuple[ast.Name, ast.comprehension]:
        if not self.loopable(t):
            raise error_at(
                source,
                Code.INVALID_ARGUMENT_TYPE,
                f"{what} takes a list, a set, a dict, a str, a `tuple[T, ...]` or a generator, got {show(t)}",
            )
        self.prechecked.add(source)
        self.uses[source] = Mode.READ
        name = f"$i{self.fresh()}"
        self.taken[name] = by
        return loaded(name, source), ast.comprehension(store_name(name, source), source, [], 0)

    def learn_table(self, name: str, t: Type) -> NoReturn:
        self.module.modes.tables.setdefault(name, t)
        raise CompileError()

    def awaiting(self, e: ast.Name, name: str) -> tuple[ast.Name, ast.expr] | None:
        init, func = self.funcs.get(INIT), self.current()
        if init is None or func is init or not any(n.id == name for n in self.free.get(func.node, [])):
            return None
        return init.waiting.get(name)

    def fill(self, name: str, t: Type) -> None:
        if name not in self.partial:
            self.learn_table(name, t)
        target, literal = self.partial.pop(name)
        self.define_local(name, t, target.id)
        self.types[target] = t
        self.types[literal] = t
        if isinstance(literal, ast.Dict):
            self.displays[name] = literal
        if isinstance(t, SetT) and isinstance(literal, ast.Call):
            self.calls[literal] = t

    def fill_list(self, e: ast.Call, f: ast.Attribute, name: str) -> Type:
        (item,) = self.args(e, [(None, Mode.OWN)], "`append`")
        self.fill(name, ListT(stored(item, e.args[0])))
        self.expr(f.value, None, Mode.INOUT)
        return NONE

    def stored_value(self, value: ast.expr, expected: Type | None) -> Type:
        return stored(self.expr(value, expected, Mode.OWN), value)

    def fill_dict(self, target: ast.Subscript, name: str, value: ast.expr) -> None:
        key = self.expr(target.slice, None, Mode.READ)
        item = self.stored_value(value, None)
        t = dict_type(key, item, target.slice)
        self.fill(name, t)
        self.types[target.value] = t
        self.types[target] = item

    def partial_kind(self, e: ast.expr, kind: type[ast.expr]) -> str | None:
        if not isinstance(e, ast.Name):
            return None
        name = self.bindings.key(e)
        pending = self.partial.get(name) or self.awaiting(e, name)
        return name if pending is not None and isinstance(pending[1], kind) else None

    def list_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: ListT) -> Type:
        self.receive(f.value, recv, Mode.READ if name in ("index", "count") else Mode.INOUT)
        if name in LIST_SEARCHES:
            return self.list_search(e, recv, name)
        if name == "extend":
            return self.poured(e, recv, name)
        if name == "append":
            self.args(e, [(recv.elem, Mode.OWN)], "`append`")
            return NONE
        if name == "insert":
            self.args(e, [(INT, Mode.READ), (recv.elem, Mode.OWN)], "`insert`")
            return NONE
        if name in ("reverse", "sort", "clear"):
            self.args(e, [], f"`{name}`")
            if name == "sort":
                self.sort_order(e, recv, "sort", [])
            return NONE
        if e.args:
            self.args(e, [(INT, Mode.READ)], "`pop`")
            self.calls[e] = Intrinsic.POP_AT
        else:
            self.args(e, [], "`pop`")
        return recv.elem

    def poured(self, e: ast.Call, recv: ListT | DictT, name: str) -> Type:
        self.arity(e, e.args, 1, f"`{name}`")
        if isinstance(recv, ListT):
            self.extension_source(e, name)
        lent = not shared_items(recv) or self.is_variable_place(e.args[0])
        mode = Mode.READ if lent else Mode.OWN
        paired = False
        if isinstance(recv, DictT):
            paired = self.pairs_argument(e, recv, name, mode)
        else:
            self.args(e, [(recv, mode)], f"`{name}`")
        if lent:
            copied_items(recv, e, f"`{name}`")
        self.calls[e] = POURS[paired, lent]
        return NONE

    def extension_source(self, e: ast.Call, name: str) -> None:
        arg = e.args[0]
        if not self.is_variable_place(arg):
            return
        held = self.variable_place(arg)
        if held is not None and type(held) is not ListT and self.loopable(held):
            e.args[0] = self.listed_over(arg, held, name)

    def pairs_argument(self, e: ast.Call, recv: DictT, name: str, mode: Mode) -> bool:
        arg = e.args[0]
        if pair_iterator(arg):
            raise iterator_update(arg, name)
        pairs = ListT(TupleT((recv.key, recv.value)))
        given = self.expr(arg, pairs if isinstance(arg, ast.List | ast.ListComp) else recv, mode)
        if given not in (recv, pairs):
            raise error_at(
                arg,
                Code.INVALID_ARGUMENT_TYPE,
                f"argument 1 of `{name}` must be {show(recv)} or {show(pairs)}, got {show(given)}",
            )
        return given == pairs

    def keyword_entries(self, e: ast.Call, recv: DictT) -> None:
        if not e.keywords:
            return
        if recv.key != STR or any(kw.arg is None for kw in e.keywords) or len(e.args) > 1:
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                f"`update` takes keyword arguments for a dict with `str` keys, after at most one positional argument; "
                f"got {show(recv)}",
            )
        names: list[ast.expr | None] = [placed(ast.Constant(kw.arg), kw) for kw in e.keywords]
        values = [kw.value for kw in e.keywords]
        listed = e.args and (isinstance(e.args[0], ast.List) or isinstance(self.variable_place(e.args[0]), ListT))
        if listed:
            pairs: list[ast.expr] = [
                placed(ast.Tuple([ast.Constant(kw.arg), kw.value], ast.Load()), kw.value) for kw in e.keywords
            ]
            e.args = [placed(ast.BinOp(e.args[0], ast.Add(), placed(ast.List(pairs, ast.Load()), e)), e)]
        else:
            entries = placed(ast.Dict(names, values), e)
            e.args = [placed(ast.BinOp(e.args[0], ast.BitOr(), entries), e) if e.args else entries]
        e.keywords = []

    def entry_type(self, e: ast.Subscript, base: Type) -> Type:
        assert isinstance(e.slice, ast.Tuple)
        key, default = e.slice.elts
        if not isinstance(base, DictT):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`setdefault` needs a dict, got {show(base)}")
        if default in self.types:
            return base.value
        self.expr(e.value, None, Mode.INOUT)
        for i, (a, t, mode) in enumerate([(key, base.key, Mode.READ), (default, base.value, Mode.OWN)]):
            self.typed_argument(a, t, mode, i, "`setdefault`")
        return base.value

    def list_search(self, e: ast.Call, recv: ListT, name: str) -> Type:
        if not hashable(recv.elem) and self.method_of(recv.elem, "__eq__") is None:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` looks for items that are {KEY_KINDS}, as `in` does; got {show(recv)}",
                help_only("an object is found by `==` only when its class defines `__eq__`"),
            )
        if name == "index" and len(e.args) > 1:
            return self.ranged_index(e, recv)
        self.args(e, [(recv.elem, Mode.READ)], f"`{name}`")
        self.calls[e], ret = LIST_SEARCHES[name]
        return ret

    def ranged_index(self, e: ast.Call, recv: ListT) -> Type:
        if len(e.args) > 3:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`index` takes 1 to 3 arguments, got {len(e.args)}")
        stop = e.args[2] if len(e.args) == 3 else placed(ast.Constant(INT_MAX), e)
        self.arguments[e] = [e.args[0], e.args[1], stop]
        self.args(e, [(recv.elem, Mode.READ), (INT, Mode.READ), (INT, Mode.READ)], "`index`")
        self.calls[e] = Intrinsic.LIST_INDEX_IN
        return INT

    def updated(self, e: ast.Call, f: ast.Attribute, recv: DictT) -> Type:
        try:
            self.keyword_entries(e, recv)
            return self.poured(e, recv, "update")
        except CompileError:
            shown = self.displays.get(self.bindings.key(f.value)) if isinstance(f.value, ast.Name) else None
            if shown is not None:
                self.loosen(shown)
            raise

    def dict_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: DictT) -> Type:
        if name in DICT_VIEWS or name == "items":
            raise error_at(f, Code.INVALID_CALL, "`keys()`, `values()` and `items()` can only be looped over")
        if name == "setdefault":
            self.arity(e, e.args, 2, "`setdefault`")
            raise error_at(
                f,
                Code.NAME_CONFLICT,
                "a class of this module has a method `setdefault`, so the name cannot also mean the one of a dict",
                help_only("give the method of the class another name"),
            )
        self.receive(f.value, recv, Mode.READ if name == "get" else Mode.INOUT)
        if name == "update":
            return self.updated(e, f, recv)
        if name == "clear" or name == "popitem":
            self.args(e, [], f"`{name}`")
            self.calls[e] = Intrinsic(name)
            return NONE if name == "clear" else TupleT((recv.key, recv.value))
        if name == "pop":
            return self.dict_pop(e, f, recv)
        if not immutable(recv.value) and len(e.args) != 1:
            return self.get_with_default(e, f, recv)
        if not immutable(recv.value):
            self.lookups.add(e)
        if len(e.args) == 1:
            self.dict_args(e, recv, 1, "`get`")
            self.calls[e] = Intrinsic.DICT_GET
            return OptT(recv.value)
        self.dict_args(e, recv, 2, "`get`")
        return recv.value

    def get_with_default(self, e: ast.Call, f: ast.Attribute, recv: DictT) -> Type:
        if not lendable_type(recv.value):
            raise error_at(
                f,
                Code.INVALID_CALL,
                f"`get` with a default of {show(recv)} cannot tell a stored `None` from the default",
                help_only("use `k in d` and `d[k]`"),
            )
        held = len(e.args) == 2 and (self.is_variable_place(e.args[1]) or self.lends(e.args[1]))
        self.args(e, [(recv.key, Mode.READ), (recv.value, Mode.READ if held else Mode.OWN)], "`get`")
        self.lookups.add(e)
        self.calls[e] = Intrinsic.DICT_GET
        return recv.value

    def dict_pop(self, e: ast.Call, f: ast.Attribute, recv: DictT) -> Type:
        if defaults_to_none(e):
            if isinstance(recv.value, OptT):
                raise error_at(
                    e,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`pop` with None cannot tell a missing key from a stored None in {show(recv)}",
                    help_only("use `k in d` and `d.pop(k)`"),
                )
            self.arguments[e] = e.args[:1]
            self.dict_args(e, recv, 1, "`pop`")
            self.calls[e] = Intrinsic.DICT_POP_OPT
            return OptT(recv.value)
        given = len(e.args) == 2
        self.dict_args(e, recv, 1 + given, "`pop`")
        self.calls[e] = Intrinsic.DICT_POP_OR if given else Intrinsic.DICT_POP
        return recv.value

    def dict_args(self, e: ast.Call, recv: DictT, count: int, what: str) -> None:
        expected: list[tuple[Type | None, Mode]] = [(recv.key, Mode.READ), (recv.value, Mode.OWN)]
        self.args(e, expected[:count], what)

    def str_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        self.receive(f.value, recv, Mode.READ)
        if name in STR_HANDLERS:
            return getattr(self, STR_HANDLERS[name])(e)
        if name == "join":
            return self.joined(e, STR)
        if name in SPLITS:
            return self.split(e, name, STR)
        if name in STR_RANGED:
            return self.text_ranged(e, name, STR)
        if name in STR_SIGNATURES:
            return self.read_args(e, name, STR_SIGNATURES[name])
        return self.text_optional(e, name, STR)

    def text_optional(self, e: ast.Call, name: str, text: Type) -> Type:
        required, full, short = STR_OPTIONAL[name]
        given = len(e.args) > len(required)
        self.args(e, [(p, Mode.READ) for p in [*required, text][: len(required) + given]], f"`{name}`")
        self.calls[e] = full if given else short
        return text

    def splitlines(self, e: ast.Call, text: Type = STR) -> Type:
        if len(e.args) > 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`splitlines` takes at most 1 argument, got {len(e.args)}")
        given = self.keyword_values(e, ["keepends"], "`splitlines`", 1)
        self.arguments[e] = list(given.values())
        self.args(e, [(BOOL, Mode.READ)] * len(given), "`splitlines`")
        self.calls[e] = Intrinsic.SPLITLINES
        return ListT(text)

    def translate(self, e: ast.Call) -> Type:
        table = sole_argument(e)
        if not isinstance(table, ast.Call) or not is_maketrans(table):
            raise error_at(
                e,
                Code.INVALID_ARGUMENTS,
                "`translate` takes `str.maketrans(a, b)` or `str.maketrans(a, b, deleted)` written inside the call",
                help_only("typethon does not build the table of numbers that CPython's `str.maketrans` returns"),
            )
        if not 2 <= len(table.args) <= 3 or table.keywords:
            message = "`str.maketrans` takes two strings, and a third with the characters to delete"
            raise error_at(table, Code.INVALID_ARGUMENTS, message)
        self.arguments[e] = list(table.args)
        self.args(e, [(STR, Mode.READ)] * len(table.args), "`str.maketrans`")
        self.calls[e] = Intrinsic.TRANSLATE
        return STR

    def read_args(self, e: ast.Call, name: str, signature: tuple[Sequence[Type | None], Type]) -> Type:
        params, ret = signature
        self.args(e, [(p, Mode.READ) for p in params], f"`{name}`")
        return ret

    def joined(self, e: ast.Call, text: Type) -> Type:
        generator = e.args[0] if len(e.args) == 1 and isinstance(e.args[0], ast.GeneratorExp) else None
        if generator is not None and text != STR:
            raise error_at(
                generator,
                Code.INVALID_ARGUMENT_TYPE,
                f"`join` of {show(text)} takes a `list[{show(text)}]`, not a generator",
                help_only("write the generator as a list comprehension in `[...]`"),
            )
        if generator is not None:
            self.generators[generator] = Gather.JOIN
            self.expr(generator, None, Mode.OWN)
            return STR
        if len(e.args) != 1:
            self.args(e, [(ListT(text), Mode.READ)], "`join`")
        items = self.expr(e.args[0], ListT(text), Mode.READ)
        if not isinstance(items, ListT) and text == STR:
            return self.expr(self.looped(e, items, Gather.JOIN), None, Mode.OWN)
        if not isinstance(items, ListT) or items.elem != text:
            what = f"`join` takes {show(text)} items, got {show(items)}"
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, what)
        return text

    def text_ranged(self, e: ast.Call, name: str, text: Type) -> Type:
        texts, ints, ret = STR_RANGED[name]
        what = f"`{name}`"
        if not texts <= len(e.args) <= texts + ints:
            raise error_at(
                e, Code.INVALID_ARGUMENTS, f"{what} takes {texts} to {texts + ints} arguments, got {len(e.args)}"
            )
        if texts:
            self.affix(e.args[0], name in AFFIXES, what, text)
        for i, a in enumerate(e.args[texts:], texts):
            self.typed_argument(a, INT, Mode.READ, i, what)
        return text if ret == STR else ret

    def affix(self, a: ast.expr, several: bool, what: str, text: Type) -> None:
        tuples = VarTupleT(text)
        t = self.expr(a, tuples if several and isinstance(a, ast.Tuple) else text, Mode.READ)
        if t != text and not (several and t == tuples):
            one = "a str" if text == STR else show(text)
            options = f"{one} or a `{show(tuples)}`" if several else one
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"argument 1 of {what} must be {options}, got {show(t)}")

    def split(self, e: ast.Call, name: str, text: Type) -> Type:
        if len(e.args) > len(SPLIT_PARAMS):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes at most 2 arguments, got {len(e.args)}")
        given = self.keyword_values(e, [p for p, _ in SPLIT_PARAMS], f"`{name}`")
        passed = [(given[p], text if t == STR else t) for p, t in SPLIT_PARAMS if p in given and not is_none(given[p])]
        self.arguments[e] = [a for a, _ in passed]
        self.args(e, [(t, Mode.READ) for _, t in passed], f"`{name}`")
        self.calls[e] = Intrinsic(name)
        return ListT(text)

    def set_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: SetT) -> Type:
        if isinstance(recv, FrozenSetT) and name in SET_CHANGING:
            raise error_at(
                f,
                Code.UNRESOLVED_ATTRIBUTE,
                f"a frozenset has no method `{name}`, as it cannot be changed",
                help_only(f"annotate set[{show(recv.elem)}] to change it in place, or build a new frozenset"),
            )
        if name in SET_METHODS:
            return self.set_operation(e, f, SET_METHODS[name], recv)
        self.receive(f.value, recv, Mode.INOUT)
        if name in SET_UPDATES:
            self.args(e, [(recv.elem, Mode.OWN if name == "add" else Mode.READ)], f"`{name}`")
            self.calls[e] = SET_UPDATES[name]
            return NONE
        self.args(e, [], f"`{name}`")
        return recv.elem if name == "pop" else NONE

    def set_of(self, e: ast.Call) -> Type:
        return self.collected_set(e, SetT, "set")

    def frozenset_of(self, e: ast.Call) -> Type:
        return self.collected_set(e, FrozenSetT, "frozenset")

    def collected_set(self, e: ast.Call, kind: type[SetT], name: str) -> Type:
        no_keywords(e)
        if len(e.args) != 1:
            raise error_at(
                e, Code.INVALID_ARGUMENTS, f"`{name}` takes one list, set or str, got {len(e.args)} arguments"
            )
        arg = e.args[0]
        if isinstance(arg, ast.Tuple) and arg.elts:
            arg = e.args[0] = as_list(arg)
        if isinstance(arg, ast.GeneratorExp):
            self.generators[arg] = Gather.SET
        t = self.expr(arg, None, Mode.OWN if isinstance(arg, ast.GeneratorExp) else Mode.READ)
        self.calls[e] = Intrinsic.SET_OF
        if isinstance(t, ListT):
            return kind(set_type(t.elem, e).elem)
        if isinstance(t, FrozenSetT) and kind is FrozenSetT:
            self.calls[e] = Intrinsic.COPY
        if isinstance(t, SetT | DictT) or t == STR:
            return kind(t.elem if isinstance(t, SetT) else t.key if isinstance(t, DictT) else STR)
        looped = self.expr(self.looped(e, t, Gather.SET), None, Mode.OWN)
        assert isinstance(looped, SetT)
        return kind(looped.elem)

    def first_owned(self, e: ast.Call) -> Type:
        return self.expr(e.args[0], None, Mode.OWN)

    def tuple_of(self, e: ast.Call) -> Type:
        no_keywords(e)
        if len(e.args) != 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`tuple` takes one iterable, got {len(e.args)} arguments")
        t = self.first_owned(e)
        assert isinstance(t, ListT)
        self.calls[e] = Intrinsic.TUPLE_OF
        return VarTupleT(t.elem)

    def set_operation(self, e: ast.Call, f: ast.Attribute, op: Intrinsic, recv: SetT) -> Type:
        self.receive(f.value, recv, Mode.INOUT if op in SET_CHANGES else Mode.READ)
        no_keywords(e)
        if op in SET_MANY and not e.args:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{op.value}` takes at least one set or list, got 0 arguments")
        if op not in SET_MANY and len(e.args) != 1:
            raise error_at(
                e, Code.INVALID_ARGUMENTS, f"`{op.value}` takes one set or list, got {len(e.args)} arguments"
            )
        for a in e.args:
            hint = recv if isinstance(a, ast.Call) else ListT(recv.elem) if isinstance(a, ast.List) else None
            t = self.expr(a, hint, Mode.READ)
            if t != ListT(recv.elem) and not (isinstance(t, SetT) and t.elem == recv.elem):
                raise error_at(
                    a,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{op.value}` takes a {show(recv)} or a list[{show(recv.elem)}], got {show(t)}",
                )
        self.calls[e] = op
        return BOOL if op in SET_RESULTS else NONE if op in SET_CHANGES else recv

import ast
import copy

from typethon.codes import Code
from typethon.context import CheckContext
from typethon.conversions import CONVERSIONS, MATH_FUNCS, MATH_ROUNDING, REDUCIBLE, STR_PREDICATES, shown
from typethon.errors import Applicability, Fix, error_at, help_only, inserted, replaced
from typethon.lower import NOT_A_KEY
from typethon.program import (
    SET_CHANGES,
    SET_MANY,
    SET_METHODS,
    SET_RESULTS,
    CallTarget,
    DictView,
    FnDef,
    Func,
    Gather,
    Intrinsic,
    Param,
)
from typethon.syntax import BUILTINS, is_none, loaded, raised
from typethon.types import (
    BOOL,
    EXCEPTION,
    EXCEPTIONS,
    FLOAT,
    INT,
    KEY_KINDS,
    NONE,
    STR,
    ClassT,
    DictT,
    DynT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    ancestors,
    copied_items,
    copy_call,
    dict_type,
    hashable,
    immutable,
    is_copy,
    ordered,
    printable,
    set_type,
    shared_items,
    show,
    sized,
    stored,
)

SPLITS = ("split", "rsplit")
SPLIT_PARAMS = (("sep", STR), ("maxsplit", INT))
KEYWORD_METHODS = ("sort", *SPLITS)
STR_OPTIONAL: dict[str, tuple[list[Type], Type, Intrinsic, Intrinsic]] = {
    **{name: ([], STR, Intrinsic(f"{name}_chars"), Intrinsic(name)) for name in ("strip", "lstrip", "rstrip")},
    **{name: ([INT], STR, Intrinsic(name), Intrinsic(f"{name}_space")) for name in ("ljust", "rjust", "center")},
}
STR_SIGNATURES: dict[str, tuple[list[Type], Type]] = {
    **{name: ([], BOOL) for name in STR_PREDICATES},
    "startswith": ([STR], BOOL),
    "endswith": ([STR], BOOL),
    "find": ([STR], INT),
    "count": ([STR], INT),
    "index": ([STR], INT),
    "zfill": ([INT], STR),
    "upper": ([], STR),
    "lower": ([], STR),
    "replace": ([STR, STR], STR),
    "partition": ([STR], TupleT((STR, STR, STR))),
    "rpartition": ([STR], TupleT((STR, STR, STR))),
    "splitlines": ([], ListT(STR)),
}
LOOP_BUILTINS = {"range", "enumerate", "zip", "reversed"}
SIZED_BUILTINS = {"len": (Intrinsic.LEN, INT), "bool": (Intrinsic.NONEMPTY, BOOL)}
LIST_METHODS = {"append", "pop", "insert", "reverse", "sort", "clear", "extend", "index", "count", "remove"}
LIST_SEARCHES = {
    "index": (Intrinsic.LIST_INDEX, INT),
    "count": (Intrinsic.LIST_COUNT, INT),
    "remove": (Intrinsic.LIST_REMOVE, NONE),
}
REDUCED = {"any": Intrinsic.ANY_OF, "all": Intrinsic.ALL_OF, "min": Intrinsic.MIN_OF, "max": Intrinsic.MAX_OF}
DEFAULTED = {"min": Intrinsic.MIN_OR, "max": Intrinsic.MAX_OR}
REDUCERS = {"sorted", "sum", "any", "all"}
KEYED_TARGETS = {
    "sorted": Intrinsic.SORTED_BY,
    "min": Intrinsic.MIN_BY,
    "max": Intrinsic.MAX_BY,
}
KEYED_INDEXES = {"min": Intrinsic.MIN_AT, "max": Intrinsic.MAX_AT}
ORDERABLE = "int, float, str or bool"
PRINT_DEFAULTS = (("sep", " "), ("end", "\n"))
DICT_VIEWS = {"keys": DictView.KEYS, "values": DictView.VALS}
METHOD_OWNERS = {
    "list": LIST_METHODS,
    "str": {*STR_OPTIONAL, *STR_SIGNATURES, *SPLITS, "join"},
    "dict": {"get", "pop", "items", *DICT_VIEWS},
    "set": {"add", "discard", "remove", "pop", "clear", *SET_METHODS},
}
SET_UPDATES = {"add": Intrinsic.SET_ADD, "discard": Intrinsic.DISCARD, "remove": Intrinsic.SET_REMOVE}


def no_keywords(e: ast.Call) -> None:
    if e.keywords:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "keyword arguments are not supported")


class Callee(CheckContext):
    calls: dict[ast.Call, CallTarget]
    lookups: set[ast.Call]
    arguments: dict[ast.Call, list[ast.expr]]
    math: bool
    copy_module: bool
    import_line: int
    generators: dict[ast.GeneratorExp, Gather]
    partial: dict[str, tuple[ast.Name, ast.expr]]
    receivers: set[ast.Call]
    types: dict[ast.expr, Type]

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]:
        given = self.arguments.get(e, e.args)
        if len(given) != len(expected):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes {len(expected)} argument(s), got {len(given)}")
        types = []
        for i, (a, (t, mode)) in enumerate(zip(given, expected, strict=True)):
            got = self.expr(a, t, mode)
            if t is not None and got != t:
                raise error_at(
                    a, Code.INVALID_ARGUMENT_TYPE, f"argument {i + 1} of {what} must be {show(t)}, got {show(got)}"
                )
            types.append(got)
        return types

    def bind(self, e: ast.Call, params: list[tuple[str, ast.expr | None]], what: str) -> None:
        names = [name for name, _ in params]
        if len(e.args) > len(names):
            return
        given = self.keyword_values(e, names, what)
        missing = [name for name, default in params if name not in given and default is None]
        if missing:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} is missing argument `{missing[0]}`")
        self.arguments[e] = [
            given[name] if default is None else given.get(name) or ast.copy_location(copy.deepcopy(default), e)
            for name, default in params
        ]

    def keyword_values(self, e: ast.Call, names: list[str], what: str) -> dict[str, ast.expr]:
        given = dict(zip(names, e.args, strict=False))
        for kw in e.keywords:
            if kw.arg is None:
                raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, "`**kwargs` is not supported")
            if kw.arg not in names:
                raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"{what} has no parameter `{kw.arg}`")
            if kw.arg in given:
                raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"{what} got two values for `{kw.arg}`")
            given[kw.arg] = kw.value
        return given

    def call(self, e: ast.Call) -> Type:
        if any(isinstance(a, ast.Starred) for a in e.args):
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`*args` is not supported")
        if isinstance(e.func, ast.Name):
            return self.call_name(e, e.func.id)
        if isinstance(e.func, ast.Attribute):
            return self.call_attribute(e, e.func)
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "unsupported call")

    def call_name(self, e: ast.Call, name: str) -> Type:
        if name in self.current().vars:
            raise error_at(e.func, Code.INVALID_CALL, f"`{name}` is not a function")
        callee = self.funcs.get(name) or (None if e in self.assembled else self.funcs.get(f"{name}.__init__"))
        if callee is not None:
            return self.invoke(e, callee, callee.params, f"`{name}`")
        if name in self.classes:
            return self.construct(e, name)
        if e in self.keyed:
            return self.keyed_call(e, name)
        if name == "set":
            return self.set_of(e)
        if name in BUILTINS:
            return self.builtin_call(e, name)
        raise error_at(e.func, Code.UNRESOLVED_REFERENCE, f"`{name}` is not defined")

    def construct(self, e: ast.Call, name: str) -> ClassT:
        if e in self.assembled:
            for a in e.args:
                self.expr(a, None, Mode.OWN)
        else:
            cls = self.classes[name]
            self.bind(e, [(field, cls.defaults.get(field)) for field in cls.fields], f"`{name}`")
            self.args(e, [(t, Mode.OWN) for t in cls.fields.values()], f"`{name}`")
        self.calls[e] = ClassT(name)
        return ClassT(name)

    def builtin_call(self, e: ast.Call, name: str) -> Type:
        if name in LOOP_BUILTINS:
            raise error_at(e, Code.INVALID_CALL, f"{name}(...) can only be used in a for loop")
        if name == "isinstance":
            return self.instance_call(e)
        self.calls[e] = Intrinsic(name)
        if name in DEFAULTED and len(e.args) == 1:
            return self.extreme(e, name)
        if name not in ("sorted", "print"):
            no_keywords(e)
        if name in REDUCERS:
            return self.reduce_call(e, name)
        return self.builtin(e, name)

    def call_attribute(self, e: ast.Call, f: ast.Attribute) -> Type:
        if isinstance(f.value, ast.Name) and f.value.id == "math" and "math" not in self.current().vars:
            no_keywords(e)
            if not self.math:
                raise error_at(
                    f, Code.MISSING_IMPORT, f"`math.{f.attr}` is used without `import math`", self.import_fix("math")
                )
            if f.attr in MATH_ROUNDING:
                self.calls[e] = Intrinsic(f.attr)
                return self.builtin(e, f.attr)
            if f.attr not in MATH_FUNCS:
                raise error_at(f, Code.UNRESOLVED_IMPORT, f"`math.{f.attr}` is not supported")
            self.args(e, [(FLOAT, Mode.READ)], f"`math.{f.attr}`")
            self.calls[e] = Intrinsic(f.attr)
            return FLOAT
        if isinstance(f.value, ast.Name) and f.value.id == "copy" and "copy" not in self.current().vars:
            no_keywords(e)
            return self.deepcopy(e, f)
        if e in self.keyed:
            return self.keyed_call(e, "sort")
        static = self.static_method(f)
        if static is not None:
            return self.invoke(e, static, static.params, f"`{f.attr}`")
        t = self.bound_call(e, f)
        self.receivers.add(e)
        return t

    def bound_call(self, e: ast.Call, f: ast.Attribute) -> Type:
        partial = self.partial_kind(f.value, ast.List)
        if partial is not None and f.attr == "append":
            no_keywords(e)
            self.calls[e] = Intrinsic.APPEND
            return self.fill_list(e, f, partial)
        started = self.partial_kind(f.value, ast.Call)
        if started is not None and f.attr == "add":
            no_keywords(e)
            self.calls[e] = Intrinsic.SET_ADD
            (item,) = self.args(e, [(None, Mode.OWN)], "`add`")
            self.fill(started, set_type(item, e.args[0]))
            self.expr(f.value, None, Mode.INOUT)
            return NONE
        recv = self.base_type(f.value)
        if isinstance(recv, ClassT | DynT) and f"{recv.name}.{f.attr}" in self.funcs:
            return self.user_method(e, f, self.funcs[f"{recv.name}.{f.attr}"], recv)
        if f.attr not in KEYWORD_METHODS:
            no_keywords(e)
        t = self.method(e, f, recv)
        if e not in self.calls:
            self.calls[e] = Intrinsic(f.attr)
        return t

    def deepcopy(self, e: ast.Call, f: ast.Attribute) -> Type:
        if not self.copy_module:
            raise error_at(
                f, Code.MISSING_IMPORT, f"`copy.{f.attr}` is used without `import copy`", self.import_fix("copy")
            )
        if f.attr != "deepcopy":
            raise error_at(
                f,
                Code.UNRESOLVED_IMPORT,
                f"`copy.{f.attr}` is not supported",
                Fix("use `copy.deepcopy`", Applicability.UNSAFE, (replaced(f, "copy.deepcopy"),)),
            )
        (t,) = self.args(e, [(None, Mode.READ)], "`copy.deepcopy`")
        self.require_owned_copy(e, e, e.args[0], t)
        self.calls[e] = Intrinsic.COPY
        return t

    def static_method(self, f: ast.Attribute) -> Func | None:
        if not isinstance(f.value, ast.Name):
            return None
        var = self.current().vars.get(self.bindings.key(f.value))
        owner = var.type.name if var is not None and isinstance(var.type, ClassT) else None
        if var is None and f.value.id in self.classes:
            owner = f.value.id
        callee = self.funcs.get(f"{owner}.{f.attr}")
        if var is None and owner is not None and (callee is None or callee.receiver):
            raise error_at(
                f, Code.INVALID_CALL, f"`{owner}.{f.attr}` is not a static method", help_only("call it on an instance")
            )
        return callee if callee is not None and not callee.receiver else None

    def user_method(self, e: ast.Call, f: ast.Attribute, callee: Func, recv: Type) -> Type:
        if not callee.receiver:
            raise error_at(
                f, Code.INVALID_CALL, f"`{callee.name}` is a static method", help_only("call it on the class")
            )
        receiver, *params = callee.params
        if isinstance(recv, DynT):
            self.virtual_call(e, f, callee, recv)
        self.receive(f.value, recv, receiver.mode)
        ret = self.invoke(e, callee, params, f"`{f.attr}`")
        if isinstance(recv, DynT):
            self.calls[e] = FnDef(callee.name, virtual=True)
        return ret

    def invoke(self, e: ast.Call, callee: Func, params: list[Param], what: str) -> Type:
        self.bind(e, [(p.name, p.default) for p in params], what)
        self.args(e, [(p.type, p.mode) for p in params], what)
        self.calls[e] = FnDef(callee.name)
        return callee.ret

    def builtin(self, e: ast.Call, name: str) -> Type:
        if name == "print":
            for a in e.args:
                self.reads_exception(a)
                t = self.expr(a, None, Mode.READ)
                if not printable(t) and t != EXCEPTION:
                    raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"cannot print {show(t)}")
                self.require_shown(t, a, Code.INVALID_ARGUMENT_TYPE)
            self.print_keywords(e)
            return NONE
        intrinsic = Intrinsic(name)
        if intrinsic is Intrinsic.STR and e.args:
            self.reads_exception(e.args[0])
        if len(e.args) == 2 and any(len(key) == 3 and key[0] is intrinsic for key in CONVERSIONS):
            left, right = self.args(e, [(None, Mode.READ), (None, Mode.READ)], f"`{name}`")
            if (intrinsic, left, right) not in CONVERSIONS:
                raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` does not take {show(left)} and {show(right)}")
            return CONVERSIONS[(intrinsic, left, right)].result
        (t,) = self.args(e, [(None, Mode.READ)], f"`{name}`")
        if name in SIZED_BUILTINS and sized(t):
            intrinsic, result = SIZED_BUILTINS[name]
            self.calls[e] = intrinsic
            return result
        if (intrinsic, t) in CONVERSIONS:
            return CONVERSIONS[(intrinsic, t)].result
        if shown(intrinsic, t):
            self.require_shown(t, e.args[0], Code.INVALID_ARGUMENT_TYPE)
            return STR
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`{name}` does not take {show(t)}")

    def print_keywords(self, e: ast.Call) -> None:
        names = [kw.arg for kw in e.keywords]
        if any(n not in ("sep", "end") for n in names) or len(set(names)) != len(names):
            raise error_at(e, Code.INVALID_ARGUMENTS, "`print` takes only the `sep` and `end` keywords, each once")
        given = {kw.arg: kw.value for kw in e.keywords}
        separators: list[ast.expr] = []
        for name, text in PRINT_DEFAULTS:
            value = given.get(name) or ast.copy_location(ast.Constant(text), e)
            if self.expr(value, STR, Mode.READ) != STR:
                raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f"`{name}` must be a str")
            separators.append(value)
        self.arguments[e] = [*e.args, *separators]

    def method(self, e: ast.Call, f: ast.Attribute, recv: Type) -> Type:
        name = f.attr
        if isinstance(recv, DictT) and name in METHOD_OWNERS["dict"]:
            return self.dict_method(e, f, name, recv)
        if isinstance(recv, ListT) and name in METHOD_OWNERS["list"]:
            return self.list_method(e, f, name, recv)
        if recv == STR and name in METHOD_OWNERS["str"]:
            return self.str_method(e, f, name, recv)
        if isinstance(recv, SetT) and name in METHOD_OWNERS["set"]:
            return self.set_method(e, f, name, recv)
        if name == "copy":
            self.receive(f.value, recv, Mode.READ)
            self.require_owned_copy(f, e, f.value, recv)
            self.check_shallow_copy(e, f, recv)
            self.args(e, [], "`copy`")
            return recv
        owners = [kind for kind, names in METHOD_OWNERS.items() if name in names]
        if not owners:
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"unknown method `{name}`")
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`{name}` needs a {' or '.join(owners)}, got {show(recv)}")

    def fill(self, name: str, t: Type) -> None:
        target, literal = self.partial.pop(name)
        self.define_local(name, t, target.id)
        self.types[target] = t
        self.types[literal] = t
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
        pending = self.partial.get(name)
        return name if pending is not None and isinstance(pending[1], kind) else None

    def list_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: ListT) -> Type:
        self.receive(f.value, recv, Mode.READ if name in ("index", "count") else Mode.INOUT)
        if name in LIST_SEARCHES:
            return self.list_search(e, recv, name)
        if name == "extend":
            self.args(e, [(recv, Mode.READ)], "`extend`")
            copied_items(recv, e, "`extend`")
            return NONE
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

    def list_search(self, e: ast.Call, recv: ListT, name: str) -> Type:
        if not hashable(recv.elem):
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` looks for items that are {KEY_KINDS}, as `in` does; got {show(recv)}",
            )
        self.args(e, [(recv.elem, Mode.READ)], f"`{name}`")
        self.calls[e], ret = LIST_SEARCHES[name]
        return ret

    def reduce_call(self, e: ast.Call, name: str) -> Type:
        arg = e.args[0] if e.args else None
        if name in ("any", "all") and len(e.args) == 1 and isinstance(arg, ast.GeneratorExp):
            self.generators[arg] = Gather(name)
            return self.expr(arg, None, Mode.READ)
        if arg is None or len(e.args) > (2 if name == "sum" else 1):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one list or generator")
        if isinstance(arg, ast.GeneratorExp):
            self.generators[arg] = Gather.LIST
        given = self.expr(arg, None, Mode.READ)
        items = ListT(given.elem) if isinstance(given, SetT) else given
        if name == "sorted":
            items = ListT(items.key) if isinstance(items, DictT) else items
            self.sort_order(e, items, "sorted", [arg])
            assert isinstance(items, ListT)
            return copied_items(items, e, "`sorted`")
        if not isinstance(items, ListT):
            raise error_at(
                arg, Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes a list, a set or a generator, got {show(items)}"
            )
        if name == "sum":
            return self.sum_start(e, items.elem)
        return self.reduced(e, name, items)

    def extreme(self, e: ast.Call, name: str) -> Type:
        for kw in e.keywords:
            if kw.arg != "default":
                raise error_at(
                    kw.value, Code.INVALID_ARGUMENTS, f"`{name}` takes only the `key` or the `default` keyword"
                )
        elem = self.reduce_call(e, name)
        for kw in e.keywords:
            if self.expr(kw.value, elem, Mode.OWN) != elem:
                raise error_at(
                    kw.value,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"the default of `{name}` must be {show(elem)}, the type of its items",
                )
            self.calls[e] = DEFAULTED[name]
            self.arguments[e] = [e.args[0], kw.value]
        return elem

    def sum_start(self, e: ast.Call, elem: Type) -> Type:
        if elem not in REDUCIBLE["sum"]:
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"`sum` adds int or float items; got {show(elem)}")
        if len(e.args) == 2 and self.expr(e.args[1], elem, Mode.READ) != elem:
            raise error_at(e.args[1], Code.INVALID_ARGUMENT_TYPE, f"the start of this sum must be {show(elem)}")
        if len(e.args) == 1 and elem == FLOAT:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                "a float sum needs a start, like `sum(xs, 0.0)`; CPython gives the int 0 for no items",
            )
        return elem

    def reduced(self, e: ast.Call, name: str, items: ListT) -> Type:
        allowed = REDUCIBLE[name]
        if items.elem not in allowed:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` takes items of {' or '.join(show(t) for t in allowed)}; got {show(items)}",
            )
        self.calls[e] = REDUCED[name]
        return BOOL if name in ("any", "all") else items.elem

    def sort_order(self, e: ast.Call, items: Type, what: str, operands: list[ast.expr]) -> None:
        if not isinstance(items, ListT) or not ordered(items.elem):
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{what}` orders {ORDERABLE} items, or lists and tuples of them; got {show(items)}",
            )
        self.arguments[e] = [*operands, self.sort_keywords(e, what)]

    def sort_keywords(self, e: ast.Call, what: str) -> ast.expr:
        allowed = ("key", "reverse") if what in ("sort", "sorted") else ("key",)
        reverse: ast.expr = ast.copy_location(ast.Constant(False), e)
        for kw in e.keywords:
            if kw.arg == "default" and what in DEFAULTED:
                raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{what}` takes `default` only without `key`")
            if kw.arg not in allowed:
                names = " and ".join(f"`{a}`" for a in allowed)
                raise error_at(
                    kw.value,
                    Code.INVALID_ARGUMENTS,
                    f"`{what}` takes only the {names} keyword{'s' * (len(allowed) > 1)}",
                )
            if kw.arg == "reverse":
                reverse = kw.value
            elif e not in self.keyed:
                raise error_at(kw.value, Code.INVALID_ARGUMENT_TYPE, NOT_A_KEY)
        t = self.expr(reverse, BOOL, Mode.READ)
        if t != BOOL:
            raise error_at(reverse, Code.INVALID_ARGUMENT_TYPE, f"`reverse` must be a bool, got {show(t)}")
        return reverse

    def keyed_call(self, e: ast.Call, name: str) -> Type:
        keyed = self.keyed[e]
        reverse = self.sort_keywords(e, name)
        hidden = self.hidden_list(e, name, keyed.hidden)
        keys = self.expr(keyed.keys, None, Mode.READ)
        assert isinstance(keys, ListT)
        if not ordered(keys.elem):
            raise error_at(
                keyed.keys,
                Code.INVALID_ARGUMENT_TYPE,
                f"a key must give {ORDERABLE}, or lists and tuples of them; got {show(keys.elem)}",
            )
        if isinstance(e.func, ast.Attribute):
            return self.sort_by(e, e.func.value, [keyed.keys, e.func.value, reverse])
        if hidden is None:
            return self.keyed_index(e, name, keyed.keys)
        items = self.types[hidden]
        assert isinstance(items, ListT)
        self.calls[e] = KEYED_TARGETS[name]
        self.arguments[e] = [keyed.keys, hidden, reverse][: 3 if name == "sorted" else 2]
        return items if name == "sorted" else items.elem

    def hidden_list(self, e: ast.Call, name: str, hidden: tuple[str, ast.expr] | None) -> ast.Name | None:
        if hidden is None:
            return None
        local, source = hidden
        copying = name == "sorted" and self.is_variable_place(source)
        given = self.expr(source, None, Mode.READ if copying else Mode.OWN)
        t = self.listed(source, name, ListT(given.elem) if isinstance(given, SetT) else given)
        if copying:
            copied_items(t, e, "`sorted`")
        self.define_local(local, t, ast.unparse(source))
        listed = loaded(local, source)
        self.expr(listed, None, Mode.OWN)
        return listed

    def sort_by(self, e: ast.Call, receiver: ast.expr, arguments: list[ast.expr]) -> Type:
        self.listed(receiver, "sort", self.expr(receiver, None, Mode.INOUT))
        self.calls[e] = Intrinsic.SORT_BY
        self.arguments[e] = arguments
        return NONE

    def keyed_index(self, e: ast.Call, name: str, keys: ast.ListComp) -> Type:
        source = keys.generators[0].iter
        if not isinstance(self.types[source], SetT):
            self.listed(source, name, self.types[source])
        self.calls[e] = KEYED_INDEXES[name]
        self.arguments[e] = [keys]
        return INT

    def listed(self, source: ast.expr, name: str, t: Type) -> ListT:
        if not isinstance(t, ListT):
            raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`{name}` with a key takes a list, got {show(t)}")
        return t

    def import_fix(self, module: str) -> Fix:
        return Fix(f"add `import {module}`", Applicability.SAFE, (inserted(self.import_line, f"import {module}\n"),))

    def require_owned_copy(self, node: ast.AST, call: ast.Call, value: ast.expr, t: Type) -> None:
        if is_copy(t):
            text = ast.unparse(value)
            fix = Fix(f"use `{text}` itself", Applicability.UNSAFE, (replaced(call, text),))
            raise error_at(node, Code.INVALID_COPY, f"{show(t)} values are copied automatically", fix)

    def copy_fix(self, call: ast.Call, hint: str) -> Fix:
        edits = (replaced(call, hint),)
        if hint.startswith("copy.") and not self.copy_module:
            edits += self.import_fix("copy").edits
        return Fix(f"use `{hint}`", Applicability.UNSAFE, edits)

    def check_shallow_copy(self, call: ast.Call, f: ast.Attribute, t: Type) -> None:
        fix = self.copy_fix(call, copy_call(t, ast.unparse(f.value)))
        if t == STR:
            raise error_at(f, Code.INVALID_COPY, "a str has no `.copy()` in CPython", fix)
        if not isinstance(t, ListT | DictT | SetT):
            raise error_at(f, Code.INVALID_COPY, f"{show(t)} has no `.copy()` in CPython", fix)
        if shared_items(t):
            raise error_at(f, Code.SHARED_REFERENCE, f"`.copy()` copies only the outer {show(t)} in CPython", fix)

    def base_type(self, base: ast.expr) -> Type:
        t = self.variable_place(base)
        return self.expr(base, None, Mode.READ) if t is None else t

    def receive(self, base: ast.expr, recv: Type, use: Mode) -> None:
        if use is Mode.INOUT or self.is_variable_place(base):
            self.expr(base, None, use)

    def dict_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: DictT) -> Type:
        if name in DICT_VIEWS or name == "items":
            raise error_at(f, Code.INVALID_CALL, "`keys()`, `values()` and `items()` can only be looped over")
        self.receive(f.value, recv, Mode.INOUT if name == "pop" else Mode.READ)
        if name == "pop":
            self.args(e, [(recv.key, Mode.READ)], "`pop`")
            self.calls[e] = Intrinsic.DICT_POP
            return recv.value
        if not immutable(recv.value) and len(e.args) != 1:
            raise error_at(
                f,
                Code.INVALID_CALL,
                "`get` with a default returns the stored object or the default, so it needs int, float, bool or str "
                "values",
                help_only("use `k in d` and `d[k]`"),
            )
        if not immutable(recv.value):
            self.lookups.add(e)
        if len(e.args) == 1:
            self.args(e, [(recv.key, Mode.READ)], "`get`")
            self.calls[e] = Intrinsic.DICT_GET
            return OptT(recv.value)
        self.args(e, [(recv.key, Mode.READ), (recv.value, Mode.OWN)], "`get`")
        return recv.value

    def str_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type:
        self.receive(f.value, recv, Mode.READ)
        if name == "join":
            if len(e.args) == 1 and isinstance(e.args[0], ast.GeneratorExp):
                self.generators[e.args[0]] = Gather.JOIN
                self.expr(e.args[0], None, Mode.OWN)
                return STR
            self.args(e, [(ListT(STR), Mode.READ)], "`join`")
            return STR
        if name in SPLITS:
            return self.split(e, name)
        if name in STR_SIGNATURES:
            params, ret = STR_SIGNATURES[name]
            self.args(e, [(p, Mode.READ) for p in params], f"`{name}`")
            return ret
        required, ret, full, short = STR_OPTIONAL[name]
        given = len(e.args) > len(required)
        self.args(e, [(p, Mode.READ) for p in [*required, STR][: len(required) + given]], f"`{name}`")
        self.calls[e] = full if given else short
        return ret

    def split(self, e: ast.Call, name: str) -> Type:
        if len(e.args) > len(SPLIT_PARAMS):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes at most 2 arguments, got {len(e.args)}")
        given = self.keyword_values(e, [p for p, _ in SPLIT_PARAMS], f"`{name}`")
        passed = [(given[p], t) for p, t in SPLIT_PARAMS if p in given and not is_none(given[p])]
        self.arguments[e] = [a for a, _ in passed]
        self.args(e, [(t, Mode.READ) for _, t in passed], f"`{name}`")
        self.calls[e] = Intrinsic(name)
        return ListT(STR)

    def set_method(self, e: ast.Call, f: ast.Attribute, name: str, recv: SetT) -> Type:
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
        no_keywords(e)
        if len(e.args) != 1:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`set` takes one list, set or str, got {len(e.args)} arguments")
        arg = e.args[0]
        if isinstance(arg, ast.GeneratorExp):
            self.generators[arg] = Gather.SET
        t = self.expr(arg, None, Mode.OWN if isinstance(arg, ast.GeneratorExp) else Mode.READ)
        self.calls[e] = Intrinsic.SET_OF
        if isinstance(t, ListT | SetT):
            return set_type(t.elem, e)
        if t != STR:
            raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`set` takes a list, a set or a str, got {show(t)}")
        return SetT(STR)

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
            if t not in (recv, ListT(recv.elem)):
                raise error_at(
                    a,
                    Code.INVALID_ARGUMENT_TYPE,
                    f"`{op.value}` takes a {show(recv)} or a list[{show(recv.elem)}], got {show(t)}",
                )
        self.calls[e] = op
        return BOOL if op in SET_RESULTS else NONE if op in SET_CHANGES else recv

    def known_exception(self, node: ast.AST, name: str) -> None:
        if name not in EXCEPTIONS and name not in self.exceptions:
            names = ", ".join(EXCEPTIONS)
            raise error_at(
                node,
                Code.INVALID_RAISE,
                f"`{name}` is not an exception typethon knows",
                help_only(f"use one of {names} or an exception class"),
            )

    def reads_exception(self, e: ast.expr) -> None:
        if isinstance(e, ast.Name):
            self.exception_reads.add(e)

    def stmt_Raise(self, s: ast.Raise) -> None:
        if s.exc is None:
            if not self.handling:
                raise error_at(
                    s,
                    Code.INVALID_RAISE,
                    "a bare `raise` re-raises the exception being handled, so it belongs inside `except`",
                )
            return
        if isinstance(s.exc, ast.Name) and s.cause is None:
            _, var = self.variable(s.exc)
            if var is not None and var.type == EXCEPTION:
                self.reads_exception(s.exc)
                self.expr(s.exc, None, Mode.READ)
                return
        name, arg = self.raises[s] = raised(s)
        self.known_exception(s.exc or s, name)
        if arg is None:
            return
        if "KeyError" not in ancestors(name, self.exceptions):
            if self.expr(arg, STR, Mode.READ) != STR:
                raise error_at(arg, Code.INVALID_RAISE, "an exception message is a str")
            return
        t = self.expr(arg, None, Mode.READ)
        if not hashable(t):
            raise error_at(arg, Code.INVALID_RAISE, f"a KeyError holds the missing key, an {KEY_KINDS}, not {show(t)}")

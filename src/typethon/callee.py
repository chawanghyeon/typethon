import ast

from typethon.errors import error_at
from typethon.program import Class, Func
from typethon.types import (
    BOOL,
    FLOAT,
    INT,
    KEYS,
    NONE,
    STR,
    ClassT,
    DictT,
    ListT,
    Mode,
    Type,
    copy_call,
    is_copy,
    printable,
    show,
)

MATH_FUNCS = {"sqrt", "sin", "cos", "exp", "log"}
STR_METHODS = {"split": "split_sep", "strip": "strip_chars", "lstrip": "lstrip_chars", "rstrip": "rstrip_chars"}
STR_PREDICATES = ("isalpha", "isdigit", "isdecimal", "isalnum", "isnumeric", "isspace")
STR_SIGNATURES: dict[str, tuple[list[Type], Type]] = {
    **{name: ([], BOOL) for name in STR_PREDICATES},
    "startswith": ([STR], BOOL),
    "endswith": ([STR], BOOL),
    "find": ([STR], INT),
    "count": ([STR], INT),
    "replace": ([STR, STR], STR),
}
BUILTINS = {"len", "print", "str", "int", "float", "abs", "min", "max", "range", "enumerate", "sorted"}
DICT_VIEWS = {"keys": "keys", "values": "vals"}
UNARY_BUILTINS: dict[tuple[str, Type], Type] = {
    ("str", INT): STR,
    ("str", FLOAT): STR,
    ("str", BOOL): STR,
    ("int", INT): INT,
    ("int", STR): INT,
    ("int", FLOAT): INT,
    ("int", BOOL): INT,
    ("float", INT): FLOAT,
    ("float", FLOAT): FLOAT,
    ("abs", INT): INT,
    ("abs", FLOAT): FLOAT,
}


def called_name(e: ast.Call) -> str:
    if isinstance(e.func, ast.Name):
        return e.func.id
    return e.func.attr if isinstance(e.func, ast.Attribute) else ""


class Callee:
    classes: dict[str, Class]
    funcs: dict[str, Func]
    calls: dict[ast.Call, tuple[str, str]]
    math: bool
    copy_module: bool

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        raise NotImplementedError

    def place_type(self, e: ast.expr) -> Type:
        raise NotImplementedError

    def is_place(self, e: ast.expr) -> bool:
        raise NotImplementedError

    def current(self) -> Func:
        raise NotImplementedError

    def args(self, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]:
        if len(e.args) != len(expected):
            raise error_at(e, f"{what} takes {len(expected)} argument(s), got {len(e.args)}")
        types = []
        for i, (a, (t, mode)) in enumerate(zip(e.args, expected, strict=True)):
            got = self.expr(a, t, mode)
            if t is not None and got != t:
                raise error_at(a, f"argument {i + 1} of {what} must be {show(t)}, got {show(got)}")
            types.append(got)
        return types

    def call(self, e: ast.Call) -> Type:
        if e.keywords and called_name(e) not in ("sort", "sorted"):
            raise error_at(e, "keyword arguments are not supported")
        if any(isinstance(a, ast.Starred) for a in e.args):
            raise error_at(e, "`*args` is not supported")
        if isinstance(e.func, ast.Name):
            return self.call_name(e, e.func.id)
        if isinstance(e.func, ast.Attribute):
            return self.call_attribute(e, e.func)
        raise error_at(e, "unsupported call")

    def call_name(self, e: ast.Call, name: str) -> Type:
        if name in self.current().vars:
            raise error_at(e.func, f"`{name}` is not a function")
        if name in self.funcs:
            callee = self.funcs[name]
            self.args(e, [(p.type, p.mode) for p in callee.params], f"`{name}`")
            self.calls[e] = ("func", name)
            return callee.ret
        if name in self.classes:
            fields = self.classes[name].fields
            self.args(e, [(t, Mode.OWN) for t in fields.values()], f"`{name}`")
            self.calls[e] = ("ctor", name)
            return ClassT(name)
        if name in BUILTINS:
            self.calls[e] = ("builtin", name)
            return self.sorted_call(e) if name == "sorted" else self.builtin(e, name)
        raise error_at(e.func, f"`{name}` is not defined")

    def call_attribute(self, e: ast.Call, f: ast.Attribute) -> Type:
        if isinstance(f.value, ast.Name) and f.value.id == "math" and "math" not in self.current().vars:
            if not self.math:
                raise error_at(f, "add `import math` to use math functions")
            if f.attr not in MATH_FUNCS:
                raise error_at(f, f"`math.{f.attr}` is not supported")
            self.args(e, [(FLOAT, Mode.READ)], f"`math.{f.attr}`")
            self.calls[e] = ("math", f.attr)
            return FLOAT
        if isinstance(f.value, ast.Name) and f.value.id == "copy" and "copy" not in self.current().vars:
            return self.deepcopy(e, f)
        recv = self.receiver_type(f)
        if isinstance(recv, ClassT) and f"{recv.name}.{f.attr}" in self.funcs:
            return self.user_method(e, f, self.funcs[f"{recv.name}.{f.attr}"])
        self.calls[e] = ("method", f.attr)
        return self.method(e, f)

    def deepcopy(self, e: ast.Call, f: ast.Attribute) -> Type:
        if not self.copy_module:
            raise error_at(f, "add `import copy` to use `copy.deepcopy`")
        if f.attr != "deepcopy":
            raise error_at(f, f"`copy.{f.attr}` is not supported; use `copy.deepcopy`")
        (t,) = self.args(e, [(None, Mode.READ)], "`copy.deepcopy`")
        if is_copy(t):
            raise error_at(e, f"{show(t)} values are copied automatically")
        self.calls[e] = ("builtin", "deepcopy")
        return t

    def user_method(self, e: ast.Call, f: ast.Attribute, callee: Func) -> Type:
        receiver, *params = callee.params
        self.expr(f.value, receiver.type, receiver.mode)
        self.args(e, [(p.type, p.mode) for p in params], f"`{f.attr}`")
        self.calls[e] = ("func", callee.name)
        return callee.ret

    def builtin(self, e: ast.Call, name: str) -> Type:
        if name == "print":
            for a in e.args:
                t = self.expr(a, None, Mode.READ)
                if not printable(t):
                    raise error_at(a, f"cannot print {show(t)}")
            return NONE
        if name in ("range", "enumerate"):
            raise error_at(e, f"{name}(...) can only be used in a for loop")
        if name in ("min", "max"):
            left, right = self.args(e, [(None, Mode.READ), (None, Mode.READ)], f"`{name}`")
            if left != right or left not in (INT, FLOAT):
                raise error_at(e, f"`{name}` takes two ints or two floats")
            return left
        (t,) = self.args(e, [(None, Mode.READ)], f"`{name}`")
        if name == "len" and (t == STR or isinstance(t, ListT | DictT)):
            return INT
        if (name, t) in UNARY_BUILTINS:
            return UNARY_BUILTINS[(name, t)]
        if name == "str" and t == STR:
            return STR
        raise error_at(e, f"`{name}` does not take {show(t)}")

    def method(self, e: ast.Call, f: ast.Attribute) -> Type:
        name = f.attr
        if name in DICT_VIEWS or name == "items":
            raise error_at(f, "`keys()`, `values()` and `items()` can only be looped over")
        if name in ("get", "pop") and isinstance(self.receiver_type(f), DictT):
            return self.dict_method(e, f, name)
        if name in ("append", "pop", "insert", "reverse", "sort"):
            return self.list_method(e, f, name)
        if name in STR_METHODS or name in STR_SIGNATURES or name == "join":
            return self.str_method(e, f, name)
        if name == "copy":
            recv = self.expr(f.value, None, Mode.READ)
            if is_copy(recv):
                raise error_at(f, f"{show(recv)} values are copied automatically")
            self.check_shallow_copy(f, recv)
            self.args(e, [], "`copy`")
            return recv
        raise error_at(f, f"unknown method `{name}`")

    def list_method(self, e: ast.Call, f: ast.Attribute, name: str) -> Type:
        recv = self.expr(f.value, None, Mode.INOUT)
        if not isinstance(recv, ListT):
            raise error_at(f, f"`{name}` needs a list, got {show(recv)}")
        if name == "append":
            self.args(e, [(recv.elem, Mode.OWN)], "`append`")
            return NONE
        if name == "insert":
            self.args(e, [(INT, Mode.READ), (recv.elem, Mode.OWN)], "`insert`")
            return NONE
        if name in ("reverse", "sort"):
            self.args(e, [], f"`{name}`")
            if name == "sort":
                self.sort_order(e, recv, ("method", "sort"))
            return NONE
        if e.args:
            self.args(e, [(INT, Mode.READ)], "`pop`")
            self.calls[e] = ("method", "pop_at")
        else:
            self.args(e, [], "`pop`")
        return recv.elem

    def sorted_call(self, e: ast.Call) -> Type:
        (t,) = self.args(e, [(None, Mode.READ)], "`sorted`")
        items = ListT(t.key) if isinstance(t, DictT) else t
        self.sort_order(e, items, ("builtin", "sorted"))
        return items

    def sort_order(self, e: ast.Call, items: Type, callee: tuple[str, str]) -> None:
        if not isinstance(items, ListT) or items.elem not in KEYS:
            raise error_at(e, f"`{callee[1]}` orders int, str or bool items; got {show(items)}")
        for kw in e.keywords:
            if kw.arg != "reverse" or not isinstance(kw.value, ast.Constant) or not isinstance(kw.value.value, bool):
                raise error_at(kw.value, f"`{callee[1]}` takes only `reverse=True` or `reverse=False`")
            if kw.value.value:
                self.calls[e] = (callee[0], callee[1] + "_desc")

    def check_shallow_copy(self, f: ast.Attribute, t: Type) -> None:
        hint = copy_call(t, ast.unparse(f.value))
        if t == STR:
            raise error_at(f, f"a str has no `.copy()` in CPython; use `{hint}`")
        if not isinstance(t, ListT | DictT):
            raise error_at(f, f"{show(t)} has no `.copy()` in CPython; use `{hint}`")
        if not hint.endswith(".copy()"):
            raise error_at(f, f"`.copy()` copies only the outer {show(t)} in CPython; use `{hint}`")

    def receiver_type(self, f: ast.Attribute) -> Type:
        return self.place_type(f.value) if self.is_place(f.value) else self.expr(f.value, None, Mode.READ)

    def dict_method(self, e: ast.Call, f: ast.Attribute, name: str) -> Type:
        recv = self.expr(f.value, None, Mode.INOUT if name == "pop" else Mode.READ)
        assert isinstance(recv, DictT)
        if name == "pop":
            self.args(e, [(recv.key, Mode.READ)], "`pop`")
            self.calls[e] = ("method", "dict_pop")
            return recv.value
        if not is_copy(recv.value):
            raise error_at(f, "`get` returns a copy, so it needs int, float or bool values; use `k in d` and `d[k]`")
        self.args(e, [(recv.key, Mode.READ), (recv.value, Mode.OWN)], "`get`")
        return recv.value

    def str_method(self, e: ast.Call, f: ast.Attribute, name: str) -> Type:
        recv = self.expr(f.value, None, Mode.READ)
        if recv != STR:
            raise error_at(f, f"`{name}` needs a str, got {show(recv)}")
        if name == "join":
            self.args(e, [(ListT(STR), Mode.READ)], "`join`")
            return STR
        if name in STR_SIGNATURES:
            params, ret = STR_SIGNATURES[name]
            self.args(e, [(p, Mode.READ) for p in params], f"`{name}`")
            return ret
        if e.args:
            self.args(e, [(STR, Mode.READ)], f"`{name}`")
            self.calls[e] = ("method", STR_METHODS[name])
        return ListT(STR) if name == "split" else STR

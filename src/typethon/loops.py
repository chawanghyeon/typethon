import ast

from typethon.callee import DICT_VIEWS
from typethon.collect import Collector
from typethon.errors import error_at
from typethon.program import Var
from typethon.syntax import call_args, calls_builtin, is_constant
from typethon.types import INT, STR, DictT, Kind, ListT, Mode, TupleT, Type, show


class Loops(Collector):
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    calls: dict[ast.Call, tuple[str, str]]
    range_loops: set[ast.For]
    dict_loops: dict[ast.For, str]
    tuple_loops: dict[ast.For, str]
    reversed_loops: set[ast.For]

    def stmt_For(self, s: ast.For) -> None:
        if isinstance(s.target, ast.Tuple):
            self.tuple_loop(s, s.target)
        elif isinstance(s.target, ast.Name):
            kind, elem = self.loop_element(s)
            self.loop_var(s.target, kind, elem)
            self.loop(s.body)
        else:
            raise error_at(s.target, "a for loop needs a loop variable or a tuple of them")
        self.block(s.orelse)

    def loop_var(self, target: ast.expr, kind: Kind, elem: Type) -> None:
        if not isinstance(target, ast.Name):
            raise error_at(target, "a loop unpacks into plain variables")
        func, var = self.variable(target)
        if var is None:
            self.declare(func, target, target.id, Var(kind, elem))
        elif var.kind != kind or var.type != elem:
            known = f"`{target.id}` is already a {var.kind.value} of type {show(var.type)}"
            raise error_at(target, f"{known}; give this loop another variable name")
        self.types[target] = elem

    def tuple_loop(self, s: ast.For, target: ast.Tuple) -> None:
        how, kinds, elems = self.tuple_elements(self.loop_source(s))
        if s in self.reversed_loops and how != "list":
            raise error_at(s.iter, "`reversed` takes a list or range(...)")
        if len(elems) != len(target.elts):
            raise error_at(target, f"cannot unpack {len(elems)} values into {len(target.elts)} names")
        for name, kind, elem in zip(target.elts, kinds, elems, strict=True):
            self.loop_var(name, kind, elem)
        self.tuple_loops[s] = how
        self.loop(s.body)

    def tuple_elements(self, it: ast.expr) -> tuple[str, list[Kind], list[Type]]:
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) and it.func.attr == "items":
            t = self.expr(it.func.value, None, Mode.READ)
            if it.args or not isinstance(t, DictT):
                raise error_at(it, "`items()` takes no arguments and needs a dict")
            return "items", [Kind.LOOP, Kind.LOOP], [t.key, t.value]
        if calls_builtin(it, "enumerate"):
            return self.enumerate_elements(it)
        if calls_builtin(it, "zip"):
            return self.zip_elements(it)
        t = self.expr(it, None, Mode.READ)
        if not (isinstance(t, ListT) and isinstance(t.elem, TupleT)):
            raise error_at(it, f"can only unpack a list of tuples, `items()` or `enumerate(...)`, got {show(t)}")
        return "list", [Kind.LOOP] * len(t.elem.elems), list(t.elem.elems)

    def enumerate_elements(self, it: ast.Call) -> tuple[str, list[Kind], list[Type]]:
        args = call_args(it)
        if not 1 <= len(args) <= 2 or len(it.args) < 1 or any(kw.arg != "start" for kw in it.keywords):
            raise error_at(it, "`enumerate` takes a list or a str and an optional int start")
        t = self.expr(args[0], None, Mode.READ)
        if len(args) == 2 and self.expr(args[1], INT, Mode.READ) != INT:
            raise error_at(args[1], "the `enumerate` start must be an int")
        self.calls[it] = ("builtin", "enumerate")
        if t == STR:
            return "enumerate", [Kind.LOCAL, Kind.LOCAL], [INT, STR]
        if not isinstance(t, ListT):
            raise error_at(it, f"`enumerate` takes a list or a str, got {show(t)}")
        return "enumerate", [Kind.LOCAL, Kind.LOOP], [INT, t.elem]

    def zip_elements(self, it: ast.Call) -> tuple[str, list[Kind], list[Type]]:
        strict = [kw for kw in it.keywords if kw.arg == "strict" and is_constant(kw.value, False)]
        if not it.args or len(strict) != len(it.keywords):
            raise error_at(it, "`zip` takes lists and an optional `strict=False`")
        elems = []
        for a in it.args:
            t = self.expr(a, None, Mode.READ)
            if not isinstance(t, ListT):
                raise error_at(a, f"`zip` takes lists, got {show(t)}")
            elems.append(t.elem)
        self.calls[it] = ("builtin", "zip")
        return "zip", [Kind.LOOP] * len(elems), elems

    def loop_source(self, s: ast.For) -> ast.expr:
        it = s.iter
        if calls_builtin(it, "reversed"):
            if len(it.args) != 1 or it.keywords:
                raise error_at(it, "`reversed` takes one list or range(...)")
            self.calls[it] = ("builtin", "reversed")
            self.reversed_loops.add(s)
            return it.args[0]
        return it

    def loop_element(self, s: ast.For) -> tuple[Kind, Type]:
        it = self.loop_source(s)
        kind, elem = self.loop_over(s, it)
        if s in self.reversed_loops and (s in self.dict_loops or self.types.get(it) == STR):
            raise error_at(s.iter, "`reversed` takes a list or range(...)")
        return kind, elem

    def loop_over(self, s: ast.For, it: ast.expr) -> tuple[Kind, Type]:
        if calls_builtin(it, "range"):
            if not 1 <= len(it.args) <= 3 or it.keywords:
                raise error_at(it, "range takes one to three int arguments")
            for a in it.args:
                if self.expr(a, INT, Mode.READ) != INT:
                    raise error_at(a, "range arguments must be int")
            self.calls[it] = ("builtin", "range")
            self.range_loops.add(s)
            return Kind.LOCAL, INT
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) and it.func.attr in DICT_VIEWS:
            return self.dict_view_loop(s, it, it.func)
        if isinstance(it, ast.Tuple):
            t = self.list_literal(it, None)
            self.types[it] = t
            self.uses[it] = Mode.READ
            assert isinstance(t, ListT)
            return Kind.LOOP, t.elem
        t = self.expr(it, None, Mode.READ)
        if isinstance(t, DictT):
            self.dict_loops[s] = "keys"
            return Kind.LOOP, t.key
        if t == STR:
            return Kind.LOCAL, STR
        if isinstance(t, ListT):
            return Kind.LOOP, t.elem
        raise error_at(it, f"can only loop over a list, a str or range(...), got {show(t)}")

    def dict_view_loop(self, s: ast.For, it: ast.Call, f: ast.Attribute) -> tuple[Kind, Type]:
        if it.args or it.keywords:
            raise error_at(it, f"`{f.attr}` takes no arguments")
        t = self.expr(f.value, None, Mode.READ)
        if not isinstance(t, DictT):
            raise error_at(f, f"`{f.attr}` needs a dict, got {show(t)}")
        self.dict_loops[s] = DICT_VIEWS[f.attr]
        return Kind.LOOP, t.key if f.attr == "keys" else t.value

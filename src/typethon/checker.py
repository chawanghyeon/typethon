import ast
from dataclasses import dataclass, field

from typethon.errors import CompileError, error_at
from typethon.types import (
    BOOL,
    FLOAT,
    INT,
    NONE,
    PRIMS,
    STR,
    ClassT,
    Kind,
    ListT,
    Mode,
    Type,
    is_copy,
    printable,
    show,
)

ALLOWED_IMPORTS = {
    ("__future__", "annotations"),
    ("dataclasses", "dataclass"),
    ("typethon", "inout"),
    ("typethon", "own"),
}
MATH_FUNCS = {"sqrt", "sin", "cos", "exp", "log"}
BUILTINS = {"len", "print", "str", "int", "float", "abs", "min", "max", "range"}
RESERVED = BUILTINS | set(PRIMS) | {"list", "inout", "own", "math", "None", "True", "False"}
UNARY_BUILTINS: dict[tuple[str, Type], Type] = {
    ("str", INT): STR,
    ("str", FLOAT): STR,
    ("str", BOOL): STR,
    ("int", INT): INT,
    ("int", FLOAT): INT,
    ("int", BOOL): INT,
    ("float", INT): FLOAT,
    ("float", FLOAT): FLOAT,
    ("abs", INT): INT,
    ("abs", FLOAT): FLOAT,
}
MODE_KIND = {Mode.READ: Kind.READ, Mode.INOUT: Kind.INOUT, Mode.OWN: Kind.OWN}


@dataclass
class Var:
    kind: Kind
    type: Type


@dataclass
class Param:
    name: str
    type: Type
    mode: Mode


@dataclass
class Func:
    name: str
    params: list[Param]
    ret: Type
    node: ast.FunctionDef
    vars: dict[str, Var] = field(default_factory=dict)


@dataclass
class Class:
    name: str
    fields: dict[str, Type]
    node: ast.ClassDef


@dataclass
class Program:
    classes: dict[str, Class]
    class_order: list[str]
    funcs: dict[str, Func]
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    calls: dict[ast.Call, tuple[str, str]]
    range_loops: set[ast.For]


def is_place(e: ast.expr) -> bool:
    if isinstance(e, ast.Name):
        return True
    if isinstance(e, ast.Attribute | ast.Subscript):
        return is_place(e.value)
    return False


def root_name(e: ast.expr) -> str:
    while isinstance(e, ast.Attribute | ast.Subscript):
        e = e.value
    assert isinstance(e, ast.Name)
    return e.id


def _is_allowed_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and all(
        (node.module, a.name) in ALLOWED_IMPORTS and a.asname is None for a in node.names
    )


def _is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If) or node.orelse:
        return False
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


class Checker:
    def __init__(self, tree: ast.Module) -> None:
        self.tree = tree
        self.classes: dict[str, Class] = {}
        self.funcs: dict[str, Func] = {}
        self.types: dict[ast.expr, Type] = {}
        self.uses: dict[ast.expr, Mode] = {}
        self.calls: dict[ast.Call, tuple[str, str]] = {}
        self.range_loops: set[ast.For] = set()
        self.math = False
        self.func: Func | None = None
        self.loops = 0

    def run(self) -> Program:
        class_nodes, func_nodes = self.top_level()
        for node in class_nodes:
            if node.name in RESERVED or node.name in self.classes:
                raise error_at(node, f"`{node.name}` is already a name; choose another class name")
            self.classes[node.name] = Class(node.name, {}, node)
        for node in class_nodes:
            self.class_fields(node)
        order = self.class_order()
        for node in func_nodes:
            self.signature(node)
        self.check_main()
        for func in self.funcs.values():
            self.func = func
            self.loops = 0
            self.block(func.node.body)
        return Program(self.classes, order, self.funcs, self.types, self.uses, self.calls, self.range_loops)

    def top_level(self) -> tuple[list[ast.ClassDef], list[ast.FunctionDef]]:
        class_nodes: list[ast.ClassDef] = []
        func_nodes: list[ast.FunctionDef] = []
        for node in self.tree.body:
            if isinstance(node, ast.ClassDef):
                class_nodes.append(node)
            elif isinstance(node, ast.FunctionDef):
                func_nodes.append(node)
            elif isinstance(node, ast.Import) and [(a.name, a.asname) for a in node.names] == [("math", None)]:
                self.math = True
            elif not (_is_allowed_import(node) or _is_main_guard(node)):
                raise error_at(
                    node,
                    'only def, class, imports and the `if __name__ == "__main__"` guard may appear at the top level',
                )
        return class_nodes, func_nodes

    def check_main(self) -> None:
        main = self.funcs.get("main")
        if main is None:
            raise CompileError("missing `def main() -> None`", 1, 1)
        if main.params or main.ret != NONE:
            raise error_at(main.node, "`main` takes no parameters and returns None")

    def class_fields(self, node: ast.ClassDef) -> None:
        if node.bases or node.keywords:
            raise error_at(node, "classes cannot inherit")
        for deco in node.decorator_list:
            if not (isinstance(deco, ast.Name) and deco.id == "dataclass"):
                raise error_at(deco, "the only class decorator allowed is `@dataclass`")
        fields = self.classes[node.name].fields
        for item in node.body:
            if isinstance(item, ast.Pass):
                continue
            if not (isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.value is None):
                raise error_at(item, "a class body holds only field annotations like `x: int`")
            fields[item.target.id] = self.resolve(item.annotation)

    def class_order(self) -> list[str]:
        order: list[str] = []
        state: dict[str, str] = {}

        def visit(name: str) -> None:
            if state.get(name) == "done":
                return
            if state.get(name) == "active":
                raise error_at(
                    self.classes[name].node,
                    f"class `{name}` contains itself by value; hold it in a list instead",
                )
            state[name] = "active"
            for t in self.classes[name].fields.values():
                if isinstance(t, ClassT):
                    visit(t.name)
            state[name] = "done"
            order.append(name)

        for name in self.classes:
            visit(name)
        return order

    def resolve(self, node: ast.expr, allow_none: bool = False) -> Type:
        if isinstance(node, ast.Name):
            if node.id in PRIMS:
                return PRIMS[node.id]
            if node.id in self.classes:
                return ClassT(node.id)
        if allow_none and isinstance(node, ast.Constant) and node.value is None:
            return NONE
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "list":
            return ListT(self.resolve(node.slice))
        raise error_at(node, f"unknown type `{ast.unparse(node)}`")

    def signature(self, node: ast.FunctionDef) -> None:
        name = node.name
        if name in RESERVED or name in self.classes or name in self.funcs:
            raise error_at(node, f"`{name}` is already a name; choose another function name")
        if node.decorator_list:
            raise error_at(node, "function decorators are not supported")
        args = node.args
        if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults:
            raise error_at(node, "only plain positional parameters are supported")
        if node.returns is None:
            raise error_at(node, f"function `{name}` needs a return annotation like `-> None`")
        func = Func(name, [], self.resolve(node.returns, allow_none=True), node)
        for arg in args.args:
            if arg.annotation is None:
                raise error_at(arg, f"parameter `{arg.arg}` needs a type annotation")
            mode, ann = Mode.READ, arg.annotation
            if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in ("inout", "own"):
                mode, ann = Mode(ann.value.id), ann.slice
            t = self.resolve(ann)
            self.check_name(arg.arg, arg)
            func.params.append(Param(arg.arg, t, mode))
            func.vars[arg.arg] = Var(MODE_KIND[mode], t)
        self.funcs[name] = func

    def check_name(self, name: str, node: ast.AST) -> None:
        if name in RESERVED or name in self.classes or (name in self.funcs and self.func is not None):
            raise error_at(node, f"`{name}` is already a name; choose another variable name")

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def block(self, body: list[ast.stmt]) -> None:
        for s in body:
            self.stmt(s)

    def stmt(self, s: ast.stmt) -> None:
        handler = getattr(self, f"stmt_{type(s).__name__}", None)
        if handler is None:
            raise error_at(s, f"unsupported statement `{type(s).__name__}`")
        handler(s)

    def stmt_Assign(self, s: ast.Assign) -> None:
        if len(s.targets) != 1:
            raise error_at(s, "chained assignment is not supported")
        self.assign(s.targets[0], s.value, None)

    def stmt_AnnAssign(self, s: ast.AnnAssign) -> None:
        if not isinstance(s.target, ast.Name):
            raise error_at(s, "an annotated assignment needs a plain variable")
        if s.value is None:
            raise error_at(s, f"`{s.target.id}` needs a value")
        self.assign(s.target, s.value, self.resolve(s.annotation))

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        target = self.place_type(s.target)
        value = self.expr(s.value, target, Mode.READ)
        result = self.binop_type(s.op, target, value, s)
        if result != target:
            raise error_at(s, f"this would change the type from {show(target)} to {show(result)}")

    def stmt_Expr(self, s: ast.Expr) -> None:
        if not isinstance(s.value, ast.Call):
            raise error_at(s, "an expression statement must be a call")
        self.expr(s.value, None, Mode.OWN)

    def stmt_If(self, s: ast.If) -> None:
        self.condition(s.test)
        self.block(s.body)
        self.block(s.orelse)

    def stmt_While(self, s: ast.While) -> None:
        if s.orelse:
            raise error_at(s, "`while ... else` is not supported")
        self.condition(s.test)
        self.loop(s.body)

    def stmt_Return(self, s: ast.Return) -> None:
        func = self.current()
        if s.value is None:
            if func.ret != NONE:
                raise error_at(s, f"`{func.name}` must return {show(func.ret)}")
            return
        if func.ret == NONE:
            raise error_at(s, f"`{func.name}` returns None and cannot return a value")
        t = self.expr(s.value, func.ret, Mode.OWN)
        if t != func.ret:
            raise error_at(s, f"`{func.name}` must return {show(func.ret)}, got {show(t)}")

    def stmt_Break(self, s: ast.Break | ast.Continue) -> None:
        if not self.loops:
            raise error_at(s, "`break` and `continue` must be inside a loop")

    stmt_Continue = stmt_Break

    def stmt_Pass(self, s: ast.Pass) -> None:
        pass

    def loop(self, body: list[ast.stmt]) -> None:
        self.loops += 1
        self.block(body)
        self.loops -= 1

    def condition(self, test: ast.expr) -> None:
        t = self.expr(test, BOOL, Mode.READ)
        if t != BOOL:
            raise error_at(test, f"a condition must be bool, got {show(t)}")

    def stmt_For(self, s: ast.For) -> None:
        if s.orelse:
            raise error_at(s, "`for ... else` is not supported")
        if not isinstance(s.target, ast.Name):
            raise error_at(s.target, "a for loop needs a single loop variable")
        it = s.iter
        func = self.current()
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range":
            if not 1 <= len(it.args) <= 3 or it.keywords:
                raise error_at(it, "range takes one to three int arguments")
            for a in it.args:
                if self.expr(a, INT, Mode.READ) != INT:
                    raise error_at(a, "range arguments must be int")
            self.calls[it] = ("builtin", "range")
            self.range_loops.add(s)
            kind, elem = Kind.LOCAL, INT
        else:
            t = self.expr(it, None, Mode.READ)
            if not isinstance(t, ListT):
                raise error_at(it, f"can only loop over a list or range(...), got {show(t)}")
            kind, elem = Kind.LOOP, t.elem
        name = s.target.id
        var = func.vars.get(name)
        if var is None:
            self.check_name(name, s.target)
            func.vars[name] = Var(kind, elem)
        elif var.kind != kind or var.type != elem:
            raise error_at(s.target, f"`{name}` is already a {var.kind.value} of type {show(var.type)}")
        self.types[s.target] = elem
        self.loop(s.body)

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        func = self.current()
        if isinstance(target, ast.Name):
            name = target.id
            var = func.vars.get(name)
            if var is not None and annot is not None and annot != var.type:
                raise error_at(target, f"`{name}` was already declared as {show(var.type)}")
            expected = annot or (var.type if var else None)
            t = self.expr(value, expected, Mode.OWN)
            if t == NONE:
                raise error_at(value, "this call returns None and has no value to assign")
            if expected is not None and t != expected:
                raise error_at(value, f"cannot assign {show(t)} to `{name}` of type {show(expected)}")
            if var is None:
                self.check_name(name, target)
                func.vars[name] = Var(Kind.LOCAL, t)
            self.types[target] = t
        elif isinstance(target, ast.Attribute | ast.Subscript):
            place = self.place_type(target)
            t = self.expr(value, place, Mode.OWN)
            if t != place:
                raise error_at(value, f"cannot assign {show(t)} to a place of type {show(place)}")
        else:
            raise error_at(target, "can only assign to a variable, a field or a list element")

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and is_place(e.value):
            t = self.member_type(e, self.place_type(e.value))
        else:
            raise error_at(e, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        var = self.current().vars.get(e.id)
        if var is not None:
            return var.type
        if e.id in self.funcs or e.id in self.classes:
            raise error_at(e, f"`{e.id}` must be called")
        raise error_at(e, f"`{e.id}` is not defined")

    def member_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        if isinstance(e, ast.Attribute):
            if not isinstance(base, ClassT):
                raise error_at(e, f"{show(base)} has no fields")
            fields = self.classes[base.name].fields
            if e.attr not in fields:
                raise error_at(e, f"`{base.name}` has no field `{e.attr}`")
            return fields[e.attr]
        if not isinstance(base, ListT):
            raise error_at(e, f"only lists can be indexed, got {show(base)}")
        if isinstance(e.slice, ast.Slice):
            raise error_at(e, "slices are not supported")
        if self.expr(e.slice, INT, Mode.READ) != INT:
            raise error_at(e.slice, "a list index must be int")
        return base.elem

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        t = self.infer(e, expected, use)
        self.types[e] = t
        self.uses[e] = use
        if use is Mode.INOUT and not is_place(e):
            raise error_at(e, "an inout argument must be a variable, a field or a list element")
        return t

    def infer(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        handler = getattr(self, f"infer_{type(e).__name__}", None)
        if handler is None:
            raise error_at(e, f"unsupported expression `{ast.unparse(e)}`")
        return handler(e, expected, use)

    def infer_Constant(self, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
        return self.constant(e)

    def infer_Name(self, e: ast.Name, expected: Type | None, use: Mode) -> Type:
        return self.name_type(e)

    def infer_Attribute(self, e: ast.Attribute | ast.Subscript, expected: Type | None, use: Mode) -> Type:
        base = self.place_type(e.value) if is_place(e.value) else self.expr(e.value, None, Mode.READ)
        return self.member_type(e, base)

    infer_Subscript = infer_Attribute

    def infer_BinOp(self, e: ast.BinOp, expected: Type | None, use: Mode) -> Type:
        left = self.expr(e.left, None, Mode.READ)
        right = self.expr(e.right, None, Mode.READ)
        return self.binop_type(e.op, left, right, e)

    def infer_UnaryOp(self, e: ast.UnaryOp, expected: Type | None, use: Mode) -> Type:
        t = self.expr(e.operand, None, Mode.READ)
        if isinstance(e.op, ast.Not) and t == BOOL:
            return BOOL
        if isinstance(e.op, ast.USub | ast.UAdd) and t in (INT, FLOAT):
            return t
        raise error_at(e, f"unsupported operand type {show(t)}")

    def infer_BoolOp(self, e: ast.BoolOp, expected: Type | None, use: Mode) -> Type:
        for v in e.values:
            if self.expr(v, BOOL, Mode.READ) != BOOL:
                raise error_at(v, "`and` and `or` take bool operands")
        return BOOL

    def infer_Compare(self, e: ast.Compare, expected: Type | None, use: Mode) -> Type:
        return self.compare(e)

    def infer_IfExp(self, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
        self.condition(e.test)
        body = self.expr(e.body, expected, use)
        orelse = self.expr(e.orelse, expected or body, use)
        if body != orelse:
            raise error_at(e, f"both branches must have one type, got {show(body)} and {show(orelse)}")
        return body

    def infer_List(self, e: ast.List, expected: Type | None, use: Mode) -> Type:
        return self.list_literal(e, expected)

    def infer_Call(self, e: ast.Call, expected: Type | None, use: Mode) -> Type:
        return self.call(e)

    def constant(self, e: ast.Constant) -> Type:
        v = e.value
        if isinstance(v, bool):
            return BOOL
        if isinstance(v, int):
            if v >= 2**63:
                raise error_at(e, "integer literal does not fit in 64 bits")
            return INT
        if isinstance(v, float):
            return FLOAT
        if isinstance(v, str):
            return STR
        if v is None:
            raise error_at(e, "`None` is only allowed as a return annotation")
        raise error_at(e, f"unsupported literal `{ast.unparse(e)}`")

    def binop_type(self, op: ast.operator, left: Type, right: Type, node: ast.AST) -> Type:
        if left != right:
            if {left, right} == {INT, FLOAT}:
                raise error_at(node, "cannot mix int and float; convert with float(x)")
            raise error_at(node, f"unsupported operand types {show(left)} and {show(right)}")
        if left == STR and isinstance(op, ast.Add):
            return STR
        if left == INT and isinstance(op, ast.Add | ast.Sub | ast.Mult | ast.FloorDiv | ast.Mod):
            return INT
        if left in (INT, FLOAT) and isinstance(op, ast.Div):
            return FLOAT
        if left == FLOAT and isinstance(op, ast.Add | ast.Sub | ast.Mult | ast.FloorDiv | ast.Mod):
            return FLOAT
        raise error_at(node, f"unsupported operator for {show(left)}")

    def compare(self, e: ast.Compare) -> Type:
        if len(e.ops) != 1:
            raise error_at(e, "chained comparisons are not supported")
        op = e.ops[0]
        left = self.expr(e.left, None, Mode.READ)
        right = self.expr(e.comparators[0], None, Mode.READ)
        if left != right:
            raise error_at(e, f"cannot compare {show(left)} with {show(right)}")
        if isinstance(op, ast.Eq | ast.NotEq) and left in (INT, FLOAT, BOOL, STR):
            return BOOL
        if isinstance(op, ast.Lt | ast.LtE | ast.Gt | ast.GtE) and left in (INT, FLOAT, STR):
            return BOOL
        raise error_at(e, f"unsupported comparison for {show(left)}")

    def list_literal(self, e: ast.List, expected: Type | None) -> Type:
        if not e.elts:
            if not isinstance(expected, ListT):
                raise error_at(e, "cannot infer the type of `[]`; annotate it like `xs: list[int] = []`")
            return expected
        elem = expected.elem if isinstance(expected, ListT) else None
        first = self.expr(e.elts[0], elem, Mode.OWN)
        for el in e.elts[1:]:
            t = self.expr(el, first, Mode.OWN)
            if t != first:
                raise error_at(el, f"list elements must share one type, got {show(first)} and {show(t)}")
        return ListT(first)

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
        if e.keywords:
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
            return self.builtin(e, name)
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
        self.calls[e] = ("method", f.attr)
        return self.method(e, f)

    def builtin(self, e: ast.Call, name: str) -> Type:
        if name == "print":
            for a in e.args:
                t = self.expr(a, None, Mode.READ)
                if not printable(t):
                    raise error_at(a, f"cannot print {show(t)}")
            return NONE
        if name == "range":
            raise error_at(e, "range(...) can only be used in a for loop")
        if name in ("min", "max"):
            left, right = self.args(e, [(None, Mode.READ), (None, Mode.READ)], f"`{name}`")
            if left != right or left not in (INT, FLOAT):
                raise error_at(e, f"`{name}` takes two ints or two floats")
            return left
        (t,) = self.args(e, [(None, Mode.READ)], f"`{name}`")
        if name == "len" and (t == STR or isinstance(t, ListT)):
            return INT
        if (name, t) in UNARY_BUILTINS:
            return UNARY_BUILTINS[(name, t)]
        if name == "str" and t == STR:
            raise error_at(e, "use `.copy()` to copy a string")
        raise error_at(e, f"`{name}` does not take {show(t)}")

    def method(self, e: ast.Call, f: ast.Attribute) -> Type:
        name = f.attr
        if name in ("append", "pop"):
            recv = self.expr(f.value, None, Mode.INOUT)
            if not isinstance(recv, ListT):
                raise error_at(f, f"`{name}` needs a list, got {show(recv)}")
            if name == "append":
                self.args(e, [(recv.elem, Mode.OWN)], "`append`")
                return NONE
            self.args(e, [], "`pop`")
            return recv.elem
        if name == "copy":
            recv = self.expr(f.value, None, Mode.READ)
            if is_copy(recv):
                raise error_at(f, f"{show(recv)} values are copied automatically")
            self.args(e, [], "`copy`")
            return recv
        raise error_at(f, f"unknown method `{name}`")


def check_types(tree: ast.Module) -> Program:
    return Checker(tree).run()

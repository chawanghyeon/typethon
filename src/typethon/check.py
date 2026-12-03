import ast
from dataclasses import dataclass, field

from typethon.errors import CompileError, error_at
from typethon.syntax import Module, validate
from typethon.types import (
    BOOL,
    FLOAT,
    INT,
    KEYS,
    NONE,
    PRIMS,
    STR,
    ClassT,
    DictT,
    Kind,
    ListT,
    Mode,
    OptT,
    Type,
    is_copy,
    printable,
    show,
)

MATH_FUNCS = {"sqrt", "sin", "cos", "exp", "log"}
STR_METHODS = {"split": "split_sep", "strip": "strip_chars", "lstrip": "lstrip_chars", "rstrip": "rstrip_chars"}
BUILTINS = {"len", "print", "str", "int", "float", "abs", "min", "max", "range"}
RESERVED = BUILTINS | set(PRIMS) | {"list", "dict", "inout", "own", "math", "None", "True", "False"}
DICT_VIEWS = {"keys": "keys", "values": "vals"}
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
    mutable_loops: set[str] = field(default_factory=set)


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
    swaps: set[ast.Assign]
    substrings: set[ast.Subscript]
    dict_loops: dict[ast.For, str]
    wraps: dict[ast.expr, OptT]
    unwrapped: set[ast.Name]


def exits(body: list[ast.stmt]) -> bool:
    return bool(body) and isinstance(body[-1], ast.Return | ast.Break | ast.Continue)


def assigned_names(body: list[ast.stmt]) -> set[str]:
    names = set()
    for node in (n for s in body for n in ast.walk(s)):
        targets = node.targets if isinstance(node, ast.Assign) else []
        targets += [node.target] if isinstance(node, ast.AnnAssign | ast.For) else []
        names |= {t.id for t in targets if isinstance(t, ast.Name)}
    return names


def root_name(e: ast.expr) -> str:
    while isinstance(e, ast.Attribute | ast.Subscript):
        e = e.value
    assert isinstance(e, ast.Name)
    return e.id


class Checker:
    def __init__(self, module: Module) -> None:
        self.module = module
        self.classes: dict[str, Class] = {}
        self.funcs: dict[str, Func] = {}
        self.types: dict[ast.expr, Type] = {}
        self.uses: dict[ast.expr, Mode] = {}
        self.calls: dict[ast.Call, tuple[str, str]] = {}
        self.range_loops: set[ast.For] = set()
        self.swaps: set[ast.Assign] = set()
        self.substrings: set[ast.Subscript] = set()
        self.dict_loops: dict[ast.For, str] = {}
        self.wraps: dict[ast.expr, OptT] = {}
        self.unwrapped: set[ast.Name] = set()
        self.narrowed: dict[str, Type] = {}
        self.killed: list[set[str]] = []
        self.math = module.math
        self.func: Func | None = None
        self.loops = 0

    def run(self) -> Program:
        class_nodes, func_nodes = self.module.classes, self.module.funcs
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
        return Program(
            self.classes,
            order,
            self.funcs,
            self.types,
            self.uses,
            self.calls,
            self.range_loops,
            self.swaps,
            self.substrings,
            self.dict_loops,
            self.wraps,
            self.unwrapped,
        )

    def check_main(self) -> None:
        main = self.funcs.get("main")
        if main is None:
            raise CompileError("missing `def main() -> None`", 1, 1)
        if main.params or main.ret != NONE:
            raise error_at(main.node, "`main` takes no parameters and returns None")

    def class_fields(self, node: ast.ClassDef) -> None:
        fields = self.classes[node.name].fields
        for item in node.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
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
                inner = t.inner if isinstance(t, OptT) else t
                if isinstance(inner, ClassT):
                    visit(inner.name)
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
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self.resolve_optional(node)
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "list":
            return ListT(self.resolve(node.slice))
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "dict":
            return self.resolve_dict(node)
        raise error_at(node, f"unknown type `{ast.unparse(node)}`")

    def resolve_optional(self, node: ast.BinOp) -> Type:
        if not (isinstance(node.right, ast.Constant) and node.right.value is None):
            raise error_at(node, "the only union type is `T | None`")
        inner = self.resolve(node.left)
        if isinstance(inner, OptT):
            raise error_at(node, "`None` appears twice in this type")
        return OptT(inner)

    def resolve_dict(self, node: ast.Subscript) -> Type:
        if not (isinstance(node.slice, ast.Tuple) and len(node.slice.elts) == 2):
            raise error_at(node, "a dict type needs a key and a value type, like `dict[str, int]`")
        key, value = (self.resolve(e) for e in node.slice.elts)
        if key not in KEYS:
            raise error_at(node, "dict keys must be int, str or bool")
        return DictT(key, value)

    def signature(self, node: ast.FunctionDef) -> None:
        name = node.name
        if name in RESERVED or name in self.classes or name in self.funcs:
            raise error_at(node, f"`{name}` is already a name; choose another function name")
        assert node.returns is not None
        func = Func(name, [], self.resolve(node.returns, allow_none=True), node)
        for arg in node.args.args:
            assert arg.annotation is not None
            mode, ann = Mode.READ, arg.annotation
            if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in ("inout", "own"):
                mode, ann = Mode(ann.value.id), ann.slice
            t = self.resolve(ann)
            self.check_name(arg.arg, arg)
            func.params.append(Param(arg.arg, t, mode))
            func.vars[arg.arg] = Var(MODE_KIND[mode], t)
        self.funcs[name] = func

    def is_place(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Name):
            return True
        if not isinstance(e, ast.Attribute | ast.Subscript) or not self.is_place(e.value):
            return False
        return isinstance(e, ast.Attribute) or self.place_type(e.value) != STR

    def check_name(self, name: str, node: ast.AST) -> None:
        if name in RESERVED or name in self.classes or (name in self.funcs and self.func is not None):
            raise error_at(node, f"`{name}` is already a name; choose another variable name")

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def block(self, body: list[ast.stmt]) -> None:
        saved = dict(self.narrowed)
        self.killed.append(set())
        for s in body:
            self.stmt(s)
            if isinstance(s, ast.If) and not s.orelse and exits(s.body):
                name, present = self.narrowing(s.test)
                if name is not None and not present:
                    self.narrow(name)
        killed = self.killed.pop()
        if self.killed:
            self.killed[-1] |= killed
        self.narrowed = {k: v for k, v in saved.items() if k not in killed}

    def narrowing(self, test: ast.expr) -> tuple[str | None, bool]:
        if not (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Is | ast.IsNot)
            and isinstance(test.left, ast.Name)
            and isinstance(test.comparators[0], ast.Constant)
            and test.comparators[0].value is None
        ):
            return None, False
        var = self.current().vars.get(test.left.id)
        if var is None or not isinstance(var.type, OptT) or test.left.id in self.narrowed:
            return None, False
        return test.left.id, isinstance(test.ops[0], ast.IsNot)

    def narrow(self, name: str) -> None:
        t = self.current().vars[name].type
        assert isinstance(t, OptT)
        self.narrowed[name] = t.inner

    def kill(self, names: set[str]) -> None:
        for name in names:
            self.narrowed.pop(name, None)
        self.killed[-1] |= names

    def narrowed_block(self, body: list[ast.stmt], name: str | None) -> None:
        saved = dict(self.narrowed)
        if name is not None:
            self.narrow(name)
        self.block(body)
        self.narrowed = {k: v for k, v in saved.items() if k in self.narrowed or k == name}

    def stmt(self, s: ast.stmt) -> None:
        handler = getattr(self, f"stmt_{type(s).__name__}", None)
        if handler is None:
            raise error_at(s, f"unsupported statement `{type(s).__name__}`")
        handler(s)

    def stmt_Assign(self, s: ast.Assign) -> None:
        if len(s.targets) != 1:
            raise error_at(s, "chained assignment is not supported")
        if isinstance(s.targets[0], ast.Tuple):
            self.swap(s)
            return
        self.assign(s.targets[0], s.value, None)

    def swap(self, s: ast.Assign) -> None:
        target, value = s.targets[0], s.value
        if not (
            isinstance(target, ast.Tuple)
            and isinstance(value, ast.Tuple)
            and len(target.elts) == len(value.elts) == 2
            and all(self.is_place(e) for e in target.elts)
            and ast.unparse(target.elts[0]) == ast.unparse(value.elts[1])
            and ast.unparse(target.elts[1]) == ast.unparse(value.elts[0])
        ):
            raise error_at(s, "a tuple assignment must swap two places, like `a, b = b, a`")
        if any(isinstance(n, ast.Call) for n in ast.walk(target)):
            raise error_at(s, "the places in a swap cannot contain calls")
        left, right = target.elts
        self.note_change(left)
        self.note_change(right)
        lt, rt = self.place_type(left), self.place_type(right)
        if lt != rt:
            raise error_at(s, f"cannot swap {show(lt)} with {show(rt)}")
        self.swaps.add(s)

    def stmt_AnnAssign(self, s: ast.AnnAssign) -> None:
        if not isinstance(s.target, ast.Name):
            raise error_at(s, "an annotated assignment needs a plain variable")
        if s.value is None:
            raise error_at(s, f"`{s.target.id}` needs a value")
        self.assign(s.target, s.value, self.resolve(s.annotation))

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        self.note_change(s.target)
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
        name, present = self.narrowing(s.test)
        self.narrowed_block(s.body, name if present else None)
        self.narrowed_block(s.orelse, None if present else name)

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

    def stmt_Delete(self, s: ast.Delete) -> None:
        target = s.targets[0]
        if len(s.targets) != 1 or not isinstance(target, ast.Subscript):
            raise error_at(s, "`del` removes one dict key, like `del d[k]`")
        t = self.expr(target.value, None, Mode.INOUT)
        if not isinstance(t, DictT):
            raise error_at(target, f"`del` removes a dict key, got {show(t)}")
        if self.expr(target.slice, t.key, Mode.READ) != t.key:
            raise error_at(target.slice, f"a key of {show(t)} must be {show(t.key)}")
        self.types[target] = t.value

    def loop(self, body: list[ast.stmt]) -> None:
        self.kill(assigned_names(body))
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
        func = self.current()
        kind, elem = self.loop_element(s)
        name = s.target.id
        var = func.vars.get(name)
        if var is None:
            self.check_name(name, s.target)
            func.vars[name] = Var(kind, elem)
        elif var.kind != kind or var.type != elem:
            raise error_at(s.target, f"`{name}` is already a {var.kind.value} of type {show(var.type)}")
        self.types[s.target] = elem
        self.loop(s.body)

    def loop_element(self, s: ast.For) -> tuple[Kind, Type]:
        it = s.iter
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) and it.func.id == "range":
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

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        if isinstance(target, ast.Name):
            self.assign_name(target, value, annot)
            self.kill({target.id})
            return
        self.assign_place(target, value)

    def assign_name(self, target: ast.Name, value: ast.expr, annot: Type | None) -> None:
        func = self.current()
        name = target.id
        var = func.vars.get(name)
        if var is not None and annot is not None and annot != var.type:
            raise error_at(target, f"`{name}` was already declared as {show(var.type)}")
        self.note_change(target)
        if self.borrows(var, value, annot):
            self.borrow(target, value, var)
            return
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

    def assign_place(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Attribute | ast.Subscript):
            self.note_change(target)
            place = self.place_type(target)
            t = self.expr(value, place, Mode.OWN)
            if t != place:
                raise error_at(value, f"cannot assign {show(t)} to a place of type {show(place)}")
        else:
            raise error_at(target, "can only assign to a variable, a field or a list element")

    def borrows(self, var: Var | None, value: ast.expr, annot: Type | None) -> bool:
        if var is not None:
            return var.kind is Kind.BORROW
        if annot is not None or not isinstance(value, ast.Attribute | ast.Subscript) or not self.is_place(value):
            return False
        return not is_copy(self.place_type(value))

    def borrow(self, target: ast.Name, value: ast.expr, var: Var | None) -> None:
        if not (isinstance(value, ast.Attribute | ast.Subscript) and self.is_place(value)):
            raise error_at(target, f"`{target.id}` borrows a field or a list element; give the new value another name")
        t = self.expr(value, var.type if var else None, Mode.READ)
        if var is None:
            self.check_name(target.id, target)
            self.current().vars[target.id] = Var(Kind.BORROW, t)
        elif t != var.type:
            raise error_at(value, f"cannot assign {show(t)} to `{target.id}` of type {show(var.type)}")
        self.types[target] = t

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and self.is_place(e.value):
            t = self.member_type(e, self.place_type(e.value))
        else:
            raise error_at(e, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        var = self.current().vars.get(e.id)
        if var is not None and e.id in self.narrowed:
            self.unwrapped.add(e)
            return self.narrowed[e.id]
        if var is not None:
            return var.type
        if e.id in self.funcs or e.id in self.classes:
            raise error_at(e, f"`{e.id}` must be called")
        raise error_at(e, f"`{e.id}` is not defined")

    def field_type(self, e: ast.Attribute, base: Type) -> Type:
        if not isinstance(base, ClassT):
            raise error_at(e, f"{show(base)} has no fields")
        fields = self.classes[base.name].fields
        if e.attr not in fields:
            raise error_at(e, f"`{base.name}` has no field `{e.attr}`")
        return fields[e.attr]

    def member_type(self, e: ast.Attribute | ast.Subscript, base: Type) -> Type:
        if isinstance(base, OptT):
            raise error_at(e, f"this value is {show(base)}; check `is not None` first")
        if isinstance(e, ast.Attribute):
            return self.field_type(e, base)
        if base == STR:
            raise error_at(e, "a string cannot be changed in place; build a new string")
        if isinstance(base, DictT):
            if self.expr(e.slice, base.key, Mode.READ) != base.key:
                raise error_at(e.slice, f"a key of {show(base)} must be {show(base.key)}")
            return base.value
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
        if isinstance(expected, OptT) and t == expected.inner and use is not Mode.INOUT:
            if use is Mode.READ and not is_copy(t):
                raise error_at(e, f"a read parameter of type {show(expected)} needs its own value; pass a copy")
            self.wraps[e] = expected
            return expected
        if use is Mode.INOUT and not self.is_place(e):
            raise error_at(e, "an inout argument must be a variable, a field or a list element")
        if use is Mode.INOUT:
            self.note_change(e)
        return t

    def note_change(self, e: ast.expr) -> None:
        if not self.is_place(e):
            return
        root = root_name(e)
        var = self.current().vars.get(root)
        if var is None or var.kind is not Kind.LOOP:
            return
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT:
            raise error_at(e, f"cannot change loop variable `{root}`; it borrows a list element")
        inner = var.type.inner if isinstance(var.type, OptT) else var.type
        if isinstance(inner, ClassT | ListT | DictT):
            self.current().mutable_loops.add(root)

    def infer(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        handler = getattr(self, f"infer_{type(e).__name__}", None)
        if handler is None:
            raise error_at(e, f"unsupported expression `{ast.unparse(e)}`")
        return handler(e, expected, use)

    def infer_Constant(self, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
        if e.value is None and isinstance(expected, OptT):
            return expected
        return self.constant(e)

    def infer_Name(self, e: ast.Name, expected: Type | None, use: Mode) -> Type:
        return self.name_type(e)

    def infer_Attribute(self, e: ast.Attribute | ast.Subscript, expected: Type | None, use: Mode) -> Type:
        base = self.place_type(e.value) if self.is_place(e.value) else self.expr(e.value, None, Mode.READ)
        if base == STR and isinstance(e, ast.Subscript):
            return self.substring(e)
        return self.member_type(e, base)

    infer_Subscript = infer_Attribute

    def substring(self, e: ast.Subscript) -> Type:
        part = e.slice
        bounds = [part]
        if isinstance(part, ast.Slice):
            if part.step is not None:
                raise error_at(e, "string slices take no step")
            bounds = [b for b in (part.lower, part.upper) if b is not None]
        for b in bounds:
            if self.expr(b, INT, Mode.READ) != INT:
                raise error_at(b, "a string index must be int")
        self.substrings.add(e)
        return STR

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
        expected = expected or self.optional_branches(e, use)
        body = self.expr(e.body, expected, use)
        orelse = self.expr(e.orelse, expected or body, use)
        if body != orelse:
            raise error_at(e, f"both branches must have one type, got {show(body)} and {show(orelse)}")
        return body

    def optional_branches(self, e: ast.IfExp, use: Mode) -> Type | None:
        nones = [b for b in (e.body, e.orelse) if isinstance(b, ast.Constant) and b.value is None]
        if len(nones) != 1:
            return None
        other = e.orelse if nones[0] is e.body else e.body
        t = self.expr(other, None, use)
        return t if isinstance(t, OptT) else OptT(t)

    def infer_List(self, e: ast.List, expected: Type | None, use: Mode) -> Type:
        return self.list_literal(e, expected)

    def infer_Dict(self, e: ast.Dict, expected: Type | None, use: Mode) -> Type:
        if not e.keys:
            if not isinstance(expected, DictT):
                raise error_at(e, "cannot infer the type of `{}`; annotate it like `d: dict[str, int] = {}`")
            return expected
        key_t = expected.key if isinstance(expected, DictT) else None
        value_t = expected.value if isinstance(expected, DictT) else None
        for k, v in zip(e.keys, e.values, strict=True):
            if k is None:
                raise error_at(e, "`**` in a dict literal is not supported")
            key_t = self.literal_part(k, key_t, "keys")
            value_t = self.literal_part(v, value_t, "values")
        assert key_t is not None and value_t is not None
        if key_t not in KEYS:
            raise error_at(e, "dict keys must be int, str or bool")
        return DictT(key_t, value_t)

    def literal_part(self, e: ast.expr, expected: Type | None, what: str) -> Type:
        t = self.expr(e, expected, Mode.OWN)
        if expected is not None and t != expected:
            raise error_at(e, f"dict {what} must share one type, got {show(expected)} and {show(t)}")
        return t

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
            raise error_at(e, "`None` needs a `T | None` type here")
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
        if isinstance(op, ast.Is | ast.IsNot):
            return self.none_test(e)
        left = self.expr(e.left, None, Mode.READ)
        right = self.expr(e.comparators[0], None, Mode.READ)
        if isinstance(op, ast.In | ast.NotIn):
            if not isinstance(right, DictT) or right.key != left:
                raise error_at(e, f"`in` looks up a key in a dict, got {show(left)} in {show(right)}")
            return BOOL
        if left != right:
            raise error_at(e, f"cannot compare {show(left)} with {show(right)}")
        if isinstance(op, ast.Eq | ast.NotEq) and left in (INT, FLOAT, BOOL, STR):
            return BOOL
        if isinstance(op, ast.Lt | ast.LtE | ast.Gt | ast.GtE) and left in (INT, FLOAT, STR):
            return BOOL
        raise error_at(e, f"unsupported comparison for {show(left)}")

    def none_test(self, e: ast.Compare) -> Type:
        right = e.comparators[0]
        if not (isinstance(right, ast.Constant) and right.value is None):
            raise error_at(e, "`is` only compares with None, like `x is None`")
        t = self.expr(e.left, None, Mode.READ)
        if not isinstance(t, OptT):
            raise error_at(e, f"this value is {show(t)} and never None")
        return BOOL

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
        if name == "len" and (t == STR or isinstance(t, ListT | DictT)):
            return INT
        if (name, t) in UNARY_BUILTINS:
            return UNARY_BUILTINS[(name, t)]
        if name == "str" and t == STR:
            raise error_at(e, "use `.copy()` to copy a string")
        raise error_at(e, f"`{name}` does not take {show(t)}")

    def method(self, e: ast.Call, f: ast.Attribute) -> Type:
        name = f.attr
        if name in DICT_VIEWS:
            raise error_at(f, "`keys()` and `values()` can only be looped over")
        if name in ("get", "pop") and isinstance(self.receiver_type(f), DictT):
            return self.dict_method(e, f, name)
        if name in ("append", "pop", "insert"):
            return self.list_method(e, f, name)
        if name in STR_METHODS or name == "join":
            return self.str_method(e, f, name)
        if name == "copy":
            recv = self.expr(f.value, None, Mode.READ)
            if is_copy(recv):
                raise error_at(f, f"{show(recv)} values are copied automatically")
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
        if e.args:
            self.args(e, [(INT, Mode.READ)], "`pop`")
            self.calls[e] = ("method", "pop_at")
        else:
            self.args(e, [], "`pop`")
        return recv.elem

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
        if e.args:
            self.args(e, [(STR, Mode.READ)], f"`{name}`")
            self.calls[e] = ("method", STR_METHODS[name])
        return ListT(STR) if name == "split" else STR


def check_types(tree: ast.Module) -> Program:
    return Checker(validate(tree)).run()

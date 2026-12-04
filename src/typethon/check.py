import ast

from typethon.callee import DICT_VIEWS, Callee
from typethon.collect import RESERVED, Collector, dict_type
from typethon.errors import CompileError, error_at
from typethon.format_spec import parse
from typethon.operators import Operators, copied_items, require_value
from typethon.program import Class, Collect, Func, Program, Var
from typethon.resolve import inline_constants, rename_targets, resolve_constants, split_loop_variables
from typethon.syntax import Module, call_args, calls_builtin, compares_identity, is_constant, is_none, validate
from typethon.types import (
    BOOL,
    FLOAT,
    INT,
    NONE,
    STR,
    ClassT,
    DictT,
    Kind,
    ListT,
    Mode,
    OptT,
    TupleT,
    Type,
    copy_call,
    is_copy,
    show,
    sized,
)

COLLECTED: dict[str, Type] = {"any": BOOL, "all": BOOL, "join": STR}


def mismatch(node: ast.AST, got: Type, name: str, declared: Type) -> CompileError:
    return error_at(node, f"cannot assign {show(got)} to `{name}` of type {show(declared)}")


def field_kind(t: Type, converted: bool) -> str:
    if converted or t == STR:
        return "str"
    return "float" if t == FLOAT else "int"


def comprehension_loop(e: ast.ListComp | ast.GeneratorExp, name: str, mode: str) -> ast.For:
    inner: ast.stmt = Collect(name, e.elt, mode, e.elt)
    for g in reversed(e.generators):
        for c in reversed(g.ifs):
            inner = ast.copy_location(ast.If(test=c, body=[inner], orelse=[]), c)
        inner = ast.copy_location(ast.For(target=g.target, iter=g.iter, body=[inner], orelse=[]), e)
    assert isinstance(inner, ast.For)
    return inner


def condition_error(test: ast.expr, t: Type) -> str:
    text = ast.unparse(test)
    if isinstance(t, OptT):
        return f"a condition must be bool; write `{text} is not None` to test for None"
    if t in (INT, FLOAT):
        return f"a condition must be bool, got {show(t)}; compare it, like `{text} != 0`"
    return f"a condition must be bool, got {show(t)}"


def partial_hint(target: ast.Name, literal: ast.expr, first: bool) -> str:
    is_list = isinstance(literal, ast.List)
    how = ("append to it" if is_list else "set a key") + (" first" if first else "")
    example = "list[int] = []" if is_list else "dict[str, int] = {}"
    return f"{how} or annotate it like `{target.id}: {example}`"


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


class Checker(Collector, Callee, Operators):
    def __init__(self, module: Module) -> None:
        self.module = module
        self.classes: dict[str, Class] = {}
        self.funcs: dict[str, Func] = {}
        self.types: dict[ast.expr, Type] = {}
        self.uses: dict[ast.expr, Mode] = {}
        self.calls: dict[ast.Call, tuple[str, str]] = {}
        self.range_loops: set[ast.For] = set()
        self.swaps: set[ast.Assign] = set()
        self.fresh_subscripts: set[ast.Subscript] = set()
        self.dict_loops: dict[ast.For, str] = {}
        self.wraps: dict[ast.expr, OptT] = {}
        self.unwrapped: set[ast.Name] = set()
        self.unpacks: set[ast.Assign] = set()
        self.tuple_loops: dict[ast.For, str] = {}
        self.reversed_loops: set[ast.For] = set()
        self.truthy: set[ast.expr] = set()
        self.tests: set[ast.BoolOp] = set()
        self.comprehensions: dict[ast.expr, tuple[str, ast.For, str]] = {}
        self.collected: dict[str, Type | None] = {}
        self.generators: dict[ast.GeneratorExp, str] = {}
        self.hidden = 0
        self.formats: dict[ast.FormattedValue, str] = {}
        self.partial: dict[str, tuple[ast.Name, ast.expr]] = {}
        self.aliases: list[tuple[str, str]] = []
        self.narrowed: dict[str, Type] = {}
        self.killed: list[set[str]] = []
        self.math = module.math
        self.copy_module = module.copy
        self.func: Func | None = None
        self.self_type: ClassT | None = None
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
        self.constants(func_nodes, class_nodes)
        for node in func_nodes:
            self.signature(node)
        for node in class_nodes:
            self.method_signatures(node)
        self.check_main()
        for func in self.funcs.values():
            self.func = func
            self.self_type = ClassT(func.owner) if func.owner else None
            self.loops = 0
            self.partial = {}
            self.aliases = []
            split_loop_variables(func.node, self.fresh)
            self.block(func.node.body)
            self.unfilled()
            self.share_mutability(func)
        return Program(
            classes=self.classes,
            class_order=order,
            funcs=self.funcs,
            types=self.types,
            uses=self.uses,
            calls=self.calls,
            range_loops=self.range_loops,
            swaps=self.swaps,
            fresh_subscripts=self.fresh_subscripts,
            dict_loops=self.dict_loops,
            wraps=self.wraps,
            unwrapped=self.unwrapped,
            unpacks=self.unpacks,
            tuple_loops=self.tuple_loops,
            reversed_loops=self.reversed_loops,
            truthy=self.truthy,
            comprehensions=self.comprehensions,
            formats=self.formats,
        )

    def constants(self, func_nodes: list[ast.FunctionDef], class_nodes: list[ast.ClassDef]) -> None:
        declared = self.module.constants
        values = resolve_constants({name: c.value for name, c in declared.items()})
        for name, value in values.items():
            if name in RESERVED or name in self.classes or name in [f.name for f in func_nodes]:
                raise error_at(declared[name].value, f"`{name}` is already a name; choose another constant name")
            annotation = declared[name].annotation
            expected = None if annotation is None else self.resolve(annotation)
            t = self.expr(value, expected, Mode.READ)
            if expected is not None and t != expected:
                raise mismatch(declared[name].value, t, name, expected)
        methods = [m for c in class_nodes for m in c.body if isinstance(m, ast.FunctionDef)]
        for func in [*func_nodes, *methods]:
            inline_constants(func, values)

    def is_variable_place(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Name):
            return True
        if not isinstance(e, ast.Attribute | ast.Subscript) or not self.is_variable_place(e.value):
            return False
        return isinstance(e, ast.Attribute) or (self.place_type(e.value) != STR and not isinstance(e.slice, ast.Slice))

    def check_name(self, name: str, node: ast.AST) -> None:
        if name in RESERVED or name in self.classes or (name in self.funcs and self.func is not None):
            raise error_at(node, f"`{name}` is already a name; choose another variable name")

    def fresh(self) -> str:
        self.hidden += 1
        return f"${self.hidden}"

    def current(self) -> Func:
        assert self.func is not None
        return self.func

    def block(self, body: list[ast.stmt]) -> None:
        saved = dict(self.narrowed)
        self.killed.append(set())
        for s in body:
            self.stmt(s)
            if isinstance(s, ast.If) and not s.orelse and exits(s.body):
                self.narrow(self.narrowing(s.test)[1])
            elif isinstance(s, ast.Assert):
                self.narrow(self.narrowing(s.test)[0])
        killed = self.killed.pop()
        if self.killed:
            self.killed[-1] |= killed
        self.narrowed = {k: v for k, v in saved.items() if k not in killed}

    def narrowing(self, test: ast.expr) -> tuple[set[str], set[str]]:
        if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            when_true, when_false = self.narrowing(test.operand)
            return when_false, when_true
        if isinstance(test, ast.BoolOp):
            parts = [self.narrowing(v) for v in test.values]
            trues = [p[0] for p in parts]
            falses = [p[1] for p in parts]
            if isinstance(test.op, ast.And):
                return set().union(*trues), set.intersection(*falses)
            return set.intersection(*trues), set().union(*falses)
        name, present = self.none_name(test)
        if name is None:
            return set(), set()
        return ({name}, set()) if present else (set(), {name})

    def none_name(self, test: ast.expr) -> tuple[str | None, bool]:
        if not (
            isinstance(test, ast.Compare)
            and len(test.ops) == 1
            and compares_identity(test)
            and isinstance(test.left, ast.Name)
            and is_none(test.comparators[0])
        ):
            return None, False
        var = self.current().vars.get(test.left.id)
        if var is None or not isinstance(var.type, OptT) or test.left.id in self.narrowed:
            return None, False
        return test.left.id, isinstance(test.ops[0], ast.IsNot)

    def narrow(self, names: set[str]) -> None:
        for name in names:
            t = self.current().vars[name].type
            assert isinstance(t, OptT)
            self.narrowed[name] = t.inner

    def kill(self, names: set[str]) -> None:
        for name in names:
            self.narrowed.pop(name, None)
        self.killed[-1] |= names

    def narrowed_block(self, body: list[ast.stmt], names: set[str]) -> None:
        saved = dict(self.narrowed)
        self.narrow(names)
        self.block(body)
        self.narrowed = {k: v for k, v in saved.items() if k in self.narrowed or k in names}

    def stmt(self, s: ast.stmt) -> None:
        handler = getattr(self, f"stmt_{type(s).__name__}", None)
        if handler is None:
            raise error_at(s, f"unsupported statement `{type(s).__name__}`")
        handler(s)

    def stmt_Assign(self, s: ast.Assign) -> None:
        if len(s.targets) != 1:
            raise error_at(s, "chained assignment is not supported")
        if isinstance(s.targets[0], ast.Tuple) and self.is_swap(s):
            self.swap(s)
            return
        if isinstance(s.targets[0], ast.Tuple):
            self.unpack(s, s.targets[0])
            return
        self.assign(s.targets[0], s.value, None)

    def is_swap(self, s: ast.Assign) -> bool:
        target, value = s.targets[0], s.value
        return (
            isinstance(target, ast.Tuple)
            and isinstance(value, ast.Tuple)
            and len(target.elts) == len(value.elts) == 2
            and all(self.is_variable_place(e) for e in target.elts)
            and ast.unparse(target.elts[0]) == ast.unparse(value.elts[1])
            and ast.unparse(target.elts[1]) == ast.unparse(value.elts[0])
        )

    def unpack(self, s: ast.Assign, target: ast.Tuple) -> None:
        names = [e for e in target.elts if isinstance(e, ast.Name)]
        if len(names) != len(target.elts):
            raise error_at(s, "unpacking assigns plain variables, like `a, b = f()`")
        func = self.current()
        known = [func.vars[n.id].type for n in names if n.id in func.vars]
        expected = TupleT(tuple(known)) if len(known) == len(names) else None
        t = self.expr(s.value, expected, Mode.OWN)
        if not isinstance(t, TupleT) or len(t.elems) != len(names):
            raise error_at(s, f"cannot unpack {show(t)} into {len(names)} names")
        for name, elem in zip(names, t.elems, strict=True):
            var = func.vars.get(name.id)
            self.note_change(name)
            if var is not None and (var.kind is not Kind.LOCAL or var.type != elem):
                raise mismatch(name, elem, name.id, var.type)
            self.bind_local(func, name, var, elem)
        self.kill({n.id for n in names})
        self.unpacks.add(s)

    def swap(self, s: ast.Assign) -> None:
        target = s.targets[0]
        assert isinstance(target, ast.Tuple)
        if any(isinstance(n, ast.Call) for n in ast.walk(target)):
            raise error_at(s, "the places in a swap cannot contain calls")
        left, right = target.elts
        self.note_change(left)
        self.note_change(right)
        lt, rt = self.place_type(left), self.place_type(right)
        self.check_writable(left)
        self.check_writable(right)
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
        self.check_writable(s.target)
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
        when_true, when_false = self.narrowing(s.test)
        self.narrowed_block(s.body, when_true)
        self.narrowed_block(s.orelse, when_false)

    def stmt_Assert(self, s: ast.Assert) -> None:
        self.condition(s.test)
        if s.msg is not None and self.expr(s.msg, STR, Mode.READ) != STR:
            raise error_at(s.msg, "an assert message must be a str")

    def stmt_While(self, s: ast.While) -> None:
        self.condition(s.test)
        self.loop(s.body)
        self.block(s.orelse)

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
        if isinstance(t, ListT):
            self.types[target] = self.list_item(t, target.slice)
            return
        if not isinstance(t, DictT):
            raise error_at(target, f"`del` removes a dict key or a list item, got {show(t)}")
        self.key_of(t, target.slice)
        self.types[target] = t.value

    def key_of(self, t: DictT, key: ast.expr) -> None:
        if self.expr(key, t.key, Mode.READ) != t.key:
            raise error_at(key, f"a key of {show(t)} must be {show(t.key)}")

    def loop(self, body: list[ast.stmt]) -> None:
        self.kill(assigned_names(body))
        self.loops += 1
        self.block(body)
        self.loops -= 1

    def condition(self, test: ast.expr) -> None:
        if isinstance(test, ast.BoolOp):
            self.tests.add(test)
        t = self.expr(test, BOOL, Mode.READ)
        if sized(t):
            self.truthy.add(test)
        elif t != BOOL:
            raise error_at(test, condition_error(test, t))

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

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        if isinstance(target, ast.Name):
            self.assign_name(target, value, annot)
            self.kill({target.id})
            return
        self.assign_place(target, value)

    def variable(self, target: ast.Name) -> tuple[Func, Var | None]:
        func = self.current()
        return func, func.vars.get(target.id)

    def assign_name(self, target: ast.Name, value: ast.expr, annot: Type | None) -> None:
        func, var = self.variable(target)
        if self.starts_partial(target, value, var, annot):
            return
        if var is not None and annot is not None and annot != var.type:
            raise error_at(target, f"`{target.id}` was already declared as {show(var.type)}")
        if self.borrows(var, value, annot):
            self.borrow(target, value, var)
            return
        self.note_change(target)
        expected = annot or (var.type if var else None)
        t = self.expr(value, expected, Mode.OWN)
        if t == NONE:
            raise error_at(value, "this call returns None and has no value to assign")
        if expected is not None and t != expected:
            raise mismatch(value, t, target.id, expected)
        self.bind_local(func, target, var, t)

    def bind_local(self, func: Func, target: ast.Name, var: Var | None, t: Type) -> None:
        if var is None:
            self.declare(func, target, target.id, Var(Kind.LOCAL, t))
        self.types[target] = t

    def starts_partial(self, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
        empty = (isinstance(value, ast.List) and not value.elts) or (isinstance(value, ast.Dict) and not value.keys)
        if var is not None or annot is not None or not empty or target.id in self.partial:
            return False
        self.check_name(target.id, target)
        self.partial[target.id] = (target, value)
        return True

    def unfilled(self) -> None:
        for name, (target, literal) in self.partial.items():
            raise error_at(target, f"cannot infer the type of `{name}`; {partial_hint(target, literal, False)}")

    def assign_place(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and (name := self.partial_kind(target.value, ast.Dict)) is not None:
            self.fill_dict(target, name, value)
            return
        if isinstance(target, ast.Attribute | ast.Subscript):
            self.note_change(target)
            place = self.place_type(target)
            self.check_writable(target)
            t = self.expr(value, place, Mode.OWN)
            if t != place:
                raise error_at(value, f"cannot assign {show(t)} to a place of type {show(place)}")
        else:
            raise error_at(target, "can only assign to a variable, a field or a list element")

    def check_writable(self, target: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and isinstance(self.types.get(target.value), TupleT):
            raise error_at(target, "a tuple cannot be changed in place; build a new tuple")

    def share_mutability(self, func: Func) -> None:
        changed = True
        while changed:
            grown = {source for target, source in self.aliases if target in func.mutable_borrows}
            changed = not grown <= func.mutable_borrows
            func.mutable_borrows |= grown

    def is_reference(self, value: ast.expr) -> bool:
        var = self.current().vars.get(value.id) if isinstance(value, ast.Name) else None
        if var is None or is_copy(var.type):
            return False
        return var.kind in (Kind.LOOP, Kind.BORROW, Kind.INOUT, Kind.READ)

    def borrows(self, var: Var | None, value: ast.expr, annot: Type | None) -> bool:
        if var is not None:
            return var.kind is Kind.BORROW
        if annot is None and self.is_reference(value):
            return True
        if (
            annot is not None
            or not isinstance(value, ast.Attribute | ast.Subscript)
            or not self.is_variable_place(value)
        ):
            return False
        return not is_copy(self.place_type(value))

    def borrow(self, target: ast.Name, value: ast.expr, var: Var | None) -> None:
        if isinstance(value, ast.Name) and self.is_reference(value):
            self.aliases.append((target.id, value.id))
        elif not (isinstance(value, ast.Attribute | ast.Subscript) and self.is_variable_place(value)):
            raise error_at(target, f"`{target.id}` borrows a field or a list element; give the new value another name")
        t = self.expr(value, var.type if var else None, Mode.READ)
        if var is None:
            self.declare(self.current(), target, target.id, Var(Kind.BORROW, t))
        elif t != var.type:
            raise mismatch(value, t, target.id, var.type)
        self.types[target] = t

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and self.is_variable_place(e.value):
            t = self.member_type(e, self.place_type(e.value))
        else:
            raise error_at(e, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        if e.id in self.partial:
            raise error_at(
                e, f"`{e.id}` is used before its item type is known; {partial_hint(*self.partial[e.id], True)}"
            )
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
        require_value(base, e)
        if isinstance(e, ast.Attribute):
            return self.field_type(e, base)
        if base == STR:
            raise error_at(e, "a string cannot be changed in place; build a new string")
        if isinstance(base, TupleT):
            return base.elems[self.tuple_index(e, base)]
        if isinstance(base, DictT):
            self.key_of(base, e.slice)
            return base.value
        if not isinstance(base, ListT):
            raise error_at(e, f"only lists can be indexed, got {show(base)}")
        if isinstance(e.slice, ast.Slice):
            raise error_at(e, "slices are not supported as assignment targets; build a new list")
        return self.list_item(base, e.slice)

    def list_item(self, t: ListT, index: ast.expr) -> Type:
        if self.expr(index, INT, Mode.READ) != INT:
            raise error_at(index, "a list index must be int")
        return t.elem

    def tuple_index(self, e: ast.Subscript, base: TupleT) -> int:
        part = e.slice
        negative = isinstance(part, ast.UnaryOp) and isinstance(part.op, ast.USub)
        literal = part.operand if isinstance(part, ast.UnaryOp) and negative else part
        if not (isinstance(literal, ast.Constant) and type(literal.value) is int):
            raise error_at(e, "a tuple index must be an int literal")
        i = -literal.value if negative else literal.value
        if not -len(base.elems) <= i < len(base.elems):
            raise error_at(e, f"tuple index {i} is out of range for {show(base)}")
        return i % len(base.elems)

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        t = self.infer(e, expected, use)
        self.types[e] = t
        self.uses[e] = use
        if isinstance(expected, OptT) and t == expected.inner and use is not Mode.INOUT:
            if use is Mode.READ and not is_copy(t) and self.is_variable_place(e):
                hint = f"pass `{copy_call(t, ast.unparse(e))}` or declare the parameter `own[{show(expected)}]`"
                raise error_at(e, f"a read parameter of type {show(expected)} needs its own value; {hint}")
            self.wraps[e] = expected
            return expected
        if use is Mode.INOUT and not self.is_variable_place(e):
            raise error_at(e, "an inout argument must be a variable, a field or a list element")
        if use is Mode.INOUT:
            self.note_change(e)
        return t

    def note_change(self, e: ast.expr) -> None:
        if not self.is_variable_place(e):
            return
        root = root_name(e)
        var = self.current().vars.get(root)
        if var is None or var.kind not in (Kind.LOOP, Kind.BORROW):
            return
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT and var.kind is Kind.LOOP:
            raise error_at(e, f"cannot change loop variable `{root}`; it borrows a list element")
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT:
            raise error_at(e, f"cannot change `{root}`; it borrows a field or a list element")
        inner = var.type.inner if isinstance(var.type, OptT) else var.type
        if isinstance(inner, ClassT | ListT | DictT):
            self.current().mutable_borrows.add(root)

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
        base = self.base_type(e.value)
        if isinstance(e, ast.Subscript) and base == STR:
            self.index_bounds(e, "string")
            return STR
        if isinstance(e, ast.Subscript) and isinstance(base, ListT) and isinstance(e.slice, ast.Slice):
            self.index_bounds(e, "list")
            return copied_items(base, e, "`xs[a:b]`")
        return self.member_type(e, base)

    infer_Subscript = infer_Attribute

    def index_bounds(self, e: ast.Subscript, kind: str) -> None:
        part = e.slice
        bounds = [part]
        if isinstance(part, ast.Slice):
            if part.step is not None:
                raise error_at(e, f"{kind} slices take no step")
            bounds = [b for b in (part.lower, part.upper) if b is not None]
        for b in bounds:
            if self.expr(b, INT, Mode.READ) != INT:
                raise error_at(b, f"a {kind} index must be int")
        self.fresh_subscripts.add(e)

    def infer_BoolOp(self, e: ast.BoolOp, expected: Type | None, use: Mode) -> Type:
        saved = dict(self.narrowed)
        for v in e.values:
            self.bool_operand(e, v)
            when_true, when_false = self.narrowing(v)
            self.narrow(when_true if isinstance(e.op, ast.And) else when_false)
        self.narrowed = saved
        return BOOL

    def bool_operand(self, e: ast.BoolOp, v: ast.expr) -> None:
        if e in self.tests:
            self.condition(v)
            return
        if self.expr(v, BOOL, Mode.READ) == BOOL:
            return
        first = ast.unparse(e.values[0])
        if isinstance(e.op, ast.Or):
            raise error_at(v, f"`or` gives back one of its operands in CPython; write `{first} if {first} else ...`")
        raise error_at(v, f"`and` gives back one of its operands in CPython; write `... if {first} else {first}`")

    def infer_JoinedStr(self, e: ast.JoinedStr, expected: Type | None, use: Mode) -> Type:
        for v in e.values:
            if isinstance(v, ast.FormattedValue):
                self.formatted(v)
        return STR

    def formatted(self, v: ast.FormattedValue) -> None:
        if v.conversion not in (-1, ord("s")):
            raise error_at(v, "an f-string field takes only the `!s` conversion")
        t = self.expr(v.value, None, Mode.READ)
        if t not in (INT, FLOAT, BOOL, STR):
            raise error_at(v.value, f"an f-string field takes int, float, bool or str; got {show(t)}")
        spec = v.format_spec
        assert spec is None or isinstance(spec, ast.JoinedStr)
        if spec is not None and not all(isinstance(p, ast.Constant) for p in spec.values):
            raise error_at(spec, "a format spec cannot contain `{...}`")
        text = "".join(str(p.value) for p in spec.values if isinstance(p, ast.Constant)) if spec else ""
        converted = v.conversion == ord("s")
        if text:
            try:
                parse(text, field_kind(t, converted))
            except ValueError as err:
                raise error_at(v, str(err)) from None
        self.formats[v] = ("s" if converted else "") + "|" + text

    def infer_ListComp(self, e: ast.ListComp, expected: Type | None, use: Mode) -> Type:
        return self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, "list")

    def infer_GeneratorExp(self, e: ast.GeneratorExp, expected: Type | None, use: Mode) -> Type:
        mode = self.generators.get(e)
        if mode is None:
            raise error_at(e, "a generator expression can only be passed to sum, min, max, any, all, sorted or join")
        return self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, mode)

    def comprehension(self, e: ast.ListComp | ast.GeneratorExp, elem: Type | None, mode: str) -> Type:
        if any(g.is_async for g in e.generators):
            raise error_at(e, "async comprehensions are not supported")
        if mode in ("any", "all") and len(e.generators) != 1:
            raise error_at(e, f"`{mode}` takes a generator with one `for`")
        self.hidden += 1
        name = f"$c{self.hidden}"
        rename_targets(e, f"${self.hidden}")
        loop = comprehension_loop(e, name, mode)
        self.collected[name] = COLLECTED.get(mode, elem)
        self.stmt(loop)
        t = self.collected.pop(name)
        assert t is not None
        result = ListT(t) if mode == "list" else t
        self.define_local(name, result)
        self.comprehensions[e] = (name, loop, mode)
        return result

    def stmt_Collect(self, s: Collect) -> None:
        if s.mode == "join":
            t = self.expr(s.value, STR, Mode.READ)
            if t != STR:
                raise error_at(s.value, f"`join` takes str items, got {show(t)}")
            return
        if s.mode != "list":
            self.condition(s.value)
            return
        prior = self.collected[s.target]
        t = self.expr(s.value, prior, Mode.OWN)
        if prior is not None and t != prior:
            raise error_at(s.value, f"items must share one type, got {show(prior)} and {show(t)}")
        self.collected[s.target] = t

    def infer_IfExp(self, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
        self.condition(e.test)
        narrowed = self.narrowing(e.test)
        expected = expected or self.optional_branches(e, use, narrowed)
        body = self.branch(e.body, expected, use, narrowed[0])
        orelse = self.branch(e.orelse, expected or body, use, narrowed[1])
        if body != orelse:
            raise error_at(e, f"both branches must have one type, got {show(body)} and {show(orelse)}")
        return body

    def optional_branches(self, e: ast.IfExp, use: Mode, narrowed: tuple[set[str], set[str]]) -> Type | None:
        nones = [b for b in (e.body, e.orelse) if is_none(b)]
        if len(nones) != 1:
            return None
        other = e.orelse if nones[0] is e.body else e.body
        t = self.branch(other, None, use, narrowed[0] if other is e.body else narrowed[1])
        return t if isinstance(t, OptT) else OptT(t)

    def branch(self, e: ast.expr, expected: Type | None, use: Mode, names: set[str]) -> Type:
        saved = dict(self.narrowed)
        self.narrow(names)
        t = self.expr(e, expected, use)
        self.narrowed = saved
        return t

    def infer_Tuple(self, e: ast.Tuple, expected: Type | None, use: Mode) -> Type:
        if not e.elts:
            raise error_at(e, "the empty tuple is not supported")
        known = expected.elems if isinstance(expected, TupleT) and len(expected.elems) == len(e.elts) else None
        hints = known or [None] * len(e.elts)
        return TupleT(tuple(self.expr(el, hint, Mode.OWN) for el, hint in zip(e.elts, hints, strict=True)))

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
        return dict_type(key_t, value_t, e)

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

    def list_literal(self, e: ast.List | ast.Tuple, expected: Type | None) -> Type:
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


def check_types(tree: ast.Module) -> Program:
    return Checker(validate(tree)).run()

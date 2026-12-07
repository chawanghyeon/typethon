import ast

from typethon.callee import BUILTINS, Callee
from typethon.collect import RESERVED, mismatch
from typethon.errors import error_at
from typethon.format_spec import FormatField, field
from typethon.loops import Loops
from typethon.operators import Operators, require_value
from typethon.program import GATHERED, CallTarget, Class, Collect, DictView, Func, Gather, Program, TupleLoop, Var
from typethon.resolve import (
    Bindings,
    defined_before,
    inline_class_body,
    inline_constants,
    inline_defaults,
    resolve_constants,
    resolve_scopes,
)
from typethon.syntax import (
    Comprehension,
    Module,
    access_path,
    caught,
    compares_identity,
    empty_set,
    frozen_displays,
    index_names,
    is_none,
    is_store,
    same_expression,
    stored_roots,
    validate,
)
from typethon.types import (
    BOOL,
    EXCEPTION,
    FLOAT,
    INT,
    NONE,
    NUMBERS,
    SCALARS,
    STR,
    ClassT,
    DictT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    copied_items,
    copy_call,
    dict_type,
    is_copy,
    leaves_64_bits,
    set_type,
    show,
    sized,
    stored,
)

COLLECTED: dict[Gather, Type] = {Gather.ANY: BOOL, Gather.ALL: BOOL, Gather.JOIN: STR}


def comprehension_loop(e: Comprehension, name: str, mode: Gather) -> ast.For:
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
    if t in NUMBERS:
        return f"a condition must be bool, got {show(t)}; compare it, like `{text} != 0`"
    return f"a condition must be bool, got {show(t)}"


PARTIALS: dict[type[ast.expr], tuple[type, str, str]] = {
    ast.List: (ListT, "append to it", "list[int] = []"),
    ast.Dict: (DictT, "set a key", "dict[str, int] = {}"),
    ast.Call: (SetT, "add to it", "set[int] = set()"),
}


def partial_hint(target: ast.Name, literal: ast.expr, first: bool) -> str:
    _, how, example = PARTIALS[type(literal)]
    return f"{how}{' first' if first else ''} or annotate it like `{target.id}: {example}`"


def exits(body: list[ast.stmt]) -> bool:
    return bool(body) and isinstance(body[-1], ast.Return | ast.Break | ast.Continue | ast.Raise)


def assigned_names(body: list[ast.stmt], bindings: Bindings) -> set[str]:
    nodes = [n for s in body for n in ast.walk(s)]
    updated = {n.target for n in nodes if isinstance(n, ast.AugAssign)}
    stored = [n for n in nodes if is_store(n) and n not in updated]
    return {bindings.key(n) for n in stored}


def require_assignable(node: ast.AST, t: Type, place: Type) -> None:
    if t != place:
        raise error_at(node, f"cannot assign {show(t)} to a place of type {show(place)}")


class Checker(Loops, Callee, Operators):
    def __init__(self, module: Module) -> None:
        self.module = module
        self.exceptions = module.bases()
        self.classes: dict[str, Class] = {}
        self.funcs: dict[str, Func] = {}
        self.types: dict[ast.expr, Type] = {}
        self.uses: dict[ast.expr, Mode] = {}
        self.calls: dict[ast.Call, CallTarget] = {}
        self.arguments: dict[ast.Call, list[ast.expr]] = {}
        self.tuple_indexes: dict[ast.Subscript, int] = {}
        self.range_loops: set[ast.For] = set()
        self.swaps: set[ast.Assign] = set()
        self.fresh_subscripts: set[ast.Subscript] = set()
        self.dict_loops: dict[ast.For, DictView] = {}
        self.wraps: dict[ast.expr, OptT] = {}
        self.unwrapped: set[ast.Name] = set()
        self.unpacks: set[ast.Assign] = set()
        self.tuple_loops: dict[ast.For, TupleLoop] = {}
        self.reversed_loops: set[ast.For] = set()
        self.truthy: set[ast.expr] = set()
        self.tests: set[ast.BoolOp] = set()
        self.comprehensions: dict[ast.expr, tuple[str, ast.For, Gather]] = {}
        self.collected: dict[str, Type | None] = {}
        self.generators: dict[ast.GeneratorExp, Gather] = {}
        self.hidden = 0
        self.bindings = Bindings()
        self.formats: dict[ast.FormattedValue, FormatField] = {}
        self.joins: set[ast.Call] = set()
        self.receivers: set[ast.Call] = set()
        self.frozen: set[ast.Set] = set()
        self.partial: dict[str, tuple[ast.Name, ast.expr]] = {}
        self.aliases: list[tuple[str, str]] = []
        self.narrowed: dict[str, Type] = {}
        self.killed: list[set[str]] = []
        self.math = module.math
        self.copy_module = module.copy
        self.func: Func | None = None
        self.self_type: ClassT | None = None
        self.loops = 0
        self.handling = 0
        self.exception_reads: set[ast.Name] = set()

    def run(self) -> Program:
        class_nodes, func_nodes = self.module.classes, self.module.funcs
        for node in class_nodes:
            if node.name in RESERVED or node.name in self.classes:
                raise error_at(node, f"`{node.name}` is already a name; choose another class name")
            self.classes[node.name] = Class(node.name, {}, node)
        self.constants(func_nodes, class_nodes)
        for node in class_nodes:
            self.class_fields(node)
        order = self.class_order()
        for node in func_nodes:
            self.signature(node)
        for node in class_nodes:
            self.method_signatures(node)
        if self.module.guard:
            self.check_main()
        for func in self.funcs.values():
            self.func = func
            self.self_type = ClassT(func.owner) if func.owner else None
            self.loops = 0
            self.partial = {}
            self.aliases = []
            resolve_scopes(func.node, self.fresh, self.bindings, BUILTINS.union(self.funcs))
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
            arguments=self.arguments,
            tuple_indexes=self.tuple_indexes,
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
            joins=self.joins,
            receivers=self.receivers,
            frozen=self.frozen,
            bindings=self.bindings,
            exports=self.module.exports,
            exceptions=self.exceptions,
            postponed=self.module.postponed,
        )

    def constants(self, func_nodes: list[ast.FunctionDef], class_nodes: list[ast.ClassDef]) -> None:
        declared = self.module.constants
        for node in [*func_nodes, *class_nodes]:
            self.frozen |= frozen_displays(node)
        values = resolve_constants({name: c.value for name, c in declared.items()})
        for name, value in values.items():
            if name in RESERVED or name in self.classes or name in [f.name for f in func_nodes]:
                raise error_at(declared[name].value, f"`{name}` is already a name; choose another constant name")
            annotation = declared[name].annotation
            values[name] = self.constant_value(value, None if annotation is None else self.resolve(annotation), name)
        for cls in class_nodes:
            inline_class_body(cls, defined_before(values, declared, cls), values)
        for func in func_nodes:
            inline_defaults(func, defined_before(values, declared, func))
            inline_constants(func, values)

    def is_variable_place(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) or (
            isinstance(e, ast.Attribute | ast.Subscript) and self.place_base(e) is not None
        )

    def place_base(self, e: ast.Attribute | ast.Subscript) -> Type | None:
        base = self.variable_place(e.value)
        if base is None or (isinstance(e, ast.Subscript) and (base == STR or isinstance(e.slice, ast.Slice))):
            return None
        return base

    def variable_place(self, e: ast.expr) -> Type | None:
        if isinstance(e, ast.Name):
            return self.place_type(e)
        if not isinstance(e, ast.Attribute | ast.Subscript) or (base := self.place_base(e)) is None:
            return None
        self.types[e] = self.member_type(e, base)
        return self.types[e]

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
        name = self.bindings.key(test.left)
        var = self.current().vars.get(name)
        if var is None or not isinstance(var.type, OptT) or name in self.narrowed:
            return None, False
        return name, isinstance(test.ops[0], ast.IsNot)

    def unnarrowed(self, e: ast.expr) -> Type:
        saved = dict(self.narrowed)
        if isinstance(e, ast.Name):
            self.narrowed.pop(self.bindings.key(e), None)
        t = self.expr(e, None, Mode.READ)
        self.narrowed = saved
        return t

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
        if isinstance(s, ast.Assign | ast.AnnAssign):
            self.kill(assigned_names([s], self.bindings))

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
            and same_expression(target.elts[0], value.elts[1])
            and same_expression(target.elts[1], value.elts[0])
            and not stored_roots(target.elts) & index_names(target.elts)
        )

    def unpack(self, s: ast.Assign, target: ast.Tuple) -> None:
        func = self.current()
        known = [self.target_type(e) for e in target.elts]
        expected = TupleT(tuple(t for t in known if t is not None)) if None not in known else None
        t = self.expr(s.value, expected, Mode.OWN)
        if not isinstance(t, TupleT) or len(t.elems) != len(target.elts):
            raise error_at(s, f"cannot unpack {show(t)} into {len(target.elts)} targets")
        for part, elem in zip(target.elts, t.elems, strict=True):
            if not isinstance(part, ast.Name):
                self.store_part(part, elem)
                continue
            self.note_change(part)
            var = self.variable(part)[1]
            if var is not None and (var.kind is not Kind.LOCAL or var.type != elem):
                raise mismatch(part, elem, part.id, var.type)
            self.bind_local(func, part, var, elem)
        self.unpacks.add(s)

    def target_type(self, target: ast.expr) -> Type | None:
        if isinstance(target, ast.Name):
            var = self.variable(target)[1]
            return None if var is None else var.type
        if (
            not isinstance(target, ast.Attribute | ast.Subscript)
            or not self.is_variable_place(target)
            or self.partial_kind(target.value, ast.Dict) is not None
        ):
            raise error_at(target, "a tuple assigns variables, fields and list or dict items")
        return self.place_type(target)

    def store_part(self, target: ast.expr, t: Type) -> None:
        require_assignable(target, t, self.writable_place(target))
        self.types[target] = t

    def writable_place(self, target: ast.expr) -> Type:
        self.note_change(target)
        self.check_writable(target)
        return self.place_type(target)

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
        self.kill(assigned_names(s.body, self.bindings))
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

    def stmt_Try(self, s: ast.Try) -> None:
        if s.finalbody:
            raise error_at(
                s.finalbody[0], "typethon has no `finally`; every value is dropped on each way out of `try` already"
            )
        self.kill(assigned_names(s.body, self.bindings))
        self.block(s.body)
        for handler in s.handlers:
            for name in caught(handler):
                self.known_exception(handler.type or handler, name)
            if handler.name is not None:
                self.check_name(handler.name, handler)
                self.current().vars[self.bindings.handlers[handler]] = Var(Kind.LOCAL, EXCEPTION, handler.name)
            self.handling += 1
            self.block(handler.body)
            self.handling -= 1
        self.block(s.orelse)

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
        self.kill(assigned_names(body, self.bindings))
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

    def assign(self, target: ast.expr, value: ast.expr, annot: Type | None) -> None:
        if isinstance(target, ast.Name):
            self.assign_name(target, value, annot)
            return
        self.assign_place(target, value)

    def variable(self, target: ast.Name) -> tuple[Func, Var | None]:
        func = self.current()
        return func, func.vars.get(self.bindings.key(target))

    def assign_name(self, target: ast.Name, value: ast.expr, annot: Type | None) -> None:
        func, var = self.variable(target)
        if self.starts_partial(target, value, var, annot):
            return
        if var is None and annot is None and self.bindings.key(target) in self.partial:
            self.fill_by_assignment(target, value)
            return
        if var is not None and annot is not None and annot != var.type:
            raise error_at(target, f"`{target.id}` was already declared as {show(var.type)}")
        if self.borrows(var, value, annot):
            self.borrow(target, value, var)
            return
        self.note_change(target)
        expected = annot or (var.type if var else None)
        t = self.stored_value(value, expected)
        if expected is not None and t != expected:
            raise mismatch(value, t, target.id, expected)
        self.bind_local(func, target, var, t)

    def bind_local(self, func: Func, target: ast.Name, var: Var | None, t: Type) -> None:
        if var is None:
            self.declare(func, target, Kind.LOCAL, t)
        self.types[target] = t

    def starts_partial(self, target: ast.Name, value: ast.expr, var: Var | None, annot: Type | None) -> bool:
        empty = (
            (isinstance(value, ast.List) and not value.elts)
            or (isinstance(value, ast.Dict) and not value.keys)
            or empty_set(value)
        )
        if var is not None or annot is not None or not empty or self.bindings.key(target) in self.partial:
            return False
        self.check_name(target.id, target)
        self.partial[self.bindings.key(target)] = (target, value)
        return True

    def fill_by_assignment(self, target: ast.Name, value: ast.expr) -> None:
        name = self.bindings.key(target)
        literal = self.partial[name][1]
        t = self.stored_value(value, None)
        if not isinstance(t, PARTIALS[type(literal)][0]):
            raise error_at(value, f"`{target.id}` started as `{ast.unparse(literal)}`, so it cannot hold {show(t)}")
        self.fill(name, t)
        self.types[target] = t

    def unfilled(self) -> None:
        for target, literal in self.partial.values():
            raise error_at(target, f"cannot infer the type of `{target.id}`; {partial_hint(target, literal, False)}")

    def assign_place(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Subscript) and (name := self.partial_kind(target.value, ast.Dict)) is not None:
            self.fill_dict(target, name, value)
            return
        place = self.writable_place(target)
        require_assignable(value, self.expr(value, place, Mode.OWN), place)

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
        var = self.variable(value)[1] if isinstance(value, ast.Name) else None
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
            self.aliases.append((self.bindings.key(target), self.bindings.key(value)))
        elif not (isinstance(value, ast.Attribute | ast.Subscript) and self.is_variable_place(value)):
            raise error_at(target, f"`{target.id}` borrows a field or a list element; give the new value another name")
        t = self.expr(value, var.type if var else None, Mode.READ)
        if var is None:
            self.declare(self.current(), target, Kind.BORROW, t)
        elif t != var.type:
            raise mismatch(value, t, target.id, var.type)
        self.types[target] = t

    def place_type(self, e: ast.expr) -> Type:
        if isinstance(e, ast.Name):
            t = self.name_type(e)
        elif isinstance(e, ast.Attribute | ast.Subscript) and (base := self.variable_place(e.value)) is not None:
            t = self.member_type(e, base)
        else:
            raise error_at(e, "can only assign to a variable, a field or a list element")
        self.types[e] = t
        return t

    def name_type(self, e: ast.Name) -> Type:
        name = self.bindings.key(e)
        if name in self.partial:
            raise error_at(
                e, f"`{e.id}` is used before its item type is known; {partial_hint(*self.partial[name], True)}"
            )
        var = self.current().vars.get(name)
        if var is not None and name in self.narrowed:
            self.unwrapped.add(e)
            return self.narrowed[name]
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
        keyed = e.slice if isinstance(e.slice, ast.Call) and e.slice in self.bindings.keyed else None
        if isinstance(base, SetT) and keyed is not None:
            return self.list_item(ListT(base.elem), keyed)
        if not isinstance(base, ListT):
            if keyed is not None:
                raise error_at(keyed, f"`{ast.unparse(keyed.func)}` with a key takes a list, got {show(base)}")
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
        if not (isinstance(part, ast.Constant) and type(part.value) is int):
            raise error_at(e, "a tuple index must be an int literal")
        if not -len(base.elems) <= part.value < len(base.elems):
            raise error_at(e, f"tuple index {part.value} is out of range for {show(base)}")
        self.tuple_indexes[e] = part.value % len(base.elems)
        return self.tuple_indexes[e]

    def expr(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        t = self.infer(e, expected, use)
        self.types[e] = t
        self.uses[e] = use
        return self.coerce(e, t, expected, use)

    def coerce(self, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type:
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
        root = access_path(e)[0]
        if not self.is_variable_place(e) or not isinstance(root, ast.Name):
            return
        name = self.bindings.key(root)
        var = self.current().vars.get(name)
        if var is None or var.kind not in (Kind.LOOP, Kind.BORROW):
            return
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT and var.kind is Kind.LOOP:
            raise error_at(e, f"cannot change loop variable `{var.name}`; it borrows a list element")
        if isinstance(e, ast.Name) and self.uses.get(e) is not Mode.INOUT:
            raise error_at(e, f"cannot change `{var.name}`; it borrows a field or a list element")
        inner = var.type.inner if isinstance(var.type, OptT) else var.type
        if isinstance(inner, ClassT | ListT | DictT):
            self.current().mutable_borrows.add(name)

    def infer(self, e: ast.expr, expected: Type | None, use: Mode) -> Type:
        handler = getattr(self, f"infer_{type(e).__name__}", None)
        if handler is None:
            raise error_at(e, f"unsupported expression `{ast.unparse(e)}`")
        if isinstance(expected, OptT) and (isinstance(e, ast.List | ast.Dict | ast.Set | ast.Tuple) or empty_set(e)):
            expected = expected.inner
        return handler(e, expected, use)

    def infer_Constant(self, e: ast.Constant, expected: Type | None, use: Mode) -> Type:
        if e.value is None and isinstance(expected, OptT):
            return expected
        return self.constant(e)

    def infer_Name(self, e: ast.Name, expected: Type | None, use: Mode) -> Type:
        t = self.name_type(e)
        if t == EXCEPTION and e not in self.exception_reads:
            raise error_at(
                e, f"the caught exception `{e.id}` can only be printed, passed to `str()`, put in an f-string or raised"
            )
        return t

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
        self.reads_exception(v.value)
        t = self.expr(v.value, None, Mode.READ)
        spec = v.format_spec
        if t == EXCEPTION and spec is not None:
            raise error_at(spec, "a caught exception takes no format spec, as CPython's exceptions do not")
        if t not in (*SCALARS, EXCEPTION):
            raise error_at(v.value, f"an f-string field takes int, float, bool or str; got {show(t)}")
        assert spec is None or isinstance(spec, ast.JoinedStr)
        if spec is not None and not all(isinstance(p, ast.Constant) for p in spec.values):
            raise error_at(spec, "a format spec cannot contain `{...}`")
        text = "".join(str(p.value) for p in spec.values if isinstance(p, ast.Constant)) if spec else ""
        try:
            self.formats[v] = field(t, v.conversion == ord("s"), text)
        except ValueError as err:
            raise error_at(v, str(err)) from None

    def infer_ListComp(self, e: ast.ListComp, expected: Type | None, use: Mode) -> Type:
        return self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, Gather.LIST)

    def infer_GeneratorExp(self, e: ast.GeneratorExp, expected: Type | None, use: Mode) -> Type:
        mode = self.generators.get(e)
        if mode is None:
            raise error_at(
                e, "a generator expression can only be passed to sum, min, max, any, all, sorted, set or join"
            )
        return self.comprehension(e, expected.elem if isinstance(expected, ListT) else None, mode)

    def infer_SetComp(self, e: ast.SetComp, expected: Type | None, use: Mode) -> Type:
        return self.comprehension(e, expected.elem if isinstance(expected, SetT) else None, Gather.SET)

    def comprehension(self, e: Comprehension, elem: Type | None, mode: Gather) -> Type:
        if any(g.is_async for g in e.generators):
            raise error_at(e, "async comprehensions are not supported")
        if mode in (Gather.ANY, Gather.ALL) and len(e.generators) != 1:
            raise error_at(e, f"`{mode.value}` takes a generator with one `for`")
        name = f"$c{self.fresh()}"
        loop = comprehension_loop(e, name, mode)
        self.collected[name] = COLLECTED.get(mode, elem)
        self.stmt(loop)
        t = self.collected.pop(name)
        assert t is not None
        result = ListT(t) if mode is Gather.LIST else set_type(t, e) if mode is Gather.SET else t
        self.define_local(name, result, ast.unparse(e))
        self.comprehensions[e] = (name, loop, mode)
        return result

    def stmt_Collect(self, s: Collect) -> None:
        if s.mode is Gather.JOIN:
            t = self.expr(s.value, STR, Mode.READ)
            if t != STR:
                raise error_at(s.value, f"`join` takes str items, got {show(t)}")
            return
        if s.mode not in GATHERED:
            self.condition(s.value)
            return
        prior = self.collected[s.target]
        t = self.stored_value(s.value, prior)
        if prior is not None and t != prior:
            raise error_at(s.value, f"items must share one type, got {show(prior)} and {show(t)}")
        self.collected[s.target] = t

    def infer_IfExp(self, e: ast.IfExp, expected: Type | None, use: Mode) -> Type:
        self.condition(e.test)
        narrowed = self.narrowing(e.test)
        optional = None if expected is not None else self.optional_branches(e, use, narrowed)
        if optional is not None:
            return optional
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
        t = stored(self.branch(other, None, use, narrowed[0] if other is e.body else narrowed[1]), other)
        optional = t if isinstance(t, OptT) else OptT(t)
        self.coerce(other, t, optional, use)
        self.branch(nones[0], optional, use, narrowed[0] if nones[0] is e.body else narrowed[1])
        return optional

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
        return TupleT(tuple(self.stored_value(el, hint) for el, hint in zip(e.elts, hints, strict=True)))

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
        t = self.stored_value(e, expected)
        if expected is not None and t != expected:
            raise error_at(e, f"dict {what} must share one type, got {show(expected)} and {show(t)}")
        return t

    def infer_Call(self, e: ast.Call, expected: Type | None, use: Mode) -> Type:
        if empty_set(e):
            if not isinstance(expected, SetT):
                raise error_at(e, "cannot infer the type of `set()`; annotate it like `s: set[int] = set()`")
            self.calls[e] = expected
            return expected
        return self.call(e)

    def infer_Set(self, e: ast.Set, expected: Type | None, use: Mode) -> Type:
        elem = expected.elem if isinstance(expected, SetT) else None
        for el in e.elts:
            if isinstance(el, ast.Starred):
                raise error_at(el, "`*` in a set display is not supported")
            t = self.stored_value(el, elem)
            if elem is not None and t != elem:
                raise error_at(el, f"set items must share one type, got {show(elem)} and {show(t)}")
            elem = t
        assert elem is not None
        return set_type(elem, e)

    def infer_Lambda(self, e: ast.Lambda, expected: Type | None, use: Mode) -> Type:
        raise error_at(e, "a lambda is supported only as the `key` of sorted, list.sort, min and max")

    def constant(self, e: ast.Constant) -> Type:
        v = e.value
        if isinstance(v, bool):
            return BOOL
        if isinstance(v, int):
            if leaves_64_bits(v):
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
        first = self.stored_value(e.elts[0], elem)
        for el in e.elts[1:]:
            t = self.stored_value(el, first)
            if t != first:
                raise error_at(el, f"list elements must share one type, got {show(first)} and {show(t)}")
        return ListT(first)


def check_types(tree: ast.Module, executable: bool = True) -> Program:
    return Checker(validate(tree, executable)).run()

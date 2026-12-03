import ast
import re
from collections.abc import Callable
from importlib.resources import files

from typethon.checker import Func, Program
from typethon.types import BOOL, FLOAT, INT, NONE, STR, ClassT, Kind, ListT, Mode, Prim, Type, is_copy, printable

STABLE = re.compile(r"^(&?t\d+|&v_\w+|true|false|INT64_C\(\d+\)|[\d.]+(e[-+]?\d+)?)$")
MEMBER = (ast.Name, ast.Attribute, ast.Subscript)
C_PRIMS = {INT: "int64_t", FLOAT: "double", BOOL: "bool"}


def mangle(t: Type) -> str:
    if isinstance(t, ListT):
        return "L_" + mangle(t.elem)
    if isinstance(t, ClassT):
        return "C_" + t.name
    return t.name


def ctype(t: Type) -> str:
    return C_PRIMS.get(t) or "tt_" + mangle(t)


def drop(t: Type, ptr: str) -> str:
    return f"tt_drop_{mangle(t)}({ptr});"


def part_ctype(t: Type, mode: Mode) -> str:
    if mode is Mode.INOUT or (mode is Mode.READ and not is_copy(t)):
        return ctype(t) + " *"
    return ctype(t)


def c_string(s: str) -> tuple[str, int]:
    data = s.encode()
    body = "".join(chr(c) if 32 <= c < 127 and chr(c) not in '"\\?' else f"\\{c:03o}" for c in data)
    return f'"{body}"', len(data)


def print_call(t: Type, v: str) -> str:
    if isinstance(t, ListT):
        return f"tt_repr_{mangle(t)}({v});"
    return f"tt_print_{t.name}({v});"


def is_pointer(kind: Kind, t: Type) -> bool:
    return kind in (Kind.INOUT, Kind.LOOP) or (kind is Kind.READ and not is_copy(t))


class FuncGen:
    def __init__(self, prog: Program, func: Func) -> None:
        self.prog = prog
        self.func = func
        self.lines: list[str] = []
        self.temps: list[tuple[str, str]] = []
        self.pending: list[str] = []
        self.loop_drops: list[list[str]] = []
        self.depth = 1

    def run(self) -> str:
        f = self.func
        self.block(f.node.body)
        if f.ret == NONE:
            self.drop_locals()
        else:
            self.emit("__builtin_unreachable();")
        params = ", ".join(self.param(p.name, p.type, p.mode) for p in f.params) or "void"
        ret = "void" if f.ret == NONE else ctype(f.ret)
        head = [f"static {ret} tt_fn_{f.name}({params}) {{"]
        for name, var in f.vars.items():
            if var.kind is Kind.LOCAL:
                head.append(f"    {ctype(var.type)} v_{name} = {{0}};")
            elif var.kind is Kind.LOOP:
                head.append(f"    {ctype(var.type)} *v_{name} = NULL;")
        head += [f"    {ct} {name} = {{0}};" for name, ct in self.temps]
        return "\n".join(head + self.lines + ["}"])

    def param(self, name: str, t: Type, mode: Mode) -> str:
        return f"{part_ctype(t, mode)} v_{name}"

    def prototype(self) -> str:
        f = self.func
        params = ", ".join(self.param(p.name, p.type, p.mode) for p in f.params) or "void"
        ret = "void" if f.ret == NONE else ctype(f.ret)
        return f"static {ret} tt_fn_{f.name}({params});"

    def emit(self, line: str) -> None:
        self.lines.append("    " * self.depth + line)

    def tmp(self, ct: str) -> str:
        name = f"t{len(self.temps)}"
        self.temps.append((name, ct))
        return name

    def flush(self) -> None:
        for d in self.pending:
            self.emit(d)
        self.pending = []

    def settle(self, v: str, ct: str) -> str:
        if STABLE.match(v):
            return v
        t = self.tmp(ct)
        self.emit(f"{t} = {v};")
        return t

    def seq(self, parts: list[tuple[str, Callable[[], str]]]) -> list[str]:
        exprs: list[str] = []
        bounds: list[tuple[int, int]] = []
        for _, part in parts:
            start = len(self.lines)
            exprs.append(part())
            bounds.append((start, len(self.lines)))
        emitters = [i for i, (start, end) in enumerate(bounds) if end > start]
        last = emitters[-1] if emitters else -1
        for i in reversed(range(len(exprs))):
            if i < last and not STABLE.match(exprs[i]):
                t = self.tmp(parts[i][0])
                self.lines.insert(bounds[i][1], "    " * self.depth + f"{t} = {exprs[i]};")
                exprs[i] = t
        return exprs

    def var(self, name: str) -> tuple[Kind, Type]:
        v = self.func.vars[name]
        return v.kind, v.type

    def var_val(self, name: str) -> str:
        return f"(*v_{name})" if is_pointer(*self.var(name)) else f"v_{name}"

    def var_ptr(self, name: str) -> str:
        return f"v_{name}" if is_pointer(*self.var(name)) else f"&v_{name}"

    def ptr(self, e: ast.expr) -> str:
        if isinstance(e, ast.Name):
            return self.var_ptr(e.id)
        if isinstance(e, ast.Attribute):
            return f"&{self.val(e)}"
        assert isinstance(e, ast.Subscript)
        base = self.base_ptr(e.value)
        index = self.rvalue(e.slice)
        return f"tt_at_{mangle(self.prog.types[e.value])}({base}, {index}, {e.lineno})"

    def val(self, e: ast.expr) -> str:
        if isinstance(e, ast.Name):
            return self.var_val(e.id)
        if isinstance(e, ast.Attribute):
            return f"{self.base_val(e.value)}.f_{e.attr}"
        return f"(*{self.ptr(e)})"

    def base_val(self, e: ast.expr) -> str:
        return self.val(e) if isinstance(e, MEMBER) else self.owned_temp(e)

    def base_ptr(self, e: ast.expr) -> str:
        return self.ptr(e) if isinstance(e, MEMBER) else "&" + self.owned_temp(e)

    def owned_temp(self, e: ast.expr) -> str:
        t = self.prog.types[e]
        name = self.tmp(ctype(t))
        self.emit(f"{name} = {self.rvalue(e)};")
        self.pending.append(drop(t, "&" + name))
        return name

    def read(self, e: ast.expr) -> str:
        t = self.prog.types[e]
        if is_copy(t):
            return self.rvalue(e)
        if isinstance(e, MEMBER):
            return self.ptr(e)
        if isinstance(e, ast.IfExp):
            result = self.tmp(ctype(t) + " *")
            self.branch(e, result, self.read)
            return result
        return "&" + self.owned_temp(e)

    def arg(self, e: ast.expr, mode: Mode) -> str:
        if mode is Mode.OWN:
            return self.rvalue(e)
        if mode is Mode.INOUT:
            return self.ptr(e)
        return self.read(e)

    def branch(self, e: ast.IfExp, result: str, compile_branch: Callable[[ast.expr], str]) -> None:
        cond = self.rvalue(e.test)
        self.emit(f"if ({cond}) {{")
        self.depth += 1
        self.emit(f"{result} = {compile_branch(e.body)};")
        self.depth -= 1
        self.emit("} else {")
        self.depth += 1
        self.emit(f"{result} = {compile_branch(e.orelse)};")
        self.depth -= 1
        self.emit("}")

    def rvalue(self, e: ast.expr) -> str:
        return getattr(self, f"rvalue_{type(e).__name__}")(e)

    def rvalue_Constant(self, e: ast.Constant) -> str:
        return self.constant(e.value)

    def rvalue_Name(self, e: ast.Name) -> str:
        t = self.prog.types[e]
        if is_copy(t):
            return self.val(e)
        name = self.tmp(ctype(t))
        self.emit(f"{name} = {self.var_val(e.id)};")
        self.emit(f"{self.var_val(e.id)} = ({ctype(t)}){{0}};")
        return name

    def rvalue_Attribute(self, e: ast.Attribute | ast.Subscript) -> str:
        return self.val(e)

    rvalue_Subscript = rvalue_Attribute

    def rvalue_BinOp(self, e: ast.BinOp) -> str:
        left, right = self.operands(e.left, e.right)
        return self.binop(e.op, self.prog.types[e.left], left, right, e.lineno)

    def rvalue_UnaryOp(self, e: ast.UnaryOp) -> str:
        v = self.rvalue(e.operand)
        prefix = {"Not": "!", "USub": "-", "UAdd": ""}[type(e.op).__name__]
        return f"({prefix}{v})"

    def rvalue_BoolOp(self, e: ast.BoolOp) -> str:
        return self.boolop(e)

    def rvalue_Compare(self, e: ast.Compare) -> str:
        return self.compare(e)

    def rvalue_IfExp(self, e: ast.IfExp) -> str:
        result = self.tmp(ctype(self.prog.types[e]))
        self.branch(e, result, self.rvalue)
        return result

    def rvalue_List(self, e: ast.List) -> str:
        t = self.prog.types[e]
        result = self.tmp(ctype(t))
        self.emit(f"{result} = tt_new_{mangle(t)}({len(e.elts)});")
        for el in e.elts:
            self.emit(f"tt_push_{mangle(t)}(&{result}, {self.rvalue(el)});")
        return result

    def rvalue_Call(self, e: ast.Call) -> str:
        return self.call(e)

    def constant(self, v: object) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, int):
            return f"INT64_C({v})"
        if isinstance(v, float):
            text = repr(v)
            if text == "inf":
                return "HUGE_VAL"
            return text if any(c in text for c in ".e") else text + ".0"
        assert isinstance(v, str)
        literal, n = c_string(v)
        return f"tt_str_new({literal}, {n})"

    def operands(self, left: ast.expr, right: ast.expr) -> list[str]:
        lt, rt = self.prog.types[left], self.prog.types[right]
        return self.seq(
            [
                (part_ctype(lt, Mode.READ), lambda: self.read(left)),
                (part_ctype(rt, Mode.READ), lambda: self.read(right)),
            ]
        )

    def binop(self, op: ast.operator, t: Type, left: str, right: str, line: int) -> str:
        if t == STR:
            return f"tt_str_concat({left}, {right})"
        if isinstance(op, ast.Div):
            if t == INT:
                return f"((double)({left}) / (double)({right}))"
            return f"({left} / {right})"
        if isinstance(op, ast.FloorDiv):
            return f"tt_floordiv({left}, {right}, {line})" if t == INT else f"floor({left} / {right})"
        if isinstance(op, ast.Mod):
            return f"tt_mod({left}, {right}, {line})" if t == INT else f"tt_fmod({left}, {right})"
        symbol = {"Add": "+", "Sub": "-", "Mult": "*"}[type(op).__name__]
        return f"({left} {symbol} {right})"

    def compare(self, e: ast.Compare) -> str:
        left, right = self.operands(e.left, e.comparators[0])
        op = e.ops[0]
        symbol = {"Eq": "==", "NotEq": "!=", "Lt": "<", "LtE": "<=", "Gt": ">", "GtE": ">="}[type(op).__name__]
        if self.prog.types[e.left] != STR:
            return f"({left} {symbol} {right})"
        if isinstance(op, ast.Eq):
            return f"tt_str_eq({left}, {right})"
        if isinstance(op, ast.NotEq):
            return f"(!tt_str_eq({left}, {right}))"
        return f"(tt_str_cmp({left}, {right}) {symbol} 0)"

    def boolop(self, e: ast.BoolOp) -> str:
        result = self.tmp("bool")
        self.emit(f"{result} = {self.rvalue(e.values[0])};")
        test = result if isinstance(e.op, ast.And) else f"!{result}"
        for v in e.values[1:]:
            self.emit(f"if ({test}) {{")
            self.depth += 1
            self.emit(f"{result} = {self.rvalue(v)};")
        for _ in e.values[1:]:
            self.depth -= 1
            self.emit("}")
        return result

    def hoist(self, t: Type, v: str) -> str:
        if t == NONE:
            return v
        name = self.tmp(ctype(t))
        self.emit(f"{name} = {v};")
        return name

    def call(self, e: ast.Call) -> str:
        kind, name = self.prog.calls[e]
        t = self.prog.types[e]
        if kind == "func":
            callee = self.prog.funcs[name]
            args = self.seq(
                [
                    (part_ctype(p.type, p.mode), lambda a=a, p=p: self.arg(a, p.mode))
                    for a, p in zip(e.args, callee.params, strict=True)
                ]
            )
            return self.hoist(t, f"tt_fn_{name}({', '.join(args)})")
        if kind == "ctor":
            fields = list(self.prog.classes[name].fields.values())
            args = self.seq([(ctype(ft), lambda a=a: self.rvalue(a)) for a, ft in zip(e.args, fields, strict=True)])
            return f"(({ctype(t)}){{{', '.join(args) or '0'}}})"
        if kind == "method":
            return self.method(e, name, t)
        if kind == "math":
            return f"{name}({self.rvalue(e.args[0])})"
        return self.builtin(e, name, t)

    def method(self, e: ast.Call, name: str, t: Type) -> str:
        assert isinstance(e.func, ast.Attribute)
        recv = e.func.value
        rt = self.prog.types[recv]
        m = mangle(rt)
        if name == "append":
            assert isinstance(rt, ListT)
            p, v = self.seq(
                [
                    (ctype(rt) + " *", lambda: self.ptr(recv)),
                    (ctype(rt.elem), lambda: self.rvalue(e.args[0])),
                ]
            )
            return f"tt_push_{m}({p}, {v})"
        if name == "pop":
            return self.hoist(t, f"tt_pop_{m}({self.ptr(recv)}, {e.lineno})")
        return self.hoist(t, f"tt_copy_{m}({self.read(recv)})")

    def builtin(self, e: ast.Call, name: str, t: Type) -> str:
        types = [self.prog.types[a] for a in e.args]
        args = self.seq(
            [(part_ctype(at, Mode.READ), lambda a=a: self.read(a)) for a, at in zip(e.args, types, strict=True)]
        )
        if name == "print":
            for i, (at, v) in enumerate(zip(types, args, strict=True)):
                if i:
                    self.emit("putchar(' ');")
                self.emit(print_call(at, v))
            self.emit("putchar('\\n');")
            return ""
        if name == "len":
            return f"tt_str_len({args[0]})" if types[0] == STR else f"({args[0]})->len"
        return self.convert(name, types, args, t, e.lineno)

    def convert(self, name: str, types: list[Type], args: list[str], t: Type, line: int) -> str:
        assert isinstance(t, Prim)
        if name in ("min", "max"):
            return f"tt_{name}_{t.name}({args[0]}, {args[1]})"
        (v,) = args
        (at,) = types
        assert isinstance(at, Prim)
        if name == "str":
            return f"tt_str_from_{at.name}({v})"
        if name == "abs":
            return f"tt_abs_int({v})" if t == INT else f"fabs({v})"
        if at == t:
            return v
        if name == "int":
            return f"tt_float_to_int({v}, {line})" if at == FLOAT else f"((int64_t)({v}))"
        return f"((double)({v}))"

    def drop_locals(self) -> None:
        for scope in self.loop_drops:
            for d in scope:
                self.emit(d)
        for name, var in self.func.vars.items():
            if var.kind in (Kind.LOCAL, Kind.OWN) and not is_copy(var.type):
                self.emit(drop(var.type, self.var_ptr(name)))

    def block(self, body: list[ast.stmt]) -> None:
        for s in body:
            self.stmt(s)

    def stmt(self, s: ast.stmt) -> None:
        getattr(self, f"stmt_{type(s).__name__}")(s)

    def stmt_Assign(self, s: ast.Assign | ast.AnnAssign) -> None:
        target = s.targets[0] if isinstance(s, ast.Assign) else s.target
        assert s.value is not None
        self.assign(target, s.value)

    stmt_AnnAssign = stmt_Assign

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        self.aug_assign(s)

    def stmt_Expr(self, s: ast.Expr) -> None:
        t = self.prog.types[s.value]
        v = self.rvalue(s.value)
        if t == NONE:
            if v:
                self.emit(f"{v};")
        elif is_copy(t):
            self.emit(f"(void){v};")
        else:
            self.pending.append(drop(t, "&" + self.settle(v, ctype(t))))
        self.flush()

    def stmt_If(self, s: ast.If) -> None:
        cond = self.condition(s.test)
        self.emit(f"if ({cond}) {{")
        self.nested(s.body)
        if s.orelse:
            self.emit("} else {")
            self.nested(s.orelse)
        self.emit("}")

    def stmt_While(self, s: ast.While) -> None:
        self.emit("while (1) {")
        self.depth += 1
        self.emit(f"if (!{self.condition(s.test)}) break;")
        self.block(s.body)
        self.depth -= 1
        self.emit("}")

    def stmt_For(self, s: ast.For) -> None:
        self.for_stmt(s)

    def stmt_Return(self, s: ast.Return) -> None:
        self.return_stmt(s)

    def stmt_Break(self, s: ast.Break) -> None:
        self.emit("break;")

    def stmt_Continue(self, s: ast.Continue) -> None:
        self.emit("continue;")

    def stmt_Pass(self, s: ast.Pass) -> None:
        pass

    def nested(self, body: list[ast.stmt]) -> None:
        self.depth += 1
        self.block(body)
        self.depth -= 1

    def condition(self, test: ast.expr) -> str:
        cond = self.rvalue(test)
        if self.pending:
            cond = self.forced(cond, "bool")
            self.flush()
        return f"({cond})"

    def forced(self, v: str, ct: str) -> str:
        t = self.tmp(ct)
        self.emit(f"{t} = {v};")
        return t

    def assign(self, target: ast.expr, value: ast.expr) -> None:
        t = self.prog.types[value]
        v = self.settle(self.rvalue(value), ctype(t))
        if isinstance(target, ast.Name):
            if not is_copy(t):
                self.emit(drop(t, self.var_ptr(target.id)))
            self.emit(f"{self.var_val(target.id)} = {v};")
        elif is_copy(t):
            self.emit(f"*{self.ptr(target)} = {v};")
        else:
            p = self.forced(self.ptr(target), ctype(t) + " *")
            self.emit(drop(t, p))
            self.emit(f"*{p} = {v};")
        self.flush()

    def aug_assign(self, s: ast.AugAssign) -> None:
        t = self.prog.types[s.target]
        if is_copy(t):
            v = self.settle(self.rvalue(s.value), ctype(t))
            p = self.forced(self.ptr(s.target), ctype(t) + " *")
            self.emit(f"*{p} = {self.binop(s.op, t, f'(*{p})', v, s.lineno)};")
        else:
            v = self.read(s.value)
            p = self.forced(self.ptr(s.target), ctype(t) + " *")
            joined = self.forced(f"tt_str_concat({p}, {v})", ctype(t))
            self.emit(drop(t, p))
            self.emit(f"*{p} = {joined};")
        self.flush()

    def for_stmt(self, s: ast.For) -> None:
        assert isinstance(s.target, ast.Name)
        name = s.target.id
        i = self.tmp("int64_t")
        if s in self.prog.range_loops:
            assert isinstance(s.iter, ast.Call)
            args = [
                self.forced(v, "int64_t")
                for v in self.seq([("int64_t", lambda a=a: self.rvalue(a)) for a in s.iter.args])
            ]
            start, stop = (args[0], args[1]) if len(args) > 1 else ("0", args[0])
            if len(args) == 3:
                step = args[2]
                self.emit(f'if ({step} == 0) tt_panic("range() step must not be zero", {s.lineno});')
                self.emit(f"for ({i} = {start}; {step} > 0 ? {i} < {stop} : {i} > {stop}; {i} += {step}) {{")
            else:
                self.emit(f"for ({i} = {start}; {i} < {stop}; {i}++) {{")
            self.depth += 1
            self.emit(f"v_{name} = {i};")
            self.loop_drops.append([])
        else:
            saved, self.pending = self.pending, []
            lt = self.prog.types[s.iter]
            items = self.forced(self.read(s.iter), ctype(lt) + " *")
            iter_drops, self.pending = self.pending, saved
            self.emit(f"for ({i} = 0; {i} < {items}->len; {i}++) {{")
            self.depth += 1
            self.emit(f"v_{name} = &{items}->data[{i}];")
            self.loop_drops.append(iter_drops)
        self.block(s.body)
        self.depth -= 1
        self.emit("}")
        for d in self.loop_drops.pop():
            self.emit(d)

    def return_stmt(self, s: ast.Return) -> None:
        if s.value is None:
            self.flush()
            self.drop_locals()
            self.emit("return;")
            return
        t = self.prog.types[s.value]
        v = self.settle(self.rvalue(s.value), ctype(t))
        self.flush()
        self.drop_locals()
        self.emit(f"return {v};")


def list_functions(t: ListT) -> tuple[list[str], list[str]]:
    m, ct, e = mangle(t), ctype(t), ctype(t.elem)
    protos = [
        f"static {ct} tt_new_{m}(int64_t cap);",
        f"static void tt_push_{m}({ct} *l, {e} v);",
        f"static {e} *tt_at_{m}({ct} *l, int64_t i, int line);",
        f"static {e} tt_pop_{m}({ct} *l, int line);",
        f"static void tt_drop_{m}({ct} *l);",
        f"static {ct} tt_copy_{m}({ct} *l);",
    ]
    elem_drop = "" if is_copy(t.elem) else f"for (int64_t i = 0; i < l->len; i++) {drop(t.elem, '&l->data[i]')} "
    if is_copy(t.elem):
        copy = f"if (l->len) memcpy(r.data, l->data, sizeof({e}) * (size_t)l->len);"
    else:
        copy = f"for (int64_t i = 0; i < l->len; i++) r.data[i] = tt_copy_{mangle(t.elem)}(&l->data[i]);"
    defs = [
        f"static {ct} tt_new_{m}(int64_t cap) {{ {ct} l; l.len = 0; l.cap = cap; "
        f"l.data = cap ? tt_alloc(sizeof({e}) * (size_t)cap) : NULL; return l; }}",
        f"static void tt_push_{m}({ct} *l, {e} v) {{ if (l->len == l->cap) {{ l->cap = l->cap ? l->cap * 2 : 4; "
        f"l->data = tt_realloc(l->data, sizeof({e}) * (size_t)l->cap); }} l->data[l->len++] = v; }}",
        f"static {e} *tt_at_{m}({ct} *l, int64_t i, int line) {{ if (i < 0) i += l->len; "
        f'if ((uint64_t)i >= (uint64_t)l->len) tt_panic("list index out of range", line); return &l->data[i]; }}',
        f"static {e} tt_pop_{m}({ct} *l, int line) {{ "
        f'if (l->len == 0) tt_panic("pop from empty list", line); return l->data[--l->len]; }}',
        f"static void tt_drop_{m}({ct} *l) {{ {elem_drop}tt_free(l->data); l->data = NULL; l->len = 0; l->cap = 0; }}",
        f"static {ct} tt_copy_{m}({ct} *l) {{ {ct} r = tt_new_{m}(l->len); {copy} r.len = l->len; return r; }}",
    ]
    if printable(t):
        protos.append(f"static void tt_repr_{m}({ct} *l);")
        el = t.elem
        if isinstance(el, ListT):
            item = f"tt_repr_{mangle(el)}(&l->data[i]);"
        elif el == STR:
            item = "tt_repr_str(&l->data[i]);"
        else:
            item = f"tt_print_{el.name}(l->data[i]);"
        defs.append(
            f"static void tt_repr_{m}({ct} *l) {{ putchar('['); for (int64_t i = 0; i < l->len; i++) "
            f"{{ if (i) fputs(\", \", stdout); {item} }} putchar(']'); }}"
        )
    return protos, defs


def collect_lists(prog: Program) -> list[ListT]:
    seen: dict[ListT, None] = {}

    def add(t: Type) -> None:
        if isinstance(t, ListT) and t not in seen:
            add(t.elem)
            seen[t] = None

    for t in prog.types.values():
        add(t)
    for c in prog.classes.values():
        for t in c.fields.values():
            add(t)
    for f in prog.funcs.values():
        add(f.ret)
        for v in f.vars.values():
            add(v.type)
    return list(seen)


def generate(prog: Program) -> str:
    out = [files("typethon").joinpath("runtime.h").read_text()]
    lists = collect_lists(prog)
    classes = [prog.classes[name] for name in prog.class_order]
    for c in classes:
        out.append(f"typedef struct tt_C_{c.name} tt_C_{c.name};")
    for t in lists:
        out.append(f"typedef struct {ctype(t)} {ctype(t)};")
    for t in lists:
        out.append(f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};")
    for c in classes:
        fields = " ".join(f"{ctype(ft)} f_{fn};" for fn, ft in c.fields.items()) or "char unused;"
        out.append(f"struct tt_C_{c.name} {{ {fields} }};")
    defs: list[str] = []
    for c in classes:
        ct = f"tt_C_{c.name}"
        moved = [(fn, ft) for fn, ft in c.fields.items() if not is_copy(ft)]
        out.append(f"static void tt_drop_C_{c.name}({ct} *p);")
        out.append(f"static {ct} tt_copy_C_{c.name}({ct} *p);")
        drops = " ".join(drop(ft, f"&p->f_{fn}") for fn, ft in moved)
        copies = " ".join(f"r.f_{fn} = tt_copy_{mangle(ft)}(&p->f_{fn});" for fn, ft in moved)
        defs.append(f"static void tt_drop_C_{c.name}({ct} *p) {{ (void)p; {drops} }}")
        defs.append(f"static {ct} tt_copy_C_{c.name}({ct} *p) {{ {ct} r = *p; {copies} return r; }}")
    for t in lists:
        protos, list_defs = list_functions(t)
        out += protos
        defs += list_defs
    gens = [FuncGen(prog, f) for f in prog.funcs.values()]
    out += [g.prototype() for g in gens]
    out += defs
    out += [g.run() for g in gens]
    out.append("int main(void) {\n    tt_fn_main();\n    tt_check_allocs();\n    return 0;\n}")
    return "\n".join(out) + "\n"

import sys
from importlib.resources import files

from typethon.borrowck import defined
from typethon.callee import STR_PREDICATES
from typethon.dataflow import solve, states_before
from typethon.format_spec import FLOAT_TYPES, parse
from typethon.mir import (
    Aggregate,
    Assert,
    BinaryOp,
    Body,
    Call,
    Constant,
    Deref,
    Drop,
    Goto,
    Index,
    Len,
    Local,
    MissingReturn,
    Move,
    Operand,
    Place,
    Ref,
    Return,
    Statement,
    SwitchInt,
    Terminator,
    UnaryOp,
    Unreachable,
    Use,
    project_type,
)
from typethon.program import Program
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
    OptT,
    Prim,
    TupleT,
    Type,
    embedded,
    is_copy,
    printable,
)
from typethon.unicode import definitions

C_PRIMS = {INT: "int64_t", FLOAT: "double", BOOL: "bool"}
SYMBOLS = {
    "Add": "+",
    "Sub": "-",
    "Mult": "*",
    "Eq": "==",
    "NotEq": "!=",
    "Lt": "<",
    "LtE": "<=",
    "Gt": ">",
    "GtE": ">=",
    "BitAnd": "&",
    "BitOr": "|",
    "BitXor": "^",
}
UNARY = {"Not": "!", "USub": "-", "UAdd": "", "Invert": "~"}
MIXED_TESTS = {
    "Eq": "({0} == 0)",
    "NotEq": "({0} != 0)",
    "Lt": "({0} == -1)",
    "LtE": "({0} < 1)",
    "Gt": "({0} == 1)",
    "GtE": "((unsigned)({0}) <= 1u)",
}
METHODS = {
    "append": "tt_push_{m}({0}, {1})",
    "pop": "tt_pop_{m}({0}, {line})",
    "pop_at": "tt_pop_at_{m}({0}, {1}, {line})",
    "insert": "tt_insert_{m}({0}, {1}, {2})",
    "copy": "tt_copy_{m}({0})",
    "get": "tt_get_{m}({0}, {1}, {2})",
    "dict_pop": "tt_dpop_{m}({0}, {1}, {line})",
    "split": "tt_str_split({0})",
    "split_sep": "tt_str_split_sep({0}, {1}, {line})",
    "join": "tt_str_join({0}, ({1})->data, ({1})->len)",
    "strip": "tt_str_strip({0}, NULL, 3)",
    "lstrip": "tt_str_strip({0}, NULL, 1)",
    "rstrip": "tt_str_strip({0}, NULL, 2)",
    "strip_chars": "tt_str_strip({0}, {1}, 3)",
    "startswith": "tt_str_startswith({0}, {1})",
    "endswith": "tt_str_endswith({0}, {1})",
    "find": "tt_str_find({0}, {1})",
    "count": "tt_str_count({0}, {1})",
    "replace": "tt_str_replace({0}, {1}, {2})",
    "reverse": "tt_reverse_{m}({0})",
    "sort": "tt_sort_{m}({0}, false)",
    "sort_desc": "tt_sort_{m}({0}, true)",
    **{name: f"tt_str_{name}({{0}})" for name in STR_PREDICATES},
    "lstrip_chars": "tt_str_strip({0}, {1}, 1)",
    "rstrip_chars": "tt_str_strip({0}, {1}, 2)",
}
BUILTINS = {
    "concat": "tt_concat_{m}({0}, {1})",
    "extend": "tt_extend_{m}({0}, {1})",
    "range_len": "tt_range_len({0}, {1}, {2})",
    "range_at": "tt_range_at({0}, {1}, {2})",
    "str_push": "tt_str_push({0}, {1})",
    "deepcopy": "tt_copy_{m}({0})",
    "dict_set": "tt_set_{m}({0}, {1}, {2})",
    "dict_index": "tt_index_{m}({0}, {1}, {line})",
    "repeat": "tt_repeat_{m}({0}, {1}, {line})",
    "any": "({0})",
    "all": "({0})",
    "any_of": "tt_any_{m}({0})",
    "all_of": "tt_all_{m}({0})",
    "max_of": "tt_max_{m}({0}, {line})",
    "min_of": "tt_min_{m}({0}, {line})",
    "dict_In": "tt_has_{m}({0}, {1})",
    "dict_NotIn": "(!tt_has_{m}({0}, {1}))",
    "list_In": "tt_in_{m}({0}, {1})",
    "list_NotIn": "(!tt_in_{m}({0}, {1}))",
    "str_In": "(tt_str_find_from({0}, {1}, 0) >= 0)",
    "str_NotIn": "(tt_str_find_from({0}, {1}, 0) < 0)",
    "str_index": "tt_str_index({0}, {1}, {line})",
    "str_slice": "tt_str_slice({0}, {1}, {2})",
    "str_next": "tt_str_next({0}, {1})",
    "list_swap": "tt_swap_{m}({0}, {1}, {2}, {line})",
    "str_Eq": "tt_str_eq({0}, {1})",
    "str_NotEq": "(!tt_str_eq({0}, {1}))",
    **{f"str_{op}": f"(tt_str_cmp({{0}}, {{1}}) {SYMBOLS[op]} 0)" for op in ("Lt", "LtE", "Gt", "GtE")},
}

STR_LIST_PROTOS = [
    "static tt_L_str tt_str_split(tt_str *s);",
    "static tt_L_str tt_str_split_sep(tt_str *s, tt_str *sep, int line);",
]
STR_LIST_DEFS = [
    "static tt_L_str tt_str_split(tt_str *s) { tt_L_str r = tt_new_L_str(0); int64_t i = 0; tt_str w; "
    "while (tt_str_split_next(s, &i, &w)) tt_push_L_str(&r, w); return r; }",
    "static tt_L_str tt_str_split_sep(tt_str *s, tt_str *sep, int line) { "
    'if (sep->len == 0) tt_panic("empty separator", line); tt_L_str r = tt_new_L_str(0); int64_t i = 0; '
    "for (int64_t k; (k = tt_str_find_from(s, sep, i)) >= 0; i = k + sep->len) "
    "tt_push_L_str(&r, tt_str_new(s->ptr + i, k - i)); "
    "tt_push_L_str(&r, tt_str_new(s->ptr + i, s->len - i)); return r; }",
]


def mangle(t: Type) -> str:
    if isinstance(t, ListT):
        return "L_" + mangle(t.elem)
    if isinstance(t, DictT):
        return f"D_{mangle(t.key)}_{mangle(t.value)}"
    if isinstance(t, ClassT):
        return "C_" + t.name
    if isinstance(t, OptT):
        return "O_" + mangle(t.inner)
    if isinstance(t, TupleT):
        return "T" + "".join(f"{len(m)}{m}" for m in map(mangle, t.elems))
    return t.name


def ctype(t: Type) -> str:
    return C_PRIMS.get(t) or "tt_" + mangle(t)


def drop(t: Type, ptr: str) -> str:
    return f"tt_drop_{mangle(t)}({ptr});"


def c_string(s: str) -> tuple[str, int]:
    data = s.encode()
    body = "".join(chr(c) if 32 <= c < 127 and chr(c) not in '"\\?' else f"\\{c:03o}" for c in data)
    return f'"{body}"', len(data)


def constant(v: object) -> str:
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


def mixed(op: str, left_type: Type, left: str, right: str, line: int) -> str:
    if op in MIXED_TESTS:
        cmp = f"tt_cmp_if({left}, {right})" if left_type == INT else f"tt_cmp_fi({left}, {right})"
        return MIXED_TESTS[op].format(cmp)
    if left_type == INT:
        return binop(op, FLOAT, f"((double)({left}))", right, line)
    return binop(op, FLOAT, left, f"((double)({right}))", line)


CHECKED = {"Add": "add", "Sub": "sub", "Mult": "mul", "LShift": "lshift", "RShift": "rshift"}


def binop(op: str, t: Type, left: str, right: str, line: int) -> str:
    if op == "Div":
        if t == INT:
            return f"tt_true_div({left}, {right})"
        return f"({left} / {right})"
    if op == "FloorDiv":
        return f"tt_floordiv({left}, {right}, {line})" if t == INT else f"tt_ffloordiv({left}, {right})"
    if op == "Mod":
        return f"tt_mod({left}, {right}, {line})" if t == INT else f"tt_fmod({left}, {right})"
    if t == INT and op in CHECKED:
        return f"tt_{CHECKED[op]}({left}, {right}, {line})"
    return f"({left} {SYMBOLS[op]} {right})"


def convert(name: str, types: list[Type], args: list[str], line: int) -> str:
    if name in ("min", "max"):
        t = types[0]
        assert isinstance(t, Prim)
        return f"tt_{name}_{t.name}({args[0]}, {args[1]})"
    (v,) = args
    (at,) = types
    assert isinstance(at, Prim)
    if name == "str":
        return f"tt_copy_str({v})" if at == STR else f"tt_str_from_{at.name}({v})"
    if name == "abs":
        return f"tt_abs_int({v}, {line})" if at == INT else f"fabs({v})"
    if name == "int" and at == STR:
        return f"tt_str_to_int({v}, {line})"
    if name == "int":
        return f"tt_float_to_int({v}, {line})" if at == FLOAT else f"((int64_t)({v}))"
    return v if at == FLOAT else f"((double)({v}))"


def c_function(name: str) -> str:
    owner, _, method = name.rpartition(".")
    return f"tt_m{len(owner)}_{owner}_{method}" if owner else f"tt_fn_{name}"


def print_call(t: Type, v: str) -> str:
    ptr = "&" + v if is_copy(t) else v
    if isinstance(t, OptT):
        return f"tt_print_{mangle(t)}({ptr});"
    if isinstance(t, ListT | DictT | TupleT):
        return f"tt_repr_{mangle(t)}({ptr});"
    assert isinstance(t, Prim)
    return f"tt_print_{t.name}({v});"


def repr_item(t: Type, ptr: str) -> str:
    if isinstance(t, ListT | DictT | OptT | TupleT):
        return f"tt_repr_{mangle(t)}({ptr});"
    if t == STR:
        return f"tt_repr_str({ptr});"
    assert isinstance(t, Prim)
    return f"tt_print_{t.name}(*{ptr});"


class Unassigned:
    backward = False

    def __init__(self, tracked: frozenset[Local]) -> None:
        self.tracked = tracked

    def bottom(self) -> frozenset[Local]:
        return frozenset()

    def boundary(self) -> frozenset[Local]:
        return self.tracked

    def join(self, a: frozenset[Local], b: frozenset[Local]) -> frozenset[Local]:
        return a | b

    def transfer(self, state: frozenset[Local], stmt: Statement | Terminator) -> frozenset[Local]:
        local = defined(stmt)
        return state - {local} if local is not None and local in state else state

    def statement(self, state: frozenset[Local], stmt: Statement) -> frozenset[Local]:
        return self.transfer(state, stmt)

    def terminator(self, state: frozenset[Local], term: Terminator) -> frozenset[Local]:
        return self.transfer(state, term)


def zeroed(body: Body) -> set[Local]:
    dropped = frozenset(s.place.local for block in body.blocks for s in block.statements if isinstance(s, Drop))
    analysis = Unassigned(dropped)
    entry = solve(body, analysis)
    out: set[Local] = set()
    for b, block in enumerate(body.blocks):
        states = states_before(body, analysis, entry, b)
        out |= {
            s.place.local
            for s, st in zip(block.statements, states, strict=False)
            if isinstance(s, Drop) and s.place.local in st
        }
    return out


class FuncEmitter:
    def __init__(self, prog: Program, body: Body) -> None:
        self.prog = prog
        self.body = body
        self.fields = prog.fields()
        self.unicode: set[str] = set()
        self.lines: list[str] = []
        self.moved: list[tuple[str, Type]] = []

    def local_type(self, local: int) -> str:
        decl = self.body.locals[local]
        return ctype(decl.ty) + (" *" if decl.ref else "")

    def prototype(self) -> str:
        body = self.body
        ret = "void" if body.ret == NONE else ctype(body.ret)
        params = ", ".join(f"{self.local_type(i)} _{i}" for i in range(1, body.arg_count + 1)) or "void"
        return f"static {ret} {c_function(body.name)}({params})"

    def run(self) -> str:
        head = [self.prototype() + " {"]
        zero = zeroed(self.body)
        for i, decl in enumerate(self.body.locals):
            if (i == 0 and decl.ty == NONE) or 1 <= i <= self.body.arg_count:
                continue
            head.append(f"    {self.local_type(i)} _{i}{' = {0}' if i in zero else ''};")
        for b, block in enumerate(self.body.blocks):
            self.lines.append(f"bb{b}:;")
            for stmt in block.statements:
                self.statement(stmt)
            self.terminator(block.terminator)
        return "\n".join(head + self.lines + ["}"])

    def emit(self, line: str) -> None:
        self.lines.append("    " + line)

    def place(self, p: Place) -> tuple[str, Type]:
        text = f"_{p.local}"
        ty = self.body.locals[p.local].ty
        for proj in p.projection:
            if isinstance(proj, Deref):
                text = f"(*{text})"
            elif isinstance(proj, Index):
                text = f"(*tt_at_{mangle(ty)}(&{text}, _{proj.local}, {proj.line}))"
            elif isinstance(ty, TupleT):
                text = f"{text}.f{proj.name}"
            elif isinstance(ty, ClassT):
                text = f"{text}.f_{proj.name}"
            else:
                text = f"{text}.{proj.name}"
            ty = project_type(ty, proj, self.fields)
        return text, ty

    def operand_type(self, op: Operand) -> Type:
        if isinstance(op, Constant):
            return op.ty
        return self.place(op.place)[1]

    def operand(self, op: Operand) -> str:
        if isinstance(op, Constant):
            return constant(op.value)
        text, ty = self.place(op.place)
        if isinstance(op, Move) and not is_copy(ty):
            self.moved.append((text, ty))
        return text

    def store(self, dest: str, ct: str, value: str) -> None:
        if not self.moved:
            self.emit(f"{dest} = {value};")
            return
        zeros = " ".join(f"{text} = ({ctype(t)}){{0}};" for text, t in self.moved)
        self.moved = []
        self.emit(f"{{ {ct} tt_v = {value}; {zeros} {dest} = tt_v; }}")

    def statement(self, stmt: Statement) -> None:
        if isinstance(stmt, Drop):
            text, ty = self.place(stmt.place)
            self.emit(drop(ty, "&" + text))
            return
        dest, ty = self.place(stmt.place)
        rv = stmt.rvalue
        if isinstance(rv, Ref):
            self.emit(f"{dest} = &{self.place(rv.place)[0]};")
        elif isinstance(rv, Aggregate) and isinstance(rv.ty, ListT):
            self.list_literal(dest, rv.ty, rv.operands)
        elif isinstance(rv, Aggregate) and isinstance(rv.ty, DictT):
            self.dict_literal(dest, rv.ty, rv.operands)
        else:
            self.store(dest, ctype(ty), self.rvalue(rv))

    def unary(self, rv: UnaryOp) -> str:
        if rv.op == "USub" and self.operand_type(rv.operand) == INT:
            return f"tt_neg({self.operand(rv.operand)}, {rv.line})"
        return f"({UNARY[rv.op]}{self.operand(rv.operand)})"

    def rvalue(self, rv: Use | BinaryOp | UnaryOp | Aggregate | Len) -> str:
        if isinstance(rv, Use):
            return self.operand(rv.operand)
        if isinstance(rv, BinaryOp):
            t, right = self.operand_type(rv.left), self.operand_type(rv.right)
            if t != right:
                return mixed(rv.op, t, self.operand(rv.left), self.operand(rv.right), rv.line)
            return binop(rv.op, t, self.operand(rv.left), self.operand(rv.right), rv.line)
        if isinstance(rv, UnaryOp):
            return self.unary(rv)
        if isinstance(rv, Len):
            return f"{self.place(rv.place)[0]}.len"
        values = ", ".join(self.operand(op) for op in rv.operands) or "0"
        if isinstance(rv.ty, OptT) and rv.operands:
            values = "true, " + values
        return f"(({ctype(rv.ty)}){{{values}}})"

    def list_literal(self, dest: str, t: ListT, operands: tuple[Operand, ...]) -> None:
        m = mangle(t)
        pushes = " ".join(f"tt_push_{m}(&tt_v, {self.operand(op)});" for op in operands)
        zeros = " ".join(f"{text} = ({ctype(ty)}){{0}};" for text, ty in self.moved)
        self.moved = []
        self.emit(f"{{ {ctype(t)} tt_v = tt_new_{m}({len(operands)}); {pushes} {zeros} {dest} = tt_v; }}")

    def dict_literal(self, dest: str, t: DictT, operands: tuple[Operand, ...]) -> None:
        m = mangle(t)
        values = [self.operand(op) for op in operands]
        puts = " ".join(f"tt_put_{m}(&tt_v, {k}, {v});" for k, v in zip(values[::2], values[1::2], strict=True))
        zeros = " ".join(f"{text} = ({ctype(ty)}){{0}};" for text, ty in self.moved)
        self.moved = []
        self.emit(f"{{ {ctype(t)} tt_v = ({ctype(t)}){{0}}; {puts} {zeros} {dest} = tt_v; }}")

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Goto):
            self.emit(f"goto bb{term.target};")
        elif isinstance(term, SwitchInt):
            self.emit(f"if ({self.operand(term.discr)}) goto bb{term.then}; else goto bb{term.orelse};")
        elif isinstance(term, Assert):
            literal, _ = c_string(term.message)
            self.emit(f"if (!{self.operand(term.cond)}) tt_panic({literal}, {term.span[0]});")
            self.emit(f"goto bb{term.target};")
        elif isinstance(term, Call):
            self.call(term)
            self.emit(f"goto bb{term.target};")
        elif isinstance(term, Return):
            self.emit("return;" if self.body.ret == NONE else "return _0;")
        else:
            assert isinstance(term, MissingReturn | Unreachable)
            self.emit("__builtin_unreachable();")

    def call(self, term: Call) -> None:
        kind, name = term.callee
        types = [self.operand_type(op) for op in term.args]
        args = [self.operand(op) for op in term.args]
        if kind == "builtin" and name == "print":
            for i, (t, v) in enumerate(zip(types, args, strict=True)):
                if i:
                    self.emit("putchar(' ');")
                self.emit(print_call(t, v))
            self.emit("putchar('\\n');")
            return
        if kind == "builtin" and name == "swap":
            ct = ctype(types[0])
            self.emit(f"{{ {ct} tt_s = *{args[0]}; *{args[0]} = *{args[1]}; *{args[1]} = tt_s; }}")
            return
        if (kind == "method" and name in STR_PREDICATES) or (kind == "builtin" and name == "int" and types[0] == STR):
            self.unicode.add(name)
        value = self.call_value(kind, name, types, args, term.span[0])
        if term.destination is None:
            self.emit(f"{value};")
            self.store_moved()
            return
        dest, ty = self.place(term.destination)
        self.store(dest, ctype(ty), value)

    def store_moved(self) -> None:
        for text, t in self.moved:
            self.emit(f"{text} = ({ctype(t)}){{0}};")
        self.moved = []

    def call_value(self, kind: str, name: str, types: list[Type], args: list[str], line: int) -> str:
        if kind == "func":
            return f"{c_function(name)}({', '.join(args)})"
        if kind == "math":
            return f"{name}({args[0]})"
        if kind == "format":
            return format_value(name, types[0], args[0], line)
        template = (METHODS if kind == "method" else BUILTINS).get(name)
        if template is not None:
            return template.format(*args, m=mangle(types[0]), line=line)
        if name in SPECIAL:
            return special(name, types[0], args, line)
        return convert(name, types, args, line)


SPECIAL = {"len", "nonempty", "tuple_In", "tuple_NotIn", "sorted", "sorted_desc", "sum"}
EMPTY = "arg is an empty sequence" if sys.version_info < (3, 12) else "iterable argument is empty"
COMPENSATE = (
    "double t = s + x; if (fabs(s) >= fabs(x)) c += (s - t) + x; else c += (x - t) + s; s = t;"
    if sys.version_info >= (3, 12)
    else "s += x;"
)


def format_value(encoded: str, t: Type, arg: str, line: int) -> str:
    conv, text = encoded.split("|", 1)
    if not text:
        return convert("str", [t], [arg], line)
    kind = "str" if conv or t == STR else "float" if t == FLOAT else "int"
    spec = parse(text, kind)
    ty = f"'{spec.type}'" if spec.type else "0"
    sep = f"'{spec.group}'" if spec.group else "0"
    alt = "true" if spec.alt else "false"
    if kind == "str":
        body = f"tt_fmt_cut({convert('str', [t], [arg], line)}, {spec.prec})"
    elif kind == "int" and spec.type not in FLOAT_TYPES:
        body = f"tt_fmt_int({arg}, {ty}, '{spec.sign}', {alt}, {sep}, {line})"
    else:
        body = f"tt_fmt_float((double)({arg}), {ty}, {spec.prec}, '{spec.sign}', {alt}, {sep})"
    if spec.width == 0:
        return body
    fill, size = c_string(spec.fill)
    return f"tt_fmt_pad({body}, {fill}, {size}, '{spec.align}', {spec.width})"


def special(name: str, t: Type, args: list[str], line: int) -> str:
    if name in ("len", "nonempty"):
        return length(name, t, args[0])
    if name.startswith("tuple_"):
        return tuple_member(name, t, args)
    if name == "sum":
        return f"tt_sum_{mangle(t)}({args[0]}, {args[1] if len(args) > 1 else '0'}, {line})"
    desc = "true" if name == "sorted_desc" else "false"
    if isinstance(t, DictT):
        return f"tt_sorted_{mangle(ListT(t.key))}(&({args[0]})->keys, {desc})"
    return f"tt_sorted_{mangle(t)}({args[0]}, {desc})"


def tuple_member(name: str, t: Type, args: list[str]) -> str:
    assert isinstance(t, TupleT)
    tup, item = args
    field = f"({tup})." if is_copy(t) else f"({tup})->"
    tests = [
        f"({item} == {field}f{i})" if is_copy(e) else f"tt_str_eq({item}, &{field}f{i})" for i, e in enumerate(t.elems)
    ]
    found = " || ".join(tests)
    return f"({found})" if name == "tuple_In" else f"(!({found}))"


def length(name: str, t: Type, arg: str) -> str:
    if name == "nonempty":
        return f"(({arg})->{'keys.len' if isinstance(t, DictT) else 'len'} > 0)"
    if isinstance(t, DictT):
        return f"({arg})->keys.len"
    return f"tt_str_len({arg})" if t == STR else f"({arg})->len"


def reduce_functions(t: ListT) -> tuple[list[str], list[str]]:
    m, ct, e = mangle(t), ctype(t), ctype(t.elem)
    protos: list[str] = []
    defs: list[str] = []
    if t.elem == INT:
        protos.append(f"static int64_t tt_sum_{m}({ct} *l, int64_t s, int line);")
        defs.append(
            f"static int64_t tt_sum_{m}({ct} *l, int64_t s, int line) {{ "
            "for (int64_t i = 0; i < l->len; i++) s = tt_add(s, l->data[i], line); return s; }"
        )
    if t.elem == FLOAT:
        protos.append(f"static double tt_sum_{m}({ct} *l, double s, int line);")
        defs.append(
            f"static double tt_sum_{m}({ct} *l, double s, int line) {{ double c = 0.0; "
            "for (int64_t i = 0; i < l->len; i++) "
            f"{{ double x = l->data[i]; {COMPENSATE} }} if (c != 0.0 && isfinite(c)) s += c; return s; }}"
        )
    if t.elem == BOOL:
        for name, hit, found in (("any", "l->data[i]", "true"), ("all", "!l->data[i]", "false")):
            missing = "false" if found == "true" else "true"
            protos.append(f"static bool tt_{name}_{m}({ct} *l);")
            defs.append(
                f"static bool tt_{name}_{m}({ct} *l) {{ for (int64_t i = 0; i < l->len; i++) "
                f"if ({hit}) return {found}; return {missing}; }}"
            )
    if t.elem in (INT, FLOAT, STR):
        for name, op in (("max", ">"), ("min", "<")):
            better = (
                f"tt_str_cmp(&l->data[i], &l->data[best]) {op} 0" if t.elem == STR else f"l->data[i] {op} l->data[best]"
            )
            result = "tt_copy_str(&l->data[best])" if t.elem == STR else "l->data[best]"
            protos.append(f"static {e} tt_{name}_{m}({ct} *l, int line);")
            defs.append(
                f'static {e} tt_{name}_{m}({ct} *l, int line) {{ if (l->len == 0) tt_panic("{name}() {EMPTY}", line); '
                f"int64_t best = 0; for (int64_t i = 1; i < l->len; i++) if ({better}) best = i; return {result}; }}"
            )
    return protos, defs


def list_functions(t: ListT) -> tuple[list[str], list[str]]:
    m, ct, e = mangle(t), ctype(t), ctype(t.elem)
    protos = [
        f"static {ct} tt_new_{m}(int64_t cap);",
        f"static void tt_push_{m}({ct} *l, {e} v);",
        f"static {e} *tt_at_{m}({ct} *l, int64_t i, int line);",
        f"static {e} tt_pop_{m}({ct} *l, int line);",
        f"static {e} tt_pop_at_{m}({ct} *l, int64_t i, int line);",
        f"static void tt_insert_{m}({ct} *l, int64_t i, {e} v);",
        f"static void tt_swap_{m}({ct} *l, int64_t i, int64_t j, int line);",
        f"static void tt_drop_{m}({ct} *l);",
        f"static {ct} tt_copy_{m}({ct} *l);",
        f"static void tt_reverse_{m}({ct} *l);",
        f"static {ct} tt_repeat_{m}({ct} *l, int64_t n, int line);",
        f"static void tt_extend_{m}({ct} *l, {ct} *r);",
        f"static {ct} tt_concat_{m}({ct} *a, {ct} *b);",
    ]
    copy_from = "r->data[i]" if is_copy(t.elem) else f"tt_copy_{mangle(t.elem)}(&r->data[i])"
    item_copy = "l->data[i]" if is_copy(t.elem) else f"tt_copy_{mangle(t.elem)}(&l->data[i])"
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
        f"static {e} tt_pop_at_{m}({ct} *l, int64_t i, int line) {{ if (i < 0) i += l->len; "
        f'if ((uint64_t)i >= (uint64_t)l->len) tt_panic("pop index out of range", line); {e} v = l->data[i]; '
        f"memmove(&l->data[i], &l->data[i + 1], sizeof({e}) * (size_t)(l->len - i - 1)); l->len--; return v; }}",
        f"static void tt_insert_{m}({ct} *l, int64_t i, {e} v) {{ if (i < 0) {{ i += l->len; if (i < 0) i = 0; }} "
        f"if (i > l->len) i = l->len; tt_push_{m}(l, v); "
        f"memmove(&l->data[i + 1], &l->data[i], sizeof({e}) * (size_t)(l->len - 1 - i)); l->data[i] = v; }}",
        f"static void tt_swap_{m}({ct} *l, int64_t i, int64_t j, int line) {{ {e} *a = tt_at_{m}(l, i, line); "
        f"{e} *b = tt_at_{m}(l, j, line); {e} t = *a; *a = *b; *b = t; }}",
        f"static void tt_drop_{m}({ct} *l) {{ {elem_drop}tt_free(l->data); l->data = NULL; l->len = 0; l->cap = 0; }}",
        f"static {ct} tt_copy_{m}({ct} *l) {{ {ct} r = tt_new_{m}(l->len); {copy} r.len = l->len; return r; }}",
        f"static void tt_reverse_{m}({ct} *l) {{ for (int64_t i = 0, j = l->len - 1; i < j; i++, j--) "
        f"{{ {e} t = l->data[i]; l->data[i] = l->data[j]; l->data[j] = t; }} }}",
        f"static {ct} tt_repeat_{m}({ct} *l, int64_t n, int line) {{ int64_t k = n > 0 ? n : 0; "
        f'if (k && l->len > INT64_MAX / (int64_t)sizeof({e}) / k) tt_panic("out of memory", line); '
        f"{ct} r = tt_new_{m}(l->len * k); for (int64_t c = 0; c < k; c++) "
        f"for (int64_t i = 0; i < l->len; i++) tt_push_{m}(&r, {item_copy}); return r; }}",
        f"static void tt_extend_{m}({ct} *l, {ct} *r) {{ int64_t n = r->len; "
        f"for (int64_t i = 0; i < n; i++) tt_push_{m}(l, {copy_from}); }}",
        f"static {ct} tt_concat_{m}({ct} *a, {ct} *b) {{ {ct} r = tt_new_{m}(a->len + b->len); "
        f"tt_extend_{m}(&r, a); tt_extend_{m}(&r, b); return r; }}",
    ]
    if t.elem in KEYS:
        protos += [f"static void tt_sort_{m}({ct} *l, bool desc);", f"static {ct} tt_sorted_{m}({ct} *l, bool desc);"]
        order = (
            "tt_str_cmp((tt_str *)a, (tt_str *)b)"
            if t.elem == STR
            else f"(*({e} *)a > *({e} *)b) - (*({e} *)a < *({e} *)b)"
        )
        defs += [
            f"static int tt_cmp_{m}(const void *a, const void *b) {{ return {order}; }}",
            f"static void tt_sort_{m}({ct} *l, bool desc) {{ if (l->len > 1) "
            f"qsort(l->data, (size_t)l->len, sizeof({e}), tt_cmp_{m}); if (desc) tt_reverse_{m}(l); }}",
            f"static {ct} tt_sorted_{m}({ct} *l, bool desc) {{ {ct} r = tt_copy_{m}(l); "
            f"tt_sort_{m}(&r, desc); return r; }}",
        ]
        key, item = (f"{e} v", "&v") if is_copy(t.elem) else (f"{e} *v", "v")
        protos.append(f"static bool tt_in_{m}({ct} *l, {key});")
        defs.append(
            f"static bool tt_in_{m}({ct} *l, {key}) {{ for (int64_t i = 0; i < l->len; i++) "
            f"if (tt_eq_{mangle(t.elem)}(&l->data[i], {item})) return true; return false; }}"
        )
    reduce_protos, reduce_defs = reduce_functions(t)
    protos += reduce_protos
    defs += reduce_defs
    if t == ListT(STR):
        protos += STR_LIST_PROTOS
        defs += STR_LIST_DEFS
    if printable(t):
        protos.append(f"static void tt_repr_{m}({ct} *l);")
        item = repr_item(t.elem, "&l->data[i]")
        defs.append(
            f"static void tt_repr_{m}({ct} *l) {{ putchar('['); for (int64_t i = 0; i < l->len; i++) "
            f"{{ if (i) fputs(\", \", stdout); {item} }} putchar(']'); }}"
        )
    return protos, defs


def contained(t: Type) -> list[Type]:
    if isinstance(t, ListT):
        return [t.elem]
    if isinstance(t, DictT):
        return [ListT(t.key), ListT(t.value)]
    return embedded(t)


def collect_containers(prog: Program, bodies: list[Body]) -> tuple[list[ListT], list[DictT], list[OptT], list[TupleT]]:
    seen: dict[Type, None] = {}

    def add(t: Type) -> None:
        if t in seen:
            return
        for inner in contained(t):
            add(inner)
        seen[t] = None

    for c in prog.classes.values():
        for t in c.fields.values():
            add(t)
    for body in bodies:
        for decl in body.locals:
            add(decl.ty)
    return (
        [t for t in seen if isinstance(t, ListT)],
        [t for t in seen if isinstance(t, DictT)],
        [t for t in seen if isinstance(t, OptT)],
        [t for t in seen if isinstance(t, TupleT)],
    )


def tuple_functions(t: TupleT) -> tuple[list[str], list[str]]:
    m, ct = mangle(t), ctype(t)
    owned = [(i, e) for i, e in enumerate(t.elems) if not is_copy(e)]
    protos: list[str] = []
    defs: list[str] = []
    if owned:
        drops = " ".join(drop(e, f"&p->f{i}") for i, e in owned)
        copies = " ".join(f"r.f{i} = tt_copy_{mangle(e)}(&p->f{i});" for i, e in owned)
        protos += [f"static void tt_drop_{m}({ct} *p);", f"static {ct} tt_copy_{m}({ct} *p);"]
        defs += [
            f"static void tt_drop_{m}({ct} *p) {{ {drops} }}",
            f"static {ct} tt_copy_{m}({ct} *p) {{ {ct} r = *p; {copies} return r; }}",
        ]
    if printable(t):
        items = ' fputs(", ", stdout); '.join(repr_item(e, f"&p->f{i}") for i, e in enumerate(t.elems))
        tail = 'fputs(",)", stdout);' if len(t.elems) == 1 else "putchar(')');"
        protos.append(f"static void tt_repr_{m}({ct} *p);")
        defs.append(f"static void tt_repr_{m}({ct} *p) {{ putchar('('); {items} {tail} }}")
    return protos, defs


def struct_order(prog: Program, roots: list[Type]) -> list[Type]:
    order: list[Type] = []
    seen: set[Type] = set()

    def visit(t: Type) -> None:
        if not isinstance(t, ClassT | DictT | OptT | TupleT) or t in seen:
            return
        seen.add(t)
        for dep in prog.classes[t.name].fields.values() if isinstance(t, ClassT) else embedded(t):
            visit(dep)
        order.append(t)

    for t in roots:
        visit(t)
    return order


def struct_def(prog: Program, t: Type) -> str:
    if isinstance(t, ClassT):
        fields = " ".join(f"{ctype(ft)} f_{fn};" for fn, ft in prog.classes[t.name].fields.items())
        return f"struct {ctype(t)} {{ {fields or 'char unused;'} }};"
    if isinstance(t, DictT):
        return (
            f"struct {ctype(t)} {{ {ctype(ListT(t.key))} keys; {ctype(ListT(t.value))} vals; int64_t *slots; "
            "int64_t nslots; };"
        )
    if isinstance(t, OptT):
        return f"struct {ctype(t)} {{ bool has; {ctype(t.inner)} val; }};"
    assert isinstance(t, TupleT)
    fields = " ".join(f"{ctype(e)} f{i};" for i, e in enumerate(t.elems))
    return f"struct {ctype(t)} {{ {fields} }};"


def opt_functions(t: OptT) -> tuple[list[str], list[str]]:
    m, ct = mangle(t), ctype(t)
    arg = f"{ct} *o"
    protos: list[str] = []
    defs: list[str] = []
    if not is_copy(t):
        protos += [f"static void tt_drop_{m}({arg});", f"static {ct} tt_copy_{m}({arg});"]
        defs += [
            f"static void tt_drop_{m}({arg}) {{ if (o->has) {drop(t.inner, '&o->val')} o->has = false; }}",
            f"static {ct} tt_copy_{m}({arg}) {{ {ct} r = *o; "
            f"if (o->has) r.val = tt_copy_{mangle(t.inner)}(&o->val); return r; }}",
        ]
    if printable(t):
        inner = t.inner
        shown = f"tt_print_{inner.name}(o->val);" if isinstance(inner, Prim) and inner != STR else ""
        shown = shown or ("tt_print_str(&o->val);" if inner == STR else repr_item(inner, "&o->val"))
        protos += [f"static void tt_print_{m}({arg});", f"static void tt_repr_{m}({arg});"]
        defs += [
            f'static void tt_print_{m}({arg}) {{ if (!o->has) fputs("None", stdout); else {{ {shown} }} }}',
            f'static void tt_repr_{m}({arg}) {{ if (!o->has) fputs("None", stdout); '
            f"else {{ {repr_item(inner, '&o->val')} }} }}",
        ]
    return protos, defs


def dict_functions(t: DictT) -> tuple[list[str], list[str]]:
    m, ct, k, v = mangle(t), ctype(t), ctype(t.key), ctype(t.value)
    km, lk, lv = t.key.name if isinstance(t.key, Prim) else "", mangle(ListT(t.key)), mangle(ListT(t.value))
    karg, kptr = (f"{k} k", "&k") if is_copy(t.key) else (f"{k} *k", "k")
    owned_key = "k" if is_copy(t.key) else "tt_copy_str(k)"
    drop_value = "" if is_copy(t.value) else drop(t.value, "&d->vals.data[e]")
    drop_key = "" if is_copy(t.key) else drop(t.key, "&d->keys.data[e]")
    drop_owned_key = "" if is_copy(t.key) else drop(t.key, "&k")
    protos = [
        f"static void tt_slot_{m}({ct} *d, int64_t e);",
        f"static void tt_reindex_{m}({ct} *d);",
        f"static int64_t tt_find_{m}({ct} *d, {k} *k);",
        f"static void tt_put_{m}({ct} *d, {k} k, {v} v);",
        f"static void tt_set_{m}({ct} *d, {karg}, {v} v);",
        f"static int64_t tt_index_{m}({ct} *d, {karg}, int line);",
        f"static bool tt_has_{m}({ct} *d, {karg});",
        f"static {v} tt_dpop_{m}({ct} *d, {karg}, int line);",
        f"static void tt_drop_{m}({ct} *d);",
        f"static {ct} tt_copy_{m}({ct} *d);",
    ]
    defs = [
        f"static void tt_slot_{m}({ct} *d, int64_t e) {{ uint64_t mask = (uint64_t)d->nslots - 1; "
        f"uint64_t h = tt_hash_{km}(&d->keys.data[e]) & mask; while (d->slots[h] >= 0) h = (h + 1) & mask; "
        f"d->slots[h] = e; }}",
        f"static void tt_reindex_{m}({ct} *d) {{ int64_t n = 8; while (n < d->keys.len * 2 + 2) n *= 2; "
        f"tt_free(d->slots); d->slots = tt_new_slots(n); d->nslots = n; "
        f"for (int64_t e = 0; e < d->keys.len; e++) tt_slot_{m}(d, e); }}",
        f"static int64_t tt_find_{m}({ct} *d, {k} *k) {{ if (!d->nslots) return -1; "
        f"uint64_t mask = (uint64_t)d->nslots - 1; for (uint64_t h = tt_hash_{km}(k) & mask;; h = (h + 1) & mask) "
        f"{{ int64_t e = d->slots[h]; if (e < 0) return -1; if (tt_eq_{km}(&d->keys.data[e], k)) return e; }} }}",
        f"static void tt_put_{m}({ct} *d, {k} k, {v} v) {{ int64_t e = tt_find_{m}(d, &k); "
        f"if (e >= 0) {{ {drop_owned_key} {drop_value} d->vals.data[e] = v; return; }} "
        f"tt_push_{lk}(&d->keys, k); tt_push_{lv}(&d->vals, v); "
        f"if (d->keys.len * 2 + 2 > d->nslots) tt_reindex_{m}(d); else tt_slot_{m}(d, d->keys.len - 1); }}",
        f"static void tt_set_{m}({ct} *d, {karg}, {v} v) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f"if (e >= 0) {{ {drop_value} d->vals.data[e] = v; return; }} tt_put_{m}(d, {owned_key}, v); }}",
        f"static int64_t tt_index_{m}({ct} *d, {karg}, int line) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f'if (e < 0) tt_panic("key not found in dict", line); return e; }}',
        f"static bool tt_has_{m}({ct} *d, {karg}) {{ return tt_find_{m}(d, {kptr}) >= 0; }}",
        f"static {v} tt_dpop_{m}({ct} *d, {karg}, int line) {{ int64_t e = tt_index_{m}(d, k, line); "
        f"{v} r = d->vals.data[e]; {drop_key} int64_t rest = d->keys.len - e - 1; "
        f"memmove(&d->keys.data[e], &d->keys.data[e + 1], sizeof({k}) * (size_t)rest); "
        f"memmove(&d->vals.data[e], &d->vals.data[e + 1], sizeof({v}) * (size_t)rest); "
        f"d->keys.len--; d->vals.len--; tt_reindex_{m}(d); return r; }}",
        f"static void tt_drop_{m}({ct} *d) {{ tt_drop_{lk}(&d->keys); tt_drop_{lv}(&d->vals); "
        f"tt_free(d->slots); d->slots = NULL; d->nslots = 0; }}",
        f"static {ct} tt_copy_{m}({ct} *d) {{ {ct} r; r.keys = tt_copy_{lk}(&d->keys); "
        f"r.vals = tt_copy_{lv}(&d->vals); r.slots = NULL; r.nslots = 0; "
        f"if (d->nslots) tt_reindex_{m}(&r); return r; }}",
    ]
    if is_copy(t.value):
        protos.append(f"static {v} tt_get_{m}({ct} *d, {karg}, {v} dflt);")
        defs.append(
            f"static {v} tt_get_{m}({ct} *d, {karg}, {v} dflt) {{ int64_t e = tt_find_{m}(d, {kptr}); "
            f"return e < 0 ? dflt : d->vals.data[e]; }}"
        )
    if printable(t):
        protos.append(f"static void tt_repr_{m}({ct} *d);")
        defs.append(
            f"static void tt_repr_{m}({ct} *d) {{ putchar('{{'); for (int64_t i = 0; i < d->keys.len; i++) "
            f'{{ if (i) fputs(", ", stdout); {repr_item(t.key, "&d->keys.data[i]")} fputs(": ", stdout); '
            f"{repr_item(t.value, '&d->vals.data[i]')} }} putchar('}}'); }}"
        )
    return protos, defs


def class_functions(prog: Program) -> tuple[list[str], list[str]]:
    protos: list[str] = []
    defs: list[str] = []
    for name in prog.class_order:
        c = prog.classes[name]
        ct = f"tt_C_{name}"
        owned = [(fn, ft) for fn, ft in c.fields.items() if not is_copy(ft)]
        protos.append(f"static void tt_drop_C_{name}({ct} *p);")
        protos.append(f"static {ct} tt_copy_C_{name}({ct} *p);")
        drops = " ".join(drop(ft, f"&p->f_{fn}") for fn, ft in owned)
        copies = " ".join(f"r.f_{fn} = tt_copy_{mangle(ft)}(&p->f_{fn});" for fn, ft in owned)
        defs.append(f"static void tt_drop_C_{name}({ct} *p) {{ (void)p; {drops} }}")
        defs.append(f"static {ct} tt_copy_C_{name}({ct} *p) {{ {ct} r = *p; {copies} return r; }}")
    return protos, defs


def generate(prog: Program, bodies: list[Body]) -> str:
    out = [files("typethon").joinpath("runtime.h").read_text()]
    lists, dicts, opts, tuples = collect_containers(prog, bodies)
    values = struct_order(prog, [*(ClassT(name) for name in prog.class_order), *dicts, *opts, *tuples])
    out += [f"typedef struct {ctype(t)} {ctype(t)};" for t in [*lists, *values]]
    out += [f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};" for t in lists]
    out += [struct_def(prog, t) for t in values]
    protos, defs = class_functions(prog)
    for t in lists:
        list_protos, list_defs = list_functions(t)
        protos += list_protos
        defs += list_defs
    for t in dicts:
        dict_protos, dict_defs = dict_functions(t)
        protos += dict_protos
        defs += dict_defs
    for t in opts:
        opt_protos, opt_defs = opt_functions(t)
        protos += opt_protos
        defs += opt_defs
    for t in tuples:
        tuple_protos, tuple_defs = tuple_functions(t)
        protos += tuple_protos
        defs += tuple_defs
    emitters = [FuncEmitter(prog, body) for body in bodies]
    functions = [e.run() for e in emitters]
    out += protos
    out += [e.prototype() + ";" for e in emitters]
    out += defs
    reprs = {"repr"} if any("tt_repr_str(" in text for text in [*defs, *functions]) else set()
    out += definitions(set().union(reprs, *(e.unicode for e in emitters)))
    out += functions
    out.append("int main(void) {\n    tt_fn_main();\n    tt_check_allocs();\n    return 0;\n}")
    return "\n".join(out) + "\n"

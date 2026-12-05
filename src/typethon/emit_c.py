from importlib.resources import files

from typethon.borrowck import defined
from typethon.c_types import (
    class_functions,
    collect_containers,
    ctype,
    dict_functions,
    drop,
    equality_functions,
    list_functions,
    mangle,
    opt_functions,
    order_functions,
    prototype,
    str_item,
    struct_def,
    struct_order,
    tuple_functions,
)
from typethon.callee import STR_PREDICATES, UNICODE_METHODS
from typethon.dataflow import solve, states_before
from typethon.format_spec import FLOAT_TYPES, FormatField, field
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
    INT_MIN,
    NONE,
    STR,
    ClassT,
    DictT,
    ListT,
    OptT,
    Prim,
    TupleT,
    Type,
    components,
    is_copy,
)
from typethon.unicode import definitions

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
    "pop_at": 'tt_pop_at_{m}({0}, {1}, "pop index out of range", {line})',
    "list_del": "tt_pop_at_{m}({0}, {1}, TT_LIST_STORE, {line})",
    "insert": "tt_insert_{m}({0}, {1}, {2})",
    "clear": "tt_clear_{m}({0})",
    "extend": "tt_extend_{m}({0}, {1})",
    "list_index": "tt_index_{m}({0}, {1}, {line})",
    "list_count": "tt_count_{m}({0}, {1})",
    "list_remove": "tt_remove_{m}({0}, {1}, {line})",
    "copy": "tt_copy_{m}({0})",
    "get": "tt_get_{m}({0}, {1}, {2})",
    "dict_pop": "tt_dpop_{m}({0}, {1}, {line})",
    "split": "tt_str_split({0})",
    "split_sep": "tt_str_split_sep({0}, {1}, {line})",
    "join": "tt_str_join({0}, ({1})->data, ({1})->len)",
    "strip": "tt_str_strip({0}, NULL, TT_BOTH)",
    "lstrip": "tt_str_strip({0}, NULL, TT_LEFT)",
    "rstrip": "tt_str_strip({0}, NULL, TT_RIGHT)",
    "strip_chars": "tt_str_strip({0}, {1}, TT_BOTH)",
    "startswith": "tt_str_startswith({0}, {1})",
    "endswith": "tt_str_endswith({0}, {1})",
    "find": "tt_str_find({0}, {1})",
    "count": "tt_str_count({0}, {1})",
    "index": "tt_str_index_of({0}, {1}, {line})",
    "zfill": "tt_str_zfill({0}, {1}, {line})",
    "upper": "tt_str_upper({0})",
    "lower": "tt_str_lower({0})",
    **{
        f"{name}{suffix}": f"tt_str_justify({{0}}, {{1}}, {fill}, '{how}', {{line}})"
        for name, how in (("ljust", "<"), ("rjust", ">"), ("center", "^"))
        for suffix, fill in (("", "{2}"), ("_space", '&(tt_str){{(char *)" ", 1}}'))
    },
    "replace": "tt_str_replace({0}, {1}, {2})",
    "reverse": "tt_reverse_{m}({0})",
    "sort": "tt_sort_{m}({0}, {1})",
    **{name: f"tt_str_{name}({{0}})" for name in STR_PREDICATES},
    "lstrip_chars": "tt_str_strip({0}, {1}, TT_LEFT)",
    "rstrip_chars": "tt_str_strip({0}, {1}, TT_RIGHT)",
}
BUILTINS = {
    "check_index": "tt_check_index({0}, {1}, TT_LIST_INDEX, {line})",
    "concat": "tt_concat_{m}({0}, {1})",
    "extend": "tt_extend_{m}({0}, {1})",
    "range_len": "tt_range_len({0}, {1}, {2})",
    "assert_fail": "tt_panic_str({0}, {line})",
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
    "str_index": "tt_str_index({0}, {1}, {line})",
    "str_slice": "tt_str_slice({0}, {1}, {2})",
    "list_slice": "tt_slice_{m}({0}, {1}, {2})",
    "str_next": "tt_str_next({0}, {1})",
    "list_swap": "tt_swap_{m}({0}, {1}, {2}, {line})",
}

MAIN = """int main(void) {
    char top;
    tt_runtime_init(&top);
    tt_fn_main();
    tt_out_flush();
    tt_check_allocs();
    return 0;
}"""


def c_string(s: str) -> tuple[str, int]:
    data = s.encode()
    body = "".join(chr(c) if 32 <= c < 127 and chr(c) not in '"\\?' else f"\\{c:03o}" for c in data)
    return f'"{body}"', len(data)


def constant(v: object) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return "INT64_MIN" if v == INT_MIN else f"INT64_C({v})"
    if isinstance(v, float):
        text = repr(v)
        special = {"inf": "HUGE_VAL", "-inf": "(-HUGE_VAL)", "nan": "NAN"}
        if text in special:
            return special[text]
        return text if any(c in text for c in ".e") else text + ".0"
    assert isinstance(v, str)
    literal, n = c_string(v)
    return f"tt_str_new({literal}, {n})"


def comparison(op: str, t: Type, right_type: Type, left: str, right: str) -> str | None:
    if op in ("In", "NotIn"):
        found = membership(right_type, right, left)
        return found if op == "In" else f"(!{found})"
    if t == STR and op in ("Eq", "NotEq"):
        return f"tt_str_eq({left}, {right})" if op == "Eq" else f"(!tt_str_eq({left}, {right}))"
    if t == STR:
        return f"(tt_str_cmp({left}, {right}) {SYMBOLS[op]} 0)"
    if isinstance(t, ListT | TupleT | ClassT | DictT | OptT):
        return value_test(op, t, [left, right])
    return None


def membership(t: Type, container: str, item: str) -> str:
    if isinstance(t, DictT):
        return f"tt_has_{mangle(t)}({container}, {item})"
    if isinstance(t, ListT):
        return f"tt_in_{mangle(t)}({container}, {item})"
    if isinstance(t, TupleT):
        return tuple_member(t, [container, item])
    return f"(tt_str_find_from({container}, {item}, 0) >= 0)"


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
            return f"tt_true_div({left}, {right}, {line})"
        return f"({left} / {right})"
    if op == "FloorDiv":
        return f"tt_floordiv({left}, {right}, {line})" if t == INT else f"tt_ffloordiv({left}, {right})"
    if op == "Mod":
        return f"tt_mod({left}, {right}, {line})" if t == INT else f"tt_fmod({left}, {right})"
    if t == INT and op in CHECKED:
        return f"tt_{CHECKED[op]}({left}, {right}, {line})"
    return f"({left} {SYMBOLS[op]} {right})"


def convert(name: str, types: list[Type], args: list[str], line: int) -> str:
    return CONVERSIONS[(name, *types)].format(*args, line=line)


def c_function(name: str) -> str:
    owner, _, method = name.rpartition(".")
    return f"tt_m{len(owner)}_{owner}_{method}" if owner else f"tt_fn_{name}"


def print_text(operand: Operand, t: Type, v: str) -> str:
    if isinstance(operand, Constant) and isinstance(operand.value, str) and len(operand.value.encode()) == 1:
        return f"tt_out_char({operand.value.encode()[0]});"
    return print_call(t, v)


def print_call(t: Type, v: str) -> str:
    if isinstance(t, Prim) and t != STR:
        return f"tt_print_{t.name}({v});"
    return str_item(t, "&" + v if is_copy(t) else v)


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

    def transfer(self, state: frozenset[Local], node: Statement | Terminator) -> frozenset[Local]:
        local = defined(node)
        return state - {local} if local is not None and local in state else state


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
                access = "tt_slot" if proj.store else "tt_at"
                text = f"(*{access}_{mangle(ty)}(&{text}, _{proj.local}, {proj.line}))"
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
        self.emit(f"{{ {ct} tt_v = {value}; {self.zeros()} {dest} = tt_v; }}")

    def zeros(self) -> str:
        text = " ".join(f"{place} = ({ctype(t)}){{0}};" for place, t in self.moved)
        self.moved = []
        return text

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

    def binary(self, rv: BinaryOp) -> str:
        t, right = self.operand_type(rv.left), self.operand_type(rv.right)
        a, b = self.operand(rv.left), self.operand(rv.right)
        compared = comparison(rv.op, t, right, a, b)
        if compared is not None:
            return compared
        return mixed(rv.op, t, a, b, rv.line) if t != right else binop(rv.op, t, a, b, rv.line)

    def rvalue(self, rv: Use | BinaryOp | UnaryOp | Aggregate | Len) -> str:
        if isinstance(rv, Use):
            return self.operand(rv.operand)
        if isinstance(rv, BinaryOp):
            return self.binary(rv)
        if isinstance(rv, UnaryOp):
            return self.unary(rv)
        if isinstance(rv, Len):
            return f"{self.place(rv.place)[0]}.len"
        values = ", ".join(self.operand(op) for op in rv.operands) or "0"
        if isinstance(rv.ty, OptT) and rv.operands:
            values = "true, " + values
        return f"(({ctype(rv.ty)}){{{values}}})"

    def list_literal(self, dest: str, t: ListT, operands: tuple[Operand, ...]) -> None:
        n = len(operands)
        items, item = self.item_array("tt_items", t.elem, operands)
        fill = f"{items} for (int64_t i = 0; i < {n}; i++) tt_v.data[i] = {item}; tt_v.len = {n};" if n else ""
        self.emit(f"{{ {ctype(t)} tt_v = tt_new_{mangle(t)}({n}); {fill} {self.zeros()} {dest} = tt_v; }}")

    def dict_literal(self, dest: str, t: DictT, operands: tuple[Operand, ...]) -> None:
        n = len(operands) // 2
        keys, key = self.item_array("tt_keys", t.key, operands[::2])
        values, value = self.item_array("tt_vals", t.value, operands[1::2])
        fill = f"{keys} {values} for (int64_t i = 0; i < {n}; i++) tt_put_{mangle(t)}(&tt_v, {key}, {value});"
        self.emit(f"{{ {ctype(t)} tt_v = ({ctype(t)}){{0}}; {fill if n else ''} {self.zeros()} {dest} = tt_v; }}")

    def item_array(self, name: str, t: Type, operands: tuple[Operand, ...]) -> tuple[str, str]:
        texts = [op.value for op in operands if isinstance(op, Constant) and isinstance(op.value, str)]
        if t != STR or len(texts) != len(operands):
            return f"{ctype(t)} {name}[] = {{{', '.join(self.operand(op) for op in operands)}}};", f"{name}[i]"
        literals = [c_string(text) for text in texts]
        decl = (
            f"static const char *const {name}_texts[] = {{{', '.join(c for c, _ in literals)}}}; "
            f"static const int64_t {name}_lens[] = {{{', '.join(str(k) for _, k in literals)}}};"
        )
        return decl, f"tt_str_new({name}_texts[i], {name}_lens[i])"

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
        types = [self.operand_type(op) for op in term.args]
        args = [self.operand(op) for op in term.args]
        if isinstance(term.callee, FormatField):
            self.finish(term, format_value(term.callee, types[0], args[0], term.span[0]))
            return
        kind, name = term.callee
        if kind == "builtin" and name == "print":
            self.print_values(term.args, types, args)
            return
        if kind == "builtin" and name == "swap":
            ct = ctype(types[0])
            self.emit(f"{{ {ct} tt_s = *{args[0]}; *{args[0]} = *{args[1]}; *{args[1]} = tt_s; }}")
            return
        if (kind == "method" and name in UNICODE_METHODS) or (kind == "builtin" and name == "int" and types[0] == STR):
            self.unicode.add(name)
        self.finish(term, self.call_value(kind, name, types, args, term.span[0]))

    def finish(self, term: Call, value: str) -> None:
        if term.destination is None:
            self.emit(f"{value};")
            self.store_moved()
            return
        dest, ty = self.place(term.destination)
        self.store(dest, ctype(ty), value)

    def print_values(self, operands: tuple[Operand, ...], types: list[Type], args: list[str]) -> None:
        *values, sep, end = zip(operands, types, args, strict=True)
        for i, (_, t, v) in enumerate(values):
            if i:
                self.emit(print_text(*sep))
            self.emit(print_call(t, v))
        self.emit(print_text(*end))

    def store_moved(self) -> None:
        if self.moved:
            self.emit(self.zeros())

    def call_value(self, kind: str, name: str, types: list[Type], args: list[str], line: int) -> str:
        if kind == "func":
            return f"{c_function(name)}({', '.join(args)})"
        if kind == "math":
            return f"{name}({args[0]})"
        template = (METHODS if kind == "method" else BUILTINS).get(name)
        if template is not None:
            return template.format(*args, m=mangle(types[0]), line=line)
        if name in SPECIAL:
            return special(name, types, args, line)
        return convert(name, types, args, line)


ORDER = {"Lt": "TT_LT", "LtE": "TT_LE", "Gt": "TT_GT", "GtE": "TT_GE"}
SPECIAL = {"len", "nonempty", "tuple_concat", "sorted", "sum"}


def format_value(f: FormatField, t: Type, arg: str, line: int) -> str:
    spec, kind = f.spec, f.kind
    if spec is None:
        return convert("str", [t], [arg], line)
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
    return f"tt_fmt_pad({body}, {fill}, {size}, '{spec.align}', {spec.width}, {line})"


CONVERSIONS: dict[tuple[Type | str, ...], str] = {
    ("str", STR): "tt_copy_str({0})",
    **{("str", t): f"tt_str_from_{t.name}({{0}})" for t in (INT, FLOAT, BOOL)},
    ("abs", INT): "tt_abs_int({0}, {line})",
    ("abs", FLOAT): "fabs({0})",
    ("int", STR): "tt_str_to_int({0}, {line})",
    ("int", FLOAT): "tt_float_to_int({0}, {line})",
    ("int", INT): "((int64_t)({0}))",
    ("int", BOOL): "((int64_t)({0}))",
    ("float", INT): "((double)({0}))",
    ("float", FLOAT): "{0}",
    ("chr", INT): "tt_chr({0}, {line})",
    ("ord", STR): "tt_ord({0}, {line})",
    ("round", INT): "{0}",
    ("round", FLOAT): "tt_float_to_int(rint({0}), {line})",
    ("round", FLOAT, INT): "tt_round_digits({0}, {1}, {line})",
    **{(name, INT): "{0}" for name in ("floor", "ceil")},
    **{(name, FLOAT): f"tt_float_to_int({name}({{0}}), {{line}})" for name in ("floor", "ceil")},
    **{
        (name, INT): format_value(field(INT, False, f"#{code}"), INT, "{0}", 0)
        for name, code in (("hex", "x"), ("bin", "b"), ("oct", "o"))
    },
    **{(name, t, t): f"tt_{name}_{t.name}({{0}}, {{1}})" for name in ("min", "max") for t in (INT, FLOAT, STR)},
    (
        "divmod",
        INT,
        INT,
    ): f"(tt_check_divisor({{1}}, TT_DIVISION_ZERO, {{line}}), "
    f"({ctype(TupleT((INT, INT)))}){{{{tt_floordiv({{0}}, {{1}}, {{line}}), tt_mod({{0}}, {{1}}, {{line}})}}}})",
    (
        "divmod",
        FLOAT,
        FLOAT,
    ): f"(({ctype(TupleT((FLOAT, FLOAT)))}){{{{tt_ffloordiv({{0}}, {{1}}), tt_fmod({{0}}, {{1}})}}}})",
    ("bool", INT): "(({0}) != 0)",
    ("bool", FLOAT): "(({0}) != 0)",
    ("bool", BOOL): "{0}",
}


def special(name: str, types: list[Type], args: list[str], line: int) -> str:
    t = types[0]
    if name in ("len", "nonempty"):
        return length(name, t, args[0])
    if name == "tuple_concat":
        return tuple_concat(types, args)
    if name == "sum":
        return f"tt_sum_{mangle(t)}({args[0]}, {args[1] if len(args) > 1 else '0'}, {line})"
    items, listed = (f"&({args[0]})->keys", ListT(t.key)) if isinstance(t, DictT) else (args[0], t)
    return f"tt_sorted_{mangle(listed)}({items}, {args[1]})"


def tuple_fields(t: Type, arg: str) -> list[tuple[Type, str]]:
    assert isinstance(t, TupleT)
    access = f"({arg})." if is_copy(t) else f"({arg})->"
    return [(e, f"{access}f{i}") for i, e in enumerate(t.elems)]


def tuple_concat(types: list[Type], args: list[str]) -> str:
    fields: list[str] = []
    for t, arg in zip(types, args, strict=True):
        fields += [x if is_copy(e) else f"tt_copy_{mangle(e)}(&{x})" for e, x in tuple_fields(t, arg)]
    joined = TupleT(tuple(e for t in types if isinstance(t, TupleT) for e in t.elems))
    return f"(({ctype(joined)}){{{', '.join(fields)}}})"


def value_test(op: str, t: Type, args: list[str]) -> str:
    a, b = (f"&({x})" if is_copy(t) else x for x in args)
    if op in ORDER:
        return f"tt_cmp_{mangle(t)}({a}, {b}, {ORDER[op]})"
    test = f"tt_eq_{mangle(t)}({a}, {b})"
    return test if op == "Eq" else f"(!{test})"


def tuple_member(t: Type, args: list[str]) -> str:
    tup, item = args
    tests = [f"({item} == {x})" if is_copy(e) else f"tt_str_eq({item}, &{x})" for e, x in tuple_fields(t, tup)]
    return f"({' || '.join(tests)})"


def length(name: str, t: Type, arg: str) -> str:
    if isinstance(t, TupleT):
        size = len(t.elems)
        return constant(bool(size)) if name == "nonempty" else constant(size)
    if name == "nonempty":
        return f"(({arg})->{'keys.len' if isinstance(t, DictT) else 'len'} > 0)"
    if isinstance(t, DictT):
        return f"({arg})->keys.len"
    return f"tt_str_len({arg})" if t == STR else f"({arg})->len"


def generate(prog: Program, bodies: list[Body]) -> str:
    out = [files("typethon").joinpath("runtime.h").read_text()]
    lists, dicts, opts, tuples = collect_containers(prog, bodies)
    values = struct_order(prog, [*(ClassT(name) for name in prog.class_order), *dicts, *opts, *tuples])
    out += [f"typedef struct {ctype(t)} {ctype(t)};" for t in [*lists, *values]]
    out += [f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};" for t in lists]
    out += [struct_def(prog, t) for t in values]
    helpers = [class_functions(prog), *map(list_functions, lists), *map(dict_functions, dicts)]
    helpers += [*map(opt_functions, opts), *map(tuple_functions, tuples), *map(order_functions, [*lists, *tuples])]
    fields = prog.fields()
    helpers += [equality_functions(t, fields) for t in [*values, *lists]]
    defs = [d for type_defs in helpers for d in type_defs]
    emitters = [FuncEmitter(prog, body) for body in bodies]
    functions = [e.run() for e in emitters]
    out += map(prototype, defs)
    out += [e.prototype() + ";" for e in emitters]
    out += defs
    shown = [item for t in [*lists, *dicts, *opts, *tuples] for item in components(t)]
    reprs = {"repr"} if STR in shown + [t for f in fields.values() for t in f.values()] else set()
    out += definitions(set().union(reprs, *(e.unicode for e in emitters)))
    out += functions
    out.append(MAIN)
    return "\n".join(out) + "\n"

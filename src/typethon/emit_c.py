import re
from collections.abc import Callable
from functools import partial

from typethon.c_types import (
    c_function,
    class_functions,
    collect_containers,
    ctype,
    drop,
    duplicate,
    equality_functions,
    exception_functions,
    is_boxed,
    list_functions,
    live_entry,
    mangle,
    opt_functions,
    order_functions,
    prototype,
    shown_functions,
    str_item,
    struct_def,
    struct_order,
    tuple_functions,
    used_definitions,
)
from typethon.conversions import CONVERSIONS, MATH_FUNCS, STR_PREDICATES, UNICODE_METHODS, shown
from typethon.dicts import dict_functions
from typethon.format_spec import FLOAT_TYPES, FormatField
from typethon.headers import RUNTIME, header
from typethon.mir import (
    Aggregate,
    Assert,
    BinaryOp,
    Body,
    Call,
    Catch,
    ClassTest,
    Constant,
    Copy,
    Delete,
    Deref,
    Downcast,
    Drop,
    Field,
    Fits,
    Goto,
    Index,
    Len,
    Lookup,
    MissingReturn,
    Move,
    Operand,
    Place,
    Projection,
    Raise,
    Ref,
    Resume,
    Return,
    Statement,
    SwitchInt,
    Terminator,
    UnaryOp,
    Unreachable,
    Use,
    is_reference,
    project_type,
)
from typethon.program import SET_CHAINS, SET_METHODS, FnDef, Intrinsic, Program
from typethon.sets import set_functions, shared_functions
from typethon.types import (
    BOOL,
    EXCEPTIONS,
    FLOAT,
    INT,
    INT_MIN,
    NONE,
    NUMBERS,
    STR,
    ClassT,
    DictT,
    DynT,
    ListT,
    OptT,
    Prim,
    SetT,
    TupleT,
    Type,
    ancestors,
    components,
    is_copy,
    printable,
)
from typethon.unicode import definitions
from typethon.vtables import vtable_functions, vtable_instances, vtable_types

SYMBOLS = {
    "Add": "+",
    "Sub": "-",
    "Mult": "*",
    "Div": "/",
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
TEMPLATES: dict[Intrinsic, str] = {
    Intrinsic.APPEND: "tt_push_{m}({0}, {1})",
    Intrinsic.POP: "tt_pop_{m}({0}, {line})",
    Intrinsic.POP_AT: 'tt_pop_at_{m}({0}, {1}, "pop index out of range", {line})',
    Intrinsic.LIST_DEL: "tt_pop_at_{m}({0}, {1}, TT_LIST_STORE, {line})",
    Intrinsic.INSERT: "tt_insert_{m}({0}, {1}, {2})",
    Intrinsic.CLEAR: "tt_clear_{m}({0})",
    Intrinsic.EXTEND: "tt_extend_{m}({0}, {1})",
    Intrinsic.LIST_INDEX: "tt_index_{m}({0}, {1}, {line})",
    Intrinsic.LIST_COUNT: "tt_count_{m}({0}, {1})",
    Intrinsic.LIST_REMOVE: "tt_remove_{m}({0}, {1}, {line})",
    Intrinsic.COPY: "tt_copy_{m}({0})",
    Intrinsic.GET: "tt_get_{m}({0}, {1}, {2})",
    Intrinsic.DICT_GET: "tt_dget_{m}({0}, {1})",
    Intrinsic.DICT_POP: "tt_dpop_{m}({0}, {1}, {line})",
    Intrinsic.SET_ADD: "tt_add_{m}({0}, {1})",
    Intrinsic.DISCARD: "tt_discard_{m}({0}, {1})",
    Intrinsic.SET_REMOVE: "tt_remove_{m}({0}, {1}, {line})",
    Intrinsic.SET_LIVE: "(({0})->live[{1}] == 1)",
    Intrinsic.DICT_LIVE: live_entry("{0}", "{1}"),
    Intrinsic.FROZEN_SET: "tt_frozen_{m}({0})",
    Intrinsic.SET_ITEMS: "tt_items_{m}({0})",
    Intrinsic.SPLITLINES: "tt_str_splitlines({0})",
    Intrinsic.PARTITION: "tt_str_partition({0}, {1}, {line})",
    Intrinsic.RPARTITION: "tt_str_rpartition({0}, {1}, {line})",
    Intrinsic.JOIN: "tt_str_join({0}, ({1})->data, ({1})->len)",
    Intrinsic.STRIP: "tt_str_strip({0}, NULL, TT_BOTH)",
    Intrinsic.LSTRIP: "tt_str_strip({0}, NULL, TT_LEFT)",
    Intrinsic.RSTRIP: "tt_str_strip({0}, NULL, TT_RIGHT)",
    Intrinsic.STRIP_CHARS: "tt_str_strip({0}, {1}, TT_BOTH)",
    Intrinsic.STARTSWITH: "tt_str_startswith({0}, {1})",
    Intrinsic.ENDSWITH: "tt_str_endswith({0}, {1})",
    Intrinsic.FIND: "tt_str_find({0}, {1})",
    Intrinsic.COUNT: "tt_str_count({0}, {1})",
    Intrinsic.INDEX: "tt_str_index_of({0}, {1}, {line})",
    Intrinsic.ZFILL: "tt_str_zfill({0}, {1}, {line})",
    Intrinsic.UPPER: "tt_str_upper({0})",
    Intrinsic.LOWER: "tt_str_lower({0})",
    **{
        Intrinsic(f"{name}{suffix}"): f"tt_str_justify({{0}}, {{1}}, {fill}, '{how}', {{line}})"
        for name, how in (("ljust", "<"), ("rjust", ">"), ("center", "^"))
        for suffix, fill in (("", "{2}"), ("_space", '&(tt_str){{(char *)" ", 1, 1}}'))
    },
    Intrinsic.REPLACE: "tt_str_replace({0}, {1}, {2})",
    Intrinsic.REVERSE: "tt_reverse_{m}({0})",
    Intrinsic.SORT: "tt_sort_{m}({0}, {1}, {line})",
    **{Intrinsic(name): f"tt_str_{name}({{0}})" for name in STR_PREDICATES},
    **{Intrinsic(name): f"{name}({{0}})" for name in MATH_FUNCS},
    Intrinsic.LSTRIP_CHARS: "tt_str_strip({0}, {1}, TT_LEFT)",
    Intrinsic.RSTRIP_CHARS: "tt_str_strip({0}, {1}, TT_RIGHT)",
    Intrinsic.CONCAT: "tt_concat_{m}({0}, {1})",
    Intrinsic.RANGE_LEN: "tt_range_len({0}, {1}, {2})",
    Intrinsic.RANGE_AT: "tt_range_at({0}, {1}, {2})",
    Intrinsic.STR_PUSH: "tt_str_push({0}, {1})",
    Intrinsic.DICT_SET: "tt_set_{m}({0}, {1}, {2})",
    Intrinsic.DICT_INDEX: "tt_index_{m}({0}, {1}, {line})",
    Intrinsic.SET_NTH: "tt_nth_{m}({0}, {1})",
    Intrinsic.REPEAT: "tt_repeat_{m}({0}, {1}, {line})",
    Intrinsic.ANY: "({0})",
    Intrinsic.ALL: "({0})",
    Intrinsic.ANY_OF: "tt_any_{m}({0})",
    Intrinsic.ALL_OF: "tt_all_{m}({0})",
    Intrinsic.MAX_OF: "tt_max_{m}({0}, {line})",
    Intrinsic.MIN_OF: "tt_min_{m}({0}, {line})",
    Intrinsic.MAX_OR: "tt_max_or_{m}({0}, {1})",
    Intrinsic.MIN_OR: "tt_min_or_{m}({0}, {1})",
    Intrinsic.MAX_AT: "tt_max_at_{m}({0}, {line})",
    Intrinsic.MIN_AT: "tt_min_at_{m}({0}, {line})",
    Intrinsic.STR_INDEX: "tt_str_index({0}, {1}, {line})",
    Intrinsic.STR_SLICE: "tt_str_slice({0}, {1}, {2})",
    Intrinsic.LIST_SLICE: "tt_slice_{m}({0}, {1}, {2})",
    Intrinsic.STR_STEP: "tt_str_step({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.LIST_STEP: "tt_step_{m}({0}, {1}, {2}, {3}, {4}, {line})",
    Intrinsic.STR_NEXT: "tt_str_next({0}, {1})",
    Intrinsic.LIST_SWAP: "tt_swap_{m}({0}, {1}, {2}, {line})",
}

MAIN = """int main(void) {
    char top;
    tt_runtime_init(&top);
    tt_fn_main();
    tt_out_flush();
    tt_check_allocs();
    if (tt_unwinding) tt_report();
    return 0;
}"""


def error_code(name: str) -> str:
    return "TT_" + re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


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
        found = membership(right_type, right, left, t)
        return found if op == "In" else f"(!{found})"
    if t == STR and op in ("Eq", "NotEq"):
        return f"tt_str_eq({left}, {right})" if op == "Eq" else f"(!tt_str_eq({left}, {right}))"
    if t == STR:
        return f"(tt_str_cmp({left}, {right}) {SYMBOLS[op]} 0)"
    if isinstance(t, ListT | TupleT | ClassT | DynT | DictT | SetT | OptT):
        return value_test(op, t, [left, right])
    return None


def membership(t: Type, container: str, item: str, item_type: Type) -> str:
    if isinstance(t, DictT | SetT):
        return f"tt_has_{mangle(t)}({container}, {item})"
    if isinstance(t, ListT):
        exact = "" if t.elem == item_type else "_mixed"
        return f"tt_in{exact}_{mangle(t)}({container}, {item})"
    if isinstance(t, TupleT):
        return f"({' || '.join(same_item(e, item, x, item_type) for e, x in tuple_fields(t, container))})"
    return f"(tt_str_find_from({container}, {item}, 0) >= 0)"


def mixed(op: str, left_type: Type, left: str, right: str) -> str:
    if op in MIXED_TESTS:
        cmp = f"tt_cmp_if({left}, {right})" if left_type == INT else f"tt_cmp_fi({left}, {right})"
        return MIXED_TESTS[op].format(cmp)
    if left_type == INT:
        return binop(op, FLOAT, f"((double)({left}))", right)
    return binop(op, FLOAT, left, f"((double)({right}))")


INTEGER = {
    "Div": "tt_true_div",
    "FloorDiv": "tt_floordiv",
    "Mod": "tt_mod",
    "IndexFrom": "tt_index_from",
    "LShift": "tt_lshift",
    "RShift": "tt_rshift",
    "Pow": "tt_pow_int",
}


def binop(op: str, t: Type, left: str, right: str) -> str:
    if t == INT and op in INTEGER:
        return f"{INTEGER[op]}({left}, {right})"
    if op == "FloorDiv":
        return f"tt_ffloordiv({left}, {right})"
    if op == "Mod":
        return f"tt_fmod({left}, {right})"
    if op == "Pow":
        return f"pow({left}, {right})"
    return f"({left} {SYMBOLS[op]} {right})"


def convert(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    if shown(intrinsic, types[0]):
        return f"tt_{intrinsic.value}_of_{mangle(types[0])}({args[0]})"
    conversion = CONVERSIONS[(intrinsic, *types)]
    if isinstance(conversion.c, FormatField):
        return format_value(conversion.c, types[0], args[0], line)
    return conversion.c.format(*args, line=line, result=ctype(conversion.result))


def print_text(operand: Operand, t: Type, v: str) -> str:
    if isinstance(operand, Constant) and isinstance(operand.value, str) and len(operand.value.encode()) == 1:
        return f"tt_out_char({operand.value.encode()[0]});"
    return print_call(t, v)


def print_call(t: Type, v: str) -> str:
    if isinstance(t, Prim) and t != STR:
        return f"tt_print_{t.name}({v});"
    return str_item(t, "&" + v if is_copy(t) else v)


class Literals:
    def __init__(self) -> None:
        self.offsets = {chr(c): c for c in range(128)}
        self.offsets[""] = 0
        self.size = 128

    def view(self, text: str) -> str:
        n = len(text.encode())
        if text not in self.offsets:
            self.offsets[text] = self.size
            self.size += n
        return f"tt_literal({self.offsets[text]}, {n}, {len(text)})"

    def definition(self) -> str:
        pool = " ".join(c_string(text)[0] for text in self.offsets if text)
        return f"static const char tt_literals[] = {pool};"


class FuncEmitter:
    def __init__(self, prog: Program, body: Body, literals: Literals) -> None:
        self.prog = prog
        self.body = body
        self.literals = literals
        self.fields = prog.fields()
        self.ranges = prog.class_ranges()
        self.boxed = prog.boxed()
        self.unicode: set[str] = set()
        self.lines: list[str] = []

    def local_type(self, local: int) -> str:
        decl = self.body.locals[local]
        if decl.nullable:
            assert isinstance(decl.ty, OptT)
            return ctype(decl.ty.inner) + " *"
        return ctype(decl.ty) + (" *" if decl.ref else "")

    def prototype(self) -> str:
        body = self.body
        ret = "void" if body.ret == NONE else ctype(body.ret)
        params = ", ".join(f"{self.local_type(i)} _{i}" for i in range(1, body.arg_count + 1)) or "void"
        return f"static {ret} {c_function(body.name)}({params})"

    def run(self) -> str:
        head = [self.prototype() + " {"]
        for i, decl in enumerate(self.body.locals):
            if (i == 0 and decl.ty == NONE) or 1 <= i <= self.body.arg_count:
                continue
            head.append(f"    {self.local_type(i)} _{i};")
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
        projection = p.projection
        if self.body.locals[p.local].nullable and projection:
            text, ty, projection = self.lent(text, ty, projection)
        for proj in projection:
            if isinstance(proj, Deref):
                text = f"(*{text})"
            elif isinstance(proj, Downcast):
                text = downcast(text, proj.ty)
            elif isinstance(proj, Index):
                text = f"(*tt_at_{mangle(ty)}(&{text}, _{proj.local}))"
            elif isinstance(ty, TupleT):
                text = f"{text}.f{proj.name}"
            elif isinstance(ty, ClassT):
                text = f"{text}.f_{proj.name}"
            elif isinstance(ty, DynT):
                field = ctype(project_type(ty, proj, self.fields))
                text = f"(*({field} *)((char *)({text}).data + ({text}).vt->o_{proj.name}))"
            elif is_boxed(ty, self.boxed):
                text = f"(*{text}.{proj.name})" if proj.name == "val" else f"{text}.{proj.name}"
            else:
                text = f"{text}.{proj.name}"
            ty = project_type(ty, proj, self.fields)
        return text, ty

    def lent(self, text: str, ty: Type, projection: tuple[Projection, ...]) -> tuple[str, Type, tuple[Projection, ...]]:
        assert isinstance(ty, OptT) and isinstance(projection[0], Deref)
        if projection[1:2] == (Field("val"),):
            return f"(*{text})", ty.inner, projection[2:]
        if projection[1:2] == (Field("has"),):
            return f"({text} != NULL)", BOOL, projection[2:]
        return f"(*tt_lent_{mangle(ty)}({text}, &({ctype(ty)}){{0}}))", ty, projection[1:]

    def operand_type(self, op: Operand) -> Type:
        if isinstance(op, Constant):
            return op.ty
        return self.place(op.place)[1]

    def operand(self, op: Operand) -> str:
        if isinstance(op, Constant):
            return self.literals.view(op.value) if isinstance(op.value, str) else constant(op.value)
        if isinstance(op, Move) and op.place.projection[-1:] == (Field("val"),):
            base, outer = self.place(Place(op.place.local, op.place.projection[:-1]))
            if is_boxed(outer, self.boxed):
                return f"tt_take_{mangle(outer)}(&{base})"
        text, ty = self.place(op.place)
        cloned = isinstance(op, Copy) and not is_copy(ty) and not is_reference(self.body, op.place)
        return f"tt_copy_{mangle(ty)}(&{text})" if cloned else text

    def statement(self, stmt: Statement) -> None:
        if isinstance(stmt, Delete):
            return
        if isinstance(stmt, Drop):
            text, ty = self.place(stmt.place)
            self.emit(drop(ty, "&" + text) if stmt.flag is None else f"if (_{stmt.flag}) {drop(ty, '&' + text)}")
            return
        dest, ty = self.place(stmt.place)
        rv = stmt.rvalue
        if isinstance(rv, Ref) and rv.view is not None:
            source, t = self.place(rv.place)
            self.emit(f"{dest} = &({ctype(rv.view)}){{{self.viewed(rv.view, t, source)}}};")
        elif isinstance(rv, Ref):
            self.emit(f"{dest} = &{self.place(rv.place)[0]};")
        elif isinstance(rv, Lookup):
            table, t = self.place(rv.place)
            self.emit(f"{dest} = tt_lend_{mangle(t)}(&{table}, {self.operand(rv.key)});")
        elif isinstance(rv, Aggregate) and isinstance(rv.ty, ListT | DictT | SetT):
            self.literal(dest, rv.ty, rv.operands)
        else:
            self.emit(f"{dest} = {self.rvalue(rv)};")

    def unary(self, rv: UnaryOp) -> str:
        return f"({UNARY[rv.op]}{self.operand(rv.operand)})"

    def binary(self, rv: BinaryOp) -> str:
        t, right = map(self.operand_type, (rv.left, rv.right))
        a, b = self.operand(rv.left), self.operand(rv.right)
        if BOOL in (t, right) and {t, right} & set(NUMBERS):
            a, b = (f"((int64_t)({v}))" if x == BOOL else v for v, x in ((a, t), (b, right)))
            t, right = (INT if x == BOOL else x for x in (t, right))
        compared = comparison(rv.op, t, right, a, b)
        if compared is not None:
            return compared
        return mixed(rv.op, t, a, b) if t != right else binop(rv.op, t, a, b)

    def rvalue(self, rv: Use | BinaryOp | UnaryOp | Aggregate | Len | ClassTest | Fits) -> str:
        if isinstance(rv, Use):
            return self.operand(rv.operand)
        if isinstance(rv, BinaryOp):
            return self.binary(rv)
        if isinstance(rv, UnaryOp):
            return self.unary(rv)
        if isinstance(rv, Len | ClassTest):
            return self.read_place(rv)
        values = ", ".join(self.operand(op) for op in rv.operands)
        if isinstance(rv, Fits):
            return f"tt_fits_{rv.op.lower()}({values})"
        return self.aggregate(rv, values)

    def viewed(self, view: OptT | DynT, t: Type, source: str) -> str:
        if isinstance(view, DynT):
            return converted(view, t, source, True)
        if view.inner != t:
            assert isinstance(view.inner, DynT)
            return f"true, ({ctype(view.inner)}){{{converted(view.inner, t, source, True)}}}"
        return f"true, &({source})" if is_boxed(view, self.boxed) else f"true, {source}"

    def read_place(self, rv: Len | ClassTest) -> str:
        text = self.place(rv.place)[0]
        if isinstance(rv, Len):
            return f"{text}.len"
        low, high = self.ranges[rv.cls]
        return f"tt_isa((const tt_vt *)({text}).vt, {low}, {high})"

    def aggregate(self, rv: Aggregate, values: str) -> str:
        if isinstance(rv.ty, DynT):
            return boxed(rv.ty, self.operand_type(rv.operands[0]), values)
        if isinstance(rv.ty, OptT) and rv.operands:
            return f"tt_some_{mangle(rv.ty)}({values})"
        return f"(({ctype(rv.ty)}){{{values or '0'}}})"

    def literal(self, dest: str, t: ListT | DictT | SetT, operands: tuple[Operand, ...]) -> None:
        m, n = mangle(t), len(operands)
        start, after = f"({ctype(t)}){{0}}", ""
        if isinstance(t, DictT):
            n //= 2
            keys, key = self.item_array("tt_keys", t.key, operands[::2])
            values, value = self.item_array("tt_vals", t.value, operands[1::2])
            items, put = f"{keys} {values}", f"tt_put_{m}(&tt_v, {key}, {value});"
        else:
            items, item = self.item_array("tt_items", t.elem, operands)
            put = f"tt_add_{m}(&tt_v, {item});"
        if isinstance(t, ListT):
            start, put, after = f"tt_new_{m}({n})", f"tt_v.data[i] = {item};", f" tt_v.len = {n};"
        fill = f"{items} for (int64_t i = 0; i < {n}; i++) {put}{after}" if n else ""
        self.emit(f"{{ {ctype(t)} tt_v = {start}; {fill} {dest} = tt_v; }}")

    def item_array(self, name: str, t: Type, operands: tuple[Operand, ...]) -> tuple[str, str]:
        return f"{ctype(t)} {name}[] = {{{', '.join(self.operand(op) for op in operands)}}};", f"{name}[i]"

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Goto):
            self.emit(f"goto bb{term.target};")
        elif isinstance(term, SwitchInt):
            self.emit(f"if ({self.operand(term.discr)}) goto bb{term.then}; else goto bb{term.orelse};")
        elif isinstance(term, Assert):
            self.emit(f"if (!{self.operand(term.cond)}) {{ {self.raised(term)} }}")
            self.emit(f"goto bb{term.target};")
        elif isinstance(term, Call):
            self.call(term)
            if term.unwind is not None:
                kept = None if isinstance(term.callee, Catch) else term.destination
                self.emit(f"if (tt_unwinding) {{ {self.discard(kept)}goto bb{term.unwind}; }}")
            self.emit(f"goto bb{term.target};")
        elif isinstance(term, Resume):
            self.emit("return;" if self.body.ret == NONE else f"return ({ctype(self.body.ret)}){{0}};")
        elif isinstance(term, Return):
            self.emit("return;" if self.body.ret == NONE else "return _0;")
        else:
            assert isinstance(term, MissingReturn | Unreachable)
            self.emit("__builtin_unreachable();")

    def discard(self, dest: Place | None) -> str:
        if dest is None:
            return ""
        text, ty = self.place(dest)
        owned = not is_copy(ty) and ty != NONE and not (not dest.projection and self.body.locals[dest.local].ref)
        return drop(ty, "&" + text) + " " if owned else ""

    def raised(self, term: Assert) -> str:
        literal, _ = c_string(term.message)
        if term.unwind is None:
            return f"tt_panic({literal}, {term.span.line});"
        return f"tt_raise({error_code(term.error)}, {literal}, {term.span.line}); goto bb{term.unwind};"

    def exception_code(self, name: str) -> str:
        bases = self.prog.exceptions
        return f"(tt_error)(TT_USER + {list(bases).index(name)})" if name in bases else error_code(name)

    def catch_call(self, errors: tuple[str, ...], held: str) -> str:
        bases = self.prog.exceptions
        names = [n for n in [*EXCEPTIONS, *bases] if set(ancestors(n, bases)) & set(errors)]
        test = " || ".join(f"tt_raised.error == {self.exception_code(n)}" for n in names)
        return f"if ({test}) {{ tt_unwinding = false; {held} = tt_take(); }}"

    def raise_call(self, name: str | None, types: list[Type], args: list[str], line: int) -> str:
        if name is None:
            return f"tt_reraise({args[0]});"
        code = self.exception_code(name)
        if not args:
            return f'tt_raise({code}, "{name}", {line}); tt_raised.key = TT_NO_ARGS;'
        if "KeyError" not in ancestors(name, self.prog.exceptions):
            return f"tt_raise_str({code}, *{args[0]}, {line});"
        if types[0] == STR:
            self.unicode.add("repr")
        return f"tt_key_error_{mangle(types[0])}({args[0]}, {line}); tt_raised.error = {code};"

    def call(self, term: Call) -> None:
        types = [self.operand_type(op) for op in term.args]
        args = [self.operand(op) for op in term.args]
        if isinstance(term.callee, FormatField):
            self.finish(term, format_value(term.callee, types[0], args[0], term.span.line))
            return
        if isinstance(term.callee, Raise):
            self.emit(self.raise_call(term.callee.error, types, args, term.span.line))
            return
        if isinstance(term.callee, Catch):
            assert term.destination is not None
            self.emit(self.catch_call(term.callee.errors, self.place(term.destination)[0]))
            return
        assert isinstance(term.callee, Intrinsic | FnDef)
        if term.callee in STATEMENTS:
            STATEMENTS[term.callee](self, term, types, args)
            return
        if term.callee is Intrinsic.REPR and types[0] == STR:
            self.unicode.add("repr")
        if term.callee in (Intrinsic.INT, Intrinsic.FLOAT) and types[0] == STR:
            self.unicode.add("int")
        elif term.callee in UNICODE:
            assert isinstance(term.callee, Intrinsic)
            self.unicode.add(term.callee.value)
        self.finish(term, call_value(term.callee, types, args, term.span.line))

    def finish(self, term: Call, value: str) -> None:
        if term.destination is None:
            self.emit(f"{value};")
            return
        self.emit(f"{self.place(term.destination)[0]} = {value};")

    def print_values(self, term: Call, types: list[Type], args: list[str]) -> None:
        *values, sep, end = zip(term.args, types, args, strict=True)
        for i, (_, t, v) in enumerate(values):
            if i:
                self.emit(print_text(*sep) + " tt_out_printed();")
            self.emit(print_call(t, v) + " tt_out_printed();")
        self.emit(print_text(*end) + " tt_out_printed();")

    def swap(self, term: Call, types: list[Type], args: list[str]) -> None:
        ct = ctype(types[0])
        self.emit(f"{{ {ct} tt_s = *{args[0]}; *{args[0]} = *{args[1]}; *{args[1]} = tt_s; }}")


ORDER = {"Lt": "TT_LT", "LtE": "TT_LE", "Gt": "TT_GT", "GtE": "TT_GE"}


def format_value(f: FormatField, t: Type, arg: str, line: int) -> str:
    spec, kind = f.spec, f.kind
    if spec is None:
        return convert(Intrinsic.STR, [t], [arg], line)
    ty = f"'{spec.type}'" if spec.type else "0"
    sep = f"'{spec.group}'" if spec.group else "0"
    alt = "true" if spec.alt else "false"
    if kind == "str":
        body = f"tt_fmt_cut({convert(Intrinsic.STR, [t], [arg], line)}, {spec.prec})"
    elif kind == "int" and spec.type not in FLOAT_TYPES:
        body = f"tt_fmt_int({arg}, {ty}, '{spec.sign}', {alt}, {sep}, {line})"
    else:
        body = f"tt_fmt_float((double)({arg}), {ty}, {spec.prec}, '{spec.sign}', {alt}, {sep})"
    if spec.width == 0:
        return body
    fill, size = c_string(spec.fill)
    return f"tt_fmt_pad({body}, {fill}, {size}, '{spec.align}', {spec.width}, {line})"


def str_build(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_str_build((tt_str *[]){{{', '.join(args)}}}, {len(args)})"


def sum_of(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_sum_{mangle(types[0])}({args[0]}, {args[1] if len(args) > 1 else '0'}, {line})"


def sorted_of(types: list[Type], args: list[str], line: int) -> str:
    t = types[0]
    return f"tt_sorted_{mangle(t)}({args[0]}, {args[1]}, {line})"


def keyed_of(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    keys, items = mangle(types[0]), mangle(types[1])
    if intrinsic in (Intrinsic.MIN_BY, Intrinsic.MAX_BY):
        return f"tt_take_{items}({args[1]}, tt_{intrinsic.value[:3]}_at_{keys}({args[0]}, {line}), {line})"
    rank = f"tt_rank_{keys}({args[0]}, {args[2]}, {line})"
    return f"tt_permute{'d' if intrinsic is Intrinsic.SORTED_BY else ''}_{items}({args[1]}, {rank})"


def split_of(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    sep = args[1] if len(types) > 1 and types[1] == STR else "NULL"
    limit = args[-1] if types[-1] == INT and len(types) > 1 else "-1"
    return f"tt_str_{intrinsic.value}({args[0]}, {sep}, {limit}, {line})"


def set_of(types: list[Type], args: list[str], line: int) -> str:
    t = types[0]
    if isinstance(t, SetT):
        return f"tt_copy_{mangle(t)}({args[0]})"
    if isinstance(t, ListT):
        return f"tt_sfrom_list_{mangle(SetT(t.elem))}({args[0]})"
    return f"tt_sfrom_text_{mangle(SetT(STR))}({args[0]})"


def set_operation(intrinsic: Intrinsic, types: list[Type], args: list[str], line: int) -> str:
    m = mangle(types[0])

    def call(name: str, i: int, first: str) -> str:
        listed = "_L" if isinstance(types[i], ListT) else ""
        return f"tt_{name}_{m}{listed}({first}, {args[i]})"

    if intrinsic not in SET_CHAINS:
        return f"({', '.join(call(intrinsic.value, i, args[0]) for i in range(1, len(args)))})"
    out = call(intrinsic.value, 1, args[0])
    for i in range(2, len(args)):
        out = call(f"{intrinsic.value}_more", i, f"{out}, {args[0]}")
    return out


def tuple_fields(t: Type, arg: str) -> list[tuple[Type, str]]:
    assert isinstance(t, TupleT)
    access = f"({arg})." if is_copy(t) else f"({arg})->"
    return [(e, f"{access}f{i}") for i, e in enumerate(t.elems)]


def tuple_concat(types: list[Type], args: list[str], line: int) -> str:
    fields: list[str] = []
    for t, arg in zip(types, args, strict=True):
        fields += [duplicate(e, x) for e, x in tuple_fields(t, arg)]
    joined = TupleT(tuple(e for t in types if isinstance(t, TupleT) for e in t.elems))
    return f"(({ctype(joined)}){{{', '.join(fields)}}})"


def value_test(op: str, t: Type, args: list[str]) -> str:
    a, b = (f"&({x})" if is_copy(t) else x for x in args)
    if op in ORDER:
        return f"tt_cmp_{mangle(t)}({a}, {b}, {ORDER[op]})"
    test = f"tt_eq_{mangle(t)}({a}, {b})"
    return test if op == "Eq" else f"(!{test})"


def same_item(t: Type, item: str, x: str, item_type: Type) -> str:
    if t != item_type:
        return f"(tt_cmp_if({x}, {item}) == 0)" if t == INT else f"(tt_cmp_fi({x}, {item}) == 0)"
    if isinstance(t, TupleT):
        return value_test("Eq", t, [item, x if is_copy(t) else f"&{x}"])
    return f"({item} == {x})" if is_copy(t) else f"tt_str_eq({item}, &{x})"


def length(types: list[Type], args: list[str], line: int) -> str:
    t, arg = types[0], args[0]
    if isinstance(t, TupleT):
        return constant(len(t.elems))
    if isinstance(t, DictT | SetT):
        return f"({arg})->used"
    return f"tt_str_len({arg})" if t == STR else f"({arg})->len"


def nonempty(types: list[Type], args: list[str], line: int) -> str:
    t, arg = types[0], args[0]
    if isinstance(t, TupleT):
        return constant(bool(t.elems))
    if isinstance(t, DictT | SetT):
        return f"({length(types, args, line)} > 0)"
    return f"(({arg})->len > 0)"


Render = str | Callable[[list[Type], list[str], int], str]
INTRINSICS: dict[Intrinsic, Render] = {
    **TEMPLATES,
    **{intrinsic: partial(convert, intrinsic) for intrinsic, *_ in CONVERSIONS},
    Intrinsic.LEN: length,
    Intrinsic.NONEMPTY: nonempty,
    Intrinsic.TUPLE_CONCAT: tuple_concat,
    Intrinsic.SUM: sum_of,
    Intrinsic.STR_BUILD: str_build,
    Intrinsic.SORTED: sorted_of,
    Intrinsic.SET_OF: set_of,
    **{i: partial(split_of, i) for i in (Intrinsic.SPLIT, Intrinsic.RSPLIT)},
    **{i: partial(set_operation, i) for i in SET_METHODS.values()},
    **{i: partial(keyed_of, i) for i in (Intrinsic.SORT_BY, Intrinsic.SORTED_BY, Intrinsic.MIN_BY, Intrinsic.MAX_BY)},
}
STATEMENTS = {Intrinsic.PRINT: FuncEmitter.print_values, Intrinsic.SWAP: FuncEmitter.swap}
UNICODE = {Intrinsic(name) for name in UNICODE_METHODS}


def downcast(text: str, t: ClassT | DynT) -> str:
    if isinstance(t, ClassT):
        return f"(*({ctype(t)} *)({text}).data)"
    return f"(({ctype(t)}){{{converted(t, t, text, False)}}})"


def boxed(target: DynT, source: Type, value: str) -> str:
    if isinstance(source, ClassT):
        return f"tt_box_{source.name}_as_{target.name}({value})"
    return f"(({ctype(target)}){{{converted(target, source, value, False)}}})"


def converted(target: DynT, source: Type, value: str, borrowed: bool) -> str:
    vt = f"(const tt_vt_{target.name} *)"
    if isinstance(source, DynT):
        return f"{vt}({value}).vt, ({value}).data"
    assert isinstance(source, ClassT) and borrowed
    return f"{vt}&tt_vi_{source.name}, &({value})"


def call_value(callee: Intrinsic | FnDef, types: list[Type], args: list[str], line: int) -> str:
    if isinstance(callee, FnDef) and callee.virtual:
        recv, rest = args[0], args[1:]
        return f"({recv})->vt->m_{callee.name.rpartition('.')[2]}({', '.join([f'({recv})->data', *rest])})"
    if isinstance(callee, FnDef):
        return f"{c_function(callee.name)}({', '.join(args)})"
    render = INTRINSICS[callee]
    if isinstance(render, str):
        return render.format(*args, m=mangle(types[0]), line=line)
    return render(types, args, line)


def pow10_table() -> str:
    rows = []
    for k in range(-324, 293):
        num, den = (10**-k, 1) if k <= 0 else (1, 10**k)
        shift = ((-k * 913124641741) >> 38) - 125
        g = (num << max(-shift, 0)) // (den << max(shift, 0)) + 1
        rows.append(f"{{{g >> 63}ULL, {g & (2**63 - 1)}ULL}}")
    return f"static const uint64_t tt_pow10[{len(rows)}][2] = {{{', '.join(rows)}}};"


def generate(prog: Program, bodies: list[Body], glue: list[str] | None = None) -> str:
    out = [header(name) for name in RUNTIME]
    out.insert(RUNTIME.index("format.h"), pow10_table())
    found = collect_containers(prog, bodies)
    lists, dicts, sets, opts, tuples = found.lists, found.dicts, found.sets, found.opts, found.tuples
    values = struct_order(prog, [*(ClassT(name) for name in prog.class_order), *dicts, *sets, *opts, *tuples])
    named = {body.name: body for body in bodies}
    vt_typedefs, vt_structs = vtable_types(prog, named)
    out += [f"typedef struct {ctype(t)} {ctype(t)};" for t in [*lists, *values]] + vt_typedefs
    out += [f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};" for t in lists]
    out += vt_structs + [struct_def(prog, t) for t in values]
    helpers = [exception_functions(bodies), class_functions(prog), *map(list_functions, lists)]
    helpers.append(vtable_functions(prog, named))
    helpers += [*map(dict_functions, dicts), *map(set_functions, sets), shared_functions() if sets else []]
    boxed = prog.boxed()
    helpers += [opt_functions(t, is_boxed(t, boxed)) for t in opts]
    helpers += [*map(tuple_functions, tuples), *map(order_functions, [*lists, *tuples])]
    helpers += [shown_functions(t) for t in [STR, *lists, *values] if printable(t)]
    fields = prog.fields()
    helpers += [equality_functions(t, fields) for t in [*values, *lists]]
    literals = Literals()
    emitters = [FuncEmitter(prog, body, literals) for body in bodies]
    functions = [e.run() for e in emitters]
    shown = [item for t in [*lists, *dicts, *sets, *opts, *tuples] for item in components(t)]
    reprs = {"repr"} if sets or STR in shown + [t for f in fields.values() for t in f.values()] else set()
    unicode = definitions(set().union(reprs, *(e.unicode for e in emitters)))
    tail = [MAIN] if glue is None else glue
    instances = vtable_instances(prog)
    defs = used_definitions(
        [d for type_defs in helpers for d in type_defs], [*out, "\n".join(instances), *unicode, *functions, *tail]
    )
    out += map(prototype, defs)
    out += [e.prototype() + ";" for e in emitters]
    out += [*instances, *defs, *unicode]
    out.insert(0, literals.definition())
    return "\n".join([*out, *functions, *tail]) + "\n"

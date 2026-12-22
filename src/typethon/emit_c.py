from dataclasses import replace

from typethon import coroutines, generators
from typethon.c_types import (
    FOLD_DEFS,
    c_function,
    c_name,
    class_functions,
    collect_containers,
    ctype,
    drop,
    equality_functions,
    error_code,
    exception_code,
    exception_functions,
    is_boxed,
    list_functions,
    mangle,
    opt_functions,
    order_functions,
    prototype,
    raised_test,
    shown_functions,
    str_item,
    struct_def,
    struct_order,
    tuple_functions,
    union_functions,
    used_definitions,
    user_equality,
    user_less,
    zero,
)
from typethon.callables import closure_value, function_structs, thunks
from typethon.conversions import UNICODE_METHODS
from typethon.decimals import comparison as native_comparison
from typethon.dicts import dict_functions
from typethon.digest_c import digest_definitions
from typethon.enums import enum_functions
from typethon.format_spec import FormatField
from typethon.fs import FS_PREFIX
from typethon.generators import DONE, drop_function, resume_prototype
from typethon.headers import ASYNC, FS_HEADER, RUNTIME, header, native_headers
from typethon.intrinsics import (
    INTRINSICS,
    c_string,
    constant,
    format_value,
    rendered,
    same_item,
    tuple_fields,
    value_test,
)
from typethon.mir import (
    Aggregate,
    Assert,
    Await,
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
    Keep,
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
    Yield,
    is_reference,
    project_type,
)
from typethon.model_c import model_functions
from typethon.program import INIT, Extern, FnDef, Intrinsic, Program, SystemFn
from typethon.re_c import regex_functions
from typethon.sets import set_functions, shared_functions
from typethon.special import method_of, runs_user_code
from typethon.sqlite_c import rows_call, sqlite_functions, sqlite_runtime
from typethon.system import definitions as system_definitions
from typethon.system import needed as system_headers
from typethon.system import render as system_render
from typethon.types import (
    BOOL,
    BYTES,
    CATCH_ALL,
    COMPOUND,
    EXCEPTIONS,
    FLOAT,
    INT,
    NONE,
    NUMBERS,
    STR,
    TEXTS,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    EnumT,
    FnT,
    FrozenSetT,
    IterT,
    Kind,
    ListT,
    OptT,
    Prim,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    ancestors,
    components,
    is_copy,
    printable,
    temporal,
)
from typethon.unicode import definitions
from typethon.vtables import vtable_functions, vtable_instances, vtable_types
from typethon.web_c import web_main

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

SHOWN_BY = ("__repr__", "__str__")

MAIN = """int main(void) {
    char top;
    tt_runtime_init(&top);
    RUN
    tt_out_flush();
    tt_forget_raised();
    tt_check_allocs();
    if (tt_unwinding) tt_report();
    return 0;
}"""


SYSTEM_MAIN = MAIN.replace("int main(void)", "int main(int argc, char **argv)").replace(
    "tt_runtime_init(&top);", "tt_runtime_init(&top);\n    tt_args_set(argc, argv);"
)


def value_name(name: str | None) -> str:
    return f"tt_mv_{name}"


def run_main(prog: Program) -> str:
    main = prog.funcs.get("main")
    call = "tt_fn_main();" if main is not None else ""
    if main is not None and isinstance(main.ret, CoroT):
        call = f"tt_run_{mangle(main.ret)}(tt_fn_main());"
    return f"{c_function(INIT)}(); if (!tt_unwinding) {{ {call} tt_drop_values(); }}" if INIT in prog.funcs else call


def main_function(prog: Program, system: bool) -> list[str]:
    return [(SYSTEM_MAIN if system else MAIN).replace("RUN", run_main(prog))] if prog.web is None else web_main(prog)


def module_values(init: Body | None) -> list[str]:
    if init is None:
        return []
    held = [d for d in init.locals if d.kind is Kind.GLOBAL]
    statics = [f"static {ctype(d.ty)} {value_name(d.name)};" for d in held]
    released = " ".join(drop(d.ty, "&" + value_name(d.name)) for d in reversed(held) if d.owns_heap)
    return [*statics, f"static void tt_drop_values(void) {{ {released} }}"]


def comparison(op: str, t: Type, right_type: Type, left: str, right: str) -> str | None:
    native = native_comparison(op, t, right_type, left, right)
    if native is not None:
        return native
    if op in ("In", "NotIn"):
        found = membership(right_type, right, left, t)
        return found if op == "In" else f"(!{found})"
    if t in TEXTS and op in ("Eq", "NotEq"):
        return f"tt_str_eq({left}, {right})" if op == "Eq" else f"(!tt_str_eq({left}, {right}))"
    if t in TEXTS:
        return f"(tt_str_cmp({left}, {right}) {SYMBOLS[op]} 0)"
    if isinstance(t, COMPOUND):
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
    if t == BYTES and item_type == INT:
        return f"tt_bytes_has_byte({container}, {item})"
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


def print_text(operand: Operand, t: Type, v: str) -> str:
    if isinstance(operand, Constant) and isinstance(operand.value, str) and len(operand.value.encode()) == 1:
        return f"tt_out_char({operand.value.encode()[0]});"
    return print_call(t, v)


def print_call(t: Type, v: str) -> str:
    if isinstance(t, Prim) and t not in TEXTS:
        return f"tt_print_{t.name}({v});"
    return str_item(t, "&" + v if is_copy(t) else v)


class Literals:
    def __init__(self) -> None:
        self.offsets: dict[str | bytes, int] = {chr(c): c for c in range(128)}
        self.offsets[""] = 0
        self.size = 128

    def view(self, text: str | bytes) -> str:
        if isinstance(text, bytes) and text.isascii():
            text = text.decode("ascii")
        n = len(text if isinstance(text, bytes) else text.encode())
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
        self.systems: set[str] = set()
        self.lines: list[str] = []

    def local_type(self, local: int) -> str:
        decl = self.body.locals[local]
        if decl.nullable:
            assert isinstance(decl.ty, OptT)
            return ctype(decl.ty.inner) + " *"
        return ctype(decl.ty) + (" *" if decl.ref else "")

    def params(self) -> str:
        return ", ".join(f"{self.local_type(i)} _{i}" for i in range(1, self.body.arg_count + 1)) or "void"

    def prototype(self) -> str:
        ret = "void" if self.body.ret == NONE else self.local_type(0)
        return f"static {ret} {c_function(self.body.name)}({self.params()})"

    def blocks(self) -> list[str]:
        for b, block in enumerate(self.body.blocks):
            self.lines.append(f"bb{b}:;")
            for stmt in block.statements:
                self.statement(stmt)
            self.terminator(block.terminator)
        return self.lines

    def run(self) -> str:
        head = [self.prototype() + " {"]
        for i, decl in enumerate(self.body.locals):
            if (i == 0 and decl.ty == NONE) or 1 <= i <= self.body.arg_count or decl.kind is Kind.GLOBAL:
                continue
            head.append(f"    {self.local_type(i)} _{i};")
        return "\n".join(head + self.blocks() + ["}"])

    def emit(self, line: str) -> None:
        self.lines.append("    " + line)

    def var(self, local: int) -> str:
        decl = self.body.locals[local]
        if decl.kind is not Kind.GLOBAL:
            return self.slot(local)
        return f"(&{value_name(decl.name)})" if decl.ref else value_name(decl.name)

    def slot(self, local: int) -> str:
        return f"_{local}"

    def declarations(self) -> list[str]:
        return [self.prototype() + ";"]

    def place(self, p: Place) -> tuple[str, Type]:
        text = self.var(p.local)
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
                text = f"(*tt_at_{mangle(ty)}(&{text}, {self.var(proj.local)}))"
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
        return f"(*tt_lent_{mangle(ty)}({text}, &{zero(ty)}))", ty, projection[1:]

    def operand_type(self, op: Operand) -> Type:
        if isinstance(op, Constant):
            return op.ty
        return self.place(op.place)[1]

    def operand(self, op: Operand) -> str:
        if isinstance(op, Constant):
            return self.literals.view(op.value) if isinstance(op.value, str | bytes) else constant(op.value)
        if isinstance(op, Move) and op.place.projection[-1:] == (Field("val"),):
            base, outer = self.place(Place(op.place.local, op.place.projection[:-1]))
            if is_boxed(outer, self.boxed):
                return f"tt_take_{mangle(outer)}(&{base})"
        text, ty = self.place(op.place)
        cloned = isinstance(op, Copy) and not is_copy(ty) and not is_reference(self.body, op.place)
        return f"tt_copy_{mangle(ty)}(&{text})" if cloned else text

    def statement(self, stmt: Statement) -> None:
        if isinstance(stmt, Delete | Keep):
            return
        if isinstance(stmt, Drop):
            text, ty = self.place(stmt.place)
            freed = self.freed(stmt.place, text, ty)
            self.emit(freed if stmt.flag is None else f"if ({self.var(stmt.flag)}) {freed}")
            return
        dest, ty = self.place(stmt.place)
        rv = stmt.rvalue
        if isinstance(rv, Ref) and rv.view is not None:
            self.emit(f"{dest} = {self.viewed_ref(rv.view, *self.place(rv.place))};")
        elif isinstance(rv, Ref):
            self.emit(f"{dest} = &{self.place(rv.place)[0]};")
        elif isinstance(rv, Lookup):
            table, t = self.place(rv.place)
            self.emit(f"{dest} = tt_lend_{mangle(t)}(&{table}, {self.operand(rv.key)});")
        elif self.body.locals[stmt.place.local].nullable and not stmt.place.projection:
            self.emit(f"{dest} = NULL;")
        elif isinstance(rv, Aggregate) and isinstance(rv.ty, ListT | DictT | SetT):
            self.literal(dest, rv.ty, rv.operands)
        else:
            self.emit(f"{dest} = {self.rvalue(rv)};")

    def freed(self, place: Place, text: str, ty: Type) -> str:
        if self.body.locals[place.local].shallow and not place.projection:
            return f"tt_free(({text}).data);"
        return drop(ty, "&" + text)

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

    def viewed_ref(self, view: OptT | DynT | UnionT | FnT, source: str, t: Type) -> str:
        if isinstance(view, FnT):
            return f"&({source}).head"
        return f"&({ctype(view)}){{{self.viewed(view, t, source)}}}"

    def viewed(self, view: OptT | DynT | UnionT, t: Type, source: str) -> str:
        if isinstance(view, DynT):
            return converted(view, t, source, True)
        if isinstance(view, UnionT):
            if t in view.members:
                return variant(view, t, source)
            member = self.base_member(view, t)
            return variant(view, member, f"({ctype(member)}){{{self.viewed(member, t, source)}}}")
        if view.inner != t:
            assert isinstance(view.inner, DynT | UnionT)
            return f"true, ({ctype(view.inner)}){{{self.viewed(view.inner, t, source)}}}"
        return f"true, &({source})" if is_boxed(view, self.boxed) else f"true, {source}"

    def base_member(self, view: UnionT, t: Type) -> DynT:
        bases = {name: c.base for name, c in self.prog.classes.items() if c.base is not None}
        lineage = ancestors(t.name, bases) if isinstance(t, ClassT | DynT) else []
        return next(m for m in view.members if isinstance(m, DynT) and m.name in lineage)

    def read_place(self, rv: Len | ClassTest) -> str:
        text = self.place(rv.place)[0]
        if isinstance(rv, Len):
            return f"{text}.len"
        low, high = self.ranges[rv.cls]
        return f"tt_isa((const tt_vt *)({text}).vt, {low}, {high})"

    def aggregate(self, rv: Aggregate, values: str) -> str:
        if isinstance(rv.ty, ClosureT):
            return closure_value(rv.ty, values)
        if isinstance(rv.ty, DynT):
            return boxed(rv.ty, self.operand_type(rv.operands[0]), values)
        if isinstance(rv.ty, OptT) and rv.operands:
            return f"tt_some_{mangle(rv.ty)}({values})"
        if isinstance(rv.ty, UnionT):
            return f"(({ctype(rv.ty)}){{{variant(rv.ty, self.operand_type(rv.operands[0]), values)}}})"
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
            nothing = "NULL" if self.body.locals[0].ref is not None else zero(self.body.ret)
            self.emit("return;" if self.body.ret == NONE else f"return {nothing};")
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
        return exception_code(self.prog, name)

    def catch_call(self, errors: tuple[str, ...], held: str) -> str:
        if CATCH_ALL in errors:
            return f"{{ tt_unwinding = false; {held} = tt_take(); }}"
        test = raised_test(self.prog, errors)
        return f"if ({test}) {{ tt_unwinding = false; {held} = tt_take(); }}"

    def raise_call(self, name: str | None, types: list[Type], args: list[str], line: int) -> str:
        if name is None:
            return f"tt_reraise({args[0]});"
        code = self.exception_code(name)
        if types and isinstance(types[0], ClassT):
            return f"tt_throw_{mangle(types[0])}({args[0]}, {line});"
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
        if isinstance(term.callee, SystemFn):
            self.systems.add(term.callee.name)
            listed = next((t for t in types if isinstance(t, ListT)), INT)
            self.finish(term, system_render(term.callee.name, types, args, mangle(listed), term.span.line))
            return
        assert isinstance(term.callee, Intrinsic | FnDef | Extern)
        if term.callee in STATEMENTS:
            STATEMENTS[term.callee](self, term, types, args)
            return
        if (term.callee is Intrinsic.REPR and types[0] == STR) or term.callee is Intrinsic.POPITEM:
            self.unicode.add("repr")
        if term.callee in (Intrinsic.INT, Intrinsic.FLOAT) and types[0] == STR:
            self.unicode.add("int")
        elif term.callee in UNICODE and types[0] != BYTES:
            assert isinstance(term.callee, Intrinsic)
            self.unicode.add(term.callee.value)
        self.finish(term, call_value(term.callee, types, args, term.span.line))

    def enum_of(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert term.destination is not None
        if types[0] == STR:
            self.unicode.add("repr")
        enum = self.place(term.destination)[1]
        self.finish(term, f"tt_enum_{mangle(enum)}({args[0]}, {term.span.line})")

    def exception_name(self, term: Call, types: list[Type], args: list[str]) -> None:
        names = [*EXCEPTIONS, *self.prog.exceptions]
        tests = "".join(f'({args[0]})->error == {self.exception_code(n)} ? "{n}" : ' for n in names)
        self.finish(term, f'tt_str_cstr({tests}"Exception")')

    def model_loads(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert term.destination is not None
        model = self.place(term.destination)[1]
        self.finish(term, f"tt_model_loads_{mangle(model)}({args[0]}, {term.span.line})")

    def sqlite_rows(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert term.destination is not None and isinstance(term.callee, Intrinsic)
        result = self.place(term.destination)[1]
        self.finish(term, rows_call(term.callee, result, args, term.span.line))

    def finish(self, term: Call, value: str) -> None:
        if term.destination is None:
            self.emit(f"{value};")
            return
        text, ty = self.place(term.destination)
        if isinstance(ty, CoroT) and ty.boxed:
            value = f"tt_box_{mangle(coroutines.unboxed(ty))}({value})"
        self.emit(f"{text} = {value};")

    def shown_by_user(self, t: Type) -> bool:
        return runs_user_code(self.prog.funcs, self.prog.classes, t, SHOWN_BY)

    def print_value(self, t: Type, v: str) -> str:
        if not self.shown_by_user(t):
            return print_call(t, v)
        return f"{{ tt_str s = tt_str_of_{mangle(t)}({v}); if (!tt_unwinding) tt_print_str(&s); tt_drop_str(&s); }}"

    def print_values(self, term: Call, types: list[Type], args: list[str]) -> None:
        *values, sep, end = zip(term.args, types, args, strict=True)
        guard = "if (!tt_unwinding) " if any(self.shown_by_user(t) for _, t, _ in values) else ""
        shown = [text for _, t, v in values for text in (print_text(*sep), self.print_value(t, v))][1:]
        for text in [*shown, print_text(*end)]:
            self.emit(f"{guard}{{ {text} }} tt_out_printed();" if guard else f"{text} tt_out_printed();")

    def swap(self, term: Call, types: list[Type], args: list[str]) -> None:
        ct = ctype(types[0])
        self.emit(f"{{ {ct} tt_s = *{args[0]}; *{args[0]} = *{args[1]}; *{args[1]} = tt_s; }}")


class FrameEmitter(FuncEmitter):
    def __init__(self, prog: Program, body: Body, literals: Literals) -> None:
        super().__init__(prog, body, literals)
        t = prog.funcs[body.name].ret
        assert isinstance(t, IterT | CoroT)
        self.frame = t

    def slot(self, local: int) -> str:
        return f"g->_{local}"

    def creation_prototype(self) -> str:
        return f"static {ctype(self.frame)} {c_function(self.body.name)}({self.params()})"

    def creation(self) -> str:
        return coroutines.creation(self.frame, self.creation_prototype(), self.body.arg_count)

    def owned(self) -> list[tuple[int, Type]]:
        return [(i, d.ty) for i, d in enumerate(self.body.locals[1 : self.body.arg_count + 1], 1) if d.owns_heap]

    def struct(self) -> str:
        first = int(isinstance(self.frame, IterT))
        held = [(i, d) for i, d in enumerate(self.body.locals) if i >= first]
        fields = [f"{self.local_type(i)} _{i}" for i, d in held if d.ty != NONE and d.kind is not Kind.GLOBAL]
        return coroutines.struct_def(self.frame, fields)


class GeneratorEmitter(FrameEmitter):
    @property
    def iterator(self) -> IterT:
        assert isinstance(self.frame, IterT)
        return self.frame

    def declarations(self) -> list[str]:
        t = self.iterator
        return [
            f"{self.creation_prototype()};",
            f"{resume_prototype(t)};",
            f"static void tt_drop_{mangle(t)}({ctype(t)} *g);",
        ]

    def run(self) -> str:
        t = self.iterator
        body = [*generators.dispatch(self.body, t.item), *self.blocks()]
        return "\n".join([self.creation(), f"{resume_prototype(t)} {{", *body, "}", drop_function(t, self.owned())])

    def finished(self) -> str:
        return f"g->state = {DONE}; return {zero(self.iterator.item)};"

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Yield):
            k = generators.suspensions(self.body).index(term) + 1
            self.emit(f"g->state = {k}; return {self.operand(term.value)};")
        elif isinstance(term, Return):
            self.emit(self.finished())
        elif isinstance(term, Resume):
            stop = raised_test(self.prog, ("StopIteration",))
            self.emit(f"if ({stop}) {{ tt_generator_raised(); }} {self.finished()}")
        else:
            super().terminator(term)


class CoroutineEmitter(FrameEmitter):
    @property
    def coroutine(self) -> CoroT:
        assert isinstance(self.frame, CoroT)
        return self.frame

    def declarations(self) -> list[str]:
        return [f"{self.creation_prototype()};", *coroutines.declarations(self.coroutine, self.body.ret)]

    def run(self) -> str:
        t, result = self.coroutine, self.body.ret
        waits = coroutines.suspensions(self.body)
        leaves = {b for b, a in waits if isinstance(f := self.place(a.future)[1], CoroT) and f.builtin}
        dispatch = coroutines.dispatch(self.body, leaves)
        step = [f"{coroutines.step_prototype(t)} {{", *dispatch, *self.blocks(), "}"]
        drops = coroutines.drop_function(t, self.owned(), result)
        return "\n".join([self.creation(), *step, coroutines.poll_function(t), drops, *coroutines.glue(t, result)])

    def awaiting(self, term: Await) -> None:
        k = [a for _, a in coroutines.suspensions(self.body)].index(term) + 1
        fut, t = self.place(term.future)
        assert isinstance(t, CoroT)
        pointer = fut if t.boxed else f"&{fut}"
        limit = None if term.timeout is None else f"&{self.place(term.timeout)[0]}"
        waiting = f"g->state = {k}; return false;"
        if limit is not None:
            stopped = f'{drop(t, "&" + fut)} tt_raise(TT_TIMEOUT_ERROR, "", {term.span.line}); goto bb{term.unwind};'
            interrupted = f"{{ {stopped} }}" if t.builtin else "tt_limit_interrupt(task);"
            self.emit(f"if (({limit})->due == 0) {{ {stopped} }}")
            self.emit(f"if (tt_limit_reached({limit}, task)) {interrupted}")
        self.emit(f"if (!tt_poll_{mangle(coroutines.unboxed(t))}({pointer}, task)) {{ {waiting} }}")
        if limit is not None:
            self.emit(f"tt_limit_raise({limit}, {term.span.line});")
        self.emit(f"if (tt_unwinding) goto bb{term.unwind};")
        for line in self.awaited(term, t, fut, pointer):
            self.emit(line)
        self.emit(f"goto bb{term.target};")

    def awaited(self, term: Await, t: CoroT, fut: str, pointer: str) -> list[str]:
        if term.destination is None:
            return [] if t.builtin else [f"({pointer})->state = {coroutines.TAKEN};"]
        dest, result = self.place(term.destination)
        if not t.builtin:
            return [f"{dest} = ({pointer})->_0;", f"({pointer})->state = {coroutines.TAKEN};"]
        if t.func == "asyncio.join":
            assert term.unwind is not None
            return coroutines.taken_join(dest, fut, result, term.unwind)
        return coroutines.taken_gather(dest, fut, result, t.parts)

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Await):
            self.awaiting(term)
        elif isinstance(term, Return):
            self.emit(f"g->state = {coroutines.DONE}; return true;")
        elif isinstance(term, Resume):
            self.emit(f"g->state = {coroutines.FAILED}; return true;")
        else:
            super().terminator(term)


STATEMENTS = {
    Intrinsic.PRINT: FuncEmitter.print_values,
    Intrinsic.SWAP: FuncEmitter.swap,
    Intrinsic.ENUM_OF: FuncEmitter.enum_of,
    Intrinsic.EXCEPTION_NAME: FuncEmitter.exception_name,
    Intrinsic.MODEL_LOADS: FuncEmitter.model_loads,
    Intrinsic.SQLITE_ONE: FuncEmitter.sqlite_rows,
    Intrinsic.SQLITE_ALL: FuncEmitter.sqlite_rows,
    Intrinsic.SQLITE_MANY: FuncEmitter.sqlite_rows,
}
UNICODE = {Intrinsic(name) for name in UNICODE_METHODS}


def downcast(text: str, t: ClassT | DynT) -> str:
    if isinstance(t, ClassT):
        return f"(*({ctype(t)} *)({text}).data)"
    return f"(({ctype(t)}){{{converted(t, t, text, False)}}})"


def boxed(target: DynT, source: Type, value: str) -> str:
    if isinstance(source, ClassT):
        return f"tt_box_{c_name(source.name)}_as_{c_name(target.name)}({value})"
    return f"(({ctype(target)}){{{converted(target, source, value, False)}}})"


def variant(t: UnionT, member: Type, value: str) -> str:
    i = t.members.index(member)
    return f"{i}, .m{i} = {value}"


def converted(target: DynT, source: Type, value: str, borrowed: bool) -> str:
    vt = f"(const tt_vt_{c_name(target.name)} *)"
    if isinstance(source, DynT):
        return f"{vt}({value}).vt, ({value}).data"
    assert isinstance(source, ClassT) and borrowed
    return f"{vt}&tt_vi_{c_name(source.name)}, &({value})"


def call_value(callee: Intrinsic | FnDef | Extern, types: list[Type], args: list[str], line: int) -> str:
    if isinstance(callee, FnDef) and callee.virtual:
        recv, rest = args[0], args[1:]
        return f"({recv})->vt->m_{callee.name.rpartition('.')[2]}({', '.join([f'({recv})->data', *rest])})"
    if isinstance(callee, FnDef):
        return f"{c_function(callee.name)}({', '.join(args)})"
    if isinstance(callee, Extern):
        return f"{callee.name}({', '.join([*args, str(line)])})"
    return rendered(INTRINSICS[callee], types, args, line)


def emitter(prog: Program, body: Body, literals: Literals) -> FuncEmitter:
    func = prog.funcs.get(body.name)
    if func is not None and func.coroutine:
        return CoroutineEmitter(prog, body, literals)
    generator = func is not None and func.generator
    return (GeneratorEmitter if generator else FuncEmitter)(prog, body, literals)


def frame_structs(emitters: list[FrameEmitter]) -> list[str]:
    by_type: dict[Type, FrameEmitter] = {e.frame: e for e in emitters}
    order: list[FrameEmitter] = []

    def visit(e: FrameEmitter) -> None:
        if e in order:
            return
        for decl in e.body.locals:
            if decl.ref is None and decl.ty in by_type:
                visit(by_type[decl.ty])
        order.append(e)

    for e in emitters:
        visit(e)
    typedefs = [f"typedef struct {ctype(e.frame)} {ctype(e.frame)};" for e in order]
    boxes = [
        f"typedef {ctype(e.frame)} *{ctype(replace(e.frame, boxed=True))};" for e in order if isinstance(e.frame, CoroT)
    ]
    return typedefs + boxes + [e.struct() for e in order]


def pow10_table() -> str:
    rows = []
    for k in range(-324, 293):
        num, den = (10**-k, 1) if k <= 0 else (1, 10**k)
        shift = ((-k * 913124641741) >> 38) - 125
        g = (num << max(-shift, 0)) // (den << max(shift, 0)) + 1
        rows.append(f"{{{g >> 63}ULL, {g & (2**63 - 1)}ULL}}")
    return f"static const uint64_t tt_pow10[{len(rows)}][2] = {{{', '.join(rows)}}};"


def assembled(definitions: list[str], functions: list[str]) -> str:
    native = native_headers("\n".join([*definitions, *functions]))
    at = definitions.index(header("format.h")) + 1
    definitions[at:at] = native
    return "\n".join([*definitions, *functions]) + "\n"


def runtime() -> list[str]:
    out = [header(name) for name in RUNTIME]
    out.insert(RUNTIME.index("format.h"), pow10_table())
    return out


RUNTIME_END = len(RUNTIME) + 1


def system_support(emitters: list[FuncEmitter]) -> tuple[list[str], list[str]]:
    used = set().union(*(e.systems for e in emitters))
    if not used:
        return [], []
    return [header(name) for name in system_headers(used)], system_definitions(ctype, mangle)


def uses_fs(bodies: list[Body]) -> bool:
    calls = [b.terminator for body in bodies for b in body.blocks if isinstance(b.terminator, Call)]
    return any(isinstance(c.callee, Extern) and c.callee.name.startswith(FS_PREFIX) for c in calls)


def optional_headers(prog: Program, bodies: list[Body]) -> list[str]:
    waits = any(f.coroutine for f in prog.funcs.values())
    return [*([FS_HEADER] if uses_fs(bodies) else []), *(ASYNC if waits else [])]


def user_equal(prog: Program) -> frozenset[str]:
    return frozenset(name for name in prog.classes if method_of(prog.funcs, name, "__eq__") is not None)


def generate(prog: Program, bodies: list[Body], glue: list[str] | None = None) -> str:
    out = [*runtime(), *sqlite_runtime(prog), *map(header, optional_headers(prog, bodies))]
    found = collect_containers(prog, bodies)
    lists, dicts, sets, opts, tuples = found.lists, found.dicts, found.sets, found.opts, found.tuples
    frozens = [t for t in sets if isinstance(t, FrozenSetT)]
    roots: list[Type] = [
        *(ClassT(name) for name in prog.class_order),
        *dicts,
        *(t for t in sets if t not in frozens),
        *opts,
        *tuples,
        *found.unions,
    ]
    values = struct_order(prog, roots)
    named = {body.name: body for body in bodies}
    vt_typedefs, vt_structs = vtable_types(prog, named)
    plain = [t for t in lists if not isinstance(t, VarTupleT)]
    fn_types, fn_structs = function_structs(prog, bodies)
    out += [f"typedef struct {ctype(t)} {ctype(t)};" for t in [*plain, *values, *fn_types] if not temporal(t)]
    out += vt_typedefs
    out += [f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};" for t in plain]
    out += vt_structs + [struct_def(prog, t) for t in values if not temporal(t)] + fn_structs
    lesser, equal = user_less(prog), user_equal(prog)
    helpers = [exception_functions(bodies), class_functions(prog), *(list_functions(t, equal, lesser) for t in lists)]
    helpers.append(vtable_functions(prog, named))
    helpers += [*map(dict_functions, dicts), *map(set_functions, sets), shared_functions() if sets else []]
    boxed = prog.boxed()
    helpers += [opt_functions(t, is_boxed(t, boxed)) for t in opts]
    helpers += [*map(tuple_functions, tuples), *map(order_functions, [*lists, *tuples])]
    helpers += [*map(union_functions, found.unions), FOLD_DEFS]
    enums = [EnumT(name) for name in prog.enums]
    helpers += [shown_functions(t) for t in [STR, BYTES, *enums, *lists, *values, *frozens] if printable(t)]
    helpers += [enum_functions(e) for e in prog.enums.values()]
    fields = prog.fields()
    wrapped = user_equality(prog)
    helpers += [equality_functions(t, fields, wrapped) for t in [*values, *lists, *frozens]]
    literals = Literals()
    emitters = [emitter(prog, body, literals) for body in bodies]
    out += frame_structs([e for e in emitters if isinstance(e, FrameEmitter)])
    functions = [e.run() for e in emitters]
    shown = [item for t in [*lists, *dicts, *sets, *opts, *tuples, *found.unions] for item in components(t)]
    reprs = {"repr"} if sets or STR in shown + [t for f in fields.values() for t in f.values()] else set()
    models = [*model_functions(prog, bodies), *sqlite_functions(prog, bodies)]
    digest = digest_definitions(functions, prog.web is not None)
    matching = regex_functions(prog)
    unicode = definitions(set().union(reprs, {"repr"} if models else (), *(e.unicode for e in emitters)))
    out[RUNTIME_END:RUNTIME_END], system_helpers = system_support(emitters)
    helpers.append(system_helpers)
    init = named.get(INIT)
    tail = main_function(prog, bool(system_helpers)) if glue is None else glue
    statics = module_values(init)
    instances = vtable_instances(prog)
    defs = used_definitions(
        [d for type_defs in helpers for d in type_defs],
        [*out, "\n".join(instances), *unicode, *statics, *models, *matching, *functions, *tail],
    )
    out += map(prototype, defs)
    out += [line for e in emitters for line in e.declarations()]
    out += thunks(prog, bodies)
    out += [*instances, *defs, *unicode, *statics, *models, *digest, *matching]
    return assembled([literals.definition(), *out], [*functions, *tail])

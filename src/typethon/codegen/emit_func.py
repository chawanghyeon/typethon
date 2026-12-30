from collections.abc import Mapping, Sequence
from itertools import zip_longest

from typethon.codegen import coroutines, unions
from typethon.codegen.c_names import c_function, c_name, ctype, mangle, printed_name, table_name
from typethon.codegen.callables import box_value, closure_value
from typethon.codegen.error_codes import error_code, error_test, exception_code, raised_test
from typethon.codegen.exceptions import GROUP_CALLS, KEY_KINDS, make_call
from typethon.codegen.intrinsics import (
    INTRINSICS,
    beyond_limit,
    c_string,
    constant,
    format_value,
    held_or_null,
    narrowed,
    rendered,
    same_item,
    tuple_fields,
    value_test,
)
from typethon.codegen.shown import str_item
from typethon.codegen.structs import in_box, is_boxed
from typethon.codegen.traces import Sites
from typethon.codegen.values import declared_type, drop, held_as, zero
from typethon.diagnostics.errors import WORD, reworded
from typethon.middle.conversions import UNICODE_METHODS
from typethon.middle.exceptions import ancestors
from typethon.middle.format_spec import FormatField
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import DerivedCall, Libraries
from typethon.middle.limits import Limit
from typethon.middle.program import DerivedFn, Extern, FnDef, Inline, Program
from typethon.middle.special import ancestry, runs_user_code, showing
from typethon.middle.types import (
    BOOL,
    BYTES,
    CATCH_ALL,
    COMPOUND,
    EXCEPTION,
    FLOAT,
    INT,
    NONE,
    NUMBER,
    NUMBERS,
    STR,
    TEXTS,
    AsyncIterT,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    FnT,
    Kind,
    ListT,
    OptT,
    Prim,
    SetT,
    Type,
    UnionT,
    class_number,
    is_copy,
    is_record,
    members_of,
    opaque_rules,
    parted,
)
from typethon.mir.body import (
    Aggregate,
    Assert,
    Assign,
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
    Make,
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
    nodes,
    project_type,
    replaced,
)

CORE_DERIVED = {**unions.CONVERSIONS, **GROUP_CALLS, **coroutines.TASK_CALLS}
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


def value_name(name: str | None) -> str:
    return f"tt_mv_{name}"


def comparison(op: str, t: Type, right_type: Type, left: str, right: str) -> str | None:
    if op in ("In", "NotIn"):
        found = membership(right_type, right, left, t)
        return found if op == "In" else f"(!{found})"
    rules = opaque_rules(t, right_type)
    if rules is not None:
        return rules.order(op, t, right_type, left, right) or value_test(op, t, [left, right])
    if t in TEXTS and op in ("Eq", "NotEq"):
        return f"tt_str_eq({left}, {right})" if op == "Eq" else f"(!tt_str_eq({left}, {right}))"
    if t in TEXTS:
        return f"(tt_str_cmp({left}, {right}) {SYMBOLS[op]} 0)"
    if isinstance(t, COMPOUND | BoxFnT):
        return value_test(op, t, [left, right])
    return None


def membership(t: Type, container: str, item: str, item_type: Type) -> str:
    if isinstance(t, DictT | SetT):
        return f"tt_has_{mangle(t)}({container}, {item})"
    if isinstance(t, ListT):
        exact = "" if t.elem == item_type else "_mixed"
        return f"tt_in{exact}_{mangle(t)}({container}, {item})"
    if parted(t):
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
    if isinstance(t, Prim) and is_copy(t) and not is_record(t):
        return f"tt_print_{t.name}({v});"
    return str_item(t, "&" + v if is_copy(t) else v)


WORDS_AFTER = r"\000" * 16
POOL_STEP = 1 << 14


class Literals:
    def __init__(self, renames: Mapping[str, str] | None = None) -> None:
        self.renames = dict(renames or {})
        self.offsets: dict[str | bytes, int] = {chr(c): c for c in range(128)}
        self.offsets[""] = 0
        self.size = 128
        self.sites = Sites()

    def view(self, text: str | bytes) -> str:
        if isinstance(text, bytes) and text.isascii():
            text = text.decode("ascii")
        if self.renames and isinstance(text, str):
            text = reworded(WORD, text, self.renames)
        n = len(text if isinstance(text, bytes) else text.encode())
        if text not in self.offsets:
            self.offsets[text] = self.size
            self.size += n
        return f"tt_literal({self.offsets[text]}, {n}, {len(text)})"

    def definition(self) -> str:
        pool = " ".join(c_string(text)[0] for text in self.offsets if text)
        room = ((self.size + len(WORDS_AFTER)) // POOL_STEP + 1) * POOL_STEP
        return f'static const char tt_literals[{room}] = {pool} "{WORDS_AFTER}";'


def turns(body: Body) -> list[str]:
    polls = any(isinstance(node, Call) and node.callee is Intrinsic.INTERRUPT for node in nodes(body))
    return ["    TT_COUNTS_TURNS"] if polls else []


class FuncEmitter:
    def __init__(self, prog: Program, body: Body, literals: Literals, libraries: Libraries) -> None:
        self.prog = prog
        self.libraries = libraries
        self.body = body
        self.literals = literals
        self.fields = prog.fields()
        self.ranges = prog.class_ranges()
        self.boxed = prog.boxed()
        self.unicode: set[str] = set()
        self.helpers: dict[str, None] = {}
        self.derived: dict[str, None] = {}
        self.late: dict[str, None] = {}
        self.includes: dict[str, None] = {}
        self.asked: list[object] = []
        self.lines: list[str] = []
        self.inside = False
        self.lending: dict[int, str] = {}

    def local_type(self, local: int) -> str:
        return declared_type(self.body.locals[local])

    def params(self) -> str:
        return ", ".join(f"{self.local_type(i)} _{i}" for i in range(1, self.body.arg_count + 1)) or "void"

    def declared(self, local: int) -> str:
        lasting = "static " if self.body.locals[local].kind is Kind.ABSENT else ""
        return f"{lasting}{self.local_type(local)} _{local}"

    def prototype(self, inside: bool = False) -> str:
        ret = "void" if self.body.ret == NONE else self.local_type(0)
        return f"static {ret} {c_function(self.body.name)}{'__inside' if inside else ''}({self.params()})"

    def guarded(self, uses: str) -> str:
        nothing, taken = self.body.ret == NONE, range(1, self.body.arg_count + 1)
        call = f"{c_function(self.body.name)}__inside({', '.join(f'_{i}' for i in taken)});"
        owned = [drop(self.body.locals[i].ty, f"&_{i}") for i in taken if self.body.locals[i].owns_heap]
        lines = [
            f"if (tt_in_library) {{ {call} return; }}" if nothing else f"if (tt_in_library) return {call}",
            f"if (!tt_py_take{uses}) {{ tt_py_pass(); {' '.join(owned)} "
            f"return{'' if nothing else f' {zero(self.body.ret)}'}; }}",
            "tt_in_library = true;",
            call if nothing else f"{self.local_type(0)} r = {call}",
            f"tt_in_library = false; tt_py_give{uses};",
            "}" if nothing else "return r; }",
        ]
        return "\n    ".join([f"{self.prototype()} {{", *lines])

    def blocks(self) -> list[str]:
        for b, block in enumerate(self.body.blocks):
            self.lines.append(f"bb{b}:;")
            stored = replaced(self.body.locals, block.statements)
            for k, stmt in enumerate(block.statements):
                if k in stored:
                    self.replace(stmt)
                elif k + 1 not in stored:
                    self.statement(stmt)
            self.terminator(block.terminator)
        return self.lines

    def run(self) -> str:
        head = [self.prototype(self.inside) + " {", *turns(self.body)]
        for i, decl in enumerate(self.body.locals):
            if (i == 0 and decl.ty == NONE) or 1 <= i <= self.body.arg_count or decl.kind is Kind.GLOBAL:
                continue
            head.append(f"    {self.declared(i)};")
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
        return [f"{self.prototype(inside)};" for inside in ((False, True) if self.inside else (False,))]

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
                text = text if ty == proj.ty else downcast(text, proj.ty)
            elif isinstance(proj, Index):
                text = f"(*tt_at_{mangle(ty)}(&{text}, {self.var(proj.local)}))"
            elif parted(ty):
                text = f"{text}.f{proj.name}"
            elif isinstance(ty, ClassT):
                text = f"{text}.f_{proj.name}"
            elif isinstance(ty, DynT):
                field = ctype(project_type(ty, proj, self.fields))
                text = f"(*({field} *)((char *)({text}).data + ({text}).vt->o_{proj.name}))"
            else:
                text = self.wrapped_part(text, ty, proj.name)
            ty = project_type(ty, proj, self.fields)
        return text, ty

    def wrapped_part(self, text: str, ty: Type, name: str) -> str:
        if isinstance(ty, UnionT) and name != "tag":
            return f"{text}.{name}[0]"
        return f"(*{text}.{name})" if name == "val" and is_boxed(ty, self.boxed) else f"{text}.{name}"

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
        if isinstance(op, Move) and (taken := self.out_of_box(op.place)) is not None:
            return taken
        text, ty = self.place(op.place)
        cloned = isinstance(op, Copy) and not is_copy(ty) and not is_reference(self.body, op.place)
        return f"tt_copy_{mangle(ty)}(&{text})" if cloned else text

    def out_of_box(self, place: Place) -> str | None:
        if not place.projection or not isinstance(step := place.projection[-1], Field):
            return None
        base, outer = self.place(Place(place.local, place.projection[:-1]))
        if step.name == "val" and is_boxed(outer, self.boxed):
            return f"tt_take_{mangle(outer)}(&{base})"
        if isinstance(outer, UnionT) and in_box(self.place(place)[1], self.boxed):
            return f"tt_take{step.name.removeprefix('m')}_{mangle(outer)}(&{base})"
        return None

    def is_absent(self, stmt: Statement) -> bool:
        return isinstance(stmt, Assign) and self.body.locals[stmt.place.local].kind is Kind.ABSENT

    def statement(self, stmt: Statement) -> None:
        if isinstance(stmt, Delete | Keep) or self.is_absent(stmt):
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
            self.emit(f"{dest} = {self.reference(stmt.place, rv.place)};")
        elif isinstance(rv, Lookup):
            table, t = self.place(rv.place)
            self.emit(f"{dest} = tt_lend_{mangle(t)}(&{table}, {self.operand(rv.key)});")
        elif self.body.locals[stmt.place.local].nullable and not stmt.place.projection:
            self.emit(f"{dest} = NULL;")
        elif isinstance(rv, Aggregate) and isinstance(rv.ty, ListT | DictT | SetT):
            self.literal(dest, rv.ty, rv.operands)
        else:
            self.emit(f"{dest} = {self.rvalue(rv)};")

    def replace(self, stmt: Statement) -> None:
        dest, ty = self.place(stmt.place)
        self.emit(f"{{ {ctype(ty)} tt_old = {dest};")
        self.statement(stmt)
        self.emit(drop(ty, "&tt_old") + " }")

    def reference(self, dest: Place, lent: Place) -> str:
        source, t = self.place(lent)
        if dest.projection or not self.body.locals[dest.local].nullable or not isinstance(t, OptT):
            return f"&{source}"
        if self.body.locals[lent.local].nullable and lent.projection == (Deref(),):
            return self.var(lent.local)
        return f"{source}.has ? {'' if is_boxed(t, self.boxed) else '&'}{source}.val : NULL"

    def freed(self, place: Place, text: str, ty: Type) -> str:
        if self.body.locals[place.local].shallow and not place.projection:
            held = f"{mangle(ty)}(&{text})"
            return f"tt_drop_lent_{held};" if isinstance(ty, DictT) else f"tt_free(tt_block_{held});"
        return drop(ty, "&" + text)

    def unary(self, rv: UnaryOp) -> str:
        return f"({UNARY[rv.op]}{self.operand(rv.operand)})"

    def binary(self, rv: BinaryOp) -> str:
        t, right = map(self.operand_type, (rv.left, rv.right))
        a, b = map(self.operand, (rv.left, rv.right))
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
            return f"&({source})->head" if isinstance(t, BoxFnT) else f"&({source}).head"
        return f"&({ctype(view)}){{{self.viewed(view, t, source)}}}"

    def viewed(self, view: OptT | DynT | UnionT, t: Type, source: str) -> str:
        if isinstance(view, DynT):
            return converted(view, t, source, True)
        if isinstance(view, UnionT):
            if t in view.members:
                return variant(view, t, f"&({source})" if in_box(t, self.boxed) else f"{{{source}}}")
            member = self.base_member(view, t)
            return variant(view, member, f"{{({ctype(member)}){{{self.viewed(member, t, source)}}}}}")
        if view.inner != t:
            assert isinstance(view.inner, DynT | UnionT)
            return f"true, ({ctype(view.inner)}){{{self.viewed(view.inner, t, source)}}}"
        return f"true, &({source})" if is_boxed(view, self.boxed) else f"true, {source}"

    def base_member(self, view: UnionT, t: Type) -> DynT:
        lineage = ancestry(self.prog.classes, t.name) if isinstance(t, ClassT | DynT) else []
        return next(m for m in view.members if isinstance(m, DynT) and m.name in lineage)

    def read_place(self, rv: Len | ClassTest) -> str:
        text, ty = self.place(rv.place)
        if isinstance(rv, Len):
            return f"{text}.len"
        if ty == EXCEPTION:
            return f"({error_test(self.prog, (rv.cls,), text)})"
        low, high = self.ranges[rv.cls]
        return f"tt_isa((const tt_vt *)({text}).vt, {low}, {high})"

    def aggregate(self, rv: Aggregate, values: str) -> str:
        if isinstance(rv.ty, ClosureT):
            return closure_value(rv.ty, values)
        if isinstance(rv.ty, BoxFnT) and rv.func is not None:
            return box_value(rv.ty, rv.func, values)
        if isinstance(rv.ty, DynT):
            return boxed(rv.ty, self.operand_type(rv.operands[0]), values)
        if isinstance(rv.ty, OptT) and rv.operands:
            return f"tt_some_{mangle(rv.ty)}({values})"
        if isinstance(rv.ty, UnionT):
            return held_as(rv.ty, self.operand_type(rv.operands[0]), values)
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
        if not isinstance(t, ListT):
            after = " if (tt_unwinding) tt_out_of_memory();"
        else:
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
            polls = term.callee is Intrinsic.INTERRUPT
            if not polls:
                self.call(term)
            if term.unwind is not None and not isinstance(term.callee, Catch):
                failed = f"tt_poll_interrupt({term.span.line})" if polls else "tt_unwinding"
                self.emit(
                    f"if ({failed}) {{ {self.passed(term)}{self.discard(term.destination)}goto bb{term.unwind}; }}"
                )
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
        if is_copy(ty) or ty == NONE or (not dest.projection and self.body.locals[dest.local].ref):
            return ""
        dropped = drop(ty, "&" + text)
        if isinstance(ty, ListT | DictT | SetT) or not self.finalized(ty):
            return dropped + " "
        return f"tt_never_made = true; {dropped} tt_never_made = false; "

    def finalized(self, t: Type) -> bool:
        return runs_user_code(self.prog.funcs, self.prog.classes, t, ("__del__",))

    def raised(self, term: Assert) -> str:
        literal, _ = c_string(term.message)
        if term.unwind is None:
            return f"tt_panic({literal}, {term.span.line});"
        return (
            f"tt_raise({error_code(term.error)}, {literal}, {term.span.line}); {self.site(term)}goto bb{term.unwind};"
        )

    def exception_code(self, name: str) -> str:
        return exception_code(self.prog, name)

    def catch_call(self, errors: tuple[str, ...], held: str, guard: str, missed: str) -> str:
        taken = f"tt_unwinding = false; {held} = tt_take(); tt_caught(&{held});"
        if CATCH_ALL in errors:
            return taken
        tests = [raised_test(self.prog, errors)] if errors else []
        return f"if (!({' || '.join([*tests, *([guard] if guard else [])])})) {{ {missed} }} {taken}"

    def site(self, term: Call | Assert | Await) -> str:
        return self.literals.sites.passed(self.body.name, term.span)

    def passed(self, term: Call) -> str:
        again = isinstance(term.callee, Raise) and term.callee.bare
        return "" if again else self.blamed(term) + self.site(term)

    def blamed(self, term: Call) -> str:
        func = self.prog.funcs.get(term.callee.name) if isinstance(term.callee, FnDef) else None
        raised_there = func is not None and func.node.lineno < 1 <= term.span.line
        return f"tt_blame({term.span.line}); " if raised_there else ""

    def raise_call(self, callee: Raise, types: list[Type], args: list[str], line: int) -> str:
        chained = callee.chain == "from"
        cause, given = (held_or_null(types[-1], args[-1]), len(args) - 1) if chained else ("NULL", len(args))
        raised = self.raised_call(callee.error, types[:given], args[:given], line)
        if callee.error is None and not callee.bare:
            raised += " tt_raised.origin = 0;"
        if not callee.chain:
            return raised
        return f"{{ bool tt_was = tt_unwinding; {raised} if (!tt_was) tt_chain_from({cause}); }}"

    def raised_call(self, name: str | None, types: list[Type], args: list[str], line: int) -> str:
        if name is None:
            return f"tt_reraise({args[0]});"
        code = self.exception_code(name)
        keyed = bool(types) and isinstance(types[0], ClassT) and (class_number(types[0]) or types[0].rules.key != "")
        if types and isinstance(types[0], ClassT | DynT) and not keyed:
            return f"tt_throw_{mangle(types[0])}({args[0]}, {line});"
        if not args:
            return f'tt_raise({code}, "{name}", {line}); tt_raised.key = TT_NO_ARGS;'
        if "KeyError" not in ancestors(name, self.prog.exceptions) and types[0] != INT:
            return f"tt_raise_str({code}, *{args[0]}, {line});"
        return f"tt_key_error_{printed_name(types[0])}({args[0]}, {line}); tt_raised.error = {code};"

    def made_exception(self, name: str, types: list[Type], args: list[str]) -> str:
        keyed = bool(types) and ("KeyError" in ancestors(name, self.prog.exceptions) or types[0] == INT)
        key = KEY_KINDS.get(types[0]) if keyed else None
        return make_call(self.prog, name, args[0] if args else None, key)

    def call(self, term: Call) -> None:
        types = [self.operand_type(op) for op in term.args]
        args = [self.operand(op) for op in term.args]
        if id(term) in self.lending:
            self.emit(f"tt_py_lends = (tt_py_bits){self.lending[id(term)]};")
        special = CALLS.get(type(term.callee))
        if special is not None:
            special(self, term, types, args)
            return
        assert isinstance(term.callee, Intrinsic | FnDef | Inline)
        if isinstance(term.callee, Inline):
            self.limited(term, args, term.callee.limits)
        if term.callee in STATEMENTS:
            STATEMENTS[term.callee](self, term, types, args)
            return
        if term.callee in (Intrinsic.INT, Intrinsic.FLOAT) and types[0] in (STR, BYTES):
            self.unicode.add("int")
        elif term.callee in UNICODE and types[0] != BYTES:
            assert isinstance(term.callee, Intrinsic)
            self.unicode.add(term.callee.value)
        self.finish(term, call_value(term.callee, types, args, term.span.line))

    def enum_of(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert term.destination is not None
        enum = self.place(term.destination)[1]
        self.finish(term, f"tt_enum_{mangle(enum)}({args[0]}, {term.span.line})")

    def exception_name(self, term: Call, types: list[Type], args: list[str]) -> None:
        self.finish(term, f"TT_ERROR_NAME({args[0]})")

    def formatted(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert isinstance(term.callee, FormatField)
        self.finish(term, format_value(term.callee, types[0], args[0], term.span.line))

    def raising(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert isinstance(term.callee, Raise)
        self.emit(self.raise_call(term.callee, types, args, term.span.line))

    def made(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert isinstance(term.callee, Make)
        self.finish(term, self.made_exception(term.callee.error, types, args))

    def caught(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert isinstance(term.callee, Catch) and term.destination is not None
        guard = "" if term.callee.guard is None else self.derived_value(term.callee.guard, term, types, BOOL, args)
        assert term.unwind is not None or CATCH_ALL in term.callee.errors
        missed = f"goto bb{term.unwind};"
        self.emit(self.catch_call(term.callee.errors, self.place(term.destination)[0], guard, missed))

    def native_call(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert isinstance(term.callee, Extern)
        self.includes.update(dict.fromkeys(self.libraries.includes.get(term.callee.name, ())))
        limits = self.libraries.limits.get(term.callee.name, ())
        self.limited(term, args, limits)
        cut = [narrowed(arg, limit) for arg, limit in zip_longest(args, limits)]
        self.finish(term, call_value(term.callee, types, cut, term.span.line))

    def limited(self, term: Call, args: Sequence[str], limits: Sequence[Limit | None]) -> None:
        for arg, limit in zip(args, limits, strict=False):
            if limit is not None:
                beyond = beyond_limit(arg, limit, term.span.line)
                self.emit(f"if ({beyond}) {{ {self.passed(term)}goto bb{term.unwind}; }}")

    def derived_call(self, term: Call, types: list[Type], args: list[str]) -> None:
        assert isinstance(term.callee, DerivedFn)
        result = NONE if term.destination is None else self.place(term.destination)[1]
        self.finish(term, self.derived_value(term.callee, term, types, result, args))

    def derived_value(self, callee: DerivedFn, term: Call, types: list[Type], result: Type, args: list[str]) -> str:
        name = callee.name
        emit = CORE_DERIVED[name] if name in CORE_DERIVED else self.libraries.derived[name].emit
        call = DerivedCall(types, result, args, term.span.line, self.prog, callee.given, callee.types, callee.words)
        made = emit(call)
        self.late.update(dict.fromkeys(made.late))
        self.helpers.update(dict.fromkeys(made.helpers))
        self.derived.update(dict.fromkeys(made.definitions))
        self.includes.update(dict.fromkeys(made.includes))
        self.asked += made.asks
        self.limited(term, args, made.limits)
        self.unicode |= {"int"} if name == NUMBER and {STR, BYTES} & {*members_of(types[0])} else set()
        return made.call

    def finish(self, term: Call, value: str) -> None:
        if term.destination is None:
            self.emit(f"{value};")
            return
        text, ty = self.place(term.destination)
        if isinstance(ty, CoroT) and ty.boxed:
            value = f"tt_box_{mangle(coroutines.unboxed(ty))}({value})"
        elif isinstance(ty, AsyncIterT):
            value = f"tt_box_{mangle(ty)}({value})"
        self.emit(f"{text} = {value};")

    def object_copy(self, term: Call, types: list[Type], args: list[str]) -> None:
        value = call_value(Intrinsic.COPY, types, args, term.span.line)
        if not self.finalized(types[0]):
            self.finish(term, value)
            return
        self.emit("tt_copies_objects = true;")
        self.finish(term, value)
        self.emit("tt_copies_objects = false;")

    def deep_copy(self, term: Call, types: list[Type], args: list[str]) -> None:
        self.emit("tt_rebuilds_sets = true;")
        self.object_copy(term, types, args)
        self.emit("tt_rebuilds_sets = false;")

    def shown_by_user(self, t: Type) -> bool:
        return bool(showing(self.prog, t))

    def print_value(self, t: Type, v: str) -> str:
        if t == EXCEPTION or not self.shown_by_user(t):
            return print_call(t, v)
        return (
            f"{{ tt_str s = tt_str_of_{printed_name(t)}({v}); if (!tt_unwinding) tt_print_str(&s); tt_drop_str(&s); }}"
        )

    def print_values(self, term: Call, types: list[Type], args: list[str]) -> None:
        *values, sep, end = zip(term.args, types, args, strict=True)
        guard = "if (!tt_unwinding) " if any(self.shown_by_user(t) for _, t, _ in values) else ""
        shown = [text for _, t, v in values for text in (print_text(*sep), self.print_value(t, v))][1:]
        for text in [*shown, print_text(*end)]:
            self.emit(f"{guard}{{ {text} }} tt_out_printed();" if guard else f"{text} tt_out_printed();")

    def swap(self, term: Call, types: list[Type], args: list[str]) -> None:
        ct = ctype(types[0])
        self.emit(f"{{ {ct} tt_s = *{args[0]}; *{args[0]} = *{args[1]}; *{args[1]} = tt_s; }}")


CALLS = {
    FormatField: FuncEmitter.formatted,
    Raise: FuncEmitter.raising,
    Make: FuncEmitter.made,
    Catch: FuncEmitter.caught,
    DerivedFn: FuncEmitter.derived_call,
    Extern: FuncEmitter.native_call,
}
STATEMENTS = {
    Intrinsic.PRINT: FuncEmitter.print_values,
    Intrinsic.SWAP: FuncEmitter.swap,
    Intrinsic.DEEPCOPY: FuncEmitter.deep_copy,
    Intrinsic.SHALLOW_COPY: FuncEmitter.object_copy,
    Intrinsic.ENUM_OF: FuncEmitter.enum_of,
    Intrinsic.EXCEPTION_NAME: FuncEmitter.exception_name,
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
    if isinstance(source, DynT):
        return f"tt_dyn_as_{c_name(target.name)}((const tt_vt *)({value}).vt), ({value}).data"
    assert isinstance(source, ClassT) and borrowed
    return f"{table_name(source.name, target.name)}(), &({value})"


def call_value(callee: Intrinsic | FnDef | Extern | Inline, types: list[Type], args: list[str], line: int) -> str:
    if isinstance(callee, FnDef) and callee.virtual:
        recv, rest = args[0], args[1:]
        return f"({recv})->vt->m_{callee.name.rpartition('.')[2]}({', '.join([f'({recv})->data', *rest])})"
    if isinstance(callee, FnDef):
        return f"{c_function(callee.name)}({', '.join(args)})"
    if isinstance(callee, Extern):
        return f"{callee.name}({', '.join([*args, str(line)])})"
    if isinstance(callee, Inline):
        return callee.c.format(*args, line=line)
    return rendered(INTRINSICS[callee], types, args, line)

from typethon.codegen.c_types import ctype, exception_code, live_entry, mangle, passed, variants
from typethon.codegen.headers import SQLITE, header
from typethon.middle.program import Intrinsic, Program
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    STR,
    DictT,
    Fields,
    ListT,
    OptT,
    TupleT,
    Type,
    UnionT,
    listed_item,
    show,
)
from typethon.mir.body import Body, Call, Constant, Operand, place_type

NATIVE_ERRORS = (
    "InterfaceError",
    "DatabaseError",
    "DataError",
    "OperationalError",
    "IntegrityError",
    "InternalError",
    "ProgrammingError",
)
PACKING = (Intrinsic.SQLITE_PACK, Intrinsic.SQLITE_PACKS)
FETCHING = (Intrinsic.SQLITE_ONE, Intrinsic.SQLITE_ALL, Intrinsic.SQLITE_MANY)
KINDS: dict[Type, int] = {INT: 1 << 1, FLOAT: 1 << 2, STR: 1 << 3, BYTES: 1 << 4}
NULL_KIND = 1 << 5
ITEMS: dict[Type, str] = {
    INT: "tt_sq_put_int(&t, *({p}));",
    BOOL: "tt_sq_put_int(&t, (int64_t)*({p}));",
    FLOAT: "tt_sq_put_float(&t, *({p}));",
    STR: "tt_sq_put_text(&t, {p}, TT_SQ_TEXT);",
    BYTES: "tt_sq_put_text(&t, {p}, TT_SQ_BLOB);",
}


def sqlite_runtime(prog: Program) -> list[str]:
    if not prog.sqlite:
        return []
    defines = [f"#define TT_SQ_{name.upper()} {exception_code(prog, name)}" for name in NATIVE_ERRORS]
    return ["\n".join(defines), header(SQLITE)]


def kinds(t: Type) -> int:
    base = t.inner if isinstance(t, OptT) else t
    return KINDS[base] | (NULL_KIND if isinstance(t, OptT) else 0)


def made(t: Type, cell: str) -> str:
    if isinstance(t, OptT):
        none = f"({ctype(t)}){{false}}"
        return f"(tt_sq_null({cell}) ? {none} : tt_some_{mangle(t)}({made(t.inner, cell)}))"
    if t in (INT, FLOAT):
        return f"{cell}->{'n' if t == INT else 'f'}"
    return f"tt_{'str' if t == STR else 'bytes'}_new({cell}->p, {cell}->n)"


def row_functions(t: TupleT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    cells = [f"(&c->cells[row * c->ncols + {i}])" for i in range(len(t.elems))]
    checks = " ".join(
        f'if (!tt_sq_expect(c, row, {i}, {kinds(e)}, "{show(e)}", line)) return false;' for i, e in enumerate(t.elems)
    )
    items = ", ".join(made(e, cell) for e, cell in zip(t.elems, cells, strict=True))
    columns = f"if (!tt_sq_columns(c, {len(t.elems)}, line)) return false;"
    return [
        f"static bool tt_sq_fits_{m}(tt_sq_cursor *c, int64_t row, int line) {{ {columns} {checks} return true; }}",
        f"static {ct} tt_sq_make_{m}(tt_sq_cursor *c, int64_t row) {{ return ({ct}){{{items}}}; }}",
    ]


def one_function(t: OptT) -> str:
    m, ct, tm = mangle(t), ctype(t), mangle(t.inner)
    return (
        f"static {ct} tt_sq_one_{m}(tt_sqlite *h, int line) {{ tt_sq_cursor *c = tt_sq_cursor_of(h); {ct} r = {{0}}; "
        f"if (!tt_sq_usable(c, line) || c->pos >= c->nrows || !tt_sq_fits_{tm}(c, c->pos, line)) return r; "
        f"return tt_some_{m}(tt_sq_make_{tm}(c, c->pos++)); }}"
    )


def many_function(t: ListT) -> str:
    m, ct, tm = mangle(t), ctype(t), mangle(t.elem)
    return (
        f"static {ct} tt_sq_many_{m}(tt_sqlite *h, int64_t size, int line) {{ "
        f"tt_sq_cursor *c = tt_sq_cursor_of(h); {ct} r = tt_new_{m}(0); if (!tt_sq_usable(c, line)) return r; "
        f"for (int64_t taken = 0; c->pos < c->nrows && (size <= 0 || taken < size); taken++) {{ "
        f"if (!tt_sq_fits_{tm}(c, c->pos, line)) {{ tt_drop_{m}(&r); return tt_new_{m}(0); }} "
        f"tt_push_{m}(&r, tt_sq_make_{tm}(c, c->pos++)); }} return r; }}"
    )


def fetch_functions(t: Type) -> list[str]:
    if isinstance(t, OptT):
        assert isinstance(t.inner, TupleT)
        return [*row_functions(t.inner), one_function(t)]
    assert isinstance(t, ListT) and isinstance(t.elem, TupleT)
    return [*row_functions(t.elem), many_function(t)]


def put_item(t: Type, ptr: str) -> str:
    if isinstance(t, OptT):
        inner = put_item(t.inner, f"&({ptr})->val")
        return f"if (({ptr})->has) {{ {inner} }} else {{ tt_sq_put_null(&t); }}"
    if isinstance(t, UnionT):
        return variants(t, lambda e, name: put_item(e, f"&({ptr})->{name}"), f"({ptr})->tag")
    return ITEMS[t].format(p=ptr)


def put_row(t: Type, ptr: str, depth: int) -> str:
    k = f"k{depth}"
    if isinstance(t, TupleT):
        items = " ".join(put_item(e, f"&({ptr})->f{i}") for i, e in enumerate(t.elems))
        return f"tt_sq_put_count(&t, {len(t.elems)}); {items}"
    if isinstance(t, ListT):
        each = put_item(t.elem, f"&({ptr})->data[{k}]")
        return f"tt_sq_put_count(&t, ({ptr})->len); for (int64_t {k} = 0; {k} < ({ptr})->len; {k}++) {{ {each} }}"
    assert isinstance(t, DictT)
    live = live_entry(f"&({ptr})->gone", k)
    each = f"tt_sq_put_key(&t, &({ptr})->keys.data[{k}]); {put_item(t.value, f'&({ptr})->vals.data[{k}]')}"
    loop = f"for (int64_t {k} = 0; {k} < ({ptr})->keys.len; {k}++)"
    return f"{{ int64_t n = 0; {loop} n += {live}; tt_sq_put_count(&t, n); {loop} if ({live}) {{ {each} }} }}"


def pack_function(t: Type, many: bool) -> str:
    decl, ptr = passed(t, "v")
    row = listed_item(t, many)
    shape = "'N'" if isinstance(row, DictT) else "'P'"
    if many:
        each = put_row(row, f"&{ptr}->data[i]", 1)
        body = f"tt_sq_put_head(&t, {shape}, {ptr}->len); for (int64_t i = 0; i < {ptr}->len; i++) {{ {each} }}"
    else:
        body = f"tt_sq_put_head(&t, {shape}, 1); {put_row(row, ptr, 0)}"
    head = f"static tt_bytes tt_sq_{'packs' if many else 'pack'}_{mangle(t)}({decl}, int line)"
    return f"{head} {{ tt_text t = {{0}}; {body} return tt_sq_packed(&t); }}"


def operand_type(body: Body, op: Operand, fields: Fields) -> Type:
    return op.ty if isinstance(op, Constant) else place_type(body, op.place, fields)


def call_functions(body: Body, term: Call, fields: Fields) -> list[str]:
    if term.callee in PACKING:
        return [pack_function(operand_type(body, term.args[0], fields), term.callee is Intrinsic.SQLITE_PACKS)]
    if term.callee in FETCHING and term.destination is not None:
        return fetch_functions(place_type(body, term.destination, fields))
    return []


def sqlite_functions(prog: Program, bodies: list[Body]) -> list[str]:
    if not prog.sqlite:
        return []
    fields = prog.fields()
    found: dict[str, None] = {}
    for body in bodies:
        for block in body.blocks:
            if isinstance(block.terminator, Call):
                found.update(dict.fromkeys(call_functions(body, block.terminator, fields)))
    return list(found)


def rows_call(callee: Intrinsic, result: Type, args: list[str], line: int) -> str:
    handle = f"&({args[0]})->f_h"
    if callee is Intrinsic.SQLITE_ONE:
        return f"tt_sq_one_{mangle(result)}({handle}, {line})"
    size = args[1] if callee is Intrinsic.SQLITE_MANY else "0"
    return f"tt_sq_many_{mangle(result)}({handle}, {size}, {line})"

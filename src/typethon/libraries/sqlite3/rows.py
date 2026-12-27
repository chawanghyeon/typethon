from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import live_entry, passed, variants
from typethon.libraries.sqlite3.prelude import SQLITE, SQLITE_ANY
from typethon.middle.library import CText, DerivedCall, ErrorNumber
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    JSONV,
    STR,
    DictT,
    ListT,
    OptT,
    TupleT,
    Type,
    UnionT,
    components,
    listed_item,
    parted,
    parts_of,
    show,
)

NATIVE_ERRORS = (
    "InterfaceError",
    "DatabaseError",
    "DataError",
    "OperationalError",
    "IntegrityError",
    "InternalError",
    "ProgrammingError",
)
KINDS: dict[Type, int] = {INT: 1 << 1, FLOAT: 1 << 2, STR: 1 << 3, BYTES: 1 << 4}
NULL_KIND = 1 << 5
ITEMS: dict[Type, str] = {
    INT: "tt_sq_put_int(&t, *({p}));",
    BOOL: "tt_sq_put_int(&t, (int64_t)*({p}));",
    FLOAT: "tt_sq_put_float(&t, *({p}));",
    STR: "tt_sq_put_text(&t, {p}, TT_SQ_TEXT);",
    BYTES: "tt_sq_put_text(&t, {p}, TT_SQ_BLOB);",
    JSONV: "tt_sq_put_any(&t, &({p})->f_$tree, line);",
}


def holds_any(t: Type) -> bool:
    return t == JSONV or any(map(holds_any, components(t)))


def headers_for(t: Type) -> tuple[str, ...]:
    return (SQLITE, SQLITE_ANY) if holds_any(t) else (SQLITE,)


def error_numbers(number: ErrorNumber) -> list[str]:
    defines = [f"#define TT_SQ_{name.upper()} {number(name)}" for name in NATIVE_ERRORS]
    return ["\n".join(defines)]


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
    if parted(t):
        parts = parts_of(t)
        items = " ".join(put_item(e, f"&({ptr})->f{i}") for i, e in enumerate(parts))
        return f"tt_sq_put_count(&t, {len(parts)}); {items}"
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


def pack(call: DerivedCall) -> CText:
    (t,) = call.types
    return CText(f"tt_sq_pack_{mangle(t)}({call.args[0]}, {call.line})", (pack_function(t, False),), headers_for(t))


def packs(call: DerivedCall) -> CText:
    (t,) = call.types
    return CText(f"tt_sq_packs_{mangle(t)}({call.args[0]}, {call.line})", (pack_function(t, True),), headers_for(t))


def one(call: DerivedCall) -> CText:
    text = f"tt_sq_one_{mangle(call.result)}(&({call.args[0]})->f_$h, {call.line})"
    return CText(text, tuple(fetch_functions(call.result)), (SQLITE,))


def many(call: DerivedCall) -> CText:
    size = call.args[1] if len(call.args) > 1 else "0"
    text = f"tt_sq_many_{mangle(call.result)}(&({call.args[0]})->f_$h, {size}, {call.line})"
    return CText(text, tuple(fetch_functions(call.result)), (SQLITE,))

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import drop, live_entry, passed, variants, zero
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
    VarTupleT,
    components,
    is_copy,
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
NULL_KIND = 1 << 5
KINDS: dict[Type, int] = {INT: 1 << 1, FLOAT: 1 << 2, STR: 1 << 3, BYTES: 1 << 4, JSONV: 0b1110 | NULL_KIND}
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


def made(t: Type, i: int | str) -> str:
    if isinstance(t, OptT):
        none = f"({ctype(t)}){{false}}"
        return f"(tt_sq_null(c, {i}) ? {none} : tt_some_{mangle(t)}({made(t.inner, i)}))"
    if t in (INT, FLOAT):
        return f"sqlite3_column_{'int64' if t == INT else 'double'}(c->st, {i})"
    if t == JSONV:
        return f"({ctype(t)}){{.f_$tree = tt_sq_any_cell(c, {i})}}"
    return f"tt_{'str' if t == STR else 'bytes'}_new(tt_sq_chars(c, {i}), sqlite3_column_bytes(c->st, {i}))"


def expected(t: Type, at: str) -> str:
    return f'if (!tt_sq_expect(c, {at}, {kinds(t)}, "{show(t)}", line)) return false;'


def row_functions(t: Type) -> list[str]:
    m, ct, width = mangle(t), ctype(t), "sqlite3_column_count(c->st)"
    each = f"for (int i = 0; i < {width}; i++)"
    if isinstance(t, TupleT):
        width = str(len(t.elems))
        checks = " ".join(expected(e, str(i)) for i, e in enumerate(t.elems))
        body = f"return ({ct}){{{', '.join(made(e, i) for i, e in enumerate(t.elems))}}};"
    elif isinstance(t, VarTupleT):
        checks = f"{each} {expected(t.elem, 'i')}"
        body = f"{ct} r = tt_new_{m}({width}); {each} tt_push_{m}(&r, {made(t.elem, 'i')}); return r;"
    else:
        checks = f"{each} {expected(t, 'i')}"
        body = f"return ({ct}){{.f_$tree = tt_sq_any_row(c)}};"
    columns = f"if (!tt_sq_columns(c, {width}, line)) return false;"
    return [
        f"static bool tt_sq_fits_{m}(tt_sq_cursor *c, int line) {{ {columns} {checks} return true; }}",
        f"static {ct} tt_sq_make_{m}(tt_sq_cursor *c) {{ {body} }}",
    ]


def one_function(t: Type) -> str:
    m, ct, tm = mangle(t), ctype(t), mangle(row_of(t))
    row = f"tt_sq_make_{tm}(c)"
    failed = "" if is_copy(t) else f"if (tt_unwinding) {{ {drop(t, '&r')} return {zero(t)}; }} "
    return (
        f"static {ct} tt_sq_one_{m}(tt_sqlite *h, int line) {{ "
        f"tt_sq_cursor *c = tt_sq_cursor_of(h); {ct} r = {zero(t)}; "
        f"if (!tt_sq_usable(c, line) || !c->st || !tt_sq_fits_{tm}(c, line)) return r; "
        f"r = {f'tt_some_{m}({row})' if isinstance(t, OptT) else row}; tt_sq_next(c, line); {failed}return r; }}"
    )


def many_function(t: ListT) -> str:
    m, ct, tm = mangle(t), ctype(t), mangle(t.elem)
    return (
        f"static {ct} tt_sq_many_{m}(tt_sqlite *h, int64_t size, int line) {{ "
        f"tt_sq_cursor *c = tt_sq_cursor_of(h); {ct} r = tt_new_{m}(0); if (!tt_sq_usable(c, line)) return r; "
        f"for (int64_t taken = 0; c->st && (size <= 0 || taken < size); taken++) {{ "
        f"if (tt_sq_fits_{tm}(c, line) && tt_push_{m}(&r, tt_sq_make_{tm}(c))) tt_sq_next(c, line); "
        f"if (tt_unwinding) {{ tt_drop_{m}(&r); return tt_new_{m}(0); }} }} return r; }}"
    )


def row_of(t: Type) -> Type:
    return t.inner if isinstance(t, OptT) else t.elem if isinstance(t, ListT) else t


def fetch_functions(t: Type) -> list[str]:
    return [*row_functions(row_of(t)), many_function(t) if isinstance(t, ListT) else one_function(t)]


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
    return CText(text, tuple(fetch_functions(call.result)), headers_for(call.result))


def many(call: DerivedCall) -> CText:
    size = call.args[1] if len(call.args) > 1 else "0"
    text = f"tt_sq_many_{mangle(call.result)}(&({call.args[0]})->f_$h, {size}, {call.line})"
    return CText(text, tuple(fetch_functions(call.result)), headers_for(call.result))

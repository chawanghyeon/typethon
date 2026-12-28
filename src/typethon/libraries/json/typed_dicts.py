import json

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.intrinsics import c_string
from typethon.libraries.json.crossing import Model, ModelField
from typethon.libraries.json.names import (
    CLOSE,
    COMMA,
    OPEN,
    define,
    put,
    read_head,
    reader,
    released,
    write_def,
    writer,
)
from typethon.middle.typed_keys import ORDER
from typethon.middle.types import ClassT, OptT


def each_key(steps: list[str], first: str = "") -> str:
    cases = " ".join(f"case {digit}: {step} break;" for digit, step in enumerate(steps, 1))
    walk = f"for (int64_t code = v->f_{ORDER}; code > 0 && !tt_unwinding; code >>= 4)"
    return f"{walk} {{ {first} switch (code & 15) {{ {cases} }} }}"


def key_read(f: ModelField, i: int) -> str:
    name, n = c_string(f.name)
    given = f"got[{i}] = {reader(f.type)}(v, &r.f_{f.name}, e, &at);"
    if not f.required and isinstance(f.type, OptT):
        some = f"r.f_{f.name} = tt_some_{mangle(f.type)}(x);"
        given = f"{ctype(f.type.inner)} x; got[{i}] = {reader(f.type.inner)}(v, &x, e, &at); if (got[{i}]) {some}"
    return f"if (name->len == {n} && memcmp(name->ptr, {name}, {n}) == 0) {{ digit = {i + 1}; {given} }}"


def missing_key(f: ModelField, i: int) -> str:
    return (
        f"if (!(seen & {1 << i})) {{ tt_loc at = {{loc, {c_string(f.name)[0]}, 0}}; "
        "tt_fail(e, &at, node, TT_ET_MISSING); ok = false; }"
    )


def typed_codec(t: ClassT, model: Model) -> list[str]:
    fields = model.fields
    reads = " else ".join(key_read(f, i) for i, f in enumerate(fields))
    missing = " ".join(missing_key(f, i) for i, f in enumerate(fields) if f.required)
    cleanup = released([(f.type, f"&r.f_{f.name}") for f in fields])
    read = (
        "if (node->kind != TT_JSON_OBJECT || node->attributes) { tt_fail(e, loc, node, TT_ET_DICT); return false; } "
        f"{ctype(t)} r = {{0}}; bool ok = true, got[{max(len(fields), 1)}] = {{false}}; int64_t count = 0, seen = 0; "
        "for (int64_t j = 0; j < node->len; j++) { const tt_json *name = &node->names[j]; "
        "tt_json *v = &node->items[j]; tt_loc at = tt_loc_key(loc, name); int64_t digit = 0; "
        f"if (name->kind == TT_JSON_STR) {{ {reads} }} "
        "if (!digit) { tt_fail(e, &at, v, TT_ET_EXTRA); ok = false; continue; } "
        "if (!got[digit - 1]) ok = false; seen |= INT64_C(1) << (digit - 1); "
        f"r.f_{ORDER} |= digit << (4 * count++); }} "
        f"{missing} if (!ok) {{ {cleanup} return false; }} "
        "e->fields = tt_v_fields(e, count); *out = r; return true;"
    )
    keys = [put(f"{json.dumps(f.name, ensure_ascii=False)}:") for f in fields]
    steps = [f"{key} {writer(f.type)}(out, &v->f_{f.name});" for key, f in zip(keys, fields, strict=True)]
    walk = each_key(steps, f"if (code != v->f_{ORDER}) {COMMA}")
    return [define(read_head(t), read), write_def(t, f"{OPEN} {walk} {CLOSE}")]

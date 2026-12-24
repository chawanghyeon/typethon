from collections.abc import Callable
from functools import partial

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import passed, zero
from typethon.libraries.json.crossing import JsonUse
from typethon.libraries.json.names import checked_name, model_loader, writer
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import (
    FROM_ANY,
    JSONV,
    KEEP_ANY,
    NONE,
    OPEN_ANY,
    TO_ANY,
    TO_ANY_OBJECTS,
    DictT,
    Type,
)


def writing(body: str) -> str:
    return f"tt_writing was = tt_writing_begin(); {body} tt_writing_set(&was);"


def to_any(objects: bool, call: DerivedCall) -> CText:
    t, target = call.types[0] if call.types else NONE, call.result
    name = f"tt_any_of_{mangle(t)}{'_objects' if objects else ''}{'' if target == JSONV else '_opt'}"
    kept = "r" if target == JSONV else f"tt_some_{mangle(target)}(r)"
    made = f"{ctype(JSONV)} r = {{0}}; r.f_text = tt_text_str(&out); r.f_objects = objects; return {kept};"
    param, value = ("", "") if t == NONE else passed(t, "v")
    write = 'tt_json_puts(&out, "null");' if t == NONE else f"{writer(t)}(&out, {value});"
    options = f"tt_json_python_floats = tt_json_keep = true; tt_json_objects = {str(objects).lower()};"
    body = f"bool objects; {writing(f'{options} {write} objects = tt_json_objects;')}"
    failed = f"if (tt_unwinding) {{ tt_free(out.ptr); return {zero(target)}; }}"
    head = f"static {ctype(target)} {name}({param + ', ' if param else ''}int line)"
    text = f"{head} {{ (void)line; tt_text out = {{0}}; {body} {failed} {made} }}"
    written = () if t == NONE else (t,)
    return CText(f"{name}({', '.join([*call.args, str(call.line)])})", (text,), asks=(JsonUse(written=written),))


def loaded(t: Type) -> str:
    return f"{model_loader(t)}(&v->f_text, true, v->f_objects, line)"


def from_any(name: str, t: Type) -> str:
    return f"static {ctype(t)} {name}({ctype(JSONV)} *v, int line) {{ return {loaded(t)}; }}"


def opened(name: str, t: Type) -> str:
    items, key = ("r.vals", "r.keys.data[i]") if isinstance(t, DictT) else ("r", "")
    loc = f'{key}.len == 3 && memcmp({key}.ptr, "loc", 3) == 0' if key else "false"
    marked = (
        f"for (int64_t i = 0; i < {items}.len; i++) {{ {ctype(JSONV)} *item = &{items}.data[i]; "
        "char first = item->f_text.len ? item->f_text.ptr[0] : 0; "
        "item->f_shared = first == '{' || first == '['; "
        f"item->f_tuples = tt_model_mode((int)v->f_tuples, {loc}); }}"
    )
    head = f"static {ctype(t)} {name}({ctype(JSONV)} *v, int line)"
    return f"{head} {{ {ctype(t)} r = {loaded(t)}; {marked} return r; }}"


def read(kind: str, write: Callable[[str, Type], str], call: DerivedCall) -> CText:
    t = call.result
    name = f"tt_any_{kind}_{checked_name(t)}"
    return CText(f"{name}({call.args[0]}, {call.line})", (write(name, t),), asks=(JsonUse(read=(t,), loaded=(t,)),))


def kept(call: DerivedCall) -> CText:
    return CText(f"tt_copy_{mangle(JSONV)}({call.args[0]})")


def dumps(call: DerivedCall) -> CText:
    t = call.types[0]
    asks = (JsonUse(written=(t,), dumped=(t,)),)
    return CText(f"tt_model_dumps_{mangle(t)}({', '.join(call.args)})", asks=asks)


def loads(call: DerivedCall) -> CText:
    t = call.result
    [text] = call.args
    given = f"&({text})->f_text, true, ({text})->f_objects" if call.types[0] == JSONV else f"{text}, false, false"
    return CText(f"{model_loader(t)}({given}, {call.line})", asks=(JsonUse(read=(t,), loaded=(t,)),))


CONVERSIONS = {
    TO_ANY: partial(to_any, False),
    TO_ANY_OBJECTS: partial(to_any, True),
    FROM_ANY: partial(read, "to", from_any),
    OPEN_ANY: partial(read, "open", opened),
    KEEP_ANY: kept,
}

import zlib
from collections.abc import Iterable

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.intrinsics import c_string
from typethon.codegen.values import drop
from typethon.libraries.json.crossing import Constraints
from typethon.middle.types import (
    DictT,
    EnumT,
    FrozenSetT,
    ListT,
    LitT,
    NamedT,
    OpaqueRules,
    OpaqueT,
    OptT,
    SetT,
    Type,
    VarTupleT,
    formats,
    is_copy,
    parted,
    parts_of,
    refinements,
    show,
)

JSON_TREE = OpaqueT("JsonTree", OpaqueRules())


def suffix(c: Constraints | None) -> str:
    if c is None or c == Constraints():
        return ""
    return f"_c{zlib.crc32(repr(c).encode()):08x}"


def refined(t: Type) -> str:
    marked = [*(r for r in refinements(t) if isinstance(r, LitT)), *formats(t)]
    return f"_l{zlib.crc32(repr(marked).encode()):08x}" if marked else ""


def checked_name(t: Type) -> str:
    return f"{mangle(t)}{refined(t)}"


def model_loader(t: Type) -> str:
    return f"tt_model_loads_{checked_name(t)}"


def reader(t: Type, c: Constraints | None = None) -> str:
    return f"tt_json_read_{checked_name(t)}{suffix(c)}"


def checker(t: Type, c: Constraints) -> str:
    return f"tt_json_check_{mangle(t)}{suffix(c)}"


def writer(t: Type) -> str:
    return f"tt_json_write_{mangle(t)}"


def text_reader(t: Type) -> str:
    return f"tt_text_read_{checked_name(t)}"


def texts_reader(t: Type) -> str:
    return f"tt_texts_read_{checked_name(t)}"


def define(head: str, body: str) -> str:
    return f"{head} {{ {body} }}"


def read_head(t: Type, c: Constraints | None = None) -> str:
    return f"static bool {reader(t, c)}(tt_json *node, {ctype(t)} *out, tt_errors *e, const tt_loc *loc)"


def write_def(t: Type, body: str) -> str:
    return f"static void {writer(t)}(tt_text *out, {ctype(t)} *v) {{ {body} }}"


def opening(t: Type) -> str:
    if not isinstance(t, EnumT | NamedT | OpaqueT):
        return ""
    return f"node = tt_json_opened(node, {c_string(t.name)[0]}); "


def codec(t: Type, read: str, write: str) -> list[str]:
    return [define(read_head(t), f"{opening(t)}{read}"), write_def(t, write)]


def dropped(t: Type, ptr: str) -> str:
    return "" if is_copy(t) else drop(t, ptr)


def released(held: list[tuple[Type, str]]) -> str:
    return " ".join(f"if (got[{i}]) {drop(t, ptr)}" for i, (t, ptr) in enumerate(held) if not is_copy(t))


def put(text: str) -> str:
    literal, n = c_string(text)
    return f"tt_text_put(out, {literal}, {n});"


OPEN, CLOSE, COMMA = put("{"), put("}"), put(",")


def text_def(t: Type) -> str:
    return define(
        f"static bool {text_reader(t)}(tt_str *text, {ctype(t)} *out, tt_errors *e, const tt_loc *loc)",
        f"tt_json n = tt_v_text_node(text); return {reader(t)}(&n, out, e, loc);",
    )


def expected_text(values: Iterable[object]) -> str:
    shown = [repr(v) for v in values]
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} or {shown[-1]}"


def label(t: Type) -> str:
    if isinstance(t, VarTupleT):
        return f"tuple[{label(t.elem)},...]"
    if isinstance(t, ListT | SetT):
        kind = "frozenset" if isinstance(t, FrozenSetT) else "set"
        return f"{'list' if isinstance(t, ListT) else kind}[{label(t.elem)}]"
    if isinstance(t, DictT):
        return f"dict[{label(t.key)},{label(t.value)}]"
    if parted(t):
        return f"tuple[{','.join(map(label, parts_of(t)))}]"
    if isinstance(t, OptT):
        return f"nullable[{label(t.inner)}]"
    shown = f"literal[{','.join(map(repr, t.values))}]" if isinstance(t, LitT) else show(t)
    return f"enum[{t.name}]" if isinstance(t, EnumT) else shown

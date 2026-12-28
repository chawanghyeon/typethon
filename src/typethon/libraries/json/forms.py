import ast
from collections.abc import Callable
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.json.calls import DEFAULT, VALUE
from typethon.libraries.json.hooks import hooked_call, hooks_given, refuse_outside, with_hooks
from typethon.middle.natives import built
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import anchor_of, placed, write_as
from typethon.syntax.calls import method_call, sole_argument, starred, visit_arguments
from typethon.syntax.expressions import (
    bool_literal,
    impure,
    is_held,
    is_none,
    named,
    same_expression,
    string_literal,
)
from typethon.syntax.import_forms import reads_module, unfold_imports
from typethon.syntax.new_nodes import called, called_method, constants_at, loaded
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, copied, walk

ANY = "typing.Any"
NO_PAIR = (
    '"object is not iterable"'
    if PYTHON >= 314
    else 'f"cannot convert dictionary update sequence element #{i} to a sequence"'
)
CALLED = {
    "$json_entries",
    "$json_lent_rows",
    "$json_lent_table",
    "$json_table",
    *(f"JsonValue.${name}" for name in ("alias", "is_kind", "is_null", "kind", "own_copy", "type_name")),
}
PRELUDE_IMPORTS = "from collections.abc import Iterator\nfrom typing import Self\nfrom typethon import inout, own\n"
JSON_VALUE_SOURCE = """
class JsonValue:
    def __init__(self, tree: own["JsonTree"], objects: bool = False, shared: bool = False) -> None:
        self.ttw__tree: JsonTree = tree
        self.ttw__objects: bool = objects
        self.ttw__shared: bool = shared

    @property
    def ttw__text(self) -> str:
        return ttw__native_json_text(self.ttw__tree)

    def __len__(self) -> int:
        if self.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_size(self.ttw__tree)

    def __bool__(self) -> bool:
        if self.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_truthy(self.ttw__tree)

    def __contains__(self, key: "JsonValue") -> bool:
        if self.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_has(self.ttw__tree, key.ttw__tree)

    def __getitem__(self, key: "JsonValue") -> "JsonValue":
        if self.ttw__objects:
            ttw__json_objects()
        return ttw__json_child(ttw__native_json_item(self.ttw__tree, key.ttw__tree))

    def __setitem__(self: inout[Self], key: "JsonValue", value: own["JsonValue"]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        ttw__native_json_set(self.ttw__tree, key.ttw__tree, value.ttw__tree)
        if value.ttw__objects:
            self.ttw__objects = True

    def __delitem__(self: inout[Self], key: "JsonValue") -> None:
        if self.ttw__shared:
            ttw__json_alias()
        ttw__native_json_unset(self.ttw__tree, key.ttw__tree)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, JsonValue):
            return NotImplemented
        if self.ttw__objects or other.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_alike(self.ttw__tree, other.ttw__tree)

    def __lt__(self, other: "JsonValue") -> bool:
        if self.ttw__objects or other.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_less(self.ttw__tree, other.ttw__tree)

    def __str__(self) -> str:
        if self.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_plain(self.ttw__tree)

    def __repr__(self) -> str:
        if self.ttw__objects:
            ttw__json_objects()
        return ttw__native_json_shown(self.ttw__tree)

    def ttw__is_null(self) -> bool:
        return ttw__native_json_null(self.ttw__tree)

    def ttw__kind(self) -> str:
        if self.ttw__objects or ttw__native_json_opaque(self.ttw__tree):
            ttw__json_objects()
        return ttw__native_json_kind(self.ttw__tree)

    def ttw__type_name(self) -> str:
        if self.ttw__objects or ttw__native_json_opaque(self.ttw__tree):
            ttw__json_objects()
        return ttw__native_json_class(self.ttw__tree)

    def ttw__is_kind(self, kinds: str) -> bool:
        if self.ttw__objects or ttw__native_json_opaque(self.ttw__tree):
            ttw__json_objects()
        return ttw__native_json_is(self.ttw__tree, kinds)

    def ttw__own_copy(self) -> "JsonValue":
        return JsonValue(ttw__native_json_same(self.ttw__tree), self.ttw__objects)

    def ttw__alias(self) -> "JsonValue":
        same = ttw__native_json_same(self.ttw__tree)
        return JsonValue(same, self.ttw__objects, ttw__native_json_nested(self.ttw__tree))

    def get(self, key: str, default: "JsonValue | None" = None) -> "JsonValue":
        if self.ttw__objects:
            ttw__json_objects()
        if default is None:
            return ttw__json_child(ttw__native_json_find(self.ttw__tree, key))
        return ttw__json_child(ttw__native_json_get(self.ttw__tree, key, default.ttw__tree))

    def __iter__(self) -> "Iterator[JsonValue]":
        if self.ttw__objects:
            ttw__json_objects()
        if self.ttw__kind() in ("int", "float", "bool", "NoneType"):
            raise TypeError(f"'{self.ttw__kind()}' object is not iterable")
        keyed = ttw__native_json_is(self.ttw__tree, "dict")
        for i in range(ttw__native_json_size(self.ttw__tree)):
            if keyed:
                yield ttw__json_child(ttw__native_json_name(self.ttw__tree, i))
            else:
                yield ttw__json_child(ttw__native_json_at(self.ttw__tree, i))

    def keys(self) -> list[str]:
        if self.ttw__objects:
            ttw__json_objects()
        return [ttw__native_json_key(self.ttw__tree, i) for i in range(ttw__native_json_size(self.ttw__tree))]

    def values(self) -> "list[JsonValue]":
        if self.ttw__objects:
            ttw__json_objects()
        return [ttw__json_kid(self, i) for i in range(ttw__native_json_size(self.ttw__tree))]

    def items(self) -> "list[tuple[str, JsonValue]]":
        if self.ttw__objects:
            ttw__json_objects()
        count = ttw__native_json_size(self.ttw__tree)
        return [(ttw__native_json_key(self.ttw__tree, i), ttw__json_kid(self, i)) for i in range(count)]

    def update(self: inout[Self], other: own["JsonValue"]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        ttw__native_json_update(self.ttw__tree, other.ttw__tree)
        if other.ttw__objects:
            self.ttw__objects = True

    def append(self: inout[Self], item: own["JsonValue"]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        ttw__native_json_append(self.ttw__tree, item.ttw__tree)
        if item.ttw__objects:
            self.ttw__objects = True

    def ttw__any_pop_or(self: inout[Self], key: str, default: "JsonValue") -> "JsonValue":
        if not ttw__native_json_keyed(self.ttw__tree, key):
            if self.ttw__shared:
                ttw__json_alias()
            return JsonValue(ttw__native_json_same(default.ttw__tree), default.ttw__objects)
        return self.pop(ttw__native_json_of(key))

    def pop(self: inout[Self], key: "JsonValue") -> "JsonValue":
        if self.ttw__shared:
            ttw__json_alias()
        kind = self.ttw__kind()
        if kind == "list" and ttw__native_json_size(self.ttw__tree) == 0:
            raise IndexError("pop from empty list")
        if kind == "list" and not ttw__native_json_within(self.ttw__tree, key.ttw__tree):
            raise IndexError("pop index out of range")
        if kind not in ("list", "dict"):
            ttw__json_lacks(kind, "pop")
        found = ttw__native_json_item(self.ttw__tree, key.ttw__tree)
        ttw__native_json_unset(self.ttw__tree, key.ttw__tree)
        return JsonValue(found, self.ttw__objects)

    def ttw__any_pop_last(self: inout[Self]) -> "JsonValue":
        if self.ttw__kind() == "dict":
            raise TypeError("pop expected at least 1 argument, got 0")
        return self.pop(JsonValue(ttw__native_json_tree("-1")))

    def ttw__any_insert(self: inout[Self], index: int, item: own["JsonValue"]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        if self.ttw__kind() != "list":
            ttw__json_lacks(self.ttw__kind(), "insert")
        ttw__native_json_insert(self.ttw__tree, index, item.ttw__tree)
        if item.ttw__objects:
            self.ttw__objects = True

    def ttw__any_extend(self: inout[Self], items: own["JsonValue"]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        if self.ttw__kind() != "list":
            ttw__json_lacks(self.ttw__kind(), "extend")
        for item in items:
            ttw__native_json_append(self.ttw__tree, item.ttw__tree)

    def ttw__any_remove(self: inout[Self], item: "JsonValue") -> None:
        if self.ttw__shared:
            ttw__json_alias()
        if self.ttw__kind() != "list":
            ttw__json_lacks(self.ttw__kind(), "remove")
        for i in range(ttw__native_json_size(self.ttw__tree)):
            found = ttw__native_json_at(self.ttw__tree, i)
            if ttw__native_json_alike(found, item.ttw__tree):
                ttw__native_json_unset(self.ttw__tree, ttw__native_json_tree(str(i)))
                return
        raise ValueError("list.remove(x): x not in list")

    def ttw__any_reverse(self: inout[Self]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        if self.ttw__kind() != "list":
            ttw__json_lacks(self.ttw__kind(), "reverse")
        made = ttw__native_json_tree("[]")
        for i in range(ttw__native_json_size(self.ttw__tree) - 1, -1, -1):
            ttw__native_json_append(made, ttw__native_json_at(self.ttw__tree, i))
        self.ttw__tree = made

    def ttw__any_clear(self: inout[Self]) -> None:
        if self.ttw__shared:
            ttw__json_alias()
        kind = self.ttw__kind()
        if kind not in ("list", "dict"):
            ttw__json_lacks(kind, "clear")
        self.ttw__tree = ttw__native_json_tree("[]" if kind == "list" else "{}")

    def ttw__any_setdefault(self: inout[Self], key: str, default: own["JsonValue"]) -> "JsonValue":
        if self.ttw__shared:
            ttw__json_alias()
        if self.ttw__kind() != "dict":
            ttw__json_lacks(self.ttw__kind(), "setdefault")
        if not ttw__native_json_keyed(self.ttw__tree, key):
            ttw__native_json_set(self.ttw__tree, ttw__native_json_of(key).ttw__tree, default.ttw__tree)
            if default.ttw__objects:
                self.ttw__objects = True
        return self.get(key)

    def ttw__is_flag(self, wanted: bool) -> bool:
        return self.ttw__is_kind("bool") and ttw__native_json_truthy(self.ttw__tree) == wanted

    def ttw__key_kind(self) -> str:
        kind = self.ttw__kind()
        if kind in ("dict", "list"):
            raise TypeError(f"unhashable type: '{kind}'")
        return kind

    def ttw__key_text(self) -> str | None:
        return ttw__native_json_plain(self.ttw__tree) if self.ttw__key_kind() == "str" else None

    def ttw__key_int(self) -> int | None:
        kind = self.ttw__key_kind()
        if kind == "float":
            real = ttw__native_json_real(self.ttw__tree)
            return int(real) if real.is_integer() and abs(real) < 9e18 else None
        return int(self) if kind in ("int", "bool") else None

    def ttw__any_count(self, item: "JsonValue") -> int:
        kind = self.ttw__kind()
        if kind == "str":
            return ttw__native_json_plain(self.ttw__tree).count(ttw__native_json_plain(item.ttw__tree))
        if kind not in ("list", "tuple"):
            ttw__json_lacks(kind, "count")
        size = ttw__native_json_size(self.ttw__tree)
        tree = item.ttw__tree
        return sum(1 for i in range(size) if ttw__native_json_alike(ttw__native_json_at(self.ttw__tree, i), tree))

    def ttw__getitem__(self, start: int | None, stop: int | None, step: int | None) -> "JsonValue":
        kind = self.ttw__kind()
        if kind == "str":
            text = ttw__native_json_plain(self.ttw__tree)
            return ttw__native_json_of("".join([text[i] for i in ttw__json_places(len(text), start, stop, step)]))
        if kind == "dict":
            raise TypeError("unhashable type: 'slice'")
        if kind not in ("list", "tuple"):
            raise TypeError(f"'{kind}' object is not subscriptable")
        made = ttw__native_json_tree("[]")
        for i in ttw__json_places(ttw__native_json_size(self.ttw__tree), start, stop, step):
            ttw__native_json_append(made, ttw__native_json_at(self.ttw__tree, i))
        return JsonValue(ttw__native_json_tuple(made) if kind == "tuple" else made)

    def __int__(self) -> int:
        kind = self.ttw__kind()
        if kind in ("str", "int"):
            return int(ttw__native_json_plain(self.ttw__tree))
        if kind == "bool":
            return int(ttw__native_json_truthy(self.ttw__tree))
        if kind == "float":
            return int(ttw__native_json_real(self.ttw__tree))
        raise TypeError(f"int() argument must be a string, a bytes-like object or a real number, not '{kind}'")

    def __float__(self) -> float:
        kind = self.ttw__kind()
        if kind == "str":
            return float(ttw__native_json_plain(self.ttw__tree))
        if kind in ("int", "bool", "float"):
            return ttw__native_json_real(self.ttw__tree)
        raise TypeError(f"float() argument must be a string or a real number, not '{kind}'")

    def __format__(self, spec: str) -> str:
        if spec == "":
            return str(self)
        kind = self.ttw__kind()
        if kind == "str":
            return format(ttw__native_json_plain(self.ttw__tree), spec)
        if kind == "int":
            return format(int(self), spec)
        if kind == "bool":
            return format(ttw__native_json_truthy(self.ttw__tree), spec)
        if kind == "float":
            return format(ttw__native_json_real(self.ttw__tree), spec)
        raise TypeError(f"unsupported format string passed to {kind}.__format__")


def ttw__json_lacks(kind: str, name: str) -> None:
    raise AttributeError(f"'{kind}' object has no attribute '{name}'")


def ttw__json_places(size: int, start: int | None, stop: int | None, step: int | None) -> list[int]:
    by = 1 if step is None else step
    if by == 0:
        raise ValueError("slice step cannot be zero")
    low, high = (0, size) if by > 0 else (-1, size - 1)
    first = (low if by > 0 else high) if start is None else max(low, min(start + size if start < 0 else start, high))
    last = (high if by > 0 else low) if stop is None else max(low, min(stop + size if stop < 0 else stop, high))
    return list(range(first, last, by))


def ttw__json_taken(value: inout[JsonValue], path: JsonValue) -> JsonValue:
    if value.ttw__shared:
        ttw__json_alias()
    return JsonValue(ttw__native_json_take(value.ttw__tree, path.ttw__tree), value.ttw__objects)


def ttw__json_placed(value: inout[JsonValue], path: JsonValue, part: JsonValue) -> None:
    ttw__native_json_place(value.ttw__tree, path.ttw__tree, part.ttw__tree)
    if part.ttw__objects:
        value.ttw__objects = True


def ttw__json_objects() -> None:
    raise TypeError(
        "an `Any` that holds a model or another typed object has no JSON value here: "
        "typethon keeps its JSON where CPython keeps the object"
    )


def ttw__json_alias() -> None:
    raise TypeError(
        "an item of an `Any` is changed in place: "
        "CPython shares it with the `Any` it was read from, typethon holds a copy"
    )


def ttw__json_child(tree: own["JsonTree"]) -> JsonValue:
    nested = ttw__native_json_nested(tree)
    return JsonValue(tree, False, nested)


def ttw__json_held(text: str) -> JsonValue:
    return JsonValue(ttw__native_json_tree(text))


def ttw__json_errors(text: str) -> JsonValue:
    return JsonValue(ttw__native_json_errors(text))


def ttw__json_kid(value: JsonValue, i: int) -> JsonValue:
    return ttw__json_child(ttw__native_json_value(value.ttw__tree, i))


def ttw__json_entries(value: JsonValue) -> dict[str, JsonValue]:
    if value.ttw__objects:
        ttw__json_objects()
    if value.ttw__kind() != "dict":
        raise TypeError(f"'{value.ttw__kind()}' object is not a mapping")
    count = ttw__native_json_size(value.ttw__tree)
    return {ttw__native_json_key(value.ttw__tree, i): ttw__json_kid(value, i) for i in range(count)}


def ttw__json_lent_table(table: dict[str, JsonValue]) -> dict[str, JsonValue]:
    return {key: item.ttw__alias() for key, item in table.items()}


def ttw__json_lent_rows(rows: list[JsonValue]) -> list[JsonValue]:
    return [item.ttw__alias() for item in rows]


def ttw__json_table(value: JsonValue) -> dict[str, JsonValue]:
    if value.ttw__kind() == "dict":
        return ttw__json_entries(value)
    made: dict[str, JsonValue] = {}
    for i, row in enumerate(value):
        if row.ttw__kind() not in ("list", "tuple", "dict", "str"):
            raise TypeError(NO_PAIR)
        parts = ttw__json_row(row)
        if len(parts) != 2:
            raise ValueError(f"dictionary update sequence element #{i} has length {len(parts)}; 2 is required")
        key: str = parts[0]
        made[key] = parts.pop()
    return made


def ttw__json_row(value: JsonValue) -> list[JsonValue]:
    if value.ttw__kind() in ("int", "float", "bool", "NoneType"):
        raise TypeError(f"cannot unpack non-iterable {value.ttw__kind()} object")
    return [item for item in value]


def ttw__json_parts(value: JsonValue, wanted: int) -> list[JsonValue]:
    parts = ttw__json_row(value)
    if value.ttw__kind() == "str" and len(parts) > wanted:
        raise ValueError(f"too many values to unpack (expected {wanted})")
    return parts


def ttw__json_rows(value: JsonValue, wanted: int) -> Iterator[list[JsonValue]]:
    for item in value:
        yield ttw__json_parts(item, wanted)


def ttw__json_split(rows: list[JsonValue], wanted: int) -> Iterator[list[JsonValue]]:
    for row in rows:
        yield ttw__json_parts(row, wanted)


def ttw__json_given(value: JsonValue | None) -> JsonValue:
    return JsonValue(ttw__native_json_tree("null")) if value is None else value.ttw__alias()


def ttw__json_key(key: JsonValue) -> JsonValue:
    return JsonValue(ttw__native_json_same(key.ttw__tree))


def ttw__json_kept(value: JsonValue | None, shared: bool) -> JsonValue | None:
    if value is None:
        return None
    return value.ttw__alias() if shared else value.ttw__own_copy()


def ttw__json_loads(text: str) -> JsonValue:
    if text.startswith("\\ufeff"):
        ttw__native_json_refuse("Unexpected UTF-8 BOM (decode using utf-8-sig)", text, 0)
    return JsonValue(ttw__native_json_read(text))


class JsonDecoder:
    def __init__(self) -> None:
        self.strict: bool = True

    def decode(self, s: str) -> JsonValue:
        return JsonValue(ttw__native_json_read(s))

    def raw_decode(self, s: str, idx: int = 0) -> tuple[JsonValue, int]:
        if s[idx : idx + 1] in ("", " ", "\\n", "\\r", "\\t"):
            ttw__native_json_refuse("Expecting value", s, idx)
        rest = s[idx:].rstrip(" \\n\\r\\t")
        try:
            return JsonValue(ttw__native_json_read(rest)), idx + len(rest)
        except JSONDecodeError as err:
            text = str(err)
        at = ttw__json_error_pos(text)
        if ttw__json_error_msg(text) != "Extra data":
            ttw__native_json_refuse(ttw__json_error_msg(text), s, idx + at)
        value = rest[:at].rstrip(" \\n\\r\\t")
        return JsonValue(ttw__native_json_read(value)), idx + len(value)


def ttw__json_text(data: bytes) -> str:
    if data.startswith((b"\\xff\\xfe", b"\\xfe\\xff")):
        return data.decode("utf-16")
    if len(data) == 2 or len(data) >= 4:
        if data[0] == 0 and data[1] != 0:
            return data.decode("utf-16-be")
        if data[0] != 0 and data[1] == 0 and (len(data) == 2 or data[2] != 0 or data[3] != 0):
            return data.decode("utf-16-le")
    return data.removeprefix(b"\\xef\\xbb\\xbf").decode()


def ttw__json_loads_bytes(data: bytes) -> JsonValue:
    return JsonValue(ttw__native_json_read(ttw__json_text(data)))


def ttw__json_error_msg(text: str) -> str:
    return text.rpartition(": line ")[0]


def ttw__json_error_lineno(text: str) -> int:
    return int(text.rpartition(": line ")[2].split()[0])


def ttw__json_error_colno(text: str) -> int:
    return int(text.rpartition(": line ")[2].split()[2])


def ttw__json_error_pos(text: str) -> int:
    return int(text.rpartition("(char ")[2][:-1])


def ttw__json_layout(indent: int | None) -> int:
    return -1 if indent is None else max(indent, 0)


def ttw__json_dumps(value: JsonValue, indent: int, escape: bool, sort: bool) -> str:
    if value.ttw__objects:
        ttw__json_objects()
    return ttw__native_json_dumps(value.ttw__tree, indent, escape, sort)


def ttw__json_texts(value: JsonValue, texts: bool) -> JsonValue:
    return JsonValue(ttw__native_json_texts(value.ttw__tree, texts), value.ttw__objects)


def ttw__json_dumps_checked(
    value: JsonValue, indent: int, escape: bool, sort: bool, allow_nan: bool, shown: bool
) -> str:
    text = ttw__json_dumps(value, indent, escape, sort)
    if not allow_nan:
        ttw__native_json_finite(value.ttw__tree, sort, shown or indent >= 0)
    return text


def ttw__json_merge(first: JsonValue, second: JsonValue, name: str) -> JsonValue:
    return JsonValue(ttw__native_json_joined(first.ttw__tree, second.ttw__tree, name))
"""
CHANGING_WITHIN = """
    def ttw__within_{name}(self: inout[Self], path: "JsonValue"{params}) -> {ret}:
        part = ttw__json_taken(self, path)
        try:
            {body}
        finally:
            ttw__json_placed(self, path, part)
"""
END_OF_CLASS = "\n\ndef ttw__json_lacks"
OWNED = 'own["JsonValue"]'
WITHIN = {
    "append": (f"item: {OWNED}", "None", "part.append(item)"),
    "clear": ("", "None", "part.ttw__any_clear()"),
    "extend": (f"items: {OWNED}", "None", "part.ttw__any_extend(items)"),
    "insert": (f"index: int, item: {OWNED}", "None", "part.ttw__any_insert(index, item)"),
    "pop": ('key: "JsonValue"', '"JsonValue"', "return part.pop(key)"),
    "pop_last": ("", '"JsonValue"', "return part.ttw__any_pop_last()"),
    "pop_or": ('key: str, default: "JsonValue"', '"JsonValue"', "return part.ttw__any_pop_or(key, default)"),
    "remove": ('item: "JsonValue"', "None", "part.ttw__any_remove(item)"),
    "reverse": ("", "None", "part.ttw__any_reverse()"),
    "set": (f'key: "JsonValue", value: {OWNED}', "None", "part[key] = value"),
    "setdefault": (f"key: str, default: {OWNED}", '"JsonValue"', "return part.ttw__any_setdefault(key, default)"),
    "unset": ('key: "JsonValue"', "None", "del part[key]"),
    "update": (f"other: {OWNED}", "None", "part.update(other)"),
}
DECODE_ERROR = "JSONDecodeError"
ERROR_ATTRIBUTES = {name: f"$json_error_{name}" for name in ("msg", "lineno", "colno", "pos")}
DECODER = "JSONDecoder"
DECODING = "JsonDecoder"
JSON_MEMBERS = ("dumps", "loads", "dump", "load", DECODE_ERROR, DECODER)
DUMPS_FLAGS = {"ensure_ascii": True, "sort_keys": False}
DUMPS_ADVICE = (
    "`json.dumps` takes the value, `default`, `indent`, `ensure_ascii`, `sort_keys`, `separators` and `allow_nan`"
)
DEFAULT_NAMED = "`default` of `json.dumps` is the name of a function, as `str` or one of the program"
SEPARATORS = "`separators` is written `(',', ':')` or `(', ', ': ')`, and `(',', ': ')` with `indent`"
COMPACT = -2
SPACED = -1


def is_part(e: ast.expr) -> bool:
    call = method_call(e)
    return isinstance(e, ast.Subscript) or (call is not None and call[1].attr == "setdefault")


def called_within(tree: ast.Module) -> set[str]:
    found: set[str] = set()
    for n in walk(tree):
        call = method_call(n) if isinstance(n, ast.expr) else None
        if call is not None and call[1].attr in WITHIN:
            name, given = call[1].attr, len(call[0].args)
            chosen = {0: "pop_last", 1: "pop"}.get(given, "pop_or") if name == "pop" else name
            found.add(f"$any_{chosen}")
            found |= {f"$within_{chosen}"} if is_part(call[1].value) else set()
        elif call is not None and call[1].attr == "count":
            found.add("$any_count")
        elif call is not None and call[1].attr == "items":
            found |= {"keys", "values"}
        elif isinstance(n, ast.Subscript) and is_part(n.value) and not isinstance(n.ctx, ast.Load):
            found.add("$within_set" if isinstance(n.ctx, ast.Store) else "$within_unset")
        elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice):
            found.add("$getitem__")
        elif isinstance(n, ast.Compare) and any(isinstance(op, ast.Is | ast.IsNot) for op in n.ops):
            found.add("$is_flag")
        elif isinstance(n, ast.Compare) and any(isinstance(op, ast.In | ast.NotIn) for op in n.ops):
            found |= {"$key_kind", "$key_text", "$key_int"}
        elif isinstance(n, ast.FormattedValue) and n.format_spec is not None:
            found.add("__format__")
    split = any(isinstance(t, ast.Tuple) and isinstance(t.ctx, ast.Store) for t in walk(tree))
    helpers = {
        "$json_given",
        "$json_kept",
        "$json_key",
        *(("$json_parts", "$json_rows", "$json_split") if split else ()),
    }
    return helpers | {f"JsonValue.{name}" for name in found}


def json_value_source(used: set[str]) -> str:
    changing = [
        CHANGING_WITHIN.format(name=name, params=f", {params}" if params else "", ret=ret, body=body)
        for name, (params, ret, body) in WITHIN.items()
        if f"JsonValue.$within_{name}" in used
    ]
    head, tail = JSON_VALUE_SOURCE.replace("NO_PAIR", NO_PAIR).split(END_OF_CLASS, 1)
    return f"{head}{''.join(changing)}{END_OF_CLASS}{tail}"


def is_json_import(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Import)
        and len(node.names) == 1
        and node.names[0].name == "json"
        and node.names[0].asname is None
    )


def imports_any(tree: ast.Module) -> bool:
    return any(
        isinstance(n, ast.ImportFrom) and n.module == "typing" and any(a.name == "Any" for a in n.names)
        for n in tree.body
    )


def is_json_member(e: ast.expr) -> TypeGuard[ast.Attribute]:
    return isinstance(e, ast.Attribute) and reads_module(e.value, "json")


def chosen(e: ast.expr | None, made: Callable[[ast.expr | None], ast.expr], at: ast.AST) -> ast.expr:
    if not isinstance(e, ast.IfExp):
        return made(e)
    return placed(ast.IfExp(e.test, chosen(e.body, made, at), chosen(e.orelse, made, at)), at)


def dumps_layout(options: dict[str, ast.expr], at: ast.AST) -> ast.expr:
    indent, separators = options.get("indent"), options.get("separators")
    if isinstance(indent, ast.IfExp) and isinstance(separators, ast.IfExp) and not impure(indent.test):
        if same_expression(indent.test, separators.test):
            body = dumps_layout({"indent": indent.body, "separators": separators.body}, at)
            orelse = dumps_layout({"indent": indent.orelse, "separators": separators.orelse}, at)
            return placed(ast.IfExp(indent.test, body, orelse), at)

    def parted(indent: ast.expr | None) -> ast.expr:
        return chosen(separators, lambda parts: layout_of(indent, parts, at), at)

    return chosen(indent, parted, at)


def layout_of(indent: ast.expr | None, separators: ast.expr | None, at: ast.AST) -> ast.expr:
    pair = tuple(map(string_literal, separators.elts)) if isinstance(separators, ast.Tuple) else None
    plain = separators is None or is_none(separators)
    if (indent is None or is_none(indent)) and (plain or pair in ((",", ":"), (", ", ": "))):
        return constants_at([COMPACT if pair == (",", ":") else SPACED], at)[0]
    if indent is not None and not is_none(indent) and (plain or pair == (",", ": ")):
        width = indent.value if isinstance(indent, ast.Constant) else None
        return constants_at([max(width, 0)], at)[0] if type(width) is int else called("$json_layout", [indent], at)
    raise error_at(separators or at, Code.INVALID_ARGUMENTS, SEPARATORS)


def dumps_options(node: ast.Call) -> dict[str, ast.expr]:
    options: dict[str, ast.expr] = {}
    for kw in node.keywords:
        if kw.arg == "default" and is_none(kw.value):
            continue
        if kw.arg is None or kw.arg not in (*DUMPS_FLAGS, "indent", "separators", "default", "allow_nan"):
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, DUMPS_ADVICE)
        options[kw.arg] = kw.value
    default = options.get("default")
    if default is not None and not isinstance(default, ast.Name):
        raise error_at(default, Code.INVALID_ARGUMENTS, DEFAULT_NAMED, help_only("write a `def` and give its name"))
    return options


def with_default(e: ast.expr, default: ast.expr | None) -> ast.expr:
    if default is None or (isinstance(e, ast.Constant) and not isinstance(e.value, bytes)):
        return e
    if isinstance(e, ast.Dict) and None not in e.keys:
        e.values = [with_default(v, default) for v in e.values]
    elif isinstance(e, ast.List) and not starred(e.elts):
        e.elts = [with_default(v, default) for v in e.elts]
    elif isinstance(e, ast.ListComp):
        e.elt = with_default(e.elt, default)
    elif isinstance(e, ast.DictComp):
        e.value = with_default(e.value, default)
    else:
        call = called(DEFAULT, [e, copied(default)], e)
        write_as(call, e)
        return call
    return e


def dumps_call(node: ast.Call, names_number: bool = PYTHON >= 312) -> ast.Call:
    if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
        raise error_at(node, Code.INVALID_ARGUMENTS, DUMPS_ADVICE)
    options = dumps_options(node)
    flags = [options.get(name) or placed(ast.Constant(held), node) for name, held in DUMPS_FLAGS.items()]
    default = options.get("default")
    native = called(VALUE, [with_default(node.args[0], default)], node)
    if default is not None:
        texts = placed(ast.Constant(named(default, ("str",))), node)
        native = called("$json_texts", [native, texts], node)
    given = [native, dumps_layout(options, node), *flags]
    allowed = options.get("allow_nan")
    if allowed is None or bool_literal(allowed):
        return called("$json_dumps", given, node)
    return called("$json_dumps_checked", [*given, allowed, placed(ast.Constant(names_number), node)], node)


def loads_call(node: ast.Call) -> ast.Call:
    return read_call(node, "`json.loads` takes the text to read")


def read_call(node: ast.Call, taken: str) -> ast.Call:
    if sole_argument(node, alone=False) is None:
        raise error_at(node, Code.INVALID_ARGUMENTS, taken)
    hooks = hooks_given(node, taken)
    return hooked_call(node, hooks) if hooks else called("$json_loads", node.args, node)


def load_call(node: ast.Call) -> ast.Call:
    file = sole_argument(node, alone=False)
    if file is not None:
        read = called_method(file, "read", [], file)
        write_as(read, file)
        node.args = [read]
    return read_call(node, "`json.load` takes the file to read")


def dump_call(node: ast.Call) -> ast.Call:
    if len(node.args) != 2 or not is_held(node.args[1]):
        advice = help_only('write `with open(path, "w") as f:` and `json.dump(value, f)` in it')
        message = "`json.dump` takes the value and a file that a variable or a field holds"
        raise error_at(node, Code.INVALID_ARGUMENTS, message, advice)
    file = node.args.pop()
    return called_method(file, "write", [dumps_call(node, names_number=True)], node)


CALLS = {"dumps": dumps_call, "loads": loads_call, "load": load_call}


class JsonCalls(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if is_json_member(node) and node.attr == DECODE_ERROR:
            return loaded(DECODE_ERROR, node)
        if is_json_member(node) and node.attr == DECODER:
            self.errors.shown[DECODING] = f"json.{DECODER}"
            return loaded(DECODING, node)
        if is_json_member(node) and node.attr == "loads":
            return loaded("$json_loads", node)
        if is_json_member(node) and node.attr == "dumps":
            value = placed(ast.arguments([], [ast.arg("value")], None, [], [], None, []), node)
            return placed(ast.Lambda(value, dumps_call(called("json.dumps", [loaded("value", node)], node))), node)
        if is_json_member(node):
            with self.errors.within():
                known = "`JSONDecodeError`, `JSONDecoder`, `dumps(...)`, `loads(...)`, `dump(...)` and `load(...)`"
                message = f"typethon has {known} of `json`, not `{node.attr}`"
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, message)
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.Expr:
        call = node.value
        if isinstance(call, ast.Call) and is_json_member(call.func) and call.func.attr == "dump":
            visit_arguments(self, call)
            with self.errors.within():
                node.value = dump_call(call)
            return node
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if not (isinstance(func, ast.Attribute) and is_json_member(func) and func.attr in CALLS):
            self.generic_visit(node)
            return node
        visit_arguments(self, node)
        with self.errors.within():
            if func.attr != "dumps":
                refuse_outside(node, self.errors)
            return CALLS[func.attr](node)
        return node


def lower_json(tree: ast.Module, errors: Diagnostics, wanted: bool, called: set[str]) -> bool:
    unfold_imports(tree, "json", JSON_MEMBERS, errors)
    uses_module = any(is_json_import(n) for n in tree.body)
    if uses_module:
        tree.body = [n for n in tree.body if not is_json_import(n)]
        JsonCalls(errors).visit(tree)
        errors.settle(tree)
    if not (wanted or uses_module or imports_any(tree)):
        return False
    index = after_imports(tree.body)
    tree.body[index:index] = built(with_hooks(tree, PRELUDE_IMPORTS + json_value_source(called)), anchor_of(tree.body))
    return True

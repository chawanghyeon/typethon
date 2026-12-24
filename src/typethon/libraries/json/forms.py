import ast
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.json.calls import DEFAULT, VALUE
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, write_as
from typethon.syntax.calls import sole_argument, starred, visit_arguments
from typethon.syntax.expressions import is_held, is_none, string_literal
from typethon.syntax.import_forms import reads_module, unfold_imports
from typethon.syntax.new_nodes import called, called_method, constants_at, loaded
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, copied

ANY = "typing.Any"
CALLED = {"$json_entries", *(f"JsonValue.{name}" for name in ("alias", "is_kind", "is_null", "kind", "own_copy"))}
PRELUDE_IMPORTS = "from collections.abc import Iterator\nfrom typing import Self\nfrom typethon import inout, own\n"
JSON_VALUE_SOURCE = """
class JsonValue:
    def __init__(
        self, tree: own["JsonTree"], objects: bool = False, shared: bool = False, tuples: int = 0
    ) -> None:
        self.tree: JsonTree = tree
        self.objects: bool = objects
        self.shared: bool = shared
        self.tuples: int = tuples

    @property
    def text(self) -> str:
        return ttw__native_json_text(self.tree)

    def __len__(self) -> int:
        if self.objects:
            ttw__json_objects()
        return ttw__native_json_size(self.tree)

    def __bool__(self) -> bool:
        if self.objects:
            ttw__json_objects()
        return ttw__native_json_truthy(self.tree)

    def __contains__(self, key: "JsonValue") -> bool:
        if self.objects:
            ttw__json_objects()
        return ttw__native_json_has(self.tree, key.tree)

    def __getitem__(self, key: "JsonValue") -> "JsonValue":
        if self.objects:
            ttw__json_objects()
        loc = self.tuples == 3 and ttw__native_json_plain(key.tree) == "loc"
        return ttw__json_child(ttw__native_json_item(self.tree, key.tree), ttw__json_mode(self.tuples, loc))

    def __setitem__(self: inout[Self], key: "JsonValue", value: own["JsonValue"]) -> None:
        if self.shared:
            ttw__json_alias()
        ttw__native_json_set(self.tree, key.tree, value.tree)
        if value.objects:
            self.objects = True

    def __delitem__(self: inout[Self], key: "JsonValue") -> None:
        if self.shared:
            ttw__json_alias()
        ttw__native_json_unset(self.tree, key.tree)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, JsonValue):
            return NotImplemented
        if self.objects or other.objects:
            ttw__json_objects()
        return ttw__native_json_alike(self.tree, other.tree)

    def __lt__(self, other: "JsonValue") -> bool:
        if self.objects or other.objects:
            ttw__json_objects()
        return ttw__native_json_less(self.tree, other.tree)

    def __str__(self) -> str:
        if self.objects:
            ttw__json_objects()
        if self.tuples and ttw__native_json_nested(self.tree):
            return ttw__native_json_tupled(self.tree, self.tuples)
        return ttw__native_json_plain(self.tree)

    def __repr__(self) -> str:
        if self.objects:
            ttw__json_objects()
        return ttw__native_json_tupled(self.tree, self.tuples)

    def is_null(self) -> bool:
        return ttw__native_json_null(self.tree)

    def kind(self) -> str:
        if self.objects or ttw__native_json_opaque(self.tree):
            ttw__json_objects()
        return ttw__native_json_kind(self.tree, self.tuples)

    def is_kind(self, kinds: str) -> bool:
        if self.objects or ttw__native_json_opaque(self.tree):
            ttw__json_objects()
        return ttw__native_json_is(self.tree, kinds, self.tuples)

    def own_copy(self) -> "JsonValue":
        return JsonValue(ttw__native_json_same(self.tree), self.objects, False, self.tuples)

    def alias(self) -> "JsonValue":
        return JsonValue(
            ttw__native_json_same(self.tree), self.objects, ttw__native_json_nested(self.tree), self.tuples
        )

    def get(self, key: str, default: "JsonValue | None" = None) -> "JsonValue":
        if self.objects:
            ttw__json_objects()
        mode = ttw__json_mode(self.tuples, key == "loc")
        if default is None:
            return ttw__json_child(ttw__native_json_find(self.tree, key), mode)
        return ttw__json_child(ttw__native_json_get(self.tree, key, default.tree), mode)

    def __iter__(self) -> "Iterator[JsonValue]":
        if self.objects:
            ttw__json_objects()
        keyed = ttw__native_json_is(self.tree, "dict", 0)
        for i in range(ttw__native_json_size(self.tree)):
            if keyed:
                yield ttw__native_json_of(ttw__native_json_key(self.tree, i))
            else:
                yield ttw__json_child(ttw__native_json_at(self.tree, i), ttw__json_mode(self.tuples, False))

    def keys(self) -> list[str]:
        if self.objects:
            ttw__json_objects()
        return [ttw__native_json_key(self.tree, i) for i in range(ttw__native_json_size(self.tree))]

    def values(self) -> "list[JsonValue]":
        if self.objects:
            ttw__json_objects()
        return [ttw__json_kid(self, i) for i in range(ttw__native_json_size(self.tree))]

    def items(self) -> "list[tuple[str, JsonValue]]":
        if self.objects:
            ttw__json_objects()
        count = ttw__native_json_size(self.tree)
        return [(ttw__native_json_key(self.tree, i), ttw__json_kid(self, i)) for i in range(count)]

    def update(self: inout[Self], other: own["JsonValue"]) -> None:
        if self.shared:
            ttw__json_alias()
        ttw__native_json_update(self.tree, other.tree)
        if other.objects:
            self.objects = True

    def append(self: inout[Self], item: own["JsonValue"]) -> None:
        if self.shared:
            ttw__json_alias()
        ttw__native_json_append(self.tree, item.tree)
        if item.objects:
            self.objects = True

    def pop(self: inout[Self], key: str, default: "JsonValue") -> "JsonValue":
        if self.shared:
            ttw__json_alias()
        name = ttw__native_json_of(key)
        if not ttw__native_json_keyed(self.tree, key):
            return JsonValue(ttw__native_json_same(default.tree), default.objects)
        found = ttw__native_json_item(self.tree, name.tree)
        ttw__native_json_unset(self.tree, name.tree)
        return JsonValue(found, self.objects, False, ttw__json_mode(self.tuples, key == "loc"))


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


def ttw__json_child(tree: own["JsonTree"], tuples: int = 0) -> JsonValue:
    nested = ttw__native_json_nested(tree)
    return JsonValue(tree, False, nested, tuples)


def ttw__json_held(text: str) -> JsonValue:
    return JsonValue(ttw__native_json_tree(text))


def ttw__json_errors(text: str) -> JsonValue:
    return JsonValue(ttw__native_json_tree(text), False, False, 1)


def ttw__json_mode(parent: int, loc: bool) -> int:
    if parent == 1:
        return 3
    return 2 if parent == 3 and loc else 0


def ttw__json_kid(value: JsonValue, i: int) -> JsonValue:
    loc = value.tuples == 3 and ttw__native_json_key(value.tree, i) == "loc"
    return ttw__json_child(ttw__native_json_value(value.tree, i), ttw__json_mode(value.tuples, loc))


def ttw__json_entries(value: JsonValue) -> dict[str, JsonValue]:
    if value.objects:
        ttw__json_objects()
    count = ttw__native_json_size(value.tree)
    return {ttw__native_json_key(value.tree, i): ttw__json_kid(value, i) for i in range(count)}


def ttw__json_loads(text: str) -> JsonValue:
    return JsonValue(ttw__native_json_read(text))


def ttw__json_loads_bytes(data: bytes) -> JsonValue:
    return JsonValue(ttw__native_json_read(data.removeprefix(b"\\xef\\xbb\\xbf").decode()))


def ttw__json_error_msg(text: str) -> str:
    return text.rpartition(": line ")[0]


def ttw__json_error_lineno(text: str) -> int:
    return int(text.rpartition(": line ")[2].split()[0])


def ttw__json_error_colno(text: str) -> int:
    return int(text.rpartition(": line ")[2].split()[2])


def ttw__json_error_pos(text: str) -> int:
    return int(text.rpartition("(char ")[2][:-1])


def ttw__json_dumps(value: JsonValue, indent: int, escape: bool, sort: bool) -> str:
    if value.objects:
        ttw__json_objects()
    return ttw__native_json_dumps(value.tree, indent, escape, sort)


def ttw__json_merge(first: JsonValue, second: JsonValue, name: str) -> JsonValue:
    return JsonValue(ttw__native_json_joined(first.tree, second.tree, name))
"""
DECODE_ERROR = "JSONDecodeError"
ERROR_ATTRIBUTES = {name: f"$json_error_{name}" for name in ("msg", "lineno", "colno", "pos")}
JSON_MEMBERS = ("dumps", "loads", "dump", "load", DECODE_ERROR)
DUMPS_OPTIONS = {"indent": (int, type(None)), "ensure_ascii": (bool,), "sort_keys": (bool,)}
DUMPS_DEFAULTS = {"indent": None, "ensure_ascii": True, "sort_keys": False}
DUMPS_ADVICE = (
    "`json.dumps` takes the value, `default`, and `indent`, `ensure_ascii`, `sort_keys` and `separators` as literals"
)
DEFAULT_NAMED = "`default` of `json.dumps` is the name of a function, as `str` or one of the program"
SEPARATORS = "`separators` is written `(',', ':')` or `(', ', ': ')`, and `(',', ': ')` with `indent`"
COMPACT = -2
SPACED = -1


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


def option_value(options: dict[str, ast.expr], name: str) -> int | bool | None:
    value = options.get(name)
    if value is None:
        return DUMPS_DEFAULTS[name]
    held = value.value if isinstance(value, ast.Constant) else ...
    if isinstance(held, int | None) and type(held) in DUMPS_OPTIONS[name]:
        return held
    raise error_at(value, Code.INVALID_ARGUMENTS, f"`{name}` of `json.dumps` is a literal; {DUMPS_ADVICE}")


def dumps_layout(options: dict[str, ast.expr]) -> int:
    indent = option_value(options, "indent")
    given = options.get("separators")
    pair = tuple(map(string_literal, given.elts)) if isinstance(given, ast.Tuple) else None
    if given is None or is_none(given):
        return SPACED if indent is None else max(int(indent), 0)
    if indent is None and pair in ((",", ":"), (", ", ": ")):
        return COMPACT if pair == (",", ":") else SPACED
    if indent is not None and pair == (",", ": "):
        return max(int(indent), 0)
    raise error_at(given, Code.INVALID_ARGUMENTS, SEPARATORS)


def dumps_options(node: ast.Call) -> dict[str, ast.expr]:
    options: dict[str, ast.expr] = {}
    for kw in node.keywords:
        if kw.arg == "default" and is_none(kw.value):
            continue
        if kw.arg is None or kw.arg not in (*DUMPS_OPTIONS, "separators", "default"):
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


def dumps_call(node: ast.Call) -> ast.Call:
    if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
        raise error_at(node, Code.INVALID_ARGUMENTS, DUMPS_ADVICE)
    options = dumps_options(node)
    settings: list[int | bool | None] = [dumps_layout(options)]
    settings += [option_value(options, "ensure_ascii"), option_value(options, "sort_keys")]
    native = called(VALUE, [with_default(node.args[0], options.get("default"))], node)
    return called("$json_dumps", [native, *constants_at(settings, node)], node)


def loads_call(node: ast.Call) -> ast.Call:
    if sole_argument(node) is None:
        raise error_at(node, Code.INVALID_ARGUMENTS, "`json.loads` takes the text to read")
    return called("$json_loads", node.args, node)


def load_call(node: ast.Call) -> ast.Call:
    file = sole_argument(node)
    if file is None:
        raise error_at(node, Code.INVALID_ARGUMENTS, "`json.load` takes the file to read")
    read = called_method(file, "read", [], file)
    write_as(read, file)
    node.args = [read]
    return loads_call(node)


def dump_call(node: ast.Call) -> ast.Call:
    if len(node.args) != 2 or not is_held(node.args[1]):
        advice = help_only('write `with open(path, "w") as f:` and `json.dump(value, f)` in it')
        message = "`json.dump` takes the value and a file that a variable or a field holds"
        raise error_at(node, Code.INVALID_ARGUMENTS, message, advice)
    file = node.args.pop()
    return called_method(file, "write", [dumps_call(node)], node)


CALLS = {"dumps": dumps_call, "loads": loads_call, "load": load_call}


class JsonCalls(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if is_json_member(node) and node.attr == DECODE_ERROR:
            return loaded(DECODE_ERROR, node)
        if is_json_member(node):
            with self.errors.within():
                known = "`JSONDecodeError`, `dumps(...)`, `loads(...)`, `dump(...)` and `load(...)`"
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
            return CALLS[func.attr](node)
        return node


def lower_json(tree: ast.Module, errors: Diagnostics, wanted: bool) -> bool:
    unfold_imports(tree, "json", JSON_MEMBERS, errors)
    uses_module = any(is_json_import(n) for n in tree.body)
    if uses_module:
        tree.body = [n for n in tree.body if not is_json_import(n)]
        JsonCalls(errors).visit(tree)
        errors.settle(tree)
    if not (wanted or uses_module or imports_any(tree)):
        return False
    index = after_imports(tree.body)
    tree.body[index:index] = built(PRELUDE_IMPORTS + JSON_VALUE_SOURCE, anchor_of(tree.body))
    return True

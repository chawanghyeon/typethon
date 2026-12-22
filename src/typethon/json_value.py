import ast

from typethon.astutil import after_imports, anchor_of, loaded, placed
from typethon.codes import Code
from typethon.errors import Diagnostics, error_at
from typethon.web_inline import built
from typethon.web_names import made

JSON_VALUE_SOURCE = """
class JsonValue:
    def __init__(self, text: str) -> None:
        self.text = text

    def __len__(self) -> int:
        return ttw__web_size(self.text)

    def __bool__(self) -> bool:
        return ttw__web_truthy(self.text)

    def __contains__(self, key: "JsonValue") -> bool:
        return ttw__web_has(self.text, key.text)

    def __getitem__(self, key: "JsonValue") -> "JsonValue":
        return JsonValue(ttw__web_item(self.text, key.text))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, JsonValue):
            return NotImplemented
        return ttw__web_alike(self.text, other.text)

    def __lt__(self, other: "JsonValue") -> bool:
        return ttw__web_less(self.text, other.text)

    def __str__(self) -> str:
        return ttw__web_plain(self.text)

    def __repr__(self) -> str:
        return ttw__web_repr(self.text)

    def is_null(self) -> bool:
        return self.text == "null"

    def get(self, key: str, default: "JsonValue | None" = None) -> "JsonValue":
        if default is None:
            return JsonValue(ttw__web_get(self.text, key, "null"))
        return JsonValue(ttw__web_get(self.text, key, default.text))

    def keys(self) -> list[str]:
        return [ttw__web_key(self.text, i) for i in range(ttw__web_size(self.text))]

    def values(self) -> "list[JsonValue]":
        return [JsonValue(ttw__web_value(self.text, i)) for i in range(ttw__web_size(self.text))]

    def items(self) -> "list[tuple[str, JsonValue]]":
        count = ttw__web_size(self.text)
        return [(ttw__web_key(self.text, i), JsonValue(ttw__web_value(self.text, i))) for i in range(count)]


def ttw__json_loads(text: str) -> JsonValue:
    return JsonValue(ttw__web_loads(text))


def ttw__json_dumps(value: JsonValue, indent: int, escape: bool, sort: bool) -> str:
    return ttw__web_dumps(value.text, indent, escape, sort)


def ttw__json_merge(first: JsonValue, second: JsonValue, name: str) -> JsonValue:
    return JsonValue(ttw__web_joined(first.text, second.text, name))
"""
JSON_MEMBERS = ("dumps", "loads")
DUMPS_OPTIONS = {"indent": (int, type(None)), "ensure_ascii": (bool,), "sort_keys": (bool,)}
DUMPS_DEFAULTS = {"indent": None, "ensure_ascii": True, "sort_keys": False}
DUMPS_ADVICE = "`json.dumps` takes the value, and `indent`, `ensure_ascii` and `sort_keys` as literals"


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


def is_json_member(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == "json"


def option_value(options: dict[str, ast.expr], name: str) -> int | bool | None:
    value = options.get(name)
    if value is None:
        return DUMPS_DEFAULTS[name]
    held = value.value if isinstance(value, ast.Constant) else ...
    if isinstance(held, int | None) and type(held) in DUMPS_OPTIONS[name]:
        return held
    raise error_at(value, Code.INVALID_ARGUMENTS, f"`{name}` of `json.dumps` is a literal; {DUMPS_ADVICE}")


def call_to(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return placed(ast.Call(loaded(name, at), args, []), at)


def dumps_call(node: ast.Call) -> ast.Call:
    if len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
        raise error_at(node, Code.INVALID_ARGUMENTS, DUMPS_ADVICE)
    options: dict[str, ast.expr] = {}
    for kw in node.keywords:
        if kw.arg is None or kw.arg not in DUMPS_OPTIONS:
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, DUMPS_ADVICE)
        options[kw.arg] = kw.value
    indent = option_value(options, "indent")
    settings: list[int | bool | None] = [-1 if indent is None else max(int(indent), 0)]
    settings += [option_value(options, "ensure_ascii"), option_value(options, "sort_keys")]
    native = call_to(made("native"), node.args, node)
    return call_to("$json_dumps", [native, *(placed(ast.Constant(v), node) for v in settings)], node)


def loads_call(node: ast.Call) -> ast.Call:
    if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
        raise error_at(node, Code.INVALID_ARGUMENTS, "`json.loads` takes the text to read")
    return call_to("$json_loads", node.args, node)


class JsonCalls(ast.NodeTransformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Attribute(self, node: ast.Attribute) -> ast.Attribute:
        self.generic_visit(node)
        if is_json_member(node):
            with self.errors.within():
                message = f"typethon has `json.dumps` and `json.loads`, not `json.{node.attr}`"
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, message)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if not (isinstance(func, ast.Attribute) and is_json_member(func) and func.attr in JSON_MEMBERS):
            self.generic_visit(node)
            return node
        node.args = [self.visit(a) for a in node.args]
        for kw in node.keywords:
            kw.value = self.visit(kw.value)
        with self.errors.within():
            return dumps_call(node) if func.attr == "dumps" else loads_call(node)
        return node


def lower_json(tree: ast.Module, errors: Diagnostics, wanted: bool) -> None:
    uses_module = any(is_json_import(n) for n in tree.body)
    if uses_module:
        tree.body = [n for n in tree.body if not is_json_import(n)]
        JsonCalls(errors).visit(tree)
        errors.abort_if_errors()
    if not (wanted or uses_module or imports_any(tree)):
        return
    index = after_imports(tree.body)
    tree.body[index:index] = built(JSON_VALUE_SOURCE, anchor_of(tree.body))

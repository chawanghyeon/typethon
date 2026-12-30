import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.json.dump_specs import DumpEntry, DumpNode, DumpSpec
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_ellipsis, is_none, signed_literal, string_literal

ALL = "__all__"
DUMP_METHODS = ("model_dump", "model_dump_json")
V1_DUMPS = ("dict", "json")
SPEC_KEYS = ("include", "exclude")
SHAPE = "`include` and `exclude` are a set of field names or indexes, or a dict of them, written as a literal"
PARAMETER = "model_spec"


def key_of(e: ast.expr) -> str | int | None:
    name = string_literal(e)
    return signed_literal(e) if name is None else name


def entry_of(key: ast.expr | None, value: ast.expr) -> DumpEntry:
    name = None if key is None else key_of(key)
    if name is None:
        raise error_at(key or value, Code.INVALID_ARGUMENT_TYPE, SHAPE)
    if is_ellipsis(value) or (isinstance(value, ast.Constant) and value.value is True):
        if name == ALL:
            raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f"`{ALL}: True` would leave no item; name its fields")
        return DumpEntry(name)
    return DumpEntry(name, node_of(value))


def node_of(e: ast.expr) -> DumpNode:
    if isinstance(e, ast.Set):
        names = [key_of(x) for x in e.elts]
        if None in names:
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, SHAPE)
        return DumpNode(tuple(DumpEntry(n) for n in names if n is not None))
    if isinstance(e, ast.Dict) and e.keys:
        return DumpNode(tuple(entry_of(k, v) for k, v in zip(e.keys, e.values, strict=True)))
    raise error_at(e, Code.INVALID_ARGUMENT_TYPE, SHAPE)


def shape(value: object) -> str:
    if isinstance(value, dict):
        return f"{{{', '.join(f'{key!r}: {shape(held)}' for key, held in value.items())}}}"
    return f"{{{', '.join(map(repr, value))}}}" if isinstance(value, list) else repr(value)


def merged(item: DumpNode, every: DumpNode) -> DumpNode:
    found = {entry.name: entry for entry in item.entries}
    for entry in every.entries:
        mine = found.setdefault(entry.name, entry)
        if mine is not entry and mine.sub is not None and entry.sub is not None:
            found[entry.name] = DumpEntry(entry.name, merged(mine.sub, entry.sub))
    return DumpNode(tuple(found.values()))


def spread(node: DumpNode) -> DumpNode:
    every = next((entry.sub for entry in node.entries if entry.name == ALL), None)
    entries: list[DumpEntry] = []
    for entry in node.entries:
        sub = entry.sub
        if sub is not None and every is not None and entry.name != ALL:
            sub = merged(sub, every)
        entries.append(DumpEntry(entry.name, None if sub is None else spread(sub)))
    return DumpNode(tuple(entries))


def with_spec(node: ast.Call, specs: dict[DumpSpec, int]) -> None:
    named = {kw.arg: kw.value for kw in node.keywords if kw.arg in SPEC_KEYS}
    node.keywords = [kw for kw in node.keywords if kw.arg not in SPEC_KEYS]
    given = {key: spread(node_of(value)) for key, value in named.items() if not is_none(value)}
    if given:
        index = specs.setdefault(DumpSpec(given.get("include"), given.get("exclude")), len(specs) + 1)
        node.keywords.append(placed(ast.keyword(PARAMETER, placed(ast.Constant(index), node)), node))


def takes_spec(call: ast.Call, own: Container[str]) -> bool:
    if not isinstance(call.func, ast.Attribute):
        return False
    name = call.func.attr
    return name in DUMP_METHODS or (name in V1_DUMPS and name not in own)

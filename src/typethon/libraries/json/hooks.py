import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Fix, error_at, replaced
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.expressions import is_none, named
from typethon.syntax.new_nodes import called, lambda_of, loaded
from typethon.syntax.walk import copied, walk

KEYED, LOADED = "$json_loads_keyed", "$json_loads_with"
HELD = "$held"
HOOKS = ("object_hook", "object_pairs_hook", "parse_float", "parse_int", "parse_constant")
PLAIN = {"object_hook": "dict", "object_pairs_hook": "dict", "parse_float": "float", "parse_int": "int"}
OUTSIDE = {
    "Decimal": ("str", "write `str`, and `Decimal(str(x))` where the number is read"),
    "OrderedDict": ("dict", "write `dict`, which keeps the order of the keys too"),
}
HOOK_IMPORTS = "from collections.abc import Callable\nfrom typing import NoReturn\n"
JSON_HOOKS_SOURCE = """

def ttw__json_given_text(text: str) -> str:
    if text.startswith("\\ufeff"):
        ttw__json_bad(text)
    return text


def ttw__json_given_bytes(data: bytes) -> str:
    return data.removeprefix(b"\\xef\\xbb\\xbf").decode()


def ttw__json_bad(text: str) -> NoReturn:
    ttw__json_loads(text)
    raise ValueError(text)


def ttw__json_literal(part: str) -> JsonValue:
    return JsonValue(ttw__native_json_read(part))


def ttw__json_fields(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    return {key: value.ttw__own_copy() for key, value in pairs}


def ttw__json_paired(pairs: own[list[tuple[str, JsonValue]]]) -> JsonValue:
    return ttw__json_fields(pairs)


def ttw__json_loads_keyed(
    text: str,
    keyed: Callable[[own[dict[str, JsonValue]]], JsonValue],
    real: Callable[[str], JsonValue],
    whole: Callable[[str], JsonValue],
    constant: Callable[[str], JsonValue],
) -> JsonValue:
    return ttw__json_loads_with(text, lambda pairs: keyed(ttw__json_fields(pairs)), real, whole, constant)


def ttw__json_loads_with(
    text: str,
    pairs: Callable[[own[list[tuple[str, JsonValue]]]], JsonValue],
    real: Callable[[str], JsonValue],
    whole: Callable[[str], JsonValue],
    constant: Callable[[str], JsonValue],
) -> JsonValue:
    data = text.encode()
    value, end = ttw__json_next(text, data, 0, pairs, real, whole, constant, 1)
    if ttw__json_space(data, end) < len(data):
        ttw__json_bad(text)
    return value


def ttw__json_byte(data: bytes, at: int) -> int:
    return data[at] if at < len(data) else 0


def ttw__json_space(data: bytes, at: int) -> int:
    i = at
    while i < len(data) and data[i] in (32, 10, 13, 9):
        i += 1
    return i


def ttw__json_digits(data: bytes, at: int) -> int:
    i = at
    while i < len(data) and 48 <= data[i] <= 57:
        i += 1
    return i


def ttw__json_quoted(data: bytes, at: int) -> int:
    i = at + 1
    while i < len(data) and data[i] != 34:
        i += 2 if data[i] == 92 else 1
    return min(i + 1, len(data))


def ttw__json_piece(text: str, data: bytes, at: int, end: int) -> JsonValue:
    try:
        return ttw__json_literal(data[at:end].decode())
    except JSONDecodeError:
        pass
    ttw__json_bad(text)


def ttw__json_next(
    text: str,
    data: bytes,
    at: int,
    pairs: Callable[[own[list[tuple[str, JsonValue]]]], JsonValue],
    real: Callable[[str], JsonValue],
    whole: Callable[[str], JsonValue],
    constant: Callable[[str], JsonValue],
    depth: int,
) -> tuple[JsonValue, int]:
    start = ttw__json_space(data, at)
    first = ttw__json_byte(data, start)
    if first == 34:
        end = ttw__json_quoted(data, start)
        return ttw__json_piece(text, data, start, end), end
    if first == 123 or first == 91:
        if depth > 1000:
            ttw__json_bad(text)
        if first == 91:
            return ttw__json_items(text, data, start, pairs, real, whole, constant, depth)
        return ttw__json_members(text, data, start, pairs, real, whole, constant, depth)
    for word in (b"null", b"true", b"false"):
        if first == word[0] and data[start : start + len(word)] == word:
            return ttw__json_literal(word.decode()), start + len(word)
    for word in (b"NaN", b"Infinity", b"-Infinity"):
        if first == word[0] and data[start : start + len(word)] == word:
            return constant(word.decode()), start + len(word)
    return ttw__json_number(text, data, start, real, whole)


def ttw__json_number(
    text: str, data: bytes, at: int, real: Callable[[str], JsonValue], whole: Callable[[str], JsonValue]
) -> tuple[JsonValue, int]:
    start = at + 1 if ttw__json_byte(data, at) == 45 else at
    ones = start + 1 if ttw__json_byte(data, start) == 48 else ttw__json_digits(data, start)
    if ones == start:
        ttw__json_bad(text)
    end = ones
    if ttw__json_byte(data, end) == 46:
        places = ttw__json_digits(data, end + 1)
        end = places if places > end + 1 else end
    if ttw__json_byte(data, end) in (69, 101):
        power = end + 2 if ttw__json_byte(data, end + 1) in (43, 45) else end + 1
        last = ttw__json_digits(data, power)
        end = last if last > power else end
    part = data[at:end].decode()
    if end == ones:
        return whole(part), end
    return real(part), end


def ttw__json_items(
    text: str,
    data: bytes,
    at: int,
    pairs: Callable[[own[list[tuple[str, JsonValue]]]], JsonValue],
    real: Callable[[str], JsonValue],
    whole: Callable[[str], JsonValue],
    constant: Callable[[str], JsonValue],
    depth: int,
) -> tuple[JsonValue, int]:
    made = ttw__json_literal("[]")
    i = ttw__json_space(data, at + 1)
    if ttw__json_byte(data, i) == 93:
        return made, i + 1
    while True:
        item, after = ttw__json_next(text, data, i, pairs, real, whole, constant, depth + 1)
        made.append(item)
        i = ttw__json_space(data, after)
        mark = ttw__json_byte(data, i)
        if mark == 93:
            return made, i + 1
        if mark != 44:
            ttw__json_bad(text)
        i += 1


def ttw__json_members(
    text: str,
    data: bytes,
    at: int,
    pairs: Callable[[own[list[tuple[str, JsonValue]]]], JsonValue],
    real: Callable[[str], JsonValue],
    whole: Callable[[str], JsonValue],
    constant: Callable[[str], JsonValue],
    depth: int,
) -> tuple[JsonValue, int]:
    read: list[tuple[str, JsonValue]] = []
    i = ttw__json_space(data, at + 1)
    if ttw__json_byte(data, i) == 125:
        return pairs(read), i + 1
    while True:
        if ttw__json_byte(data, i) != 34:
            ttw__json_bad(text)
        end = ttw__json_quoted(data, i)
        key: str = ttw__json_piece(text, data, i, end)
        i = ttw__json_space(data, end)
        if ttw__json_byte(data, i) != 58:
            ttw__json_bad(text)
        value, after = ttw__json_next(text, data, i + 1, pairs, real, whole, constant, depth + 1)
        read.append((key, value))
        i = ttw__json_space(data, after)
        mark = ttw__json_byte(data, i)
        if mark == 125:
            return pairs(read), i + 1
        if mark != 44:
            ttw__json_bad(text)
        i = ttw__json_space(data, i + 1)
"""


def with_hooks(tree: ast.Module, source: str) -> str:
    if not any(named(n, (KEYED, LOADED)) for n in walk(tree)):
        return source
    return f"{HOOK_IMPORTS}{source}{JSON_HOOKS_SOURCE}"


def refuse_outside(call: ast.Call, errors: Diagnostics) -> None:
    for kw in call.keywords:
        name = errors.shown.get(kw.value.id, kw.value.id) if isinstance(kw.value, ast.Name) else ""
        if kw.arg in HOOKS and name in OUTSIDE:
            written, advice = OUTSIDE[name]
            fix = Fix(advice, Applicability.UNSAFE, (replaced(kw.value, written),))
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"the `Any` that `json` reads holds no `{name}`", fix)


def hook_value(hook: ast.expr | None, default: str, at: ast.AST) -> ast.expr:
    if hook is None:
        return loaded(default, at)
    if not isinstance(hook, ast.Name | ast.Attribute):
        return hook
    made = lambda_of(hook, [HELD], placed(ast.Call(copied(hook), [loaded(HELD, hook)], []), hook))
    write_as(made, hook)
    return made


def hooked_call(node: ast.Call, hooks: dict[str, ast.expr]) -> ast.Call:
    keyed = "object_hook" in hooks and "object_pairs_hook" not in hooks
    made = hooks.get("object_hook" if keyed else "object_pairs_hook")
    text = called("$json_given_text", node.args, node.args[0])
    write_as(text, node.args[0])
    numbers = [hook_value(hooks.get(name), "$json_literal", node) for name in HOOKS[2:]]
    return called(KEYED if keyed else LOADED, [text, hook_value(made, "$json_paired", node), *numbers], node)


def hooks_given(node: ast.Call, taken: str) -> dict[str, ast.expr]:
    for kw in node.keywords:
        if kw.arg not in HOOKS:
            message = f"{taken}, {', '.join(f'`{name}`' for name in HOOKS[:-1])} and `{HOOKS[-1]}`"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)
    return {kw.arg: kw.value for kw in node.keywords if kw.arg and not plain_hook(kw.arg, kw.value)}


def plain_hook(name: str, value: ast.expr) -> bool:
    return is_none(value) or named(value, (PLAIN.get(name, ""),))

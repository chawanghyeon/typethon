import io
import json
import math
from typing import Any, NoReturn

from typethon import own


class CatalogError(ValueError):
    pass


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise CatalogError(f"duplicate key {key!r}")
        found[key] = value
    return found


def sized(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    made = dict(pairs)
    if len(made) != len(pairs):
        raise CatalogError("duplicate field")
    return made


def refuse(text: str) -> NoReturn:
    raise CatalogError(f"no number: {text}")


def finite(text: str) -> float:
    value = float(text)
    return value if math.isfinite(value) else refuse(text)


def marked(found: own[dict[str, Any]]) -> dict[str, Any]:
    found["fields"] = len(found)
    return found


def names(pairs: list[tuple[str, Any]]) -> str:
    return "<" + ",".join(key for key, _ in pairs) + ">"


def strict(text: str) -> None:
    try:
        print(json.loads(text, parse_constant=refuse, parse_float=finite, object_pairs_hook=unique))
    except json.JSONDecodeError as e:
        print("syntax", e)
    except CatalogError as e:
        print("catalog", e)


class Reader:
    def __init__(self, prefix: str) -> None:
        self.prefix: str = prefix

    def number(self, text: str) -> str:
        return self.prefix + text

    def read(self, text: str) -> Any:
        return json.loads(text, parse_int=self.number, parse_float=self.number)


def main() -> None:
    for text in (
        '{"a": 1, "b": {"c": [1.5, -2e3, true, null, "x"]}}',
        " [ ] ",
        "{}",
        '{"a": 1, "a": 2} trailing',
        '{"a": NaN}',
        "[1, -Infinity]",
        "[1e999]",
        "[1e999, }",
        '{"a": {"b": 1, "b": 2}, }',
        '{"é": "\\u00e9\\n", "k\\"": "\\ud83d\\ude00"}',
        "",
        "[1,]",
        '{"a" 1}',
        '{"a": 1,}',
        "[1 2]",
        '"open',
        '["bad \\x"]',
        '["é", 01]',
        "-",
        "nul",
        "12345678901234567890",
        "[0.5, 1E5, 1.e5]",
        "1.5.5",
    ):
        strict(text)
    text = '{"a": 1, "b": [2.50, {"c": 3}], "a": 4}'
    print(json.loads(text, object_hook=marked))
    print(json.loads(text, object_pairs_hook=names))
    print(json.loads(text, object_pairs_hook=lambda pairs: len(pairs), object_hook=marked))
    print(json.loads(text, parse_float=str, parse_int=float))
    print(json.loads("[NaN, 1]", parse_constant=lambda name: name.lower()))
    print(json.loads(b'\xef\xbb\xbf{"a": 1}', object_pairs_hook=sized))
    source = io.StringIO(text)
    print(json.load(source, object_hook=None, parse_int=str))
    print(Reader("n").read(text))
    prices: list[str] = json.loads("[1.10, 2.00]", parse_float=str)
    print(prices)
    found = json.loads('{"a": {"tags": []}}', object_pairs_hook=unique)
    found["a"]["tags"].append("x")
    print(found)
    print(len(json.dumps(json.loads("[" * 200 + "]" * 200, parse_int=str))))


if __name__ == "__main__":
    main()

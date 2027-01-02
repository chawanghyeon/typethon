import json
import math
from collections import Counter, OrderedDict, defaultdict
from enum import Enum, IntEnum
from typing import Any, NamedTuple


class Level(IntEnum):
    LOW = 1


class Kind(str, Enum):
    TEXT = "text"


class Spot(NamedTuple):
    x: int
    y: float


class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents


def shown(x: Money) -> str:
    return f"${x.cents / 100:.2f}"


def told(text: str) -> None:
    try:
        print(json.loads(text))
    except json.JSONDecodeError as error:
        print(error, "|", error.msg, error.pos, error.lineno, error.colno)


def main() -> None:
    print(json.dumps([1, 2.5, 1e100, -0.0, math.inf, math.nan, True, None]))
    data = {"b": [1, 2], "a": [3], "é\n": []}
    print(json.dumps(data), json.dumps(data, sort_keys=True, ensure_ascii=False))
    print(json.dumps(data, indent=2), json.dumps(data, indent="--", separators=(",", "=")))
    print(json.dumps(data, separators=(",", ":")), json.dumps({}, indent=2), json.dumps([[]], indent=1))
    print(json.dumps({1: "a", 2: "b"}), json.dumps({True: 1}), json.dumps({None: 1}), json.dumps({2.5: 1}))
    print(json.dumps((1, "a", Spot(1, 2.0))), json.dumps([Level.LOW]), json.dumps({Kind.TEXT: Kind.TEXT}))
    print(json.dumps(Counter("aab")), json.dumps(OrderedDict([("z", 1), ("a", 2)])))
    groups: defaultdict[str, list[int]] = defaultdict(list)
    groups["k"].append(1)
    print(json.dumps(groups), json.dumps("😀 \x00\x7f/\"\\"))
    print(json.dumps([Money(5)], default=shown))
    try:
        print(json.dumps([math.nan], allow_nan=False))
    except ValueError as error:
        print(str(error)[:20])
    for text in ("[1, 2", "", '{"a": }', "[1] 2", '"a\nb"', '\n {"a": tru}', "[1.5e3, -0, -1, 0.1, 1E2]", '"\\u00e9\\ud83d\\ude00\\/"'):
        told(text)
    rows: dict[str, list[int | str]] = json.loads('{"a": [1, "b"]}')
    print(rows, json.loads(b"[1]"), json.loads(bytearray(b"{}")))
    value: Any = json.loads('{"a": [1, 2.5, "x", null, true], "b": {"c": {}}}')
    print(value, json.dumps(value, indent=1), json.dumps(value, sort_keys=True))
    made, end = json.JSONDecoder().raw_decode('{"a": 1} rest')
    print(made, end, json.JSONDecoder().decode(" 3 "))


if __name__ == "__main__":
    main()

import json
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Part:
    raw: Any
    extra: Any | None = None


@dataclass
class Dealer:
    name: str
    raw: Any
    parts: list[Part] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


def main() -> None:
    d = Dealer("a", {"k": [1, None, 1.5, float("nan"), 'é"', True]}, [Part([1]), Part("x", {})], {"a": 1, "b": [2]})
    table = asdict(d)
    print(table)
    table["raw"]["k"].append(3)
    table["meta"]["a"] = 2
    print(d.raw["k"][0], d.meta, table["parts"][1]["extra"], json.dumps(table["parts"]))
    decoder = json.JSONDecoder()
    print(decoder.raw_decode('{"a": [1, 2]}  rest'), decoder.raw_decode("xx[1] ", 2), decoder.raw_decode("12"))
    print(decoder.decode(' {"a": 1} '), json.JSONDecoder().raw_decode('"a" "b"')[0])
    for text, at in [(" 1", 0), ("", 0), ("a\n{x", 2), ("[1,", 0), ("\n\n\n", 1), ("{'a'", 0)]:
        try:
            print(decoder.raw_decode(text, at))
        except json.JSONDecodeError as err:
            print(err, err.pos, err.lineno, err.colno)


if __name__ == "__main__":
    main()

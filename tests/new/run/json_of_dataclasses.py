import json
from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class Item:
    name: str
    data: Any
    more: dict[str, Any]


def read(x: str | None) -> Any:
    return json.loads(x or "[]")


def main() -> None:
    it = Item("a", {"k": [1, 2]}, {"z": None})
    print(json.dumps(asdict(it)), asdict(it))
    print(read(None), read("3"))
    d = json.loads('{"a": "[1, 2]", "b": null}')
    print(json.loads(d["a"] or "[]"), json.loads(d["b"] or "[]"), json.loads(d.get("zz") or "{}"))


if __name__ == "__main__":
    main()

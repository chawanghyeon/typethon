import json
from typing import Any


def word(d: dict[str, Any]) -> str:
    return str(d["w"])


def upper(t: str) -> str:
    return t.upper()


def main() -> None:
    data: Any = json.loads('{"xs": [{"w": 1}, {"w": 2}], "names": ["a", "b"]}')
    print([word(x) for x in data["xs"]])
    rows = data["xs"]
    print([word(r) for r in rows if r])
    print({upper(n) for n in data["names"]} == {"A", "B"})
    print([n.upper() for n in data.get("names", [])])


if __name__ == "__main__":
    main()
